# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-14 小欧 - 新建: 两槽条目 {name?, value} 的唯一构造/读取/校验口。
#   result 与 runtime 共用同一条目规则, 中文名与顺序由后端组装, 前端零映射只渲染。
# 2026-12-16 小欧 - 删零消费的 value_of; 抽 validate_entry 单条校验, validate_entries 与 Hub 共用同一执法口
"""task_payload — 任务载荷条目的唯一构造与校验口。

条目 = {"name"?: 非空 str, "value": 任意 JSON}:
- name 只是显示标记(有则 UI 可渲染), 不限制用途; 逻辑读取一律 entry["value"]。
- 同一语义只留一处: 两槽都会产出的值只放语义归属正确的一处, 另一处省略而非复制。
"""
from typing import Any, Dict

Entry = Dict[str, Any]


def field(name: str, value: Any) -> Entry:
    """带显示名的条目(UI 可渲染)。name 非空。"""
    return {"name": name, "value": value}


def plain(value: Any) -> Entry:
    """无显示名的条目(仅逻辑消费)。"""
    return {"value": value}


def validate_entry(entry: Any) -> bool:
    """单条目校验: dict 且含 value, name 若在须为非空 str。"""
    if not isinstance(entry, dict) or "value" not in entry:
        return False
    name = entry.get("name")
    return name is None or (isinstance(name, str) and bool(name))


def validate_entries(slot: Any) -> bool:
    """条目表校验: 每条过 validate_entry。空表合法。"""
    return isinstance(slot, dict) and all(validate_entry(e) for e in slot.values())


__all__ = ["Entry", "field", "plain", "validate_entry", "validate_entries"]
