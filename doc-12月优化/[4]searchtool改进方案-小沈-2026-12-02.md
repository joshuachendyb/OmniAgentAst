# [4] searchtool 改进方案

创建时间：2026-12-02 15:40:00
更新时间：2026-12-02 20:10:00
版本：v1.8
编写人：小沈（签名：小沈-2026-12-02）

版本历史：

| 版本 | 时间 | 更新人 | 修改简介 |
|---|---|---|---|
| v1.0 | 2026-12-02 15:40:00 | 小沈 | 初稿：以业界 Tool Search / Progressive Tool Discovery 对照为参照，结合我方「命中→整分类注入」架构，给出可落地的分级改进项（P0–P3）、代码级改造点、风险与验收，并显式标注不建议项（YAGNI） |
| v1.1 | 2026-12-02 17:10:00 | 小沈 | 审查修订：①P0-2 补 ToolSearchInput schema 同步点（漏列则 limit 不暴露给 LLM，改造形同虚设）；②P0-2 验收口径修正——分类已达 11 个，`len(reps)>limit` 时默认行为不再逐字节一致，按保底规则返回全部 reps；③P0-1 风险补「索引变长经 BM25 长度归一化可能轻微扰动既有排序」的回归面 |
| v1.2 | 2026-12-02 17:45:00 | 小沈 | 纳入 `[5]` 业界调研增量：①新增改进项 P0-3 `available_sources`（业界 Hermes 零命中回能力面摘要，解「检索失败被误判为能力缺失」，我方 2026-10-14「搜桌面零召回却以为搜到」同类病）；②§一 补「搜索工具位置」维度，据已核实事实反推服务端协议层机制不适用；③§3.4 补 Anthropic「超 30–50 工具选择精度下降」量化阈值作评估触发条件 |
| v1.3 | 2026-12-02 18:05:00 | 小沈 | 新增改进项 P0-4 英文词形归一（stemming）：实测我方 `_tokenize` 无词形归一，致 `writing files`/`searching files`/`listing directories` 相对 `write file`/`search file`/`list directory` 全部零召回（业界 Hermes 明确做 stemming，"issues" 能命中 `create_issue`）。索引与查询同函数归一、仅英文 token、加最短长度护栏，中文 bigram 路径零影响 |
| v1.4 | 2026-12-02 18:40:00 | 小沈 | 对照 `tool_search.py` 实际代码做准确性审查修订：①P0-1 实测 `input_schema` 为两层——顶层 `description`（参数用法说明，如 read 的"五种模式/offset/limit/tail"）与 `resolved_description()`（业务描述）是两段不同文本，原设计只取 `properties` 会漏掉这层参数语义，故 `_param_index_text` 改为顶层 `description` + `properties` 都取；②P0-4 修正 `_tokenize` 行号（46-95→46-87），并修正"三处 token 产出点"为准确的 4 处英文 buf flush 点（`:56`/`:70`/`:76`/`:86`），明确中文产出点（`:64`/`:66`/`:82`/`:84`）不经 `_stem_en`——原"三处"含"中文片段收尾"属错误（中文路径不该 stem）且漏 `:56`/`:86`，照此实现会致错 |
| v1.5 | 2026-12-02 19:00:00 | 小沈 | 实证升级 P0-1 定位（最严重召回缺口）：①§一 新增「搜索对象与顺序」维度——实测 `_build_bm25` 只索引 4 块字段（name×3 / register 描述 / 分类英文 / 分类中文），**schema 维度（能力详情 docstring + 参数名/描述）整体不在搜索对象里**，且 4 块拼成一整篇 text 无字段级顺序/权重，唯一干预是 name×3（故"英文工具名 > 中文描述"）；②P0-1 标题与问题陈述从"缺参数维度"升级为"schema 维度整体缺席"，补确凿零命中实证表：`tail`/`offset`/`分页`/`encoding` 均 0 命中，`五种模式` 命中 5 个**全错的**工具而 `read` 自己不在列（docstring 未进索引 → 工具搜不到自己的核心能力描述）；③速度实测 70 工具单次 11–14ms；④同步总表/§3.1 验收/§四清单/§六结论的 P0-1 表述 |
| v1.6 | 2026-12-02 19:20:00 | 小沈 | 校准 P0-1 重心（纠正跑偏）：明确工具搜索主对象是**工具描述 + schema docstring（能力详情）**，参数说明只是末位兜底，`tail`/`offset`/`encoding` 这类参数词**不是主要搜索关键词**、不作为 P0-1 主要验收方向。①§一 搜索对象表加「优先级」列（1 工具名 → 2 register 描述 → 3 schema docstring → 4 分类 → 5 参数末位），结论拆为三条（主对象缺 docstring / 参数是末位非主方向 / 无字段级权重）；②§3.1 标题与问题陈述回归 docstring 主体，helper `_param_index_text`→`_schema_index_text`（docstring 在前、参数在后），`_build_bm25` 拼接顺序即优先级，权重只保留 name×3、其余不加权避免参数噪声盖过描述；③§3.1 验收分主验收（描述/docstring 可搜到 + 既有能力词不退化）与末位补充（参数兜底不要求排位）；④同步总表/§四清单/§六结论 |
| v1.7 | 2026-12-02 19:50:00 | 小沈 | §3.5 P1-1 补描述分工实测与迁移依赖（强化实施可行性）：①新增「我方描述分工规范（双载体）」——register=一句话路由、schema docstring=能力详情主体，出处 `fundamental_register.py:59-61`；②实测 70 工具暴露执行不一致：32 有 docstring / **38 无**、register 长度 min31/median55/**max861**、两段文字 0 重叠（证明分工设计正确）、长度分档 43 合规/17 偏长/10 超长；③列两类偏离——偏离 A 为 6 个工具把能力详情整体错塞进 register 且 docstring 空（`generate_video` 861 字/`generate_image` 549/`schedule` 258/`question` 171/`timer_set` 153/`mouse_click` 132），偏离 B 为 38 个无 docstring（简单工具不强补、复杂工具该补）；④确立关键依赖顺序：**必须先 P0-1（docstring 入索引）再迁描述**，否则把详情从"进索引的 register"搬到"不进索引的 docstring"命中率反降；⑤落地条目补第 5 条「修正既有偏离」迁移清单 |
| v1.8 | 2026-12-02 20:10:00 | 小沈 | 全文一致性交叉核查，修 5 处章节间不一致：①§3.1 澄清「字段优先级编号=重要性/主导程度，非 BM25 拼接位置」——原代码示例把参数拼在分类前、与优先级列表「参数第5在分类后」矛盾，实因 BM25 拼成一整篇 text 不看位置、参数「末位兜底」靠不加权+IDF 而非位置（KISS，不改代码设计）；②§二 总表 P1-1 定性同步 v1.7 扩展（原「文档/极低成本/无风险」→含迁移代码后「低成本/低风险」并标注依赖 P0-1）；③§五 风险总表补 P0-3（摘要过长/改文案破坏断言）、P0-4（归一扰动英文排序）两行并按触发点重排；④§五 回滚说明准确化（P0-2 额外涉及 fundamental_schema.py、补 P0-3/P0-4/P1-1 回滚口径）；⑤§六 对照小结补 P0-3/P0-4 入「能直接借鉴」、新增 P1-1「文档级自建」分类，与结论「做五项」呼应 |


---

## 零、目的与范围

本文回答一个工程问题：**在对照 Anthropic / OpenAI / Claude Code / LangChain / MCP / Hermes / Gemini / LiteLLM 等同类实现后，我方 `searchtool` 到底该改什么、不改什么、按什么顺序改。**

范围：
- 代码改造项：`backend/app/tools/fundamental/tool_search.py`（检索、限额、分词、no-match 返回）、`backend/app/tools/fundamental/fundamental_schema.py`（P0-2 给 `ToolSearchInput` 加 `limit` 字段）、`backend/app/services/agent/tool_executor.py`（注入链路，仅评估不改）。
- 文档级项：工具命名与描述的可发现性规范。
- 明确**不纳入**本轮：把「整分类注入」改造成「单工具 schema 注入」（成本高、与现有 `_tool_loader` 语义冲突，见 §3.9）。

不在本文展开的：业界逐家能力全景（见同目录研究记录）。

---

## 一、前提：我方与业界的关键架构差异

这是所有方案取舍的根。业界主流是「检索命中 → 只把**命中单个工具**的完整 schema 展开进上下文」；我方是「检索命中 → 把命中工具所在的**整个分类**全部注入」。

| 维度 | 业界（Anthropic/OpenAI/Gemini） | 我方现状 |
|---|---|---|
| 检索结果 | `tool_reference` 指向单个工具 | `matches[]` 带 `{name, category, description}` |
| 上下文注入 | API 展开命中工具单个 schema | `auto_inject_from_search` 调 `load_category()` 注入**整个分类** |
| 设计理由 | 工具彼此独立、目录可达上万 | 同类工具语义相近，认类即认全类，减少注入次数 |

**直接后果**：业界「`limit` 控制返回几个工具」在我方语义里等价于「控制注入几个**分类**」；业界「Inspect 层（先看名、再取 schema）」在我方整类注入下已自带完整 schema，价值大幅下降。因此本方案**不照搬参数语义**，而是按我方架构逐项适配。

**搜索工具在哪（决定哪些业界机制适用）**：业界分两类——①Anthropic / OpenAI / Gemini 是**服务端内置搜索**，`defer_loading` / `tool_reference` / 「请求仍全量发定义」都是 API 协议层机制，前提是「模型供应商在服务端替你搜」；②Hermes / MCP / **我方**是**客户端自研检索器**（我方为 `tool_search.py` 的 BM25，目录在 `tool_registry._tools`）。我方属第二类，**没有协议层那层**，故服务端搜索的机制名词对我方不适用——本方案只在「客户端自研检索器」这一类里找可参考项。

**搜索对象是哪些、有无搜索顺序（命中率与命中速度之根）**：BM25 检索的第一性问题就是「索引里到底放了什么、各字段谁先谁后」。工具可被搜到，靠的是它的**描述文字**——因此搜索主对象是**工具描述 + schema docstring（能力详情）**，参数说明只是末位兜底，这个优先顺序直接决定命中率与命中速度。实测我方 `_build_bm25`（`tool_search.py:106-114`）当前索引的字段及应有的优先级：

| 优先级 | 索引字段 | 来源 | 内容性质 | 现状 |
|---|---|---|---|---|
| 1 | 工具名 `name` | 注册名 | 英文标识符，如 `read`/`timenow` | ✅ 已索引，**×3**（唯一人工加权） |
| 2 | `resolved_description()` | **register** 一句话描述 | 路由/适用场景，如「读取文本文件内容…」 | ✅ 已索引 ×1 |
| 3 | schema docstring | `input_schema["description"]` | **能力详情主体**，如 read 的「五种模式/分页」 | ❌ **未索引（最大缺口）** |
| 4 | 分类名 | `category.value` + `name_cn` | 英文/中文分类名，辅助归类 | ✅ 已索引 ×1 |
| 5 | 参数名 + 参数描述 | `properties` | 末位兜底，如 `offset`/`encoding` | ❌ 未索引（补充项） |

**三个关键结论**：
1. **搜索主对象缺了一块**——工具描述（register）已进索引，但与之并列的能力详情主体（schema docstring）**没进索引**。工具搜不到自己的核心能力描述，这是最严重的召回缺口，详见 §3.1。
2. **参数说明是末位补充，不是主搜索关键词**——`tail`/`offset`/`encoding` 这类参数词只是兜底"按参数语义找工具"，不应作为搜索的主要方向，也不应过分加权（否则参数噪声会盖过描述/docstring）。
3. **没有字段级搜索顺序/权重**——已索引的字段被拼成**一整篇 text**喂给 BM25，无字段优先级。唯一干预是 `name×3`（工具名重复 3 遍抬权）。因此实际排序偏好是「英文工具名 > 中文描述/分类名」：搜 `timenow` 首位即 `timenow`（name×3 生效），但搜中文「时间」首位是 `timeadd` 而非 `timenow`（中文查询走描述/分类名，name×3 对中文无效）。

**对速度的影响**：`searchtool()` 每次调用都执行 `_build_bm25()` 重建全量索引（`tool_search.py:252`），实测 70 工具单次 **11–14ms**。P0-1 纳入 schema docstring 会让每篇文档变长、重建略慢，但 70 工具规模下余量很大，短期无虞（观察与缓存归 P2-3）。

---

## 二、改进项总表

| 编号 | 改进项 | 优先级 | 价值 | 成本 | 风险 | 建议 |
|---|---|---|---|---|---|---|
| P0-1 | schema docstring（能力详情主体）入索引，参数说明末位补充 | P0 | 高 | 低 | 低 | 做 |
| P0-2 | 增加 `limit` 参数并与分类保底协同 | P0 | 中 | 低 | 中 | 做 |
| P0-3 | 零命中回 `available_sources` 能力面摘要 | P0 | 中 | 低 | 低 | 做 |
| P0-4 | 英文词形归一（stemming）入分词 | P0 | 高 | 低 | 低 | 做 |
| P1-1 | 工具命名/描述可发现性规范（文档）+ 修正既有偏离（迁错位工具详情到 docstring、复杂工具补 docstring，依赖 P0-1） | P1 | 中 | 低 | 低 | 做 |
| P2-1 | 检索策略可插拔（BM25/embedding/hybrid） | P2 | 中 | 高 | 中 | 评估后再说 |
| P2-2 | 多 query 批量检索 | P2 | 低 | 中 | 中 | 评估后再说 |
| P2-3 | 索引缓存（避免每次检索重建 BM25） | P2 | 中 | 中 | 中 | 评估 |
| — | Inspect 层（先名后 schema） | — | 低 | 高 | 高 | 不建议（YAGNI） |
| — | 单工具注入改造 | — | 中 | 极高 | 高 | 不建议（本轮） |

排序原则：先做「低风险、直接提升召回与可控性」的 P0；文档类 P1 顺手落地；高成本策略类全部归入 P2「先评估」。

---

## 三、详细方案

### 3.1 P0-1 schema docstring（能力详情主体）入 BM25 索引，参数说明末位补充

**问题（已实证：索引只吃 register 一句话描述，能力详情主体缺席）**
工具可被搜到，靠的是它的**描述文字**。我方工具的文字按规范分两处（`fundamental_register.py:59-61` 的描述规范）：**register 字典 = 一句话路由/适用场景**（保持简洁、禁止重复）；**schema 类 docstring = 能力详情主体**（Pydantic 类 docstring 经 `model_json_schema()` 进 `input_schema["description"]`，是信息量最大的一块）。我方当前索引文本只有：

`name×3 + resolved_description() + category.value + category.name_cn`

（`tool_search.py:106-114`）

即**只吃了 register 那一句话路由描述**（`resolved_description()`），而承载工具核心能力的 **schema docstring 整体没进索引**——工具搜不到自己的能力详情，这是最严重的一处召回缺口。

**实测（真实注册表 70 工具）**：`read` 工具的 schema docstring 写着"五种模式 / offset / limit / tail / 分页"（其能力详情主体），但搜 `五种模式` 命中 5 个**全是错的**工具（`find`/`execute_sql`/`subagent`/`generate_image`/`generate_video`），**`read` 自己不在列**——因为这段唯一描述 `read` 能力的 docstring 未进索引，工具搜不到自己，反被无关工具的巧合 bigram 命中。这是纯粹的索引覆盖缺口，非算法问题。

**可落地性**
`ToolMetadata` 已持有 `input_schema`（字段定义见 `tool_types.py:98`，注册时由 `_generate_input_schema` 生成并存入，见 `schema_utils.py:77`）。其顶层 `input_schema["description"]` 即 schema docstring（能力详情主体），与 `resolved_description()`（register 一句话路由）是**两段不同文本**、不重叠：`read` 的 `resolved_description()` 是「读取文本文件内容…」（路由），`input_schema["description"]` 是「五种模式 / offset / limit / tail / 分页」（能力详情）。直接可读，无需新增字段。

**搜索对象的字段优先级（关键：描述 > docstring > 参数；编号表重要性/主导程度，非 BM25 拼接位置）**
工具搜索的主对象是**工具描述 + schema docstring**，参数说明只是末位补充。下表编号表示各字段的**重要性/主导程度**（谁主导命中），**不是 BM25 的拼接位置**——BM25 把各字段拼成一篇 text 后只看词频与 IDF、不看位置，故参数「末位兜底、不主导」靠**拼 1 次不加权 + IDF 自然降权**实现，而非靠排在最后：

1. **工具名 `name`**（×3，唯一人工加权，英文标识符精确命中）
2. **register 一句话描述 `resolved_description()`**（工具描述，主搜索对象）
3. **schema docstring `input_schema["description"]`**（能力详情主体，主搜索对象）
4. **分类名**（`category.value` + `name_cn`，辅助归类）
5. **参数名 + 参数描述**（末位补充，仅兜底"按参数语义找工具"，不主导）

> 注意：`tail`/`offset`/`encoding` 这类**参数词不是主要搜索关键词**，不应作为 P0-1 的主要验收方向。P0-1 的核心收益是「工具能被自己的能力详情（描述 + docstring）搜到」，参数说明只是顺带补上的末位兜底。BM25 把各字段拼成一篇 text 时天然按 token 分布加权，无需为参数单独加权（参数说明拼 1 次、不加权即可）。

**改造设计**（KISS：一个纯函数拼接，不改结构）

在 `tool_search.py` 新增私有 helper，取 schema 侧文本（docstring 主体 + 参数补充）：

```python
def _schema_index_text(metadata) -> str:
    """提取 schema 侧索引文本: docstring(能力详情主体) + 参数名/描述(末位补充) — 小沈 2026-12-02
    docstring 是主搜索对象之一, 参数说明仅兜底, 故 docstring 在前、参数在后。
    """
    schema = metadata.input_schema or {}
    parts: List[str] = []
    # 顶层 description = schema 类 docstring = 能力详情主体(主搜索对象)
    doc = schema.get("description")
    if doc:
        parts.append(str(doc))
    # 参数名 + 参数描述(末位补充, 不主导命中)
    props = schema.get("properties") or {}
    for pname, pmeta in props.items():
        parts.append(str(pname))
        if isinstance(pmeta, dict):
            desc = pmeta.get("description")
            if desc:
                parts.append(str(desc))
    return " ".join(parts)
```

`_build_bm25()` 内索引文本改为（**编号即重要性、非拼接位置**：工具名 → register 描述 → schema docstring → 分类 → 参数；`_schema_index_text` 把 docstring 与参数合取，故参数实际拼在分类之前，因不加权 + IDF 降权而不主导命中，无碍「末位兜底」）：

```python
text = (
    " ".join([name] * 3)                    # 1. 工具名(×3 加权)
    + " " + metadata.resolved_description() # 2. register 一句话描述(主搜索对象)
    + " " + _schema_index_text(metadata)    # 3+5. schema docstring(主) + 参数(末位)
    + " " + metadata.category.value         # 4. 分类名(辅助归类)
    + " " + metadata.category.name_cn
)
```

**权重取舍**：只保留既有 `name×3` 这一个人工加权，其余字段均拼 1 次、不额外加权。理由：工具搜索主对象是**工具描述 + schema docstring**，二者拼 1 次即随 BM25 的 token 分布自然主导命中；参数说明是末位补充，区分度高的参数名（如 `offset`/`timeout`）由 IDF 自动抬权即可，无需手工加权，避免参数噪声盖过描述/docstring（与我方 2026-10-02 分类名入索引的既有判断同源）。

**改动点**
- `backend/app/tools/fundamental/tool_search.py`：新增 `_schema_index_text`；`_build_bm25` 的 text 拼接按优先级重排并加 schema 段；文件头编辑历史追加一条。

**风险与规避**
- 索引变大 → 见 P2-3（缓存）。当前每次检索本就会重建索引（实测 70 工具 11–14ms），此处只是每篇文档略增，先不做额外优化。
- **schema 文本（尤其 docstring）比纯参数长得多**（如 `read` 的 docstring 含「五种模式」整段说明）→ 每篇文档显著变长，BM25 经 `avgdl` 长度归一化，可能轻微扰动既有能力词查询的排序。验收里的「能力词查询首位不退化」即为此兜底；若实测退化明显，再对 docstring 截断（如只取前 N 字）或降权，不提前设计。
- 参数/docstring 描述噪声（如通用的「可选」「支持」）→ bigram + IDF 会自然降权；若实测噪声明显，再对过短/通用词做停用，不提前设计（YAGNI）。
- **`_schema_index_text` 取顶层 `input_schema["description"]` 时，注意它与 `resolved_description()` 是两段不同文本**（前者=schema docstring 能力详情，后者=register 一句话路由），二者都取、不重复；已实测确认无重叠（见 §3.1 可落地性）。

**验收**
- **主验收（能力详情可被搜到）**：搜工具的**描述/docstring 关键词**应召回该工具且排位靠前。例：搜 `五种模式` 改造前命中 5 个全错的工具、`read` 自己不在列；改造后 `read` 应进入命中且排位靠前（docstring 是其独有能力描述）。
- **主验收（既有能力词不退化）**：搜「桌面」「进程」「发通知」「当前时间」等既有能力词，首位不退化（register 描述 + docstring 入索引后不得挤掉原首位）。
- **末位补充（参数兜底，非主要方向）**：`超时`/`timeout` 改造前 0/1 命中，改造后能召回 `compress`/`httpget`/`fetchpage` 等含超时参数的工具即可，不要求排位、不作为主要判据（参数词非主搜索关键词）。
- `ruff check` 通过。

---

### 3.2 P0-2 增加 `limit` 参数并与分类保底协同

**问题**
业界普遍提供 `limit`（Anthropic 1–10000/默认 5、Hermes 25、Claude Code 默认 5）。我方 `searchtool(query)` 只有一个参数（`tool_search.py:222`），调用方无法控制返回/注入规模：搜索宽泛词时可能一次注入过多分类，浪费上下文。

**关键约束（必须先想清楚）**
我方 `_apply_category_floor` 的语义是「**每个过阈值分类至少保留 1 个代表**，再按分数填满 `top_n`」（`tool_search.py:198-219`）。若直接让 `limit` 截断整个 `(reps + rest)[:limit]`，当 `limit < 分类数` 时会把低分分类直接饿死，正好破坏该函数存在的意义（2026-08-07 引入它是为解决「高分类霸占名额、低分类被挤出」）。

**协同规则（本方案的核心设计）**
`limit` 只切「分数填充的 rest 名额」，**分类代表 reps 永远全保留**：

```python
def _apply_category_floor(meaningful: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    """分类代表全保留；limit 仅约束分数填充名额 — 小欧 2026-08-07 / 小沈 2026-12-02 改"""
    if not meaningful:
        return []
    cat_rep: Dict[str, Dict[str, Any]] = {}
    for r in meaningful:
        c = r.get("category", "")
        if c and c not in cat_rep:
            cat_rep[c] = r
    reps = sorted(cat_rep.values(), key=lambda x: x["_score"], reverse=True)
    rep_names = {r["name"] for r in reps}
    rest = [r for r in meaningful if r["name"] not in rep_names]
    room = max(0, limit - len(reps))
    return reps + rest[:room]
```

即：`len(reps) <= limit` 时行为等价于现状；`limit < len(reps)` 时仍返回全部 reps（分类保底优先于限额）。这样 `limit` 是「建议返回量」而非「硬截断」，与既有设计不冲突。

**工具签名改造**

```python
def searchtool(query: str, limit: int = TOOL_SEARCH_INER_RESULTS_TOP) -> Dict[str, Any]:
```

- `limit` 缺省沿用现有常量 `TOOL_SEARCH_INER_RESULTS_TOP=10`（`tool_constants.py:483`），**不改变默认行为**；
- 规整：`limit = max(1, min(int(limit), TOOL_SEARCH_INER_RESULTS_TOP))`，与显示上限 `OBS_MAX_DISPLAY_ITEMS` 同量级，避免 LLM 传 1000；
- 调用处 `_apply_category_floor(meaningful, limit)`。

**同步点**
- **入参 schema（最关键，漏此则 `limit` 根本不生效）**：`searchtool` 的入参由 `fundamental_schema.py::ToolSearchInput` 驱动（当前仅 `query` 一个字段），LLM 能传什么参数取决于该 Pydantic schema 生成的 JSON Schema。仅改函数签名、不加 schema 字段，`limit` 不会暴露给 LLM。故必须给 `ToolSearchInput` 增 `limit: int = TOOL_SEARCH_INER_RESULTS_TOP` 字段，description 写明范围与「分类保底可能略超 limit」；
- `searchtool` 的注册描述（工具介绍）补一句 `limit` 含义与范围；具体注册入口以工具注册处为准（`searchtool` 的 description 在其注册元数据，改时全仓同步描述文案）；
- `_build_tool_search_llm_data` 的 `action.params` 已只回显 `query`，如需回显 `limit` 一并补，避免前端 action 参数缺项（按 IR 约定：data 去入参回显、action.params 补关键项）。

**风险与规避**
- 若某些调用方依赖「返回恰好 top10」——现状也不保证（有意义项可能 <10），故不构成破坏；
- 分类代表全保留意味着 `len(matches)` 可能 > limit，需在工具描述中写明「limit 约束的是分数填充名额，分类保底可能略微超出」，避免 LLM 误解（KISS：用一句文案讲清，不改数据结构）。

**验收**
- `limit=3` 且过阈值分类为 5 时，返回 reps(5) 而非 3，证明保底未被饿死；
- 单分类多匹配时，`limit=3` 返回 3 个；
- 默认行为一致性（注意：当前 ToolCategory 已达 11 个，`len(reps)` 可能 > 10，此判据需分两种情况）：
  - 过阈值分类数 `len(reps) <= limit`（即 ≤10）时，输出与改造前逐字节一致；
  - `len(reps) > limit`（>10 个分类同时过阈值）时，改造前 `(reps+rest)[:10]` 会截掉部分代表，改造后按保底规则返回全部 reps——**此场景下默认行为不再逐字节一致，属预期内的保底增强**，验收应确认「返回全部过阈值分类代表」而非「与改造前一致」；
- 相关单测（`auto_inject_from_search` 系列）不回归。

---

### 3.3 P0-3 零命中回 `available_sources` 能力面摘要

**问题**
我方 searchtool 的 no-match 分支（`tool_search.py` 纯符号/无命中两处，现返回空 `matches` + warning）只告诉 LLM「没搜到」，**不告诉它「当前有哪些能力面可搜」**。后果是 LLM 易把「检索失败」误判为「系统无此能力」，转而用别的工具顶替或直接放弃。

这有实测先例：2026-10-14 搜「桌面」对 DESKTOP 类 11 工具零召回时，LLM「却以为搜到了」；2026-10-19 缺库工具不入索引后「搜到 1 个却注入 0 类」也是同一类「检索结果与真实能力面脱节」的误导。业界 Hermes 已明确此病并给出对策——其 no-match 分支返回 `available_sources`（已连 server 摘要），官方原话是「让 lexical miss 不被误认为能力缺失（a lexical miss is not mistaken for a missing capability）」。

**可落地性**
我方目录天然有分类维度（`ToolCategory`，当前 11 类，每类带 `name_cn` 中文名）。零命中时把这些**能力面**作为摘要回给 LLM，数据现成、无需新增字段，与既有 warning 分支同源（KISS：只在已有 no-match 返回里多带一个摘要字段）。

**改造设计**（不动检索逻辑，只丰富 no-match 返回）
在 `_build_tool_search_llm_data` 的 warning 分支，`detail`/`hint` 里附当前可用能力面清单（分类中文名），例如：

```python
# warning 分支: 无命中/纯符号时, 除告知未命中, 附当前可搜的能力面, 避免误判为"无此能力"
_available = "、".join(c.name_cn for c in ToolCategory)   # 如: 文件操作工具、基础工具、网络请求工具…
"detail": f"未找到与关键词匹配的工具。当前可搜的能力面: {_available}",
"hint": "建议更换关键词后重试（可参考上述能力面），或直接描述你要完成的任务",
```

**改动点**
- `backend/app/tools/fundamental/tool_search.py`：`_build_tool_search_llm_data` 的 warning 分支补 `available_sources` 摘要（`detail`/`hint` 文案）；文件头编辑历史追加一条。

**风险与规避**
- 摘要过长挤占上下文 → 只列 11 个分类中文名（一行），不列单工具，体量固定且极小；
- 逐字改 `detail`/`hint` 文案可能影响既有断言（若有单测匹配固定文案）→ 落地时全仓搜「未找到与关键词匹配」确认无硬断言，或同步改断言。

**验收**
- 纯符号查询（如 `?`）与真实无命中查询，返回的 warning 里含能力面摘要、无命中仍不注入任何分类；
- 既有命中路径（success 分支）输出不变；
- `ruff check` 通过。

---

### 3.4 P0-4 英文词形归一（stemming）入分词

**问题（已实证）**
我方 `_tokenize`（`tool_search.py:46-87`）对英文只做小写 + 按非字母数字/`_` 切词，**无任何词形归一**。BM25 是精确 token 匹配，导致英文词形变体大面积漏召回。实测（真实注册表 70 工具）：

| 查询 | 命中数 | 对照查询 | 命中数 |
|---|---|---|---|
| `write file` | 10 | `writing files` | **0** |
| `search file` | 10 | `searching files` | **0** |
| `list directory` | 2 | `listing directories` | **0** |
| `read file` | 10 | `read files` | 7（漏 3） |

`writing files`/`searching files`/`listing directories` 这类**完全合法的英文表达全部零召回**——分词出 `writing`(≠`write`)、`files`(≠`file`)、`searching`(≠`search`)，与索引里的原形 token 对不上。中文因走 bigram 不受影响，但英文侧这是系统性缺口。

**业界参照**
Hermes 官方明确做了 stemming：「Queries are stemmed, so `issues` finds `create_issue`」。Anthropic 的 `tool_search_tool_bm25` 变体同样在服务端做词形处理。我方作为同类（客户端自研 BM25 检索器），**缺这一层是明确的实现差距**。

**改造设计（KISS：只在 `_tokenize` 内加英文词形归一，不改结构）**
在 `tool_search.py` 新增私有 helper，对**英文 token**做轻量后缀归一：

```python
def _stem_en(tok: str) -> str:
    """英文词形归一(轻量后缀剥离), 供 BM25 索引/查询双端统一 — 小沈 2026-12-02
    只处理长度足够、后缀明确的词, 避免过度剥离(如 bus→bu)。中文 token 不经此函数。
    """
    if len(tok) <= 3:
        return tok                      # 护栏: 过短词不归一
    for suf in ("ies", "ing", "ed", "es", "s"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            return tok[: -len(suf)]
    return tok
```

`_tokenize` 内**英文 token**（即 `buf` 累积的非中文词）的产出点是 4 处 `tokens.append("".join(buf))`：`:56`（遇中文字符时 flush 前缀英文 buf）、`:70`（`_` 切分）、`:76`（非字母数字分隔符）、`:86`（循环结束收尾）——这 4 处在 append 前统一过 `_stem_en`。**中文 token 产出点**（`:64`/`:66`/`:82`/`:84` 的 bigram/单字）**不经 `_stem_en`**（中文无词形变化，走 bigram 分支）。**关键约束**：索引与查询走**同一个** `_tokenize`，两端归一一致，`writing`→`writ`、`write`→`writ` 自然对上。

**护栏（防退化）**
- **长度 ≥4 才归一**（`len(tok) - len(suf) >= 3`），杜绝 `bus→bu`、`is→i` 这类过度剥离；
- **中文 token 不经此函数**（中文走 bigram 分支，`_stem_en` 只作用于英文 token），中文召回零影响；
- 后缀按 `ies/ing/ed/es/s` 顺序匹配，先长后短，`files`→`file`(经`es`)、`issues`→`issue`(经`es`)、`writing`→`writ`(经`ing`)。

**改动点**
- `backend/app/tools/fundamental/tool_search.py`：新增 `_stem_en` helper；`_tokenize` 内 4 处英文 token 产出点（`:56`/`:70`/`:76`/`:86`）接入；文件头编辑历史追加一条。

**风险与规避**
- 轻量后缀剥离**不是完整 Porter stemmer**，个别不规则词（`ran`/`run`、`mice`/`mouse`）不归一——可接受，我方工具名/描述以规则词形为主，覆盖 `s/es/ies/ing/ed` 已解决实测的全部零召回 case；
- 归一后 token 变短，理论上可能轻微扰动既有英文排序（`avgdl` 变化）→ 由验收里的「既有能力词首位不退化」兜底。

**验收**
- `writing files`/`searching files`/`listing directories` 命中数与 `write file`/`search file`/`list directory` 一致（不再零召回）；
- 中文查询（「桌面」「进程」「发通知」「当前时间」）召回**完全不变**（回归）；
- 过短词不退化：`bus`/`is`/`run` 等查询召回不劣于改造前；
- `ruff check` 通过。

---

### 3.5 P1-1 工具命名与描述可发现性规范（文档级）

**依据**
Claude Code 官方明确：可搜索性取决于命名与描述——`search_slack_messages` 优于 `query_slack`；描述含具体关键词（「按关键字、频道、日期范围搜索」）比泛化描述召回更广；并建议在 system prompt 附「可用工具类别」清单提升发现率。


**我方描述分工规范（双载体，出处 `fundamental_register.py:59-61`）**
我方工具文字分两处承载，各管一段、不重叠：
- **register 字典描述 = 一句话路由/适用场景**（喂给 LLM 选工具，宜简洁，建议 <80 字）；
- **schema 类 docstring = 能力详情主体**（怎么用、参数含义、注意事项；Pydantic 类 docstring 经 `model_json_schema()` 进 `input_schema["description"]`）。

**实测现状（真实注册表 70 工具，暴露"执行不一致"）**

| 指标 | 实测值 |
|---|---|
| 有 schema docstring | 32 个 |
| **无 docstring** | **38 个** |
| register 长度 | min 31 / median 55 / **max 861** 字 |
| docstring 长度 | min 22 / median 107 / max 647 字 |
| register 与 docstring 重复/包含 | **0 个**（两段文字完全不重叠，证明分工设计本身正确） |
| register 长度分档 | ≤60 字（合规一句话）43 个 / 61–120 字（偏长）17 个 / **>120 字（超长，疑塞详情）10 个** |

规范方向对、执行乱了，出现两类偏离：

**偏离 A：6 个工具把能力详情整体错塞进 register，docstring 反而空着**（最严重，能力详情整个错位）：

| 工具 | register 长度 | docstring |
|---|---|---|
| `generate_video` | 861 字 | **空** |
| `generate_image` | 549 字 | **空** |
| `schedule` | 258 字 | **空** |
| `question` | 171 字 | **空** |
| `timer_set` | 153 字 | **空** |
| `mouse_click` | 132 字 | **空** |

**偏离 B：38 个工具无 docstring**，需分两种对待——简单工具（`copy`/`delete`/`rename`/`timenow`/`notify` 等）一句话 register 已够用，**不强补 docstring**（YAGNI）；复杂工具（desktop 8 / system 6 / document 6 / timer 5 个）参数多、行为复杂，缺 docstring 是真缺口，**该补**。

**关键依赖顺序（必须先 P0-1 再迁描述，否则命中率反降）**
当前索引只吃 register 描述、不吃 docstring（P0-1 的核心缺口）。所以那 6 个详情塞在 register 的工具，今天**反而搜得到**（详情在索引里）；而 `read` 这种"规范执行正确"（register 短 + 详情在 docstring）的工具，今天**反而搜不到自己的详情**（实测搜 `五种模式`，`read` 不在列）。因此：**单独把描述从 register 迁到 docstring = 把详情从"进索引的 register"搬到"不进索引的 docstring"，命中率不升反降**。正确顺序是 **先落地 P0-1（docstring 入索引）→ 再把 6 个错位工具的详情从 register 迁到 docstring**。


**我方落地（不写代码，只立规范）**
1. 新增/修改工具时，`description` 必须包含「**能力动词 + 对象 + 适用场景/关键词**」，禁止只写一句泛化用途；
2. 工具名优先「动词_宾语」结构，避免只有品牌前缀的短名；
3. 每次新增分类工具后，回归一次「按用户口语化需求搜该工具」是否首位命中；
4. 该规范落到后端开发手册的工具注册章节，作为 review 检查项；
5. **修正既有偏离**（依赖 P0-1 先落地）：把偏离 A 的 6 个工具（`generate_video`/`generate_image`/`schedule`/`question`/`timer_set`/`mouse_click`）的能力详情从 register 迁到 docstring，register 收敛成一句话路由；给偏离 B 中复杂工具（desktop/system/document/timer 里参数多者）补 docstring，简单工具不强补。


**理由**：BM25 的关键词召回对描述质量极度敏感，这是**零代码成本、最高性价比**的可发现性提升，优先于任何算法改造。

**改动点**
- 后端测试/开发手册对应章节补充「工具描述书写规范」小节（不新增文件，避免文档碎片化）。

---

### 3.6 P2-1 检索策略可插拔（BM25 / embedding / hybrid）——先评估

**业界参照**：Anthropic 提供 regex 与 bm25 两变体并允许自定义（可接 embedding）；MCP 规范列出 keyword / embedding / subagent / hybrid 四种；LangChain 默认就是向量检索 `similarity_search`。

**为何不直接做**：引入 embedding 需要向量库、模型调用、索引生命周期管理，成本高；且我方中文 BM25 + 分类名/参数索引已覆盖大部分口语化召回。属典型 YAGNI 边界，除非实测出现**系统性同义词召回失败**才做。

**评估触发条件**（满足再立项）：
- 线上/测试中「同义不同词」类查询（如「截图」vs「屏幕取图」）零命中率显著上升；
- 或工具规模大幅增长导致关键词召回精度下降——Anthropic 官方口径是「超过 30–50 个可用工具后选择精度下降」，我方当前 70 工具已进入该区间，若实测出现误选/漏选再考虑。

**若做，最小设计**：在 `_build_bm25`/`_bm25_scores` 之上抽象一个 `_rank(query, docs) -> scores` 接缝，默认 BM25，可选 embedding；**不引入注册表**（KISS：if/elif 两种即可，避免 2-entry 注册表滥用）。

---

### 3.7 P2-2 多 query 批量检索——先评估

**业界参照**：Hermes `tool_search(queries[], limit)` 一次可多意图并行检索；Anthropic/Gemini 为单 query 多轮。

**我方判断**：LLM 完全可以分多轮调用，且我方一轮检索会注入整类，多 query 收益边际低。**暂不做**，除非出现「一次任务需同时发现多个不相干能力」的高频场景。保持单参最简单（KISS-DIRECT）。

---

### 3.8 P2-3 索引缓存——先评估

**现状**：`searchtool()` 每次调用都执行 `_build_bm25()` 重建全量索引（`tool_search.py:252`）。P0-1 让每篇文档变长后，重建成本略增。

**评估点**：若工具数量 × 参数文本使单次检索耗时明显上升（实测 `duration_ms` 抬升），再引入「注册表版本号变更才重建」的缓存。**当前不预先优化**，避免过早引入缓存失效逻辑。

---

### 3.9 明确不建议项

**不建议 1：引入 Inspect 层（先返回名、再取 schema）**
Hermes/MCP 采用 Catalog→Inspect→Execute 三层，是因为它们只注入单个工具 schema。我方 `auto_inject_from_search` 一旦命中就注入**整分类全部 schema**（`tool_executor.py:394-435`），LLM 拿到 matches 后即可直接使用已注入工具，无需再取 schema。补 Inspect 层纯属重复，违反 YAGNI。

**不建议 2：改造为单工具 schema 注入**
理论上更省 token（业界做法），但要改 `_tool_loader.load_category` 的整类加载语义、`_loaded_categories` 判定、工具数组重算与缓存策略，牵动面大、风险高，且与「认类即认全类」的既有设计相悖。本轮不做，若未来工具规模爆炸再单独立项。

**需留意的既有风险（非本轮引入）**：整分类注入会改动发给模型 tools 数组，可能造成 prompt 前缀缓存失效。这是既有行为的固有代价，不在本文改造范围，仅记录待后续单独评估。

---

## 四、落地顺序与验收清单

| 步骤 | 内容 | 涉及文件 | 验收 |
|---|---|---|---|
| 1 | P0-1 schema docstring 入索引（参数末位补充） | `tool_search.py` | 搜工具描述/docstring 关键词（如 `五种模式`）能召回该工具且排位靠前；既有能力词首位不退化；ruff 通过 |
| 2 | P0-2 `limit` + 保底协同 | `tool_search.py`、`fundamental_schema.py::ToolSearchInput`、工具描述 | ≤10 分类过阈值时默认行为不变；`limit<分类数` 不饿死分类；>10 分类过阈值时返回全部代表；单测不回归 |
| 3 | P0-3 零命中回能力面摘要 | `tool_search.py` | 纯符号/无命中返回含能力面摘要、仍不注入；命中路径输出不变；ruff 通过 |
| 4 | P0-4 英文词形归一 | `tool_search.py` | `writing files`/`searching files`/`listing directories` 不再零召回；中文召回完全不变；过短词不退化；ruff 通过 |
| 5 | P1-1 命名/描述规范 + 修正既有偏离（迁 6 个错位工具详情到 docstring、复杂工具补 docstring） | 后端开发手册、相关 `*_register.py`/schema | 规范成文作为 review 项；**依赖步骤 1（P0-1）先落地**，迁移后搜 6 个工具的能力详情关键词能召回该工具 |
| 6 | P2-1/2/3 评估 | — | 依触发条件决定是否立项 |

**统一回归口径**（每步都要过）：
- `python -m py_compile` 目标文件通过；
- `ruff check`（F 类零容忍）；
- `searchtool` 真实调用：能力词 / 分类词 / 参数语义词 / 纯符号 / 空串 五类查询结果符合预期；
- `auto_inject_from_search` 相关单测不回归。

---

## 五、风险总表与回滚

| 风险 | 触发点 | 缓解 |
|---|---|---|
| 索引膨胀致检索变慢 | P0-1 | 先观测 duration_ms；必要时再上 P2-3 缓存 |
| 参数描述噪声降低精度 | P0-1 | 依赖 IDF 降权；实测异常再加停用词 |
| `limit` 语义被 LLM 误解为硬截断 | P0-2 | 描述里写明「分类保底可能略超 limit」 |
| 能力面摘要过长挤占上下文 | P0-3 | 只列 11 个分类中文名（一行），不列单工具，体量固定 |
| 改 no-match 文案破坏既有单测断言 | P0-3 | 落地时全仓搜固定文案确认无硬断言，或同步改断言 |
| 归一后 token 变短扰动既有英文排序 | P0-4 | 长度≥4 才归一；由「既有能力词首位不退化」验收兜底 |
| 描述规范执行不到位 | P1-1 | 写入 review 检查项，新增工具必查 |

回滚：P0-1/P0-3/P0-4 均为 `tool_search.py` 内局部改动，P0-2 额外涉及 `fundamental_schema.py::ToolSearchInput` 加 `limit` 字段；回滚即还原对应文件 diff，无常量结构性变更，回滚成本极低。P1-1 的「修正既有偏离」涉及 `*_register.py`/schema 文案迁移，回滚即还原对应工具描述。

---

## 六、与业界对照小结

- **能直接借鉴**：检索字段扩到能力详情（P0-1：schema docstring 为主、参数说明末位补充）——业界一致做法（Anthropic 明确列「工具名+描述+参数名+参数描述」四项），我方当前只索引 register 一句话描述、承载核心能力的 schema docstring 缺席，是最大召回缺口，低风险高收益；零命中回能力面摘要（P0-3）——Hermes no-match 返回 `available_sources`、避免把检索失败误判为能力缺失，可低成本移植到我方 warning 分支；英文词形归一（P0-4）——Hermes 官方明确做 stemming、Anthropic bm25 变体亦在服务端做词形处理，我方缺这层是明确实现差距。
- **需适配借鉴**：`limit`（P0-2）——业界按单工具计，我方按分类计，必须与分类保底协同，不能照搬硬截断。
- **文档级自建**：工具描述规范 + 修正既有偏离（P1-1）——我方是 register/docstring 双载体分工，业界无双载体先例可抄，按自身结构补齐执行（迁错位工具详情、复杂工具补 docstring）即可。
- **不借鉴**：Inspect 层、单工具 schema 注入——与我方整类注入架构冲突，YAGNI。
- **观察项**：embedding/hybrid、多 query、索引缓存——保留接缝，满足触发条件再立项。

**结论**：本轮只做 P0-1、P0-2、P0-3、P0-4、P1-1 五项即可获取主要收益，其余按触发条件后置，避免为对标而过度设计。

> 业界机制、应用场景与可参考性判定的逐家核实，见同目录 `[5]业界tool search应用场景调研与可参考性评估-小沈-2026-12-02.md`。本文只承载改造方案；P0-3 即该调研新增的可参考发现。
