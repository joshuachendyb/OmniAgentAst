# -*- coding: utf-8 -*-
# 2026-11-18 商量 - 新建 question 三原语(对称 hitl_confirmation, 无信任语义): create/wait/resolve;
#   阻塞等待经 Future 收口, 超时/取消/任务取消均以结构化结果返回, 过期清理复用 HITL 同源配置
# 2026-11-18 商量 - 复核: entry=None(已被过期清理摘除)改 expired=True — 三态全假会被上层读成"用户已回答"并空答案成功收口 — 商量-2026-11-18
# 2026-11-24 商量 - 新增问询待处理广播: create_question/resolve_question 经 event_bus 播报 hitl_pending/hitl_settled 信封; 新增 list_pending_questions 供前端对账(只返回 id+定位, 不含题目正文)
# 2026-11-29 18:28:29 小欧 - hitl_settled 广播补齐定位信息: 改走 publish_for_task 与 pending 同路径,
#   信封补齐 session_id 与 task_id(原 publish_event 传 None 使 session_id 恒缺失) — 小欧-2026-11-29
# 2026-12-08 小欧 - 到期捞已选: wait_for_question_result 实际等待 = 展示窗口 timeout + QUESTION_SUBMIT_GRACE,
#   _cleanup_stale_questions 清理阈值同步 + GRACE(防宽限期内 pending 被提前摘除致提交失效); 配合前端倒计时归零自动提交 — 小欧-2026-12-08
# 2026-12-13 小欧 - pending/settled 广播改统一信封: 内容进 payload, kind 改名 hitl_kind(避与外壳 kind=chat 冲突) — 小欧-2026-12-13
# 2026-12-13 小欧 - 事件名与清理/检查节拍常量收口至 task_constant 单源(节拍与 confirmation 同名同值双源已消), 本模块改导入复用
# 2026-12-14 小欧 - task_constant 导入多行化整理(无逻辑变更)
"""
hitl_question — question 工具阻塞问询三原语(业务逻辑层)

与 hitl_confirmation 同构但无信任落库: question 只收集答案, 不写 chat_session_trust。
"""
import asyncio
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.config import get_config
from app.constants import HITL_TIMEOUT as _D_HITL_TIMEOUT
from app.constants import MAX_PENDING_CONFIRMATIONS as _D_MAX_CONFIRM
from app.constants import QUESTION_SUBMIT_GRACE
from app.logger import logger
from app.services.task.event_bus import publish_for_task  # 商量 2026-11-24: 问询待处理广播
from app.services.task.task_constant import (  # 2026-12-13 小欧 - 收口至 task_constant 单源
    _CHECK_INTERVAL,
    _CLEANUP_INTERVAL,
    EVENT_HITL_PENDING,
    EVENT_HITL_SETTLED,
)
from app.services.task.task_runtime import check_cancelled


@dataclass
class _PendingQuestion:
    """待回答问题"""
    future: asyncio.Future
    created_at: float
    questions: List[Dict[str, Any]]


_pending_questions: Dict[str, _PendingQuestion] = {}
_pending_lock = threading.Lock()
_last_cleanup_time: float = 0.0


def _cleanup_stale_questions():
    """清理过期/已完成的问询(防内存泄漏) — 超时判据与 HITL 同源"""
    global _last_cleanup_time
    now = time.time()
    if now - _last_cleanup_time < _CLEANUP_INTERVAL:
        return
    _last_cleanup_time = now
    try:
        timeout = int(float(get_config().get("security.hitl.timeout", _D_HITL_TIMEOUT)))
    except (TypeError, ValueError):
        timeout = _D_HITL_TIMEOUT
    timeout += QUESTION_SUBMIT_GRACE  # 2026-12-08 小欧 - 清理阈值与后端实际等待窗口对齐(+宽限), 防宽限期内 pending 被提前摘除致提交失效
    with _pending_lock:
        stale = [k for k, v in _pending_questions.items()
                 if v.future.done() or now - v.created_at > timeout]
        for k in stale:
            _pending_questions.pop(k, None)
        if stale:
            logger.info(f"[question] 清理过期问询: {stale}, timeout={timeout}s")


async def create_question(task_id: str, questions: List[Dict[str, Any]]) -> str:
    """创建问询, 返回 question_id — 商量 2026-11-18"""
    _cleanup_stale_questions()
    with _pending_lock:
        max_pending = get_config().get("security.hitl.timing.max_pending_confirmations", _D_MAX_CONFIRM)  # 2026-12-12 小欧 - 旧键 tuning.hitl.max_pending_confirmations 废弃 — 小欧-2026-12-12
        if len(_pending_questions) >= max_pending:
            raise RuntimeError(f"待回答问题数已达上限({max_pending})")
        question_id = f"{task_id}:{uuid4().hex[:8]}"
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        _pending_questions[question_id] = _PendingQuestion(
            future=future, created_at=time.time(), questions=questions,
        )
    logger.info(f"[question] 创建问询: question_id={question_id}, count={len(questions)}")
    # 2026-11-24 商量 - 问询待处理广播(信封只带 id 与题量, 题目正文由前端按 id 拉取, 不进推送)
    publish_for_task(EVENT_HITL_PENDING, task_id, {
        "payload": {
            "hitl_id": question_id,
            "hitl_kind": "question",
            "count": len(questions),
        },
    })
    return question_id


async def wait_for_question_result(question_id: str, timeout: int = 120) -> Dict[str, Any]:
    """阻塞等待用户答案 — 商量 2026-11-18; 返回 answers/cancelled/expired/reason
    2026-12-08 小欧: 实际等待 = 展示窗口 timeout + QUESTION_SUBMIT_GRACE —— 前端倒计时按 timeout 归零后自动提交已勾选,
    后端多等宽限秒数兜住网络往返与到期竞态, 使部分作答落在正常作答路径而非 expired 全量兜底。"""
    effective_timeout = timeout + QUESTION_SUBMIT_GRACE
    with _pending_lock:
        entry = _pending_questions.get(question_id)
    if entry is None:
        # 问询已不在待答表(被 _cleanup_stale_questions 摘除) = 本次等待不可能再拿到答案,
        # 与"窗口到点未答"同义 → expired, 交兜底作答收口; 三态全假会被上层读成"用户已回答" — 商量-2026-11-18
        logger.debug(f"[question] wait: entry=None question_id={question_id}")
        return {"answers": [], "cancelled": False, "expired": True, "reason": "stale"}

    try:
        task_id = question_id.split(":")[0] if ":" in question_id else ""
        elapsed = 0
        while elapsed < effective_timeout:
            wait_time = min(_CHECK_INTERVAL, effective_timeout - elapsed)
            try:
                result = await asyncio.wait_for(
                    asyncio.shield(entry.future), timeout=wait_time,
                )
                return result
            except asyncio.TimeoutError:
                elapsed += wait_time
                if task_id and await check_cancelled(task_id):
                    logger.info(f"[question] 任务已取消, 终止等待: question_id={question_id}")
                    return {"answers": [], "cancelled": True, "expired": False, "reason": "task_cancelled"}
        logger.info(f"[question] 问询窗口已关闭(未获回答): question_id={question_id}, timeout={effective_timeout}s")
        return {"answers": [], "cancelled": False, "expired": True, "reason": "timeout"}
    finally:
        with _pending_lock:
            _pending_questions.pop(question_id, None)


async def resolve_question(
    question_id: str,
    answers: Optional[List[List[str]]] = None,
    cancelled: bool = False,
) -> bool:
    """解除问询等待(由 API 层路由调用) — 商量 2026-11-18"""
    with _pending_lock:
        entry = _pending_questions.get(question_id)
    if entry is None:
        logger.debug(f"[question] resolve: entry=None question_id={question_id}")
        return False
    if entry.future.done():
        logger.debug(f"[question] resolve: future已done question_id={question_id}")
        return False
    entry.future.set_result({
        "answers": answers or [], "cancelled": cancelled,
        "expired": False, "reason": "cancelled" if cancelled else "answered",
    })
    _cleanup_stale_questions()
    logger.info(f"[question] 用户作答: question_id={question_id}, count={len(answers or [])}, cancelled={cancelled}")
    # 2026-11-24 商量 - 问询已解决广播(其他端收起问询 UI)
    # 2026-11-29 18:28:29 小欧 - settled 改走 publish_for_task(与 create 的 pending 同路径):
    #   信封补齐 session_id 与 task_id, 不再恒为 None
    publish_for_task(
        EVENT_HITL_SETTLED,
        question_id.split(":")[0] if ":" in question_id else "",
        {"payload": {"hitl_id": question_id, "hitl_kind": "question"}},
    )
    return True


def list_pending_questions() -> list:
    """列出当前未处理的问询请求(权威快照) — 商量 2026-11-24

    与 list_pending_confirmations 同构: 只返回 id + 定位信息, **不含题目正文**
    (questions 由内容流 interact 帧提供, 避免信封/列表搬运大体积数据)。

    返回项: {hitl_id, kind, task_id, session_id, count, created_at, age_s}
    """
    _cleanup_stale_questions()
    from app.services.task.task_state import running_tasks

    now = time.time()
    out = []
    with _pending_lock:
        snapshot = list(_pending_questions.items())
    for hitl_id, entry in snapshot:
        if entry.future.done():
            continue
        task_id = hitl_id.split(":")[0] if ":" in hitl_id else ""
        _t = running_tasks.get(task_id) if task_id else None
        out.append({
            "hitl_id": hitl_id,
            "kind": "question",
            "task_id": task_id,
            "session_id": _t.get("session_id") if _t else None,
            "count": len(entry.questions),
            "created_at": entry.created_at,
            "age_s": round(now - entry.created_at, 1),
        })
    return out


__all__ = ["create_question", "wait_for_question_result", "resolve_question",
           "list_pending_questions"]
