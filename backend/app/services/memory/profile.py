# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 用户画像读取与渲染(load_profile/render_profile_block), [63] 3.3/7.1.6;
#   默认关(memory.profile.enabled), 不新建画像专用表(走 memory_items 的 preference 条目),
#   按 importance 取全局常驻偏好, 与检索无关(画像是稳定存量, 非按词命中)。
# 2026-11-30 小欧 - 读取补 valid_from 过滤: 未来才生效的偏好不进画像块。
# 2026-11-30 小欧 - 时间源统一走 _now_iso, 与 store/write_gate/retrieve 共用同一时钟口径。
"""用户画像（二期）：偏好类条目读取与 [用户画像] 块渲染。"""
import logging
from typing import List, Optional

from app.services.memory import config_keys
from app.services.memory.models import MemoryBlock, MemoryItem
from app.services.memory.render import render_item_block
from app.services.memory.store import _row_to_item
from app.utils.time_utils import get_local_iso_timestamp as _now_iso

logger = logging.getLogger(__name__)

_PROFILE_PREFIX = "[用户画像] 用户长期偏好（历史参考，与当前状态冲突时以当前为准）："


def load_profile(conn, *, top_k: Optional[int] = None) -> List[MemoryItem]:
    """读取全局常驻偏好画像：active preference 条目按 importance 降序取 top_k。"""
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    now = _now_iso()
    try:
        rows = conn.execute(
            "SELECT * FROM memory_items WHERE kind='preference' AND status='active'"
            " AND (valid_to IS NULL OR valid_to > ?)"
            " AND (valid_from IS NULL OR valid_from <= ?) AND scope='global'"
            " ORDER BY importance DESC, recorded_at DESC LIMIT ?",
            (now, now, _top_k)).fetchall()
    except Exception as e:  # noqa: BLE001 - 读取失败降级为空
        logger.warning(f"[memory] 用户画像读取失败, 降级: {type(e).__name__}: {e!r}")
        return []
    return [_row_to_item(r) for r in rows]


def render_profile_block(items: List[MemoryItem]) -> Optional[MemoryBlock]:
    """把画像条目渲染成 [用户画像] 块；无条目返回 None。"""
    return render_item_block(items, prefix=_PROFILE_PREFIX, kind="preference", scope="global")
