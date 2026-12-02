# [4] searchtool 改进方案

创建时间：2026-12-02 15:40:00
更新时间：2026-12-02 15:40:00
版本：v1.0
编写人：小沈（签名：小沈-2026-12-02）

版本历史：

| 版本 | 时间 | 更新人 | 修改简介 |
|---|---|---|---|
| v1.0 | 2026-12-02 15:40:00 | 小沈 | 初稿：以业界 Tool Search / Progressive Tool Discovery 对照为参照，结合我方「命中→整分类注入」架构，给出可落地的分级改进项（P0–P3）、代码级改造点、风险与验收，并显式标注不建议项（YAGNI） |

---

## 零、目的与范围

本文回答一个工程问题：**在对照 Anthropic / OpenAI / Claude Code / LangChain / MCP / Hermes / Gemini / LiteLLM 等同类实现后，我方 `searchtool` 到底该改什么、不改什么、按什么顺序改。**

范围：
- 代码改造项：`backend/app/tools/fundamental/tool_search.py`（检索与限额）、`backend/app/tools/tool_constants.py`（常量）、`backend/app/services/agent/tool_executor.py`（注入链路，仅评估）。
- 文档级项：工具命名与描述的可发现性规范。
- 明确**不纳入**本轮：把「整分类注入」改造成「单工具 schema 注入」（成本高、与现有 `_tool_loader` 语义冲突，见 §3.7）。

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

---

## 二、改进项总表

| 编号 | 改进项 | 优先级 | 价值 | 成本 | 风险 | 建议 |
|---|---|---|---|---|---|---|
| P0-1 | 参数名/参数描述入 BM25 索引 | P0 | 高 | 低 | 低 | 做 |
| P0-2 | 增加 `limit` 参数并与分类保底协同 | P0 | 中 | 低 | 中 | 做 |
| P1-1 | 工具命名/描述可发现性规范（文档） | P1 | 中 | 极低 | 无 | 做 |
| P2-1 | 检索策略可插拔（BM25/embedding/hybrid） | P2 | 中 | 高 | 中 | 评估后再说 |
| P2-2 | 多 query 批量检索 | P2 | 低 | 中 | 中 | 评估后再说 |
| P2-3 | 索引缓存（避免每次检索重建 BM25） | P2 | 中 | 中 | 中 | 评估 |
| — | Inspect 层（先名后 schema） | — | 低 | 高 | 高 | 不建议（YAGNI） |
| — | 单工具注入改造 | — | 中 | 极高 | 高 | 不建议（本轮） |

排序原则：先做「低风险、直接提升召回与可控性」的 P0；文档类 P1 顺手落地；高成本策略类全部归入 P2「先评估」。

---

## 三、详细方案

### 3.1 P0-1 参数名/参数描述入 BM25 索引

**问题**
业界 Tool Search 一致把检索字段覆盖到「工具名 + 描述 + **参数名** + **参数描述**」（Anthropic 明确列出这四项；Gemini/OpenAI 同理）。我方当前索引文本只有：

`name×3 + description + category.value + category.name_cn`

（`tool_search.py:110-115`）

缺参数维度，导致「按参数语义找工具」的查询召回差。例如用户说「按经纬度定位」「指定超时秒数」「按渠道过滤」这类描述落在参数上而非工具描述上时，容易零命中。

**可落地性**
`ToolMetadata` 已持有 `input_schema`（字段定义见 `tool_types.py:98`，注册时由 `_generate_input_schema` 生成并存入，见 `schema_utils.py:77`）。其 `properties[*].description` 即参数描述，直接可读，无需新增字段。

**改造设计**（KISS：一个纯函数拼接，不改结构）

在 `tool_search.py` 新增私有 helper：

```python
def _param_index_text(metadata) -> str:
    """提取参数名与参数描述，供 BM25 索引 — 小沈 2026-12-02"""
    schema = metadata.input_schema or {}
    props = schema.get("properties") or {}
    parts = []
    for pname, pmeta in props.items():
        parts.append(str(pname))
        if isinstance(pmeta, dict):
            desc = pmeta.get("description")
            if desc:
                parts.append(str(desc))
    return " ".join(parts)
```

`_build_bm25()` 内索引文本改为：

```python
text = (
    " ".join([name] * 3)
    + " " + metadata.resolved_description()
    + " " + metadata.category.value
    + " " + metadata.category.name_cn
    + " " + _param_index_text(metadata)
)
```

**权重取舍**：参数文本只拼 1 次、不加权。理由：工具名已 ×3，参数是补充召回而非主导；参数名（如 `lat`/`lon`）区分度天然高，IDF 会自动抬权，无需手工加权（与我方 2026-10-02 分类名入索引的既有判断同源）。

**改动点**
- `backend/app/tools/fundamental/tool_search.py`：新增 `_param_index_text`；`_build_bm25` 的 text 拼接加一段；文件头编辑历史追加一条。

**风险与规避**
- 索引变大 → 见 P2-3（缓存）。当前每次检索本就会重建索引，此处只是每篇文档略增，先不做额外优化。
- 参数描述噪声（如通用的「可选」）→ bigram + IDF 会自然降权；若实测噪声明显，再对过短/通用词做停用，不提前设计（YAGNI）。

**验收**
- 构造仅参数语义可命中的查询（如「经纬度」「超时秒数」「按分类过滤」），改造前 dump 零命中、改造后能命中预期工具；
- 回归既有能力词查询（「桌面」「进程」「发通知」）首位不退化；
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
- `searchtool` 的注册描述（工具介绍）补一句 `limit` 含义与范围；具体注册入口以工具注册处为准（`searchtool` 的 description 在其注册元数据，改时全仓同步描述文案）；
- `_build_tool_search_llm_data` 的 `action.params` 已只回显 `query`，如需回显 `limit` 一并补，避免前端 action 参数缺项（按 IR 约定：data 去入参回显、action.params 补关键项）。

**风险与规避**
- 若某些调用方依赖「返回恰好 top10」——现状也不保证（有意义项可能 <10），故不构成破坏；
- 分类代表全保留意味着 `len(matches)` 可能 > limit，需在工具描述中写明「limit 约束的是分数填充名额，分类保底可能略微超出」，避免 LLM 误解（KISS：用一句文案讲清，不改数据结构）。

**验收**
- `limit=3` 且过阈值分类为 5 时，返回 reps(5) 而非 3，证明保底未被饿死；
- 单分类多匹配时，`limit=3` 返回 3 个；
- 不传 `limit` 时输出与改造前逐字节一致（默认行为不变）；
- 相关单测（`auto_inject_from_search` 系列）不回归。

---

### 3.3 P1-1 工具命名与描述可发现性规范（文档级）

**依据**
Claude Code 官方明确：可搜索性取决于命名与描述——`search_slack_messages` 优于 `query_slack`；描述含具体关键词（「按关键字、频道、日期范围搜索」）比泛化描述召回更广；并建议在 system prompt 附「可用工具类别」清单提升发现率。

**我方落地（不写代码，只立规范）**
1. 新增/修改工具时，`description` 必须包含「**能力动词 + 对象 + 适用场景/关键词**」，禁止只写一句泛化用途；
2. 工具名优先「动词_宾语」结构，避免只有品牌前缀的短名；
3. 每次新增分类工具后，回归一次「按用户口语化需求搜该工具」是否首位命中；
4. 该规范落到后端开发手册的工具注册章节，作为 review 检查项。

**理由**：BM25 的关键词召回对描述质量极度敏感，这是**零代码成本、最高性价比**的可发现性提升，优先于任何算法改造。

**改动点**
- 后端测试/开发手册对应章节补充「工具描述书写规范」小节（不新增文件，避免文档碎片化）。

---

### 3.4 P2-1 检索策略可插拔（BM25 / embedding / hybrid）——先评估

**业界参照**：Anthropic 提供 regex 与 bm25 两变体并允许自定义（可接 embedding）；MCP 规范列出 keyword / embedding / subagent / hybrid 四种；LangChain 默认就是向量检索 `similarity_search`。

**为何不直接做**：引入 embedding 需要向量库、模型调用、索引生命周期管理，成本高；且我方中文 BM25 + 分类名/参数索引已覆盖大部分口语化召回。属典型 YAGNI 边界，除非实测出现**系统性同义词召回失败**才做。

**评估触发条件**（满足再立项）：
- 线上/测试中「同义不同词」类查询（如「截图」vs「屏幕取图」）零命中率显著上升；
- 或工具规模大幅增长导致关键词召回精度下降。

**若做，最小设计**：在 `_build_bm25`/`_bm25_scores` 之上抽象一个 `_rank(query, docs) -> scores` 接缝，默认 BM25，可选 embedding；**不引入注册表**（KISS：if/elif 两种即可，避免 2-entry 注册表滥用）。

---

### 3.5 P2-2 多 query 批量检索——先评估

**业界参照**：Hermes `tool_search(queries[], limit)` 一次可多意图并行检索；Anthropic/Gemini 为单 query 多轮。

**我方判断**：LLM 完全可以分多轮调用，且我方一轮检索会注入整类，多 query 收益边际低。**暂不做**，除非出现「一次任务需同时发现多个不相干能力」的高频场景。保持单参最简单（KISS-DIRECT）。

---

### 3.6 P2-3 索引缓存——先评估

**现状**：`searchtool()` 每次调用都执行 `_build_bm25()` 重建全量索引（`tool_search.py:252`）。P0-1 让每篇文档变长后，重建成本略增。

**评估点**：若工具数量 × 参数文本使单次检索耗时明显上升（实测 `duration_ms` 抬升），再引入「注册表版本号变更才重建」的缓存。**当前不预先优化**，避免过早引入缓存失效逻辑。

---

### 3.7 明确不建议项

**不建议 1：引入 Inspect 层（先返回名、再取 schema）**
Hermes/MCP 采用 Catalog→Inspect→Execute 三层，是因为它们只注入单个工具 schema。我方 `auto_inject_from_search` 一旦命中就注入**整分类全部 schema**（`tool_executor.py:394-435`），LLM 拿到 matches 后即可直接使用已注入工具，无需再取 schema。补 Inspect 层纯属重复，违反 YAGNI。

**不建议 2：改造为单工具 schema 注入**
理论上更省 token（业界做法），但要改 `_tool_loader.load_category` 的整类加载语义、`_loaded_categories` 判定、工具数组重算与缓存策略，牵动面大、风险高，且与「认类即认全类」的既有设计相悖。本轮不做，若未来工具规模爆炸再单独立项。

**需留意的既有风险（非本轮引入）**：整分类注入会改动发给模型 tools 数组，可能造成 prompt 前缀缓存失效。这是既有行为的固有代价，不在本文改造范围，仅记录待后续单独评估。

---

## 四、落地顺序与验收清单

| 步骤 | 内容 | 涉及文件 | 验收 |
|---|---|---|---|
| 1 | P0-1 参数入索引 | `tool_search.py` | 参数语义查询有新命中；能力词查询不退化；ruff 通过 |
| 2 | P0-2 `limit` + 保底协同 | `tool_search.py`、`tool_constants.py`、工具描述 | 默认行为不变；`limit<分类数` 不饿死分类；单测不回归 |
| 3 | P1-1 命名/描述规范 | 后端开发手册 | 规范成文，作为 review 项 |
| 4 | P2-1/2/3 评估 | — | 依触发条件决定是否立项 |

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
| `limit` 语义被 LLM 误解为硬截断 | P0-2 | 描述里写明「分类保底可能略超 limit」 |
| 参数描述噪声降低精度 | P0-1 | 依赖 IDF 降权；实测异常再加停用词 |
| 描述规范执行不到位 | P1-1 | 写入 review 检查项，新增工具必查 |

回滚：P0-1、P0-2 均为 `tool_search.py` 内局部改动，回滚即还原该文件对应 diff；无常量结构性变更，回滚成本极低。

---

## 六、与业界对照小结

- **能直接借鉴**：检索字段扩到参数维度（P0-1）——业界一致做法，我方缺项，低风险高收益。
- **需适配借鉴**：`limit`（P0-2）——业界按单工具计，我方按分类计，必须与分类保底协同，不能照搬硬截断。
- **不借鉴**：Inspect 层、单工具 schema 注入——与我方整类注入架构冲突，YAGNI。
- **观察项**：embedding/hybrid、多 query、索引缓存——保留接缝，满足触发条件再立项。

**结论**：本轮只做 P0-1、P0-2、P1-1 三项即可获取主要收益，其余按触发条件后置，避免为对标而过度设计。
