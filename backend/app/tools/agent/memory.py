# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 记忆工具三件套(memory_search/memory_read/memory_write), [63] 3.5;
#   search 走 retrieve.search 同一检索入口(DRY, 不另造检索逻辑), read 走 store.get_item,
#   write 走 write_gate.propose_candidate 门控候选制(不直写 active); 经 db.atxn 子线程取数,
#   统一 build_success/build_error 契约; 描述明确"历史参考, 与当前状态冲突时以当前为准"。
# 2026-11-30 小欧 - 审查整改: memory_read 返回双时态等全文字段(与描述一致); 工具写入只接受
#   agent_inferred/doc_imported 候选, 模型自证 tool_observed/user_stated 一律降级, 堵死经工具
#   自报来源绕过候选门控直写 active 的旁路。
# 2026-11-30 小欧 - 写入门控闭环: 写入绑定当前 task/session(来源记 task_id, 会话范围缺省填 session_id),
#   分派 task_id 使候选能按会话确认; 去 source_ref 入参(来源改由上下文决定, 消除不可达参数)。
# 2026-11-30 小欧 - 检索侧同样绑定当前 session(session 范围未给 ref 时), 避免跨会话召回;
#   危险内容被门控拒绝时改返 warning 契约, 不再把安全拒绝报成写入成功。
# 2026-11-30 小欧 - 写入参数白名单守卫: scope/kind 非法值就地回落(global/fact)并告警,
#   不再让脏值直达存储层、由检索侧静默按 0.5 兜底。
"""记忆工具（二期）：模型主动检索/读取/写入记忆（候选制门控）。"""
import logging
from typing import Any, Dict, Optional

from app.services.memory.models import MemoryItem
from app.tools.tool_response import build_error, build_success, build_warning

logger = logging.getLogger(__name__)

_CAVEAT = "记忆是历史参考，与当前状态冲突时以当前为准。"

# 工具可写的来源：只允许落为候选的两类。用户明说/工具观测属系统可信路径，
# 不得由模型经工具自证，否则可绕过确认直写 active。
_WRITABLE_SOURCE_TYPES = ("agent_inferred", "doc_imported")
# 与 agent_schema 的 Literal 保持一致；工具可能被直接调用而绕过 Pydantic，故此处再兜一道。
_VALID_SCOPES = ("global", "project", "session")
_VALID_KINDS = ("fact", "preference", "episode", "profile")

MEMORY_SEARCH_DESCRIPTION = (
    "按关键词与范围检索记忆条目（事实/偏好/历史经验）。" + _CAVEAT +
    "返回条目标题、内容、来源与置信度，供决策时引用，不自动视为当前事实。"
)
MEMORY_READ_DESCRIPTION = (
    "按条目 id 读取记忆单条全文（含来源、置信度、状态与双时态字段）。" + _CAVEAT
)
MEMORY_WRITE_DESCRIPTION = (
    "写入记忆候选（走门控：模型推断与外部文档内容一律为待确认候选，不直接生效；"
    "外部文档涉路径、凭据、破坏性操作一律拒绝）。用户确认后才会成为生效记忆。" + _CAVEAT
)


def _item_brief(item: MemoryItem) -> Dict[str, Any]:
    return {
        "id": item.id, "scope": item.scope, "kind": item.kind,
        "title": item.title, "content": item.content, "subject": item.subject,
        "confidence": item.confidence, "importance": item.importance,
        "source_ref": item.source_ref, "status": item.status,
    }


def _item_detail(item: MemoryItem) -> Dict[str, Any]:
    """单条全文契约：在简要字段上补齐源类型、双时态与使用统计（memory_read 用）。"""
    detail = _item_brief(item)
    detail.update({
        "source_type": item.source_type,
        "structured": item.structured,
        "valid_from": item.valid_from,
        "valid_to": item.valid_to,
        "recorded_at": item.recorded_at,
        "superseded_by": item.superseded_by,
        "last_used_at": item.last_used_at,
        "use_count": item.use_count,
        "content_hash": item.content_hash,
    })
    return detail


async def memory_search(query: str, scope: Optional[str] = None,
                        scope_ref: Optional[str] = None,
                        top_k: Optional[int] = None) -> Dict[str, Any]:
    """检索记忆：与注入层同一 retrieve.search 入口，不另造检索逻辑。"""
    if not (query or "").strip():
        return build_error(data={"results": []},
                           llm_data={"status": {"exec_code": "error"}, "message": "query 不能为空"})
    # 会话范围未给引用时绑定当前会话，防止 scope='session' 串到其它会话的记忆。
    if (scope or "").strip() == "session" and not (scope_ref or "").strip():
        from app.tools.context import get_current_session_id
        scope_ref = get_current_session_id() or ""
    try:
        from app.db.database import db
        from app.services.memory import retrieve

        def _run(conn):
            return retrieve.search(conn, query.strip(), scope=scope, scope_ref=scope_ref, top_k=top_k)

        items = await db.atxn("chat", _run)
    except Exception as e:  # noqa: BLE001 - 检索失败降级为错误契约, 不让任务失败
        logger.warning(f"[memory] memory_search 失败: {type(e).__name__}: {e!r}")
        return build_error(data={"results": []},
                           llm_data={"status": {"exec_code": "error"},
                                     "message": f"记忆检索失败: {type(e).__name__}"})
    results = [_item_brief(i) for i in items]
    return build_success(
        data={"results": results},
        llm_data={"status": {"exec_code": "success"},
                  "summary": f"命中 {len(results)} 条记忆（{_CAVEAT}）"},
    )


async def memory_read(item_id: str) -> Dict[str, Any]:
    """读单条记忆全文（含来源溯源字段）。"""
    if not (item_id or "").strip():
        return build_error(data={"item": None},
                           llm_data={"status": {"exec_code": "error"}, "message": "item_id 不能为空"})
    try:
        from app.db.database import db
        from app.services.memory import store

        def _run(conn):
            return store.get_item(conn, item_id.strip())

        item = await db.atxn("chat", _run)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[memory] memory_read 失败: {type(e).__name__}: {e!r}")
        return build_error(data={"item": None},
                           llm_data={"status": {"exec_code": "error"},
                                     "message": f"记忆读取失败: {type(e).__name__}"})
    if item is None:
        return build_error(data={"item": None},
                           llm_data={"status": {"exec_code": "error"},
                                     "message": f"记忆条目不存在: {item_id}"})
    return build_success(
        data={"item": _item_detail(item)},
        llm_data={"status": {"exec_code": "success"}, "summary": f"已读取记忆条目 {item.id}"},
    )


async def memory_write(title: str, content: str, kind: str = "fact",
                       scope: str = "global", scope_ref: str = "",
                       source_type: str = "agent_inferred",
                       subject: Optional[str] = None,
                       importance: float = 0.5) -> Dict[str, Any]:
    """写记忆候选：走 write_gate 门控，绝不绕过确认直写 active。"""
    if not (title or "").strip() or not (content or "").strip():
        return build_error(data={"item_id": ""},
                           llm_data={"status": {"exec_code": "error"},
                                     "message": "title 与 content 均不能为空"})
    if source_type not in _WRITABLE_SOURCE_TYPES:
        logger.warning(f"[memory] memory_write 拒绝模型自证 source_type={source_type!r}, 降级为 agent_inferred")
        source_type = "agent_inferred"
    if kind not in _VALID_KINDS:
        logger.warning(f"[memory] memory_write 非法 kind={kind!r}, 回落为 fact")
        kind = "fact"
    if (scope or "").strip() not in _VALID_SCOPES:
        logger.warning(f"[memory] memory_write 非法 scope={scope!r}, 回落为 global")
        scope = "global"
    # 范围与来源绑定当前任务上下文：global 强制空串(UNIQUE 需要)，session 缺省用会话 id，
    #   来源记为当前 task_id 供候选确认闭环按会话归属检索。
    from app.tools.context import get_current_session_id, get_current_task_id
    task_id = get_current_task_id() or ""
    scope = (scope or "global").strip()
    if scope == "global":
        scope_ref = ""
    elif scope == "session" and not (scope_ref or "").strip():
        scope_ref = get_current_session_id() or ""
    try:
        from app.db.database import db
        from app.services.memory import write_gate

        def _run(conn):
            return write_gate.propose_candidate(
                conn, {"title": title.strip(), "content": content.strip(), "kind": kind,
                       "scope": scope, "scope_ref": scope_ref, "source_type": source_type,
                       "source_ref": task_id or "tool:memory_write",
                       "subject": subject, "importance": importance},
                actor="agent", task_id=task_id or None)

        item_id = await db.atxn("chat", _run)
        from app.services.memory import store as _store

        def _read(conn):
            return _store.get_item(conn, item_id)

        item = await db.atxn("chat", _read)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[memory] memory_write 失败: {type(e).__name__}: {e!r}")
        return build_error(data={"item_id": ""},
                           llm_data={"status": {"exec_code": "error"},
                                     "message": f"记忆写入失败: {type(e).__name__}"})
    status = item.status if item else "candidate"
    if status == "rejected":
        return build_warning(
            data={"item_id": item_id, "status": status},
            llm_data={"status": {"exec_code": "warning"},
                      "summary": "该内容涉及路径、凭据或破坏性操作，已拒绝写入原文，仅保留脱敏审计壳。" + _CAVEAT},
        )
    return build_success(
        data={"item_id": item_id, "status": status},
        llm_data={"status": {"exec_code": "success"},
                  "summary": f"记忆已写入为 {status}（候选制，经确认后生效）。{_CAVEAT}"},
    )


__all__ = ["memory_search", "memory_read", "memory_write",
           "MEMORY_SEARCH_DESCRIPTION", "MEMORY_READ_DESCRIPTION", "MEMORY_WRITE_DESCRIPTION"]
