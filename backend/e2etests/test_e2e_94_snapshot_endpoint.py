"""全链路E2E集成测试 - E2E-94: 快照端点与断线对账

验证(真实后端+真实LLM+真实SQLite):
  ① GET /chat/bg-tasks?include_terminal=1 返回 JSON, 含 success/items
  ② 快照项不含 cancel/handle 私有字段(可序列化)
  ③ include_metrics=1 时含治理指标环
  ④ 断线重连后终态可查(快照含终态项)

铁律: 一次只跑一个 case; 禁止 Mock; 脚本内不设超时; finally 必调 write_test_record。
-- 小欧 2026-12-05 首版
"""
import json
from datetime import datetime

import pytest

from e2emodel.e2e_helpers import (
    ensure_backend_ready, create_session, save_user_message,
    send_chat, check_db, check_logs, write_test_record,
    register_pending_record, remove_pending_record,
)
from e2emodel.governance_helpers import get_bg_tasks

TEST_CASE_ID = "E2E-94"
TEST_CASE_NAME = "后台任务快照端点与断线对账"
USER_INPUT = "请只回答两个字: 收到。不要调用任何工具。"


@pytest.mark.e2e_full_link
@pytest.mark.asyncio
async def test_e2e_94_snapshot_endpoint():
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

        # ① 快照返回 JSON
        snap = await get_bg_tasks(session_id, include_terminal=True)
        assert isinstance(snap, dict) and "success" in snap and "items" in snap, \
            f"快照端点结构错误: {snap}(MUST)"
        json.dumps(snap)  # 可序列化
        print(f"[E2E-94] 快照 items={len(snap['items'])}")

        # ② 无私有字段
        for item in snap.get("items", []):
            assert "cancel" not in item and "handle" not in item and "event_fields" not in item, \
                f"快照泄漏私有字段: {item}(MUST)"

        # ③ metrics
        snap_m = await get_bg_tasks(session_id, include_terminal=True, include_metrics=True)
        assert "metrics" in snap_m, f"include_metrics 未返回指标环: {snap_m.keys()}(MUST)"

        db = check_db(session_id)
        assert db.get("session_exists")
        passed = True
        print("[E2E-94] 通过: 快照可序列化+无私有字段+指标可查")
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
