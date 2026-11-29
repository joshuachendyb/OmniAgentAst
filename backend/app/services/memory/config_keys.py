# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-29 小欧 - 新建: 记忆配置键常量与默认值唯一持有处(对齐 [63] 7.1.2);
#   读取统一经 _get(), 显式传默认值以规避 Config.get 未注册键返回 None(settings_registry 默认值不自动合并)。
"""记忆系统配置键与默认值（唯一解析点，逻辑代码禁止散落字面量）。"""
from typing import Any

# ---- 一期默认值（与 settings_registry 逐项相等）----
MEMORY_ENABLED_DEFAULT = False
MEMORY_BUDGET_GLOBAL_DEFAULT = 400
MEMORY_BUDGET_PROJECT_DEFAULT = 600
MEMORY_BUDGET_SESSION_DEFAULT = 400
MEMORY_TOTAL_BUDGET_DEFAULT = 2200
MEMORY_SIGNATURE_CANDIDATES_DEFAULT = 20
MEMORY_TOP_K_DEFAULT = 3
MEMORY_EPISODE_LOOKBACK_DAYS_DEFAULT = 30
MEMORY_PROCEDURAL_MAX_STEPS_DEFAULT = 8

# 锚定检索候选硬上限：超出即夹紧，防个别配置放大成全表拉取。
MEMORY_SIGNATURE_CANDIDATES_HARD_CAP = 50


def _get(key: str, default: Any) -> Any:
    """读配置（惰性 import，避免包级循环）；异常/缺键一律回退默认值。"""
    try:
        from app.config import get_config
        return get_config().get(key, default)
    except Exception:
        return default


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    if value is None:
        return default
    return bool(value)


def memory_enabled() -> bool:
    return _as_bool(_get("memory.enabled", MEMORY_ENABLED_DEFAULT), MEMORY_ENABLED_DEFAULT)


def budget_global() -> int:
    return _as_int(_get("memory.budget.global", MEMORY_BUDGET_GLOBAL_DEFAULT), MEMORY_BUDGET_GLOBAL_DEFAULT)


def budget_project() -> int:
    return _as_int(_get("memory.budget.project", MEMORY_BUDGET_PROJECT_DEFAULT), MEMORY_BUDGET_PROJECT_DEFAULT)


def budget_session() -> int:
    return _as_int(_get("memory.budget.session", MEMORY_BUDGET_SESSION_DEFAULT), MEMORY_BUDGET_SESSION_DEFAULT)


def total_budget() -> int:
    return _as_int(_get("memory.total_budget", MEMORY_TOTAL_BUDGET_DEFAULT), MEMORY_TOTAL_BUDGET_DEFAULT)


def signature_candidates() -> int:
    """返回锚定候选上限，已按硬上限夹紧。"""
    raw = _as_int(_get("memory.signature.candidates", MEMORY_SIGNATURE_CANDIDATES_DEFAULT),
                  MEMORY_SIGNATURE_CANDIDATES_DEFAULT)
    if raw < 1:
        raw = MEMORY_SIGNATURE_CANDIDATES_DEFAULT
    return min(raw, MEMORY_SIGNATURE_CANDIDATES_HARD_CAP)


def top_k() -> int:
    raw = _as_int(_get("memory.top_k", MEMORY_TOP_K_DEFAULT), MEMORY_TOP_K_DEFAULT)
    return raw if raw >= 1 else MEMORY_TOP_K_DEFAULT


def episode_lookback_days() -> int:
    raw = _as_int(_get("memory.episode.lookback_days", MEMORY_EPISODE_LOOKBACK_DAYS_DEFAULT),
                  MEMORY_EPISODE_LOOKBACK_DAYS_DEFAULT)
    return raw if raw >= 1 else MEMORY_EPISODE_LOOKBACK_DAYS_DEFAULT


def procedural_max_steps() -> int:
    raw = _as_int(_get("memory.procedural.max_steps", MEMORY_PROCEDURAL_MAX_STEPS_DEFAULT),
                  MEMORY_PROCEDURAL_MAX_STEPS_DEFAULT)
    return raw if raw >= 1 else MEMORY_PROCEDURAL_MAX_STEPS_DEFAULT
