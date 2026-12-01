# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-01 opencode - 新建(MEM-05/06): 任务收尾自动摄取"情景记忆"落 memory_items;
#   规则化提炼成功/失败情景, 路径/凭据先经 write_gate.redact_dangerous 脱敏, 再经
#   propose_candidate 唯一门控入口入库; 编排层只调 ingest_after_task 单一入口(SLAP);
#   开关关闭或异常均静默降级, 不阻塞主链路。
"""任务收尾记忆摄取：把关键情景沉淀为 memory_items（经门控脱敏，非模型自证来源）。"""
import logging

from app.services.memory import config_keys, procedural, write_gate

logger = logging.getLogger(__name__)


def _episode_content(row) -> str:
    """把任务行渲染成一句情景摘要（成功/失败/进展），供后续脱敏入库。"""
    status = (row["status"] or "").strip()
    summary = (row["task_summary"] or "").strip()
    user_input = (row["user_input"] or "").strip()
    error = (row["error_message"] or "").strip()
    if error:
        head = "任务失败教训"
    elif status == "completed":
        head = "任务成功完成"
    else:
        head = "任务进展"
    parts = [head]
    if summary:
        parts.append(f"结论：{summary}")
    elif user_input:
        parts.append(f"任务：{user_input[:80]}")
    if error:
        parts.append(f"错误：{error[:120]}")
    return "；".join(parts)


def ingest_task_by_id(conn, task_id: str) -> str:
    """读取任务行→构造脱敏情景→经门控落库；返回条目 id 或空串（无任务/开关关返回空）。"""
    if not task_id or not config_keys.memory_enabled():
        return ""
    row = conn.execute(
        "SELECT task_id, session_id, user_input, status, task_summary, error_message"
        " FROM chat_tasks WHERE task_id = ?", (task_id,)).fetchone()
    if not row or not (row["user_input"] or row["task_summary"] or row["error_message"]):
        return ""
    content = write_gate.redact_dangerous(_episode_content(row))
    if not content:
        return ""
    session_id = (row["session_id"] or "").strip()
    signature = procedural.task_signature(row["user_input"] or "")
    return write_gate.propose_candidate(conn, {
        "scope": "session" if session_id else "global",
        "scope_ref": session_id,
        "kind": "episode",
        "subject": signature or None,
        "title": "任务情景",
        "content": content,
        "source_type": "tool_observed",
        "source_ref": task_id,
        "confidence": 0.8,
        "importance": 0.6,
        "structured": "{}",
    }, actor="ingest", task_id=task_id)


async def ingest_after_task(task_id: str) -> None:
    """任务收尾单入口：开关关闭/异常均静默，不阻塞收尾主链路。"""
    if not task_id or not config_keys.memory_enabled():
        return
    try:
        from app.db.database import db
        await db.atxn("chat", ingest_task_by_id, task_id=task_id)
    except Exception as e:  # noqa: BLE001 - 摄取失败只告警, 不影响收尾
        logger.warning(f"[memory] 任务情景摄取失败(task={task_id}): {type(e).__name__}: {e!r}")
