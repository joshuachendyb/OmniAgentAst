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
# 2026-12-14 小欧 - 后台任务载荷整改: 控制面键(hb_seq/heartbeat_interval_s)从事实键分出演 EVENT_CONTROL_KEYS;
#   shell 采样键 output_lines 正名 sampled_lines(与总字节 output_bytes 口径对称); delegate 采样白名单删 summary(归 result 槽);
#   终态时间键 finished_at 统一 finished_at_iso(与快照同键); 新增 SUMMARY_TEXT 结论段词表(摘要与通知首行单一来源)
# 2026-12-15 小欧 - 新增终步摘要状态事件 task_final_summary 与状态词表 FINAL_SUMMARY_STATUS_*: 仅唤醒前端刷新 chat_tasks.final_summary_status 真源
# 2026-12-15 小欧 - task_final_summary 移出落库集合: 事件仅唤醒、状态真源在 DB, 落库回放会误弹历史失败提示(与心跳同类只广播不入库)
# 2026-12-16 小欧 - 新增 RUNTIME_DISPLAY_KEYS(运行期允许携带 name 的键, 其余 name 一律剔除)与 RESULT_PAYLOAD_KEYS(终态 result 槽按 kind 的键白名单)
# 2026-12-16 小欧 - 增 RESULT_DEFAULT_KEYS(result 槽缺省条目按 kind): delegate 无 ref, 缺省不再塞 ref 触发白名单剔除
# 2026-12-16 小欧 - 子集守恒导入期断言: RESULT_DEFAULT_KEYS/RUNTIME_DISPLAY_KEYS 漂出白名单时启动期大声失败
# 2026-12-19 小欧 - 新增 RESULT_DEFAULT_NAMES(result 缺省条目中文名单源)与 PUBLIC_TASK_ITEM_KEYS(公开投影白名单
#   唯一真源, TaskRecord.to_public_dict 按此输出); 二者随前端契约生成脚本导出, 消除前端手抄镜像
# 2026-12-20 小欧 - 归位: TASK_HEARTBEAT_INTERVAL_SEC/STALE_SEC 自 chat.storage 迁入(运行中心跳间隔与失联阈值属 task 域), 值不变
# 2026-12-20 小欧 - 展示键补齐: RUNTIME_DISPLAY_KEYS[shell] 补 output_bytes/sampled_lines(采样器本就附显示名, 白名单缺失致每拍剔名+ERROR)
# 2026-12-20 小欧 - 二级主槽落地: 新增 SECONDARY_SCHEMA 单源(delegate 五键 current/llm_call_count/tool_calls/tool_chain/artifacts,
#   slot 声明时间语义), SECONDARY_* 键集/类型/嵌套/展示名由其派生; 一级 RUNTIME_PAYLOAD_KEYS[delegate] 收敛为 {status},
#   NESTED_RUNTIME_KEYS[delegate] 子形状迁入 schema; 二级与一级键集互斥在导入期断言
# 2026-12-20 小欧 - LLM轮数归一级(北京老陈定案): llm_call_count自SECONDARY_SCHEMA迁回一级runtime(与status并列, base行显示),
#   二级runtime收敛三键(current/tool_calls/tool_chain), schema注册四键; 采样器产出不变, 仅Hub分区归属调整 — 小欧-2026-12-20
# 2026-12-20 小欧 - 三堂会审整改: 二级派生自洽导入期断言(slot只许runtime/result, 双槽互斥且并集恰为schema全键; slot写错导入期失败而非运行期静默丢失) — 小欧-2026-12-20
# 2026-12-21 小欧 - 三级信息落地(北京老陈定案右侧500宽弹窗看step): 新增TERTIARY_SCHEMA[delegate]三键(step_count双槽同名终值/最新步/终态小结)与派生键集类型嵌套带名表, PUBLIC投影增tertiary(ref定位符) — 小欧-2026-12-21
# 2026-12-21 小欧 - KISS全局整改: 删空表NESTED_RUNTIME_KEYS(净化器直查每kind嵌套派生表)、嵌套子字段类型入schema(nested_types派生)、三级provider字面量单源TERTIARY_REF_PROVIDERS — 小欧-2026-12-21
"""
services.task.task_constant — 任务域事件与形状常量单一真源 — 小欧 2026-12-13

事件名、kind、事实键白名单、采样子形状键集只在此定义, 各消费方(总线校验/回放归一/
采样执法/子模型断言)一律导入, 禁本模块外再定义同名同形常量。
前端类型受跨语言限制无法共享, 靠命名同步约定(见 models.py 与 task.api.ts 对齐注释)。
"""
from typing import Any, Dict, FrozenSet, Optional, Tuple

# ── 前端契约生成依赖(改下列常量须重跑生成) ──────────────────────────────
# 消费方: frontend/scripts/gen-bg-task-contract.py → bgTaskContract.generated.ts(前端运行期对账)。
# 特征是"跨语言契约形状": 键集/键序/键→显示名映射。以下 7 个常量参与生成:
#   KINDS / RUNTIME_PAYLOAD_KEYS / RUNTIME_DISPLAY_KEYS / RESULT_PAYLOAD_KEYS /
#   RESULT_DEFAULT_KEYS / RESULT_DEFAULT_NAMES / PUBLIC_TASK_ITEM_KEYS
# 触发条件: 任一常量的增键/删键/改名/键序变化(元组顺序), 或新增同类契约常量。
# 不触发: 时间、配额、心跳、队列、事件名、状态词表等其余常量的取值调整。
# 执行: cd frontend; npm run gen:contract   (校验: npm run gen:contract:check, 过期退码 1)
# 新增契约常量时: 同步 gen-bg-task-contract.py 的读取清单与本注释。 — 小欧 2026-12-19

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
        "reason", "finished_at_iso", "payload"}),
    EVENT_TASK_STATUS_CHANGED: frozenset({
        "kind", "task_id", "owner_task_id", "state", "payload"}),
    EVENT_TASK_HEARTBEAT: frozenset({
        "task_id", "kind", "owner_task_id", "session_id", "state",
        "elapsed_s", "payload"}),
    EVENT_HITL_PENDING: frozenset({"task_id", "payload"}),
    EVENT_HITL_SETTLED: frozenset({"task_id", "payload"}),
    EVENT_TASK_FINAL_SUMMARY: frozenset({"task_id", "status", "payload"}),
}

#: 控制面投影键(非任务事实): 传输节拍与流控水位。校验时允许出现但不要求(心跳由发射层追加 hb_seq) — 小欧-2026-12-14
EVENT_CONTROL_KEYS: Dict[str, FrozenSet[str]] = {
    EVENT_TASK_HEARTBEAT: frozenset({"heartbeat_interval_s", "hb_seq"}),
}

#: 必落库的不可再生事件(由键集派生: 全集减心跳与终步摘要唤醒事件; 二者可再生/仅唤醒只广播不入库, 状态真源在 chat_tasks)
PERSISTED_EVENT_TYPES = frozenset(EVENT_FACT_KEYS) - {EVENT_TASK_HEARTBEAT, EVENT_TASK_FINAL_SUMMARY}

#: 任务终态/原因词表(与前端状态词同源; stream_event_journal 的 TERMINAL 与此同值同源)
TERMINAL = ("completed", "failed", "cancelled")
REASONS = ("", "timeout", "oversize", "killed", "error")

#: 采样子形状按 kind 的键白名单(与前端 BgTaskRuntimePayload* 及 GET 子模型同源口径, 由 models.py 断言守恒)
RUNTIME_PAYLOAD_KEYS: Dict[str, FrozenSet[str]] = {
    KIND_SHELL: frozenset({"output_bytes", "sampled_lines", "tail", "truncated", "exit_code"}),
    # 一级运行遥测: 相位 status + 轮数 llm_call_count(base行); 代理明细三键归二级 secondary.runtime(见 SECONDARY_SCHEMA) — 小欧-2026-12-20
    KIND_DELEGATE: frozenset({"status", "llm_call_count"}),
}

#: 存量旧帧→新契约的字段改名单一真源(旧键→新键; 值为 None 表示丢弃该旧键)。
#: 回放归一(lifecycle_journal)据此把旧帧字段改名后并入 payload, 新帧无旧键则幂等跳过 — 小欧-2026-12-13
#: 日落: 仅存量旧帧兼容, 事件流水按保留期(默认7天)清理, 旧行清完(condition: 8500 编译实例重建停产旧键 + 存量行过期)后删除本表及归一旧帧分支 — 小欧-2026-12-13; 2026-12-20 小欧核查: 条件未满足(旧键今日仍产 21 行/存量 242 行), 暂缓删除
REPLAY_FIELD_RENAMES: Dict[str, Dict[str, Optional[str]]] = {
    EVENT_HITL_PENDING: {"kind": "hitl_kind"},
    EVENT_HITL_SETTLED: {"kind": "hitl_kind"},
    EVENT_TASK_STARTED: {"command": "label", "shell_id": None},
    EVENT_TASK_ENDED: {"finished_at": "finished_at_iso"},
}

#: 运行期允许携带展示名(name)的键: 其余键 name 一律剔除(名字只是展示标记, 不挂在逻辑字段上) — 小欧-2026-12-16
RUNTIME_DISPLAY_KEYS: Dict[str, FrozenSet[str]] = {
    KIND_SHELL: frozenset({"output_bytes", "sampled_lines", "tail", "exit_code"}),
    # status 为机读相位, 不带显示名(plain 下发); llm_call_count 带名(base行行名取此) — 小欧-2026-12-20
    KIND_DELEGATE: frozenset({"llm_call_count"}),
}

#: 终态 result 槽的键白名单(按 kind): result 是一次性终态事实, 只收设计矩阵列出的键。
#: 值均为展示文本类, 不做类型表(与 runtime 的流采样不同, 无机器消费的口径); 未知键拒收并记 error。
RESULT_PAYLOAD_KEYS: Dict[str, FrozenSet[str]] = {
    KIND_CHAT: frozenset({"ref", "summary"}),
    KIND_SHELL: frozenset({
        "ref", "summary", "status", "detail", "exit_meaning", "duration", "output"}),
    KIND_DELEGATE: frozenset({"summary", "error_type"}),
}

#: 登记/终态 result 槽的缺省条目名(按 kind, 顺序即渲染顺序): ref 仅产出文件/引用的 kind 有意义,
#: delegate 无 ref, 缺省不得塞 ref(否则每次终态都被白名单剔除并记 error) — 小欧-2026-12-16
RESULT_DEFAULT_KEYS: Dict[str, Tuple[str, ...]] = {
    KIND_CHAT: ("ref", "summary"),
    KIND_SHELL: ("ref", "summary"),
    KIND_DELEGATE: ("summary",),
}

#: result 缺省条目的中文显示名(键→名, 与生产者 field() 命名同源: shell ref="输出文件"/summary="摘要",
#: delegate summary="摘要"); 未列键沿用键名, 前端不再回退英文。消费方 task_hub._default_result 单点。 — 小欧-2026-12-19
RESULT_DEFAULT_NAMES: Dict[str, str] = {
    "ref": "输出文件",
    "summary": "摘要",
}

#: 公开投影白名单(TaskRecord.to_public_dict 的输出键与顺序唯一真源): 前端快照契约由此生成,
#: 内部/治理字段(started_at/finished_at/deadline/cancel/handle 等)永不入内。 — 小欧-2026-12-19
PUBLIC_TASK_ITEM_KEYS: Tuple[str, ...] = (
    "task_id", "kind", "owner_task_id", "session_id", "label", "state",
    "reason", "started_at_iso", "finished_at_iso", "result", "secondary", "tertiary",
)

#: 子集守恒: 缺省键须在 result 白名单内、展示键须在 runtime 白名单内, 漂移在导入期大声失败 — 小欧-2026-12-16
assert all(set(keys) <= RESULT_PAYLOAD_KEYS[kind] for kind, keys in RESULT_DEFAULT_KEYS.items())
assert all(keys <= RUNTIME_PAYLOAD_KEYS[kind] for kind, keys in RUNTIME_DISPLAY_KEYS.items())

#: 采样子形状的嵌套字段白名单由各 kind 的 schema 派生表给出(二级 SECONDARY_NESTED_KEYS/三级 TERTIARY_NESTED_KEYS);
#: 一级 runtime 无嵌套子形状, 空表已删, 净化器直查派生表不再经空表转发 — 小欧-2026-12-21

#: 采样子形状字段类型表单一真源(类别串: int/str/bool/int?/str?/list[str]/list[str]?/dict?;
#: ? 表示可为 None, 与 models.py 子模型 Optional 口径逐字段一致, 由 models 导入期断言键集守恒) — 小欧-2026-12-13
RUNTIME_PAYLOAD_TYPES: Dict[str, Dict[str, str]] = {
    KIND_SHELL: {
        "output_bytes": "int", "sampled_lines": "int", "tail": "str",
        "truncated": "bool", "exit_code": "int?"},
    KIND_DELEGATE: {"status": "str", "llm_call_count": "int"},
}

# ── 二级主槽 schema(单源派生键集/类型/嵌套/展示名) ─────────────────────────
#: 每个 kind 的二级内容注册表: 键→{slot, name, type, nested?}。slot=runtime 的键随心跳/拉取
#: 每拍覆盖, slot=result 的键只在终态载体一次性写入; 键的时间语义是 schema 的一部分, 新增键必须显式选槽。
#: 二级白名单、Pydantic 子模型、前端解包映射与行序均由本表单源派生。未注册的 kind 无二级槽。
#: 不设 max: 链与产出物均不截断(§7.2.5 以完整审计信息优先), 折叠只是前端显示态。 — 小欧-2026-12-20
SECONDARY_SCHEMA: Dict[str, Dict[str, Dict[str, Any]]] = {
    KIND_DELEGATE: {
        "current": {"slot": "runtime", "name": "当前动作", "type": "dict?",
                    "nested": frozenset({"type", "tool", "summary"}),
                    "nested_types": {"type": "str", "tool": "str?", "summary": "str?"}},
        "tool_calls": {"slot": "runtime", "name": "工具调用", "type": "int"},
        "tool_chain": {"slot": "runtime", "name": "工具链", "type": "list[str]"},
        "artifacts": {"slot": "result", "name": "产出物", "type": "list[str]?"},
    },
}
#: 二级双子槽键集(派生): runtime=每拍快照, result=仅终态载体。
SECONDARY_RUNTIME_KEYS: Dict[str, FrozenSet[str]] = {
    kind: frozenset(k for k, spec in schema.items() if spec["slot"] == "runtime")
    for kind, schema in SECONDARY_SCHEMA.items()}
SECONDARY_RESULT_KEYS: Dict[str, FrozenSet[str]] = {
    kind: frozenset(k for k, spec in schema.items() if spec["slot"] == "result")
    for kind, schema in SECONDARY_SCHEMA.items()}
#: 二级字段类型表(派生, 与 models 子模型断言守恒)。
SECONDARY_PAYLOAD_TYPES: Dict[str, Dict[str, str]] = {
    kind: {k: spec["type"] for k, spec in schema.items()}
    for kind, schema in SECONDARY_SCHEMA.items()}
#: 二级嵌套子形状(派生, 仅声明 nested 的键)。
SECONDARY_NESTED_KEYS: Dict[str, Dict[str, FrozenSet[str]]] = {
    kind: {k: spec["nested"] for k, spec in schema.items() if "nested" in spec}
    for kind, schema in SECONDARY_SCHEMA.items()}
#: 二级嵌套子字段类型表(派生, 键→类别串 int/str/str?, 与净化器子字段执法同源) — 小欧-2026-12-21
SECONDARY_NESTED_TYPES: Dict[str, Dict[str, Dict[str, str]]] = {
    kind: {k: spec["nested_types"] for k, spec in schema.items() if "nested_types" in spec}
    for kind, schema in SECONDARY_SCHEMA.items()}
#: 二级允许携带显示名的键(派生: schema 声明了 name 的键; 其余 name 一律剔除)。
SECONDARY_DISPLAY_KEYS: Dict[str, FrozenSet[str]] = {
    kind: frozenset(k for k, spec in schema.items() if spec.get("name"))
    for kind, schema in SECONDARY_SCHEMA.items()}
#: 一个值只归一层: 二级 runtime 键不得与一级 runtime 键重叠(导入期大声失败)。
assert all(not (SECONDARY_RUNTIME_KEYS[k] & RUNTIME_PAYLOAD_KEYS[k]) for k in SECONDARY_SCHEMA)
#: 二级派生自洽: slot只许runtime/result, 双槽键互斥且并集恰为schema全键(slot写错导入期失败, 不在运行期静默丢失) — 小欧-2026-12-20。
assert all(spec["slot"] in ("runtime", "result")
           for _schema in SECONDARY_SCHEMA.values() for spec in _schema.values())
assert all(not (SECONDARY_RUNTIME_KEYS[k] & SECONDARY_RESULT_KEYS[k])
           and (SECONDARY_RUNTIME_KEYS[k] | SECONDARY_RESULT_KEYS[k]) == set(SECONDARY_SCHEMA[k])
           for k in SECONDARY_SCHEMA)

# ── 三级主槽 schema(单源派生, 与二级同纪律; step_count 双槽同名取终值) ──────
#: 三级内容注册表: {step_count(运行时游标已处理步数, 终态同名定稿), latest_step(最近步投影), final_summary(终态小结)}。
#: slot=both 的键同名进两槽(运行期进度与终态定稿是同一事实的两个时刻, 不另立新名); ref 定位符不在 schema 内(出生即定的机读身份, 非遥测条目)。 — 小欧-2026-12-21
TERTIARY_SCHEMA: Dict[str, Dict[str, Dict[str, Any]]] = {
    KIND_DELEGATE: {
        "step_count": {"slot": "both", "type": "int"},
        "latest_step": {"slot": "runtime", "type": "dict?",
                        "nested": frozenset({"step", "type", "tool", "summary"}),
                        "nested_types": {"step": "int", "type": "str", "tool": "str?", "summary": "str?"}},
        "final_summary": {"slot": "result", "name": "终态小结", "type": "str"},
    },
}
#: 三级双子槽键集(派生): runtime=每拍轻量增量, result=终态一次性定稿。
TERTIARY_RUNTIME_KEYS: Dict[str, FrozenSet[str]] = {
    kind: frozenset(k for k, spec in schema.items() if spec["slot"] in ("runtime", "both"))
    for kind, schema in TERTIARY_SCHEMA.items()}
TERTIARY_RESULT_KEYS: Dict[str, FrozenSet[str]] = {
    kind: frozenset(k for k, spec in schema.items() if spec["slot"] in ("result", "both"))
    for kind, schema in TERTIARY_SCHEMA.items()}
#: 三级字段类型表/嵌套子形状/带名白名单(派生, 与 models 子模型断言守恒)。step_count/latest_step 无 name(机读), final_summary 带名可显。
TERTIARY_PAYLOAD_TYPES: Dict[str, Dict[str, str]] = {
    kind: {k: spec["type"] for k, spec in schema.items()}
    for kind, schema in TERTIARY_SCHEMA.items()}
TERTIARY_NESTED_KEYS: Dict[str, Dict[str, FrozenSet[str]]] = {
    kind: {k: spec["nested"] for k, spec in schema.items() if "nested" in spec}
    for kind, schema in TERTIARY_SCHEMA.items()}
#: 三级嵌套子字段类型表(派生; latest_step.step 为唯一 int 子字段) — 小欧-2026-12-21
TERTIARY_NESTED_TYPES: Dict[str, Dict[str, Dict[str, str]]] = {
    kind: {k: spec["nested_types"] for k, spec in schema.items() if "nested_types" in spec}
    for kind, schema in TERTIARY_SCHEMA.items()}
#: 三级定位符 provider 单源(出生即定的机读身份): 登记方与前端跳转共用同一字面量 — 小欧-2026-12-21
TERTIARY_REF_PROVIDERS: Dict[str, str] = {KIND_DELEGATE: "execution_steps"}
TERTIARY_DISPLAY_KEYS: Dict[str, FrozenSet[str]] = {
    kind: frozenset(k for k, spec in schema.items() if spec.get("name"))
    for kind, schema in TERTIARY_SCHEMA.items()}
#: 三级派生自洽: slot只许runtime/result/both, 双槽交集恰为both键、并集恰为schema全键(导入期大声失败)。
assert all(spec["slot"] in ("runtime", "result", "both")
           for _schema in TERTIARY_SCHEMA.values() for spec in _schema.values())
assert all((TERTIARY_RUNTIME_KEYS[k] & TERTIARY_RESULT_KEYS[k])
           == {kk for kk, sp in TERTIARY_SCHEMA[k].items() if sp["slot"] == "both"}
           and (TERTIARY_RUNTIME_KEYS[k] | TERTIARY_RESULT_KEYS[k]) == set(TERTIARY_SCHEMA[k])
           for k in TERTIARY_SCHEMA)
#: 一个值只归一层: 三级runtime键不得与一级/二级runtime键重叠(导入期大声失败)。
assert all(not (TERTIARY_RUNTIME_KEYS[k] & RUNTIME_PAYLOAD_KEYS[k])
           and not (TERTIARY_RUNTIME_KEYS[k] & SECONDARY_RUNTIME_KEYS.get(k, frozenset()))
           for k in TERTIARY_SCHEMA)

#: task_ended.result.summary 的结论段词表单一来源(摘要与通知首行结论段共用) — 小欧-2026-12-14
SUMMARY_TEXT = {
    "success": "执行完成",
    "warning": "执行完成但有警告",
    "timeout": "执行超时",
    "oversize": "输出超限",
    "error": "执行失败",
    "cancelled": "已取消",
}

#: 事件流保活 ping 间隔(秒): /chat/events 端点保活兼断开检测节拍(与正文流、业务心跳三线区分, 数值互不牵连)
EVENT_STREAM_HEARTBEAT_S = 20

#: 运行中心跳间隔/失联阈值(秒): 任务执行期每 INTERVAL 刷新 chat_tasks.heartbeat_at, 超 STALE 无心跳视为 owner 已死 — 小欧 2026-12-20 自 chat.storage 迁入
TASK_HEARTBEAT_INTERVAL_SEC = 15
TASK_HEARTBEAT_STALE_SEC = 120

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
    "EVENT_FACT_KEYS", "EVENT_CONTROL_KEYS", "PERSISTED_EVENT_TYPES",
    "TERMINAL", "REASONS", "RUNTIME_PAYLOAD_KEYS",
    "REPLAY_FIELD_RENAMES", "RUNTIME_PAYLOAD_TYPES",
    "SECONDARY_SCHEMA", "SECONDARY_RUNTIME_KEYS", "SECONDARY_RESULT_KEYS",
    "SECONDARY_PAYLOAD_TYPES", "SECONDARY_NESTED_KEYS", "SECONDARY_NESTED_TYPES", "SECONDARY_DISPLAY_KEYS",
    "TERTIARY_SCHEMA", "TERTIARY_RUNTIME_KEYS", "TERTIARY_RESULT_KEYS",
    "TERTIARY_PAYLOAD_TYPES", "TERTIARY_NESTED_KEYS", "TERTIARY_NESTED_TYPES", "TERTIARY_REF_PROVIDERS", "TERTIARY_DISPLAY_KEYS",
    "RUNTIME_DISPLAY_KEYS", "RESULT_PAYLOAD_KEYS", "RESULT_DEFAULT_KEYS",
    "RESULT_DEFAULT_NAMES", "PUBLIC_TASK_ITEM_KEYS",
    "EVENT_STREAM_HEARTBEAT_S", "TASK_HEARTBEAT_INTERVAL_SEC", "TASK_HEARTBEAT_STALE_SEC", "JOURNAL_PAGE_SIZE",
    "SUMMARY_TEXT",
    "CANCEL_SOURCE_TERMINAL_TEXT",
    "_KIND_DEFAULTS", "_GLOBAL_DEFAULT", "_ZOMBIE_MAX", "_ACTIVE_FALLBACK_SECONDS",
    "_CANCEL_INTENT_TTL", "_METRIC_RING_MAX",
    "_DEFAULT_TASK_HEARTBEAT_INTERVAL_S", "_MIN_TASK_HEARTBEAT_INTERVAL_S",
    "_SUB_QUEUE_MAX", "_WORKER_ENV_VARS", "_Q_EV", "_Q_BARRIER", "_Q_STOP",
    "_CLEANUP_INTERVAL", "_CHECK_INTERVAL", "_ORPHAN_MAX_ITEMS",
]
