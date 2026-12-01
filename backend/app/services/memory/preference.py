# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 用户画像读取与渲染(load_profile/render_profile_block);
#   默认关(memory.profile.enabled), 不新建画像专用表(走 memory_items 的 preference 条目),
#   按 importance 取全局常驻偏好, 与检索无关(画像是稳定存量, 非按词命中)。
# 2026-11-30 小欧 - 读取补 valid_from 过滤: 未来才生效的偏好不进画像块。
# 2026-11-30 小欧 - 整改: 画像复用 retrieve._base_filter 统一口径,
#   补长期 TTL 过滤(memory.ttl_days), 与检索同一治理边界, 不另造第二套过滤(DRY)。
# 2026-11-30 小欧 - 复核整改: 画像不再叠检索端长期 TTL(那会使长期未用偏好静默消失且无回写复活);
#   改用 store.base_filter 只筛当前有效(active+双时态)+全局偏好, 稳定存量常驻。
# 2026-11-30 小欧 - 复核清理注释中的非技术标记。
# 2026-12-01 opencode - load_profile 增 scope_ref, 画像由"仅全局"拓展为
#   全局常驻 + 当前项目偏好可配置多 scope; 注入层按条目实际 scope 分组渲染。
# 2026-12-01 opencode - 文件与函数统一为 preference 语义(profile→preference):
#   消除 profile 与 preference 混用, 块前缀改 [用户偏好], 配置键 memory.preference.enabled。
"""用户偏好（二期）：偏好类条目读取与 [用户偏好] 块渲染。"""
import logging
from typing import List, Optional

from app.services.memory import config_keys
from app.services.memory.models import MemoryBlock, MemoryItem
from app.services.memory.render import render_item_block
from app.services.memory.store import base_filter, row_to_item

logger = logging.getLogger(__name__)

_PREFERENCE_PREFIX = "[用户偏好] 用户长期偏好（历史参考，与当前状态冲突时以当前为准）："


def load_preference(conn, *, scope_ref: Optional[str] = None,
                    top_k: Optional[int] = None) -> List[MemoryItem]:
    """读取常驻偏好：全局偏好 + 当前项目偏好（scope_ref 给定时），按 importance 降序。

    项目偏好与全局偏好同属稳定存量、无需关键词命中，随偏好块常驻注入；
    复用 base_filter：scope_ref 给定时保留 global 常驻条目并纳入同引用的项目偏好。
    """
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    scope_ref = (scope_ref or "").strip()
    if scope_ref:
        where, args = base_filter(None, scope_ref, "preference")
    else:
        where, args = base_filter("global", "", "preference")
    try:
        rows = conn.execute(
            f"SELECT * FROM memory_items WHERE {where}"
            " ORDER BY importance DESC, recorded_at DESC LIMIT ?",
            [*args, _top_k]).fetchall()
    except Exception as e:  # noqa: BLE001 - 读取失败降级为空
        logger.warning(f"[memory] 用户偏好读取失败, 降级: {type(e).__name__}: {e!r}")
        return []
    return [row_to_item(r) for r in rows]


def render_preference_block(items: List[MemoryItem], *,
                            scope: Optional[str] = None) -> Optional[MemoryBlock]:
    """把偏好条目渲染成 [用户偏好] 块；scope 取实际范围（global/project）。"""
    return render_item_block(items, prefix=_PREFERENCE_PREFIX, kind="preference",
                             scope=scope or "global")
