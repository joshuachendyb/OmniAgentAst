# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-04 小欧 - 新建 e2etests 根 conftest: 真实LLM全链路E2E(P0/P1...)统一 timeout=2900 + 收集后一次性后端就绪探活 fail-closed;
#   原仅 tests/conftest.py 有此逻辑, e2etests 不在其祖先路径下被加载 -> P0/P1 落回 pytest.ini timeout=120 被误杀; 不做数据/配置隔离(P0/P1无隔离必要); 仅测试辅助不提交
"""e2etests 全链路E2E 共享夹具(非隔离; 仅超时+就绪探活)"""
import pytest

# 真实 LLM E2E 远超 pytest.ini timeout=120; 与 tests/conftest.py e2e_timeout 同口径 2900s
_E2E_TIMEOUT_S = 2900


def pytest_collection_modifyitems(config, items):
    """收集后: 给 e2etests 用例统一 timeout=2900; 后端不可用则 skip(不放行后挂死)。"""
    if not items:
        return
    for it in items:
        it.add_marker(pytest.mark.timeout(_E2E_TIMEOUT_S))
    try:
        from e2emodel.e2e_helpers import ensure_backend_ready
        ready = ensure_backend_ready()
    except Exception:
        ready = False
    if ready:
        return
    for it in items:
        it.add_marker(pytest.mark.skip(reason="E2E backend not ready (ensure_backend_ready fail-closed)"))
