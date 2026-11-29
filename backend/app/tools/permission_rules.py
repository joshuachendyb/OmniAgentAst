# -*- coding: utf-8 -*-
"""permission_rules — 声明式权限 ruleset 判定（对齐 OpenCode permission.ts）— 小欧 2026-11-29

语义（与 OpenCode 一致）：
- Wildcard.match：* → .*，? → .，路径分隔符 \\ 归一为 /，全串匹配
- evaluate(action, resource, rules)：findLast 后匹配优先；无命中默认 ask
- check(action, resources, rules)：deny 绝对优先（任一资源命中 deny 即 deny）；其余任一 ask 则 ask，否则 allow；
  无规则时默认 allow（子 Agent 无 ruleset 时维持既有工具集边界，不额外收紧）

子 Agent 无交互出口，ask 由调用方按 deny 处理（与既有「拒绝需确认工具」一致）。
"""
import re
from typing import Dict, List

Rule = Dict[str, str]
Ruleset = List[Rule]


def wildcard_match(value: str, pattern: str) -> bool:
    """通配匹配：*→任意串，?→单字符，\\ 归一为 /，全串匹配 — 小欧 2026-11-29"""
    normalized = str(value).replace("\\", "/")
    escaped = re.sub(r"[.+^${}()|\[\]]", r"\\\g<0>", str(pattern).replace("\\", "/"))
    escaped = escaped.replace("*", ".*").replace("?", ".")
    if escaped.endswith(" .*"):
        escaped = escaped[:-3] + "( .*)?"
    return re.match("^" + escaped + "$", normalized, re.S | re.I) is not None


def evaluate(action: str, resource: str, rules: Ruleset) -> str:
    """单资源判定：findLast 后匹配优先，无命中默认 ask — 小欧 2026-11-29"""
    matched = None
    for rule in rules:
        if wildcard_match(action, rule.get("action", "")) and wildcard_match(resource, rule.get("resource", "")):
            matched = rule
    return matched.get("effect", "ask") if matched else "ask"


def check(action: str, resources: List[str], rules: Ruleset) -> str:
    """多资源总判定：deny 绝对优先 > ask > allow；无规则默认 allow — 小欧 2026-11-29"""
    if not rules:
        return "allow"
    effects = [evaluate(action, r, rules) for r in resources]
    if "deny" in effects:
        return "deny"
    if "ask" in effects:
        return "ask"
    return "allow"


__all__ = ["wildcard_match", "evaluate", "check"]
