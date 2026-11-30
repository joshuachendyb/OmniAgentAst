# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 用户画像读取与渲染(load_profile/render_profile_block), [63] 3.3/7.1.6;
#   默认关(memory.profile.enabled), 不新建画像专用表(走 memory_items 的 preference 条目),
#   按 importance 取全局常驻偏好, 与检索无关(画像是稳定存量, 非按词命中)。
# 2026-11-30 小欧 - 读取补 valid_from 过滤: 未来才生效的偏好不进画像块。
"""用户画像（二期）：偏好类条目读取与 [用户画像] 块渲染。"""
import logging
from datetime import datetime
from typing import List, Optional

from app.services.memory import config_keys
from app.services.memory.models import MemoryBlock, MemoryItem
from app.services.memory.store import _row_to_item

logger = logging.getLogger(__name__)

_PROFILE_PREFIX = "[用户画像] 用户长期偏好（历史参考，与当前状态冲突时以当前为准）："


def load_profile(conn, *, top_k: Optional[int] = None) -> List[MemoryItem]:
    """读取全局常驻偏好画像：active preference 条目按 importance 降序取 top_k。"""
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    try:
        rows = conn.execute(
            "SELECT * FROM memory_items WHERE kind='preference' AND status='active'"
            " AND (valid_to IS NULL OR valid_to > ?)"
            " AND (valid_from IS NULL OR valid_from <= ?) AND scope='global'"
            " ORDER BY importance DESC, recorded_at DESC LIMIT ?",
            (datetime.now().isoformat(), datetime.now().isoformat(), _top_k)).fetchall()
    except Exception as e:  # noqa: BLE001 - 读取失败降级为空
        logger.warning(f"[memory] 用户画像读取失败, 降级: {type(e).__name__}: {e!r}")
        return []
    return [_row_to_item(r) for r in rows]


def render_profile_block(items: List[MemoryItem]) -> Optional[MemoryBlock]:
    """把画像条目渲染成 [用户画像] 块；无条目返回 None。"""
    if not items:
        return None
    lines: List[str] = []
    refs: List[str] = []
    for it in items:
        lines.append(f"- {it.title}：{it.content}")
        refs.append(it.id)
    source_line = "（来源条目 " + "、".join(refs) + "）"
    text = _PROFILE_PREFIX + "\n" + "\n".join(lines) + "\n" + source_line
    return MemoryBlock(
        scope="global", kind="preference", text=text,
        source_ref=refs[0], source_refs=refs,
        source_time=items[0].recorded_at,
        prefix=_PROFILE_PREFIX + "\n",
        source_line=source_line,
    )
