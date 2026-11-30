# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 opencode - 新建: 记忆运行时视图只读聚合(情景四场景 + 程序同类任务步骤),
#   复用 episodic/procedural/inject/storage 既有取数真源; 只读不落库、不改状态、不写审计;
#   任务与会话绑定校验, 越界任务返回空视图并带说明, 不跨会话取数。
"""记忆运行时视图：把实时派生的情景/程序记忆聚成管理页可读快照（只读）。"""
import logging
from dataclasses import asdict
from typing import Any, Dict, List, Optional, Tuple

from app.services.memory import config_keys, episodic, procedural

logger = logging.getLogger(__name__)


def _task_input(conn, session_id: str, task_id: Optional[str]) -> Tuple[bool, str]:
    """校验任务归属并取回用户输入；返回 (归属合法, 用户输入)，无任务视为合法。"""
    if not task_id:
        return True, ""
    row = conn.execute(
        "SELECT session_id, user_input FROM chat_tasks WHERE task_id = ?",
        (task_id,),
    ).fetchone()
    if row is None or row["session_id"] != session_id:
        return False, ""
    return True, (row["user_input"] or "")


def _procedures(conn, *, signature: str, session_id: str,
                task_id: Optional[str]) -> List[Dict[str, Any]]:
    """同签名历史任务的工具步骤快照；单任务取步骤失败跳过，不拖垮整体。"""
    from app.services.chat import storage
    from app.services.memory.inject import since_iso

    matches = procedural.find_similar_tasks(
        conn, signature, session_id=session_id, since=since_iso(),
        exclude_task_id=task_id or "")
    max_steps = config_keys.procedural_max_steps()
    out: List[Dict[str, Any]] = []
    for match in matches:
        try:
            steps = storage.load_steps_by_task(conn, match.task_id)
        except Exception as exc:  # noqa: BLE001 - 单任务步骤失败跳过
            logger.warning(
                f"[memory] 运行时视图取步骤失败(task={match.task_id}): {type(exc).__name__}: {exc!r}")
            continue
        out.append({
            "task_id": match.task_id,
            "user_input": match.user_input,
            "created_at": match.created_at,
            "tool_steps": procedural.extract_tool_steps(steps, max_steps),
        })
    return out


def build_runtime_view(conn, *, session_id: str, task_id: Optional[str] = None,
                       user_input: Optional[str] = None) -> Dict[str, Any]:
    """按会话(必填)/任务(可选)实时派生情景与程序记忆快照；纯只读。"""
    sid = (session_id or "").strip()
    tid = (task_id or "").strip() or None
    if not sid:
        return {"session_id": "", "task_id": tid, "notice": "缺少会话锚点",
                "episodes": [], "procedures": []}

    owned, task_user_input = _task_input(conn, sid, tid)
    if not owned:
        return {"session_id": sid, "task_id": tid, "notice": "任务不属于该会话，已忽略",
                "episodes": [], "procedures": []}

    episodes = [asdict(e) for e in episodic.recall_episodes(
        conn, session_id=sid, task_id=tid, top_k=config_keys.top_k())]

    source_input = (user_input or "").strip() or task_user_input
    signature = procedural.task_signature(source_input)
    procedures = (_procedures(conn, signature=signature, session_id=sid, task_id=tid)
                  if signature else [])

    return {"session_id": sid, "task_id": tid, "notice": "",
            "episodes": episodes, "procedures": procedures}
