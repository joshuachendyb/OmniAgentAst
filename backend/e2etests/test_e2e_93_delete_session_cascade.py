"""全链路E2E集成测试 - E2E-93: 删会话级联收后台孤儿

验证(真实后端+真实LLM+真实工具+真实SQLite):
  会话里先跑完 chat 任务但留下仍在运行的后台 shell → 删除会话 →
  ① Hub 快照中该会话名下 shell 不再 running(被会话级取消)
  ② DB 会话已软删

铁律: 一次只跑一个 case; 禁止 Mock; 脚本内不设超时; finally 必调 write_test_record。
-- 小欧 2026-12-05 首版
"""
from datetime import datetime

import pytest

from e2emodel.e2e_helpers import (
    ensure_backend_ready, create_session, save_user_message,
    send_chat, check_db, check_logs, write_test_record,
    register_pending_record, remove_pending_record,
)
from e2emodel.governance_helpers import get_bg_tasks, delete_session, wait_for_bg_task

TEST_CASE_ID = "E2E-93"
TEST_CASE_NAME = "删会话级联收后台孤儿shell"
USER_INPUT = (
    "请用 bash 工具后台执行: ping -n 30 127.0.0.1 输出到 E:\\test_dir\\e2e_gov93.log。"
    "启动后立即结束回答, 不要等待它完成(系统会自动通知)。"
)


@pytest.mark.e2e_full_link
@pytest.mark.asyncio
async def test_e2e_93_delete_session_cascade():
    test_start = datetime.now()
    passed = False
    r, db, ci, si, lc = {}, {}, [], [], {"errors": [], "tracebacks": []}
    error_info = None
    session_id = None
    try:
        register_pending_record(TEST_CASE_ID, TEST_CASE_NAME, USER_INPUT, {}, {}, [], [], lc, False)
        assert ensure_backend_ready()
        session_id = await create_session()
        assert session_id
        await save_user_message(session_id, USER_INPUT)
        r = await send_chat(USER_INPUT, session_id=session_id)
        print(f"[E2E-93] chat done session={session_id}")

        # 等后台 shell 台账项出现且 running
        item = await wait_for_bg_task(session_id, "shell:bgsh_", timeout=90.0)
        assert item is not None, "未出现后台 shell 台账项(MUST)"
        print(f"[E2E-93] 台账: {item.get('task_key')} state={item.get('state')}")

        # 删会话
        ok = await delete_session(session_id)
        assert ok, f"删会话失败: {session_id}(MUST)"

        # 轮询: 该会话名下 shell 不再 running
        import asyncio
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 30
        gone = False
        while loop.time() < deadline:
            snap = await get_bg_tasks(session_id, include_terminal=True)
            active = [i for i in snap.get("items", [])
                      if i.get("task_key", "").startswith("shell:bgsh_")
                      and i.get("state") in ("running", "paused")]
            if not active:
                gone = True
                break
            await asyncio.sleep(1)
        assert gone, "删会话后 shell 仍 running(孤儿未收)(MUST)"

        db = check_db(session_id)
        assert not db.get("session_exists", True) or db.get("is_deleted"), "会话未软删(MUST)"
        passed = True
        print("[E2E-93] 通过: 删会话后台 shell 已收敛")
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
