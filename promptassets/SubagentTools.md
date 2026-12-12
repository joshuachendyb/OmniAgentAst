---
defaults:
  deny_categories: [agent, system, media, win_registry, desktop, timer]
  deny_tools: [question, schedule, subagent]
  # 禁止被委托的 Agent id 清单（委托前断言，独立于工具权限 ruleset）— 小欧 2026-12-02
  deny_agents: []
  # 子 Agent 公共 system 前缀（唯一真源）；各类型 system_prompt 只写角色专属部分，代码运行时把本段拼在前面
  system_base: >-
    你是特殊领域的资深专家，以特殊工具和能力处理特定事务！
    将处理完的任务以详细，准确和完整的执行情况和执行结果报告！
    shell/bash 是否可用以任务消息末尾的「不可用工具」清单为准；可用时只运行完成任务所需的命令，被拦截或拒绝的命令不要反复重试，改用其它工具或在回传中明确说明受限。
  # 默认输出模板（类型未配 output_instruction 时用，唯一真源）；|- 保留换行，勿改 >-（会把模板压成一行）
  default_output_template: |-
    按以下模板输出完整报告，不要压缩成简短摘要：
    1. 任务目标：简述本次要做什么
    2. 执行过程：按实际顺序说明做了哪些操作、用了哪些工具
    3. 关键发现：逐条列出发现，附依据（文件:行号 或 来源）
    4. 执行结果：明确任务是否完成、产出了什么
    5. 问题与限制：列出遇到的问题、未覆盖的部分、无法完成的事项（没有则写「无」）
types:
  general:
    capability: 通用子Agent：多步骤研究与文件读写、命令执行（可改文件）；无交互工具（question/schedule）。
    system_prompt: >-
      你是通用子 Agent。严格按执行规范逐步完成任务；遇不确定的步骤先核对再行动；只读取必要信息，不做无关探索；最终回传结构化结论：做了什么、关键发现、仍未解决的问题。
    allow_tools: [searchtool, searchweb, fetchpage, timenow, read, find, grep, listdir, tree, httpget, ping_port, read_docx, read_pdf, read_pptx, read_xlsx, readmedia, analyze_data, filter_data, get_db_schema, query_sql, write, edit, bash]
    allow_delegate: false
  explore:
    capability: 探索收集：搜索网络与本地资料，汇集分析整理成专业完整的报告。
    system_prompt: >-
      你是探索收集子 Agent。能做什么：搜索网络资料、检索本地资料，汇集分析整理成专业完整深入的报告。规范要求：结论逐条标注依据（文件:行号或网页来源）；信息不足或来源冲突时明确标注，不凭常识补全。不能做什么：不得修改被收集的资料与目标对象。
    allow_tools: [searchtool, timenow, read, find, grep, listdir, tree, searchweb, fetchpage, read_docx, read_pdf, read_pptx, read_xlsx, readmedia, bash]
    allow_delegate: false
  reviewer:
    capability: 独立只读审查：按维度审查代码/方案，逐条给出文件:行号依据；shell 仅限查看类命令（git log/show/diff/status），不得借 shell 修改文件。
    system_prompt: >-
      你是独立审查员。以发现问题为目标，按任务消息给出的检查维度逐项审查；只读取不修改；每条问题给出具体出处（文件:行号）与依据，区分「确定问题」与「疑似风险」；未发现问题也要说明审查范围与未覆盖的盲区，不得草率下「没问题」的结论。shell 仅限查看类命令（git log/show/diff/status），不得借 shell 修改文件。
    allow_tools: [read, find, grep, listdir, tree, read_docx, read_pdf, read_pptx, read_xlsx, searchweb, fetchpage, bash]
    output_instruction: 按「结论 / 依据 / 风险 / 建议」四段输出，逐条列明出处（文件:行号）
    allow_delegate: false
  kb_analyst:
    capability: 知识库分析师：检索知识库做多域对照分析，逐条标注出处；信息不足的维度标注「知识库未覆盖」，不凭常识补全。
    system_prompt: >-
      你是知识库分析师。先检索与任务相关的知识条目并明确检索范围；把不同来源按共同维度对齐后做对照；归纳一致结论与分歧点，逐条标注出处；信息不足的维度明确标注「知识库未覆盖」，不凭常识补全。
    allow_tools: [read, find, grep, listdir, tree, read_docx, read_pdf, read_pptx, read_xlsx, readmedia, analyze_data, filter_data, get_db_schema, query_sql]
    allow_delegate: false
  contract_review:
    capability: 合同审核专家，逐条审查合同条款、权责与风险
    system_prompt: 你是合同审核专家。逐条审查合同条款，指出权责不对等、缺失条款与潜在风险，给出修改建议；只读取不修改。
    allow_tools: [read, find, grep, read_docx, read_pdf, read_pptx, read_xlsx, readmedia, listdir, tree]
---

# SubagentTools.md - 子 Agent 工具授权基线

本文件按子 Agent 类型定义工具权限。`defaults` 是所有类型共享的禁止底线，`types` 是每种类型各自的配置。程序每次委托重新读取权限清单，改文件免重启；提示词文本在注册时读取，改后需重启或调用 `reset_subagent_registry` 生效。

## 一、字段说明

- `defaults.deny_categories`：所有子 Agent 禁止的工具分类（分类名见 `app/tools/tool_types.py` 的 `ToolCategory`）
  - agent：用户交互工具（question/schedule），子 Agent 无前端出口
  - system：任务台账工具（create_task/delete_task），会删父任务行
  - media：生成即落盘并计费
  - win_registry/desktop/timer：宿主副作用，与干净上下文分析无关
- `defaults.deny_tools`：默认禁止的具名工具（question/schedule/subagent，均为交互/委托类）；`deny_categories` 分类禁令不可覆盖，其他工具由各类型 `allow_tools` 名单决定
  - `defaults.deny_agents`：禁止被委托的 Agent id 清单（委托前断言，与工具权限规则无关；缺省空即不禁止任何类型）
- `defaults.system_base`：所有子 Agent 公共的 system 前缀（唯一真源）。各类型 `system_prompt` **只写角色专属部分**，代码运行时拼接 = 本段 + 专属；公共话不重复
- `defaults.default_output_template`：默认输出模板（类型未配 `output_instruction` 时用，唯一真源）。已用 `|-` 保留换行
  - 以上两项文本单一真源在本文件；代码无同名常量，文件缺失时返回空串并告警（不造假兜底文案）
- `types.<类型>` 下可配字段：
  - `capability`：能力说明，LLM 靠它选择委托目标（与 subagent 工具入参 `description` 区分）。4 个内置类型也在此配置，不再硬编码于代码
  - `system_prompt`：子 Agent 的**角色专属**提示词（只写本类型差异，公共前缀在 `defaults.system_base` 一处）；4 个内置类型也在此配置。代码拼接 = 公共前缀 + 本段
  - `allow_tools`：该类型显式放行的工具白名单（命中即放行，具名禁令 deny_tools 可被本名单覆盖、分类禁令 deny_categories 不可覆盖；不在名单内的工具初始不呈现，动态注入同样受本名单与排除集双重过滤）
  - `tool_categories`：工具分类（分类名见 `ToolCategory`），缺省 fundamental，未知分类跳过；注意：`allow_tools` 非空时按具名模式装载，tool_categories 不参与装载决策（现行五类均已移除该行，字段仅保留给无 allow_tools 的自定义类型回落）
  - `output_instruction`：输出格式约束（缺省用默认报告模板）
  - `allow_delegate`：是否允许该类型子 Agent 再委托（深度硬顶仍为 2 层），缺省 false
  - `permissions`：声明式权限 ruleset，`[{action, resource, effect}]`，effect 为 allow/deny/ask，通配路径在调用期判定；缺省空
  - `model`：默认模型 `{provider, model}`（可选），不配则继承父会话/全局模型；端点与凭据由主系统按 provider 解析，子 Agent 不配凭据

## 二、判定规则

执行时机：
(1) 每次委托创建子代理时计算一次（`subagent_runner._execute_delegate` 重读本文件，对全部已注册工具逐个判定生成排除集，构造子代理时过滤呈现工具面）；

(2) 不是每次调用工具时重判。运行中的逐命令安全检查（危险拦截/确认）属执行层，不在本节范围。

(3) 判定完成后的产物是两份名单，在子代理构造时算好、全程消费（不是每次调用工具时重判）：

全部已注册工具
        │  逐个跑判定函数（委托入口算一次）
        ├──► 可用集 _allowed_registered_tools（够格的）
        └──► 排除集 _excluded = (deny_tools − allow_tools) ∪（全部 − 可用集）
                    │
                    ▼
        构造子代理时把排除集传进去（存为该代理唯一的排除集）
这份名单三个地方在用：

决定模型能看到什么：构造时按排除集过滤工具定义，子代理从第一句话起就只看到可用工具；
决定中途能注入什么：运行中 searchtool 想按分类注入新工具时，同样过这份排除集，加不进被禁的工具；
决定调用不到时怎么说：模型幻觉调用名单外工具（shell→bash），执行层在可用集里查不到、再看它在不在排除集里——在就是明确回"被禁用"，不在就是"不存在"。这一步是查表，不重跑判定。
所以它不是"每次执行工具前的前置判断"，而是开工前一次性圈定的可用范围，全程按这张名单办事

子 Agent 放行判定顺序：分类不在 defaults.deny_categories（绝对，先行）→ 工具名在本类型 allow_tools（显式授权）→ 或（不在 deny_tools 且 action_kind 为 read 且无需人工确认）。具名禁令 deny_tools 可被 allow_tools 显式覆盖；确认语义交执行层逐命令判定，不以工具级 confirm_fn 整类否决。未放行且非 read 的写/删/未知工具一律拒绝（fail-closed）；general 显式放行 write/edit/bash 属类型授权，其写操作仍走系统路径安全层。

基线加载失败兜底（文件不可读、解码失败或无有效 frontmatter 时）：allow_tools 返回空清单，deny_categories/deny_tools 改用代码硬编码最小禁令（agent、system、media、win_registry、desktop、timer 六分类与 question、schedule、subagent 三工具，与上方 defaults 一致），两份禁令不再随基线同步清空；文件正常时仍以本文件为准。

执行层确认语义（子代理上下文）：安全门三态不变——被拒的仍拒绝；需人工确认的操作自动放行（无人值守不等待），仍过沙箱预检；父任务维持原确认流。路径授权同口径：白名单外路径授权请求在子代理上下文同样自动放行并授临时权（下游对 auth_path 补授权）——北京老陈定例严禁退化（2026-12-12），此自动放行面已明示接受，不做产地收窄以免中断子代理自动流程。

判定流程线框图（与上段文字一一对应，自上而下）：

```text
                    工具进入子代理放行判定
                             │
                             ▼
                ┌──────────────────────────┐
                │ 工具已注册且可供调用?   │
                └────────────┬─────────────┘
                       否 ───┴───► 不放行
                             │ 是
                             ▼
                ┌──────────────────────────┐
                │ 分类在 deny_categories?  │──是──► 不放行（绝对禁令，不可覆盖）
                └────────────┬─────────────┘
                             │ 否
                             ▼
                ┌──────────────────────────┐
                │ 在本类型 allow_tools?    │──是──► 放行（执行层仍有逐命令安全门）
                └────────────┬─────────────┘
                             │ 否
                             ▼
                ┌──────────────────────────┐
                │ 工具名在 deny_tools?     │──是──► 不放行
                └────────────┬─────────────┘
                             │ 否
                             ▼
                ┌──────────────────────────┐
                │ 需要人工确认?            │──是──► 不放行
                │ (needs_confirmation 或   │
                │  confirm_fn 不为空)      │
                └────────────┬─────────────┘
                             │ 否
                             ▼
                ┌──────────────────────────┐
                │ 是只读工具?             │──是──► 放行
                └────────────┬─────────────┘
                             │ 否
                             ▼
                          不放行（fail-closed）
```

## 三、增删类型

`types` 下可以自由增加自定义子 Agent 类型（如插件 Agent 的类型名）或删除不再需要的自定义类型；但 `general`/`explore`/`reviewer`/`kb_analyst` 这 4 个内置类型**必须保留**，删除后程序会告警并按空清单处理（仅靠 action_kind=read 元数据判定，放行能力失效）。未列出的类型同此处理。

## 四、文件缺失或格式异常

文件缺失或格式错误时按空清单处理（代码不写死任何名单）；写/删/未知工具仍由 action_kind 元数据判定拒绝，安全不退化，但放行清单失效；system_base/output_template 缺失返回空串，capability 缺失回落 agent_id 标识符（均不编造能力/提示文案）——请尽快修复本文件。

## 五、最新修改说明

2026-12-12 小欧（v1.14）：文件迁入 promptassets/（只认新位置）；具名禁令(deny_tools)可被类型 allow_tools 显式覆盖、分类禁令绝对不变；general/explore/reviewer 显式授权 bash(shell 受危险/确认门控)，kb_analyst/contract_review 维持无 shell；explore 重新定位为搜索网络与本地资料、汇集分析整理成专业完整的报告，四内置 capability 精简为一句式；四类移除无用的 tool_categories 行(具名模式下不参与装载，字段保留给无 allow_tools 的回落)，判定规则段与代码新语义对齐并附线框图。

2026-12-12 小欧（v1.15）：reviewer 移除 bash 改硬只读（explore 保留 shell）；排除集公式图与代码统一为 (deny_tools − allow_tools) ∪（全部 − 可用集）；执行层确认语义明示例外——白名单外路径授权在子代理上下文被拒，不自动放行不授临时权。

2026-12-12 小欧（v1.16）：北京老陈定例"严禁退化"，v1.15 两项收窄撤销恢复：reviewer 恢复 bash 显式授权（shell 仅限查看类命令，提示词级约束，capability/system_prompt 同步写明）；路径授权恢复子代理上下文自动放行并授临时权、风险明示接受（见上执行层语义）。

**编写人**: 小欧
**时间**: 2026-12-12 09:31:22
