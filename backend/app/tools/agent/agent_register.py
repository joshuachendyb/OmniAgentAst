# -*- coding: utf-8 -*-
# 2026-11-18 商量 - 新增 question/schedule 注册点(模板参照 timer_register.py): 分类 AGENT, 扁平 input_model, 描述遵循简洁路由规范
# 2026-11-19 小欧 - schedule 注册声明 hide_from_steps=True(清单走 notice→taskinfo, 前端步骤流不画工具行);
#   schedule 注册描述为工具级路由文案; items 字段规格由 schema description 引用 tool_constants.SCHEDULE_ITEMS_PARAM_DESC
# 2026-11-19 小欧 - 注册描述"中途更换/必须更新每个状态"改"中途替换/状态按实际进度填写", 消除术语不一致与 pending 误导
# 2026-11-19 小欧 - 注册描述补 plan_stage 必填说明(init/update/finish)
# 2026-11-19 小欧 - question 注册也声明 hide_from_steps=True(与 schedule 同: 非业务交互 tool 不画通用工具行)
# 2026-11-19 小欧 - question 工具描述字段顺序统一 header(可选)→question→options; multiple 改 single(默认true单选) — 小欧-2026-11-19
# 2026-11-28 小欧 - 委托工具主名 delegateagent→subagent，工具描述改静态路由字符串并入参说明列全 6 参数；
#   examples 按 description(任务描述)/prompt(执行规范)语义重写；生态别名归一见 tools_alias_mapper
# 2026-11-30 小欧 - 注册记忆工具三件套 search_memory/get_memory/create_memory(二期开放);
#   检索走 services.memory.retrieve 同一入口, 写入走 write_gate 门控, 描述含"历史参考"警示。
# 2026-11-30 小欧 - 补齐三件套 examples, 与其余 agent 工具一样进入 LLM 工具定义。
# 2026-11-30 小欧 - 记忆三件套描述由 memory.py 迁入本文件 AGENT_TOOL_DESCRIPTIONS(遵循全仓"描述入 register 字典"惯例),
#   并补分工与使用顺序; 去掉中间 _memory_desc 字典, 注册时直接查描述字典。
# 2026-11-30 小欧 - 描述格式对齐 question/schedule/subagent: 统一"适用于: ... 参数: 名称(含义)+..."结构。
# 2026-11-30 小欧 - 记忆工具描述/examples 对齐业界命名: mem_handle→mem_handle, kind→entity_type/subject→tags,
#   title 降为可选、去 source_type; 返回语统一为 mem_handle。
# 2026-11-30 小欧 - 记忆工具扩为五件套: 注册 update_memory/delete_memory(描述/入参模型/examples/实现)。
# 2026-11-30 小欧 - update_memory 描述补"标注就地更新/重合拒绝合并"两类语义, 与 write_gate 分流口径一致。
# 2026-12-01 opencode - search_memory/create_memory 描述补写入引导: 候选不进检索域故写前 search 无收益,
#   写入自带内容哈希去重无需先查, 涉路径/commit 的运维叙述须改写为不含路径的说明性文字, 消除空转查重与危险正文被拒的误用。
# 2026-12-01 opencode - 工具统一动词前置命名: search_memory/get_memory/create_memory/update_memory/delete_memory,
#   全仓同步注册键、输入模型、examples、描述文案与 Schema 类名。
# 2026-12-01 opencode - 工具介绍校正为纯功能文字(去"内容哈希"等实现细节); 记忆工具族关系与推荐调用顺序
#   以 _MEMORY_TOOL_ORDER_HINT 单一真源统一追加到五工具介绍; 移除 Schema docstring 的「功能」与「工具族与顺序」段,
#   工具介绍单一真源归本文件描述字典, Schema docstring 只保留参数/返回。
# 2026-12-01 opencode - 记忆工具描述复核修正: 使用顺序改为①创建②使用③更新; 去掉 hint 与个体描述重复的"历史参考"句(仅留 hint);
#   get_memory 补 mem_handle 可源自 update_memory; search_memory 补指向 get_memory 并去重; ①创建去"自动创建"易误导表述。
# 2026-12-02 opencode - 记忆工具描述术语统一: 候选→待确认记忆、废弃→移除、程序记忆→操作步骤,
#   与工具实现/schema/前端标签同口径, 仅文案不改注册契约。
# 2026-12-02 老杨 - 复核整改: _MEMORY_TOOL_ORDER_HINT 中 delete_memory 提示词"废弃"改"移除",
#   与同文件术语统一声明及工具描述同口径; 仅文案不改注册契约。
# 2026-12-02 小欧 - 对齐 opencode 2.2.5: subagent 可用类型列表改 callable 动态查注册表(热重载新增类型立即可见)
"""
agent_register — 智能体交互工具注册点(question / schedule / subagent)
"""
from app.logger import logger
from app.tools.agent.agent_schema import (
    CreateMemoryInput,
    DelegateAgentInput,
    DeleteMemoryInput,
    GetMemoryInput,
    QuestionInput,
    ScheduleInput,
    SearchMemoryInput,
    UpdateMemoryInput,
)
from app.tools.agent.memory import (
    create_memory,
    delete_memory,
    get_memory,
    search_memory,
    update_memory,
)
from app.tools.agent.plugin_loader import load_plugins
from app.tools.agent.question import question
from app.tools.agent.schedule import schedule
from app.tools.agent.subagent_config import get_subagent_registry
from app.tools.agent.subagent_delegate import delegateagent
from app.tools.registry import tool_registry
from app.tools.tool_types import ToolCategory

# 描述仅作一句话路由/适用场景说明, 能力详情写在 Schema 类 description(会进 JSON Schema 发给 LLM)。
AGENT_TOOL_DESCRIPTIONS = {
    "question": (  # 2026-11-19 小欧: 工具级路由描述; questions 字段规格见 tool_constants.QUESTION_ITEMS_PARAM_DESC
        "适用于:任务中有不确认的处理方法的时候邀请用户决策"
        "发问的场景：需要有歧义，指令理解不准确、处理有多个方案，需用户进一步给出准确答复"
        "questions 为问题数组, 每项含 header(问题标题, 可选)/question(问题描述, 必填)/options(选项数组, 必填)/single(是否单选, 默认true)。"
        "阻塞等待回答后继续。"
    ),
    "schedule": (  # 2026-11-19 小欧: 工具级路由描述; items 字段规格见 tool_constants.SCHEDULE_ITEMS_PARAM_DESC(schema/失败hint 引用)
        "适用: 任务含多步骤(≥3)或用户索要计划时; 单一简单步骤严禁使用。"
        "在长任务中，根据任务进展实时更新及时通知，便于用户掌握任务进展。"
        "创建/更新/结束当前任务的用户可见的执行计划清单,实时同步任务计划完成状态。"
        "中途替换-可按需修改每项的content与status, status按实际进度填写即可(pending/in_progress/completed/cancelled)。"
        "必填 plan_stage 声明本次阶段(init=初建/update=更新进展/finish=结束清空), 需与 items 相符。"
    ),
    # 2026-11-28 小欧: 工具级路由描述(静态字符串, 同 question/schedule); 可用 agent 取值见 Schema 描述
    "subagent": (
        "适用于: 把可独立完成的只读子任务交给子Agent在隔离上下文执行，完成后回传摘要供本Agent整合；"
        "类似的多步子任务:搜索多来源研究分析 、独立审查验证、特殊场景特殊专门工具集子任务、知识库多域对照及其它未归类子任务。"
        "参数: agent(目标子Agent类型) + description(任务本身描述，做什么) + prompt(执行规范要求，怎么做：步骤/约束/输出) + context(可选附加上下文) + background(同步/异步模式，详见参数说明) + model(可选模型结构)。"
        "[不建议] 在并行执行中使用本tool工具。"
    ),
    # 2026-11-30 小欧: 记忆三件套描述收敛为一句话路由(对齐 question/schedule/subagent); 能力详情(何时用/行为/字段/约束)下沉到 Schema 类 docstring。
    "search_memory": (
        "适用于: 回答或决策前需查找已有记忆(用户偏好/历史事实/过往经验或操作流程)时使用; "
        "仅检索已有记忆条目(摘要), 需要单条全文用 get_memory。"
    ),
    "get_memory": (
        "适用于: 已知 mem_handle、需查看单条记忆全文(含来源、置信度、状态与生效/失效时间)时使用; 本工具不检索。"
        "mem_handle 取自 search_memory/create_memory/update_memory 的返回，不可凭空构造。"
    ),
    "create_memory": (
        "适用于: 将值得长期留存的新信息记录时使用; 写入自带内容去重, 写前无需先 search_memory 查重; "
        "涉路径/凭据/破坏性操作一律拒绝, 涉路径或commit的运维叙述请改写为不含路径的说明性文字; "
        "仅查已有记忆请用 search_memory。"
    ),
    "update_memory": (
        "适用于: 已有记忆内容过时/有误, 或标题/标签/重要性/类型标注不准时使用; "
        "改内容或类型生成修正待确认记忆, 用户确认后替换原记忆, 仅改标题/标签/重要性则直接更新并保留修订记录; "
        "不改记忆范围, 正文/类型与另一条完全重合时拒绝合并; 仅查记忆请用 search_memory。"
       ),
    "delete_memory": (
        "适用于: 需要忘掉/删除某条记忆条目, 或确认某条记忆已错误无用时使用; "
        "移除后不再召回, 不物理删除, 保留审计可恢复; 只处理单条。"
    ),
}

# 2026-12-01 opencode - 记忆工具族关系与推荐调用顺序(单一真源): 五个记忆工具描述末尾统一追加,
#   让 LLM 在任一工具的工具介绍里看清彼此分工与调用次序。
_MEMORY_TOOL_NAMES = {"search_memory", "get_memory", "create_memory", "update_memory", "delete_memory"}
_MEMORY_TOOL_ORDER_HINT = (
    "\n记忆是历史参考，与当前状态冲突时以当前为准。记忆工具使用顺序:"
    "\n①创建：需长期留存的新信息时调用 create_memory 新建（自带内容去重）；"
    "\n②使用 search_memory(检索定位) → get_memory(需要时取单条全文); "
    "\n③更新 update_memory(修正内容/标注, 须先有 mem_handle), 整条不再需要时用 delete_memory 移除。"
)

AGENT_INPUT_MODELS = {
    "question": QuestionInput,
    "schedule": ScheduleInput,
    "subagent": DelegateAgentInput,
    "search_memory": SearchMemoryInput,
    "get_memory": GetMemoryInput,
    "create_memory": CreateMemoryInput,
    "update_memory": UpdateMemoryInput,
    "delete_memory": DeleteMemoryInput,
}

AGENT_TOOL_EXAMPLES = {
    "question": [
        {
            "questions": [
                {
                    "question": "选择哪种认证方式?",
                    "header": "认证",
                    "options": [
                        {"label": "OAuth", "description": "第三方登录"},
                        {"label": "JWT", "description": "自建账号体系"},
                    ],
                }
            ]
        }
    ],
    "schedule": [
        {
            "items": [
                {"content": "分析需求", "status": "completed"},
                {"content": "编写代码", "status": "in_progress"},
                {"content": "测试", "status": "pending"},
            ],
            "plan_stage": "init",
        }
    ],
    "subagent": [
        {
            "agent": "researcher",
            "description": "调研 2026 年 Windows 桌面 Agent 框架的上下文隔离与工具子集设计",
            "prompt": "按三个步骤执行：①用网络搜索收集近一年内主流 Windows 桌面 Agent 框架资料；②逐一核对各框架的上下文隔离机制与工具子集策略；③输出对照表，每项标注来源与可信度，总字数≤300。",
            "context": {"focus": "上下文隔离", "time_range": "2026"},
        },
        {
            "agent": "general",
            "description": "审查 src 目录代码风格并输出问题清单",
            "prompt": "遍历 src 目录，按 PEP8/命名规范/注释完整性三类检查；只读取不改文件；按「文件:行号 - 问题 - 建议」逐条列出，无问题则明确说明。",
            "context": {"file": "src/", "focus": "代码风格"},
            "background": True,
        },
    ],
    "search_memory": [
        {"query": "用户偏好", "scope": "global"},
        {"query": "上次任务的错误处理", "scope": "session"},
        {"query": "项目构建命令", "scope": "project", "scope_ref": "F:\\OmniAgentAs-01"},
    ],
    "get_memory": [
        {"mem_handle": "pref-用户偏好"},
    ],
    "create_memory": [
        {"title": "用户偏好", "content": "用户更习惯用 vim 而不是 nano",
         "entity_type": "preference", "tags": "编辑器偏好"},
        {"content": "某规范要求的命名约定", "entity_type": "semantic",
         "scope": "project", "scope_ref": "F:\\OmniAgentAs-01"},
    ],
    "update_memory": [
        {"mem_handle": "pref-用户偏好",
         "content": "用户更习惯用 vim（已确认，替代旧说法）"},
        {"mem_handle": "pref-用户偏好", "importance": 0.8, "tags": "编辑器偏好"},
    ],
    "delete_memory": [
        {"mem_handle": "pref-用户偏好"},
    ],
}

# 2026-11-27 小欧 - 隐藏工具清单提升为模块级常量(真源): e2e_helpers.INTERNAL_TOOLS 从此派生,
#   消除硬编码漂移风险(P2-3 整改)。hide_from_steps=True 的工具只落库不进 SSE 步骤流。
AGENT_HIDE_FROM_STEPS = {"schedule", "question"}


def _register_agent_tools():
    """注册 question/schedule 与委托工具 — 商量 2026-11-18 / 小欧 2026-11-28"""
    tool_methods = {"question": question, "schedule": schedule,
                    "subagent": delegateagent,
                    "search_memory": search_memory,
                    "get_memory": get_memory,
                    "create_memory": create_memory,
                    "update_memory": update_memory,
                    "delete_memory": delete_memory}
    # 插件先注册：委托工具的可用 agent 列表来自运行期注册表，扫描必须早于 delegateagent 注册 — 小欧 2026-11-28
    load_plugins()
    # 2026-11-19 小欧 - 前端步骤流隐藏(非业务 tool 共性): 两者都是 agent 与用户的交互, 产出由专属 UI 呈现,
    #   不画通用工具行; 落库/喂 LLM 照常。schedule→notice 清单卡; question→interact 问询浮层。
    hide_from_steps = AGENT_HIDE_FROM_STEPS
    # 可用类型列表改 callable 动态生成：每次 resolved_description 查注册表，热重载新增类型立即可见 — 小欧 2026-12-02
    def _subagent_desc() -> str:
        base = AGENT_TOOL_DESCRIPTIONS.get("subagent", "")
        registry = get_subagent_registry()
        available = registry.list_available()
        if available:
            base += "\n可用子Agent类型：" + "、".join(
                f"{aid}（{cfg.capability}）"
                for aid in available
                if (cfg := registry.get(aid)) is not None
            )
        return base

    for name, method in tool_methods.items():
        base_desc = (_subagent_desc if name == "subagent"
                     else AGENT_TOOL_DESCRIPTIONS.get(name, ""))
        if name in _MEMORY_TOOL_NAMES:
            base_desc += _MEMORY_TOOL_ORDER_HINT
        tool_registry.register(
            name=name,
            description=base_desc,
            category=ToolCategory.AGENT,
            implementation=method,
            version="1.0.0",
            input_model=AGENT_INPUT_MODELS.get(name),
            examples=AGENT_TOOL_EXAMPLES.get(name, []),
            hide_from_steps=name in hide_from_steps,
        )
        logger.debug(f"[agent_register] 已注册工具: {name}")


__all__ = ["_register_agent_tools"]
