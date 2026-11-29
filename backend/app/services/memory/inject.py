# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-29 小欧 - 新建: 记忆注入层一期(build_memory_context), 对齐 [63] 7.1.5;
#   自经 db.atxn('chat') 子线程取数, 分档配额裁剪, 异常零退化; 只产出 system 消息, 不自建注入路径。
"""记忆注入层（一期）：分档预算、块收集、裁剪、产出注入消息。"""
import logging
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.services.memory import config_keys
from app.services.memory.episodic import recall_episodes, render_episodic_block
from app.services.memory.models import InjectionResult, MemoryBlock
from app.services.memory.procedural import find_similar_tasks, render_procedural_block

logger = logging.getLogger(__name__)

_TRIM_ORDER = ("session", "project", "global")


def _since_iso() -> str:
    """按回看天数计算时间窗下界（本地 ISO，无 Z，与 chat_tasks.created_at 同构）。"""
    return (datetime.now() - timedelta(days=config_keys.episode_lookback_days())).isoformat()


def _truncate_text(text: str, quota: int, prefix: str, source_line: str) -> str:
    """超配额截断正文，保留前缀与来源行。"""
    if len(text) <= quota:
        return text
    if quota <= 0:
        return ""
    tail = ("\n" + source_line) if source_line else ""
    header = prefix or ""
    if len(header) + len(tail) + 1 >= quota:
        return (header + tail)[:quota]
    body_start = len(header)
    body_end = len(text) - len(tail) if (tail and text.endswith(tail)) else len(text)
    body = text[body_start:body_end].strip("\n")
    room = quota - len(header) - len(tail) - 1
    if len(body) > room:
        body = body[:room].rstrip() + "…"
    return header + body + tail


def _apply_budget(blocks: List[MemoryBlock]) -> InjectionResult:
    """按 scope 配额与总量上限裁剪，产出 system 消息。"""
    quotas = {
        "session": config_keys.budget_session(),
        "project": config_keys.budget_project(),
        "global": config_keys.budget_global(),
    }
    cap = min(config_keys.total_budget(), sum(max(0, v) for v in quotas.values()))
    messages: List[Dict[str, Any]] = []
    chars_by_scope: Dict[str, int] = {}
    omitted: List[str] = []
    injected_ids: List[str] = []
    remaining = cap

    for scope in _TRIM_ORDER:
        scope_budget = min(max(0, quotas[scope]), remaining)
        used = 0
        for block in (b for b in blocks if b.scope == scope):
            avail = scope_budget - used
            if avail <= 0:
                omitted.append(block.source_ref or block.kind)
                continue
            text = _truncate_text(block.text, avail, block.prefix, block.source_line)
            if len(block.text) > avail:
                omitted.append(block.source_ref or block.kind)
            if not text.strip():
                continue
            messages.append({"role": "system", "content": text})
            used += len(text)
            injected_ids.append(block.source_ref)
        chars_by_scope[scope] = used
        remaining -= used

    return InjectionResult(
        messages=messages,
        chars_by_scope=chars_by_scope,
        retrieval_ms=0.0,
        omitted=omitted,
        injected_ids=injected_ids,
    )


def _collect(conn, *, signature: str, session_id: str, task_id: Optional[str]) -> InjectionResult:
    """子线程内执行：收集程序块与情景块并裁剪预算。单块失败不影响另一块。"""
    blocks: List[MemoryBlock] = []

    if signature:
        try:
            matches = find_similar_tasks(conn, signature, session_id=session_id, since=_since_iso())
        except Exception as e:  # noqa: BLE001 - 程序检索失败降级为空
            logger.warning(f"[memory] 程序记忆检索失败, 降级: {type(e).__name__}: {e!r}")
            matches = []
        if matches:
            try:
                block = render_procedural_block(conn, matches)
            except Exception as e:  # noqa: BLE001 - 渲染失败降级为空
                logger.warning(f"[memory] 程序记忆渲染失败, 降级: {type(e).__name__}: {e!r}")
                block = None
            if block:
                blocks.append(block)

    try:
        episodes = recall_episodes(conn, session_id=session_id or None, task_id=task_id,
                                   top_k=config_keys.top_k())
    except Exception as e:  # noqa: BLE001 - 情景检索失败降级为空
        logger.warning(f"[memory] 情景记忆检索失败, 降级: {type(e).__name__}: {e!r}")
        episodes = []
    if episodes:
        try:
            block = render_episodic_block(episodes)
        except Exception as e:  # noqa: BLE001 - 渲染失败降级为空
            logger.warning(f"[memory] 情景记忆渲染失败, 降级: {type(e).__name__}: {e!r}")
            block = None
        if block:
            blocks.append(block)

    return _apply_budget(blocks)


async def build_memory_context(*, signature: str = "", session_id: str = "",
                               task_id: Optional[str] = None) -> InjectionResult:
    """构建记忆上下文（一期唯一入口）：开关关/异常/无命中一律返回空结果，零退化。"""
    started = time.perf_counter()
    if not config_keys.memory_enabled():
        return InjectionResult(retrieval_ms=(time.perf_counter() - started) * 1000.0)

    try:
        from app.db.database import db
        result = await db.atxn("chat", _collect, signature=signature or "",
                               session_id=session_id or "", task_id=task_id)
    except Exception as e:  # noqa: BLE001 - 任何 DB/检索异常都零退化
        logger.warning(f"[memory] 记忆上下文构建失败, 零退化(task={task_id}): {type(e).__name__}: {e!r}")
        return InjectionResult(retrieval_ms=(time.perf_counter() - started) * 1000.0)

    result.retrieval_ms = (time.perf_counter() - started) * 1000.0
    if result.messages:
        # 观测记录字段名与二期 memory_injection_log 列同名同义(一期写日志通道, 二期落表)
        logger.info(
            f"[memory] 注入 task={task_id} scopes={result.chars_by_scope} "
            f"ms={result.retrieval_ms:.1f} omitted_ids={result.omitted} injected_ids={result.injected_ids}"
        )
    return result
