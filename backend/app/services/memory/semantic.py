# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 语义记忆读取与渲染(recall_facts/render_semantic_block);
#   默认关(memory.semantic.enabled), 走 retrieve 同一检索入口, 命中才灌, 未命中返回空。
# 2026-11-30 小欧 - fact 类型下推检索层(不再检索后过滤); 块 scope 取条目实际范围,
#   由注入层按 scope 分组渲染, 不再把会话/项目事实算进 global 配额。
# 2026-11-30 小欧 - 复核清理注释中的非技术标记。
# 2026-12-01 opencode - 去掉"必须关键词命中"的硬门槛, 无关键词或检索未命中时
#   按 base_filter 范围/双时态 + 长期 TTL 依 importance/记录时间有界兜底召回。
# 2026-12-01 opencode - kind 标识符对齐业界四分: 检索/兜底/渲染的 "fact" 统一改 "semantic"。

# 2026-12-01 opencode - recall_facts→recall_semantic, 与 semantic=语义事实 命名统一。

# 2026-12-01 opencode - 私有兜底函数 _facts_by_importance→_semantic_by_importance, 与 semantic=语义条目命名统一。


"""语义记忆（二期）：事实类条目读取与 [语义记忆] 块渲染。"""
import logging
from datetime import datetime, timedelta
from typing import List, Optional

from app.services.memory import config_keys, retrieve, store
from app.services.memory.models import MemoryBlock, MemoryItem
from app.services.memory.render import render_item_block

logger = logging.getLogger(__name__)

_SEMANTIC_PREFIX = "[语义记忆] 与本任务相关的历史事实（历史参考，与当前状态冲突时以当前为准）："


def _semantic_by_importance(conn, *, scope_ref: Optional[str],
                         top_k: int) -> List[MemoryItem]:
    """无关键词兜底：按范围+长期 TTL 取当前有效语义条目，依重要性/记录时间有界召回。"""
    where, args = store.base_filter(None, scope_ref, "semantic")
    threshold = (datetime.now() - timedelta(days=config_keys.ttl_days())).isoformat()
    try:
        rows = conn.execute(
            f"SELECT * FROM memory_items WHERE {where}"
            " AND (recorded_at >= ? OR (last_used_at IS NOT NULL AND last_used_at >= ?))"
            " ORDER BY importance DESC, recorded_at DESC LIMIT ?",
            [*args, threshold, threshold, top_k]).fetchall()
    except Exception as e:  # noqa: BLE001 - 兜底读取失败降级为空
        logger.warning(f"[memory] 语义兜底召回失败, 降级: {type(e).__name__}: {e!r}")
        return []
    return [store.row_to_item(r) for r in rows]


def recall_semantic(conn, *, keyword: str = "", scope_ref: Optional[str] = None,
                 top_k: Optional[int] = None) -> List[MemoryItem]:
    """事实类条目的有界召回：关键词检索命中优先，未命中或无关键词时按范围/重要性兜底。

    去掉"必须关键词命中"的硬门槛，使与任务动作不直接相关的事实（如项目技术栈）
    也能在合适范围被召回；两条路径共用 base_filter 同一有效性口径（状态+双时态+范围+TTL）。
    """
    keyword = (keyword or "").strip()
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    if not keyword:
        return _semantic_by_importance(conn, scope_ref=scope_ref, top_k=_top_k)
    try:
        hits = retrieve.search(conn, keyword, scope_ref=scope_ref, kind="semantic", top_k=_top_k)
    except Exception as e:  # noqa: BLE001 - 检索失败降级为空
        logger.warning(f"[memory] 语义记忆检索失败, 降级: {type(e).__name__}: {e!r}")
        return []
    return hits or _semantic_by_importance(conn, scope_ref=scope_ref, top_k=_top_k)


def render_semantic_block(items: List[MemoryItem]) -> Optional[MemoryBlock]:
    """把事实条目渲染成 [语义记忆] 块；无命中返回 None。"""
    return render_item_block(items, prefix=_SEMANTIC_PREFIX, kind="semantic")
