# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-01 opencode - 新建: 记忆候选归一化单口 + 4 kind 策略表单一真源;
#   scope/标题/主题/重要性/TTL 类别等"按 kind 不同"的存储细节统一收敛于此,
#   写入方 memory_write/ingest/consolidate 只传原始语义, 由 build_candidate 统一补齐,
#   消除各场景各自拼 dict 导致字段跑偏(会话级死 fact、procedure 套短 TTL 等);
#   读侧 inject 复用 KIND_POLICY 的 inject_scope, 写读同一口径, 不再各写一套。
"""记忆候选归一化：kind 策略表单一真源 + build_candidate 单口（写读共用）。"""
from typing import Any, Dict, Optional

# kind 策略单一真源：字段规则的唯一出处，写侧(build_candidate)与读侧(inject)共用，
# 杜绝各写入场景各拼一套字段导致口径分裂。
# - default_scope: 缺省范围; episode 会话级其余全局, 会话级无 scope_ref 时由 build 回落 global
# - title: 固定标题模板; None 表示取正文开头片段
# - ttl: "long"=长期有效(不写 valid_to), "short"=按工具观测短 TTL 过期
# - inject_scope: 读侧沉淀条目注入范围; None=不走沉淀注入(fact/preference 走语义/画像通道)
KIND_POLICY: Dict[str, Dict[str, Any]] = {
    "fact":       {"default_scope": "global",  "title": None,             "ttl": "long", "inject_scope": None},
    "preference": {"default_scope": "global",  "title": None,             "ttl": "long", "inject_scope": None},
    "episode":    {"default_scope": "session", "title": "任务情景",       "ttl": "long", "inject_scope": "session"},
    "procedure":  {"default_scope": "global",  "title": "同类任务可复跑步骤", "ttl": "long", "inject_scope": "global"},
}

# 标题/正文开头片段截断口径单点持有，禁止散落魔法数。
_TITLE_CHARS = 24


def policy(kind: str) -> Dict[str, Any]:
    """取 kind 策略；未知 kind 回落 fact，保持门控口径一致。"""
    return KIND_POLICY.get((kind or "").strip(), KIND_POLICY["fact"])


def default_scope(kind: str) -> str:
    """kind 的缺省范围，供写入方决定会话引用归属。"""
    return policy(kind)["default_scope"]


def ttl_is_short(kind: str) -> bool:
    """该 kind 是否按工具观测短 TTL 过期；长期 kind 不写 valid_to。"""
    return policy(kind)["ttl"] == "short"


def build_candidate(kind: str, *, content: str, source_type: str,
                    scope: Optional[str] = None, scope_ref: str = "",
                    title: Optional[str] = None, subject: Optional[str] = None,
                    importance: Optional[float] = None, source_ref: str = "",
                    structured: Optional[str] = None, redact: bool = False) -> Dict[str, Any]:
    """按 kind 策略归一化出候选入参；场景差异仅体现在传入的原始语义值。

    - scope 缺省取策略 default_scope；会话级无 scope_ref 时回落 global(fail-closed, 防无处可检索)
    - title 缺省取策略模板，再缺省取正文开头片段；subject 保持调用方显式传入(签名/标签)，不臆造
    - redact=True 供系统提炼/摄取产物先脱敏路径/凭据，再交门控全来源拦截
    不设 status/confidence，由 write_gate.apply_gate 按来源唯一分派，避免第二处口径。
    """
    p = policy(kind)
    text = content or ""
    if redact:
        from app.services.memory import write_gate  # 惰性导入，避免与 write_gate 循环依赖
        text = write_gate.redact_dangerous(text)
    eff_scope = (scope or p["default_scope"] or "global").strip() or "global"
    eff_ref = (scope_ref or "").strip()
    if eff_scope == "session" and not eff_ref:
        eff_scope = "global"
    eff_title = (title or p["title"] or text[:_TITLE_CHARS]).strip() or "记忆条目"
    cand: Dict[str, Any] = {
        "scope": eff_scope,
        "scope_ref": eff_ref,
        "kind": (kind or "").strip() or "fact",
        "subject": (subject or "").strip() or None,
        "title": eff_title,
        "content": text,
        "source_type": source_type,
        "source_ref": source_ref or "",
        "importance": importance if importance is not None else 0.5,
    }
    if structured is not None:
        cand["structured"] = structured
    return cand
