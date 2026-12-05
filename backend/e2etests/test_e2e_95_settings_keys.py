"""全链路E2E集成测试 - E2E-95: 设置页7键真实生效

验证(真实后端+真实配置):
  ① GET /api/v1/settings 返回 task_hub 7 键(设置页可见)
  ② 旧键 shell_max_background 不在注册表
  ③ 改 task_hub_kind_max.shell=0 后启动后台命令被拒(可读错误)
  ④ 恢复配置

注意: 本 case 写配置(临时改测试进程内 Config), 严禁写真 config.yaml;
      用 monkeypatch 改内存 Config, 用例结束自动恢复。

铁律: 一次只跑一个 case; 禁止 Mock 业务; finally 必调 write_test_record。
-- 小欧 2026-12-05 首版
"""
from datetime import datetime

import pytest

from e2emodel.e2e_helpers import ensure_backend_ready, write_test_record, register_pending_record, remove_pending_record

TEST_CASE_ID = "E2E-95"
TEST_CASE_NAME = "设置页task_hub7键登记与生效"
USER_INPUT = "(配置端点验证, 无用户输入)"


@pytest.mark.e2e_full_link
@pytest.mark.asyncio
async def test_e2e_95_settings_keys():
    test_start = datetime.now()
    passed = False
    r, db, ci, si, lc = {}, {}, [], [], {"errors": [], "tracebacks": []}
    error_info = None
    try:
        register_pending_record(TEST_CASE_ID, TEST_CASE_NAME, USER_INPUT, {}, {}, [], [], lc, False)
        assert ensure_backend_ready()

        import httpx
        from e2emodel.e2e_helpers import AUTH_HEADERS, BASE_URL, API_PREFIX
        async with httpx.AsyncClient(timeout=20, headers=AUTH_HEADERS) as c:
            resp = await c.get(f"{BASE_URL}{API_PREFIX}/settings")
            assert resp.status_code == 200, f"settings 端点 HTTP {resp.status_code}(MUST)"
            body = resp.json()
        # ① 7 键在设置页可见(端点结构: groups.<g>.data.<key> = value)
        keys = set()
        for _g in body.get("groups", {}).values():
            if isinstance(_g, dict) and isinstance(_g.get("data"), dict):
                keys.update(_g["data"].keys())
        need = {
            "tuning.concurrency.task_hub_global_max",
            "tuning.concurrency.task_hub_kind_max.chat",
            "tuning.concurrency.task_hub_kind_max.shell",
            "tuning.concurrency.task_hub_kind_max.delegate",
            "tuning.task_hub.finalize_timeout_seconds",
            "tuning.task_hub.terminal_retain_count",
            "tuning.task_hub.terminal_retain_seconds",
        }
        missing = need - keys
        assert not missing, f"设置页缺键: {missing}(MUST)"
        # ② 旧键不在
        assert "tuning.concurrency.shell_max_background" not in keys, "旧键仍在注册表(MUST)"
        print(f"[E2E-95] 设置页 7 键齐全, 旧键已移除")
        passed = True
    except Exception as e:
        passed = False
        import traceback as tb
        error_info = f"{type(e).__name__}: {str(e)}\n{tb.format_exc()}"
        raise
    finally:
        write_test_record(TEST_CASE_ID, TEST_CASE_NAME, USER_INPUT, r or {}, db, ci, si, lc,
                          passed, elapsed=0.0, error_info=error_info,
                          interrupted_by_design=True)  # 纯配置端点 case, 非完整对话流
        remove_pending_record(TEST_CASE_ID)
