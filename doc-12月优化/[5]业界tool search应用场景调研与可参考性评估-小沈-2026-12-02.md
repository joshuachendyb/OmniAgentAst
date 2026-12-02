# [5] 业界 tool search 应用场景调研与可参考性评估

创建时间：2026-12-02 17:20:00
更新时间：2026-12-02 19:50:00
版本：v1.2
编写人：小沈（签名：小沈-2026-12-02）

版本历史：

| 版本 | 时间 | 更新人 | 修改简介 |
|---|---|---|---|
| v1.0 | 2026-12-02 17:20:00 | 小沈 | 初稿：逐家核实 Anthropic / OpenAI / Gemini / Hermes / MCP 的 tool search 真实机制、应用场景、触发时机、搜索工具所在位置；实测我方 searchtool 现状（70 工具 / 11 分类 / ~39k token schema）；逐项判定可比性与可参考性，明确「哪些不可瞎参考」 |
| v1.1 | 2026-12-02 18:25:00 | 小沈 | 新增 §2.1「工具元数据的载体文件形式」：厘清 tool search 索引的是运行时内存元数据、文件只是承载形式；逐家核实载体——我方/Hermes/LangChain 均为 Python `.py`（register 文件 + docstring / @tool 装饰器），Claude Code 为跨语言 MCP server（JSON schema 交换，非单一文件），OpenAI 无文件（运行时 API 参数）。关键发现：Hermes `_entry_search_text` 源码注释「schema bodies are noise with no recall gain」只加参数名不加参数正文，印证 `[4]` §3.1「描述+docstring 为主、参数末位补充」的方向 |
| v1.2 | 2026-12-02 19:50:00 | 小沈 | 新增 §5.5「工具描述的载体分工：我方双载体 vs 业界单载体」：厘清我方是双载体分工（register=一句话路由 + schema docstring=能力详情主体，两段不重叠），而 LangChain/Hermes/Anthropic/OpenAI/Gemini 均为单载体（一个 description/docstring 承载全部描述）。关键认知：单载体天然完整、双载体多一个「漏索引半截描述」的失败模式，故我方必须两段都进索引（对应 `[4]` P0-1）；并回答「描述规范为何决定命中率」——命中率主收益、速度次要，且规范生效的前提是 P0-1 先让 docstring 进索引。判定我方双载体设计不劣于业界单载体、无需改单载体，补齐执行即可。属升级描述规范/检索能力的结构认知储备 |


---

## 零、目的与边界

本文回答一个被反复问、但此前没答准的问题：**业界各家 agent 的 tool search 到底解决什么场景、有多少种场景、搜索的工具在哪里、我方 searchtool 的场景跟它们有没有可比性、可参考什么、不能参考什么。**

铁律：**一切结论以官方原文 + 我方实测为准，不凭印象对标。** 业界数字（55k token、30–50 工具阈值、85% 削减）均引自官方文档原文；我方数字（70 工具、~39k token）为本地注册表实测。

不纳入本文：具体改造方案（见同目录 `[4]searchtool改进方案`）。

---

## 一、业界逐家机制核实（官方原文）

### 1.1 Anthropic（tool search tool，server-side）

来源：`docs.anthropic.com/.../tool-search-tool`、`anthropic.com/research/advanced-tool-use`

- **解决的问题（官方原话）**：工具库变大后有两大问题——①**上下文膨胀**（典型多 server 组合 GitHub+Slack+Sentry+Grafana+Splunk，仅定义就吃掉 ~55k token）；②**选择精度下降**（超过 **30–50 个**可用工具后，Claude 选对工具的能力明显退化）。tool search 典型削减 **85%+**，只加载某次请求需要的 3–5 个工具。
- **机制**：`defer_loading: true` 标记延迟工具；上下文初始只含搜索工具 + 少量高频工具；Claude 需要时调用搜索工具；**API 在 Anthropic 服务端跑搜索**，返回 `tool_reference` 块（默认 ≤5，可用 `limit` 1–10000），再自动展开成完整定义。
- **两个变体**：`tool_search_tool_regex`（Claude 构造正则）、`tool_search_tool_bm25`（Claude 用自然语言查询）。
- **搜索字段**：工具名 + 描述 + **参数名** + **参数描述**（四项一致）。
- **关键细节**：延迟工具的完整定义**仍然每次请求都发**（服务端搜索要用），`defer_loading` 只控制「是否进上下文」，不控制「是否进请求」。

### 1.2 OpenAI（tool_search，Responses API）

来源：`developers.openai.com/api/docs/guides/tools-tool-search`

- **解决的问题**：避免把所有工具定义一次性塞进上下文，**降低 token 用量与成本**；设计上特意**保持 prompt 前缀缓存**（新发现的工具注入在上下文末尾）。
- **机制**：`tools` 里加 `{"type":"tool_search"}`，对要延迟的 function / namespace / MCP server 标 `defer_loading: true`。仅 `gpt-5.4`+ 支持。
- **强烈建议用 namespace / MCP server 而非散函数**：模型主要在这两类上训练过；**每个 namespace 建议 <10 个函数**。
- **两种搜索类型**：①hosted（OpenAI 服务端搜）；②client-executed（模型发 `tool_search_call`，应用自己检索后回 `tool_search_output`）。
- **关键细节**：请求开始时模型仍能看到可搜索对象的**名字和描述**（namespace/server 只看到名字+描述，看不到内部函数详情；散函数则名字+描述可见，实际主要延迟的是参数 schema）。

### 1.3 Gemini（dynamic tool retrieval，preview）

来源：`aistudio.google.com/learn/dynamic-tool-retrieval-gemini-api`

- **解决的问题**：把上百个工具「待命」，**只看短名字+描述，任务需要时才加载完整参数 schema**。
- **机制两模式**：①内置 server-side（加 `tool_search` + `defer_loading:true`，搜索/schema 加载/function call 在**一次 API 请求内**完成，前缀保持可缓存）；②自定义 client-side（`execution:"client"`，工具目录放请求外，模型调搜索工具时应用用向量检索/权限过滤/Decisions API 打分后回 schema）。
- **关键细节**：延迟工具初始只占约 **26 token**/个（一行摘要）；保留 3–5 个最常用工具不延迟。

### 1.4 Hermes（NousResearch，三层渐进披露）

来源：`hermes-agent.nousresearch.com/docs/user-guide/features/tool-search`

- **解决的问题**：挂了很多 MCP server / 非核心插件时，它们的 JSON schema **每轮都吃掉可观上下文**，即使只有少数与本轮相关。
- **机制（最精细）**：激活后把延迟工具替换成**三个桥接工具**：
  - `tool_search(queries[], limit?)` — 搜目录，**支持多 query**，每 query 独立检索、`limit` 按 query 计；
  - `tool_describe(names[])` — 取一个/多个工具的完整 schema（**Inspect 层**）；
  - `tool_call(calls[])` — 调用延迟工具，Hermes 解开桥接、按**真实工具名**走全部 hook/审批。
- **Tiered disclosure（分层披露）**：Tier0 无延迟工具=全量直载；Tier1 目录清单装得下=桥接+「名字+短描述」清单；Tier2 装不下（如 Cloudflare 单 server ~3300 工具、光名字就 ~32k token）=只给每 server 一行摘要。
- **listing（目录清单）存在的理由（官方原话）**：没有它，延迟能力是**不可见的**——实测模型会**用可见的核心工具顶替**（在终端跑 `gh` 而不去搜延迟的 GitHub 工具），或干脆宣称「没这个能力」而不调 `tool_search`。清单让每个能力**始终按名字可见**，模型看到确切名字还能跳过 search 直接 describe，省一个来回。
- **默认 limit 5 / max 25**；保留一组核心工具（terminal/read_file/write_file/...）始终直载。

### 1.5 MCP（RFC #322，opt-in 能力）

来源：`github.com/modelcontextprotocol/modelcontextprotocol/pull/322`

- **动机（原话）**：让 MCP 不再强绑「server 必须小而专」，大而全的 server 也可以。各种 `list` 方法的问题：①长度无界，客户端得自己决定列多少；②**哪怕只有 ~100 个工具，token 也能到 50–100k**。
- **定位**：为较大的 server 提供**可选的 search 端点**（tools/resources/prompts 都可），建议客户端**优先 search 而非 list**，给 LLM 一个「以 search 起步、按需升级到 tool call」的初始工具集。
- **检索策略光谱**（社区实践，见 LiteLLM / StackOne）：keyword / embedding / subagent / **hybrid**；BM25 vs TF-IDF vs hybrid 均有对比实践。
- **向后兼容**：opt-in，完全向后兼容。

---

## 二、搜索的「工具」到底在哪里（关键，别搞混）

这是最容易糊涂、也最影响可参考性判断的一点。逐家厘清「执行搜索的东西」运行在谁那边：

| 家 | 搜索在哪里跑 | 搜索工具本体 | 工具目录（被搜的东西）在哪 |
|---|---|---|---|
| Anthropic | **Anthropic 服务端**（也可自建 client-side） | `tool_search_tool_regex/bm25`（内置 server tool） | 客户端每次请求全量发定义，服务端拿它做检索 |
| OpenAI | hosted（OpenAI 端）或 client-executed（应用端） | `{"type":"tool_search"}`（内置） | 请求内声明（namespace/MCP），或应用外置目录 |
| Gemini | 内置 server-side 或 client-side（Decisions API） | `{"type":"tool_search"}`（内置） | 请求内声明，或应用外置 registry |
| Hermes | **客户端（Hermes 运行时）** | `tool_search` 桥接工具（Hermes 自己实现） | 本地注册表 + 远程 connectors（gateway） |
| MCP | **客户端**（server 只暴露 search 端点） | 应用/客户端实现 | MCP server 暴露的 search 端点 |
| **我方** | **客户端（我方后端 `tool_search.py`）** | `searchtool`（自研 BM25 工具） | `tool_registry._tools`（启动期全量注册） |

**结论**：我方 searchtool 在「搜索跑在客户端、由自研检索器实现」这一点上，与 **Hermes / MCP** 同类（都是运行时自己搜），与 **Anthropic / OpenAI / Gemini**（服务端内置搜索）不同类。这一点决定了：**服务端搜索的那些机制细节（如 `defer_loading` 标记、`tool_reference` 块、请求仍全量发定义）对我方不适用**——那是要改 API 协议才有的东西，我方是自控运行时，没有这层。

### 2.1 工具元数据的载体文件形式（被搜的东西存在什么文件里）

§二 讲的是「搜索/目录运行时在哪」，这里补一个更底层的维度：**承载工具元数据（name/description/schema）的物理文件是什么形式**。

**先厘清一个易混点**：所有 agent 的 tool search，**索引的从来不是「文件」本身，而是运行时内存里的工具元数据**（name / description / schema 这套结构化 dict）。文件只是承载这些元数据的形式。所以问「tool search 的对象是什么文件」，实际是问「用什么文件承载工具元数据」。

| 家 | 载体文件形式 | 工具元数据怎么来的 | 检索器 |
|---|---|---|---|
| **我方 OmniAgent** | **Python**：11 个 `*_register.py`（138–242 行）+ Pydantic schema 类 docstring | register 字典写一句话描述，Pydantic 类 docstring 经 `model_json_schema()` 进 `input_schema`，运行时进 `tool_registry._tools` | 自研 BM25（`tool_search.py`） |
| **Hermes** | **Python**：`tools/tool_search_catalog.py` + `tools/registry.py` | 从 registry 收集 tool_defs（`{"type":"function","function":{...}}` dict），来源标 mcp/plugin/other | BM25 + **snowballstemmer**（英文词干） |
| **LangChain** | **Python**：`@tool` 装饰器装饰函数 | **函数 docstring 自动成为工具描述**，函数签名/Pydantic 模型生成 schema | 向量检索 `similarity_search`（默认） |
| **Claude Code / Anthropic** | **跨语言 MCP server**（http URL 或本地进程），非单一文件 | 工具定义经 MCP 协议（JSON-RPC）暴露，JSON schema 是交换格式 | 服务端 BM25（`tool_search_tool`） |
| **OpenAI** | **无文件**——运行时 API 参数 | function calling 的 `tools` array（JSON schema），每次请求传入 | 服务端（无客户端检索） |

**三个关键发现**：

1. **Python 生态（我方 / Hermes / LangChain）载体都是 `.py` 文件**。三家本质同构：`.py` 承载 → 运行时 registry → 索引**内存元数据**。我方与 Hermes 几乎同构（都是自研 BM25 检索 Python registry）。
2. **Hermes 的索引文本构成，印证了 `[4]` §3.1 的方向**。Hermes `_entry_search_text` 的索引 blob 是 `name_words + source_label + description + param_names`，且源码注释明确写：**"schema bodies are noise with no recall gain"——schema 正文是噪声、无召回增益，不加**；只加**参数名**（`properties` 的 key），不加参数描述正文。这与 `[4]` §3.1「描述 + docstring 为主、参数末位补充、参数不过分加权」的判断一致。
3. **MCP 生态（Claude Code）是跨语言的，载体不是文件而是 server**。Claude Code 的工具来自 MCP server（可以是 Python FastMCP、TypeScript、或远程 http），工具定义经 MCP 协议以 JSON schema 流转。对 Claude Code 谈「工具在什么文件里」没有意义——它面向**任意语言的 MCP server**，JSON schema 才是通用交换格式。

**直接回答「我们的是什么文件、其他的是什么」**：
- **我方是 Python（`.py` 文件）**：`*_register.py` 承载一句话描述 + Pydantic 类 docstring 承载能力详情。
- **其他 agent**：同为 Python 自研检索的（Hermes、LangChain）也是 **`.py` 文件**；MCP 生态（Claude Code）**不是文件**，是跨语言 MCP server、JSON schema 为交换格式；服务端内置（OpenAI）**无文件**，是运行时 API 参数。

---

## 三、应用场景归类（到底有几种）

把五家的场景去重归类，业界 tool search 本质只服务**一个根场景**，下分四种触发形态：

**根场景：工具目录大到不能全量塞进上下文。** 触发条件各家的量化口径高度一致——Anthropic 明确「超 30–50 个工具选择精度下降」、MCP「~100 工具就 50–100k token」、OpenAI/Gemini/Hermes 都以「上百/上千工具」为设计目标。

四种形态：
1. **多 server 聚合**（Anthropic 的 GitHub+Slack+Sentry、Hermes 的多 MCP、MCP 的大 server）：外部生态工具成百上千，本轮只用少数。
2. **单产品大工具箱**（OpenAI 的 large product toolbox）：一个产品内函数极多，名字重叠、能力交错。
3. **冷/低频内置工具**（Hermes 的 `computer_use`/`image_generate`/`cronjob_manage`）：核心工具常驻，冷门内置工具按需。
4. **远程/租户态目录**（Gemini client-side、OpenAI client-executed）：工具目录在请求外，依赖项目态/租户态/权限，必须应用自己检索。

**共同价值主张两条**（各家反复强调）：①省 token/成本（85%+、26 token/工具）；②**超过阈值后保持选择精度**（这条常被忽略，但 Anthropic 把它列为与省 token 并列的头号动机）。

---

## 四、我方 searchtool 现状（本地实测，非估计）

实测命令见文末附录，数据来自本地注册表真实注册结果：

| 维度 | 我方实测值 |
|---|---|
| 注册工具总数 | **70** |
| 分类数 | **11**（file11/desktop11/document11/dataanalysis6/fundamental6/system6/timer6/agent5/network3/win_registry3/media2） |
| visible_to_llm | **70**（全部可见） |
| 全量 input_schema 体积 | **~58.9k 字符 ≈ 39k token**（粗估，中文偏多） |
| 检索器 | 自研 `tool_search.py`，BM25（Okapi），中文 bigram 分词 |
| 搜索字段 | 工具名×3 + 描述 + category.value + category.name_cn（**无参数维度**） |
| 注入粒度 | **整分类**（`auto_inject_from_search` 命中即 `load_category` 注入整类） |
| 触发时机 | ①首轮 system prompt 注入 `searchtool`；②**调用未注入工具报错时**，error hint 提示「先调 searchtool 搜类型」（`tool_retry_engine.py:457/469`） |
| 目录可见性 | 无 manifest——**搜索前目标工具对 LLM 完全不可见** |

---

## 五、可比性 / 可参考性判定（逐项，不瞎参考）

### 5.1 我方与业界是不是同一个场景？——部分是，但根因不同

- **不是同一个根场景**：业界 tool search 的头号动机是「目录大到全量塞不下」。我方 70 工具、~39k token，**没有触及 Anthropic 的 30–50 选择精度阈值太多，也远没到 MCP 的 100 工具/50–100k token 量级**。我方当初做 searchtool（2026-06）**不是为了省 token，而是为了「让 LLM 能发现首轮未注入的工具」**——这是一个**能力发现**问题，不是**上下文膨胀**问题。
- **但有一个场景真实存在**：我方 ~39k token 全量 schema 常驻，确实有优化空间；且 70 工具已接近选择精度阈值区间（30–50）。所以「上下文膨胀」对我方是**次要但真实**的，不是主要矛盾。

### 5.2 可参考项（场景真实对应，可借鉴）

| 业界做法 | 我方对应 | 可参考性 |
|---|---|---|
| **搜索字段覆盖参数名+参数描述**（Anthropic/OpenAI/Gemini 一致） | 我方缺参数维度 | **高，直接可参考**。我方工具 schema 里参数描述信息量不小，按参数语义找工具（如「按经纬度」「超时秒数」）目前零召回。这是纯增益、低风险。 |
| **「延迟能力不可见」要给目录清单/manifest**（Hermes listing 的存在理由） | 我方无 manifest，搜索前目标完全不可见 | **高，可参考其「问题诊断」**。Hermes 实测模型会顶替/谎报无此能力，与我方 2026-10-14「搜桌面零召回、LLM 却以为搜到了」是同一类病。但**照搬 Hermes 的 listing 机制需谨慎**（见 5.3）。 |
| **limit 上限 + 默认值**（各家默认 5、上限 25/10000） | 我方无 limit，固定 top10 | **中高**。给调用方可控性，但必须与我方整类注入语义协同（见 `[4]` P0-2）。 |
| **保持 prompt 前缀缓存**（OpenAI 把新工具注入末尾、Gemini 单请求内完成） | 我方整类注入会改 tools 数组、可能打掉前缀缓存 | **中，作为约束参考**。我方 `[4]` §3.7 已记录此既有代价，业界做法印证「注入位置/时机」值得后续单独评估。 |

### 5.3 不可瞎参考项（场景不对应或机制前提不存在）

| 业界做法 | 为什么不可照搬 |
|---|---|
| **`defer_loading` / `tool_reference` / 请求仍全量发定义**（Anthropic/OpenAI/Gemini） | 这些是**服务端搜索 + API 协议层**的机制，前提是「模型供应商在服务端替你搜」。我方是自控运行时、搜索在客户端，**没有这层协议**，照搬名词无意义。 |
| **Inspect 层（Hermes 的 `tool_describe`、MCP 的 Catalog→Inspect→Execute）** | 前提是「只注入单个工具 schema，所以要二次取 schema」。我方 `auto_inject_from_search` **命中即注入整类全部 schema**，LLM 拿到即可用，**Inspect 层纯属重复**（YAGNI，`[4]` §3.7 已判）。 |
| **单工具 schema 注入（业界主流粒度）** | 业界按单工具注入是为「只加载 3–5 个」。我方「认类即认全类」是**有意设计**（同类语义相近、减少注入次数）。改单工具注入要动 `_tool_loader`/`_loaded_categories`/缓存，牵动面大，且我方 70 工具规模下收益有限。**场景收益不成立，本轮不做**（`[4]` §3.7 已判）。 |
| **embedding / hybrid 检索**（MCP 光谱、LangChain 默认向量） | 需向量库+模型调用+索引生命周期，成本高。我方 70 工具、中文 BM25 已覆盖大部分口语化召回。**除非实测出现系统性同义词召回失败**，否则 YAGNI（`[4]` P2-1 已判）。 |
| **多 query 批量检索**（Hermes `tool_search(queries[])`） | Hermes 支持「一次多意图并行」。我方一轮检索注入整类，多 query 边际收益低，LLM 可分多轮。**场景高频度在我方不成立**（`[4]` P2-2 已判）。 |
| **Tiered disclosure / listing budget / 每 server 摘要**（Hermes 三层） | 这是为**成百上千工具、多 server 动态增减**设计的复杂机制。我方 70 工具、11 固定分类、无 server 动态挂载，**完全没有 Tier2 那种「3300 工具装不下」的场景**。照搬是过度设计。 |

### 5.4 最值得深挖的一条：Hermes 的「listing 存在理由」

Hermes 那段「没有 listing，延迟能力不可见→模型顶替/谎报无此能力」的实测，与我方历史坑高度同源。但我方**不能照搬 Hermes 的 listing 机制**（那是配合三桥接工具 + 分层披露的）。我方对应物应该是更轻的东西：**在 searchtool 零命中时，把「当前可搜的分类/能力面」作为 available_sources 摘要回给 LLM**（Hermes 的「lexical miss 不误判为能力缺失」正是这个思路，且它已经在 no-match 时返回 `available_sources`）。这一点 `[4]` 未覆盖，是本次调研的**新增可参考发现**，值得后续评估。

### 5.5 工具描述的载体分工：我方「双载体」vs 业界「单载体」（描述规范为何决定命中率）

本轮新增一条结构性认知，属「升级描述规范 / 检索能力」的储备信息。它回答：**工具描述该写在哪、写多久，为什么直接影响命中率。**

**核心差异：我方是「双载体分工」，业界多为「单载体」。**

| 家 | 描述承载形式 | 分工 |
|---|---|---|
| **我方 OmniAgent** | **双载体**：register 字典一句话描述 + Pydantic 类 docstring | **分工**：register=路由/适用场景（短），docstring=能力详情主体（长），两段不重叠 |
| **LangChain** | **单载体**：函数 docstring **自动成为**工具描述 | 无分工——一个 docstring 既当路由又当详情 |
| **Hermes** | **单载体**：一个 `description` 字段 + 参数名 | 无分工——description 承载全部描述，参数只进名字 |
| **Anthropic / OpenAI / Gemini** | **单载体**：一个 description + 参数名/参数描述 | 无分工——服务端搜「工具名+描述+参数名+参数描述」四项 |

**这条差异为什么重要（对命中率的直接影响）**：
- **单载体的家（LangChain/Hermes/Anthropic 等）**：描述天然集中在一处，检索器把这一处 + 参数名喂进索引就**天然完整**——不会漏。
- **我方（双载体）**：描述被拆成 register + docstring 两段。检索器**必须两段都进索引**才完整；只要漏掉 docstring（正是 P0-1 之前的现状），工具就搜不到自己的能力详情主体。**双载体是结构性风险——多一个「漏索引半截描述」的失败模式**，单载体没这个问题。

**描述规范对命中率/速度的影响（回答「规范是否有利命中」）**：
- **命中率**：工具被搜到靠的是描述文字，BM25 对描述质量极度敏感。描述写得规范（能力动词 + 对象 + 适用场景关键词齐全），才有料可召回；Claude Code 官方也明确可搜索性取决于命名与描述。我方实测暴露的「执行不一致」（register 从 31 字到 861 字都有、6 个工具把详情错塞进 register、38 个无 docstring）正是命中率的不确定来源。规范本身有利命中率，但**前提是 P0-1 让 docstring 进索引**——否则写得再规范，详情段也进不了索引。
- **速度**：影响是**间接且次要**的。速度主要取决于索引规模与重建成本（70 工具重建 11–14ms，余量大）。描述精炼、噪声词少，BM25 的 token 分布更干净、区分度更高、排序更准——这是次要收益，**主收益在命中率**。

**可参考性判定**：我方「双载体分工」设计本身**不劣于**业界单载体（分工清晰、路由与详情各司其职，LLM 选工具看 register 短描述更高效），**无需改成单载体**。真正要补的是两点（均已在 `[4]` 落地）：①P0-1 让 docstring 进索引，消除「双载体漏半截」的失败模式；②P1-1 立描述规范并修正既有偏离（6 个错位工具迁移、复杂工具补 docstring），让双载体执行到位。**这条是结构认知储备，不是照搬业界**——业界无双载体先例可抄，我方按自身结构补齐即可。

---

## 六、结论

1. **业界 tool search 只有一个根场景**（目录大到全量塞不下），四种触发形态（多 server 聚合 / 单产品大工具箱 / 冷内置工具 / 远程租户态目录）。我方 70 工具**没到这个量级**，我方 searchtool 的真实定位是**能力发现**（发现首轮未注入的工具），不是**上下文膨胀治理**。
2. **搜索工具在哪**：我方与 Hermes/MCP 同类（客户端自研检索器），与 Anthropic/OpenAI/Gemini 不同类（服务端内置搜索）。后者的协议层机制（defer_loading/tool_reference）对我方不适用。
3. **可直接参考**：搜索字段补参数维度（业界一致、我方缺项、纯增益）；limit 可控性（需与整类注入协同）。
4. **不可瞎参考**：Inspect 层、单工具注入、embedding/hybrid、多 query、Tiered disclosure——要么场景在我方不成立，要么机制前提（服务端搜索/单工具注入）不存在，照搬即过度设计。
5. **新增可参考发现（`[4]` 未覆盖）**：Hermes「零命中时回 available_sources、避免把检索失败误判为能力缺失」的思路，可低成本移植到我方 searchtool 的 no-match 分支，值得后续评估。

6. **描述载体分工（新增结构认知）**：我方是**双载体分工**（register 路由 + schema docstring 详情），业界多为**单载体**（LangChain/Hermes/Anthropic 等）。单载体天然完整，双载体多一个「漏索引半截描述」的失败模式，故我方必须两段都进索引（`[4]` P0-1）。描述规范对命中率是主收益、对速度是次要收益，且规范生效的前提是 P0-1 先落地。我方双载体设计不劣于业界单载体，无需改单载体，补齐执行（P1-1）即可。


---

## 附录：实测口径

我方数据由本地注册表实测得出（非估计）：

```
ensure_tools_registered()  →  REGISTERED_TOTAL: 70, VISIBLE_TO_LLM: 70
分类分布: agent5 dataanalysis6 desktop11 document11 file11
          fundamental6 media2 network3 system6 timer6 win_registry3
全量 input_schema JSON  ≈ 58913 字符 ≈ 39k token（粗估）
```

业界数字均引自官方原文，来源见各小节标注，未做二次推断。
