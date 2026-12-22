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
# 2026-12-12 小欧 - 可靠性收口: 读订阅瞬时故障上抛不伪装空订阅; 水位改处理成功后推进(全部带号事件推进), 失败保留下一帧重试一次; 补放屏障两次未完成保留水位; 逐订阅并发推送; "永生"表述限定为单条失败不退出循环 — 小欧-2026-12-12
# 2026-12-13 小欧 - HITL 推送改读统一信封 payload(hitl_id/hitl_kind/count), 原平铺 kind 读口删除(与外壳 kind 同名冲突) — 小欧-2026-12-13
# 2026-12-13 小欧 - 事件名常量收口至 task_constant 单源, 本模块改导入复用(推送过滤逻辑不变)
# 2026-12-21 小欧 - 审计整改: 401/403(鉴权失败)保留订阅并记显式错误(服务端分不清 VAPID 轮换与时钟/配置),
#   由前端对账发现密钥不符后退订旧端点并重订; 推送补 TTL(pywebpush 默认 0 会让浏览器离线时的通知直接丢弃);
#   HITL 无会话定位时正文不再出现 "会话 —"。 — 小欧-2026-12-21
# 2026-12-22 小欧 - 可观测性: 补推送成功与"无目标订阅"日志; 原仅在失败时记录, 无法判断是否推送过。
# 2026-12-22 小欧 - 通知信息丰富化: 按类型给图标(HITL 另加常驻+操作按钮), 提示音开关随订阅下发 silent; 仅带定位不带正文的隐私性质不变。
# 2026-12-22 小欧 - 载荷构造提为模块级函数(silent 逐订阅注入可独立验证), HITL 图标改字典回退防未知 kind 抛错; import 多行归一。
# 2026-12-22 小欧 - 会审整改: state 缺失/非字符串不再默认 completed(防误报完成绿), 落 unknown 走通用标题与图标
# 2026-12-22 小欧 - 会审整改: 零订阅显式记日志; 日志中的 endpoint 改哈希短引, 不泄露能力 URL。 — 小欧-2026-12-22
"""webpush_sink — EventBus 的 WebPush 常驻消费者 — 小欧 2026-11-29"""
import asyncio
import hashlib
import json
from typing import Any, Dict, List, Optional

from app.db import db
from app.logger import logger
from app.services.push import DEFAULT_TYPES
from app.services.push.vapid import load_vapid, subject
from app.services.task.event_bus import bus
from app.services.task.task_constant import (  # 2026-12-13 小欧 - 收口至 task_constant 单源
    EVENT_HITL_PENDING,
    EVENT_TASK_ENDED,
)

_ALLOWED = {EVENT_TASK_ENDED, EVENT_HITL_PENDING}
_TERMINAL_TITLE = {
    "completed": "任务完成",
    "failed": "任务失败",
    "cancelled": "任务已取消",
}
# 浏览器离线时推送服务可保留的时长: pywebpush 默认 ttl=0 会直接丢弃离线通知 — 小欧-2026-12-21
_PUSH_TTL_S = 24 * 60 * 60
# 通知图标按语义分流(192x192 PNG, 与 PWA 图标同尺寸); 未知状态回退通用铃铛
_TERMINAL_ICON = {
    "completed": "/notify-completed.png",
    "failed": "/notify-failed.png",
    "cancelled": "/notify-cancelled.png",
}
_HITL_ICON = {
    "question": "/notify-hitl-question.png",
    "confirm": "/notify-hitl-confirm.png",
}


def _short(sid: Optional[str]) -> str:
    return (sid or "")[:8] or "—"


def _ep_ref(endpoint: str) -> str:
    """endpoint 日志短引: 能力 URL 不进日志, 仅留可关联的哈希前缀。"""
    return hashlib.sha256((endpoint or "").encode("utf-8")).hexdigest()[:12]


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
        _payload = data.get("payload") or {}
        return ("hitl_question" if _normalize_kind(_payload.get("hitl_kind")) == "question" else "hitl_confirm") in types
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
            "SELECT endpoint, p256dh, auth, enabled_types, sound_enabled "
            "FROM webpush_subscriptions"
        ).fetchall()
        return [
            {
                "endpoint": r[0],
                "p256dh": r[1],
                "auth": r[2],
                "types": _parse_types(r[3]),
                "sound": bool(r[4]),
            }
            for r in rows
        ]

    # 2026-12-12 小欧 - DB 瞬时故障向上抛, 不得伪装成"无订阅"被水位推进吞掉推送; 调用方按保留水位重试
    try:
        return await db.atxn("chat", _q)
    except Exception as e:
        logger.warning(f"[WebPush] 读取订阅失败: {e!r}")
        raise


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
        payload = data.get("payload") or {}
        hitl_id = payload.get("hitl_id") or ""
        kind = _normalize_kind(payload.get("hitl_kind"))
        where = f"会话 {_short(sid)} " if sid else ""
        if kind == "question":
            title = "待回答"
            body = f"{where}有 {payload.get('count', 0)} 道题等你回答"
        else:
            title = "待确认"
            body = f"{where}有工具操作待确认"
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
            "icon": _HITL_ICON.get(kind, "/icon-192.png"),
            # 等人工介入的通知不应自动消失(Windows 支持 requireInteraction)
            "requireInteraction": True,
            "actions": [{"action": "open", "title": "打开会话" if sid else "打开"}],
        }
    if t == EVENT_TASK_ENDED:
        _raw_state = data.get("state")
        state = _raw_state if isinstance(_raw_state, str) and _raw_state else "unknown"
        if not sid:
            # 无会话定位 = 台账缺失的兜底播报(或已删会话), 没有可跳转的会话页, 不推 — 小欧-2026-12-05
            return None
        return {
            "type": t,
            "tag": f"task_{data.get('owner_task_id')}",
            "title": _TERMINAL_TITLE.get(state, "任务结束"),
            "body": f"会话 {_short(sid)} 的任务已结束（{state if state in _TERMINAL_TITLE else '状态未知'}）",
            "url": f"/?session_id={sid}" if sid else "/",
            "session_id": sid,
            "task_id": data.get("owner_task_id"),
            "status": state,
            "icon": _TERMINAL_ICON.get(state, "/icon-192.png"),
        }
    return None


def _payload_for(item: Dict[str, Any], sound: bool) -> str:
    """通知载荷: 注入逐订阅提示音偏好(silent = not sound), 其余字段整批共享 — 小欧 2026-12-22"""
    return json.dumps({**item, "silent": not sound}, ensure_ascii=False)


async def _delete_sub(endpoint: str) -> None:
    def _d(conn):
        conn.execute(
            "DELETE FROM webpush_subscriptions WHERE endpoint=?", (endpoint,)
        )

    try:
        await db.atxn("chat", _d)
        logger.info(f"[WebPush] 清理失效订阅 ep={_ep_ref(endpoint)}")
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
                ttl=_PUSH_TTL_S,
            )
            logger.info(f"[WebPush] 推送成功 ep={_ep_ref(sub['endpoint'])}")
            return None
        except WebPushException as e:
            code = getattr(e.response, "status_code", None)
            if code in (401, 403):
                # 可能是 VAPID 轮换(旧订阅永久无效)也可能是时钟/配置错误: 服务端分不清, 不删行。
                # 前端对账确认密钥不符时会主动删旧 endpoint 并重订, 时钟偏移修复后推送自动恢复。
                logger.error(
                    f"[WebPush] 推送鉴权失败({code}), 保留订阅待前端对账 ep={_ep_ref(sub['endpoint'])}"
                )
                return None
            return code if code in (404, 410) else None

    try:
        return await asyncio.to_thread(_send)
    except Exception as e:
        logger.warning(f"[WebPush] 推送异常 ep={_ep_ref(sub['endpoint'])}: {e!r}")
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
        logger.info(f"[WebPush] 无订阅, 跳过推送 type={ev.get('type')}")
        return
    _, private_pem = load_vapid()
    sub_claim = subject()
    ev_type = ev.get("type")
    # 2026-12-12 小欧 - 逐订阅并发推送: 单条 10s 超时不再串行拖住整批
    targets = [s for s in subs if _type_enabled(ev_type, data, s["types"])]
    if not targets:
        logger.info(f"[WebPush] 无目标订阅(已按三级设置过滤) type={ev_type} subs={len(subs)}")
        return

    results = await asyncio.gather(
        *(_push_one(s, _payload_for(item, s["sound"]), private_pem, sub_claim) for s in targets),
        return_exceptions=True)
    for sub, res in zip(targets, results):
        if isinstance(res, Exception):
            logger.warning(f"[WebPush] 推送异常 ep={_ep_ref(sub['endpoint'])}: {res!r}")
        elif res:
            await _delete_sub(sub["endpoint"])


async def _replay_missed(last_seen: int) -> int:
    """溢出重订阅后从落库真源补放缺口事件(user_id>水位且类型在白名单), 返回推进后的水位。

    先 flash 屏障等在途事件落库再分页回放; 回放期间新队列照常收实时帧, 主循环按水位去重防重叠双推 — 小欧 2026-12-11"""
    from app.services.task import lifecycle_journal

    # 2026-12-12 小欧 - 屏障未完成不得读库补放: 重试一次仍未完成抛错, 调用方保留水位待下次重试(不密封缺口)
    if not await bus.flush() and not await bus.flush():
        raise RuntimeError("[WebPush] flush 屏障两次未完成, 保留水位待重试")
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
                except Exception as exc:  # 2026-12-12 小欧 - 单条失败不推进水位并停止本轮补放(瞬时故障可待下次重试; 毒丸由下次溢出时同样停在此条, 不再静默跳过)
                    logger.warning(f"[WebPush] 补放单条失败 id={eid} type={etype}: {exc!r}")
                    return sent_max
            if eid > sent_max:
                sent_max = eid
        if len(rows) < lifecycle_journal.PAGE_SIZE:
            break
    return sent_max


async def run_webpush_sink() -> None:
    """常驻消费: 启动时拿一条队列, cancel 时 finally 退订。由 main.startup_event 经 spawn_bg 拉起。

    消费者不变式: 单条失败不退出循环(2026-12-12 小欧 订正"永生"表述——外层异常仍退出循环并退订, 由启动监督拉起); 水位仅在处理成功后推进, 失败事件保留待下一帧前重试一次;
    溢出哨兵时重订阅新队列并经落库真源补放缺口(_replay_missed) — 小欧 2026-12-11"""
    q = bus.subscribe()
    pending_ev = None  # 2026-12-12 小欧 - 处理失败保留的事件: 下一帧处理前重试一次, 再失败丢弃防毒丸头堵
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
                pending_ev = None  # 补放已从落库真源覆盖缺口(含保留事件), 清保留
                continue
            _eid = ev.get("event_id")
            _has_id = isinstance(_eid, int) and _eid > 0
            if pending_ev is not None:  # 2026-12-12 小欧 - 上一帧失败先重试一次(瞬时 DB 故障自愈); 再失败丢弃并推进至其 id, 防毒丸永久头堵
                _piv = pending_ev.get("event_id")
                try:
                    await _process_event(pending_ev)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning(f"[WebPush] 保留事件重试仍失败丢弃 id={_piv}: {exc!r}")
                if isinstance(_piv, int) and _piv > last_seen:
                    last_seen = _piv
                pending_ev = None
            if ev.get("type") not in _ALLOWED:
                if _has_id and _eid > last_seen:  # 2026-12-12 小欧 - 水位对全部带 id 事件推进: 非白名单只跳过处理, 不跳水位
                    last_seen = _eid
                continue
            if _has_id and _eid <= last_seen:
                continue  # 回放/实时重叠去重(水位已处理过) — 小欧 2026-12-11
            try:
                await _process_event(ev)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # 单条异常隔离: 保留水位待下一帧重试一次, 不推进(2026-12-12 小欧)
                logger.warning(f"[WebPush] 单条事件处理失败已跳过 type={ev.get('type')}: {exc!r}")
                pending_ev = ev
                continue
            if _has_id:  # 成功后才推进水位 — 小欧 2026-12-12
                last_seen = _eid
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.warning(f"[WebPush] sink 异常退出: {e!r}")
    finally:
        bus.unsubscribe(q)
        logger.info("[WebPush] sink 已停止")
