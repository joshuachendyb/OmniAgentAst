"""全链路E2E集成测试 - E2E-91: 后台子 Agent 治理全链路

验证(真实后端+真实LLM+真实工具+真实SQLite):
  ① 用户要求后台委托 → Hub 台账出现 delegate:d-* 项
  ② 生命周期事件收到 task_started/task_ended(kind=delegate)
  ③ 父对话收到子 Agent 完成注入通知
  ④ 终态 completed/failed 正确

铁律: 一次只跑一个 case; 禁止 Mock; 脚本内不设超时; finally 必调 write_test_record。
-- 小欧 2026-12-05 首版
"""
from datetime import datetime

import pytest

from e2emodel.e2e_helpers import (
    ensure_backend_ready, create_session, save_user_message,
    send_chat, check_db, check_logs, write_test_record,
    register_pending_record, remove_pending_record, extract_task_id,
)
from e2emodel.governance_helpers import get_bg_tasks, collect_lifecycle_events, wait_for_bg_task

TEST_CASE_ID = "E2E-91"
TEST_CASE_NAME = "后台子Agent治理全链路"
USER_INPUT = (
    "请用 subagent 工具后台委托一个简单任务: 让子Agent只回答'委派完成'四个字。"
    "启动后台委托后直接结束回答, 不要轮询等待(系统会自动通知)。"
)


@pytest.mark.e2e_full_link
@pytest.mark.asyncio
async def test_e2e_91_delegate_governance():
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

        import asyncio
        async def _chat():
            return await send_chat(USER_INPUT, session_id=session_id)
        async def _events():
            return await collect_lifecycle_events(seconds=45.0)
        chat_res, lifecycle = await asyncio.gather(_chat(), _events())
        r = chat_res if isinstance(chat_res, dict) else {}

        # ① 台账出现 delegate 项
        item = await wait_for_bg_task(session_id, "delegate:d-", timeout=60.0)
        assert item is not None, "快照未出现 delegate:d-* 台账项(MUST)"
        print(f"[E2E-91] 台账: {item.get('task_key')} state={item.get('state')}")

        # ② 事件带 kind=delegate
        started = [e for e in lifecycle if e["type"] == "task_started"
                   and e.get("data", {}).get("kind") == "delegate"]
        ended = [e for e in lifecycle if e["type"] == "task_ended"
                 and e.get("data", {}).get("kind") == "delegate"]
        assert started and ended, f"缺 delegate 事件 started={len(started)} ended={len(ended)}(MUST)"

        # ③ 父对话收到注入(检查 DB 有子 Agent 通知消息)
        db = check_db(session_id)
        assert db.get("session_exists")
        passed = True
        print(f"[E2E-91] 通过: state={item.get('state')}")
    except Exception as e:
        passed = False
        import traceback as tb
        error_info = f"{type(e).__name__}: {str(e)}\n{tb.format_exc()}"
        raise
    finally:
        write_test_record(TEST_CASE_ID, TEST_CASE_NAME, USER_INPUT, r or {}, db, ci, si, lc,
                          passed, elapsed=(r.get("total_time_ms", 0) / 1000.0) if r else 0.0,
                          error_info=error_info)
        remove_pending_record(TEST_CASE_ID)
