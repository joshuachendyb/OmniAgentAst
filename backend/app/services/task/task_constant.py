# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-13 小欧 - 新建: 事件名/KIND/EVENT_FACT_KEYS/RUNTIME_PAYLOAD_KEYS 单一真源收口
#   (自 event_bus/task_hub 迁入, 散落多处同形状定义漂移根治); PAYLOAD_REQUIRED_EVENTS 由键集派生不再双写;
#   本模块纯数据零导入, 杜绝循环引用; api 层子模型字段集与 RUNTIME_PAYLOAD_KEYS 由 models.py 导入期断言守恒。
# 2026-12-13 小欧 - 扩围收口: PERSISTED_EVENT_TYPES(键集减心跳派生)/STATES/TERMINAL/REASONS/
#   EVENT_STREAM_HEARTBEAT_S/JOURNAL_PAGE_SIZE 一并迁入, 同值双源(TERMINAL 双定义/PAGE_SIZE 双定义)消灭。
# 2026-12-13 小欧 - task 域私有实现常量一并归拢(Hub 配额/心跳缺省、总线队列标记、HITL 节拍、孤儿上限、采样上限、取消文案), 本模块为 task 域常量唯一真源。
# 2026-12-13 小欧 - 删零消费死常量 PAYLOAD_REQUIRED_EVENTS/STATES(校验门实际用键集存在性判定, 状态词表无人消费), 不留无用代码。
# 2026-12-13 小欧 - 增 REPLAY_FIELD_RENAMES(存量旧帧→新契约字段改名单源)/NESTED_RUNTIME_KEYS(采样嵌套子形状白名单), 供回放归一与递归采样执法派生 — 小欧-2026-12-13
# 2026-12-13 小欧 - 增 RUNTIME_PAYLOAD_TYPES(采样字段类型表单一真源, 类别串与 models 子模型逐字段同源), 供 Hub 类型执法与 models 断言守恒 — 小欧-2026-12-13
# 2026-12-13 小欧 - 注明 REPLAY_FIELD_RENAMES 日落: 旧帧仅存量兼容, 2026-12-20 后按保留期清完旧行须连同回放归一旧帧分支一并删除 — 小欧-2026-12-13
# 2026-12-15 小欧 - 新增终步摘要状态事件 task_final_summary 与状态词表 FINAL_SUMMARY_STATUS_*: 仅唤醒前端刷新 chat_tasks.final_summary_status 真源
# 2026-12-15 小欧 - task_final_summary 移出落库集合: 事件仅唤醒、状态真源在 DB, 落库回放会误弹历史失败提示(与心跳同类只广播不入库)
"""
services.task.task_constant — 任务域事件与形状常量单一真源 — 小欧 2026-12-13

事件名、kind、事实键白名单、采样子形状键集只在此定义, 各消费方(总线校验/回放归一/
采样执法/子模型断言)一律导入, 禁本模块外再定义同名同形常量。
前端类型受跨语言限制无法共享, 靠命名同步约定(见 models.py 与 task.api.ts 对齐注释)。
"""
from typing import Dict, FrozenSet, Optional

#: 任务 kind —— 与前端 kind 字面量、task_key 前缀同源
KIND_CHAT = "chat"
KIND_SHELL = "shell"
KIND_DELEGATE = "delegate"
KINDS = (KIND_CHAT, KIND_SHELL, KIND_DELEGATE)

#: 事件类型常量 —— 与前端 store 的事件 switch 一一对应, 改名须同步两端
EVENT_TASK_STARTED = "task_started"
EVENT_TASK_ENDED = "task_ended"
EVENT_TASK_STATUS_CHANGED = "task_status_changed"
EVENT_TASK_HEARTBEAT = "task_heartbeat"
EVENT_HITL_PENDING = "hitl_pending"
EVENT_HITL_SETTLED = "hitl_settled"
EVENT_TASK_FINAL_SUMMARY = "task_final_summary"

#: 终步摘要状态词表(chat_tasks.final_summary_status 唯一合法取值)
FINAL_SUMMARY_STATUS_PENDING = "pending"
FINAL_SUMMARY_STATUS_DONE = "done"
FINAL_SUMMARY_STATUS_SKIPPED = "skipped"
FINAL_SUMMARY_STATUS_FAILED = "failed"
FINAL_SUMMARY_STATUSES = (
    FINAL_SUMMARY_STATUS_PENDING,
    FINAL_SUMMARY_STATUS_DONE,
    FINAL_SUMMARY_STATUS_SKIPPED,
    FINAL_SUMMARY_STATUS_FAILED,
)

#: 各业务事件 data 事实键精确白名单(多一键少一键都拒发) —— 平铺旧字段(如 rc/label)出现于此即违约;
#: payload 为唯一内容子槽。回放归一(lifecycle_journal)共用本单源分流事实键与内容键
EVENT_FACT_KEYS: Dict[str, FrozenSet[str]] = {
    EVENT_TASK_STARTED: frozenset({
        "kind", "task_id", "owner_task_id", "state",
        "started_at_iso", "heartbeat_interval_s", "payload"}),
    EVENT_TASK_ENDED: frozenset({
        "kind", "task_id", "owner_task_id", "state",
        "reason", "finished_at", "payload"}),
    EVENT_TASK_STATUS_CHANGED: frozenset({
        "kind", "task_id", "owner_task_id", "state", "payload"}),
    EVENT_TASK_HEARTBEAT: frozenset({
        "task_id", "kind", "owner_task_id", "session_id", "state",
        "elapsed_s", "payload", "heartbeat_interval_s", "hb_seq"}),
    EVENT_HITL_PENDING: frozenset({"task_id", "payload"}),
    EVENT_HITL_SETTLED: frozenset({"task_id", "payload"}),
    EVENT_TASK_FINAL_SUMMARY: frozenset({"task_id", "status", "payload"}),
}

#: 必落库的不可再生事件(由键集派生: 全集减心跳与终步摘要唤醒事件; 二者可再生/仅唤醒只广播不入库, 状态真源在 chat_tasks)
PERSISTED_EVENT_TYPES = frozenset(EVENT_FACT_KEYS) - {EVENT_TASK_HEARTBEAT, EVENT_TASK_FINAL_SUMMARY}

#: 任务终态/原因词表(与前端状态词同源; stream_event_journal 的 TERMINAL 与此同值同源)
TERMINAL = ("completed", "failed", "cancelled")
REASONS = ("", "timeout", "oversize", "killed", "error")

#: 采样子形状按 kind 的键白名单(与前端 BgTaskRuntimePayload* 及 GET 子模型同源口径, 由 models.py 断言守恒)
RUNTIME_PAYLOAD_KEYS: Dict[str, FrozenSet[str]] = {
    KIND_SHELL: frozenset({"output_bytes", "output_lines", "tail", "truncated", "exit_code"}),
    KIND_DELEGATE: frozenset({
        "llm_call_count", "tool_calls", "tool_chain",
        "current", "artifacts", "status", "summary"}),
}

#: 存量旧帧→新契约的字段改名单一真源(旧键→新键; 值为 None 表示丢弃该旧键)。
#: 回放归一(lifecycle_journal)据此把旧帧字段改名后并入 payload, 新帧无旧键则幂等跳过 — 小欧-2026-12-13
#: 日落: 仅存量旧帧兼容, 事件流水按保留期(默认7天)清理, 2026-12-20 后旧行清完须删除本表及归一旧帧分支 — 小欧-2026-12-13
REPLAY_FIELD_RENAMES: Dict[str, Dict[str, Optional[str]]] = {
    EVENT_HITL_PENDING: {"kind": "hitl_kind"},
    EVENT_HITL_SETTLED: {"kind": "hitl_kind"},
    EVENT_TASK_STARTED: {"command": "label", "shell_id": None},
}

#: 采样子形状的嵌套字段白名单(顶层键→子形状允许键集); Hub 递归净化与 models 子模型双保险 — 小欧-2026-12-13
NESTED_RUNTIME_KEYS: Dict[str, Dict[str, FrozenSet[str]]] = {
    KIND_DELEGATE: {"current": frozenset({"type", "tool", "summary"})},
}

#: 采样子形状字段类型表单一真源(类别串: int/str/bool/int?/str?/list[str]/list[str]?/dict?;
#: ? 表示可为 None, 与 models.py 子模型 Optional 口径逐字段一致, 由 models 导入期断言键集守恒) — 小欧-2026-12-13
RUNTIME_PAYLOAD_TYPES: Dict[str, Dict[str, str]] = {
    KIND_SHELL: {
        "output_bytes": "int", "output_lines": "int", "tail": "str",
        "truncated": "bool", "exit_code": "int?"},
    KIND_DELEGATE: {
        "llm_call_count": "int", "tool_calls": "int", "tool_chain": "list[str]",
        "current": "dict?", "artifacts": "list[str]?", "status": "str", "summary": "str?"},
}

#: 事件流保活 ping 间隔(秒): /chat/events 端点保活兼断开检测节拍(与正文流、业务心跳三线区分, 数值互不牵连)
EVENT_STREAM_HEARTBEAT_S = 20

#: 双 Journal 回放分页大小(单源; lifecycle 与 stream 两 journal 共用) — 小欧 2026-12-13
JOURNAL_PAGE_SIZE = 500

# ── Hub 配额/回收/心跳(task_hub 迁入, 原模块私有实现常量) ──────────────────
_KIND_DEFAULTS = {KIND_CHAT: 3, KIND_SHELL: 5, KIND_DELEGATE: 8}
_GLOBAL_DEFAULT = 32
_ZOMBIE_MAX = 32
_ACTIVE_FALLBACK_SECONDS = 24 * 3600.0
_CANCEL_INTENT_TTL = 300.0  # 覆盖提交 → 登记窗口, 过期回收防无界泄漏(不依赖终态保留窗)
_METRIC_RING_MAX = 256  # Hub 内部指标环形缓冲上限
_DEFAULT_TASK_HEARTBEAT_INTERVAL_S = 20.0  # 配置 tuning.task_hub.heartbeat_interval_s 缺省
_MIN_TASK_HEARTBEAT_INTERVAL_S = 2.0  # 同上合法下限(与事件流保活/正文流 ping 三线区分)

# ── 事件总线内部(event_bus 迁入) ────────────────────────────────────────────
_SUB_QUEUE_MAX = 256  # 单订阅者队列上限: 满清队列+断连哨兵强制重订阅, 防慢消费者拖垮生产者
_WORKER_ENV_VARS = ("WEB_CONCURRENCY", "UVICORN_WORKERS", "GUNICORN_WORKERS", "WORKERS")
_Q_EV = "ev"  # 持久写队列元素标记: 事件
_Q_BARRIER = "barrier"  # 回放屏障
_Q_STOP = "stop"  # 停机排空信号

# ── HITL 清理节拍(hitl_question/hitl_confirmation 同名同值双源收口) ────────
_CLEANUP_INTERVAL = 10
_CHECK_INTERVAL = 2

# ── 注册表孤儿缓存上限(task_registry 迁入) ────────────────────────────────
_ORPHAN_MAX_ITEMS = 100

# ── 子代理采样上限(subagent_step_reader 迁入) ─────────────────────────────
_TOOL_CHAIN_MAX = 20
_ARTIFACTS_MAX = 10
_CURRENT_SUMMARY_MAX = 200

# ── 取消来源→用户可见终态文案(task_runtime 迁入, A-G 全覆盖) ──────────────
CANCEL_SOURCE_TERMINAL_TEXT: Dict[str, str] = {
    "user_requested": "任务已被用户取消",  # A 人工
    "client_disconnect_timeout": "连接中断多次重连失败，任务已自动取消",  # B 断连重连耗尽
    "config_limit": "已达最大执行步数限制，任务结束",  # E 配置限制
    "status_inconsistency": "执行状态异常，任务已结束",  # F 状态异常兜底
    "orchestrator_error": "服务内部异常，任务已终止",  # G orchestrator 异常自保取消
}

__all__ = [
    "KIND_CHAT", "KIND_SHELL", "KIND_DELEGATE", "KINDS",
    "EVENT_TASK_STARTED", "EVENT_TASK_ENDED", "EVENT_TASK_STATUS_CHANGED",
    "EVENT_TASK_HEARTBEAT", "EVENT_HITL_PENDING", "EVENT_HITL_SETTLED",
    "EVENT_TASK_FINAL_SUMMARY",
    "FINAL_SUMMARY_STATUS_PENDING", "FINAL_SUMMARY_STATUS_DONE",
    "FINAL_SUMMARY_STATUS_SKIPPED", "FINAL_SUMMARY_STATUS_FAILED",
    "FINAL_SUMMARY_STATUSES",
    "EVENT_FACT_KEYS", "PERSISTED_EVENT_TYPES",
    "TERMINAL", "REASONS", "RUNTIME_PAYLOAD_KEYS",
    "REPLAY_FIELD_RENAMES", "NESTED_RUNTIME_KEYS", "RUNTIME_PAYLOAD_TYPES",
    "EVENT_STREAM_HEARTBEAT_S", "JOURNAL_PAGE_SIZE",
    "CANCEL_SOURCE_TERMINAL_TEXT",
    "_KIND_DEFAULTS", "_GLOBAL_DEFAULT", "_ZOMBIE_MAX", "_ACTIVE_FALLBACK_SECONDS",
    "_CANCEL_INTENT_TTL", "_METRIC_RING_MAX",
    "_DEFAULT_TASK_HEARTBEAT_INTERVAL_S", "_MIN_TASK_HEARTBEAT_INTERVAL_S",
    "_SUB_QUEUE_MAX", "_WORKER_ENV_VARS", "_Q_EV", "_Q_BARRIER", "_Q_STOP",
    "_CLEANUP_INTERVAL", "_CHECK_INTERVAL", "_ORPHAN_MAX_ITEMS",
    "_TOOL_CHAIN_MAX", "_ARTIFACTS_MAX", "_CURRENT_SUMMARY_MAX",
]
