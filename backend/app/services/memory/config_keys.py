# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-29 小欧 - 新建: 记忆配置键常量与默认值唯一持有处(对齐设置注册表);
#   读取统一经 _get(), 显式传默认值以规避 Config.get 未注册键返回 None(settings_registry 默认值不自动合并)。
# 2026-11-30 小欧 - 二期: 增 ttl_days/tool_observed_ttl_days 读取(长期 TTL 与工具观测短 TTL)。
# 2026-11-30 小欧 - 补齐频次提升门槛读取(write_gate.min_hits), 使隐含偏好按出现次数提升可配置。
# 2026-11-30 小欧 - 修正默认值注释: 二期键已登记 settings_registry, 去掉"尚未登记"的失真说明。
# 2026-11-30 小欧 - 三期: 补巩固作业开关/周期/半衰期/归档阈值配置键读取, 默认值单点持有。
# 2026-11-30 小欧 - 三期增强: 补向量开关/模型路径/两跳开关配置键读取, 默认关闭。
# 2026-11-30 小欧 - 复核清理注释中的非技术标记。
# 2026-12-01 opencode - 新增收尾抽取三键(LLM开关/超时/条数上限), 默认单点持有。

# 2026-12-01 opencode - 修复半成品改名断裂: episode_lookback_days→episodic_lookback_days(常量 MEMORY_EPISODIC_*),
#   profile_enabled→preference_enabled(key memory.preference.enabled), 与结局/偏好语义统一。

"""记忆系统配置键与默认值（唯一解析点，逻辑代码禁止散落字面量）。"""
from typing import Any, Dict

# ---- 一期默认值（与 settings_registry 逐项相等）----
MEMORY_ENABLED_DEFAULT = False
MEMORY_BUDGET_GLOBAL_DEFAULT = 400
MEMORY_BUDGET_PROJECT_DEFAULT = 600
MEMORY_BUDGET_SESSION_DEFAULT = 400
MEMORY_TOTAL_BUDGET_DEFAULT = 2200
MEMORY_SIGNATURE_CANDIDATES_DEFAULT = 20
MEMORY_TOP_K_DEFAULT = 3
MEMORY_EPISODIC_LOOKBACK_DAYS_DEFAULT = 30
MEMORY_PROCEDURAL_MAX_STEPS_DEFAULT = 8

# ---- 二期默认值（已登记 settings_registry，下列常量须与 registry 逐项相等；读取经 _get 兜底）----
MEMORY_INGEST_LLM_ENABLED_DEFAULT = True
MEMORY_INGEST_LLM_TIMEOUT_SECONDS_DEFAULT = 20
MEMORY_INGEST_MAX_ITEMS_DEFAULT = 5
MEMORY_TTL_DAYS_DEFAULT = 90
MEMORY_TOOL_OBSERVED_TTL_DAYS_DEFAULT = 7
MEMORY_SEMANTIC_ENABLED_DEFAULT = False
MEMORY_PREFERENCE_ENABLED_DEFAULT = False
MEMORY_WRITE_GATE_MIN_HITS_DEFAULT = 3

# ---- 三期巩固作业默认值（已登记 settings_registry，读取经 _get 兜底）----
MEMORY_CONSOLIDATE_ENABLED_DEFAULT = False
MEMORY_CONSOLIDATE_INTERVAL_MINUTES_DEFAULT = 60
MEMORY_CONSOLIDATE_HALF_LIFE_DAYS_DEFAULT = 30
MEMORY_CONSOLIDATE_ARCHIVE_BELOW_DEFAULT = 0.2

# ---- 三期可选增强默认值（默认关闭，关闭时零影响）----
MEMORY_ENHANCE_VECTOR_ENABLED_DEFAULT = False
MEMORY_ENHANCE_GRAPH_ENABLED_DEFAULT = False

# ---- 二期打分权重（打分公式初值，权重走配置不写死）----
MEMORY_SCORE_LEXICAL_DEFAULT = 0.40
MEMORY_SCORE_RECENCY_DEFAULT = 0.20
MEMORY_SCORE_IMPORTANCE_DEFAULT = 0.15
MEMORY_SCORE_USAGE_DEFAULT = 0.10
MEMORY_SCORE_RELATEDNESS_DEFAULT = 0.10
MEMORY_SCORE_SCOPE_MATCH_DEFAULT = 0.05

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


def episodic_lookback_days() -> int:
    raw = _as_int(_get("memory.episodic.lookback_days", MEMORY_EPISODIC_LOOKBACK_DAYS_DEFAULT),
                  MEMORY_EPISODIC_LOOKBACK_DAYS_DEFAULT)
    return raw if raw >= 1 else MEMORY_EPISODIC_LOOKBACK_DAYS_DEFAULT


def procedural_max_steps() -> int:
    raw = _as_int(_get("memory.procedural.max_steps", MEMORY_PROCEDURAL_MAX_STEPS_DEFAULT),
                  MEMORY_PROCEDURAL_MAX_STEPS_DEFAULT)
    return raw if raw >= 1 else MEMORY_PROCEDURAL_MAX_STEPS_DEFAULT


def ttl_days() -> int:
    raw = _as_int(_get("memory.ttl_days", MEMORY_TTL_DAYS_DEFAULT), MEMORY_TTL_DAYS_DEFAULT)
    return raw if raw >= 1 else MEMORY_TTL_DAYS_DEFAULT


def tool_observed_ttl_days() -> int:
    raw = _as_int(_get("memory.tool_observed.ttl_days", MEMORY_TOOL_OBSERVED_TTL_DAYS_DEFAULT),
                  MEMORY_TOOL_OBSERVED_TTL_DAYS_DEFAULT)
    return raw if raw >= 1 else MEMORY_TOOL_OBSERVED_TTL_DAYS_DEFAULT


def semantic_enabled() -> bool:
    return _as_bool(_get("memory.semantic.enabled", MEMORY_SEMANTIC_ENABLED_DEFAULT),
                    MEMORY_SEMANTIC_ENABLED_DEFAULT)


def preference_enabled() -> bool:
    return _as_bool(_get("memory.preference.enabled", MEMORY_PREFERENCE_ENABLED_DEFAULT),
                    MEMORY_PREFERENCE_ENABLED_DEFAULT)


def write_gate_min_hits() -> int:
    """隐含偏好提升为生效记忆所需的最少出现次数（含当次）；非法值回退默认。"""
    raw = _as_int(_get("memory.write_gate.min_hits", MEMORY_WRITE_GATE_MIN_HITS_DEFAULT),
                  MEMORY_WRITE_GATE_MIN_HITS_DEFAULT)
    return raw if raw >= 2 else MEMORY_WRITE_GATE_MIN_HITS_DEFAULT


def ingest_llm_enabled() -> bool:
    """任务收尾是否用 LLM 抽取记忆候选；关闭时仅做规则化抽取。"""
    return _as_bool(_get("memory.ingest.llm_enabled", MEMORY_INGEST_LLM_ENABLED_DEFAULT),
                    MEMORY_INGEST_LLM_ENABLED_DEFAULT)


def ingest_llm_timeout_seconds() -> int:
    """收尾 LLM 抽取的最长等待，超时降级为仅规则化抽取。"""
    raw = _as_int(
        _get("memory.ingest.llm_timeout_seconds", MEMORY_INGEST_LLM_TIMEOUT_SECONDS_DEFAULT),
        MEMORY_INGEST_LLM_TIMEOUT_SECONDS_DEFAULT)
    # 下限与 settings_registry 的 range_=[5,120] 同源，禁止两套边界漂移。
    return raw if raw >= 5 else MEMORY_INGEST_LLM_TIMEOUT_SECONDS_DEFAULT


def ingest_max_items() -> int:
    """单次收尾最多入库的抽取候选数，防一次任务灌入过多记忆。"""
    raw = _as_int(_get("memory.ingest.max_items", MEMORY_INGEST_MAX_ITEMS_DEFAULT),
                  MEMORY_INGEST_MAX_ITEMS_DEFAULT)
    return raw if raw >= 1 else MEMORY_INGEST_MAX_ITEMS_DEFAULT


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def score_weights() -> Dict[str, float]:
    """二期检索打分权重：全部走配置，单项非法值回退默认。"""
    return {
        "lexical": _as_float(_get("memory.score.lexical", MEMORY_SCORE_LEXICAL_DEFAULT), MEMORY_SCORE_LEXICAL_DEFAULT),
        "recency": _as_float(_get("memory.score.recency", MEMORY_SCORE_RECENCY_DEFAULT), MEMORY_SCORE_RECENCY_DEFAULT),
        "importance": _as_float(_get("memory.score.importance", MEMORY_SCORE_IMPORTANCE_DEFAULT), MEMORY_SCORE_IMPORTANCE_DEFAULT),
        "usage": _as_float(_get("memory.score.usage", MEMORY_SCORE_USAGE_DEFAULT), MEMORY_SCORE_USAGE_DEFAULT),
        "relatedness": _as_float(_get("memory.score.relatedness", MEMORY_SCORE_RELATEDNESS_DEFAULT), MEMORY_SCORE_RELATEDNESS_DEFAULT),
        "scope_match": _as_float(_get("memory.score.scope_match", MEMORY_SCORE_SCOPE_MATCH_DEFAULT), MEMORY_SCORE_SCOPE_MATCH_DEFAULT),
    }


def consolidate_enabled() -> bool:
    return _as_bool(_get("memory.consolidate.enabled", MEMORY_CONSOLIDATE_ENABLED_DEFAULT),
                    MEMORY_CONSOLIDATE_ENABLED_DEFAULT)


def consolidate_interval_minutes() -> int:
    raw = _as_int(
        _get("memory.consolidate.interval_minutes", MEMORY_CONSOLIDATE_INTERVAL_MINUTES_DEFAULT),
        MEMORY_CONSOLIDATE_INTERVAL_MINUTES_DEFAULT)
    return raw if raw >= 1 else MEMORY_CONSOLIDATE_INTERVAL_MINUTES_DEFAULT


def consolidate_half_life_days() -> int:
    raw = _as_int(
        _get("memory.consolidate.half_life_days", MEMORY_CONSOLIDATE_HALF_LIFE_DAYS_DEFAULT),
        MEMORY_CONSOLIDATE_HALF_LIFE_DAYS_DEFAULT)
    return raw if raw >= 1 else MEMORY_CONSOLIDATE_HALF_LIFE_DAYS_DEFAULT


def consolidate_archive_below() -> float:
    return _as_float(
        _get("memory.consolidate.archive_below", MEMORY_CONSOLIDATE_ARCHIVE_BELOW_DEFAULT),
        MEMORY_CONSOLIDATE_ARCHIVE_BELOW_DEFAULT)


def enhance_vector_enabled() -> bool:
    return _as_bool(_get("memory.enhance.vector.enabled", MEMORY_ENHANCE_VECTOR_ENABLED_DEFAULT),
                    MEMORY_ENHANCE_VECTOR_ENABLED_DEFAULT)


def enhance_graph_enabled() -> bool:
    return _as_bool(_get("memory.enhance.graph.enabled", MEMORY_ENHANCE_GRAPH_ENABLED_DEFAULT),
                    MEMORY_ENHANCE_GRAPH_ENABLED_DEFAULT)
