# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 抽取语义/画像块渲染公用 render_item_block, 消除两处逐行重复(DRY)。
# 2026-12-01 opencode - MEM-39: 条目块来源标 ref_kind="item", 与任务块(task)分属两个 id 空间。
"""记忆块渲染公用：把条目列表渲染成带前缀与来源行的 MemoryBlock。"""
from typing import List, Optional

from app.services.memory.models import MemoryBlock, MemoryItem


def render_item_block(items: List[MemoryItem], *, prefix: str, kind: str,
                      scope: Optional[str] = None) -> Optional[MemoryBlock]:
    """把条目渲染成 `前缀 + 每条“- 标题：正文” + 来源行` 的块；空列表返回 None。

    scope 为 None 时取首条实际范围；画像等固定范围场景显式传入。
    """
    if not items:
        return None
    lines = [f"- {it.title}：{it.content}" for it in items]
    refs = [it.id for it in items]
    source_line = "（来源条目 " + "、".join(refs) + "）"
    text = prefix + "\n" + "\n".join(lines) + "\n" + source_line
    return MemoryBlock(
        scope=scope or items[0].scope or "global", kind=kind, text=text,
        source_ref=refs[0], source_refs=refs, ref_kind="item",
        source_time=items[0].recorded_at,
        prefix=prefix + "\n", source_line=source_line,
    )
