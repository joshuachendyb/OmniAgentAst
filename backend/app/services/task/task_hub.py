# -*- coding: utf-8 -*-
# 修改历史:
# 2026-12-05 小欧 新建: 后台任务治理 Hub(唯一台账 + 控制口 + 快照口)。
#   线程模型: RLock 只保护台账; 锁内不 await、不回调、不播报; 播报与 Task.cancel 经主循环投递。
# 2026-12-05 小欧 全系统整改: ①取消意图集合根治窗口竞态; ②handle 判活; ③指标环可查;
#   ④event_fields 下沉 kind 专属字段(Hub 零 if kind, 新 kind 零改动); ⑤无 loop 回调全留主循环防跨线程;
#   ⑥僵尸满显式释放槽位防配额泄漏; ⑦旧配置键一次性告警; ⑧hub_cancel_latency_ms 埋点。
# 2026-12-05 小欧 深度场景测试整改: ①僵尸项执行体回报归还槽位; ②取消意图仅
#   requested>0 或 matched==0 时写, 防 owner 意图污染后续新任务; ③重复登记已取消任务重挂回调
#   与看护; ④handle 不可判活时不误标 killed, 按回调结果快速收敛; ⑤修正 requested(list) 与 int
#   比较的 TypeError(曾致所有取消意图静默失效); ⑥配置 0 不再被 or 吞成缺省(终态保留/超时窗口);
#   ⑦已终态任务跳过取消回调; ⑧⑨async 取消回调与僵尸重试回调加 wait_for 限时防 hang 阻塞。
# 2026-12-05 小欧 治理对账整改: ①周期对账收敛"句柄已退出仍活跃"的残留(按种类落终态并归还槽位);
#   ②新增 set_handle 三段式句柄挂载(先登记后提交, 消除 shell 完成早于登记的窗口);
#   ③终态未知任务也播 task_ended(消费方不永久悬挂); ④预占/登记遇治理故障补记账、补插记录,
#   防逻辑槽永久泄漏; ⑤配额读配置移出锁(锁内无外部 I/O); ⑥会话快照对无 session_id 的项按
#   owner 归属兜底; ⑦补发待确认项收敛仅限 owner 会话任务自身已收敛; ⑧新增 state_of 供调用方
#   区分"无台账"与"状态未变", 消除重复播报; ⑨僵尸重试与取消看护同口径限时; ⑩取消看护窗口
#   默认 8s(原 5s 与宿主收尾 5s 相撞)。
# 2026-12-05 小欧 复核整改: ①收敛终态事件状态与台账同值(原先写死 cancelled, 与 failed 台账矛盾);
#   ②全局并发上限 0 按"不限制"处理(原先 0 会拒绝全部任务); ③补发待确认项判定改锁内读取;
#   ④WebPush 对无会话定位的终态不推送(避免空通知)。
# 2026-12-06 小欧 字段命名统一: 生命周期事件的发起任务 id 由 task_id 改 owner_task_id, 任务状态由
#   status 改 state, 与 TaskRecord/快照/前端 store 同名字段对齐; 三个 data 构造器的形参 status 同步改 state。
# 2026-12-07 小欧 运行期遥测: TaskRecord 增采样回调/最近快照/心跳序号与相位(内部字段, 不进公开投影);
#   心跳循环只发活跃项、随机相位散开, 采样与发送在锁外; 新增 current/describe 单条只读口。
# 2026-12-07 小欧 收敛一致化: _converge 与 finish 同口径断开采样闭包(rec.sample=None), 防僵尸/超时
#   收敛后仍持有执行体引用。
# 2026-12-07 小欧 结果入口对齐设计 6.3: 台账/事件/快照统一 result{ref, summary} 对象, 取代扁平
#   result_ref; shell 落 ref=输出文件(summary 空), delegate 落 summary=结论摘要(ref 空) — 小欧-2026-12-07
# 2026-12-07 小欧 开始事件补 state: 开始态是台账事实(登记即 running), _started_data 明确携带
#   rec.state, 前端不再靠默认值猜 — 小欧-2026-12-07
# 2026-12-07 小欧 心跳间隔随事件下发: _started_data 与 _runtime_state 均携带 heartbeat_interval_s,
#   前端据事件值校正失联阈值(不再硬编码 20), 配置热更后下一拍即生效 — 小欧-2026-12-07
# 2026-12-07 小欧 心跳间隔缺省/下限常量化(_DEFAULT/_MIN_HEARTBEAT_INTERVAL_S), 消除散落魔法数 — 小欧-2026-12-07
# 2026-12-08 小欧 并发与收尾整改: ①register/_heartbeat_once 心跳间隔锁外取值(锁内零 stat I/O);
#   ②取消意图判定并入登记锁、cancel 意图写入并入匹配锁, 消除"扫描-写意图/登记-查意图"TOCTOU;
#   ③finish 锁外终态补偿采样, 收尾 exit_code/尾部落台账; ④心跳常驻协程改 spawn_bg;
#   ⑤attach_loop 启动失败回滚标志。 — 小欧-2026-12-08
# 2026-12-11 小欧 配置对账整改: chat 并发缺省不再读 agent.max_concurrent_tasks 旧键;
#   shell 并发不再读 tuning.concurrency.shell_max_background 旧键回退, 唯一真源 task_hub_kind_max.shell;
#   登记 tuning.task_hub.heartbeat_interval_s 设置项(禁 backward) — 小欧-2026-12-11
# 2026-12-12 小欧 - 配额归一委托全局助手 app.utils.coerce 单源(含非有限/布尔防御, 原本地拷贝删除); chat 配额钳下限 1(0 会令信号量永久排队, 与设置范围下限对齐) — 小欧-2026-12-12
# 2026-12-13 小欧 - 统一信封: _event_data/_started_data/_ended_data 改事实键+单一 payload(result/runtime 同槽, adapter 内容进 payload, 状态无内容=null), finish 终态采样回填 payload.runtime, _converge/chat_status_payload 同步补 payload; 心跳间隔收口单定义 heartbeat_interval_s(删透传门面, 私有改名公开供 chat 开始事件同源取数) — 小欧-2026-12-13
# 2026-12-13 小欧 - 公开投影黑名单改白名单(to_public_dict 只出前端消费恒定字段, snapshot 改先排序后投影) — 小欧-2026-12-13
# 2026-12-13 小欧 - 三线改名收口: _heartbeat_once 跳过无采样回调的记录(chat 不再发恒 null 心跳); _status_data 补公开供回退路径复用(删 chat_status_payload 手工复制); 心跳缺省/下限常量改名 _DEFAULT/_MIN_TASK_HEARTBEAT_INTERVAL_S(值不变) — 小欧-2026-12-13
# 2026-12-13 小欧 - 全链路整改: 采样子形状按 kind 白名单校验(SSE 与 GET 同源执法, 违约记错保留上次快照); hb_seq 改采样后递增(失败拍不再污染水位); _converge 收敛前终态采样(取消终态不再用陈旧残值); register 治理故障补插路径补发 started; snapshot 终态保留窗过滤删除(淘汰单一归 reconcile, 消双时钟) — 小欧-2026-12-13
# 2026-12-13 小欧 - KIND/状态词表/采样键集/配额与心跳常量收口至 task_constant 单源, 本模块改导入复用(台账逻辑不变); KIND/STATES/TERMINAL 不再经本模块导出
# 2026-12-13 小欧 - 复核整改: ①采样净化递归到嵌套子形状(NESTED_RUNTIME_KEYS, 消 current 内脏键致 GET 500); ②snapshot 锁外取一次 retain_s(消锁内读配置 stat); ③删 _runtime_state 死参 with_hb_seq(心跳处单点注入, 全仓无 True 调用); ④hb_seq 注释订正为如实描述(失败拍续发防前端误判失联, 非"不烧号") — 小欧-2026-12-13
# 2026-12-13 小欧 - 采样净化升级键+类型双执法(RUNTIME_PAYLOAD_TYPES 单源类型表, 非法字段单剔不陪绑, 嵌套非 dict/子字段非 str 剔除, 恒建新 dict 不改调用方入参) — 小欧-2026-12-13
# 2026-12-14 小欧 - elapsed_s 终态冻结: 终态以 finished_at 截止, 运行期才取当前时刻; 原先一律 now-started_at 使终态耗时仍增长, 与 finished_at_iso 矛盾且不可作前端计时校准源
# 2026-12-14 小欧 - 后台任务载荷整改: 载荷条目化({name?, value}), _runtime_state 改 payload.runtime 单路径;
#   _sanitize 改条目表执法(名字/值逐项校验, 嵌套对条目 value); finish 删 event_extra 与 payload.update, result 为条目表;
#   _ended_data 只出 {result, runtime} 两槽, 终态时间键统一 finished_at_iso; 孤儿终态同口径
# 2026-12-16 小欧 - result 缺省按 kind 收敛(RESULT_DEFAULT_KEYS): delegate 无 ref, 不再因缺省塞 ref 被白名单剔除并记 error
# 2026-12-16 小欧 - 条目校验收口 task_payload.validate_entry 单口(原两处内联同构校验删除, 逐项剔除口径不变)
# 2026-12-18 小欧 - 订正 _runtime_state docstring 一句(采样失败保留最近快照而非给 None; 仅注释, 逻辑不变) — 小欧-2026-12-18
# 2026-12-20 小欧 - 二级主槽落地: 采样扁平表按 SECONDARY_SCHEMA 分区(一级 runtime=status, 二级 runtime=四键); TaskRecord 增
#   secondary_runtime/secondary_result; 心跳与 /current 下发 payload.secondary.runtime, 终态帧/ /result 同构, 快照仅投影 artifacts;
#   终态 result 按 slot 拆分(artifacts 入二级 result), 净化器抽通用 _sanitize_entries 供两级共用(DRY)
# 2026-12-20 小欧 - 三堂会审整改: 空表净化不再误报未知kind(shell二级分区恒空致每拍ERROR的根因, 单点收口于_sanitize_entries);
#   _runtime_state docstring补二级快照口径; 新增函数docstring补署名日期 — 小欧-2026-12-20
# 2026-12-20 小欧 - LLM轮数归一级后二级runtime收敛三键(分区与导入期断言自动跟进, 逻辑不变); _sanitize_runtime_payload docstring同步 — 小欧-2026-12-20
# 2026-12-21 小欧 - 三级落地: TaskRecord增tertiary_runtime/result/ref三字段(快照只投影ref), 采样三分区(新增tertiary.runtime), finish/_converge按运行时快照步数+一级summary同源组装tertiary.result定稿, 终态帧并列tertiary{result}; 嵌套净化放行latest_step.step(int) — 小欧-2026-12-21
# 2026-12-21 小欧 - KISS全局整改: 嵌套类型声明进schema派生(_sanitize_entries按声明执法, 删NESTED_RUNTIME_KEYS); _payload_slots加terminal参数与_ended_payload双构造合一; 新增secondary_result_of与tertiary_result_of对称窄口 — 小欧-2026-12-21
# 2026-12-21 小欧 - _payload_slots子槽改按派生键集产出: 无runtime/result键的二级/三级kind不产对应子槽, 与event_bus校验同口径(消runtime-only三级kind产出/校验互斥) — 小欧-2026-12-21
"""后台任务治理 Hub: 唯一台账 + 控制口 + 快照口。并发与播报的线程约束见本文件各公开方法说明。

职责边界:
- 本模块只做治理(登记/状态/终态/取消/快照/配额记账), 绝不执行业务续跑;
- 不 import app.tools / app.proc; 物理闸门(chat gate / shell _BG_SEM)仍留在 adapter 侧;
- 治理故障绝不阻断执行: 公开方法整体 try/except, 异常时返回安全默认值。
"""
import asyncio
import inspect
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Tuple

from app.config import get_config
from app.logger import logger
from app.services.task.task_constant import (  # 2026-12-13 小欧 - 事件名/KIND/状态词表/采样键集单一真源收口至 task_constant
    _ACTIVE_FALLBACK_SECONDS,
    _CANCEL_INTENT_TTL,
    _DEFAULT_TASK_HEARTBEAT_INTERVAL_S,
    _GLOBAL_DEFAULT,
    _KIND_DEFAULTS,
    _METRIC_RING_MAX,
    _MIN_TASK_HEARTBEAT_INTERVAL_S,
    _ZOMBIE_MAX,
    EVENT_TASK_ENDED,
    EVENT_TASK_HEARTBEAT,
    EVENT_TASK_STARTED,
    EVENT_TASK_STATUS_CHANGED,
    KIND_CHAT,
    KIND_DELEGATE,
    KIND_SHELL,
    KINDS,
    PUBLIC_TASK_ITEM_KEYS,
    REASONS,
    RESULT_DEFAULT_KEYS,
    RESULT_DEFAULT_NAMES,
    RESULT_PAYLOAD_KEYS,
    RUNTIME_DISPLAY_KEYS,
    RUNTIME_PAYLOAD_KEYS,
    RUNTIME_PAYLOAD_TYPES,
    SECONDARY_DISPLAY_KEYS,
    SECONDARY_NESTED_KEYS,
    SECONDARY_NESTED_TYPES,
    SECONDARY_PAYLOAD_TYPES,
    SECONDARY_RESULT_KEYS,
    SECONDARY_RUNTIME_KEYS,
    SECONDARY_SCHEMA,
    TERMINAL,
    TERTIARY_DISPLAY_KEYS,
    TERTIARY_NESTED_KEYS,
    TERTIARY_NESTED_TYPES,
    TERTIARY_PAYLOAD_TYPES,
    TERTIARY_RESULT_KEYS,
    TERTIARY_RUNTIME_KEYS,
    TERTIARY_SCHEMA,
)
from app.services.task.task_payload import field as payload_field
from app.services.task.task_payload import validate_entry
from app.utils.background_tasks import spawn_bg

# 配额默认/僵尸上限/取消意图 TTL/指标环上限/心跳缺省下限均已收口至 task_constant(2026-12-13), 本模块导入复用


def _default_result(kind: str) -> Dict[str, Any]:
    """登记/终态 result 槽缺省条目: 按 kind 只给白名单内有意义的键, 空串占位(无机器值), 中文名走 RESULT_DEFAULT_NAMES 单源。"""
    return {key: payload_field(RESULT_DEFAULT_NAMES.get(key, key), "")
            for key in RESULT_DEFAULT_KEYS.get(kind, ("summary",))}


@dataclass
class TaskRecord:
    """一个后台任务的最小事实集。只放三处(台账/事件/快照)都需要的事实。"""

    task_key: str                     # kind:id; chat:task-... / shell:bgsh_... / delegate:d-...
    kind: str                         # chat | shell | delegate
    owner_task_id: Optional[str]       # 归属会话任务(恒填根 chat task_id)
    session_id: Optional[str]         # 登记时尽量从 owner 继承; root 任务允许 None
    label: Dict[str, Any]            # 展示名条目表 {键: {name?, value}}(adapter 组装, 中文名与顺序后端负责)
    state: str = "running"
    reason: str = ""                  # "" | timeout | oversize | killed | error
    started_at: float = field(default_factory=time.monotonic)
    started_at_iso: str = field(default_factory=lambda: datetime.now().isoformat())
    finished_at: Optional[float] = None
    finished_at_iso: Optional[str] = None
    result: Dict[str, Any] = field(default_factory=dict)
    can_pause: bool = False
    cancel_requested: bool = False
    deadline: Optional[float] = None   # monotonic 声明超时; Hub 只记录不执行
    cancel: Optional[Callable[[], Any]] = None
    handle: Optional[Any] = None
    # adapter 填的 kind 专属事件字段, 按事件类型分桶; Hub 只做通用字段, 新增 kind 时 Hub 零改动(OCP)。
    event_fields: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    # 运行期遥测内部字段: 采样回调、最近快照、心跳序号与相位。不进公开投影。
    sample: Optional[Callable[[], Optional[Dict[str, Any]]]] = None
    runtime_payload: Optional[Dict[str, Any]] = None
    # 二级子槽最近快照与终态结果: runtime 每拍覆盖(失败保留), result 仅终态载体写入。
    secondary_runtime: Optional[Dict[str, Any]] = None
    secondary_result: Dict[str, Any] = field(default_factory=dict)
    # 三级子槽最近快照与终态定稿及定位符: runtime 每拍覆盖(失败保留), result 终态组装写入, ref 出生即定(adapter登记时填)。
    tertiary_runtime: Optional[Dict[str, Any]] = None
    tertiary_result: Dict[str, Any] = field(default_factory=dict)
    tertiary_ref: Optional[Dict[str, Any]] = None
    hb_seq: int = 0
    hb_next: float = 0.0
    # adapter 提供的取消收敛结果补充口: 取消时 finish 不会执行, result 仍是登记默认值,
    #   由本回调回填输出文件引用等已知事实(如 shell 的 ref), 与 finish 的 result 同槽同形。
    terminal_result: Optional[Callable[[], Dict[str, Any]]] = None

    def __post_init__(self) -> None:
        """result 缺省按 kind 收敛: 未显式给结果时只补该 kind 白名单内的空条目。"""
        if not self.result:
            self.result = _default_result(self.kind)

    @property
    def local_id(self) -> str:
        """任务本地 id(kind 前缀之后的部分): 事件与公开投影对外唯一标识。"""
        return self.task_key.split(":", 1)[1]

    def to_public_dict(self) -> Dict[str, Any]:
        """公开投影(白名单): 只出前端快照消费的恒定字段, 内部/治理字段一律不出。

        标识统一为 task_id(本地 id, 无 kind 前缀); task_key 仅作台账/路由内部键, 不对外暴露。
        白名单单一来源: PUBLIC_TASK_ITEM_KEYS(task_constant, 前端契约生成同源), 禁黑名单外泄
        (started_at/finished_at/deadline 等)。
        """
        values: Dict[str, Any] = {
            "task_id": self.local_id,
            "kind": self.kind,
            "owner_task_id": self.owner_task_id,
            "session_id": self.session_id,
            "label": {k: dict(v) for k, v in self.label.items()},
            "state": self.state,
            "reason": self.reason,
            "started_at_iso": self.started_at_iso,
            "finished_at_iso": self.finished_at_iso,
            "result": {k: dict(v) for k, v in self.result.items()},
            # 快照只投影二级 result(artifacts): 断线重建的产出物兜底真源; runtime 不进快照
            "secondary": ({"result": {k: dict(v) for k, v in self.secondary_result.items()}}
                          if self.secondary_result else None),
            # 快照只投影三级 ref 定位符: 断线重建后弹窗入口兜底; runtime/result 不进快照
            "tertiary": ({"ref": dict(self.tertiary_ref)} if self.tertiary_ref else None),
        }
        return {key: values[key] for key in PUBLIC_TASK_ITEM_KEYS}


class TaskHub:
    """任务治理 Hub(模块级单例 hub)"""

    def __init__(self) -> None:
        self._records: Dict[str, TaskRecord] = {}
        self._lock = threading.RLock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._cancelling: Dict[str, Optional[Callable[[], Any]]] = {}
        self._zombies: Dict[str, tuple] = {}
        self._slots: Dict[str, int] = {}
        self._reconcile_started = False
        # 取消意图(按调用者粒度): register 时命中立即自取消, 根治"提交→登记"窗口丢取消意图
        self._cancel_intents: Dict[str, float] = {}
        # 内部指标环(供端点查询; 仍写结构化日志, 两者不互斥)
        self._metrics: "deque[Dict[str, Any]]" = deque(maxlen=_METRIC_RING_MAX)
        self._heartbeat_started = False    # 心跳循环随首次绑定主循环只启动一次

    # ── 生命周期 ────────────────────────────────────────────────

    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """绑定主循环(幂等)并补执行未完成的取消看护 + 启动 reconcile。"""
        try:
            with self._lock:
                self._loop = loop
                pending = list(self._cancelling.keys())
                start_reconcile = not self._reconcile_started
                self._reconcile_started = True
                start_heartbeat = not self._heartbeat_started
                self._heartbeat_started = True
                if pending:
                    logger.error(f"[TaskHub] attach_loop 补执行 {len(pending)} 个待看护取消: {pending}")

            def _start() -> None:
                if pending:
                    spawn_bg(self._watch_finalize(pending))
                if start_reconcile:
                    spawn_bg(self._reconcile_loop())
                if start_heartbeat:
                    self._start_heartbeat()

            try:
                loop.call_soon_threadsafe(_start)
            except RuntimeError:
                # 2026-12-08 小欧 启动失败回滚标志: 否则标志已置 True 却未起协程, 后续 attach_loop 不再重试
                with self._lock:
                    if start_reconcile:
                        self._reconcile_started = False
                    if start_heartbeat:
                        self._heartbeat_started = False
                logger.error("[TaskHub] attach_loop 时主循环未运行, 看护与 reconcile 未启动")
        except Exception as exc:
            logger.error(f"[TaskHub] attach_loop 治理故障: {exc!r}")

    # ── 配额 ────────────────────────────────────────────────────

    @staticmethod
    def _coerce_nonneg_int(value: Any, default: int) -> int:
        """配额整数归一: 委托全局助手 app.utils.coerce.coerce_nonneg_int 单一真源(2026-12-12 小欧, 含 .inf/bool/小数防御)。"""
        from app.utils.coerce import coerce_nonneg_int

        return coerce_nonneg_int(value, default)

    def capacity(self, kind: str) -> int:
        """分类配额上限(读配置, 热更生效)。"""
        default = _KIND_DEFAULTS.get(kind, 0)
        key = f"tuning.concurrency.task_hub_kind_max.{kind}"
        value = get_config().get(key, None)
        coerced = self._coerce_nonneg_int(value, default)
        # 2026-12-12 小欧 - chat 配额钳下限 1: 0 会令 Semaphore(0) 永久排队(假停用语义), 与 registry 范围 [1,32] 对齐; 其余 kind 保留 0=停用语义
        return max(1, coerced) if kind == KIND_CHAT else coerced

    def global_capacity(self) -> int:
        value = get_config().get("tuning.concurrency.task_hub_global_max", None)
        return self._coerce_nonneg_int(value, _GLOBAL_DEFAULT)  # 0=禁用全局上限, 不得被 or 吞成缺省

    def acquire_slot(self, kind: str) -> bool:
        """创建执行体前预占逻辑槽位; 超限返回 False(拒绝, 不是排队)。"""
        counted = False
        try:
            # 配额读配置(可能 stat 文件)必须在锁外, 锁只保护台账内存 — 小欧-2026-12-05
            global_cap = self.global_capacity()
            kind_cap = self.capacity(kind)
            with self._lock:
                used_total = sum(self._slots.values())
                # 0=禁用全局上限(与设置项/配置模板"0=不限制"同源); 写成 used_total >= 0
                #   会让配成 0 时拒绝全部任务 — 小欧-2026-12-05
                if global_cap > 0 and used_total >= global_cap:
                    self._metric("hub_backpressure_reject", kind=kind, scope="global")
                    return False
                if self._slots.get(kind, 0) >= kind_cap:
                    self._metric("hub_backpressure_reject", kind=kind, scope="kind")
                    return False
                self._slots[kind] = self._slots.get(kind, 0) + 1
                counted = True
                return True
        except Exception as exc:              # 治理故障绝不阻断执行: 放行且补记账(否则 release 会误扣他人槽位)
            logger.error(f"[TaskHub] acquire_slot 治理故障, 直通并补记账: {kind} {exc!r}")
            if not counted:
                try:
                    with self._lock:
                        self._slots[kind] = self._slots.get(kind, 0) + 1
                except Exception:
                    pass
            return True

    def release_slot(self, kind: str) -> None:
        """归还预占槽位(回滚或终态); 下溢保护。"""
        try:
            with self._lock:
                if self._slots.get(kind, 0) > 0:
                    self._slots[kind] -= 1
        except Exception as exc:
            logger.error(f"[TaskHub] release_slot 治理故障: {kind} {exc!r}")

    # ── 五个任务动作 ────────────────────────────────────────────

    def register(self, record: TaskRecord, handle: Any = None) -> bool:
        """登记(幂等)。True=已登记或治理故障直通; False=非法记录。"""
        try:
            if record.kind not in KINDS or record.state != "running":
                logger.warning(f"[TaskHub] 非法登记 kind={record.kind} state={record.state}")
                return False
            if not record.task_key.startswith(record.kind + ":"):
                logger.warning(f"[TaskHub] task_key 与 kind 不符: {record.task_key}")

            inherited = False
            recheck_cancel = False
            cancel_hit = False
            # 2026-12-08 小欧 锁内无外部 I/O: 心跳间隔(读配置会 stat)在进锁前取一次, 锁内只用值
            hb_interval = self.heartbeat_interval_s()
            with self._lock:
                existing = self._records.get(record.task_key)
                if existing is not None:
                    if existing.state in TERMINAL:
                        logger.warning(f"[TaskHub] 重复登记终态任务, 忽略: {record.task_key}")
                        return True
                    logger.warning(f"[TaskHub] 重复登记活跃任务, 仅刷新: {record.task_key}")
                    existing.handle = handle if handle is not None else existing.handle
                    existing.label = record.label
                    existing.owner_task_id = record.owner_task_id or existing.owner_task_id
                    # 已请求取消的任务被重复登记: 新 handle 必须重新纳入看护, 否则新执行体失管
                    #   (旧回调已被看护 pop 执行, 新 handle 却无人取消 → 僵尸) — 小欧-2026-12-05
                    if existing.cancel_requested:
                        existing.cancel = record.cancel
                        self._cancelling[record.task_key] = record.cancel
                        recheck_cancel = True
                    data = None
                else:
                    if record.session_id is None and record.owner_task_id is not None:
                        owner = self._find_owner_record(record.owner_task_id)
                        if owner is not None and owner.session_id:
                            record.session_id = owner.session_id
                            inherited = True
                    if record.session_id is None and record.owner_task_id is not None:
                        logger.warning(
                            f"[TaskHub] 非 root 任务缺少 session_id, 会话级联对它不生效: "
                            f"{record.task_key} owner={record.owner_task_id}")
                    if (not inherited and record.kind in (KIND_SHELL, KIND_DELEGATE)
                            and self._slots.get(record.kind, 0) <= 0):
                        logger.warning(
                            f"[TaskHub] {record.kind} 登记前未预占槽位(adapter 应先 acquire_slot): "
                            f"{record.task_key}")

                    record.handle = handle if handle is not None else record.handle
                    self._records[record.task_key] = record
                    record.hb_next = time.monotonic() + random.uniform(0.0, hb_interval)
                    data = self._started_data(record, hb_interval)
                # 2026-12-08 小欧 取消意图判定并入登记锁: 消除"扫描-写意图"与"登记-查意图"的 TOCTOU 窗口
                cancel_hit = self._has_cancel_intent(
                    existing if existing is not None else record)

            if recheck_cancel:
                # 重复登记命中已取消任务: 新 handle 已挂回, 重新发起看护
                if self._loop is not None:
                    def _restart_watch():
                        spawn_bg(self._watch_finalize([record.task_key]))
                    self._post(_restart_watch)
                return True
            if not record.kind == KIND_CHAT and data is not None:
                self._emit(EVENT_TASK_STARTED, data, record.session_id)
            # 根治"取消先于登记": 只要该 key/owner/session 已有未过期的取消意图,
            #   登记后立刻取消(看护必存在), 杜绝执行体已启动但台账永久 running。
            if cancel_hit:
                logger.warning(f"[TaskHub] 登记命中未过期取消意图, 立即补取消: {record.task_key}")
                self.cancel(task_key=record.task_key)
            return True
        except Exception as exc:              # 治理故障直通, 绝不阻断执行
            logger.error(f"[TaskHub] register 治理故障, 直通: {record.task_key} {exc!r}")
            # 记账兜底: 未插入记录时补插, 否则 adapter 的 finish 找不到台账 → 逻辑槽永久泄漏 — 小欧-2026-12-05
            _fallback_inserted = False
            try:
                with self._lock:
                    if record.task_key not in self._records:
                        self._records[record.task_key] = record
                        _fallback_inserted = True
            except Exception:
                pass
            # 补插路径同样补发 started(原实现只补台账不播报, 前端对该任务永远无出生事件) — 小欧-2026-12-13
            if _fallback_inserted and record.kind != KIND_CHAT:
                try:
                    self._emit(EVENT_TASK_STARTED,
                               self._started_data(record, hb_interval), record.session_id)
                except Exception:
                    pass
            return True

    def set_handle(self, task_key: str, handle: Any) -> bool:
        """挂载/刷新执行体句柄(三段式登记: 先登记 → 提交执行体 → 补挂 handle)。

        仅活跃项生效; 已终态/未知任务不复活(提交期间可能已被取消收敛)。 — 小欧-2026-12-05
        """
        try:
            with self._lock:
                rec = self._records.get(task_key)
                if rec is None or rec.state in TERMINAL:
                    return False
                rec.handle = handle
                return True
        except Exception as exc:
            logger.error(f"[TaskHub] set_handle 治理故障: {task_key} {exc!r}")
            return False

    def state_of(self, task_key: str) -> Optional[str]:
        """台账内状态; None=无记录(排队期/治理降级), 供调用方决定是否回退旧播报。 — 小欧-2026-12-05"""
        try:
            with self._lock:
                rec = self._records.get(task_key)
                return rec.state if rec is not None else None
        except Exception as exc:
            logger.error(f"[TaskHub] state_of 治理故障: {task_key} {exc!r}")
            return None

    def set_state(self, task_key: str, state: str) -> bool:
        """仅 running↔paused, 且要求 can_pause。"""
        try:
            if state not in ("running", "paused"):
                logger.warning(f"[TaskHub] set_state 只接受 running/paused: {state}")
                return False
            with self._lock:
                rec = self._records.get(task_key)
                if rec is None or rec.state in TERMINAL:
                    return False
                if state == "paused" and not rec.can_pause:
                    logger.warning(f"[TaskHub] {rec.kind} 不支持暂停: {task_key}")
                    return False
                if rec.state == state:
                    return False
                if (rec.state, state) not in (("running", "paused"), ("paused", "running")):
                    return False
                rec.state = state
                data = self._status_data(rec, state)
                session_id = rec.session_id
            self._emit(EVENT_TASK_STATUS_CHANGED, data, session_id)
            return True
        except Exception as exc:
            logger.error(f"[TaskHub] set_state 治理故障: {task_key} {exc!r}")
            return False

    def finish(self, task_key: str, state: str, reason: str = "",
               result: Optional[Dict[str, Any]] = None) -> bool:
        """终态(仅 completed/failed, 首次生效)。只做治理, 不做业务续跑。

        result: 结果条目表 {键: {name?, value}}(ref 定位符 / summary 结论段等, 语义由 adapter 负责, Hub 不解释)。
        tool 专属字段一律进 result 条目, 不再另设顶层附加参数。
        """
        kind = None
        orphan_ended: Optional[Dict[str, Any]] = None
        _kind = task_key.split(":", 1)[0]
        _result: Dict[str, Any] = _default_result(_kind)
        if isinstance(result, dict):
            _result.update(result)
        # 二级 result 键(artifacts)归 secondary.result, 一级 result 保留其余键(同一事实只留一处)
        _primary_result, _secondary_result = self._split_secondary_result(_kind, _result)
        _summary_entry = _primary_result.get("summary")
        _summary_value = _summary_entry.get("value") if isinstance(_summary_entry, dict) else None
        try:
            if state not in ("completed", "failed"):
                logger.warning(f"[TaskHub] finish 拒收 {state}(cancelled 唯一入口是 cancel)")
                return False
            if reason not in REASONS:
                logger.warning(f"[TaskHub] finish 非法 reason={reason!r}, 归一为空")
                reason = ""
            with self._lock:
                rec = self._records.get(task_key)
                if rec is None:
                    # 台账缺失(治理降级/未登记)也必须给出终态事实, 否则胶囊与 WebPush 永久悬挂 — 小欧-2026-12-05
                    logger.warning(f"[TaskHub] finish 未知任务, 兜底播报终态: {task_key}")
                    orphan_ended = {
                        "kind": task_key.split(":", 1)[0],
                        "task_id": task_key.split(":", 1)[1],
                        "owner_task_id": None,
                        "state": state,
                        "reason": reason,
                        "finished_at_iso": datetime.now().isoformat(),
                        "payload": self._payload_slots(
                            _kind,
                            result=self._sanitize_result_payload(_kind, dict(_primary_result)),
                            runtime=None, secondary_runtime=None, terminal=True,
                            secondary_result=self._sanitize_secondary_result(
                                _kind, _secondary_result),
                            tertiary_result=self._sanitize_tertiary_result(
                                _kind, self._assemble_tertiary_result(_kind, None, _summary_value))),
                    }
                elif rec.state in TERMINAL:
                    # 僵尸项执行体回报: 看护已强制 cancelled, 但槽位仍被僵尸持有。
                    # 执行体真正回报即证明它已退出, 归还槽位并从僵尸集移除(防永久泄漏) — 小欧-2026-12-05
                    if task_key in self._zombies:
                        zrec = self._zombies.pop(task_key)[0]
                        if zrec is rec and rec.kind in (KIND_SHELL, KIND_DELEGATE):
                            kind = rec.kind
                            logger.info(f"[TaskHub] 僵尸项执行体回报, 归还槽位: {task_key}")
                    return False
                else:
                    rec.state = state
                    rec.reason = reason
                    rec.result = self._sanitize_result_payload(rec.kind, dict(_primary_result))
                    rec.secondary_result = self._sanitize_secondary_result(
                        rec.kind, _secondary_result)
                    rec.tertiary_result = self._sanitize_tertiary_result(
                        rec.kind, self._assemble_tertiary_result(
                            rec.kind, rec.tertiary_runtime, _summary_value))
                    rec.finished_at = time.monotonic()
                    rec.finished_at_iso = datetime.now().isoformat()
                    rec.handle = None
                    rec.cancel = None
                    kind = rec.kind
                    data = self._ended_data(rec, state, reason)
                    session_id = rec.session_id
            # 2026-12-08 小欧 终态补偿采样(锁外, 防持锁 I/O): 让输出端点 exit_code/尾部反映真实收尾;
            #   采完再断采样闭包(与 _converge 一致)。孤儿/僵尸路径 rec 为 None 或已终态返回, 不采。
            if rec is not None and rec.sample is not None:
                try:
                    _final = rec.sample()
                    if _final is not None:
                        _main, _sec, _ter = self._partition_sample(rec.kind, _final)
                        _clean = self._sanitize_runtime_payload(rec.kind, _main)
                        _sec_clean = self._sanitize_secondary_runtime(rec.kind, _sec)
                        _ter_clean = self._sanitize_tertiary_runtime(rec.kind, _ter)
                        if _clean is not None:
                            rec.runtime_payload = _clean
                            data["payload"]["runtime"] = _clean   # 终态采样回填同一 payload 的 runtime 子槽
                        if _sec_clean is not None and "secondary" in data["payload"]:
                            rec.secondary_runtime = _sec_clean
                            data["payload"]["secondary"]["runtime"] = _sec_clean
                        if _ter_clean is not None:
                            rec.tertiary_runtime = _ter_clean
                            # 终采步数刷新三级定稿(同帧 result 子槽与台账同值) — 小欧-2026-12-21
                            rec.tertiary_result = self._sanitize_tertiary_result(
                                rec.kind, self._assemble_tertiary_result(
                                    rec.kind, _ter_clean, _summary_value))
                            if "tertiary" in data["payload"]:
                                data["payload"]["tertiary"]["result"] = dict(rec.tertiary_result)
                        if _clean is None and _sec_clean is None and _ter_clean is None:
                            logger.error(f"[TaskHub] 终态采样无合法键, 保留最近心跳值 {task_key}")
                except Exception as exc:
                    logger.warning(f"[TaskHub] 终态采样失败 {task_key}: {exc!r}")
                finally:
                    rec.sample = None
            if orphan_ended is not None:
                self._emit(EVENT_TASK_ENDED, orphan_ended, None)
                return False
            self._emit(EVENT_TASK_ENDED, data, session_id)
            return True
        except Exception as exc:
            logger.error(f"[TaskHub] finish 治理故障: {task_key} {exc!r}")
            return False
        finally:
            # 配额不得因治理故障泄漏: 异常路径也保证归还
            if kind in (KIND_SHELL, KIND_DELEGATE):
                self.release_slot(kind)

    def cancel(self, *, task_key: Optional[str] = None, owner_task_id: Optional[str] = None,
               session_id: Optional[str] = None) -> Dict[str, int]:
        """非阻塞取消: 置标记 + 预告事件 + 后台看护。返回命中分类计数。"""
        result = {"matched": 0, "already_terminal": 0, "already_requested": 0, "requested": 0}
        try:
            if task_key is None and owner_task_id is None and session_id is None:
                logger.warning("[TaskHub] cancel 未提供任何选择器")
                return result
            requested: List[str] = []
            callbacks: Dict[str, Optional[Callable[[], Any]]] = {}
            notices: List[tuple] = []
            with self._lock:
                for rec in self._records.values():
                    if not self._matches(rec, task_key, owner_task_id, session_id):
                        continue
                    result["matched"] += 1
                    if rec.state in TERMINAL:
                        result["already_terminal"] += 1
                        continue
                    if rec.cancel_requested:
                        result["already_requested"] += 1
                        continue
                    rec.cancel_requested = True
                    callbacks[rec.task_key] = rec.cancel
                    rec.cancel = None
                    self._cancelling[rec.task_key] = callbacks[rec.task_key]
                    requested.append(rec.task_key)
                    notices.append((rec.task_key, self._status_data(rec, "cancelled"),
                                    rec.session_id))
                # 2026-12-08 小欧 取消意图写入并入第一把锁: 匹配与写意图同锁, 消除 cancel 扫描后、
                #   写意图前登记的新记录同时躲过匹配与意图命中的 TOCTOU。仅两种情形写——
                #   ① requested>0: 本次真取消了活跃任务(窗口期后登记的子任务应继承意图);
                #   ② matched==0: cancel 先到、register 后到的纯窗口(预期有排队/提交中的任务)。
                #   切忌对"全部 already_requested/already_terminal 且 requested=0"的冗余调用写意图,
                #   否则 TTL 内同 owner 新建的无关任务会被 _has_cancel_intent 命中并秒取消。
                if len(requested) > 0 or result["matched"] == 0:
                    now = time.monotonic()
                    if task_key is not None:
                        self._cancel_intents[f"task:{task_key}"] = now
                    if owner_task_id is not None:
                        self._cancel_intents[f"owner:{owner_task_id}"] = now
                    if session_id is not None:
                        self._cancel_intents[f"session:{session_id}"] = now
            result["requested"] = len(requested)

            if not requested:
                return result

            for _key, data, sid in notices:      # 预告: 即时可见, 终局由 task_ended 收敛
                self._emit(EVENT_TASK_STATUS_CHANGED, data, sid)

            if self._loop is None:
                # 2026-12-05 小欧(全系统整改): Hub 无法判断回调是否线程安全 ——
                #   Task.cancel() 必须在主循环, 而 worker 线程就地执行会竞态。
                #   一律留待 attach_loop 在主循环统一执行; 宁可延迟到 startup 完成,
                #   也不静默丢弃、不跨线程竞态。回调已在 _cancelling, attach_loop 会补起看护。
                for key in callbacks:
                    logger.error(f"[TaskHub] 主循环未绑定, 取消回调留待 attach_loop: {key}")
                return result

            def _start_watch() -> None:
                spawn_bg(self._watch_finalize(requested))

            self._post(_start_watch)
            return result
        except Exception as exc:
            logger.error(f"[TaskHub] cancel 治理故障: {exc!r}")
            return result

    def snapshot(self, session_id: Optional[str] = None,
                 include_terminal: bool = False) -> List[Dict[str, Any]]:
        """快照: 活跃项恒含; include_terminal 时附台账内终态项(淘汰归 reconcile 单一闸)。"""
        try:
            retain_s = self._retain_seconds()  # 锁外取一次(读配置会 stat), 循环内复用, 消锁内外部 I/O — 小欧-2026-12-13
            with self._lock:
                out = []
                for rec in self._records.values():
                    if session_id is not None and rec.session_id != session_id:
                        # session_id 缺失(root/直调): 按 owner 归属兜底, 否则会话级对账永远看不到 — 小欧-2026-12-05
                        if rec.session_id is not None:
                            continue
                        owner = (self._find_owner_record(rec.owner_task_id)
                                 if rec.owner_task_id is not None else None)
                        if owner is None or owner.session_id != session_id:
                            continue
                    if rec.state in TERMINAL:
                        if not include_terminal:
                            continue
                        # 保留窗过滤与 reconcile 共用同一时钟源 _retain_seconds()(同源两读口, 非双时钟):
                        #   窗外终态不进快照, 防过渡期已淘汰项在 reconcile  tick 间隙回潮 — 小欧-2026-12-13
                        if (rec.finished_at is not None
                                and time.monotonic() - rec.finished_at > retain_s):
                            continue
                    out.append(rec)
                out.sort(key=lambda r: r.started_at)  # 按内部单调时钟排序, 再投影白名单(公开面无 started_at)
                return [rec.to_public_dict() for rec in out]
        except Exception as exc:
            logger.error(f"[TaskHub] snapshot 治理故障: {exc!r}")
            return []

    # ── 运行期遥测: 心跳循环 + 单条只读口 ──────────────────────

    def heartbeat_interval_s(self) -> float:
        """当前心跳间隔(秒): 配置唯一真源, 非法值回落缺省常量。
        公开供 chat 开始事件同源取数(chat 与 bg 同一配置口径), 内部心跳一并复用本单定义。"""
        try:
            v = get_config().get(
                "tuning.task_hub.heartbeat_interval_s", _DEFAULT_TASK_HEARTBEAT_INTERVAL_S)
            f = (float(v)
                 if isinstance(v, (int, float)) and not isinstance(v, bool)
                 else _DEFAULT_TASK_HEARTBEAT_INTERVAL_S)
            return f if f >= _MIN_TASK_HEARTBEAT_INTERVAL_S else _DEFAULT_TASK_HEARTBEAT_INTERVAL_S
        except Exception:
            return _DEFAULT_TASK_HEARTBEAT_INTERVAL_S

    @staticmethod
    def _payload_value_ok(spec: str, value: Any) -> bool:
        """类型表类别串校验: int 排除 bool(bool 是 int 子类); ? 后缀容 None; list[str] 验元素 — 小欧-2026-12-13"""
        if value is None:
            return spec.endswith("?")
        base = spec.rstrip("?")
        if base == "int":
            return isinstance(value, int) and not isinstance(value, bool)
        if base == "bool":
            return isinstance(value, bool)
        if base == "str":
            return isinstance(value, str)
        if base == "list[str]":
            return isinstance(value, list) and all(isinstance(v, str) for v in value)
        if base == "dict":
            return isinstance(value, dict)
        return False

    @classmethod
    def _sanitize_result_payload(cls, kind: str, result: Any) -> Dict[str, Any]:
        """终态 result 槽执法: 按键白名单(RESULT_PAYLOAD_KEYS)过滤, 非条目/坏 name 逐项剔除并记 error。

        与 runtime 同一条目规则 {name?: 非空 str, value}; result 是一次性终态事实, 无嵌套子形状。
        白名单外键拒收(设计矩阵之外的结果键不得进数据面), 合法条目原样保留。"""
        if not isinstance(result, dict):
            return {}
        allowed = RESULT_PAYLOAD_KEYS.get(kind)
        if allowed is None:
            logger.error(f"[TaskHub] 未知 kind 结果被拒 kind={kind} keys={sorted(result)}")
            return {}
        clean: Dict[str, Any] = {}
        for key, entry in result.items():
            if key not in allowed:
                logger.error(f"[TaskHub] 结果条目含白名单外键已剔除 kind={kind} field={key}")
                continue
            if not validate_entry(entry):
                logger.error(f"[TaskHub] 结果条目非 {{name?, value}} 已剔除 kind={kind} field={key}")
                continue
            name = entry.get("name")
            clean[key] = {"value": entry["value"], **({"name": name} if name is not None else {})}
        return clean

    @staticmethod
    def _partition_sample(kind: str, raw: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        """把采样器扁平条目表按 schema 分到一级 runtime、二级 runtime 与三级 runtime — 小欧-2026-12-20。

        分区在净化前完成: 否则一层会把另一层的合法键误报为白名单外(噪声 + 误导)。
        三层都不认识的键记 error 一次(不静默)。
        """
        main_keys = RUNTIME_PAYLOAD_KEYS.get(kind, frozenset())
        sec_keys = SECONDARY_RUNTIME_KEYS.get(kind, frozenset())
        ter_keys = TERTIARY_RUNTIME_KEYS.get(kind, frozenset())
        main = {k: v for k, v in raw.items() if k in main_keys}
        sec = {k: v for k, v in raw.items() if k in sec_keys}
        ter = {k: v for k, v in raw.items() if k in ter_keys}
        unknown = set(raw) - main_keys - sec_keys - ter_keys
        if unknown:
            logger.error(f"[TaskHub] 采样条目表含未知键已剔除 kind={kind} dropped={sorted(unknown)}")
        return main, sec, ter

    @staticmethod
    def _split_secondary_result(kind: str, entries: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """按 schema slot 把终态条目分为(一级 result, 二级 result): 归属由 schema 声明, 不靠调用方约定 — 小欧-2026-12-20。"""
        sec_keys = SECONDARY_RESULT_KEYS.get(kind)
        if not sec_keys:
            return entries, {}
        primary = {k: v for k, v in entries.items() if k not in sec_keys}
        secondary = {k: v for k, v in entries.items() if k in sec_keys}
        return primary, secondary

    @staticmethod
    def _payload_slots(kind: str, result: Optional[Dict[str, Any]] = None,
                       runtime: Optional[Dict[str, Any]] = None,
                       secondary_runtime: Optional[Dict[str, Any]] = None,
                       secondary_result: Optional[Dict[str, Any]] = None,
                       tertiary_runtime: Optional[Dict[str, Any]] = None,
                       tertiary_result: Optional[Dict[str, Any]] = None,
                       terminal: bool = False) -> Optional[Dict[str, Any]]:
        """payload 槽集单一构造口: 一级 {result?, runtime?}, 有二级 schema 并列 secondary, 有三级 schema 并列 tertiary — 小欧-2026-12-20。

        result=None 表示该载体不带一级 result(心跳//current); secondary_result/tertiary_result=None 表示不带
        二级/三级 result(仅终态载体带)。无任何槽返回 None, 不造假空槽。
        terminal=True(task_ended 信封): result/runtime 两键恒在, 二级双子槽与三级 result 子槽恒在
        (缺省补空表), 不走"无槽返回 None"; 与心跳载体共用本口, 终态双构造已合并 — 小欧-2026-12-21。
        """
        payload: Dict[str, Any] = {}
        if result is not None or terminal:
            payload["result"] = result if result is not None else {}
        if kind in RUNTIME_PAYLOAD_KEYS or terminal:
            payload["runtime"] = runtime
        # 子槽按派生键集产出(无对应槽键的kind不产该子槽), 与event_bus按kind校验同口径 — 小欧-2026-12-21
        if kind in SECONDARY_SCHEMA:
            sec: Dict[str, Any] = {}
            if SECONDARY_RUNTIME_KEYS.get(kind):
                sec["runtime"] = secondary_runtime
            if secondary_result is not None or (terminal and SECONDARY_RESULT_KEYS.get(kind)):
                sec["result"] = secondary_result if secondary_result is not None else {}
            if sec:
                payload["secondary"] = sec
        if kind in TERTIARY_SCHEMA:
            ter: Dict[str, Any] = {}
            if not terminal and TERTIARY_RUNTIME_KEYS.get(kind):
                ter["runtime"] = tertiary_runtime
            if tertiary_result is not None or (terminal and TERTIARY_RESULT_KEYS.get(kind)):
                ter["result"] = tertiary_result if tertiary_result is not None else {}
            if ter:
                payload["tertiary"] = ter
        return payload or None

    @classmethod
    def _sanitize_entries(cls, kind: str, payload: Any, allowed: Optional[FrozenSet[str]],
                          types: Dict[str, str], nested: Dict[str, FrozenSet[str]],
                          display: FrozenSet[str], scope: str,
                          nested_types: Optional[Dict[str, Dict[str, str]]] = None) -> Optional[Dict[str, Any]]:
        """条目表通用执法(一级/二级共用一个实现, DRY): 非 dict/空表/未知 kind 返回 None — 小欧-2026-12-20;
        白名单外键、非条目、坏 name、值类型不符逐项剔除并记 error(不静默), 合法条目保留;
        嵌套子形状对条目 value 递归同执法; 恒建新 dict(列表浅拷)不改调用方入参。

        条目 = {name?: 非空 str, value: 按类型表}; 单字段违规只剔该字段, 不整包丢弃:
        脏值进不了数据面, 合法遥测不陪绑。scope 仅用于日志定位(runtime/secondary.runtime/secondary.result)。
        空表是合法缺席(如shell无二级槽时分区恒空)而非未知kind违约, 直接返回None不记错误 — 小欧-2026-12-20。
        """
        if not isinstance(payload, dict):
            return None
        if not payload:
            return None
        if allowed is None:
            logger.error(f"[TaskHub] 未知 kind {scope} 采样被拒 kind={kind} keys={sorted(payload)}")
            return None
        dropped = set(payload) - allowed
        if dropped:
            logger.error(f"[TaskHub] {scope} 条目表含白名单外键已剔除 kind={kind} dropped={sorted(dropped)}")
        clean: Dict[str, Any] = {}
        for key, entry in payload.items():
            if key not in allowed:
                continue
            if not validate_entry(entry):
                logger.error(f"[TaskHub] {scope} 条目非 {{name?, value}} 已剔除 kind={kind} field={key}")
                continue
            name = entry.get("name")
            if name is not None and key not in display:
                logger.error(f"[TaskHub] {scope} 非展示项携带 name 已剔除 name kind={kind} field={key}")
                name = None
            spec = types.get(key, "")
            value = entry["value"]
            if not cls._payload_value_ok(spec, value):
                logger.error(
                    f"[TaskHub] {scope} 条目值类型不符已剔除 kind={kind} field={key} "
                    f"expected={spec} actual={type(value).__name__}")
                continue
            item: Dict[str, Any] = {"value": list(value) if isinstance(value, list) else value}
            if name is not None:
                item["name"] = name
            clean[key] = item
        for field_key, sub_allowed in nested.items():
            if field_key not in clean:
                continue
            sub = clean[field_key].get("value")
            if sub is None:
                continue
            if not isinstance(sub, dict):
                logger.error(f"[TaskHub] {scope} 嵌套子形状非 dict 已剔除 kind={kind} field={field_key}")
                del clean[field_key]
                continue
            sub_clean: Dict[str, Any] = {}
            bad = []
            sub_types = (nested_types or {}).get(field_key, {})
            for sub_key, sub_value in sub.items():
                # 嵌套子字段类型由 schema nested_types 派生(int 剔 bool/str/str? 可空); 未声明子字段按白名单外剔除 — 小欧-2026-12-21
                _spec = sub_types.get(sub_key)
                _ok = (_spec == "int" and isinstance(sub_value, int) and not isinstance(sub_value, bool)) or \
                    (_spec == "str" and isinstance(sub_value, str)) or \
                    (_spec == "str?" and (sub_value is None or isinstance(sub_value, str)))
                if sub_key in sub_allowed and _ok:
                    sub_clean[sub_key] = sub_value
                else:
                    bad.append(sub_key)
            if bad:
                logger.error(
                    f"[TaskHub] {scope} 嵌套子形状含白名单外/错型键已剔除 kind={kind} "
                    f"field={field_key} dropped={sorted(bad)}")
            clean[field_key]["value"] = sub_clean
        return clean or None

    @classmethod
    def _sanitize_runtime_payload(cls, kind: str, payload: Any) -> Optional[Dict[str, Any]]:
        """一级运行遥测执法(delegate 现行 status+llm_call_count) — 小欧-2026-12-20。"""
        return cls._sanitize_entries(
            kind, payload, RUNTIME_PAYLOAD_KEYS.get(kind), RUNTIME_PAYLOAD_TYPES.get(kind, {}),
            {}, RUNTIME_DISPLAY_KEYS.get(kind, frozenset()), "runtime")

    @classmethod
    def _sanitize_secondary_runtime(cls, kind: str, payload: Any) -> Optional[Dict[str, Any]]:
        """二级 runtime 子槽执法: 键集/类型/嵌套/带名全部由 SECONDARY_SCHEMA 派生 — 小欧-2026-12-20。"""
        return cls._sanitize_entries(
            kind, payload, SECONDARY_RUNTIME_KEYS.get(kind),
            SECONDARY_PAYLOAD_TYPES.get(kind, {}), SECONDARY_NESTED_KEYS.get(kind, {}),
            SECONDARY_DISPLAY_KEYS.get(kind, frozenset()), "secondary.runtime",
            SECONDARY_NESTED_TYPES.get(kind, {}))

    @classmethod
    def _sanitize_secondary_result(cls, kind: str, payload: Any) -> Dict[str, Any]:
        """二级 result 子槽执法(artifacts): 非法项剔除; 返回空表而非 None(区分"存在但无产出") — 小欧-2026-12-20。"""
        if not payload:
            return {}
        clean = cls._sanitize_entries(
            kind, payload, SECONDARY_RESULT_KEYS.get(kind),
            SECONDARY_PAYLOAD_TYPES.get(kind, {}), {}, SECONDARY_DISPLAY_KEYS.get(kind, frozenset()),
            "secondary.result")
        return clean or {}

    @classmethod
    def _sanitize_tertiary_runtime(cls, kind: str, payload: Any) -> Optional[Dict[str, Any]]:
        """三级 runtime 子槽执法: 键集/类型/嵌套/带名全部由 TERTIARY_SCHEMA 派生 — 小欧-2026-12-21。"""
        return cls._sanitize_entries(
            kind, payload, TERTIARY_RUNTIME_KEYS.get(kind),
            TERTIARY_PAYLOAD_TYPES.get(kind, {}), TERTIARY_NESTED_KEYS.get(kind, {}),
            TERTIARY_DISPLAY_KEYS.get(kind, frozenset()), "tertiary.runtime",
            TERTIARY_NESTED_TYPES.get(kind, {}))

    @classmethod
    def _sanitize_tertiary_result(cls, kind: str, payload: Any) -> Dict[str, Any]:
        """三级 result 子槽执法: 非法项剔除; 返回空表而非 None(区分"存在但未定稿") — 小欧-2026-12-21。"""
        if not payload:
            return {}
        clean = cls._sanitize_entries(
            kind, payload, TERTIARY_RESULT_KEYS.get(kind),
            TERTIARY_PAYLOAD_TYPES.get(kind, {}), {}, TERTIARY_DISPLAY_KEYS.get(kind, frozenset()),
            "tertiary.result")
        return clean or {}

    @staticmethod
    def _assemble_tertiary_result(kind: str, tertiary_runtime: Optional[Dict[str, Any]],
                                  summary_value: Any) -> Dict[str, Any]:
        """三级终态定稿组装: step_count 取运行时快照条目值(终采/保留同一口径), final_summary 取一级 summary 条目值(同源); 无步数样本且无摘要则空表 — 小欧-2026-12-21。"""
        if kind not in TERTIARY_SCHEMA:
            return {}
        out: Dict[str, Any] = {}
        step_entry = (tertiary_runtime or {}).get("step_count")
        if isinstance(step_entry, dict) and isinstance(step_entry.get("value"), int) \
                and not isinstance(step_entry.get("value"), bool):
            out["step_count"] = {"value": step_entry["value"]}
        if isinstance(summary_value, str) and summary_value:
            _nm = (TERTIARY_SCHEMA.get(kind, {}).get("final_summary") or {}).get("name") or "终态小结"
            out["final_summary"] = payload_field(_nm, summary_value)
        return out

    def _runtime_state(self, rec: TaskRecord) -> Dict[str, Any]:
        """统一运行态快照: 恒定外壳 + 单一 payload(判别键=kind) — 小欧-2026-12-20。

        payload 由 adapter 注册的采样回调给扁平条目表, 经 _partition_sample 按 schema 分区:
        一级 runtime、二级 secondary.runtime 与三级 tertiary.runtime 各入各槽(仅登记了采样形状的 kind);
        无回调/采样失败/从未成功时对应子槽为 None, 不造假; 各槽最近成功快照独立保留在台账上,
        单槽采样失败不冲另一槽, 终态后单条只读口仍能返回终态快照。
        未登记采样形状的 kind(chat)整个 payload 为 None, 不造假空槽。
        """
        raw = None
        if rec.sample is not None:
            try:
                raw = rec.sample()
            except Exception as exc:
                logger.warning(f"[TaskHub] 采样失败 {rec.task_key}: {exc!r}")
                raw = None
        if raw is not None:
            # 扁平采样表按 schema 分区: 一级/二级/三级 runtime 各入各槽, 失败/空表保留最近快照
            _main, _sec, _ter = self._partition_sample(rec.kind, raw)
            _clean = self._sanitize_runtime_payload(rec.kind, _main)
            if _clean is not None:
                rec.runtime_payload = _clean
            _sec_clean = self._sanitize_secondary_runtime(rec.kind, _sec)
            if _sec_clean is not None:
                rec.secondary_runtime = _sec_clean
            _ter_clean = self._sanitize_tertiary_runtime(rec.kind, _ter)
            if _ter_clean is not None:
                rec.tertiary_runtime = _ter_clean
        # 2026-12-14 小欧 - 终态耗时冻结: 终态取 finished_at 截止, 运行期才取当前时刻
        end_at = (rec.finished_at
                  if rec.state in TERMINAL and rec.finished_at is not None
                  else time.monotonic())
        data: Dict[str, Any] = {
            "task_id": rec.local_id, "kind": rec.kind,
            "owner_task_id": rec.owner_task_id, "session_id": rec.session_id,
            "state": rec.state,
            "elapsed_s": round(max(0.0, end_at - rec.started_at), 1),
            # 仅登记了采样形状的 kind 才有 payload.runtime; chat 无采样模型 → payload 整体 null, 不造假空槽
            "payload": self._payload_slots(
                rec.kind, runtime=rec.runtime_payload,
                secondary_runtime=rec.secondary_runtime,
                tertiary_runtime=rec.tertiary_runtime),
            "heartbeat_interval_s": self.heartbeat_interval_s(),
        }
        return data

    def _heartbeat_once(self) -> None:
        """一轮心跳: 锁内只记账(挑活跃项/递序号), 采样与发送在锁外。

        采样可能读文件, 慢; 放锁外避免阻塞其它任务的台账读写。
        """
        try:
            now = time.monotonic()
            # 2026-12-08 小欧 锁内无外部 I/O: 心跳间隔锁外取一次(读配置会 stat), 整轮复用
            hb = self.heartbeat_interval_s()
            due: List[TaskRecord] = []
            with self._lock:
                for rec in self._records.values():
                    if rec.state in TERMINAL:
                        continue
                    # 无采样回调不发心跳: chat 注册无 sample, 其心跳 payload 恒 None 且前端无消费方,
                    # 发射即死流量; 保活由事件流 ping 独立承担, 两线不合并 — 小欧-2026-12-13
                    if rec.sample is None:
                        continue
                    if now < rec.hb_next:
                        continue
                    rec.hb_next = now + hb
                    due.append(rec)
            for rec in due:
                # hb_seq=已发射心跳拍数: 采样失败时仍以上次快照续发并推进号(前端按 hb_seq 去重,
                #   失败不推进号则重复号被丢弃、lastBeatAt 不刷新, 连丢 3 拍即误判失联); 成功采样才刷新 payload,
                #   失败保留上次快照不造假 — 小欧-2026-12-13
                data = self._runtime_state(rec)
                with self._lock:
                    rec.hb_seq += 1
                    data["hb_seq"] = rec.hb_seq
                self._emit(EVENT_TASK_HEARTBEAT, data, rec.session_id)
        except Exception as exc:
            logger.warning(f"[TaskHub] 心跳轮询异常: {exc!r}")

    def current(self, task_key: str) -> Optional[Dict[str, Any]]:
        """单条运行态快照(无 hb_seq): 保留窗内终态返回终态快照; 无台账返回 None。只读。"""
        try:
            with self._lock:
                rec = self._records.get(task_key)
                if rec is None:
                    return None
            return self._runtime_state(rec)
        except Exception as exc:
            logger.warning(f"[TaskHub] current 治理故障: {task_key} {exc!r}")
            return None

    def describe(self, task_key: str) -> Optional[Dict[str, Any]]:
        """单条公开投影(与快照同口径), 供只读端点取 base 字段。"""
        try:
            with self._lock:
                rec = self._records.get(task_key)
                return rec.to_public_dict() if rec is not None else None
        except Exception as exc:
            logger.warning(f"[TaskHub] describe 治理故障: {task_key} {exc!r}")
            return None

    def secondary_result_of(self, task_key: str) -> Dict[str, Any]:
        """单条二级终态结果条目表副本(供 /result 并入 payload.secondary.result; 与 tertiary_result_of 对称窄口) — 小欧-2026-12-21。"""
        with self._lock:
            rec = self._records.get(task_key)
            return {k: dict(v) for k, v in rec.secondary_result.items()} if rec is not None else {}

    def tertiary_result_of(self, task_key: str) -> Dict[str, Any]:
        """单条三级终态结果条目表副本(供 /result 并入 payload.tertiary.result; 无台账/无三级为空表) — 小欧-2026-12-21。"""
        with self._lock:
            rec = self._records.get(task_key)
            return {k: dict(v) for k, v in rec.tertiary_result.items()} if rec is not None else {}

    def _start_heartbeat(self) -> None:
        try:
            # 2026-12-08 小欧 改走 spawn_bg: 常驻协程持强引用, 防裸 create_task 被 GC 中途销毁
            spawn_bg(self._heartbeat_runner())
        except Exception as exc:
            logger.warning(f"[TaskHub] 心跳循环启动失败: {exc!r}")

    async def _heartbeat_runner(self) -> None:
        """每秒只做时间比较; 心跳量由每任务相位与间隔控制, 不新造无约束定时器。"""
        while True:
            await asyncio.sleep(1.0)
            self._heartbeat_once()

    # ── 内部: 台账辅助 ─────────────────────────────────────────

    def _has_cancel_intent(self, rec: TaskRecord) -> bool:
        """按 key→owner→session 粒度检查未过期取消意图(锁内调用)。"""
        now = time.monotonic()
        keys = [f"task:{rec.task_key}"]
        if rec.owner_task_id is not None:
            keys.append(f"owner:{rec.owner_task_id}")
        if rec.session_id is not None:
            keys.append(f"session:{rec.session_id}")
        return any(t > 0 and now - t <= _CANCEL_INTENT_TTL
                   for t in (self._cancel_intents.get(k, 0.0) for k in keys))

    def _find_owner_record(self, owner_task_id: str) -> Optional[TaskRecord]:
        rec = self._records.get(f"{KIND_CHAT}:{owner_task_id}")
        if rec is not None:
            return rec
        for r in self._records.values():
            if r.owner_task_id == owner_task_id and r.session_id:
                return r
        return None

    @staticmethod
    def _matches(rec: TaskRecord, task_key: Optional[str],
                 owner_task_id: Optional[str], session_id: Optional[str]) -> bool:
        if task_key is not None:
            return rec.task_key == task_key
        if owner_task_id is not None:
            return rec.owner_task_id == owner_task_id
        return rec.session_id == session_id

    # ── 内部: 事件载荷(通用字段 + adapter 填的 kind 专属字段, Hub 零 if kind) ──

    @staticmethod
    def _event_data(rec: TaskRecord, event_type: str,
                    common: Dict[str, Any]) -> Dict[str, Any]:
        """事实键 + 单一 payload 槽: adapter 专属内容进 payload, 不顶层平铺。"""
        data = dict(common)
        adapter_fields = rec.event_fields.get(event_type)
        data["payload"] = dict(adapter_fields) if adapter_fields else None
        return data

    @staticmethod
    def build_started_data(kind: str, local_id: str, owner_task_id: str, state: str,
                           started_at_iso: str, heartbeat_interval_s: float,
                           adapter_fields: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """开始事件载荷单一构造口: Hub 台账路径与 chat 注册处手工路径共用(原两处复制),
        字段增减只改一处 — 小欧-2026-12-13"""
        return {
            "kind": kind, "task_id": local_id,
            "owner_task_id": owner_task_id, "state": state,
            "started_at_iso": started_at_iso,
            "heartbeat_interval_s": heartbeat_interval_s,
            "payload": dict(adapter_fields) if adapter_fields else None,
        }

    def _started_data(self, rec: TaskRecord, heartbeat_interval_s: float) -> Dict[str, Any]:
        return self.build_started_data(
            rec.kind, rec.local_id, rec.owner_task_id, rec.state,
            rec.started_at_iso, heartbeat_interval_s,
            rec.event_fields.get(EVENT_TASK_STARTED))

    @staticmethod
    def build_status_data(kind: str, local_id: str, owner_task_id: str,
                          state: str,
                          adapter_fields: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """状态事件载荷单一构造口: 台账路径(_status_data)与无台账回退路径(chat_status_payload)
        共用本函数, 字段增减只改一处, 杜绝手工复制漂移 — 小欧-2026-12-13"""
        return {
            "kind": kind, "task_id": local_id,
            "owner_task_id": owner_task_id, "state": state,
            "payload": dict(adapter_fields) if adapter_fields else None,
        }

    def _status_data(self, rec: TaskRecord, state: str) -> Dict[str, Any]:
        return self.build_status_data(
            rec.kind, rec.local_id, rec.owner_task_id, state,
            rec.event_fields.get(EVENT_TASK_STATUS_CHANGED))

    def _ended_data(self, rec: TaskRecord, state: str, reason: str) -> Dict[str, Any]:
        """终态载荷单一构造口: 外壳事实键 + payload 含一级 result/runtime 与二级双子槽、三级 result 子槽。"""
        return {
            "kind": rec.kind, "task_id": rec.local_id, "owner_task_id": rec.owner_task_id,
            "state": state, "reason": reason, "finished_at_iso": rec.finished_at_iso or "",
            "payload": self._payload_slots(
                rec.kind, result=dict(rec.result), runtime=rec.runtime_payload, terminal=True,
                secondary_runtime=rec.secondary_runtime,
                secondary_result=dict(rec.secondary_result),
                tertiary_result=dict(rec.tertiary_result)),
        }

    # ── 内部: 播报 ─────────────────────────────────────────────

    def _post(self, fn: Callable[[], None]) -> None:
        """把播报/取消句柄动作投递到主循环; 未绑定时降级(播报可丢, 取消不丢见 cancel)。"""
        loop = self._loop
        if loop is None:
            logger.warning("[TaskHub] 主循环未绑定, 播报降级丢弃")
            self._metric("hub_publish_failed", reason="no_loop")
            return

        def _safe() -> None:
            try:
                fn()
            except Exception as exc:
                logger.warning(f"[TaskHub] 主循环动作失败: {exc!r}")
                self._metric("hub_publish_failed", reason="exception")

        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            _safe()
            return
        try:
            loop.call_soon_threadsafe(_safe)
        except RuntimeError:
            logger.warning("[TaskHub] 主循环已关闭, 播报丢弃")
            self._metric("hub_publish_failed", reason="loop_closed")

    def _emit(self, event_type: str, data: Dict[str, Any],
              session_id: Optional[str]) -> None:
        def _publish() -> None:
            from app.services.task.event_bus import publish_event
            publish_event(event_type, data, session_id)

        self._post(_publish)

    # ── 内部: 取消看护 ─────────────────────────────────────────

    def _finalize_timeout(self) -> float:
        try:
            value = get_config().get("tuning.task_hub.finalize_timeout_seconds", None)
            if value is None:
                return 8.0
            return max(0.0, float(value))   # 0=不等待超时, 不得被 or 当缺省
        except (TypeError, ValueError):
            return 8.0

    async def _watch_finalize(self, keys: List[str]) -> None:
        """执行取消回调 → 等执行体退出 → 收敛终态(超时 killed, 槽位不释放)。"""
        t0 = time.monotonic()          # hub_cancel_latency_ms: 发信号 → 终态落定
        callbacks: Dict[str, Optional[Callable[[], Any]]] = {}
        _callback_failed: set = set()
        for key in keys:
            with self._lock:
                rec_now = self._records.get(key)
                already_terminal = rec_now is not None and rec_now.state in TERMINAL
                callbacks[key] = None if already_terminal else self._cancelling.pop(key, None)
                if already_terminal:
                    self._cancelling.pop(key, None)   # 已终态: 清掉待执行回调
            cb = callbacks[key]
            if cb is None:
                continue
            try:
                res = cb()
                if inspect.isawaitable(res):
                    try:
                        await asyncio.wait_for(res, timeout=self._finalize_timeout())
                    except (asyncio.TimeoutError, asyncio.CancelledError):
                        logger.error(f"[TaskHub] 取消回调超时(hang), 记录失败并继续看护: {key}")
                        _callback_failed.add(key)
            except Exception as exc:
                logger.error(f"[TaskHub] 取消回调异常 {key}: {exc!r}")
                _callback_failed.add(key)

        deadline = time.monotonic() + self._finalize_timeout()
        pending = list(keys)
        while pending:
            still: List[str] = []
            for key in pending:
                with self._lock:
                    rec = self._records.get(key)
                    if rec is None or rec.state in TERMINAL:
                        continue
                    handle = rec.handle
                if handle is not None and callable(getattr(handle, "done", None)) and handle.done():
                    with self._lock:
                        _rec = self._records.get(key)
                        _owner = _rec.owner_task_id if _rec is not None else None
                    if self._converge(key, reason="", cb=callbacks.get(key)):
                        self._metric("hub_cancel_latency_ms",
                                     int((time.monotonic() - t0) * 1000),
                                     kind=key.split(":", 1)[0], task_key=key)
                        if self._should_settle_owner_hitl(key, _owner):
                            await self._resend_hitl_settled(_owner)
                elif handle is None or not callable(getattr(handle, "done", None)):
                    # 2026-12-05 小欧: 句柄不可判活时不能等满超时标 killed(误杀)。
                    #   仅当取消回调成功执行(无异常)才快速收敛 cancelled/reason="";
                    #   回调抛异常仍走下方超时兜底 killed(回调异常仍起看护) — 小欧-2026-12-05
                    with self._lock:
                        _rec = self._records.get(key)
                        _owner = _rec.owner_task_id if _rec is not None else None
                    if key in _callback_failed:
                        still.append(key)   # 回调异常: 等满超时走 killed 兜底
                    else:
                        logger.warning(f"[TaskHub] 任务句柄不可判活, 按回调已执行快速收敛: {key}")
                        if self._converge(key, reason="", cb=callbacks.get(key)):
                            if self._should_settle_owner_hitl(key, _owner):
                                await self._resend_hitl_settled(_owner)
                else:
                    still.append(key)
            pending = still
            if not pending or time.monotonic() >= deadline:
                break
            await asyncio.sleep(0.02)

        for key in pending:
            with self._lock:
                rec = self._records.get(key)
                still_active = rec is not None and rec.state not in TERMINAL
                owner = rec.owner_task_id if rec is not None else None
            if still_active:
                if self._converge(key, reason="killed", cb=callbacks.get(key), keep_slot=True):
                    self._metric("hub_cancel_latency_ms",
                                 int((time.monotonic() - t0) * 1000),
                                 kind=key.split(":", 1)[0], task_key=key)
                    if self._should_settle_owner_hitl(key, owner):
                        await self._resend_hitl_settled(owner)

    def _converge(self, key: str, reason: str,
                  cb: Optional[Callable[[], Any]] = None,
                  keep_slot: bool = False,
                  state: str = "cancelled") -> bool:
        """收敛: 写终态并播 task_ended(唯一终局)。返回是否真正收敛。

        state 默认 cancelled(取消看护); 对账孤儿传 failed(chat) 或 cancelled(shell/delegate)。 — 小欧-2026-12-05
        """
        kind = None
        release_slot_now = not keep_slot
        # 收敛前终态采样(锁外): 取消收敛的 runtime 不再用陈旧心跳残值; 采不到/违约保留最近快照 — 小欧-2026-12-13
        _converge_main = None
        _converge_secondary = None
        _converge_tertiary = None
        _converge_result: Dict[str, Any] = {}
        _converge_secondary_result: Dict[str, Any] = {}
        with self._lock:
            _pre = self._records.get(key)
            _sample_fn = _pre.sample if _pre is not None and _pre.state not in TERMINAL else None
            # 取消收敛不经过 finish, result 仍是登记默认值: 由 adapter 的 terminal_result 回填已知终态事实
            # (shell 的 ref / delegate 的 artifacts), 条目按 schema slot 分流, 不靠调用方约定
            _tr_fn = (_pre.terminal_result
                      if _pre is not None and _pre.state not in TERMINAL else None)
        _kind = _pre.kind if _pre is not None else key.split(":", 1)[0]
        if _sample_fn is not None:
            try:
                _cand = _sample_fn()
                if _cand is not None:
                    _m, _s, _t = self._partition_sample(_kind, _cand)
                    _converge_main = self._sanitize_runtime_payload(_kind, _m)
                    _converge_secondary = self._sanitize_secondary_runtime(_kind, _s)
                    _converge_tertiary = self._sanitize_tertiary_runtime(_kind, _t)
            except Exception as exc:
                logger.warning(f"[TaskHub] 收敛终态采样失败 {key}: {exc!r}")
        if _tr_fn is not None:
            try:
                _tr = _tr_fn()
                if isinstance(_tr, dict):
                    _converge_result, _converge_secondary_result = self._split_secondary_result(
                        _kind, _tr)
            except Exception as exc:
                logger.warning(f"[TaskHub] 收敛终态结果补充失败 {key}: {exc!r}")
        with self._lock:
            rec = self._records.get(key)
            if rec is None or rec.state in TERMINAL:
                return False
            rec.state = state
            rec.reason = reason
            if _converge_result:
                rec.result = self._sanitize_result_payload(
                    rec.kind, {**rec.result, **_converge_result})
            if _converge_secondary_result:
                rec.secondary_result = self._sanitize_secondary_result(
                    rec.kind, {**rec.secondary_result, **_converge_secondary_result})
            # 三级定稿同 finish 口径: 步数取收敛终采(或保留快照), 小结取一级 summary 条目值 — 小欧-2026-12-21
            _ter_now = _converge_tertiary if _converge_tertiary is not None else rec.tertiary_runtime
            _sum_entry = rec.result.get("summary")
            rec.tertiary_result = self._sanitize_tertiary_result(
                rec.kind, self._assemble_tertiary_result(
                    rec.kind, _ter_now,
                    _sum_entry.get("value") if isinstance(_sum_entry, dict) else None))
            rec.finished_at = time.monotonic()
            rec.finished_at_iso = datetime.now().isoformat()
            if state == "cancelled":
                rec.cancel_requested = True
            rec.cancel = None
            if _converge_main is not None:
                rec.runtime_payload = _converge_main   # 收敛前终态采样落台账(与 finish 同口径, 供 /current 终态快照) — 小欧-2026-12-13
            if _converge_secondary is not None:
                rec.secondary_runtime = _converge_secondary
            if _converge_tertiary is not None:
                rec.tertiary_runtime = _converge_tertiary
            rec.sample = None      # 收敛即断开采样闭包(与 finish 一致), 防持引用泄漏 — 小欧 2026-12-07
            kind = rec.kind
            if keep_slot:
                # 僵尸持槽: 执行体可能还在跑, 配额绝不能被新任务重用
                if len(self._zombies) >= _ZOMBIE_MAX:
                    # 显式失败降级: 不再持有执行体引用, 必须归还槽位, 否则后续任务全部被拒
                    logger.error(f"[TaskHub] 僵尸集已达上限 {_ZOMBIE_MAX}, 拒绝新条目并归还槽位: {key}")
                    self._metric("hub_zombie_rejected", kind=kind, task_key=key)
                    release_slot_now = True
                else:
                    self._zombies[key] = (rec, cb, 0)
                self._metric("hub_finalize_timeout", kind=kind, task_key=key)
            else:
                rec.handle = None
            # 终态事件必须与台账同值: 孤儿收敛可能是 failed(chat), 写死 cancelled 会让
            #   快照(state=failed)与事件(state=cancelled)互相矛盾 — 小欧-2026-12-05
            data = self._ended_data(rec, state, reason)
            session_id = rec.session_id
        if release_slot_now and kind in (KIND_SHELL, KIND_DELEGATE):
            self.release_slot(kind)
        self._emit(EVENT_TASK_ENDED, data, session_id)
        return True

    def _should_settle_owner_hitl(self, key: str, owner_task_id: Optional[str]) -> bool:
        """仅当被收敛的就是 owner chat, 或 owner chat 已终态时才补发 HITL settled。

        单杀某条后台命令不能顺带收敛整个会话的待确认项。 — 小欧-2026-12-05
        """
        if not owner_task_id:
            return False
        if key == f"{KIND_CHAT}:{owner_task_id}":
            return True
        with self._lock:
            rec = self._records.get(f"{KIND_CHAT}:{owner_task_id}")
            return rec is not None and rec.state in TERMINAL

    async def _resend_hitl_settled(self, task_id: Optional[str]) -> None:
        """取消收敛后补发名下 pending HITL 的 hitl_settled; 正常完成不调用。

        settled 事件由既有 resolve_* 函数发出, Hub 不自造; 失败只记 error 不影响主流程。
        question 用 cancelled=True(取消语义); confirmation 无取消入口, 用 confirmed=False
        (下游读作"用户拒绝", 与取消语义的取舍一致)。
        """
        if not task_id:
            return
        try:
            from app.services.task.hitl_confirmation import (
                list_pending_confirmations,
                resolve_confirmation,
            )
            from app.services.task.hitl_question import (
                list_pending_questions,
                resolve_question,
            )
            for item in list_pending_confirmations():
                if item.get("task_id") == task_id:
                    await resolve_confirmation(item["hitl_id"], confirmed=False, trust_session=False)
            for item in list_pending_questions():
                if item.get("task_id") == task_id:
                    await resolve_question(item["hitl_id"], cancelled=True)
        except Exception as exc:
            logger.error(f"[TaskHub] 补发 HITL settled 失败 task={task_id}: {exc!r}")

    # ── 内部: 周期对账 ─────────────────────────────────────────

    def _retain_count(self) -> int:
        try:
            value = get_config().get("tuning.task_hub.terminal_retain_count", None)
            if value is None:
                return 64
            return max(0, int(value))      # 0=不保留, 不得被 or 吞成缺省
        except (TypeError, ValueError):
            return 64

    def _retain_seconds(self) -> float:
        try:
            value = get_config().get("tuning.task_hub.terminal_retain_seconds", None)
            if value is None:
                return 300.0
            return max(0.0, float(value))  # 0=立即过期, 不得被 or 吞成缺省
        except (TypeError, ValueError):
            return 300.0

    async def _reconcile_once(self) -> None:
        """一轮对账: 终态淘汰 / 僵尸重试与释放 / 孤儿收敛 / 超长活跃告警。"""
        now = time.monotonic()
        evicted: List[str] = []
        retries: List[tuple] = []
        releases: List[str] = []
        orphans: List[tuple] = []
        with self._lock:
            terminal = [(k, r) for k, r in self._records.items()
                        if r.state in TERMINAL and r.finished_at is not None]
            retain_s = self._retain_seconds()
            for k, r in terminal:
                if now - r.finished_at > retain_s:
                    evicted.append(k)
            for k in evicted:
                self._records.pop(k, None)

            terminal = sorted(((k, r) for k, r in self._records.items()
                               if r.state in TERMINAL and r.finished_at is not None),
                              key=lambda kv: kv[1].finished_at)
            excess = len(terminal) - self._retain_count()
            for k, _r in terminal[:max(0, excess)]:
                evicted.append(k)
                self._records.pop(k, None)

            for k, (rec, cb, tries) in list(self._zombies.items()):
                handle = rec.handle
                if handle is not None and callable(getattr(handle, "done", None)) and handle.done():
                    releases.append(rec.kind)
                    del self._zombies[k]
                elif tries < 3:
                    self._zombies[k] = (rec, cb, tries + 1)
                    retries.append((k, cb))
                elif tries == 3:
                    logger.error(f"[TaskHub] 僵尸任务取消重试 3 次仍未退出, 保留告警: {k}")
                    self._zombies[k] = (rec, cb, tries + 1)

            for k, r in self._records.items():
                if r.state in TERMINAL:
                    continue
                limit = (r.deadline if r.deadline is not None
                         else r.started_at + _ACTIVE_FALLBACK_SECONDS)
                if now > limit:
                    logger.warning(f"[TaskHub] 任务超过声明 deadline 仍活跃: {k}")
                # 孤儿收敛: 句柄已退出仍活跃 = 执行体绕过 finish/cancel 的残留。
                #   asyncio Task/Future 的 done 意味着协程已结束, 不可能再补 finish, 可安全收敛并还槽。
                #   chat 语义为异常中断(failed/error); shell/delegate 多为取消路径丢失(cancelled/error)
                #   — 小欧-2026-12-05
                handle = r.handle
                if handle is None or not callable(getattr(handle, "done", None)) or not handle.done():
                    continue
                if r.cancel_requested:
                    orphans.append((k, "cancelled", "", r.owner_task_id))
                elif r.kind == KIND_CHAT:
                    orphans.append((k, "failed", "error", r.owner_task_id))
                else:
                    orphans.append((k, "cancelled", "error", r.owner_task_id))
            # 取消意图过期回收(TTL): 不依赖终态保留窗, 防长期运行无界增长
            for k, t in list(self._cancel_intents.items()):
                if now - t > _CANCEL_INTENT_TTL:
                    del self._cancel_intents[k]
            active = sum(1 for r in self._records.values() if r.state not in TERMINAL)

        for kind in releases:
            self.release_slot(kind)
        for k, cb in retries:
            if cb is None:
                continue
            try:
                res = cb()
                if inspect.isawaitable(res):
                    # 2026-12-05 小欧: 僵尸重试的 async 回调必须限时, 否则 hang 会阻塞
                    #   整个对账循环(终态淘汰/意图回收/僵尸释放全停摆)。与看护同口径并吞掉 CancelledError。
                    try:
                        await asyncio.wait_for(res, timeout=self._finalize_timeout())
                    except (asyncio.TimeoutError, asyncio.CancelledError):
                        logger.error(f"[TaskHub] 僵尸重试取消回调超时(hang), 跳过: {k}")
            except Exception as exc:
                logger.error(f"[TaskHub] 僵尸重试取消异常 {k}: {exc!r}")
        for k, state, reason, owner in orphans:
            if self._converge(k, reason=reason, state=state):
                self._metric("hub_orphan_converged", kind=k.split(":", 1)[0], task_key=k)
                if self._should_settle_owner_hitl(k, owner):
                    await self._resend_hitl_settled(owner)
        for k in evicted:
            self._metric("hub_terminal_evicted", task_key=k)
        self._metric("hub_snapshot_size", active)

    async def _reconcile_loop(self) -> None:
        while True:
            await asyncio.sleep(60)
            try:
                await self._reconcile_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error(f"[TaskHub] reconcile 异常: {exc!r}")

    # ── 内部: 埋点(日志 + 内部环形缓冲, 失败不影响主流程) ───────

    def _metric(self, name: str, value: int = 1, **dims: Any) -> None:
        try:
            suffix = " ".join(f"{k}={v}" for k, v in dims.items())
            logger.info(f"[hub_metric] {name}={value} {suffix}".rstrip())
            self._metrics.append({
                "ts": time.time(), "name": name, "value": value,
                "dims": {k: str(v) for k, v in dims.items()},
            })
        except Exception:
            pass

    def snapshot_metrics(self) -> List[Dict[str, Any]]:
        """最近 N 条治理指标(只读投影)。不动 app/monitoring, 但让指标可查。"""
        try:
            with self._lock:
                return [dict(m) for m in self._metrics]
        except Exception as exc:
            logger.error(f"[TaskHub] snapshot_metrics 治理故障: {exc!r}")
            return []

    def record_metric(self, name: str, value: int = 1, **dims: Any) -> None:
        """公开埋点口: adapter 记录治理指标(如宿主死亡时的 hub_task_lost)。"""
        self._metric(name, value, **dims)


def chat_status_payload(task_id: str, state: str) -> Dict[str, Any]:
    """chat 状态事件的规范载荷: 与 _status_data 同 schema 的单一真源。

    台账已登记时走 hub.set_state 统一播报; 排队期/治理降级无台账时由各回退路径调用本函数,
    保证 task_status_changed 无论走哪条路径都是同一份契约(kind/task_id/owner_task_id/state),
    不在回退路径冒出第二套字段名(status/task_key), 前端单点消费无需兼容双 schema。
    """
    # 收口至 TaskHub.build_status_data 单一构造口(与台账路径同一份 schema, 不再手工复制) — 小欧-2026-12-13
    return TaskHub.build_status_data(KIND_CHAT, task_id, task_id, state)


hub = TaskHub()   # 模块级单例

__all__ = [
    "TaskHub", "TaskRecord", "hub", "chat_status_payload",
]
