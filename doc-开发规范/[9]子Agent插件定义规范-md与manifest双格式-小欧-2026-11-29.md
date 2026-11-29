# [9] 子 Agent 插件定义规范（md + manifest 双格式）

**创建时间**: 2026-11-29 08:07:02
**创建人**: 小欧
**更新时间**: 2026-11-29 10:06:35
**更新人**: 小欧
**适用范围**: 数据目录下 `plugins/` 里的每个插件子目录
**对齐标准**: Agent Skills（agentskills.io）/ OpenCode agent / Claude Code subagent 的 md+YAML frontmatter 格式

---

## 版本历史

| 版本 | 时间 | 签名 | 修改简介 |
|---|---|---|---|
| V1.13 | 2026-11-29 10:06:35 | 小欧 | 10轮会审整改：文档编号 [2]→[9]（[2] 已被占用）；types 自定义类型补注册进注册表（加一行即真可用）；schema 描述改动态，去掉静态4类型列表 |
| V1.12 | 2026-11-29 09:56:06 | 小欧 | 只读边界按子 Agent 类型拆分：defaults(共享禁止)+types(每类 allow_tools)；4 个内置类型必须保留（BUILTIN_AGENT_IDS 校验）；可增删自定义类型 |
| V1.11 | 2026-11-29 09:51:23 | 小欧 | SubagentTools.md 改 YAML frontmatter（稳定解析）；清除代码内全部硬编码名单（DELEGATE_DENY_*/ALLOW_TOOLS），唯一来源为文件；文件缺失按空清单 fail-closed |
| V1.10 | 2026-11-29 09:41:37 | 小欧 | 只读边界配置化：新增项目根目录 SubagentTools.md + subagent_baseline.py 解析；runner/config 改读文件，硬编码常量降为回落默认；7.2 章节说明 |
| V1.9 | 2026-11-29 09:15:09 | 小欧 | 新增第七章「子 Agent 工具授权机制（整体）」：四层总览/每层详解/关系图/关键原则；订正对照表 name 约束 ≤32→≤64 |
| V1.8 | 2026-11-29 09:14:23 | 小欧 | 补全 ruleset：写在哪、md+json 两种示例、不能突破只读边界、与既有授权体系四层叠加关系 |
| V1.7 | 2026-11-29 08:49:55 | 小欧 | 完整实现声明式 ruleset：新增 permission_rules 模块（通配+findLast+deny优先三态）、ContextVar 注入、调用期工具执行前判定；通配路径规则生效，去掉"未实现"边界 |
| V1.6 | 2026-11-29 08:44:27 | 小欧 | 对齐 Agent Skills frontmatter：加 license/compatibility/metadata/allowed-tools/permissions；name≤64、description≤1024；声明式 ruleset（工具名级 deny/allow，通配未实现）；未知字段 warning |
| V1.5 | 2026-11-29 08:34:57 | 小欧 | 10轮会审整改：资源清单改绝对路径（子 Agent 读得到）、两种格式统一注入、加异常容错不阻塞加载 |
| V1.4 | 2026-11-29 08:30:37 | 小欧 | 支持 scripts/references/assets 可选目录：文件清单进 system prompt 渐进披露，按需读取；对照表订正"暂不支持" |
| V1.3 | 2026-11-29 08:26:10 | 小欧 | 全文重写：一个插件目录内两种格式写在一起（二选一），加载优先级与示例对齐，去掉拆分目录的错误表述 |
| V1.2 | 2026-11-29 08:22:45 | 小欧 | 全文一致性重写：统一 agent_id 约束表述、目录示例文件名加注任意、补 json 非法不回退 md 的加载规则、加载链路补双格式两路、name 示例统一连字符、适用范围表述统一 |
| V1.1 | 2026-11-29 08:18:50 | 小欧 | 订正：md 文件为"目录下第一个合法 .md"（文件名不限）；对照表"渐进披露"改"列表发现"（我们非严格渐进披露） |
| V1.0 | 2026-11-29 08:07:02 | 小欧 | 初版：定义 manifest.json 与 md+frontmatter 两种插件格式、字段契约、目录约定、与业界标准对照 |

---

## 一、为什么有这份规范

子 Agent 插件原来只支持自研的 `manifest.json`。业界主流（Agent Skills / OpenCode / Claude Code / Cursor）用 **Markdown + YAML frontmatter**：提示词写在正文，字段声明在 frontmatter，人写友好、跨工具复用。本规范定为**两种格式并存**：保留 `manifest.json`（原格式），新增 md+frontmatter（对齐业界）。

## 二、目录约定

插件根目录由数据目录唯一解析点派生：`{data_dir}/plugins/`（`OMNI_DATA_DIR` 生效），与 db/assets/recycle_bin 同根。

**一个插件 = 一个子目录，目录名就是 agent_id**。两种格式写在这个目录里，任选一种定义：

```
plugins/
└── my-agent/                 # 目录名 = agent_id
    ├── manifest.json         # 格式 A：json 定义
    └── agent.md              # 格式 B：md+YAML frontmatter 定义（文件名任意）
```

上面同时列出两个文件，是为了说明这个目录**支持两种写法**；实际使用时**只放其中一种**即可。如果两个都放，加载器读 `manifest.json`，忽略 md。

插件目录还可以带三个可选的附属目录（对齐 Agent Skills 标准）：

```
plugins/
└── my-agent/
    ├── agent.md              # 定义文件（格式 A 或 B 二选一）
    ├── scripts/              # 可选：脚本文件
    ├── references/           # 可选：按需读取的参考文档
    └── assets/               # 可选：模板/资源文件
```

两种格式（manifest.json 与 md）都支持这三个目录。加载时把这三个目录里的**文件清单**写进子 Agent 的 system prompt（渐进披露：不读内容），清单用**绝对路径**（子 Agent 的工作目录不是插件目录，相对路径读不到），子 Agent 需要时用自己的只读工具读取。注意子 Agent 是只读的，`scripts/` 里的脚本只能作为参考，不能执行。

**agent_id 约束**：小写字母开头，后面是小写字母、数字、连字符、下划线，总长不超过 32 字符（`[a-z][a-z0-9_-]{0,31}`）。

**加载规则**：
1. 有 `manifest.json` → 读 json；json 不合法就记 warning 跳过，不回退去读 md
2. 没有 `manifest.json` → 取目录里第一个合法的 `.md`（文件名不限）；md 不合法也记 warning 跳过
3. md 的 frontmatter 里如果写了 `name`，和目录名不一致时记 warning，**以目录名为准**

## 三、格式 A：manifest.json

字段契约（`SubagentConfig` 构造时校验）：

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `name` | str | 是 | agent_id，约束见第二章，与目录名一致 |
| `description` | str | 是 | 路由说明，LLM 靠它选委托目标 |
| `system_prompt` | str | 否 | 子 Agent 的 system 提示词 |
| `tool_categories` | list[str] | 否 | 工具分类白名单，默认 `fundamental` |
| `tool_names` | list[str] | 否 | 具名工具白名单 |
| `output_instruction` | str | 否 | 输出格式约束 |
| `model` | dict 或 str | 否 | `{provider, model}` 或字符串（需顶层 provider）；不传就继承父模型 |
| `timeout_s` | float | 否 | 墙钟超时秒，默认 300（子 Agent 不设步数上限，靠超时兜底） |

示例：

```json
{
  "name": "my-agent",
  "description": "资深代码审查员",
  "system_prompt": "你是代码审查专家，只读取不修改，逐条列问题与出处。",
  "tool_categories": ["fundamental", "file"]
}
```

## 四、格式 B：md + YAML frontmatter

文件：插件目录里第一个合法的 `.md`（文件名不限）。首行 `---`，到下一个 `---` 之间是 YAML frontmatter，其余是 Markdown 正文。

**frontmatter 字段**（映射到格式 A 的同名字段，`name` 以目录名为准）：

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `description` | str | 是 | 非空、≤1024 字符 |
| `tool_categories` | list | 否 | 同格式 A |
| `tool_names` | list | 否 | 同格式 A |
| `allowed-tools` / `allowed_tools` | str 或 list | 否 | Agent Skills 规范字段，空格分隔的工具名，并入 `tool_names` |
| `output_instruction` | str | 否 | 同格式 A |
| `model` | str 或 dict | 否 | 同格式 A |
| `timeout_s` | float | 否 | 同格式 A |
| `license` | str | 否 | Agent Skills 元信息，存而不用 |
| `compatibility` | str | 否 | Agent Skills 元信息，存而不用 |
| `metadata` | dict[str,str] | 否 | Agent Skills 元信息，存而不用 |
| `permissions` | list[dict] | 否 | 声明式权限 ruleset，见下 |

**name 约束**：frontmatter 里可写 `name`，但以目录名为准；不一致时记 warning。约束为小写字母开头 + 小写/数字/连字符/下划线，≤64 字符。

**声明式权限 ruleset**（`permissions`）：每条 `{action, resource, effect}`，effect 为 `allow`/`deny`/`ask`，语义对齐 OpenCode `permission.ts`：
- **通配匹配**：`*` 匹配任意串、`?` 匹配单字符，`\` 归一为 `/`，全串匹配（`app/tools/permission_rules.py`）
- **判定优先级**：`deny` 绝对优先（任一资源命中即拒绝）> `ask` > `allow`；多条规则后匹配优先（findLast）；无命中默认 `ask`；无 ruleset 默认 `allow`
- **两层生效**：① 构造期——`resource` 为工具名的 `deny` 并入工具排除清单、`allow` 并入白名单；② 调用期——子 Agent 每次工具执行前按 `action=工具名`、`resource=参数中的 path/dest/command/url/query/pattern` 判定，`deny`/`ask` 直接拒绝（子 Agent 无交互出口，ask 按 deny 处理）
- 未识别的字段会记 warning，不静默忽略

**写在哪里**：写在插件子目录的定义文件里，和 `description` 等字段同级——格式 B 写在 `agent.md` 的 YAML frontmatter，格式 A 写在 `manifest.json` 的 `permissions` 键。内置 4 个 Agent（general/researcher/reviewer/kb_analyst）在代码里注册，不配 permissions，走既有只读边界。

**格式 B 示例**（md frontmatter）：

```markdown
---
description: 只读审查员
permissions:
  - action: read
    resource: "*.env"
    effect: deny
  - action: read
    resource: "*"
    effect: allow
  - action: bash
    resource: "*"
    effect: deny
---

你是审查员，只读取不修改；注意不要读取 .env 文件。
```

**格式 A 示例**（manifest.json）：

```json
{
  "name": "reviewer",
  "description": "只读审查员",
  "permissions": [
    {"action": "read", "resource": "*.env", "effect": "deny"},
    {"action": "read", "resource": "*", "effect": "allow"},
    {"action": "bash", "resource": "*", "effect": "deny"}
  ]
}
```

**不能突破只读硬边界**：ruleset 只能收紧、不能放宽。即使写 `{"action":"write","resource":"*","effect":"allow"}`，写类工具仍被 `DELEGATE_DENY_TOOLS` 拒绝（该文件在 `app/tools/agent/subagent_config.py`），插件无法用 ruleset 获得写/删/执行命令的能力。

**与既有授权体系的关系**（四层叠加，互不替换）：
1. 全局禁用名单（`config.yaml` 的 `tuning.agent.disabled_tools`）—— 所有 Agent，构造阶段拒
2. 子 Agent 工具集裁剪（`DELEGATE_DENY_*` + `tool_names`）—— 仅子 Agent，决定工具可不可见
3. ruleset 构造期层（工具名级 deny/allow）—— 并入第 2 层的裁剪清单
4. ruleset 调用期层（通配路径规则）—— 决定可见工具这次调用可不可用

第 2 层是粗粒度可见性，第 4 层是细粒度调用判定，二者互补；ruleset 是叠加在最内层的补充，不是替换既有机制。

**Markdown 正文就是 system_prompt**：长提示词直接写在正文，不用在 JSON 里转义换行。frontmatter 里如果也写了 `system_prompt`，以正文为准。

示例：

```markdown
---
description: 资深代码审查员
tool_categories: [fundamental, file]
timeout_s: 300
---

你是代码审查专家。
只读取不修改，按「结论/依据/风险/建议」输出，逐条列出文件:行号。
```

## 五、与业界标准对照

| 维度 | Agent Skills（agentskills.io） | OpenCode / Claude Code | 我们 |
|---|---|---|---|
| 文件格式 | md + YAML frontmatter | md + YAML frontmatter | md+frontmatter（格式 B）/ json（格式 A） |
| 提示词位置 | md 正文 | md 正文 | md 正文（格式 B）/ system_prompt 字段（格式 A） |
| name 约束 | 小写/数字/连字符，≤64 | 小写/连字符 | 小写字母开头 + 小写/数字/连字符/下划线，≤64 |
| description | 必需，≤1024 | 必需 | 必需 |
| 列表发现 | 有（description 先加载） | 有（动态拼 description） | 有（注册表动态拼 tool description，非严格渐进披露） |
| scripts/references/assets | 支持 | 部分支持 | 支持（两种格式）：绝对路径清单进 system prompt，按需读取；scripts 只参考不执行（子 Agent 只读） |

我们采用业界的文件格式（md+frontmatter），保留 subagent 自己的字段语义（工具分类、步数、超时），不照搬 skill 的 scripts/references 结构。

## 六、加载链路

两种格式汇入同一条路：

```
plugin_loader.load_plugins() 扫描 plugins/ 下每个插件目录
        │
        ├─ 有 manifest.json → SubagentRegistry.load_from_manifest()
        └─ 没有 → 第一个合法 .md → SubagentRegistry.load_from_markdown()
        │
        ▼
_config_from_data() 统一构造 SubagentConfig
        │
        ▼
注册表持有 config
        │
        ▼
agent_register 注册 subagent 时把可用 agent 列表拼进工具描述
        │
        ▼
LLM 看到可用子 Agent 列表（含插件新增的）
```

单个插件定义不合法只记 warning 并跳过，不阻塞启动；`plugins/` 目录不存在时静默跳过。

## 七、子 Agent 工具授权机制（整体）

子 Agent 能用哪些工具、某次调用能不能执行，由**四层授权机制**共同决定。四层从外到内依次生效，层层叠加、互不替换。

### 7.1 四层总览

| 层 | 名称 | 判定点 | 作用域 | 配置位置 | 命中后果 |
|---|---|---|---|---|---|
| 1 | 全局禁用名单 | LLM 请求解析成 action 时（`handle_action`） | 所有 Agent | `config.yaml` 的 `tuning.agent.disabled_tools` | 工具被定性「已禁用」，不进执行 |
| 2 | 子 Agent 工具集裁剪 | UniversalAgent 构造时（`ToolLoader.init_tools`） | 仅子 Agent | 项目根目录 `SubagentTools.md`（禁止分类/工具清单）+ config 的 `tool_categories`/`tool_names` | 工具不进 `_tools_dict`，LLM 看不到 |
| 3 | ruleset 构造期层 | runner 构造子 Agent 时 | 仅配置了 permissions 的插件 Agent | 插件定义文件的 `permissions` 中「resource 为工具名」的规则 | deny 并入第 2 层排除清单，allow 并入白名单 |
| 4 | ruleset 调用期层 | 每次工具执行前（`tool_executor.execute_tool`） | 仅配置了 permissions 的插件 Agent | 插件定义文件的 `permissions` 中「通配路径」规则 | deny/ask 直接拒绝该次调用 |

### 7.2 只读边界文件 SubagentTools.md

第 2 层的清单**不在代码里写死**——代码内 `DELEGATE_DENY_CATEGORIES`/`DELEGATE_DENY_TOOLS`/`DELEGATE_ALLOW_TOOLS` 三个硬编码集合已全部清除，唯一来源是项目根目录的 `SubagentTools.md`（和 `OmniAgent.md` 同级）。程序通过 `app/tools/agent/subagent_baseline.py` 用 `yaml.safe_load` 读 frontmatter（解析稳定，不依赖章节标题文案或分隔符），每次委托重读，改文件免重启。文件极简，三段清单 + 说明：

```markdown
---
deny_categories: [agent, system, media, win_registry, desktop, timer]
deny_tools: [bash, question, schedule, subagent]
allow_tools: [searchtool, read, find, grep, query_sql, ...]
---

（正文是字段说明与判定规则，随便写不影响解析）
```

- `deny_categories`：禁止的工具分类
- `deny_tools`：禁止的具名工具
- `allow_tools`：显式放行的只读工具白名单（补充 read 元数据判定）

**增删类型**：`types` 下可自由增加自定义子 Agent 类型或删除自定义类型——**加一行即真正可用**：`get_subagent_registry()` 初始化时自动把 `types` 里未在注册表内的类型补注册为默认 Agent（description 标注来自本文件），LLM 通过工具描述的「可用子Agent类型」列表就能看到它。但 `general`/`researcher`/`reviewer`/`kb_analyst` 4 个内置类型（单一真源 `BUILTIN_AGENT_IDS`）必须保留，缺失时程序告警并按空清单处理（放行能力失效）。未列出的类型不补注册。

文件缺失或格式错误时按**空清单**处理（代码不写死任何名单回落）；写/删/未知工具仍由 `action_kind != read` 的元数据判定拒绝（fail-closed），安全不退化，但显式放行清单失效——应尽快修复文件。

### 7.3 每一层详解

**第 1 层 — 全局禁用名单**：用户在设置页配置 `tuning.agent.disabled_tools`（当前默认 `skill/patch/execute`）。判定经 `is_disabled_tool()`（`app/tools/tools_alias_mapper.py`），命中即在 action 解析阶段被拒，反馈给 LLM「工具已禁用」。这一层与子 Agent 无关，对所有 Agent 生效。

**第 2 层 — 子 Agent 工具集裁剪**：这是子 Agent 的**只读硬边界**，判定逻辑（清单来自 `SubagentTools.md`，见 7.2）：
- 禁止分类（`SubagentTools.md` 第一章）：AGENT（用户交互）、SYSTEM（任务台账）、MEDIA（生成计费）、WIN_REGISTRY/DESKTOP/TIMER（宿主副作用）
- 禁止工具（`SubagentTools.md` 第二章）：`bash`/`question`/`schedule`/`subagent`；写/删/双路径工具由 `action_kind != read` 自动拒绝，不必逐条列举
- 显式只读白名单 `allow_tools`（`SubagentTools.md` frontmatter）：read/find/grep/searchweb 等，代码内无硬编码
- 判定逻辑在 `_is_delegate_readonly()`：三份清单均从文件读入作参数，拒绝分类/拒绝名单/需确认工具先拒，再走白名单或 read 元数据放行，未知/写工具 fail-closed

裁剪发生在构造期：工具不进子 Agent 的 `_tools_dict`，LLM 从工具列表里根本看不到，也就无法调用。`searchtool` 动态注入分类时也走同一份拒绝清单（防绕过）。

**第 3 层 — ruleset 构造期层**：插件在 `permissions` 里写 `resource` 为工具名的规则（如 `{"action":"tool","resource":"write","effect":"deny"}`），runner 构造子 Agent 时把 deny 并入第 2 层排除清单、allow 并入白名单。本质是第 2 层的**补充来源**，二者最终合成同一份裁剪清单。

**第 4 层 — ruleset 调用期层**：插件在 `permissions` 里写通配路径规则（如 `{"action":"read","resource":"*.env","effect":"deny"}`），子 Agent 每次调用工具前，`tool_executor` 从参数里取 `path`/`dest`/`command`/`url`/`query`/`pattern` 作 resource，工具名作 action，用 `app/tools/permission_rules.py` 判定：
- 通配语义（对齐 OpenCode `permission.ts`）：`*` 匹配任意串、`?` 匹配单字符、`\` 归一为 `/`、全串匹配
- 判定优先级：deny 绝对优先 > ask > allow；多条规则后匹配优先（findLast）；无 ruleset 默认 allow
- deny/ask 直接拒绝该次调用（子 Agent 无交互出口，ask 按 deny 处理）

### 7.4 四层关系图

```
LLM 发出工具调用
      │
      ▼
┌─ 第1层 全局禁用名单 ─────────────┐  命中 → 已禁用，拒
└──────────────────────────────────┘
      │ 通过
      ▼
┌─ 第2层 子Agent工具集裁剪 ────────┐  不在 _tools_dict → LLM 看不到，无法调用
│  DELEGATE_DENY_* + 白名单        │
│  ← 第3层 ruleset 构造期并入      │
└──────────────────────────────────┘
      │ 工具可见
      ▼
┌─ 第4层 ruleset 调用期判定 ───────┐  deny/ask → 拒绝该次调用
│  action=工具名, resource=参数    │
└──────────────────────────────────┘
      │ 通过
      ▼
   实际执行工具（之后还有安全层路径检查、HITL 确认，属通用执行链，非子 Agent 专属）
```

### 7.5 关键原则

1. **层层叠加、互不替换**：ruleset 是叠加在最内层的补充，不替换全局禁用名单和工具集裁剪；第 2 层管「工具可不可见」（粗粒度），第 4 层管「这次调用可不可用」（细粒度），二者互补。
2. **ruleset 只能收紧、不能放宽**：插件写 `allow write` 无效——写类工具仍被第 2 层 `DELEGATE_DENY_TOOLS` 拒绝。插件无法通过 ruleset 获得写/删/执行命令的能力。
3. **fail-closed**：未知工具、未注册工具、写类工具、需确认工具一律拒绝；判定异常按拒绝处理。
4. **内置 Agent 不配 ruleset**：4 个内置 Agent 走第 2 层既有只读边界，行为不变。

---

**创建人**: 小欧
**时间**: 2026-11-29 10:06:35
