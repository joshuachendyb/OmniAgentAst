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
"""
agent_schema — 智能体交互工具参数模型(question / schedule / subagent)

本仓契约: _validate_params 只做顶层校验, 嵌套字段的语义校验在工具函数内手工完成。
"""
from typing import Any, Dict, List, Optional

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
    """memory_search 工具入参：按关键词与范围检索记忆条目。"""
    query: str = Field(
        ...,
        description="检索关键词；≥3 字走长词索引，2 字走短词索引与候选内兜底"
    )
    scope: Optional[str] = Field(
        None,
        description="范围过滤（可选）：global | project | session；不填则不限范围",
        json_schema_extra={"enum": ["global", "project", "session"]},
    )
    scope_ref: Optional[str] = Field(
        None,
        description="范围引用（可选）：项目根路径或会话 id；与 scope 配合精确收敛，不填则不按引用过滤"
    )
    top_k: Optional[int] = Field(
        None,
        description="最多返回条数（可选，默认取配置 memory.top_k=3）"
    )


class MemoryReadInput(BaseModel):
    """memory_read 工具入参：按条目 id 读记忆单条全文。"""
    item_id: str = Field(
        ...,
        description="记忆条目 id（memory_search 结果中的 id）"
    )


class MemoryWriteInput(BaseModel):
    """memory_write 工具入参：写入记忆候选（门控制，不直写生效条目）。"""
    title: str = Field(
        ...,
        description="记忆标题（简短概括，必填）"
    )
    content: str = Field(
        ...,
        description="记忆内容（自然语言全文，必填）"
    )
    kind: Optional[str] = Field(
        "fact",
        description="记忆类型：fact | preference | episode | procedure",
        json_schema_extra={"enum": ["fact", "preference", "episode", "procedure"]},
    )
    source_type: Optional[str] = Field(
        "agent_inferred",
        description="来源类型；工具写入只接受模型推断/外部文档，一律落为待确认候选（用户明说与工具观测由系统可信路径负责，模型不可自证）",
        json_schema_extra={"enum": ["agent_inferred", "doc_imported"]},
    )
    subject: Optional[str] = Field(
        None,
        description="归一化主题键（可选，冲突消解与去冗余用）"
    )
    scope: Optional[str] = Field(
        "global",
        description="记忆范围：global | project | session；默认 global",
        json_schema_extra={"enum": ["global", "project", "session"]},
    )
    scope_ref: Optional[str] = Field(
        "",
        description="范围引用（可选）：project 填项目根路径，session 留空自动用当前会话 id；global 忽略"
    )
    importance: Optional[float] = Field(
        0.5,
        description="重要性（0~1，可选，默认 0.5）；影响检索排序，不代表置信度"
    )


__all__ = ["QuestionInput", "ScheduleInput", "DelegateAgentInput",
           "MemorySearchInput", "MemoryReadInput", "MemoryWriteInput"]
