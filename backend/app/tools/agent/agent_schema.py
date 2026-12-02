# -*- coding: utf-8 -*-
# 2026-11-18 商量 - 新增 question/schedule 输入模型: 扁平 List[Dict[str, Any]], 避免嵌套 BaseModel 生成 $defs/$ref 被严格 provider 拒绝
# 2026-11-19 小欧 - ScheduleInput.items 描述引用 tool_constants.SCHEDULE_ITEMS_PARAM_DESC(与校验/失败 hint 同源),
#   规格收紧: 条数≤20、content≤100字; 并经 json_schema_extra 内联 item schema 把 enum/required/maxLength
#   前置到参数层(不嵌套 BaseModel 故无 $ref), 校验层 schedule._normalize_items 为兜底双保险
# 2026-11-19 小欧 - ScheduleInput 增 plan_stage 必填参数(enum init/update/finish), LLM 主动阶段决策
# 2026-11-19 小欧 - QuestionInput 约束按 schedule 模式前置: 描述改引用 QUESTION_ITEMS_PARAM_DESC(单一真源),
#   json_schema_extra 内联 QUESTION_ITEM_SCHEMA + maxItems; 实测无 $ref/$defs — 小欧-2026-11-19


# 2026-11-28 小欧 - DelegateAgentInput 参数对齐业界(OpenCode): agent/prompt/description/background/model，
#   扁平内联 schema 无 $ref；类 docstring 点明 subagent 入参，context 说明结构与有界；
# 2026-11-29 小欧 - 去 min_length，参数名改 agent/background，与 OpenCode 一致；required=[agent, description, prompt]
# 2026-11-28 小欧 - 长度/键数上限改从 tool_constants 导入, 与 tool 内 _normalize_params 校验同源
# 2026-11-30 小欧 - 记忆工具入参补齐: search_memory 增 scope_ref; create_memory 增 scope/scope_ref/importance,
#   与工具函数实际接收参数对齐(消除不可达入参), 让范围与重要性可由模型显式指定。
# 2026-11-30 小欧 - 枚举字段由 json_schema_extra 改为 Literal, 让 Pydantic 真正拒绝非法值。
# 2026-11-30 小欧 - 记忆工具参数文案整改: kind/scope 枚举补释义, subject 补示例, query 去内部实现噪音,
#   search_memory.scope_ref 口径与 create_memory 对齐(session 留空自动绑当前会话), 消除描述与实际逻辑不一致。
# 2026-11-30 小欧 - 记忆工具入参对齐业界命名: get_memory.mem_handle→mem_handle, create_memory.kind→entity_type,
#   subject→tags(单值主题标签), title 降为可选(content 必填, 不填自动取 content 开头片段),
#   移除 source_type 入参(工具写入来源固定 agent_inferred, 不接受模型自证)。
# 2026-11-30 小欧 - 记忆工具描述分层: 工具级 AGENT_TOOL_DESCRIPTIONS 收敛为一句话路由/适用场景,
#   能力详情(何时用/行为/字段/约束/使用顺序)下沉到三个 Schema 类 docstring(进 JSON Schema 对象 description 发给 LLM),
#   并把参数清单从工具描述移出, 避免与字段说明重复堆叠。
# 2026-11-30 小欧 - 新增 UpdateMemoryInput/DeleteMemoryInput 入参模型, 支撑 update_memory/delete_memory 两工具。
# 2026-12-01 opencode - create_memory.tags 文案改为"实体+属性主题, 留空按标题自动生成",
#   与工具侧 subject 自动生成一致, 让模型优先提供可冲突消解/扩召回的主题。
# 2026-11-30 小欧 - UpdateMemoryInput docstring 同步语义: 改内容/类型走候选, 仅改标注就地更新留审计, 重合拒绝合并。
# 2026-12-01 opencode - SearchMemoryInput/CreateMemoryInput docstring 补写入引导: 候选不进检索域(写前查重无收益)、
#   写入自带内容哈希去重(无需先 search)、涉路径/commit 运维叙述改写为不含路径的说明性文字。
# 2026-12-01 opencode - entity_type 四类说明精简为纯名称对照(对齐 semantic/episodic/procedural 术语), 全仓标准串一字不差:
#   fact=事实, preference=偏好, episode=情景事件, procedure=操作步骤。
# 2026-12-01 opencode - kind 标识符对齐业界四分: fact→semantic, episode→episodic, procedure→procedural
#   (preference 不变); 标准串更新为 semantic=语义事实, preference=用户偏好, episodic=情景事件, procedural=操作步骤。
# 2026-12-01 opencode - schema docstring 校正与补全: entity_type 说明去掉已不可手写的 episodic/procedural(现仅 semantic/preference),
#   五个记忆工具 docstring 统一补「工具族关系与通常顺序」, 让 LLM 在任一工具描述里看清彼此分工与调用次序。
# 2026-12-01 opencode - 删除五个记忆工具 Schema docstring 的「功能」与「工具族与顺序」段(实现细节与工具介绍),
#   工具介绍/关系/顺序单一真源归 agent_register 描述字典, docstring 仅保留入口参数与返回信息。
# 2026-12-02 opencode - 撤回 12-01「tags 留空按标题自动生成 subject」: subject 作为破坏性语义键不得臆造,
#   改为仅显式 tags 作 subject, 留空即 None(仅全文归一去重); 字段/类 docstring 文案同步, 与 create_memory 实现一致。
# 2026-12-02 opencode - 术语统一: 候选→待确认、软废弃→移除; 仅 docstring 文案, 模型字段与校验不变。
# 2026-12-02 12:05:29 小欧 - DelegateAgentInput.context 文案改为软门槛建议措辞(建议键≤20/键名≤100/值≤200)，去掉"超出会截断"的不实承诺; 仅文案不改逻辑


"""
agent_schema — 智能体交互工具参数模型(question / schedule / subagent)

本仓契约: _validate_params 只做顶层校验, 嵌套字段的语义校验在工具函数内手工完成。
"""
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.tools.tool_constants import (
    QUESTION_INPUT_MAX_QUESTIONS,  # 2026-11-19 小欧: question 约束单一真源(schema 与校验同源, 同 schedule 模式)
    QUESTION_ITEM_SCHEMA,
    QUESTION_ITEMS_PARAM_DESC,
    SCHEDULE_INPUT_MAX_ITEMS,  # 2026-11-19 小欧: items 参数约束单一真源(schema 与校验同源)
    SCHEDULE_ITEM_SCHEMA,
    SCHEDULE_ITEMS_PARAM_DESC,
    SCHEDULE_PLAN_STAGE_DESC,
    SCHEDULE_PLAN_STAGES,
)


class QuestionInput(BaseModel):
    questions: List[Dict[str, Any]] = Field(
        ..., description=QUESTION_ITEMS_PARAM_DESC,
        # 2026-11-19 小欧 - 约束前置参数层(同 schedule): item/options 内联 schema
        #   (required/additionalProperties/maxLength/maxItems) + maxItems; 扁平类型不引入 $ref。
        json_schema_extra={"items": QUESTION_ITEM_SCHEMA, "maxItems": QUESTION_INPUT_MAX_QUESTIONS},
    )


class ScheduleInput(BaseModel):
    items: List[Dict[str, Any]] = Field(
        ...,
        description=f"任务计划清单及状态说明。{SCHEDULE_ITEMS_PARAM_DESC}",
        # 2026-11-19 小欧 - 约束前置参数层: item 内联 schema(enum/required/additionalProperties/maxLength)
        #   + maxItems, 让 LLM 从参数结构就无法填错 status/字段; 实测无 $ref/$defs, 严格 provider 兼容。
        #   List[Dict[str,Any]] 保持扁平类型(不嵌套 BaseModel), json_schema_extra 只加约束不引入引用。
        json_schema_extra={"items": SCHEDULE_ITEM_SCHEMA, "maxItems": SCHEDULE_INPUT_MAX_ITEMS},
    )
    # 2026-11-19 小欧 - plan_stage 必填: LLM 主动声明的计划阶段(init/update/finish), enum 前置约束;
    #   与 items 宽松核对后反馈, 非精密绑定
    plan_stage: str = Field(
        ..., description=SCHEDULE_PLAN_STAGE_DESC,
        json_schema_extra={"enum": list(SCHEDULE_PLAN_STAGES)},
    )


class DelegateAgentInput(BaseModel):
    """subagent 工具入参：把只读子任务交给隔离上下文中的子Agent执行；子Agent不继承父对话历史，仅能使用只读工具（不能写文件、执行命令或向用户提问）。"""
    agent: str = Field(
        ...,
        description="子Agent类型；可用类型见工具描述末尾的「可用子Agent类型」列表（含 SubagentTools.md 里配置的自定义类型）"
    )
    description: str = Field(
        ...,
        description="子任务本身的描述（做什么，简短说明，必填）；会作为「任务描述」段落拼入子Agent任务"
    )
    prompt: str = Field(
        ...,
        description="子任务的执行规范要求（怎么做：步骤、方法、约束、期望输出）；子Agent不继承父对话历史，必须自包含"
    )
    context: Optional[Dict[str, Any]] = Field(
        None,
        description="附加上下文，键值对字典；会作为「附加上下文」段落拼入子Agent任务（子Agent不继承父对话历史）。适合放文件路径、数据片段、范围约束等补充信息（示例：{\"file\":\"src/a.py\",\"time_range\":\"2026\"}），按需传入可省略；建议键≤20个、键名≤100字、值≤200字；"
    )
    background: bool = Field(
        False,
        description="是否在后台异步运行：false（默认）=前台同步，本轮阻塞等子Agent完成并返回摘要+用量；true=立即返回 delegate_id（本次委托标识），子Agent后台执行、结果经 inbox 在后续轮次回灌，本轮拿不到结果不要基于它作答。当后续步骤依赖子Agent结果时用 false，不依赖结果、希望本轮继续做别的事时用 true。注：本轮为混合并行（subagent 与普通工具同轮）时，无论传 true/false 均强制前台同步执行，以保证时序确定。"
    )
    model: Optional[Dict[str, Any]] = Field(
        None,
        description="本次委托使用的模型（可选）：{provider: 供应商, model: 模型ID}，两个字段必填；不传则沿用子Agent配置或父Agent的会话/全局模型。端点与凭据按 provider 从配置查，勿在入参填；模型不在白名单会回落并告警。",
        json_schema_extra={
            "properties": {
                "provider": {"type": "string", "description": "模型供应商（如 deepseek / qiniu / moonshot / zhipuai）"},
                "model": {"type": "string", "description": "模型 ID（如 deepseek-chat / kimi-k2.6 / glm-4.5）"},
            },
            "required": ["provider", "model"],
            "additionalProperties": False,
        },
    )


class SearchMemoryInput(BaseModel):
    """入口参数：
        query：必填，非空检索关键词（用户偏好/历史事实/操作流程等）；空白直接返回 ERR_PARAMETER_EMPTY。
        scope：可选，global/project/session 限定检索范围；为空不限定。
        scope_ref：可选，project 传项目根路径、session 传会话 id；session 未传时自动绑定当前会话
            （无会话 id 绑空串，避免退化为跨会话检索）。
        top_k：可选，命中上限；缺省由 retrieve 配置决定。

    返回信息：
        成功：条目摘要列表，每条含 mem_handle/scope/entity_type/title/content/tags/
            confidence/importance/source_ref/status； 结果已含正文可直接参考.
            需来源类型/双时态/取代链等完整字段用 get_memory获取。
    """
    query: str = Field(
        ...,
        description="检索关键词（必填）：用短语或关键片段（如「构建命令」「接口超时」），避免整句"
    )
    scope: Optional[Literal["global", "project", "session"]] = Field(
        None,
        description="范围过滤（可选）：global=跨项目通用, project=指定项目, session=当前会话；不填则不限范围",
    )
    scope_ref: Optional[str] = Field(
        None,
        description="范围引用（可选）：project 填项目根路径；session 留空自动用当前会话 id；global 忽略；不填则不按引用过滤"
    )
    top_k: Optional[int] = Field(
        None,
        description="最多返回条数（可选，默认取配置 memory.top_k=3）"
    )


class GetMemoryInput(BaseModel):
    """入口参数：
        mem_handle：必填，目标条目 id；空白直接返回 错误。

    返回信息：
        成功：为条目详情 = 摘要字段（mem_handle/scope/entity_type/title/content/tags/
            confidence/importance/source_ref/status）+ source_type/valid_from/valid_to/recorded_at/
            superseded_by/last_used_at/use_count；不含 content_hash 与 structured 原始 JSON（内部噪音）。
     """
    mem_handle: str = Field(
        ...,
        description="记忆条目 id（必填）：先用 search_memory 检索，取结果中的 mem_handle 传入"
    )


class CreateMemoryInput(BaseModel):
    """入口参数：
        content：必填，记忆正文；空白直接返回 ERR_PARAMETER_EMPTY。
        title：可选，标题；缺省取 content 前 40 字符。
        entity_type：可选，缺省 semantic，非法值回落 semantic 并告警；类型仅 semantic=语义事实, preference=用户偏好
            （情景事件/操作步骤由系统实时派生，不可手写）。
        tags：可选，单个主题标签（建议显式提供「实体+属性」）；系统仅以此字段作 subject，
            留空则该条不参与同主题冲突消解/扩召回，只按正文归一去重（不臆造主题）。
        scope：可选枚举 global/project/session，缺省 global；非法回落 global；project 缺 scope_ref 回落
            global 并告警；session 缺 scope_ref 取当前会话 id。
        scope_ref：可选，project 传项目根路径、session 传会话 id。
        importance：可选，重要性 0~1，缺省 0.5。

    返回信息：
        成功：data = mem_handle/status/title/entity_type/tags/importance；status 通常为 candidate，
            llm_data 带 _write_hint 说明待确认及后续 read/update/delete 用法。
      """
    content: str = Field(
        ...,
        description="记忆内容（自然语言全文，必填）"
    )
    title: Optional[str] = Field(
        None,
        description="记忆标题（可选）：简短概括，不填则自动取 content 开头片段"
    )
    entity_type: Optional[Literal["semantic", "preference"]] = Field(
        "semantic",
        description="记忆类型（可选，默认 semantic）：semantic=语义事实, preference=用户偏好（情景事件/操作步骤由系统实时派生，不可手写）",
    )
    tags: Optional[str] = Field(
        None,
        description="主题标签（可选，单值主题）：写成「实体+属性」（如「编辑器偏好」「Python 版本」）；这是同主题冲突消解/扩召回的**唯一依据**，强烈建议显式提供，留空则该条不参与同主题收敛（仅按正文归一去重）"
    )
    scope: Optional[Literal["global", "project", "session"]] = Field(
        "global",
        description="记忆范围（默认 global）：global=跨项目通用, project=指定项目, session=当前会话",
    )
    scope_ref: Optional[str] = Field(
        "",
        description="范围引用（可选）：project 填项目根路径，session 留空自动用当前会话 id；global 忽略"
    )
    importance: Optional[float] = Field(
        0.5,
        description="重要性（0~1，可选，默认 0.5）；影响检索排序，不代表置信度"
    )


class UpdateMemoryInput(BaseModel):
    """入口参数：
        mem_handle：必填，待修正条目 id（可由 search_memory 获得）；空白取 ERR_PARAMETER_EMPTY。
        content：可选，新正文；提供且变化即触发身份变更，不得为空。
        title：可选，新标题。
        entity_type：可选，提供且变化即触发身份变更，非法值忽略并告警；类型仅 semantic=语义事实, preference=用户偏好
            （情景事件/操作步骤由系统实时派生，不可手写，不可改为此类）。
        tags：可选，新主题标签。
        importance：可选，新重要性。
        以上 content/title/entity_type/tags/importance 至少提供一个，否则 ERR_PARAMETER_EMPTY。

    返回信息：
        成功: mem_handle（可能为新待确认 id）/status/revised_from/change_type；
            change_type ∈ amended（就地改标注）/unchanged（无变化）/revised（生成修正待确认），
            身份变更修正另带 auto_superseded（旧待确认是否已自动作废）。
        """
    mem_handle: str = Field(
        ...,
        description="要修正的记忆条目 id（必填）：来自 search_memory/create_memory/get_memory 的返回"
    )
    content: Optional[str] = Field(
        None,
        description="修正后的完整内容（可选）：提供则整段替换原正文"
    )
    title: Optional[str] = Field(
        None,
        description="修正后的标题（可选）"
    )
    entity_type: Optional[Literal["semantic", "preference"]] = Field(
        None,
        description="修正后的类型（可选，默认沿用原类型）：semantic=语义事实, preference=用户偏好（情景事件/操作步骤由系统实时派生，不可改为此类）"
    )
    tags: Optional[str] = Field(
        None,
        description="修正后的主题标签（可选，单个短词；传空串表示清除标签）"
    )
    importance: Optional[float] = Field(
        None,
        description="修正后的重要性（0~1，可选，默认沿用原值）"
    )


class DeleteMemoryInput(BaseModel):
    """入口参数：
        mem_handle：必填，要遗忘的条目 id（可由 search_memory/get_memory 获得）；空白报错。

    返回信息：
        成功：data = {mem_handle, status="rejected"}，llm_data 说明已移除、保留审计、不提供物理删除。
     """
    mem_handle: str = Field(
        ...,
        description="要遗忘的记忆条目 id（必填）：来自 search_memory/create_memory/get_memory 的返回"
    )


__all__ = ["QuestionInput", "ScheduleInput", "DelegateAgentInput",
           "SearchMemoryInput", "GetMemoryInput", "CreateMemoryInput",
           "UpdateMemoryInput", "DeleteMemoryInput"]
