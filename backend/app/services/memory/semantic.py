# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 语义记忆读取与渲染(recall_facts/render_semantic_block);
#   默认关(memory.semantic.enabled), 走 retrieve 同一检索入口, 命中才灌, 未命中返回空。
# 2026-11-30 小欧 - fact 类型下推检索层(不再检索后过滤); 块 scope 取条目实际范围,
#   由注入层按 scope 分组渲染, 不再把会话/项目事实算进 global 配额。
# 2026-11-30 小欧 - 复核清理注释中的非技术标记。
"""语义记忆（二期）：事实类条目读取与 [语义记忆] 块渲染。"""
import logging
from typing import List, Optional

from app.services.memory import config_keys, retrieve
from app.services.memory.models import MemoryBlock, MemoryItem
from app.services.memory.render import render_item_block

logger = logging.getLogger(__name__)

_SEMANTIC_PREFIX = "[语义记忆] 与本任务相关的历史事实（历史参考，与当前状态冲突时以当前为准）："


def recall_facts(conn, *, keyword: str = "", scope_ref: Optional[str] = None,
                 top_k: Optional[int] = None) -> List[MemoryItem]:
    """按关键词检索事实类条目（kind=fact）；无关键词不灌（检索命中才灌）。"""
    keyword = (keyword or "").strip()
    if not keyword:
        return []
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    try:
        hits = retrieve.search(conn, keyword, scope_ref=scope_ref, kind="fact", top_k=_top_k)
    except Exception as e:  # noqa: BLE001 - 检索失败降级为空
        logger.warning(f"[memory] 语义记忆检索失败, 降级: {type(e).__name__}: {e!r}")
        return []
    return hits


def render_semantic_block(items: List[MemoryItem]) -> Optional[MemoryBlock]:
    """把事实条目渲染成 [语义记忆] 块；无命中返回 None。"""
    return render_item_block(items, prefix=_SEMANTIC_PREFIX, kind="fact")
