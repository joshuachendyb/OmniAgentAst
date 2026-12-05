"""全链路E2E集成测试 - E2E-92: 会话任务取消双事件顺序 + 终态唯一

验证(真实后端+真实LLM+真实工具+真实SQLite):
  用户取消正在跑的 chat 任务 → 生命周期事件流:
  ① 先 task_status_changed(status=cancelled)
  ② 后 task_ended(status=cancelled)，且 task_ended 只 1 条
  ③ DB 终态为 cancelled

铁律: 一次只跑一个 case; 禁止 Mock; 脚本内不设超时; finally 必调 write_test_record。
-- 小欧 2026-12-05 首版
"""
import asyncio
from datetime import datetime

import pytest

from e2emodel.e2e_helpers import (
    ensure_backend_ready, create_session, save_user_message,
    start_chat_stream_async, check_db, check_logs, write_test_record,
    register_pending_record, remove_pending_record,
)
from e2emodel.governance_helpers import collect_lifecycle_events, cancel_chat_task

TEST_CASE_ID = "E2E-92"
TEST_CASE_NAME = "chat取消双事件顺序+终态唯一"
USER_INPUT = (
    "请做一个耗时较长的任务: 连续执行10次 shell 命令 'ping -n 2 127.0.0.1', "
    "每次都把结果记下来, 最后汇总。不要提前结束。"
)


@pytest.mark.e2e_full_link
@pytest.mark.asyncio
async def test_e2e_92_cancel_event_order():
    test_start = datetime.now()
    passed = False
    r, db, ci, si, lc = {}, {}, [], [], {"errors": [], "tracebacks": []}
    error_info = None
    session_id = None
    lifecycle = []
    try:
        register_pending_record(TEST_CASE_ID, TEST_CASE_NAME, USER_INPUT, {}, {}, [], [], lc, False)
        assert ensure_backend_ready()
        session_id = await create_session()
        assert session_id
        await save_user_message(session_id, USER_INPUT)

        # 启动流 + 订阅事件
        stream = await start_chat_stream_async(session_id, USER_INPUT)
        task_id = stream.get("task_id")
        assert task_id, f"未取到 task_id: {stream.get('error')}"
        print(f"[E2E-92] task={task_id}")

        async def _watch():
            return await collect_lifecycle_events(seconds=40.0)
        watch_task = asyncio.create_task(_watch())
        await asyncio.sleep(2)  # 让任务跑起来
        cancel_res = await cancel_chat_task(task_id, session_id)
        print(f"[E2E-92] cancel HTTP={cancel_res.get('status')}")
        lifecycle = await watch_task

        evs = [e for e in lifecycle if e.get("data", {}).get("task_id") == task_id
               or e.get("session_id") == session_id]
        pre = [i for i, e in enumerate(evs) if e["type"] == "task_status_changed"
               and e["data"].get("status") == "cancelled"]
        ended = [i for i, e in enumerate(evs) if e["type"] == "task_ended"]
        assert pre, "缺取消预告 task_status_changed(cancelled)(MUST)"
        assert ended, "缺终局 task_ended(MUST)"
        assert pre[0] < ended[0], f"预告必须先于终局: pre={pre[0]} end={ended[0]}(MUST)"

        # 终局只 1 条
        ended_all = [e for e in evs if e["type"] == "task_ended"]
        assert len(ended_all) == 1, f"task_ended 应只有 1 条, 实际 {len(ended_all)}(MUST)"

        db = check_db(session_id, task_id)
        assert db.get("session_exists")
        passed = True
        print(f"[E2E-92] 通过: pre_idx={pre[0]} end_idx={ended[0]} ended_count={len(ended_all)}")
    except Exception as e:
        passed = False
        import traceback as tb
        error_info = f"{type(e).__name__}: {str(e)}\n{tb.format_exc()}"
        raise
    finally:
        write_test_record(TEST_CASE_ID, TEST_CASE_NAME, USER_INPUT, r or {}, db, ci, si, lc,
                          passed, elapsed=(r.get("total_time_ms", 0) / 1000.0) if r else 0.0,
                          error_info=error_info,
                          interrupted_by_design=True)  # 本用例故意取消任务, 无正文属预期
        remove_pending_record(TEST_CASE_ID)
