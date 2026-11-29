---
defaults:
  deny_categories: [agent, system, media, win_registry, desktop, timer]
  deny_tools: [bash, question, schedule, subagent]
types:
  general:
    allow_tools: [searchtool, searchweb, fetchpage, timenow, read, find, grep, listdir, tree, httpget, ping_port, read_docx, read_pdf, read_pptx, read_xlsx, readmedia, analyze_data, filter_data, get_db_schema, query_sql]
  researcher:
    allow_tools: [searchtool, searchweb, fetchpage, timenow, read, find, grep]
  reviewer:
    allow_tools: [read, find, grep, listdir, tree, read_docx, read_pdf, read_pptx, read_xlsx]
  kb_analyst:
    allow_tools: [read, find, grep, analyze_data, filter_data, get_db_schema, query_sql]
  contract_review:
    description: 合同审核专家，逐条审查合同条款、权责与风险
    system_prompt: 你是合同审核专家。逐条审查合同条款，指出权责不对等、缺失条款与潜在风险，给出修改建议；只读取不修改。
    allow_tools: [read, find, grep, read_docx, read_pdf, read_pptx, read_xlsx, readmedia, listdir, tree]
---

# SubagentTools.md - 子 Agent 工具授权基线

本文件按子 Agent 类型定义工具权限。`defaults` 是所有类型共享的禁止底线，`types` 是每种类型各自的只读工具放行清单。程序每次委托重新读取，改文件免重启、免改代码。

字段说明：

- `defaults.deny_categories`：所有子 Agent 禁止的工具分类（分类名见 `app/tools/tool_types.py` 的 `ToolCategory`）
  - agent：用户交互工具（question/schedule），子 Agent 无前端出口
  - system：任务台账工具（create_task/delete_task），会删父任务行
  - media：生成即落盘并计费
  - win_registry/desktop/timer：宿主副作用，与干净上下文分析无关
- `defaults.deny_tools`：所有子 Agent 禁止的具名工具（bash/question/schedule/subagent）
- `types.<类型>` 下可配字段（除 allow_tools 外均可选，缺省走内置默认）：
  - `allow_tools`：该类型显式放行的只读工具白名单（补充 read 元数据判定；不在此清单且非 read 类的工具一律拒绝）
  - `description`：路由说明，LLM 靠它选择委托目标（缺省自动生成占位文案，建议配真实说明）
  - `system_prompt`：子 Agent 角色提示词（缺省用公共前缀，建议配专属角色）
  - `timeout_s`：墙钟超时秒，5~1800（缺省 300）
  - `output_instruction`：输出格式约束（缺省用默认报告模板）

判定规则：子 Agent 只放行同时满足以下条件的工具——分类不在 defaults.deny_categories、工具名不在 defaults.deny_tools、工具名在该类型的 allow_tools 或 action_kind 为 read、无需人工确认（needs_confirmation=false 且 confirm_fn 为空）。写/删/未知工具一律拒绝（fail-closed）。

增删类型：`types` 下可以自由增加自定义子 Agent 类型（如插件 Agent 的类型名）或删除不再需要的自定义类型；但 `general`/`researcher`/`reviewer`/`kb_analyst` 这 4 个内置类型**必须保留**，删除后程序会告警并按空清单处理（仅靠 action_kind=read 元数据判定，放行能力失效）。未列出的类型同此处理。

文件缺失或格式错误时按空清单处理（代码不写死任何名单）；写/删/未知工具仍由 action_kind 元数据判定拒绝，安全不退化，但放行清单失效——请尽快修复本文件。

---

**编写人**: 小欧
**时间**: 2026-11-29 09:53:10
