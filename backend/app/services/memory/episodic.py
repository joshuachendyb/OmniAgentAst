# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-29 小欧 - 新建: 情景记忆一期(recall_episodes/render_episodic_block), 对齐 [63] 7.1.4;
#   只读派生不落库; 四场景均以 session_id/task_id 锚定; 状态词表取 ChatTaskStatus 单一真源;
#   关联审查修正: 例行复跑来源值取实际写入方 system_resume(creation_source.py:11), 非文档旧稿 system_triggered。
"""情景记忆（一期）：断点续跑/失败教训/决策溯源/例行复跑四场景只读派生。"""
import json
import logging
from typing import Any, Dict, List, Optional

from app.constants import ChatTaskStatus
from app.services.memory import config_keys
from app.services.memory.models import Episode, MemoryBlock

logger = logging.getLogger(__name__)

_SYSTEM_RESUME_SOURCE = "system_resume"   # creation_source 实际写入值（后台唤醒续跑）
_MAX_DECISION_ITEMS = 3
_MAX_DECISION_CHARS = 100

_EPISODIC_PREFIX = "[情景记忆] 上次同一会话进展："

_DECISION_HINTS = ("决定", "选择", "采用", "方案", "因为", "原因", "改为", "先", "再")


def _short(text: str, limit: int) -> str:
    text = (text or "").replace("\n", " ").strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _parse_step(step_json: Any) -> Optional[Dict[str, Any]]:
    if isinstance(step_json, dict):
        return step_json
    if not isinstance(step_json, str):
        return None
    try:
        obj = json.loads(step_json)
    except (ValueError, TypeError):
        return None
    return obj if isinstance(obj, dict) else None


def _last_progress(conn, task_id: str) -> tuple:
    """返回 (最后 step_index, 最后一个工具名)。"""
    row = conn.execute(
        "SELECT MAX(step_index) AS mx FROM chat_task_steps WHERE task_id = ?",
        (task_id,),
    ).fetchone()
    max_step = row["mx"] if row and row["mx"] is not None else None
    last_tool = ""
    rows = conn.execute(
        "SELECT step_json FROM chat_task_steps WHERE task_id = ? ORDER BY step_index DESC LIMIT 20",
        (task_id,),
    ).fetchall()
    for r in rows:
        step = _parse_step(r["step_json"])
        if not step or step.get("type") != "action":
            continue
        for tool in (step.get("tools") or []):
            name = (tool.get("tool") or "").strip() if isinstance(tool, dict) else ""
            if name:
                last_tool = name
                break
        if last_tool:
            break
    return max_step, last_tool


def _recall_resume(conn, session_id: str, task_id: str, top_k: int) -> List[Episode]:
    rows = conn.execute(
        "SELECT task_id, status, task_summary, context_link_mode, error_type, error_message, created_at "
        "FROM chat_tasks WHERE session_id = ? AND task_id <> ? AND status IN (?, ?) "
        "ORDER BY created_at DESC LIMIT ?",
        (session_id, task_id,
         ChatTaskStatus.PAUSED.value, ChatTaskStatus.EXECUTING.value, top_k),
    ).fetchall()
    out: List[Episode] = []
    for r in rows:
        max_step, last_tool = _last_progress(conn, r["task_id"])
        out.append(Episode(
            scenario="断点续跑",
            task_id=r["task_id"],
            summary=r["task_summary"] or "",
            status=r["status"] or "",
            last_step=max_step,
            last_tool=last_tool,
            error_message=r["error_message"] or "",
            created_at=r["created_at"] or "",
        ))
    return out


def _recall_failures(conn, session_id: str, task_id: Optional[str], top_k: int) -> List[Episode]:
    sql = ("SELECT task_id, task_summary, user_input, error_type, error_message, created_at "
           "FROM chat_tasks WHERE session_id = ? AND error_message IS NOT NULL AND error_message <> ''")
    args: List[Any] = [session_id]
    if task_id:
        sql += " AND task_id <> ?"
        args.append(task_id)
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(top_k)
    rows = conn.execute(sql, args).fetchall()
    return [Episode(
        scenario="失败教训",
        task_id=r["task_id"],
        summary=r["task_summary"] or "",
        user_input=r["user_input"] or "",
        error_message=r["error_message"] or "",
        created_at=r["created_at"] or "",
    ) for r in rows]


def _recall_decisions(conn, task_id: str, top_k: int) -> List[Episode]:
    rows = conn.execute(
        "SELECT step_index, step_json FROM chat_task_steps WHERE task_id = ? ORDER BY step_index ASC",
        (task_id,),
    ).fetchall()
    picks: List[str] = []
    for r in reversed(rows):
        step = _parse_step(r["step_json"])
        if not step or step.get("type") != "thought":
            continue
        text = (step.get("thought") or step.get("reasoning") or "").strip()
        if not text:
            continue
        if not any(h in text for h in _DECISION_HINTS):
            continue
        picks.append(_short(text, _MAX_DECISION_CHARS))
        if len(picks) >= min(top_k, _MAX_DECISION_ITEMS):
            break
    if not picks:
        return []
    return [Episode(
        scenario="决策溯源",
        task_id=task_id,
        detail="；".join(reversed(picks)),
    )]


def _recall_routine(conn, session_id: str, task_id: Optional[str], top_k: int) -> List[Episode]:
    sql = ("SELECT task_id, task_summary, user_input, created_at FROM chat_tasks "
           "WHERE creation_source = ? AND session_id = ?")
    args: List[Any] = [_SYSTEM_RESUME_SOURCE, session_id]
    if task_id:
        sql += " AND task_id <> ?"
        args.append(task_id)
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(top_k)
    rows = conn.execute(sql, args).fetchall()
    return [Episode(
        scenario="例行复跑",
        task_id=r["task_id"],
        summary=r["task_summary"] or "",
        user_input=r["user_input"] or "",
        created_at=r["created_at"] or "",
    ) for r in rows]


def _episode_text(e: Episode) -> str:
    return " ".join(filter(None, [
        e.scenario, e.task_id, e.summary, e.user_input, e.status,
        e.last_tool, e.error_message, e.detail,
        str(e.last_step) if e.last_step is not None else "",
    ]))


def recall_episodes(conn, *, session_id: Optional[str] = None,
                    task_id: Optional[str] = None, keyword: Optional[str] = None,
                    top_k: Optional[int] = None) -> List[Episode]:
    """四场景取数（至少需 session_id 或 task_id 锚定）；keyword 仅内存过滤，不进 SQL LIKE。"""
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    episodes: List[Episode] = []
    if session_id and task_id:
        episodes.extend(_recall_resume(conn, session_id, task_id, _top_k))
    if session_id:
        episodes.extend(_recall_failures(conn, session_id, task_id, _top_k))
    if task_id:
        episodes.extend(_recall_decisions(conn, task_id, _top_k))
    if session_id:
        episodes.extend(_recall_routine(conn, session_id, task_id, _top_k))
    if keyword:
        kw = keyword.strip().lower()
        if kw:
            episodes = [e for e in episodes if kw in _episode_text(e).lower()]
    return episodes


def render_episodic_block(episodes: List[Episode], *, max_items: Optional[int] = None) -> Optional[MemoryBlock]:
    """把情景条目渲染成 [情景记忆] 块；无可用条目返回 None。"""
    if not episodes:
        return None
    _max = config_keys.top_k() if max_items is None else int(max_items)

    lines: List[str] = []
    sources: List[str] = []
    for e in episodes[:_max]:
        name = e.summary or e.user_input or e.task_id
        if e.scenario == "断点续跑":
            part = f"任务「{_short(name, 40)}」状态={e.status or 'unknown'}"
            if e.last_step is not None:
                part += f"，完成到步骤{e.last_step}"
            if e.last_tool:
                part += f"，最后一步={e.last_tool}"
            if e.error_message:
                part += f"；上次失败原因={_short(e.error_message, 60)}"
        elif e.scenario == "失败教训":
            part = f"任务「{_short(name, 40)}」失败：{_short(e.error_message, 80)}"
        elif e.scenario == "决策溯源":
            part = f"延续此前决策：{_short(e.detail, _MAX_DECISION_CHARS * 2)}"
        elif e.scenario == "例行复跑":
            part = f"定时复跑任务「{_short(name, 40)}」"
        else:
            part = e.detail or e.summary or ""
        if not part.strip():
            continue
        lines.append(part)
        sources.append(f"（来源任务 {e.task_id}）")

    if not lines:
        return None
    source_line = "\n".join(sources)
    text = _EPISODIC_PREFIX + "\n" + "\n".join(lines) + "\n" + source_line
    return MemoryBlock(
        scope="session",
        kind="episode",
        text=text,
        source_ref=episodes[0].task_id,
        source_time=episodes[0].created_at,
        prefix=_EPISODIC_PREFIX + "\n",
        source_line=source_line,
    )
