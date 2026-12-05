"""全链路E2E集成测试 - E2E-90: 后台 shell 治理全链路

验证(真实后端+真实LLM+真实工具+真实SQLite):
  ① 用户消息让 LLM 调 background shell → Hub 台账出现 shell:bgsh_* 项
  ② 生命周期事件流收到 task_started(kind=shell) 与 task_ended(kind=shell)
  ③ task_ended 带 rc 与 owner 语义 task_id
  ④ 快照端点 GET /chat/bg-tasks 不含 cancel/handle 私有字段

铁律: 一次只跑一个 case; 禁止 Mock; 脚本内不设超时(调用侧 --timeout 管理);
      finally 必调 write_test_record。

-- 小欧 2026-12-05 首版
"""
import asyncio
from datetime import datetime

import pytest

from e2emodel.e2e_helpers import (
    ensure_backend_ready, create_session, save_user_message,
    send_chat, check_db, check_logs, write_test_record,
    register_pending_record, remove_pending_record,
    extract_task_id,
)
from e2emodel.governance_helpers import (
    get_bg_tasks, collect_lifecycle_events, wait_for_bg_task,
)

TEST_CASE_ID = "E2E-90"
TEST_CASE_NAME = "后台 shell 治理全链路(台账+事件kind+快照)"
USER_INPUT = (
    "请用 bash 工具后台执行一条命令: 在 E:\\test_dir 目录下创建文件 e2e_gov90.txt, "
    "内容写 'governance-ok'。启动后台命令后直接结束回答, 不要轮询等待(系统会自动通知)。"
)


@pytest.mark.e2e_full_link
@pytest.mark.asyncio
async def test_e2e_90_shell_governance_full_link():
    test_start = datetime.now()
    passed = False
    r, db, ci, si, lc = {}, {}, [], [], {"errors": [], "tracebacks": []}
    error_info = None
    session_id = None
    shell_items = []
    lifecycle = []
    try:
        register_pending_record(TEST_CASE_ID, TEST_CASE_NAME, USER_INPUT, {}, {}, [], [], lc, False)
        assert ensure_backend_ready(), "后端未启动(需指向 worktree 新后端 BACKEND_PORT)"

        session_id = await create_session()
        assert session_id, "创建 session 失败"
        uid = await save_user_message(session_id, USER_INPUT)
        assert uid is not None

        # 并行: 发消息(真实 LLM 调后台 shell) + 订阅生命周期事件
        async def _run_chat():
            return await send_chat(USER_INPUT, session_id=session_id)
        async def _watch_events():
            return await collect_lifecycle_events(seconds=45.0)

        chat_res, lifecycle = await asyncio.gather(_run_chat(), _watch_events())
        r = chat_res if isinstance(chat_res, dict) else {}
        task_id = extract_task_id(r) or r.get("task_id")
        print(f"[E2E-90] chat task={task_id}, session={session_id}")

        # ① 台账出现后台 shell 项(轮询快照)
        shell_item = await wait_for_bg_task(session_id, "shell:bgsh_", timeout=60.0)
        assert shell_item is not None, "快照未出现 shell:bgsh_* 台账项(MUST)"
        shell_items = [shell_item]
        print(f"[E2E-90] 台账项: {shell_item.get('task_key')} state={shell_item.get('state')}")

        # ② 事件流收到 shell 的 started/ended 且带 kind
        started = [e for e in lifecycle if e["type"] == "task_started"
                   and e.get("data", {}).get("kind") == "shell"]
        ended = [e for e in lifecycle if e["type"] == "task_ended"
                 and e.get("data", {}).get("kind") == "shell"]
        assert started, "生命周期事件缺 task_started(kind=shell)(MUST)"
        assert ended, "生命周期事件缺 task_ended(kind=shell)(MUST)"

        # ③ task_ended 带 rc 与 owner 语义
        end_data = ended[-1].get("data", {})
        assert "rc" in end_data, "shell task_ended 缺 rc(MUST)"
        assert end_data.get("owner_task_id") or end_data.get("task_id"), \
            "shell 事件缺 owner 语义(MUST)"

        # ④ 快照不含私有字段
        snap = await get_bg_tasks(session_id, include_terminal=True)
        for item in snap.get("items", []):
            assert "cancel" not in item and "handle" not in item, \
                "快照泄漏 cancel/handle 私有字段(MUST)"

        db = check_db(session_id)
        assert db.get("session_exists"), "会话必须存在(MUST)"
        lc = check_logs(test_start, session_id)
        assert not lc.get("tracebacks"), f"日志有Traceback(MUST): {lc.get('tracebacks')}"
        passed = True
        print(f"[E2E-90] 通过: started={len(started)} ended={len(ended)} rc={end_data.get('rc')}")
    except Exception as e:
        passed = False
        import traceback as tb
        error_info = f"{type(e).__name__}: {str(e)}\n{tb.format_exc()}"
        raise
    finally:
        write_test_record(
            TEST_CASE_ID, TEST_CASE_NAME, USER_INPUT,
            r or {}, db, ci, si, lc, passed,
            elapsed=(r.get("total_time_ms", 0) / 1000.0) if r else 0.0,
            error_info=error_info,
        )
        remove_pending_record(TEST_CASE_ID)
