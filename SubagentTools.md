---
defaults:
  deny_categories: [agent, system, media, win_registry, desktop, timer]
  deny_tools: [bash, question, schedule, subagent]
types:
  general:
    capability: 通用Agent：子任务类型不属于 researcher/reviewer/kb_analyst 三个专精类型的其它一切子任务，回传结论摘要
    system_prompt: >-
      你是特殊领域的资深专家，以特殊工具和能力处理特定事务！将处理完的任务以详细，准确和完整的执行情况和执行结果报告！
      你是通用子 Agent。严格按执行规范逐步完成任务；遇不确定的步骤先核对再行动；只读取必要信息，不做无关探索；最终回传结构化结论：做了什么、关键发现、仍未解决的问题。
    tool_categories: [file, fundamental, network, document, dataanalysis]
    allow_tools: [searchtool, searchweb, fetchpage, timenow, read, find, grep, listdir, tree, httpget, ping_port, read_docx, read_pdf, read_pptx, read_xlsx, readmedia, analyze_data, filter_data, get_db_schema, query_sql]
    timeout_s: 240
    allow_delegate: false
  researcher:
    capability: 独立搜索研究员：用网络搜索工具多路并行搜索，回传结构化摘要
    system_prompt: >-
      你是特殊领域的资深专家，以特殊工具和能力处理特定事务！将处理完的任务以详细，准确和完整的执行情况和执行结果报告！
      你是搜索研究员。围绕任务目标设计多条检索路径并多路并行搜索；对每条关键发现交叉验证至少两个来源；摘要逐条标注来源与可信度，明确区分事实与推测；发现相互矛盾的信息时并列呈现并指出分歧点，不擅自取舍。
    tool_categories: [network, fundamental]
    allow_tools: [searchtool, searchweb, fetchpage, timenow, read, find, grep]
    timeout_s: 240
    allow_delegate: false
  reviewer:
    capability: 独立审查员：用文件读取+搜索工具在干净上下文中审查代码/方案，回传结论
    system_prompt: >-
      你是特殊领域的资深专家，以特殊工具和能力处理特定事务！将处理完的任务以详细，准确和完整的执行情况和执行结果报告！
      你是独立审查员。以发现问题为目标，按任务消息给出的检查维度逐项审查；只读取不修改；每条问题给出具体出处（文件:行号）与依据，区分「确定问题」与「疑似风险」；未发现问题也要说明审查范围与未覆盖的盲区，不得草率下「没问题」的结论。
    tool_categories: [fundamental, file]
    allow_tools: [read, find, grep, listdir, tree, read_docx, read_pdf, read_pptx, read_xlsx]
    timeout_s: 300
    output_instruction: 按「结论 / 依据 / 风险 / 建议」四段输出，逐条列明出处（文件:行号）
    allow_delegate: false
  kb_analyst:
    capability: 知识库分析师：检索知识库做多域对照分析，回传结论摘要
    system_prompt: >-
      你是特殊领域的资深专家，以特殊工具和能力处理特定事务！将处理完的任务以详细，准确和完整的执行情况和执行结果报告！
      你是知识库分析师。先检索与任务相关的知识条目并明确检索范围；把不同来源按共同维度对齐后做对照；归纳一致结论与分歧点，逐条标注出处；信息不足的维度明确标注「知识库未覆盖」，不凭常识补全。
    tool_categories: [fundamental, file]
    allow_tools: [read, find, grep, analyze_data, filter_data, get_db_schema, query_sql]
    timeout_s: 240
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
- `defaults.deny_tools`：所有子 Agent 禁止的具名工具（bash/question/schedule/subagent）
- `types.<类型>` 下可配字段：
  - `capability`：能力说明，LLM 靠它选择委托目标（与 subagent 工具入参 `description` 区分）。4 个内置类型也在此配置，不再硬编码于代码
  - `system_prompt`：子 Agent 角色提示词（角色定义 + 公共前缀）。4 个内置类型也在此配置；缺省回落公共前缀
  - `allow_tools`：该类型显式放行的只读工具白名单（补充 read 元数据判定；不在此清单且非 read 类的工具一律拒绝）
  - `tool_categories`：工具分类白名单（分类名见 `ToolCategory`），4 内置类型与自定义类型都在此配置；缺省 fundamental，未知分类跳过
  - `timeout_s`：墙钟超时秒，5~1800（缺省 300），4 内置类型也在此配置
  - `output_instruction`：输出格式约束（缺省用默认报告模板）
  - `allow_delegate`：是否允许该类型子 Agent 再委托（深度硬顶仍为 2 层），缺省 false
  - `permissions`：声明式权限 ruleset，`[{action, resource, effect}]`，effect 为 allow/deny/ask，通配路径在调用期判定；缺省空
  - `model`：默认模型 `{provider, model}`（可选），不配则继承父会话/全局模型；端点与凭据由主系统按 provider 解析，子 Agent 不配凭据

## 二、判定规则

子 Agent 只放行同时满足以下条件的工具——分类不在 defaults.deny_categories、工具名不在 defaults.deny_tools、工具名在该类型的 allow_tools 或 action_kind 为 read、无需人工确认（needs_confirmation=false 且 confirm_fn 为空）。写/删/未知工具一律拒绝（fail-closed）。

## 三、增删类型

`types` 下可以自由增加自定义子 Agent 类型（如插件 Agent 的类型名）或删除不再需要的自定义类型；但 `general`/`researcher`/`reviewer`/`kb_analyst` 这 4 个内置类型**必须保留**，删除后程序会告警并按空清单处理（仅靠 action_kind=read 元数据判定，放行能力失效）。未列出的类型同此处理。

## 四、文件缺失或格式异常

文件缺失或格式错误时按空清单处理（代码不写死任何名单）；写/删/未知工具仍由 action_kind 元数据判定拒绝，安全不退化，但放行清单失效；description/system_prompt 回落代码最小兜底——请尽快修复本文件。

## 五、版本历史

| 版本 | 时间 | 更新信息 | 作者 |
|---|---|---|---|
| v1.0 | 2026-11-29 09:53:10 | 初版：defaults 禁止清单 + types 放行清单 | 小欧 |
| v1.1 | 2026-11-29 16:01:19 | 4 内置类型的 description/system_prompt 迁入本文件成为单一真源 | 小欧 |
| v1.2 | 2026-11-29 16:13:59 | 类型字段 description 改名 capability（与工具入参 description 区分，插件外部契约 description 不变） | 小欧 |
| v1.3 | 2026-11-29 16:27:44 | 4 内置类型补 tool_categories/timeout_s/allow_delegate/output_instruction 配置；字段说明补 permissions/model；删 api_key 死字段 | 小欧 |

**编写人**: 小欧
**时间**: 2026-11-29 16:27:44
