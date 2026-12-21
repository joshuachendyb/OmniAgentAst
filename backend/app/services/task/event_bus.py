# -*- coding: utf-8 -*-
# 2026-11-24 商量 - 新建: 生命周期事件总线。解决"订阅键是 task_id 但 task_id 会变"——
#   后台 shell 命令完成后 resume_session_with_notice 会新建 task_id + 新 StreamBuffer,
#   前端锚在旧 task_id 上不知有新任务, 只能靠 ChatPage 每 3 秒查 SQLite(GET /sessions/{id}/tasks)
#   轮询发现, 代价是最大 3 秒延迟、后台标签页被浏览器节流、每 3 秒一次库查询。
#   本模块提供比 task 更长寿的广播通道: 业务单点播报"任务起停/HITL 待处理"信封,
#   前端一条常驻 SSE(GET /chat/events)即时接流。
# 编辑历史:
# 2026-11-24 商量 - 初版: 全局单总线 + 事件带 session_id —— 本机单用户形态下连接数最省(1 条),
#   顶栏跨会话感知天然支持; 多用户时按 user 拆 dict[user_id, EventBus] 即可, 事件契约不变。
# 2026-12-04 小欧 - 新增 EVENT_BG_SHELL_DONE: 后台完成在路由入口无条件播报, 前端收到即对账 — 小欧-2026-12-04
# 2026-12-05 - 小欧 - 删除 EVENT_BG_SHELL_DONE: 后台终态并入 task_ended(带 kind), 事件模型归一
# 2026-12-08 - 小欧 - 游标播种失败改 fail-closed(不再从 0 起撞号丢事件), 交 main 降级; 明确单进程部署约束; 加 assert_single_worker 启动期断言 — 小欧-2026-12-08
# 2026-12-08 小欧 - 屏障 set_result 加 done 守卫: flush 超时会 cancel barrier future, 写协程再 set_result 抛 InvalidStateError 且无 except 兜底会终结写协程致可靠通道静默死亡
# 2026-12-11 小欧 - epoch 纪元往返整套删除: 持久化连续 id 后 epoch 不参与任何判断(前端回传后端从未读), 删字段+属性+ready回传, 库重置归零继续由游标越界判断负责 — 小欧 2026-12-11
# 2026-12-11 小欧 - 慢消费者溢出改断开哨兵: 队列满不再弃最旧静默丢帧(不可再生事件会丢且前端不断线不知情), 而是清队列+入 __disconnect__ 哨兵强制断连, 前端凭持久游标重连回放补齐(已落库真源不丢) — 小欧 2026-12-11
# 2026-12-12 小欧 - 播种改 max 防回绕(启动窗口已分配号不被覆盖); flush 改返回完成与否并记错(深度/最大号), 超时不再静默吞; 写队列积压节流告警 — 小欧-2026-12-12
# 2026-12-13 小欧 - 统一信封总线收口: publish_event 新增信封校验门(业务六事件缺 payload 键拒发记错, 防再平铺); 事件类型/信封校验/落库集合常量前移至类定义前单源声明(原定义在引用点之后靠调用时查找成立, 读码易误判) — 小欧-2026-12-13
# 2026-12-13 小欧 - 常量 HEARTBEAT_SECONDS 改名 EVENT_STREAM_HEARTBEAT_S 区分三线 ping(值 20 不变, 配置/线缆不变) — 小欧-2026-12-13
# 2026-12-13 小欧 - 全链路整改: 校验门下沉 publish 本体(直调旁路一并执法, 事实键白名单精确匹配+payload 子槽形状, 违约拒发记错不分配 id); publish/publish_event/publish_for_task 形参 payload 更名 data(data=整包信封, payload 仅为其中子槽, 消四义混用) — 小欧-2026-12-13
# 2026-12-13 小欧 - 事件名/事实键白名单/必落库集合/保活间隔/队列标记常量收口至 task_constant 单源, 本模块改导入复用(校验逻辑不变)
# 2026-12-13 小欧 - publish_for_task 形参 payload 改名 extra(实际语义=并入 data 顶层的额外键, HITL 传 {"payload":{...}} 得内容子槽), 消形参名与内容子槽撞义 — 小欧-2026-12-13
# 2026-12-14 小欧 - 信封校验: 事实键须齐全且不超事实+控制面键(心跳可带 hb_seq); task_ended payload 严格 result/runtime 两槽并校验条目表, 心跳 payload 只允许 runtime
# 2026-12-19 小欧 - 信封校验补 started/status_changed 槽白名单: started payload 只允许 label 且须为条目表, status_changed payload 必须为空(前端不消费); 原只有 ended/心跳受槽校验, 契约宽于消费面即漂移入口
# 2026-12-20 小欧 - 三堂会审整改: 二级槽执法改精确键集(secondary 在场时子槽须逐字齐全, 与Hub恒形产出面同口径, 杜绝空槽/缺子槽宽松帧) — 小欧-2026-12-20
# 2026-12-21 小欧 - 三级槽执法: started允许tertiary{ref定位符}、心跳允许tertiary{runtime}、终态允许tertiary{result}, 子槽键集精确校验与二级同口径 — 小欧-2026-12-21
# 2026-12-21 小欧 - started三级ref补kind执法: 按data.kind查TERTIARY_REF_PROVIDERS(无登记拒发/provider不符拒发), 与心跳/终态同口径; 心跳子槽键集改按schema槽声明派生(无runtime槽的kind拒发) — 小欧-2026-12-21
"""
event_bus — 生命周期事件总线（内存实时广播 + 持久可靠流）

与 StreamBuffer 的分工（两者不可合并）:
  StreamBuffer(按 task_id): 承载 AI 正文(thought/工具/回答), 有 seq + Journal + after_seq 续传, 不许丢;
  本模块(全局)            : 承载"变更信封"(任务起停/状态/HITL)。其中不可再生事件
                            (task_started/ended/status_changed/hitl_pending/settled) 同步入持久写队列,
                            落 lifecycle_events 表, 前端凭全局单调 id 任意断线/重启精确续传;
                            task_heartbeat 是可再生遥测, 只广播不入库(下拍自愈)。

可靠性模型(2026-12-07 升级):
  · 不可再生事件: 落库为真源, 实时投递只是"叫醒", 丢了由回放补齐(不再依赖对账);
  · 可再生事件(心跳): at-least-once 广播 + 丢弃保最新, 丢拍无害;
  · 订阅者队列满改清队列+__disconnect__ 哨兵强制断连: SSE 端点凭持久游标重连回放补齐,
    常驻消费者(如 WebPush sink)收到哨兵重订阅新队列——均不自认丢帧且能自愈。

设计约束: publish 必须同步、无 await、O(订阅者数), 允许在 asyncio.Lock 内调用
  (任务诞生广播发生在 task_registry.register_task 的锁内); 落库由独立单写协程异步完成。
部署约束: id 由进程内计数器分配并播种自 DB 最大值, 仅支持单 worker; 多进程部署须改由 DB 分配 id — 小欧-2026-12-08
"""
import asyncio
import os
from typing import Any, Dict, Optional, Set

from app.logger import logger
from app.services.task.task_constant import (  # 2026-12-13 小欧 - 事件名与事实键白名单单一真源收口至 task_constant
    _Q_BARRIER,
    _Q_EV,
    _Q_STOP,
    _SUB_QUEUE_MAX,
    _WORKER_ENV_VARS,
    EVENT_CONTROL_KEYS,
    EVENT_FACT_KEYS,
    EVENT_TASK_ENDED,
    EVENT_TASK_FINAL_SUMMARY,
    EVENT_TASK_HEARTBEAT,
    EVENT_TASK_STARTED,
    EVENT_TASK_STATUS_CHANGED,
    FINAL_SUMMARY_STATUSES,
    PERSISTED_EVENT_TYPES,
    SECONDARY_SCHEMA,
    TERTIARY_REF_PROVIDERS,
    TERTIARY_SCHEMA,
)
from app.services.task.task_payload import validate_entries

# 队列上限/保活间隔/worker 环境变量面/队列标记均已收口至 task_constant(2026-12-13), 本模块导入复用


def assert_single_worker() -> None:
    """部署约束断言: 生命周期事件 id 由进程内计数器分配并播种自 DB 最大值, 仅支持单 worker。

    多 worker 会各自播种同一 max_id 后并行自增, 撞号被 lifecycle_events 的 INSERT OR IGNORE
    静默吞掉导致丢事件。部署栈以环境变量显式声明 worker>1 时 fail-fast, 把"仅单 worker"
    从口头约束升级为启动期可检测断言 — 小欧-2026-12-08
    """
    for var in _WORKER_ENV_VARS:
        raw = os.environ.get(var, "").strip()
        if raw.isdigit() and int(raw) > 1:
            raise RuntimeError(
                f"[EventBus] 检测到 {var}={raw}: 生命周期事件 id 仅进程内分配, "
                f"多 worker 会撞号丢事件, 请以单 worker 部署"
            )

#: 必落库集合 PERSISTED_EVENT_TYPES 与事实键白名单 EVENT_FACT_KEYS 已收口至 task_constant(2026-12-13), 本模块导入复用


#: 校验子槽键集按 kind 由其 schema 派生(不在场返回 None=该 kind 无此级, 出现即违约):
#: 心跳只带 runtime 槽; 终态二级带 schema 槽声明并集、三级带 result 槽。全局并集会错误放行无 schema 的 kind(如 shell)。 — 小欧-2026-12-21
def _heartbeat_slot_keys(kind: Any, schema: Dict[str, Dict[str, Dict[str, Any]]]) -> Optional[frozenset[str]]:
    # 按schema槽声明派生: 无runtime/both槽的kind心跳也不得带该级子槽(与Hub产出面同口径) — 小欧-2026-12-21
    spec = schema.get(kind)
    if not spec or not any(s["slot"] in ("runtime", "both") for s in spec.values()):
        return None
    return frozenset({"runtime"})


def _ended_secondary_keys(kind: Any) -> Optional[frozenset[str]]:
    schema = SECONDARY_SCHEMA.get(kind)
    return frozenset({spec["slot"] for spec in schema.values()}) if schema else None


def _ended_tertiary_keys(kind: Any) -> Optional[frozenset[str]]:
    schema = TERTIARY_SCHEMA.get(kind)
    if schema is None:
        return None
    return frozenset({"result"}) if any(
        spec["slot"] in ("result", "both") for spec in schema.values()) else frozenset()


def _validate_secondary_slot(sec: Any, expected: Optional[frozenset[str]]) -> bool:
    """二级/三级主槽形状执法(共用): dict, 键集与 expected 逐字一致(在场即恒形子槽, 空表与缺子槽拒发), 各子槽为条目表或 None(空表合法); expected=None(kind 无此级 schema)一律拒发 — 小欧-2026-12-20。"""
    if expected is None:
        return False
    if not isinstance(sec, dict) or set(sec.keys()) != expected:
        return False
    return all(v is None or validate_entries(v) for v in sec.values())


def _validate_tertiary_ref(ref: Any) -> bool:
    """三级定位符执法: {provider,id} 双非空str(机读身份非条目表) — 小欧-2026-12-21。"""
    return (isinstance(ref, dict) and set(ref.keys()) == {"provider", "id"}
            and all(isinstance(ref[k], str) and ref[k] for k in ("provider", "id")))


def validate_event_envelope(event_type: str, data: Any) -> bool:
    """统一信封执法: 业务事件事实键齐全且不超事实+控制面键, payload 为 None/dict;
    task_started 的 payload 只含 label 子槽且为条目表, 可另带 tertiary{ref} 定位符; task_status_changed 的 payload 必须为空
    (状态变化无附加内容, 前端不消费); task_ended 的 payload 必须含 result/runtime 两子槽(条目表/null),
    可另带 secondary{runtime,result} 与 tertiary{result}; 心跳 payload 只含 runtime, 可另带 secondary{runtime} 与 tertiary{runtime}。未知事件类型
    只要求 data 为 dict 且 payload 键(若有)形状合法。 — 小欧-2026-12-14
    2026-12-19 小欧 - 补 started/status_changed 槽白名单: 此前仅 ended/心跳受执法, started 可夹带任意
    子槽而前端只消费 label, status_changed 载荷前端完全不消费, 契约宽于消费面即漂移入口。"""
    if not isinstance(data, dict):
        return False
    fact_keys = EVENT_FACT_KEYS.get(event_type)
    if fact_keys is None:
        payload = data.get("payload")
        return payload is None or isinstance(payload, dict)
    allowed = fact_keys | EVENT_CONTROL_KEYS.get(event_type, frozenset())
    if not fact_keys <= set(data.keys()) <= allowed:
        return False
    payload = data["payload"]
    if payload is not None and not isinstance(payload, dict):
        return False
    if event_type == EVENT_TASK_FINAL_SUMMARY:
        if data.get("status") not in FINAL_SUMMARY_STATUSES:
            return False
    if event_type == EVENT_TASK_STARTED:
        if payload is not None:
            if set(payload.keys()) - {"label", "tertiary"}:
                return False
            if payload.get("label") is not None and not validate_entries(payload["label"]):
                return False
            if payload.get("tertiary") is not None:
                ter = payload["tertiary"]
                if not isinstance(ter, dict) or set(ter.keys()) != {"ref"}:
                    return False
                if not _validate_tertiary_ref(ter["ref"]):
                    return False
                # kind执法(与心跳/终态同口径): 无三级定位符登记的kind拒发tertiary, provider须与登记一致 — 小欧-2026-12-21
                if TERTIARY_REF_PROVIDERS.get(data.get("kind")) != ter["ref"]["provider"]:
                    return False
    if event_type == EVENT_TASK_STATUS_CHANGED:
        if payload:
            return False
    if event_type == EVENT_TASK_HEARTBEAT:
        if payload is not None:
            if set(payload.keys()) - {"runtime", "secondary", "tertiary"}:
                return False
            if payload.get("runtime") is not None and not validate_entries(payload["runtime"]):
                return False
            if payload.get("secondary") is not None and not _validate_secondary_slot(
                    payload["secondary"], _heartbeat_slot_keys(data.get("kind"), SECONDARY_SCHEMA)):
                return False
            if payload.get("tertiary") is not None and not _validate_secondary_slot(
                    payload["tertiary"], _heartbeat_slot_keys(data.get("kind"), TERTIARY_SCHEMA)):
                return False
    if event_type == EVENT_TASK_ENDED:
        if (not isinstance(payload, dict)
                or not {"result", "runtime"} <= set(payload.keys())
                or set(payload.keys()) - {"result", "runtime", "secondary", "tertiary"}):
            return False
        if not validate_entries(payload["result"]):
            return False
        if payload["runtime"] is not None and not validate_entries(payload["runtime"]):
            return False
        if payload.get("secondary") is not None and not _validate_secondary_slot(
                payload["secondary"], _ended_secondary_keys(data.get("kind"))):
            return False
        if payload.get("tertiary") is not None and not _validate_secondary_slot(
                payload["tertiary"], _ended_tertiary_keys(data.get("kind"))):
            return False
    return True


class EventBus:
    """全局事件总线: 单生产者(业务单点) → 多订阅者(每条 SSE 连接) — 商量 2026-11-24"""

    def __init__(self) -> None:
        self._subscribers: Set[asyncio.Queue] = set()
        self._next_id = 0
        # epoch 纪元字段已删(2026-12-11): id 持久化跨重启连续后其清游标职能被"游标>库内最大id"归零取代, 往返无消费纯误导 — 小欧 2026-12-11
        # 持久写通道: 单写协程顺序落库, 与实时广播解耦。None = 尚未启动(startup 前)。
        self._persist_q: Optional["asyncio.Queue"] = None
        self._writer_task: Optional["asyncio.Task"] = None

    @property
    def max_event_id(self) -> int:
        """当前已分配的最大事件 id(常驻消费者启动水位/诊断用; 同步读, int 赋值原子) — 小欧 2026-12-11"""
        return self._next_id

    def subscribe(self) -> "asyncio.Queue[Dict[str, Any]]":
        """新增订阅者, 返回其专属队列 — 商量 2026-11-24"""
        q: "asyncio.Queue[Dict[str, Any]]" = asyncio.Queue(maxsize=_SUB_QUEUE_MAX)
        self._subscribers.add(q)
        logger.info(f"[EventBus] 新订阅者, 在线 {len(self._subscribers)} 个")
        return q

    def unsubscribe(self, q: "asyncio.Queue[Dict[str, Any]]") -> None:
        self._subscribers.discard(q)
        logger.info(f"[EventBus] 订阅者离开, 在线 {len(self._subscribers)} 个")

    def publish(
        self,
        event_type: str,
        data: Dict[str, Any],
        session_id: Optional[str] = None,
    ) -> None:
        """广播一条信封 — 同步、无 await、O(订阅者数), 可在 asyncio.Lock 内调用 — 商量 2026-11-24

        不可再生事件(task 起停/状态/HITL)在此同步入持久写队列, 与实时广播解耦;
        心跳等可再生遥测只广播不入库, 且不推进全局游标(event_id=0),
        避免客户端续传游标越过库内最大 id 而跳过后续真事件。— 小欧-2026-12-07
        """
        # 信封校验门(本体执法, 直调 publish 的旁路一并拦截): 违约拒发记错, 且不分配全局 id — 小欧-2026-12-13
        if not validate_event_envelope(event_type, data):
            logger.error(f"[EventBus] 信封违约拒发 type={event_type} keys={sorted(data) if isinstance(data, dict) else type(data).__name__}")
            return
        if event_type == EVENT_TASK_HEARTBEAT:
            event_id = 0                     # 可再生, 不入库、不占全局游标
        else:
            self._next_id += 1
            event_id = self._next_id
        ev: Dict[str, Any] = {
            "event_id": event_id,
            "type": event_type,
            "session_id": session_id,
            "data": data,
        }
        for q in tuple(self._subscribers):
            try:
                q.put_nowait(ev)
            except asyncio.QueueFull:
                # 慢消费者溢出: 不再弃最旧静默丢帧(不可再生事件会丢且连接不断开前端无从知晓), 改清队列+断开哨兵强制断连 —— 前端凭持久游标重连回放补齐; 同步操作不阻塞生产者 — 小欧 2026-12-11
                logger.warning(f"[EventBus] 订阅者队列溢出({_SUB_QUEUE_MAX}), 强制断连 type={event_type}")
                self._subscribers.discard(q)
                try:
                    while not q.empty():
                        q.get_nowait()
                    q.put_nowait({"event_id": -2, "type": "__disconnect__", "session_id": None, "data": {}})
                except Exception:
                    pass
        # 持久写: 队列无界(生命周期事件低频), 绝不丢; 落库异常由 writer 记 error, 不影响实时广播
        if event_id and self._persist_q is not None and event_type in PERSISTED_EVENT_TYPES:
            self._persist_q.put_nowait((_Q_EV, ev))

    async def start_persistence(self) -> None:
        """启动持久写通道: 播种全局游标(DB 最大值) + 起单写协程。幂等。
        必须在对外服务前(startup)调用, 否则 _next_id 从 0 起可能与库内 id 冲突。— 小欧-2026-12-07
        """
        assert_single_worker()   # 多 worker 下 id 会撞号丢事件, 先于播种 fail-fast — 小欧-2026-12-08
        if self._persist_q is not None:
            return
        from app.services.task import lifecycle_journal
        # 2026-12-08 小欧 播种失败绝不降级为 0: 表 id 非 AUTOINCREMENT, 从 0 起必与库内旧行撞号,
        #   INSERT OR IGNORE 会静默吞掉新事件。此处 fail-closed 交给 main 走"可靠通道不可用"降级
        #   (实时广播仍可用, 仅不落库/不可回放), 由 main 记错并跳过启动。
        try:
            self._next_id = max(self._next_id, await lifecycle_journal.max_id())  # 2026-12-12 小欧 - 防播种竞态回绕: 播种前已分配的 id 不得被覆盖复用
        except Exception as exc:
            logger.error(f"[EventBus] 游标播种失败, 拒绝启动持久通道(防 id 重号丢事件): {exc!r}")
            raise
        self._persist_q = asyncio.Queue()
        self._writer_task = asyncio.create_task(self._persist_loop(), name="event-bus:persist")
        logger.info(f"[EventBus] 生命周期持久通道已启动, 起始 id={self._next_id}")

    async def _persist_loop(self) -> None:
        """单写协程: 顺序消费队列 → lifecycle_journal.append, 落库顺序 = 广播顺序。"""
        from app.services.task import lifecycle_journal
        q = self._persist_q
        assert q is not None
        while True:
            item = await q.get()
            try:
                kind = item[0]
                if kind == _Q_STOP:
                    return
                if kind == _Q_BARRIER:
                    # flush 超时会 cancel 该 future, set_result 对已取消 future 抛 InvalidStateError;
                    # 写协程无 except 兜底, 一旦抛出即终结 → 后续事件永不落库(可靠通道静默死亡)。故先判 done
                    if not item[1].done():
                        item[1].set_result(True)
                    continue
                ev = item[1]
                try:
                    await lifecycle_journal.append(
                        ev["event_id"], ev.get("session_id"), ev["type"], ev["data"])
                except Exception as exc:
                    logger.error(
                        f"[EventBus] 生命周期事件落库失败(可靠通道降级) "
                        f"id={ev.get('event_id')} type={ev.get('type')}: {exc!r}")
            finally:
                q.task_done()
                _depth = q.qsize()  # 2026-12-12 小欧 - 无界队列深度告警(节流: 每跨千报一次), 防写滞后静默堆积
                if _depth >= 1000 and _depth % 1000 == 0:
                    logger.warning(f"[EventBus] 持久写队列积压 depth={_depth} max_id={self._next_id}")

    async def flush(self, timeout: float = 3.0) -> bool:
        """屏障: 等待此前入队事件全部落库。供 SSE 回放前收敛, 消除"已发布未落库"与
        "回放已读库"之间的缝隙。写通道未启动或无积压时立即返回 True。
        返回 False=屏障未完成(队列中仍有事件未落库), 调用方须重试或保留水位, 不得静默放行。— 小欧-2026-12-07, 2026-12-12 小欧 改返回值契约
        """
        if self._persist_q is None:
            return True
        fut = asyncio.get_running_loop().create_future()
        self._persist_q.put_nowait((_Q_BARRIER, fut))
        try:
            await asyncio.wait_for(fut, timeout)
            return True
        except Exception as exc:
            logger.error(f"[EventBus] flush 屏障超时未完成 depth={self._persist_q.qsize()} max_id={self._next_id}: {exc!r}")  # 2026-12-12 小欧 - 超时不再吞没: 记错并回 False 由调用方处置
            return False

    async def stop_persistence(self) -> None:
        """停机时并入 STOP 标记, 排空在途事件后退出。— 小欧-2026-12-07"""
        if self._persist_q is None:
            return
        self._persist_q.put_nowait((_Q_STOP, None))
        if self._writer_task is not None:
            try:
                await asyncio.wait_for(self._writer_task, 5.0)
            except Exception:
                self._writer_task.cancel()
        self._persist_q = None
        self._writer_task = None


#: 全局单总线 — 商量 2026-11-24
bus = EventBus()


def publish_event(
    event_type: str,
    data: Dict[str, Any],
    session_id: Optional[str] = None,
) -> None:
    """业务播报入口 — 同步, 任何层任何时刻可调(含锁内); 播报失败绝不影响主流程 — 商量 2026-11-24
    信封校验在 publish 本体执法(事实键精确白名单), 本门面只负责异常兜底 — 小欧-2026-12-13"""
    try:
        bus.publish(event_type, data, session_id)
    except Exception as e:
        logger.warning(f"[EventBus] 播报失败 type={event_type}: {e}")


def publish_for_task(
    event_type: str,
    task_id: str,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    # extra=并入 data 顶层的额外键(HITL 调用方传 {"payload": {...}} 即得内容子槽), 与 publish_event 的 data 整包形参区分 — 小欧-2026-12-13
    """按 task_id 反查 session_id 后播报 — 供 HITL 等只知 task_id 的调用点使用 — 商量 2026-11-24

    task 已从注册表移除(收尾窗口)时 session_id 为 None: 前端主要按全局唯一的 task_id 匹配,
    session_id 仅用于顶栏跨会话感知, 缺失不致命。
    """
    from app.services.task.task_state import running_tasks

    task = running_tasks.get(task_id)
    session_id = task.get("session_id") if task else None
    data = dict(extra or {})
    data["task_id"] = task_id
    publish_event(event_type, data, session_id)


async def start_lifecycle_persistence() -> None:
    """startup 调用: 起生命周期持久写通道并播种全局游标。— 小欧-2026-12-07"""
    await bus.start_persistence()


async def stop_lifecycle_persistence() -> None:
    """shutdown 调用: 排空在途事件后停写。— 小欧-2026-12-07"""
    await bus.stop_persistence()


__all__ = [
    "EventBus",
    "bus",
    "publish_event",
    "publish_for_task",
    "start_lifecycle_persistence",
    "stop_lifecycle_persistence",
    "validate_event_envelope",
    "assert_single_worker",
]
