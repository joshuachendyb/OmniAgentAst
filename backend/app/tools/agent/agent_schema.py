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
# 2026-11-30 小欧 - 记忆工具入参补齐: memory_search 增 scope_ref; memory_write 增 scope/scope_ref/importance,
#   与工具函数实际接收参数对齐(消除不可达入参), 让范围与重要性可由模型显式指定。
# 2026-11-30 小欧 - 枚举字段由 json_schema_extra 改为 Literal, 让 Pydantic 真正拒绝非法值。
# 2026-11-30 小欧 - 记忆工具参数文案整改: kind/scope 枚举补释义, subject 补示例, query 去内部实现噪音,
#   memory_search.scope_ref 口径与 memory_write 对齐(session 留空自动绑当前会话), 消除描述与实际逻辑不一致。
# 2026-11-30 小欧 - 记忆工具入参对齐业界命名: memory_read.item_id→memory_id, memory_write.kind→entity_type,
#   subject→tags(单值主题标签), title 降为可选(content 必填, 不填自动取 content 开头片段),
#   移除 source_type 入参(工具写入来源固定 agent_inferred, 不接受模型自证)。
# 2026-11-30 小欧 - 记忆工具描述分层: 工具级 AGENT_TOOL_DESCRIPTIONS 收敛为一句话路由/适用场景,
#   能力详情(何时用/行为/字段/约束/使用顺序)下沉到三个 Schema 类 docstring(进 JSON Schema 对象 description 发给 LLM),
#   并把参数清单从工具描述移出, 避免与字段说明重复堆叠。
# 2026-11-30 小欧 - 新增 MemoryUpdateInput/MemoryForgetInput 入参模型, 支撑 memory_update/memory_forget 两工具。
# 2026-12-01 opencode - MEM-12: memory_write.tags 文案改为"实体+属性主题, 留空按标题自动生成",
#   与工具侧 subject 自动生成一致, 让模型优先提供可冲突消解/扩召回的主题。
# 2026-11-30 小欧 - MemoryUpdateInput docstring 同步语义: 改内容/类型走候选, 仅改标注就地更新留审计, 重合拒绝合并。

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
        description="附加上下文，键值对字典；会作为「附加上下文」段落拼入子Agent任务（子Agent不继承父对话历史）。适合放文件路径、数据片段、范围约束等补充信息（示例：{\"file\":\"src/a.py\",\"time_range\":\"2026\"}），按需传入可省略；键≤20个、键名≤100字、值≤200字，超出会截断。"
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


class MemorySearchInput(BaseModel):
    """memory_search 入参：按关键词与范围检索已有生效记忆。

    何时用: 回答或决策前查找用户偏好/历史事实/过往经验或操作流程时使用。
    行为: 仅检索已生效记忆, 返回 memory_id、标题、内容、来源与置信度; 需看单条全文时用返回的 memory_id 调 memory_read。
    范围: scope 区分 global/project/session; scope_ref 为 project 填项目根路径, session 留空自动绑当前会话, global 忽略。
    约束: 各参数取值见字段说明; 记忆是历史参考, 与当前状态冲突时以当前为准。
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


class MemoryReadInput(BaseModel):
    """memory_read 入参：按 memory_id 读取单条记忆全文。

    何时用: 已知条目 id、需查看单条全文(含来源、置信度、状态与生效/失效时间)时使用; 本工具不做检索。
    来源: memory_id 只能取自 memory_search 或 memory_write 的返回, 不可凭空构造。
    约束: 可读取任意状态条目(含候选/失效)供核对与溯源; 记忆是历史参考, 与当前状态冲突时以当前为准。
    """
    memory_id: str = Field(
        ...,
        description="记忆条目 id（必填）：先用 memory_search 检索，取结果中的 memory_id 传入"
    )


class MemoryWriteInput(BaseModel):
    """memory_write 入参：写入一条待确认的记忆候选(门控, 不直接生效)。

    何时用: 有值得长期留存的新信息(用户偏好/事实/可复用操作流程/事件摘要)需记录时使用; 仅查已有记忆请用 memory_search。
    行为: 写入为待确认候选, 用户确认后才成为生效记忆; 返回的 memory_id 可再用 memory_read 核对。
    字段: content 必填, title 不填自动取内容开头片段; entity_type 用 fact/preference/episode/procedure; tags 为实体+属性主题(留空按标题生成), 用于冲突消解与同主题去重; scope 默认 global; importance 影响检索排序(非置信度)。
    约束: 涉路径、凭据、破坏性操作的内容一律拒绝写入; 记忆是历史参考, 与当前状态冲突时以当前为准。
    """
    content: str = Field(
        ...,
        description="记忆内容（自然语言全文，必填）"
    )
    title: Optional[str] = Field(
        None,
        description="记忆标题（可选）：简短概括，不填则自动取 content 开头片段"
    )
    entity_type: Optional[Literal["fact", "preference", "episode", "procedure"]] = Field(
        "fact",
        description="记忆类型（可选，默认 fact）：fact=客观事实或配置值, preference=用户偏好或习惯, episode=一次事件或对话摘要, procedure=可复用的操作步骤或流程",
    )
    tags: Optional[str] = Field(
        None,
        description="主题标签（可选，单值主题）：写成「实体+属性」（如「编辑器偏好」「Python 版本」），用于冲突消解与同主题扩召回；留空则由标题自动生成"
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


class MemoryUpdateInput(BaseModel):
    """memory_update 入参：修正一条已存在的记忆（内容走候选制，标注就地更新留审计）。

    何时用: 已有记忆内容过时/有误，或标题/标签/重要性/类型标注不准时使用。
    行为: 改 content/entity_type 生成"修正候选", 用户确认后才替换原记忆; 仅改 title/tags/importance 属标注,
          就地更新并留审计可回滚, 不改记忆内容; 正文/类型与另一条完全重合时拒绝并提示, 不合并。
    字段: memory_id 必填; content/title/entity_type/tags/importance 可选, 仅传需要修改的项。
    约束: 不能修改记忆范围(scope/scope_ref), 需要换范围请 forget 旧条目后重新 write; 涉路径/凭据/破坏性操作一律拒绝。
    """
    memory_id: str = Field(
        ...,
        description="要修正的记忆条目 id（必填）：来自 memory_search/memory_write/memory_read 的返回"
    )
    content: Optional[str] = Field(
        None,
        description="修正后的完整内容（可选）：提供则整段替换原正文"
    )
    title: Optional[str] = Field(
        None,
        description="修正后的标题（可选）"
    )
    entity_type: Optional[Literal["fact", "preference", "episode", "procedure"]] = Field(
        None,
        description="修正后的类型（可选，默认沿用原类型）"
    )
    tags: Optional[str] = Field(
        None,
        description="修正后的主题标签（可选，单个短词；传空串表示清除标签）"
    )
    importance: Optional[float] = Field(
        None,
        description="修正后的重要性（0~1，可选，默认沿用原值）"
    )


class MemoryForgetInput(BaseModel):
    """memory_forget 入参：遗忘一条记忆（软废弃，不再召回，保留审计）。

    何时用: 用户明确要求忘掉/删除某条记忆, 或确认某条记忆已错误无用时使用。
    行为: 置为已拒绝状态, 检索与注入不再召回; 不物理删除, 审计可追溯, 管理页可恢复。
    约束: 只处理单条, 按 memory_id 精确定位; 不可批量遗忘。
    """
    memory_id: str = Field(
        ...,
        description="要遗忘的记忆条目 id（必填）：来自 memory_search/memory_write/memory_read 的返回"
    )


__all__ = ["QuestionInput", "ScheduleInput", "DelegateAgentInput",
           "MemorySearchInput", "MemoryReadInput", "MemoryWriteInput",
           "MemoryUpdateInput", "MemoryForgetInput"]
