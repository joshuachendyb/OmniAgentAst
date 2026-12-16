# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-14 小欧 - 新建: 两槽条目 {name?, value} 的唯一构造/读取/校验口。
#   result 与 runtime 共用同一条目规则, 中文名与顺序由后端组装, 前端零映射只渲染。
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


def value_of(entry: Any) -> Any:
    """条目取值; 非条目(None/裸值)原样返回, 读取点不抛。"""
    if isinstance(entry, dict) and "value" in entry:
        return entry["value"]
    return entry


def validate_entries(slot: Any) -> bool:
    """条目表校验: 每条为 dict 且含 value, name 若在须为非空 str。空表合法。"""
    if not isinstance(slot, dict):
        return False
    for entry in slot.values():
        if not isinstance(entry, dict) or "value" not in entry:
            return False
        name = entry.get("name")
        if name is not None and (not isinstance(name, str) or not name):
            return False
    return True


__all__ = ["Entry", "field", "plain", "value_of", "validate_entries"]
