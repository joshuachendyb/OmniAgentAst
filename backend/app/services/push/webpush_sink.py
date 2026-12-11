# -*- coding: utf-8 -*-
# 2026-11-29 小欧 - 新建 EventBus 的 WebPush 常驻消费者(第二个 sink)。
#   只消费 task_ended / hitl_pending 两类信封, 翻译为通知载荷逐设备推送;
#   不参与 ring 补发(常驻消费只收新事件), 不碰业务正文, 不反向依赖 app/tools。
#   失效订阅(410/404)删行, 不建重试队列——信封可丢, tag 去重 + 内容流回放自愈。
# 2026-12-05 - 小欧 - task_ended 终态推送按 kind 过滤, 仅会话任务触发; 后台命令/子智能体 终态不推,
#   避免与会话任务撞 tag 造成误推
# 2026-12-05 - 小欧 - 终态做不出会话定位(反查不到)时不推 —— 台账缺失兜底播报的 task_ended
#   没有 owner_task_id/session_id, 直推会弹出"会话 的任务已结束"的空通知 — 小欧-2026-12-05
# 2026-12-06 - 小欧 - 字段命名统一: task_ended 载荷的 task_id/status 改 owner_task_id/state,
#   与 Hub 事件/TaskRecord/前端 store 同名; 通知载荷 key 保持 task_id/status(外部契约)不变。
# 2026-12-11 小欧 - 总线慢消费者溢出改哨兵断连后, 订阅者已被摘除且队列弃用; 本常驻消费者收到 __disconnect__ 须重订阅新队列, 否则推送静默死亡(SSE 端点靠重连, sink 无重连需自愈) — 小欧 2026-12-11
# 2026-12-11 小欧 - 统一消费者不变式: 逐条事件处理隔离失败(单条异常只记日志跳过, 常驻循环永生) + 水位 last_seen_int 诚实推进(处理前推进, 毒丸不循环) + 溢出重订阅后经落库真源补放缺口 — 小欧 2026-12-11
"""webpush_sink — EventBus 的 WebPush 常驻消费者 — 小欧 2026-11-29"""
import asyncio
import json
from typing import Any, Dict, List, Optional

from app.db import db
from app.logger import logger
from app.services.push import DEFAULT_TYPES
from app.services.push.vapid import load_vapid, subject
from app.services.task.event_bus import (
    EVENT_HITL_PENDING,
    EVENT_TASK_ENDED,
    bus,
)

_ALLOWED = {EVENT_TASK_ENDED, EVENT_HITL_PENDING}
_TERMINAL_TITLE = {
    "completed": "任务完成",
    "failed": "任务失败",
    "cancelled": "任务已取消",
}


def _short(sid: Optional[str]) -> str:
    return (sid or "")[:8] or "—"


def _parse_types(raw: Any) -> set:
    try:
        v = json.loads(raw) if isinstance(raw, str) else raw
        return set(v) if isinstance(v, list) else set(DEFAULT_TYPES)
    except Exception:
        return set(DEFAULT_TYPES)


def _type_enabled(ev_type: str, data: Dict[str, Any], types: set) -> bool:
    """三级开关判定: 终态按事件类型, HITL 按信封 kind 细分到 confirm/question — 小欧-2026-11-29"""
    if ev_type == EVENT_TASK_ENDED:
        # 2026-12-05 小欧 - 统一事件模型后 shell/delegate 终态也发 task_ended:
        #   只推 chat(缺省 chat 兼容升级当次无 kind 旧信封), 后台任务不误推、不与 chat 撞 tag。
        if data.get("kind", "chat") != "chat":
            return False
        return EVENT_TASK_ENDED in types
    if ev_type == EVENT_HITL_PENDING:
        return ("hitl_question" if _normalize_kind(data.get("kind")) == "question" else "hitl_confirm") in types
    return False


async def _resolve_session_id(owner_task_id: str, sid: Optional[str]) -> Optional[str]:
    """信封 session_id 优先; 任务收尾窗口里 publish_for_task 可能反查不到, 回查 chat_tasks 一次。"""
    if sid:
        return sid
    if not owner_task_id:
        return None

    def _q(conn):
        row = conn.execute(
            "SELECT session_id FROM chat_tasks WHERE task_id=?", (owner_task_id,)
        ).fetchone()
        return row[0] if row else None

    try:
        return await db.atxn("chat", _q)
    except Exception as e:
        logger.warning(f"[WebPush] 反查 session_id 失败 task={owner_task_id}: {e!r}")
        return None


async def _read_subs() -> List[Dict[str, Any]]:
    def _q(conn):
        rows = conn.execute(
            "SELECT endpoint, p256dh, auth, enabled_types FROM webpush_subscriptions"
        ).fetchall()
        return [
            {"endpoint": r[0], "p256dh": r[1], "auth": r[2], "types": _parse_types(r[3])}
            for r in rows
        ]

    try:
        return await db.atxn("chat", _q)
    except Exception as e:
        logger.warning(f"[WebPush] 读取订阅失败: {e!r}")
        return []


def _normalize_kind(raw: Any) -> str:
    """kind 归一(2026-11-29 审计修复): 非字符串/未知值一律按 'confirm' 兜底,
    避免数值/列表/大写 kind 漏推或透传不稳定 JSON。"""
    return "question" if raw == "question" else "confirm"


def _translate(ev: Dict[str, Any], session_id: Optional[str]) -> Optional[Dict[str, Any]]:
    """事件信封 → 通知载荷; 只带定位信息, 不带正文。"""
    t = ev.get("type")
    data = ev.get("data") or {}
    sid = session_id
    if t == EVENT_HITL_PENDING:
        hitl_id = data.get("hitl_id") or ""
        kind = _normalize_kind(data.get("kind"))
        if kind == "question":
            title = "待回答"
            body = f"会话 {_short(sid)} 有 {data.get('count', 0)} 道题等你回答"
        else:
            title = "待确认"
            body = f"会话 {_short(sid)} 有工具操作待确认"
        return {
            "type": t,
            "tag": f"hitl_{hitl_id}",
            "title": title,
            "body": body,
            "url": f"/?session_id={sid}" if sid else "/",
            "session_id": sid,
            "task_id": data.get("task_id"),
            "hitl_id": hitl_id,
            "kind": kind,
        }
    if t == EVENT_TASK_ENDED:
        state = data.get("state") or "completed"
        if not sid:
            # 无会话定位 = 台账缺失的兜底播报(或已删会话), 没有可跳转的会话页, 不推 — 小欧-2026-12-05
            return None
        return {
            "type": t,
            "tag": f"task_{data.get('owner_task_id')}",
            "title": _TERMINAL_TITLE.get(state, "任务结束"),
            "body": f"会话 {_short(sid)} 的任务已结束（{state}）",
            "url": f"/?session_id={sid}" if sid else "/",
            "session_id": sid,
            "task_id": data.get("owner_task_id"),
            "status": state,
        }
    return None


async def _delete_sub(endpoint: str) -> None:
    def _d(conn):
        conn.execute(
            "DELETE FROM webpush_subscriptions WHERE endpoint=?", (endpoint,)
        )

    try:
        await db.atxn("chat", _d)
        logger.info(f"[WebPush] 清理失效订阅: {endpoint[:48]}…")
    except Exception as e:
        logger.warning(f"[WebPush] 删除订阅失败: {e!r}")


async def _push_one(
    sub: Dict[str, Any], payload: str, private_pem: str, sub_claim: str
) -> Optional[int]:
    """推给单个订阅; 返回 404/410 表示应删订阅, None 表示保留。"""

    def _send():
        from py_vapid import Vapid
        from pywebpush import WebPushException, webpush

        try:
            # pywebpush 的 str 入参按 raw/DER 解析(不是 PEM), 故先转 Vapid 实例 — 小欧-2026-11-29
            signer = Vapid.from_pem(private_pem.encode())
            webpush(
                subscription_info={
                    "endpoint": sub["endpoint"],
                    "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]},
                },
                data=payload,
                vapid_private_key=signer,
                vapid_claims={"sub": sub_claim},
                timeout=10,
            )
            return None
        except WebPushException as e:
            code = getattr(e.response, "status_code", None)
            return code if code in (404, 410) else None

    try:
        return await asyncio.to_thread(_send)
    except Exception as e:
        logger.warning(f"[WebPush] 推送异常 endpoint={sub['endpoint'][:48]}…: {e!r}")
        return None


async def _process_event(ev: Dict[str, Any]) -> None:
    """单条事件处理(翻译+逐订阅推送): 异常由调用方逐条隔离, 本函数不吞异常 — 小欧 2026-12-11"""
    data = ev.get("data") or {}
    # task_ended 的发起任务 id 已改名 owner_task_id; HITL 信封仍是 task_id, 按事件类型取 — 小欧-2026-12-06
    origin_task_id = (
        data.get("owner_task_id") if ev.get("type") == EVENT_TASK_ENDED
        else data.get("task_id")
    )
    sid = await _resolve_session_id(origin_task_id or "", ev.get("session_id"))
    item = _translate(ev, sid)
    if item is None:
        return
    subs = await _read_subs()
    if not subs:
        return
    _, private_pem = load_vapid()
    sub_claim = subject()
    payload = json.dumps(item, ensure_ascii=False)
    ev_type = ev.get("type")
    for sub in subs:
        if not _type_enabled(ev_type, data, sub["types"]):
            continue
        bad = await _push_one(sub, payload, private_pem, sub_claim)
        if bad:
            await _delete_sub(sub["endpoint"])


async def _replay_missed(last_seen: int) -> int:
    """溢出重订阅后从落库真源补放缺口事件(user_id>水位且类型在白名单), 返回推进后的水位。

    先 flash 屏障等在途事件落库再分页回放; 回放期间新队列照常收实时帧, 主循环按水位去重防重叠双推 — 小欧 2026-12-11"""
    from app.services.task import lifecycle_journal

    await bus.flush()
    sent_max = last_seen
    while True:
        rows = await lifecycle_journal.read_after(sent_max)
        if not rows:
            break
        for eid, etype, sid, payload in rows:
            if etype in _ALLOWED:
                try:
                    await _process_event(
                        {"event_id": eid, "type": etype, "session_id": sid, "data": payload})
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # 单条失败只记日志跳过, 不中断补放其余事件 — 小欧 2026-12-11
                    logger.warning(f"[WebPush] 补放单条失败 id={eid} type={etype}: {exc!r}")
            if eid > sent_max:
                sent_max = eid
        if len(rows) < lifecycle_journal.PAGE_SIZE:
            break
    return sent_max


async def run_webpush_sink() -> None:
    """常驻消费: 启动时拿一条队列, cancel 时 finally 退订。由 main.startup_event 经 spawn_bg 拉起。

    消费者永生不变式: 逐条处理失败只记日志跳过(水位处理前推进, 毒丸不循环), 循环本身不因单条异常退出;
    溢出哨兵时重订阅新队列并经落库真源补放缺口(_replay_missed) — 小欧 2026-12-11"""
    q = bus.subscribe()
    last_seen = bus.max_event_id  # 启动水位: 只消费订阅之后的新事件(与 SSE 端首连丢弃历史同口径, 不补推历史通知) — 小欧 2026-12-11
    logger.info("[WebPush] sink 已启动, 等待 task_ended / hitl_pending")
    try:
        while True:
            ev = await q.get()
            if ev.get("type") == "__disconnect__":
                # 总线溢出哨兵: 本消费者的旧队列已被清洗并摘除, 重订阅新队列继续消费(否则永久收不到事件) — 小欧 2026-12-11
                bus.unsubscribe(q)
                q = bus.subscribe()
                try:
                    last_seen = await _replay_missed(last_seen)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # 补放失败不杀循环: 下一条实时优先, 下次溢出再补 — 小欧 2026-12-11
                    logger.warning(f"[WebPush] 溢出补放失败(继续实时消费): {exc!r}")
                continue
            if ev.get("type") not in _ALLOWED:
                continue
            _eid = ev.get("event_id")
            if isinstance(_eid, int) and _eid > 0:
                if _eid <= last_seen:
                    continue  # 回放/实时重叠去重(水位已处理过) — 小欧 2026-12-11
                last_seen = _eid  # 处理前先推进水位: 单条失败不重试不循环(毒丸隔离), 失败已记日志 — 小欧 2026-12-11
            try:
                await _process_event(ev)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # 单条异常隔离: 记录跳过, 常驻循环永生(原外层 except 会整循环退出) — 小欧 2026-12-11
                logger.warning(f"[WebPush] 单条事件处理失败已跳过 type={ev.get('type')}: {exc!r}")
                continue
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.warning(f"[WebPush] sink 异常退出: {e!r}")
    finally:
        bus.unsubscribe(q)
        logger.info("[WebPush] sink 已停止")
