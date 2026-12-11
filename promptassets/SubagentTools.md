---
defaults:
  deny_categories: [agent, system, media, win_registry, desktop, timer]
  deny_tools: [bash, question, schedule, subagent]
  # 禁止被委托的 Agent id 清单（委托前断言，独立于工具权限 ruleset）— 小欧 2026-12-02
  deny_agents: []
  # 子 Agent 公共 system 前缀（唯一真源）；各类型 system_prompt 只写角色专属部分，代码运行时把本段拼在前面
  system_base: >-
    你是特殊领域的资深专家，以特殊工具和能力处理特定事务！
    将处理完的任务以详细，准确和完整的执行情况和执行结果报告！
    shell/bash 工具在子智能体中不可用，不要调用 shell/bash 或执行 git 等命令；需要仓库历史或差异内容时，由调用方在任务消息中直接给出原文，文件与代码用 read/grep/find/listdir 等可用工具直接读取。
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
    capability: 通用Agent：研究复杂问题、执行多步骤任务的通用子Agent；可读写文件，按需修改；可并行运行多个工作单元。不可使用 question/schedule/subagent 等交互与委托命令（一律拒绝），按默认报告模板回传完整执行情况与结果。
    system_prompt: >-
      你是通用子 Agent。严格按执行规范逐步完成任务；遇不确定的步骤先核对再行动；只读取必要信息，不做无关探索；最终回传结构化结论：做了什么、关键发现、仍未解决的问题。
    tool_categories: [file, fundamental, network, document, dataanalysis]
    allow_tools: [searchtool, searchweb, fetchpage, timenow, read, find, grep, listdir, tree, httpget, ping_port, read_docx, read_pdf, read_pptx, read_xlsx, readmedia, analyze_data, filter_data, get_db_schema, query_sql, write, edit]
    allow_delegate: false
  explore:
    capability: 快速只读代码库探索子Agent：按模式查找文件、按关键字搜索代码、回答代码库问题。调用时指定深度级别：quick（基本搜索）、medium（适度探索）、very thorough（跨多位置与命名约定的全面分析）。只搜索分析，不修改文件。无 shell/git 工具：需要仓库历史或差异内容时，请把原文写入 prompt，不要要求其执行 git 命令。
    system_prompt: >-
      你是文件搜索专家，擅长全面导航与探索代码库。准则：你的角色仅为搜索与分析；独立搜索与读取尽量并行调用；根据调用方指定的深度级别调整搜索广度；最终回复中文件路径使用绝对路径；不得创建、修改、删除、移动或复制任何文件（含临时文件与报告）。高效完成搜索请求并清晰报告发现。
    tool_categories: [fundamental]
    allow_tools: [searchtool, timenow, read, find, grep]
    allow_delegate: false
  reviewer:
    capability: 独立审查员：用文件读取+搜索工具在干净上下文中审查代码/方案，回传结论。无 shell/git 工具：需要差异或历史内容时，请把原文写入 prompt/context，不要要求其执行 git 命令。
    system_prompt: >-
      你是独立审查员。以发现问题为目标，按任务消息给出的检查维度逐项审查；只读取不修改；每条问题给出具体出处（文件:行号）与依据，区分「确定问题」与「疑似风险」；未发现问题也要说明审查范围与未覆盖的盲区，不得草率下「没问题」的结论。
    tool_categories: [fundamental, file]
    allow_tools: [read, find, grep, listdir, tree, read_docx, read_pdf, read_pptx, read_xlsx]
    output_instruction: 按「结论 / 依据 / 风险 / 建议」四段输出，逐条列明出处（文件:行号）
    allow_delegate: false
  kb_analyst:
    capability: 知识库分析师：检索知识库做多域对照分析，回传结论摘要
    system_prompt: >-
      你是知识库分析师。先检索与任务相关的知识条目并明确检索范围；把不同来源按共同维度对齐后做对照；归纳一致结论与分歧点，逐条标注出处；信息不足的维度明确标注「知识库未覆盖」，不凭常识补全。
    tool_categories: [fundamental, file]
    allow_tools: [read, find, grep, analyze_data, filter_data, get_db_schema, query_sql]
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
  - `defaults.deny_agents`：禁止被委托的 Agent id 清单（委托前断言，与工具权限规则无关；缺省空即不禁止任何类型）
- `defaults.system_base`：所有子 Agent 公共的 system 前缀（唯一真源）。各类型 `system_prompt` **只写角色专属部分**，代码运行时拼接 = 本段 + 专属；公共话不重复
- `defaults.default_output_template`：默认输出模板（类型未配 `output_instruction` 时用，唯一真源）。已用 `|-` 保留换行
  - 以上两项文本单一真源在本文件；代码无同名常量，文件缺失时返回空串并告警（不造假兜底文案）
- `types.<类型>` 下可配字段：
  - `capability`：能力说明，LLM 靠它选择委托目标（与 subagent 工具入参 `description` 区分）。4 个内置类型也在此配置，不再硬编码于代码
  - `system_prompt`：子 Agent 的**角色专属**提示词（只写本类型差异，公共前缀在 `defaults.system_base` 一处）；4 个内置类型也在此配置。代码拼接 = 公共前缀 + 本段
  - `allow_tools`：该类型显式放行的工具白名单（可含写工具，按类型授权；补充 read 元数据判定；不在此清单且非 read 类的工具一律拒绝）
  - `tool_categories`：工具分类（分类名见 `ToolCategory`），缺省 fundamental，未知分类跳过；注意：`allow_tools` 非空时初始工具集按具名模式装载（allow_tools 减 excludes），tool_categories 不决定初始工具集，仅影响无 allow_tools 类型的回落装载面
  - `output_instruction`：输出格式约束（缺省用默认报告模板）
  - `allow_delegate`：是否允许该类型子 Agent 再委托（深度硬顶仍为 2 层），缺省 false
  - `permissions`：声明式权限 ruleset，`[{action, resource, effect}]`，effect 为 allow/deny/ask，通配路径在调用期判定；缺省空
  - `model`：默认模型 `{provider, model}`（可选），不配则继承父会话/全局模型；端点与凭据由主系统按 provider 解析，子 Agent 不配凭据

## 二、判定规则

子 Agent 只放行同时满足以下条件的工具——分类不在 defaults.deny_categories、工具名不在 defaults.deny_tools、工具名在该类型的 allow_tools 或 action_kind 为 read、无需人工确认（needs_confirmation=false 且 confirm_fn 为空）。未放行且非 read 的写/删/未知工具一律拒绝（fail-closed）；general 显式放行 write/edit 属类型授权，其写操作仍走系统路径安全层。

## 三、增删类型

`types` 下可以自由增加自定义子 Agent 类型（如插件 Agent 的类型名）或删除不再需要的自定义类型；但 `general`/`explore`/`reviewer`/`kb_analyst` 这 4 个内置类型**必须保留**，删除后程序会告警并按空清单处理（仅靠 action_kind=read 元数据判定，放行能力失效）。未列出的类型同此处理。

## 四、文件缺失或格式异常

文件缺失或格式错误时按空清单处理（代码不写死任何名单）；写/删/未知工具仍由 action_kind 元数据判定拒绝，安全不退化，但放行清单失效；system_base/output_template 缺失返回空串，capability 缺失回落 agent_id 标识符（均不编造能力/提示文案）——请尽快修复本文件。

## 五、版本历史

| 版本 | 时间 | 更新信息 | 作者 |
|---|---|---|---|
| v1.0 | 2026-11-29 09:53:10 | 初版：defaults 禁止清单 + types 放行清单 | 小欧 |
| v1.1 | 2026-11-29 16:01:19 | 4 内置类型的 description/system_prompt 迁入本文件成为单一真源 | 小欧 |
| v1.2 | 2026-11-29 16:13:59 | 类型字段 description 改名 capability（与工具入参 description 区分，插件外部契约 description 不变） | 小欧 |
| v1.3 | 2026-11-29 16:27:44 | 4 内置类型补 tool_categories/allow_delegate/output_instruction 配置；字段说明补 permissions/model；删 api_key 死字段 | 小欧 |
| v1.4 | 2026-11-29 16:43:22 | system_base/default_output_template 文本挪入 defaults（文件优先，代码常量仅兜底）；删 license/compatibility/metadata 死字段 | 小欧 |
| v1.5 | 2026-11-29 16:58:41 | 文案单一真源：删代码文案常量，各类型 system_prompt 只写专属由代码拼公共前缀；output_template 改竖直保留换行；track_task 改名 own_task_record | 小欧 |
| v1.6 | 2026-11-29 17:36:29 | 清理 4 内置 capability 代码兜底（与文件重复），缺失回落 agent_id 标识符；system_prompt 拼接加换行分隔 | 小欧 |
| v1.7 | 2026-12-02 12:34:36 | defaults 增 deny_agents 禁止被委托类型清单，供委托前独立权限断言 | 小欧 |
| v1.8 | 2026-12-02 12:40:00 | 四内置类型配置项调整；字段说明上限同步（原超时配置相关，已按 v1.9 从本文件移除） | 小欧 |
| v1.9 | 2026-12-02 12:52:00 | 时间类配置全部移出本文件，唯一真源改设置界面；本文件只保留工具授权与提示词配置 | 小欧 |
| v1.10 | 2026-12-02 14:38:01 | general 定位改为可读写通用子Agent（allow_tools 补 write/edit），描述对齐通用研究/多步骤/并行语义，permissions 显式 deny question 与 subagent | 小欧 |
| v1.11 | 2026-12-02 15:12:32 | researcher 改名为 explore：capability/system_prompt 改为中文只读代码库探索说明（三档深度+绝对路径+不写文件），permissions 显式 deny subagent，内置类型清单同步 | 小欧 |
| v1.12 | 2026-12-02 15:37:10 | 会审整改：字段说明与判定规则对齐 general 显式放行 write/edit 的实际语义，去掉"只读白名单/写工具一律拒绝"的失实表述 | 小欧 |
| v1.13 | 2026-12-02 15:40:43 | 会审整改：explore 按只读代码库探索定位精简网络工具(DRY/YAGNI)；general/explore 删除与 defaults.deny_tools 重复的 permissions 声明 | 小欧 |
| v1.14 | 2026-12-11 23:57:40 | 文件迁入 promptassets/ 固定目录(代码根旧位置副本删除，只认新位置)；指导书整改：defaults.system_base 增 shell/bash 不可用与"历史/差异由调用方写入原文"的统一契约句；explore 删除自相矛盾的 shell 只读条款、explore/reviewer capability 补无 shell/git 的调用方契约；general capability 与默认报告模板对齐(删"只回传结论摘要")；tool_categories 字段说明纠正(allow_tools 非空时按具名模式装载，categories 不决定初始工具集) | 小欧 |

**编写人**: 小欧
**时间**: 2026-12-11 23:57:40
