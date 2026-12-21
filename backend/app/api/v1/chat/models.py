# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-08-16 - 小欧 - S1(10.1.4②): ChatRequest 增 context_link_mode(任务上下文链, 默认 independent 新任务/linked 续聊需显式),
#   白名单校验在 orchestrator(10.1.4⑧), 本处仅 DTO 默认值定义
# 2026-10-03 - 小欧 - 文档[4] 5.7 项6: ChatRequest 删 context_link_mode(真源上移至会话 link 开关)
# 2026-10-03 - 小欧 - 文档[4] 5.7.14 单元1: ChatRequest 增 link_enabled(会话 link 开关值随消息到达),
#   None=未携带沿用会话当前值。禁复用 context_link_mode(旧"临时模式"通道, 复活即双通道)。

# 2026-10-29 小欧 - 输入框引用读取权收归后端: ChatRef 删 content 字段(wire 不承载正文, 正文由
#   resolver 在编排层读盘); 删 MAX_REF_CONTENT_CHARS 常量(字符上限改由 services/refs/limits 按预算
#   反推, DTO 不再设); ChatRequest.refs 增 max_length=MAX_REFS(条数上限, 与 limits 单一真源双保险) — 小欧-2026-10-29
# 2026-11-06 小欧 - ChatRef 附件字段(重建): kind 描述补 attachment, 增 attachment_id(附件记录 ID,
#   kind=attachment 时必填, 注入按 id 查表) 与 mime(MIME 展示/能力探测) — 小欧-2026-11-06
# 2026-11-14 小欧 - kind 描述串删 log/message(死来源), 收敛 file/selection/attachment/url — 小欧-2026-11-14
# 2026-12-13 小欧 - 新增 bg-tasks 三 GET 只读端点统一响应模型(success/message/data 外壳),
#   payload 按 kind 透传 dict 不设错型校验(shell/delegate 子形状由采样器单源负责) — 小欧-2026-12-13
# 2026-12-13 小欧 - payload 由透传 dict 收严为按 kind 判别的子模型(shell/delegate 字段与采样器
#   及前端类型逐字段对齐, extra=ignore 白名单剥离未知字段防采样器加字段即 500); 未知 kind 的
#   payload 一律置 null 不造假; delegate 序列化省略 artifacts/summary 的 None 但保留 current — 小欧-2026-12-13
# 2026-12-13 小欧 - 全链路整改: 子模型 extra=ignore 改 forbid(GET 与 SSE 同口径严格+可见, 采样器漂移大声失败不再静默剥字段); 未知 kind payload 不再静默置 null, 改记 error 留痕后置 null — 小欧-2026-12-13
# 2026-12-13 小欧 - 子模型字段集与 task_constant.RUNTIME_PAYLOAD_KEYS 导入期断言守恒(漂移在启动期大声失败); 键集真源收口至 task_constant
# 2026-12-14 小欧 - 后台任务载荷整改: 新增 BgTaskField 条目 {name?, value}, 子模型各字段改条目;
#   payload 改统一两槽 BgTaskPayload{runtime, result}, runtime 按 kind 收严; 删 BgTaskResult(改条目表);
#   快照 label 改条目表、result 改条目表; output_lines 正名 sampled_lines; delegate 删 summary(归 result)
# 2026-12-16 小欧 - BgTaskItem 缺省 result 改按 kind 从 RESULT_DEFAULT_KEYS 派生(原恒塞 ref 与 delegate 无 ref 契约双源冲突) — 小欧-2026-12-16
# 2026-12-18 小欧 - 订正 BgTaskPayload 与 delegate 子模型三处描述(两端点 result 可见性、artifacts/current 缺省口径; 仅注释与字段描述, 模型不变) — 小欧-2026-12-18
# 2026-12-20 小欧 - 二级主槽: delegate 一级 runtime 收敛为 status, 新增 BgTaskDelegateSecondaryRuntime 与 BgTaskSecondary{runtime,result};
#   BgTaskPayload/BgTaskItem 并列 secondary; 字段集与 SECONDARY_SCHEMA 导入期断言守恒
# 2026-12-20 小欧 - 三堂会审整改: 删恒真断言(派生表与schema自比)改BgTaskSecondary字段集断言并移除无用导入; 订正两槽过期描述为三槽 — 小欧-2026-12-20
# 2026-12-20 小欧 - LLM轮数归一级(北京老陈定案): BgTaskDelegatePayload增llm_call_count(与status并列一级runtime), BgTaskDelegateSecondaryRuntime删该字段(二级runtime收敛三键) — 小欧-2026-12-20
# 2026-12-21 小欧 - 三级落地: 新增BgTaskTertiary{runtime,result,ref}与最新步/定位符子模型, BgTaskPayload/BgTaskItem并列tertiary(快照只带ref), 字段集与TERTIARY_SCHEMA导入期断言守恒 — 小欧-2026-12-21

"""
models — 从 chat_router.py 拷出

拷贝来源: chat_router.py 第152-166行
"""

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.logger import logger

# 2026-10-29 小欧 - MAX_REF_CONTENT_CHARS 已删除(YAGNI): 读取权收归后端, wire 不承载正文,
#   引用正文上限由 services/refs/limits 按预算反推, DTO 不再设字符上限; 条数上限 MAX_REFS
#   由 services/refs/limits.py 单一真源, 前端入队即拦、后端 DTO 再拦(双保险)。
from app.services.refs.limits import MAX_REFS
from app.services.task.task_constant import (
    KIND_DELEGATE,
    KIND_SHELL,
    RESULT_DEFAULT_KEYS,
    RUNTIME_PAYLOAD_KEYS,
    RUNTIME_PAYLOAD_TYPES,
    SECONDARY_NESTED_KEYS,
    SECONDARY_RUNTIME_KEYS,
    TERTIARY_NESTED_KEYS,
    TERTIARY_RUNTIME_KEYS,
)


class ChatMessage(BaseModel):
    """拷贝自 chat_router.py 第152-155行"""
    role: str = Field(..., description="角色: system/user/assistant")
    content: str = Field(..., description="消息内容")


class ChatRef(BaseModel):
    """输入框引用条目 — 2026-10-13 小欧 - 文档[28] 4.1.6

    user content 只带 `@文件名` 提及，**正文由后端按标识读盘**且不入库、不进历史
    （chat_user_message.content 保持干净），由 resolver 在编排层读盘后拼入。
    2026-10-29 小欧 - 读取权收归后端: content 字段删除(wire 不承载正文, 见 2.3-8)。
    """
    kind: str = Field(default="file", description="来源类型: file/selection/attachment/url")
    label: str = Field(default="", description="展示名（文件名 / 选区说明）")
    path: Optional[str] = Field(default=None, description="相对项目根的路径")
    size: Optional[int] = Field(default=None, description="字节数（仅展示）")
    lineRange: Optional[Dict[str, int]] = Field(default=None, description="行号区间 {start,end}")
    # 2026-11-06 小欧 重建: 附件标识与 MIME(kind=attachment 时必填; 注入按 id 查表, path 仅展示/回执)
    attachment_id: Optional[str] = Field(default=None, description="附件记录 ID（kind=attachment 时必填）")
    mime: Optional[str] = Field(default=None, description="MIME（附件/图片展示与能力探测）")


class ChatRequest(BaseModel):
    """拷贝自 chat_router.py 第158-166行"""
    messages: List[ChatMessage] = Field(..., description="消息列表")
    stream: bool = Field(default=False, description="是否流式返回")
    temperature: Optional[float] = Field(default=0.7, ge=0, le=2, description="温度参数")
    provider: Optional[str] = Field(default=None, description="前端指定的提供商")
    model: Optional[str] = Field(default=None, description="前端指定的模型")
    session_id: Optional[str] = Field(default=None, description="会话ID")
    # context_link_mode 已废止(真源上移至会话 link 开关); 本 DTO 未设 model_config,
    # Pydantic v2 默认 extra='ignore' → 旧前端多发该字段被静默丢弃, 故前后端必须同批交付(决策 9)。
    # link_enabled 是新的唯一写入口: 禁复用 context_link_mode(旧"临时模式"通道, 复活即双通道)。
    # — 小欧 2026-10-03 文档[4] 5.7.14 单元1
    link_enabled: Optional[bool] = Field(default=None, description="会话link开关值(随消息携带; None=沿用会话当前值)")
    # 2026-10-06 小欧 - 文档[11] 3.4.3: 会话插话开关值随消息携带, None=沿用会话当前值(与 link_enabled 同语义)。
    #   唯一写入口同 link: 严禁另开 PATCH 端点(见 sessions.py:19 已废止先例)。
    allow_interject: Optional[bool] = Field(default=None, description="会话插话开关值(随消息携带; None=沿用会话当前值)")
    # 2026-10-13 小欧 - 文档[28] 4.1.6: 输入框引用(ComposerRef)随消息上行，正文不进 content。
    #   当轮消费（message_builder 拼入 LLM 消息）且不落库 → user content 保持干净、compaction 不受污染。
    #   ⚠️ 本 DTO 未设 model_config，Pydantic v2 默认 extra='ignore' → 前后端必须同批交付，
    #   否则 refs 被静默丢弃（引用卡片显示了但 Agent 收不到，且无任何报错）— 同 link_enabled 注释的教训。
    refs: Optional[List[ChatRef]] = Field(default=None, max_length=MAX_REFS,
                                          description="输入框引用条目列表(当轮有效, 不入库; 上限 20 条)")


class BgTaskField(BaseModel):
    """载荷条目 {name?, value}: name 只是显示标记(有则 UI 可渲染), 逻辑读取一律 value。"""
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, description="中文显示名, 无则仅逻辑消费")
    value: Any = Field(default=None, description="条目值(任意 JSON)")


class BgTaskShellPayload(BaseModel):
    """shell 运行期采样条目表(与 _sample_shell_runtime 及前端 BgTaskRuntimePayloadShell 对齐)。"""
    model_config = ConfigDict(extra="forbid")

    output_bytes: BgTaskField = Field(default_factory=BgTaskField, description="输出总字节数")
    sampled_lines: BgTaskField = Field(default_factory=BgTaskField, description="采样段行数(截断时为下界)")
    tail: BgTaskField = Field(default_factory=BgTaskField, description="输出尾部文本(限长)")
    truncated: BgTaskField = Field(default_factory=BgTaskField, description="尾部是否被采样上限截断")
    exit_code: BgTaskField = Field(default_factory=BgTaskField, description="退出码, 运行中为 null")


class BgTaskDelegateCurrent(BaseModel):
    """delegate 当前步子形状(与采样器 current 当前步对齐)。"""
    model_config = ConfigDict(extra="forbid")

    type: str = Field(default="", description="步骤类型")
    tool: str = Field(default="", description="当前工具名")
    summary: str = Field(default="", description="当前步摘要")


class BgTaskDelegatePayload(BaseModel):
    """delegate 一级运行遥测(主 runtime 槽): status 相位 + llm_call_count 轮数(base行用), 二级明细在 secondary.runtime — 小欧-2026-12-20。"""
    model_config = ConfigDict(extra="forbid")

    status: BgTaskField = Field(default_factory=BgTaskField, description="子智能体状态串")
    llm_call_count: BgTaskField = Field(default_factory=BgTaskField, description="LLM 调用次数(一级轮数, base行用)")


class BgTaskDelegateSecondaryRuntime(BaseModel):
    """delegate 二级 runtime 子槽(与 SECONDARY_SCHEMA 及前端 BgTaskSecondaryPayload 对齐)。"""
    model_config = ConfigDict(extra="forbid")

    current: BgTaskField = Field(default_factory=BgTaskField, description="当前动作条目; 无新步骤时条目在、value 为 null")
    tool_calls: BgTaskField = Field(default_factory=BgTaskField, description="工具调用次数")
    tool_chain: BgTaskField = Field(default_factory=BgTaskField, description="工具链(去重保序)")


class BgTaskSecondary(BaseModel):
    """二级子槽: runtime(每拍覆盖) + result(仅终态载体); 键集由 SECONDARY_SCHEMA 声明。"""
    model_config = ConfigDict(extra="forbid")

    runtime: Optional[BgTaskDelegateSecondaryRuntime] = Field(
        default=None, description="二级运行采样条目表; 采不到为 null")
    result: Optional[Dict[str, BgTaskField]] = Field(
        default=None, description="二级终态结果条目表(artifacts); 非终态载体无此键")


class BgTaskDelegateLatestStep(BaseModel):
    """delegate 三级最新步投影(与 TERTIARY_NESTED_KEYS 及前端承接对齐): 步号+类型+工具+摘要 — 小欧-2026-12-21。"""
    model_config = ConfigDict(extra="forbid")

    step: int = Field(default=0, description="步号")
    type: str = Field(default="", description="步骤类型")
    tool: str = Field(default="", description="该步首个工具名")
    summary: str = Field(default="", description="该步摘要全文")


class BgTaskTertiaryRef(BaseModel):
    """三级定位符(机读身份非遥测条目): provider 映射读取口, id 为子任务落库键 — 小欧-2026-12-21。"""
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(default="", description="读取口提供者类型(如 execution_steps)")
    id: str = Field(default="", description="定位 id(子任务落库键)")


class BgTaskTertiaryRuntime(BaseModel):
    """delegate 三级 runtime 子槽(与 TERTIARY_SCHEMA 及前端承接对齐): 步数进度+最新步 — 小欧-2026-12-21。"""
    model_config = ConfigDict(extra="forbid")

    step_count: BgTaskField = Field(default_factory=BgTaskField, description="游标已处理步数(运行期进度近似, 全量以GET步数清单为准)")
    latest_step: BgTaskField = Field(default_factory=BgTaskField, description="最新步条目(value为{step,type,tool,summary}或null)")


class BgTaskTertiary(BaseModel):
    """三级子槽: runtime(轻量增量)+result(终态定稿)+ref(定位符); 各载体只带其一, 键集由 TERTIARY_SCHEMA 声明 — 小欧-2026-12-21。"""
    model_config = ConfigDict(extra="forbid")

    runtime: Optional[BgTaskTertiaryRuntime] = Field(
        default=None, description="三级运行轻量增量(心跳//current); 采不到为 null")
    result: Optional[Dict[str, BgTaskField]] = Field(
        default=None, description="三级终态定稿条目表(step_count/final_summary); 非终态载体无此键")
    ref: Optional[BgTaskTertiaryRef] = Field(
        default=None, description="三级定位符(started/快照); 机读身份非遥测条目")


# 2026-12-13 小欧 - 子模型字段集与 RUNTIME_PAYLOAD_KEYS 导入期断言守恒: 漂移在导入期大声失败, 不靠运行期静默剔除; 类型表键集一并守恒 — 小欧-2026-12-13
assert set(BgTaskShellPayload.model_fields) == RUNTIME_PAYLOAD_KEYS[KIND_SHELL]
assert set(BgTaskDelegatePayload.model_fields) == RUNTIME_PAYLOAD_KEYS[KIND_DELEGATE]
assert set(RUNTIME_PAYLOAD_TYPES[KIND_SHELL]) == RUNTIME_PAYLOAD_KEYS[KIND_SHELL]
assert set(RUNTIME_PAYLOAD_TYPES[KIND_DELEGATE]) == RUNTIME_PAYLOAD_KEYS[KIND_DELEGATE]
# 2026-12-20 小欧 - 二级子模型与 SECONDARY_SCHEMA 同样导入期守恒(runtime键集/二级槽字段集/嵌套子形状), 漂移在导入期失败
assert set(BgTaskDelegateSecondaryRuntime.model_fields) == SECONDARY_RUNTIME_KEYS[KIND_DELEGATE]
assert set(BgTaskSecondary.model_fields) == {"runtime", "result"}
# 2026-12-21 小欧 - 三级子模型与 TERTIARY_SCHEMA 同样导入期守恒(runtime键集/最新步嵌套/三级槽字段集), 漂移在导入期失败
assert set(BgTaskTertiaryRuntime.model_fields) == TERTIARY_RUNTIME_KEYS[KIND_DELEGATE]
assert set(BgTaskDelegateLatestStep.model_fields) == TERTIARY_NESTED_KEYS[KIND_DELEGATE]["latest_step"]
assert set(BgTaskTertiary.model_fields) == {"runtime", "result", "ref"}
# 2026-12-13 小欧 - 嵌套子形状同样导入期守恒: 顶层有断言而嵌套没有时, Hub 白名单与 GET 子模型漂移只能靠运行期 500 发现 — 小欧-2026-12-13
assert (set(BgTaskDelegateCurrent.model_fields)
        == SECONDARY_NESTED_KEYS[KIND_DELEGATE]["current"])


class BgTaskPayload(BaseModel):
    """统一载荷: runtime(流式采样, 可 null)、result(一次性终态条目表)与 secondary(二级双子槽)。result 可见性按端点: /current 无此键(→None), /result 运行期为缺省空条目、终态为真值。"""
    model_config = ConfigDict(extra="forbid")

    runtime: Optional[Union[BgTaskShellPayload, BgTaskDelegatePayload]] = Field(
        default=None, description="按 kind 判别的运行采样条目表; 采不到为 null")
    result: Optional[Dict[str, BgTaskField]] = Field(
        default=None, description="终态结果条目表; /current 无此键, /result 运行期为缺省空条目")
    secondary: Optional[BgTaskSecondary] = Field(
        default=None, description="二级子槽 {runtime, result}; 心跳//current 只带 runtime, 终态帧另带 result")
    tertiary: Optional[BgTaskTertiary] = Field(
        default=None, description="三级子槽 {runtime, result, ref}; 心跳//current 只带 runtime, 终态帧另带 result, started/快照带 ref")


class BgTaskItem(BaseModel):
    """GET /chat/bg-tasks 快照项: Hub 台账公开投影白名单(不含内部遥测与治理字段)。"""
    task_id: str = Field(..., description="任务本地 id(无 kind 前缀)")
    kind: str = Field(..., description="chat|shell|delegate")
    owner_task_id: Optional[str] = Field(default=None, description="归属会话任务 id")
    session_id: Optional[str] = Field(default=None, description="归属会话 id, root 任务可为空")
    label: Dict[str, BgTaskField] = Field(default_factory=dict, description="展示名条目表")
    state: str = Field(default="", description="当前状态")
    reason: str = Field(default="", description="终态原因, 运行中为空")
    started_at_iso: str = Field(default="", description="开始时间(ISO)")
    finished_at_iso: Optional[str] = Field(default=None, description="终态时间(ISO), 未终态为 null")
    result: Dict[str, BgTaskField] = Field(
        default_factory=dict,
        description="终态结果条目表(缺省按 kind 从 RESULT_DEFAULT_KEYS 派生, delegate 无 ref)")
    secondary: Optional[BgTaskSecondary] = Field(
        default=None, description="二级子槽(快照只投影 result 的 artifacts); 无二级能力为 null")
    tertiary: Optional[BgTaskTertiary] = Field(
        default=None, description="三级子槽(快照只投影 ref 定位符); 无三级能力为 null")

    @model_validator(mode="before")
    @classmethod
    def _result_by_kind(cls, value: Any) -> Any:
        """缺省 result 按 kind 派生(单一真源 RESULT_DEFAULT_KEYS): delegate 只给 summary 不塞 ref — 小欧-2026-12-16。"""
        if isinstance(value, dict) and "result" not in value:
            data = dict(value)
            keys = RESULT_DEFAULT_KEYS.get(str(data.get("kind") or ""), ("summary",))
            data["result"] = {k: BgTaskField() for k in keys}
            return data
        return value


class BgTaskRuntimeState(BaseModel):
    """单条运行态外壳(与 task_heartbeat.data 同构, 不带 hb_seq): 恒定字段 + 统一 payload(runtime/result/secondary) — 小欧-2026-12-20。"""
    task_id: str = Field(..., description="任务本地 id")
    kind: str = Field(..., description="chat|shell|delegate")
    owner_task_id: Optional[str] = Field(default=None, description="归属会话任务 id")
    session_id: Optional[str] = Field(default=None, description="归属会话 id")
    state: str = Field(default="", description="当前状态")
    elapsed_s: float = Field(default=0.0, description="已运行秒数")
    heartbeat_interval_s: float = Field(default=20.0, description="当前心跳间隔(秒)")
    payload: Optional[BgTaskPayload] = Field(
        default=None, description="载荷三槽: runtime/secondary.runtime 按 kind 收严子模型; 采不到为 null")

    @model_validator(mode="before")
    @classmethod
    def _payload_by_kind(cls, value: Any) -> Any:
        """按 kind 把 runtime、secondary.runtime 与 tertiary.runtime 收严为对应子模型; 未知 kind 置 null 不造假 — 小欧 2026-12-14。"""
        if not isinstance(value, dict) or not isinstance(value.get("payload"), dict):
            return value
        data = dict(value)
        payload = dict(data["payload"])
        kind = data.get("kind")
        raw = payload.get("runtime")
        if kind == "shell":
            payload["runtime"] = BgTaskShellPayload.model_validate(raw) if raw is not None else None
        elif kind == "delegate":
            payload["runtime"] = BgTaskDelegatePayload.model_validate(raw) if raw is not None else None
        else:
            # 未知 kind 不静默吞: 记错留痕后置 null(新 kind 漏登记模型时大声失败) — 小欧-2026-12-14
            if raw is not None:
                logger.error(f"[BgTaskRuntimeState] 未知 kind={kind!r} 的 runtime 置 null, task_id={data.get('task_id')}")
            payload["runtime"] = None
        sec = payload.get("secondary")
        if isinstance(sec, dict):
            sec = dict(sec)
            # 二级槽只属登记了 schema 的 kind; 子槽 runtime 同样按 kind 收严
            sec["runtime"] = (BgTaskDelegateSecondaryRuntime.model_validate(sec["runtime"])
                              if kind == "delegate" and isinstance(sec.get("runtime"), dict)
                              else None)
            payload["secondary"] = sec if kind == "delegate" else None
        elif sec is not None:
            payload["secondary"] = None
        # 三级槽同理: 只属登记了 TERTIARY_SCHEMA 的 kind(delegate), runtime 子槽按 kind 收严; ref/result 原样过子模型 — 小欧-2026-12-21
        ter = payload.get("tertiary")
        if isinstance(ter, dict):
            ter = dict(ter)
            ter["runtime"] = (BgTaskTertiaryRuntime.model_validate(ter["runtime"])
                              if kind == "delegate" and isinstance(ter.get("runtime"), dict)
                              else None)
            payload["tertiary"] = ter if kind == "delegate" else None
        elif ter is not None:
            payload["tertiary"] = None
        data["payload"] = payload
        return data


class BgTasksData(BaseModel):
    items: List[BgTaskItem] = Field(default_factory=list, description="台账快照项(按开始时间升序)")
    count: int = Field(default=0, description="items 条数")
    metrics: Optional[List[Dict[str, Any]]] = Field(
        default=None, description="治理指标环形缓冲(include_metrics=1 时给出, 否则 null)")


class BgTasksResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    message: str = Field(default="ok", description="提示信息")
    data: BgTasksData = Field(default_factory=BgTasksData, description="台账数据")


class BgTaskRuntimeResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    message: str = Field(default="ok", description="提示信息")
    data: Optional[BgTaskRuntimeState] = Field(
        default=None, description="运行态对象; 无台账为 null")


class BgTaskToolCancelData(BaseModel):
    """工具级取消回执数据: 只反映 Hub 台账, 不碰 chat 台账。"""
    task_key: str = Field(default="", description="被操作的后台任务键(kind:id)")
    state: str = Field(default="", description="操作后台账状态, 无记录为空")
    matched: int = Field(default=0, description="命中的台账条目数")
    requested: int = Field(default=0, description="本次新发起取消数")
    already_requested: int = Field(default=0, description="此前已请求取消数")
    already_terminal: int = Field(default=0, description="已终态无需取消数")


class BgTaskToolCancelResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    message: str = Field(default="ok", description="提示信息")
    data: Optional[BgTaskToolCancelData] = Field(
        default=None, description="取消回执; 参数不合法时为 null")
