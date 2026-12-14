# [1] Omni 系统 Tool 编写规范（入口与出口参数规范说明）

**创建时间**: 2026-11-20
**制定人**: 小欧
**更新时间**: 2026-12-14 15:22:53
**更新人**: 小欧
**适用范围**: OmniAgentAs 后端所有 tool（`backend/app/tools/**`）
**总结来源**: `write_text_file` / `read_text_file` / `read_media_file` / `query_sql` / `search_web` / `question` / `schedule` 七个代表工具的实际代码

---

## 版本历史

| 版本 | 时间 | 签名 | 修改简介 |
|---|---|---|---|
| V2.11 | 2026-12-14 15:22:53 | 小欧 | 新增 §3.1.1 `data` 形状契约铁规：工具侧必须先看 `format_data_detail` 已支持类型选形状组装 `data`，已有类型全部不适合才新增专用分支（handler＋分发＋映射表登记，三件缺一不可）；禁止先造任意 dict 交 formatter 猜形状；handler 必须渲染其形状的全部键，元数据键走 `llm_data` 段呈现防双出。第五章自查清单同步加形状合规项。与 `observation_formatter.py` 头部铁规同步 |
| V2.10 | 2026-12-11 06:58:34 | 小欧 | §3.2.4 增补 content 竖线分隔与参数键登记规范：外层五段统一竖线拼接、参数段内部同口径；新工具 `action.params` 每键必须登记 `PARAM_ZH` 中文模板、布尔键登记 `BOOL_ZH`，未登记会泄漏英文键名；message 已含的参数登记 `MSG_DUP_KEYS` 防重复。据 observation_content.py 本轮整改（read 补检测编码片段、memory 两件套与 subagent 补登记七键）同步 |
| V2.9 | 2026-12-09 08:35:00 | 小欧 | 文档更名并同步全仓引用（`[1]` 标题与文件名改为「…入口与出口参数规范说明」，`[12]`/`[17]`/`[19]` 引用路径同步）。内部一致性复核：§3.2.3 三态表与 §3.2.4 message 口径一致，字段→消费者表 message 行"按需"改为"原则必填"与 3.2.4 对齐。不改代码 |
| V2.8 | 2026-12-09 08:20:00 | 小欧 | §3.2.4 补充 observation 行（content）的组装字段与顺序：按 `render_line` 实测列出 5 段（tool→tool_zh→参数片段→message→耗时）、各段来源与规则、空段跳过、exec_code/detail 不入句子；据此说明 message 是 content 行唯一"结果"文本段、第2段不可省。不改代码 |
| V2.7 | 2026-12-09 08:12:00 | 小欧 | 按北京老陈口径订正 §3.2.4：第2段为**原则必填**（非"按需"），仅确无有价值信息时可为空；补"为什么第2段原则必填"说明。同步 llm_data 结构模板、3.2.1 字段表、3.4.2 范本注释中的"按需"表述。据 observation 行以第2段为渲染核心的事实 |
| V2.6 | 2026-12-09 08:05:00 | 小欧 | 新增 §3.2.4 `status.message` 组装规范（独立小节，不再混入汇总表）：两段=三态短语（必填）+关键高价值信息（按需），第2段三态均有（success/warning/error 实测示例）；双消费方（回传 LLM 观察行、构建 observation 行）；与 detail 分工。3.2.3 三态表移除 message 列并指向 3.2.4。据本地代码（71 文件 159 处 message）与 observation_formatter:742-751 核实。不改代码 |
| V2.5 | 2026-12-09 07:52:00 | 小欧 | 按本地代码更新 §3.4.2「实际代码待收敛项」：对照 `write_text_file.py` 现码，warning `summary`、success `summary` 已收敛一致，仅 warning `message`（仍带 detail 真因）待收敛；表改为「本地实际写法/规范目标/状态」并更新核对时点。不改代码 |
| V2.4 | 2026-12-09 07:39:00 | 小欧 | 全文一致性/逻辑性/通顺性审查：统一 `status.message` 为两段组装（三态短语+关键高价值信息），同步 3.2 结构模板、3.2.3 铁律与自查清单，消除"恒三态词"残留；补 observation 观察行 message 前缀说明；按当前源码校正 observation_builder / tool_response 行号引用；历史条目中的 `[13]` 现已迁入 `[14]`；保留全部历史版本 |
| V2.3 | 2026-12-08 10:20:34 | 小欧 | 全文一致性 + `[13]` 交叉复核：修正 summary 状态词为成功/完成但有警告/失败、补回 target、统一 `{结果}` 不重复 `status.detail`、自查清单口径；message 恒三态、detail 分类细分；summary 顺序/字段引用 `[13]` 3.1.1/3.3；厘清失败/警告真因只在 `status.detail`、summary/data 不重复；修正"与全项目实际代码一致"过宽表述；真实 `ERR_*` 示例改 `ERR_SHELL_TIMEOUT`/`ERR_NET_RATE_LIMITED`；对照 write_text_file.py:217-257 核实合规范本与实际旧代码差异，标明范本≠实际、三处待收敛；保留历史版本不删除 |
| V2.2 | 2026-12-08 09:35:41 | 小欧 | 修正 3.2.3 与 3.2.1 自相矛盾：message 恒为三态词只表状态；细分不取消而是全部移到 status.detail 分类详述。同步订正三态表、code/detail 归一表述、字段→消费者表、3.4.2 builder 范本 warning 分支、第五章自查清单；并修全文一致性 5 处（版本历史顺序、3.5 code= 误传、自查清单漏 artifacts、builder 范本 summary 口径、code 单码澄清） |
| V2.1 | 2026-12-06 00:20:35 | 小欧 | 新增 3.2.3 `status` 五字段填写铁律（**适用所有 tool**）：code 与 detail 严格同源一一对应；code 不进 LLM 文本（LLM 看不懂英文码）、detail 必须进（错误/警告行）；message 是 LLM 与前端共用细分通道；附字段→消费者核对表（防"字段存在≠给到"）；同步订正 3.2.2：summary 改短状态行、data 按完成/失败/running 四态区分 |
| V2.0 | 2026-11-30 13:10:00 | 小欧 | 3.2/3.2.1 `status.hint` 语义扩至成功态：失败/警告给纠错方向、成功给后续可做动作，无建议留空串；formatter `_format_llm_data` 三态均渲染非空 hint（空串不渲染）。memory 五工具按此落地：summary 只留结论、建议入 hint、write/update 补 metrics（content_chars/change_type）；`_TARGET_KEYS_BY_TOOL` 补 memory_* 处理对象取键 |
| V1.9 | 2026-11-29 08:18:50 | 小欧 | 3.2.2 订正入参策略：长度阈值已删，`prompt`/`description`/`context` 不设上限不告警，仅 context 键数超限记 warning；单一真源改为 SUBAGENT_SUMMARY_MAX_CHARS + SUBAGENT_CONTEXT_MAX_KEYS；Schema 四字段为裸字段 |
| V1.8 | 2026-11-29 00:15:14 | 小欧 | 3.2.2 补充入参超长策略：`prompt`/`description`/`context` 超长**不截断**，按原始长度执行，仅 `warning` 告知 LLM（与 question 裁剪策略不同）；阈值 tool 层与 runner 层共用 `tool_constants` 常量 |
| V1.7 | 2026-11-28 23:59:36 | 小欧 | 新增 3.2.2 特殊场景：子 Agent 委托类工具 llm_data 缩短——`llm_data.summary` 按上限截断+省略号（上下文隔离显式例外，非违规），`data` 只放完整 final.response 绝不截断，`usage` 三字段归 `metrics.usage.value`；五章自查清单同步 |
| V1.6 | 2026-11-21 19:19:20 | 小欧 | 3.3.2 产物声明契约改写：唯一实现迁至 `app/utils/artifacts.py`，条目定五字段（`tool_name`/`name`/`path`/`form`/`type`），落点由 `llm_data.action.artifacts` 改 `other_data["artifacts"]`（职责归位），收集条件收窄为 `exec_code ∈ {success, warning}`，去重键统一（URL 去签名参数 / 本地 normcase+abspath），上限 50 保留最新；声明入口改 `declare_artifact_file`/`declare_artifacts`/`artifact_from_url`。3.4.5 同步说明迁出与四旧函数删除（不留兼容别名）；3.6 `other_data` 键表补 `artifacts`（7→8 键）；四章消费对照与五章自查清单同步新落点 |
| V1.5 | 2026-11-21 16:56:35 | 小欧 | 2.1 阻塞工具举例去掉已删除的工具名，仅留 `shell`/`query_sql`（本规范只写入口/出口通用要求，不记录具体工具的增删）；历史条目按原样保留，不删历史 |

---

## 一、为什么要有这份规范

工具是 Agent 和 LLM 之间的契约面。返回值组装若不统一，会同时破坏三件事：给 LLM 的观察文本（`observation_formatter`）、前端的工具行与浮层参数（`ToolCallLine`/`ParamsPanel`）、落库与产出物统计（`chat_tasks.artifacts`）。

本规范只讲两个重点：**入口**（工具函数的定义与 schema）和**出口**（return 的三字段构造）。中间业务逻辑不属于本规范。

---

## 二、入口规范

### 2.1 函数签名

```python
async def <tool_name>(param1: type, param2: Optional[type] = None, ...) -> Dict[str, Any]:
```

| 要求 | 说明 |
|---|---|
| `async def` 或 `def` | 执行器按 `inspect.iscoroutinefunction` 分流（协程直调 / 同步走有界线程池），**两种都支持**；有 I/O 等待优先 `async`，纯阻塞工具（如 `shell`/`query_sql`）保持 `def`，**禁止把阻塞工具硬改 `async`**（会取消线程卸载、阻塞事件循环，见 `tool_retry_engine.py:283`） |
| 类型注解 | 参数与返回值 `-> Dict[str, Any]` 必须完整 |
| 可选参数 | 用 `Optional[X] = None`；有业务默认值的用具体默认值（如 `mode: str = "t2v"`、`limit: int = 50`） |
| 返回类型 | 恒为 `Dict[str, Any]`，且必须是 `build_success/error/warning` 产出的三字段结构 |

证据：`write(path, content, encoding=None, append=False)`、`query_sql(sql, connection_type="sqlite", limit=50)`、`generate_video(prompt, mode="t2v", timeout=660)`。

### 2.2 计时起点

入口第一行取 `t0`，出口所有分支统一算 `duration_ms`：

```python
t0 = _time_mod.perf_counter()   # 或 time.monotonic()
...
duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
```

证据：`write_text_file`、`query_sql`、`search_web`、`question`、`schedule` 全部如此。

**计时是硬要求**：所有工具入口第一行取 `t0`，各出口按实际耗时算 `duration_ms`，一律不得硬编码 `0`。没有例外，不设豁免。

### 2.3 入参定位（路径类工具）

涉及文件路径的工具，入口统一走四级合法性总入口 `check_path_four_level(path, OpCategory.EXISTS/XX)`，不在工具里自己做存在性/越界判断（去检查化）。证据：`read_text_file`、`read_media_file`、`query_sql`。

### 2.4 结构化列表参数（schedule / question 类）

当入参是"对象数组"这类结构化数据（`schedule.items`、`question.questions`）时，分两层：**Schema 层前置约束**（让 LLM 从参数结构就不会填错）+ **校验层兜底归一化**（拦住 LLM 仍填错的情况）。

#### 2.4.1 Schema 定义（第一层，最关键）

**用扁平 `List[Dict[str, Any]]` + `Field(json_schema_extra=...)` 内联 item 的 JSON Schema，禁止嵌套 BaseModel** —— 嵌套会生成 `$ref`/`$defs`，被严格 provider（opencode/deepseek）拒绝，已实测：

```python
# agent_schema.py
class ScheduleInput(BaseModel):
    items: List[Dict[str, Any]] = Field(
        ...,
        description=SCHEDULE_ITEMS_PARAM_DESC,          # 参数描述文案(单一真源常量)
        json_schema_extra={
            "items": SCHEDULE_ITEM_SCHEMA,               # 内联 item 结构(enum/required/maxLength/additionalProperties)
            "maxItems": SCHEDULE_INPUT_MAX_ITEMS,        # 数组长度上限
        },
    )
    plan_stage: str = Field(
        ..., description=SCHEDULE_PLAN_STAGE_DESC,
        json_schema_extra={"enum": list(SCHEDULE_PLAN_STAGES)},  # 枚举前置
    )
```

`SCHEDULE_ITEM_SCHEMA` 本身是普通 dict，把约束全部前置到参数层：

```python
SCHEDULE_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "content": {"type": "string", "maxLength": 100, "description": "任务简述"},
        "status":  {"type": "string", "enum": ["pending","in_progress","completed","cancelled"], "description": "四选一"},
    },
    "required": ["content", "status"],
    "additionalProperties": False,     # 拒未知字段
}
```

嵌套结构（如 `question.options`）同样内联：item schema 里嵌 `"options": {"type":"array", "minItems":1, "maxItems":5, "items": {...}}`，全程 dict、无 BaseModel 嵌套，实测不产生 `$ref`/`$defs`。

**单一真源铁律**：上限值、枚举值、参数描述文案全部定义在 `tool_constants`（`SCHEDULE_*` / `QUESTION_*`），schema、注册描述、校验层三处 import 同一常量；允许字段白名单从 schema 的 properties 派生（`SCHEDULE_ITEM_KEYS = frozenset(SCHEDULE_ITEM_SCHEMA["properties"].keys())`），不在校验层硬编码，杜绝两处口径漂移。

#### 2.4.2 校验层归一化（第二层，兜底）

Schema 约束是"让 LLM 尽量不填错"，但仍需工具入口做兜底。必须先经模块级 `_normalize_<param>(...)` 归一化函数，返回三元组：

```python
def _normalize_items(items: Any) -> Tuple[List[Dict], str, List[str]]:
    """返回 (归一化清单, 硬错误文案, 警告列表)"""
```

| 返回值 | 语义 | 出口三态映射 |
|---|---|---|
| 归一化清单 | 裁剪/补默认值/归位后的干净数据 | 成功或警告分支的 `data` 与 `action.params` 用它 |
| 硬错误文案 | 结构不符、必填缺失、类型错、未知字段、重复 label 等**不可容忍**问题 | 非空 → `build_error`，清单不落地 |
| 警告列表 | 条数超限裁剪、字段超长截断、枚举非法归位等**可容忍**问题 | 非空但无硬错误 → `build_warning`，裁剪后数据照常落地 |

**错误二分铁律**（`schedule._normalize_items` / `question._normalize_params` 同构）：

- **完全错误 → 拒绝**：参数不是数组、元素非对象、含未知字段（按 schema properties 派生白名单校验）、必填缺失、类型错、`question` 选项 label 重复。返回错误文案要用"第 N 项 + 具体原因"，可直接回填 `hint`。
- **可容忍错 → 裁剪/归位 + 警告继续**：数组长度超上限取前 N 项、字符串超长截断、枚举值非法归默认（如 `status` 非法归 `pending`）。每处裁剪都记一条中文警告，进 `llm_data.status.detail`（→ 前端「⚠警告」行）+ 出口 `build_warning`，数据照常落地，不打断 ReAct。

**其他要求**：

- 上限与参数描述文案统一放 `tool_constants`（`SCHEDULE_*` / `QUESTION_*`），工具层只 import 不重定义；schema 描述与校验同源，口径不漂移。
- 归一化函数在工具函数外（模块级纯函数），业务主函数只调用、不内联校验逻辑（SLAP）。
- 多个相关参数的语义一致性做**宽松核对**，不一致只反馈不拒绝：如 `schedule.plan_stage` 与 `items` 语义不符，`_check_plan_stage` 返回提示进 `llm_data.plan_stage_note`，LLM 下一轮可见，不硬拒。

证据：`schedule._normalize_items`/`_check_plan_stage`、`question._normalize_params` 及各自 `build_error/build_warning/build_success` 三态出口。

### 2.5 schema 与描述

工具在 `*_register.py` 里注册，提供 `description` / `input_model`（扁平） / `examples`。描述要消除含糊、明确参数语义与执行结果的输出形态；`hide_from_steps=True` 仅用于走独立通道、不进前端步骤流工具行的交互类工具。**当前实际声明者只有 `schedule` 与 `question` 两个**（`agent_register.py:74` 的 `hide_from_steps = {"schedule", "question"}`）；生成类工具已于 2026-11-20 回归通用工具行（`media_register.py:9`）。普通工具一律默认可见。

---

## 三、出口规范（核心）

**输出部分总纲 —— data vs llm_data 的本质区别：**

| | `data` | `llm_data` |
|---|---|---|
| **本质** | 工具执行的真实产出数据（payload 本身） | 给 LLM 看的结论/状态/元信息（关于这次执行的描述） |
| **例子** | 文件内容、查询 rows、生成结果的 URL/路径 | summary、status、duration、metrics |
| **消费** | 前端「结果」视图 raw_data、LLM 观察「详情」段 | LLM 观察「观察」行、前端工具行/结果区、遥测统计 |

一句话：**data = 工具执行结果的输出（payload 本身），llm_data = 关于这次执行的描述（结论/状态）**。后续所有出口规则都建立在这个区别上。

> ⚠️ 术语区分：`data` 是 **tool 执行结果的输出**，不叫"产出物"。"产出物（artifacts）"是另一个概念——任务级产物清单，由 `agent_telemetry` 生成、终态落库到 `chat_tasks.artifacts`，见 3.3。两者完全不同，严禁混用。

### 3.0 出口分流：三路（LLM / 前端 SSE / 落库 DB）

`data` 和 `llm_data` 都是 tool 出口的东西（由构建外壳与私有 builder 组装成一个 result 返回，函数族见 3.4）。出口之后**分成三路**，各自取不同的字段、走不同的函数——三路都要高准确度，不能串味：

```
tool 返回 {data, llm_data, other_data}
   │  observation_builder.build_observation 统一构建：
   │    · obs_text = build_observation_text(result) → format_llm_observation(data, llm_data)
   │    · tool_result[i] = {tool_name, llm_data, data_text=obs_text, raw_data=result["data"], other_data}
   │    · observation 帧 ed = {type:"observation", step, timestamp, content, content_items, tool_result}
   │
   ├─ 路 A：给 LLM 的 conv 信息（喂进对话历史）
   │     message_builder.add_tool_result(tc_id, obs_text, summary=_summary)
   │       · llm_data → _format_llm_data → "观察: <message 前缀> - <summary> / ✖错误 / ⚠警告 / diff"
   │       · data     → format_data_detail → "详情: <结果正文>"
   │       → LLM 的 tool 消息（data_text 是 LLM 与回放的唯一文本源）
   │
   ├─ 路 B：给前端的 SSE step 帧（工具行/结果展示）
   │     observation 帧 ed → format_agent_sse 下发 → 前端 sseParser 解析 step.tool_result
   │       · llm_data  → ToolResultRenderer 读 summary/detail/hint/duration_ms/metrics
   │       · raw_data  → = result["data"]，前端「结果」视图（ParamsPanel）
   │       · data_text → 前端折叠文本（字符串 tool_result 兜底）
   │       · other_data→ 编排层信号（attachment 生效；return_direct/warning 现状见 3.6）
   │
   └─ 路 C：落库 DB（历史回放 / 统计权威源）
         agent_runner._route_step_to_db → append_step
           → chat_task_steps.step_json 落**整个 step 帧 ed 原样**（完整不截断）
           · 包含 tool_result 数组（llm_data/data_text/raw_data/other_data 全在内）
           · 即历史回放唯一权威源；total_steps/final_stats.step_count 同源取自此处
         action 帧、observation 帧、thought/final 等所有业务步都落；_live_only 预览帧不落
```

**三路的字段对应（高准确对照）：**

| 出口字段 | 路 A（LLM conv） | 路 B（前端 step） | 路 C（落库 step_json） |
|---|---|---|---|
| `llm_data.summary` | "观察"行；另 stash 为 tool 消息 `_summary`（供 compaction） | ToolResultRenderer 结论区 | 原样存 `tool_result[i].llm_data.summary` |
| `llm_data.status.detail/hint` | "✖错误"/"⚠警告"行 | 详情/提示行 | 原样存 |
| `llm_data.duration_ms/metrics` | 进观察文本标签 | 结果区尾部小标签 | 原样存 |
| `data`（payload） | `format_data_detail(data)` → "详情"段 | `raw_data` → 前端「结果」视图（edit diff 在 `raw_data.diff`） | 原样存 `tool_result[i].raw_data` |
| `data_text`（格式化文本） | **LLM 与历史回放的唯一文本源** | 字符串 tool_result 兜底折叠显示 | 原样存 `tool_result[i].data_text` |
| `other_data` | 编排层收集 attachment（return_direct/warning 现状见 3.6） | `tool_result[i].other_data` 原样下发 | 原样存 |

**路 C 与路 B 的关系**：落库（路 C）和前端 SSE（路 B）**同源**——都是 `build_observation` 产出的同一个 step 帧 `ed`：一路经 `format_agent_sse` 转发给前端，一路经 `_route_step_to_db` 原样写进 `chat_task_steps.step_json`。所以前端此刻看到的 step 和历史回放看到的 step 是同一份（仅 SSE 转发时会按 `hide_from_steps` 摘除隐藏工具，落库不摘）。**路 C 不是路 A/路 B 的综合，而是它们的共同源头。**

**关键区分（三路别串味）**：
- `data_text` 和 `raw_data` 不是一回事——`data_text` 是格式化可读字符串（LLM 文本源 + 落库回放源），`raw_data` 是原始 dict（前端结果视图）。**前端 raw 展示用 raw_data，绝不能拿它替换 data_text 喂 LLM**（原始 dict 直接填 tool message 会触发 LLM content 类型错误）。
- `summary` 只进 llm_data，不进 data——它是结论文字，不是执行产出。
- 三路共用同一个 `build_observation` 构建点：`obs_text` 一路进 LLM tool 消息（路A）、一路作 `data_text` 进前端 tool_result（路B）、一路随 step_json 落库供回放（路C）。
- 历史回放读的是 `step_json` 里的 `data_text`，不是重新 format——所以 `data_text` 是回放唯一文本源。

**非标准出口形态（与本地代码一致，工具编写者须知）**：上面三路分流描述的是"工具返回标准三字段"的正常路径。实际 `build_observation` 还会收到三类非标准 `result`，由外围机制（安全门禁 / 重试引擎 / 有界执行器）产生，**工具自身不构造、也不能假设只会走标准路径**：

- **`result` 为 `Exception`**：工具执行抛异常，`build_observation` 走异常分支生成 `Observation: 工具X执行异常...`，不读 data/llm_data（`observation_builder.py:126-128`）；
- **`result is None`**：全工具被安全拦截、`results` 缺失该 call 的结果，`build_observation` 合成占位 `{"llm_data": {"status": {"exec_code": "error"}, "summary": "已安全拦截：X"}, "other_data": {"synthetic": True}}`（`observation_builder.py:123-125`），使 ObservationStep 必然发出；
- **`llm_data.status` 为 `str` 等畸形**：`build_observation` 用 `isinstance` 防御，避免 `.get` 抛 `AttributeError` 炸掉整轮观察（`observation_builder.py:131-135`）。

证据：`observation_builder.build_observation`（L96-210）、`observation_formatter.build_observation_text/format_llm_observation`、`agent_runner._route_step_to_db`（L552-586）、`storage.append_step`（step_json 完整落库，storage.py L58/311/358）、`sseParser.ts` observation 分支（L995-1013）、`ToolResultRenderer/index.tsx`。

### 3.1 `data` = tool 执行结果的输出（不是入参回显）

`data` 装**工具执行结果的输出数据**，供前端「浮层参数 → 结果」视图（`raw_data`）与 LLM 观察的「详情」段消费：

| 工具 | `data` 内容 |
|---|---|
| `read_text_file` | `_data`（读到的文件内容、行号、truncated 标记） |
| `read_media_file` | `{file_name, mime_type, base64_data}` |
| `query_sql` | `{rows, columns}` |
| `search_web` | `{items: results}` |
| `write_text_file` | `{content_preview}` |
| `schedule` | `{rows: [[content, status], ...]}` |
| `question` | `{answers, questions}` |

**禁止**把入参（prompt/path/sql/model 等）回显进 `data`——那是 `llm_data.action.params` 的职责。证据：`read_text_file` 的 data 是文件内容，不是 `{path, offset}`。

失败且无产出时 `data={}`（如 `query_sql` / `search_web` 的错误分支）。

#### 3.1.1 `data` 形状契约（必须遵守）

**`data` 不是任意 dict。** `data` 的形状必须由 `observation_formatter.format_data_detail` 已支持的格式类型决定，不是工具侧随意组装：

1. **先选已有类型**：新增或修改 tool 时，先看 formatter 已支持的类型（工具→handler 映射表见 `observation_formatter.py` 头部）与最接近的现有工具写法，选一种适合自己的形状组装 `data`；
2. **全部不适合才写专用分支**：已有类型全部不适合时，才在 `observation_formatter.py` 新增专用 data detail 格式分支，三件事缺一不可：handler 函数、`format_data_detail` 分发条件、映射表登记；
3. **禁止任意 dict 交 formatter 猜形状**：不得先造任意键组合的 dict 再让 formatter 兜底猜测；标量兜底只服务无专属形状的简单键值结果，不是任意形状的入口。

**handler 消费全集**：选定或新建的 handler 必须渲染其形状的全部键（主形状键与附带键，如截断原因、警告、工作表名）；元数据键（统计数、退出码、耗时等）走 `llm_data` 段（metrics/summary）呈现，同一信息禁止在 data 段与 llm_data 段重复呈现。

证据：`multi_edit` 的 data 形状按 formatter 分发顺序定（success/warning 只带 `diff`、error 只带 `rows+columns`，同带两键必丢其一，见 `multi_edit_text_file.py`）；`read_xlsx` 单表走 `_format_xlsx_result` 专属分支，多表同分支逐表渲染。

### 3.2 `llm_data` = 结论 + 状态 + 元信息

**规范的是 `llm_data` 的字段结构，不是构造方式。** 所有工具的 `llm_data` 都长下面这个结构（raw dict）：

> 构造方式：**一律用模块级 `_build_<tool>_llm_data(...)` 三态复用**。三态字段大量相同，内联会重复三遍，DRY 要求抽 builder。所有工具共用的 `build_success/error/warning` 只负责包三字段外壳（data/llm_data/other_data），llm_data 的具体字段由私有 builder 统一构造——这是规范做法，照好的工具学。

```python
{
    "summary": "<tool_zh><target>，<成功/完成但有警告/失败>：<结果>",
    "action": {
        "tool": "<注册名>",
        "tool_zh": "<中文名>",
        "params": {<本次入参>},   # 可选：入参有意义的工具带（question/search/file 类带；schedule 已删）
    },
    "status": {
        "exec_code": "success|warning|error",
        "message": "<三态短语>[，<关键高价值信息>]",   # 两段组装：第1段恒必填，第2段原则必填（个别情况可为空，见 3.2.4）
        "code": "<错误码常量，成功为空串>",
        "detail": "<分类细分详述，成功为空串>",
        "hint": "<下一步可执行建议：失败/警告给纠错，成功给后续可做动作；无建议留空串>",
    },
    "duration_ms": <毫秒整数>,
    "metrics": {<关键计数/量，供 summary 与前端标签>},
}
```

#### 3.2.1 字段逐项要求

| 字段 | 规范 |
|---|---|
| `summary` | 动词用 `tool_zh`；统一口径 `{tool_zh}{target}，{成功/完成但有警告/失败}：{结果}`；字段来源与信息顺序详见 `[14] observation 关键字段信息承载分配统一规范` 3.1.1/3.3；**答案真值唯一出口**；`{结果}` 是精炼结论，不重复 `status.detail`；长内容折行不截断 |
| `action.tool` | 注册的英文工具名（如 `write`/`read`/`query_sql`） |
| `action.tool_zh` | 中文名（如 `写文件`/`读文件`/`查询SQL`），前后端只展示、不参与逻辑判等 |
| `action.params` | 本次入参快照；键用原始参数名，只放非空值。入参无展示价值的工具可不放（如 `schedule`） |
| `status.exec_code` | 三态之一；驱动 `is_success/is_error` 与前端状态水滴图标 |
| `status.message` | **两段组装**（详见 3.2.4）：第1段（恒必填）三态短语 `成功` / `完成但有警告` / `失败`；第2段（**原则必填**，个别情况可为空）为工具使用/输出中对使用者有极高了解价值的关键信息，是 observation 行渲染的核心内容 |
| `status.code` | 失败/警告填错误码常量，成功填空串 `""` |
| `status.detail` | **失败/警告的分类细分详述**（按类别写真实原因，如「参数错误: …」「写入失败: …」；写进前端「✖错误」「⚠警告」行）；成功填空串 |
| `status.hint` | 给 LLM/用户的下一步可执行建议：失败/警告写纠错方向，成功写后续可做动作（如读全文/改/弃）；无建议留空串，formatter 对空串不渲染 |
| `duration_ms` | 整数毫秒，三态都要 |
| `metrics` | 关键量（行数/字节数/条数/model）的 `{value, text}` 或直接数值；无量时空 `{}` |

证据：`_build_write_text_file_llm_data`/`_build_query_sql_llm_data`/`_build_search_web_llm_data`/`_build_question_llm_data`/`_build_schedule_llm_data` 都用私有 builder 三态复用，字段结构完全一致——这是要照着学的规范做法。

**错误码来源（与代码一致）**：`status.code` 统一取 `app/tools/tool_constants.py` 的 `ERR_*` 常量（按 file / shell / network / desktop / document / dataanalysis / system / win_registry 等域分组，100+ 个，如 `ERR_FILE_WRITE_FAILED`、`ERR_PARAMETER_INVALID`、`ERR_PARAMETER_EMPTY`、`ERR_MISSING_DEPENDENCY`），**禁止自造字符串错误码**。

**同名不同层陷阱（与代码一致）**：`action` 键在 `data` 与 `llm_data` 两层语义不同——`llm_data.action` 是 LLM 展示目标（tool/tool_zh/params），`data` 若也出现 `action` 则是工具自带快照；前端 raw 视图读 `data`、LLM 观察读 `llm_data.action`，取值勿混（`tool_response.py:49/66/83` 注释，2026-10-04 小欧）。

#### 3.2.2 特殊场景：子 Agent 委托类工具的 llm_data 缩短

3.2.1 的字段规则面向普通 tool 的单次输出（入参与产出均为短文本）。`subagent` 这类**把子 Agent 长文本回传给父 LLM 的委托工具**是显式例外，按本节规则执行，**不视为违反 3.2.1**。

**为什么例外**：子 Agent 的 `prompt`、`context` 与 final.response 是长文本，与普通 tool 的路径/SQL/几行结果不在一个量级；`llm_data` 是回传父 LLM 的字段，若把完整结论原样塞入，父 Agent 上下文会被子 Agent 输出撑爆，违背 subagent「上下文隔离」的设计初衷。

委托出口分四态，各态 `data` 内容不同：完成/警告态放结论全文、失败态 `data={}`、后台启动（running）态放 `{delegate_id, message}`。

| 层 | 规则 | 依据 |
|---|---|---|
| `llm_data.summary` | 放**结论摘要**（子 Agent final.response 正文），builder 按 `tool_constants.SUBAGENT_SUMMARY_MAX_CHARS`（当前 120）截断 + 省略号 `…` 留痕，防长文案撑爆父上下文；不放统计数字（steps/tokens 归 `metrics`） | 对 3.2.1「长内容折行不截断」的显式例外，仅适用于委托类工具 |
| `data` | 完成/警告态放完整 final.response（`data.content`，结论全文，**绝不截断**）；失败态 `{}`；running 态 `{delegate_id, message}`（启动提示） | 执行结果本体，供详情视图与落库消费；3.1 规则照常适用 |
| `llm_data.metrics` | `usage` 三字段原生存 `metrics.usage.value`（前端按 `{text,value}` 渲染 text，记账读 value），`steps` 为 `{value,text}`；`data` 不放 usage/steps | 元信息归 llm_data（3.2），避免 data 装入参/元信息 |

**入参不设长度限制**：`prompt` / `description` / `context` 的长度**不设上限、不截断、不告警**，按原始值执行（对齐 OpenCode 裸 String）；只有 `context` 的**键数**超过 `SUBAGENT_CONTEXT_MAX_KEYS`（当前 20）时记一条 `warning`，提示 LLM 条目较多。这与 `question` 的裁剪策略不同——一般超长不会太多，截断反而丢失用户原始意图。

**单一真源**：回传摘要截断上限定义在 `tool_constants.SUBAGENT_SUMMARY_MAX_CHARS`，context 键数阈值定义在 `tool_constants.SUBAGENT_CONTEXT_MAX_KEYS`；Schema 的 `agent`/`description`/`prompt`/`background` 为裸字段（无长度/非空约束），tool 内只做类型与非空校验。

证据：`subagent_delegate.py` 的 `_build_subagent_llm_data` / `_normalize_params`，`tool_executor.py` 的委托用量合并读 `llm_data.metrics.usage.value`。

#### 3.2.3 `status` 五字段填写铁律

3.2.1 列了字段名，本节定**填写原则**，适用所有 tool。结论来自对 `format_llm_observation` / `sseParser` / `tool_executor` 三路消费者的逐字段核查。

**三态出口对照（`message` 单列，见 3.2.4）：**

| 态 | `exec_code` | `status.code` | `status.detail` |
|---|---|---|---|
| 成功 | `success` | `""` | `""` |
| 失败 | `error` | 对应域内 `ERR_*` 常量 | **分类细分详述真实原因**（如「参数错误: 第N项字段类型错」「写入失败: 文件: 原因」）——**细分全部体现在此字段** |
| 警告 | `warning` | `""`（或对应 `ERR_*`） | 分类细分警告原因 |

**填写铁律：**

- **`code` 与 `detail` 必须严格一一对应，且同源**：两者必须描述同一个失败原因——错误码是哪类，detail 就写哪类的具体原因（如 `ERR_SHELL_TIMEOUT` 对应超时原因、`ERR_NET_RATE_LIMITED` 对应限流原因），禁止出现 `code` 说超时而 `detail` 写限流、或 `code` 被外层状态覆盖成泛化码导致与 `detail` 不符。工具若做了错误类型归一（如从 `reason` 补 `error_type`），归一后 `code`/`detail` 两者必须同步取自同一来源；`message` 不参与错误类型归一（第1段三态短语恒定，第2段为关键高价值信息）。**域级单码合法**：file 类工具惯用单一域级码（如 `ERR_FILE_EDIT_FAILED`）+ detail 分类详述（「参数错误: …」「写入失败: …」），这不叫"被覆盖成泛化码"——码是编辑失败类、detail 写具体哪类编辑失败，仍然同源；本条禁止的是**跨类矛盾**（code 说超时而 detail 写限流），不是要求一因一码，也不要求新增错误码。
- **`code` 不进 LLM 文本**：`format_llm_observation` / `_format_llm_data` 只渲染 `summary`、`status.detail`、`status.hint`、`metrics.text`、`data` 详情；`status.code` 仅由程序消费（`is_error`/前端调试/`ERR_*` 分类），**LLM 读不懂英文错误码，format 时不渲染它**——不要因为细分了 `code` 就把它拼进给 LLM 的文本。
- **`detail` 必须进 LLM 文本**：失败/警告的具体原因必须由 `status.detail` 承载，formatter 渲染成「✖ 错误:」/「⚠ 警告:」行（`observation_formatter.py:756-758`）。`summary` 不重复真因；禁止把原因只写进 `code` 或只留在 `data`——`data` 无产出/诊断、`code` 不渲染，那样 LLM 什么都看不到；失败且无产出时 `data={}`。
- **`message` 不在本表铁律内**：它由两段组成、且三态各有形态，单独见 3.2.4。
- **成功态 `code`/`detail` 留空串**：与全项目 3.2.1 一致；警告态 `code` 也留空、原因进 `detail`。

**字段→消费者核对表（防止"字段存在 ≠ 信息给到"）：**

| 字段 | LLM observation | 前端 step | 记账 | 说明 |
|---|---|---|---|---|
| `llm_data.summary` | ✅ 观察行 | ✅ 结论区/空态 | — | 结论文字，不进 data |
| `status.exec_code` | ✅ 结果行 | ✅ 水滴颜色 | — | 驱动三态判断 |
| `status.message` | ✅ 观察行前缀 | ✅ `step.error_message` | — | 两段组装：三态短语（恒必填）+关键高价值信息（原则必填，个别可空，见 3.2.4）；回传 LLM 且用于 observation 行尾部结果短句；原因细分仍在 `status.detail` |
| `status.code` | ❌ 不渲染 | ❌ 不显示 | — | 程序分类用，勿 format 给 LLM |
| `status.detail` | ✅ 错误/警告行 | ✅ 详情行 | — | **必须 format** |
| `status.hint` | ✅ 建议行 | ✅ 提示行 | — | 可执行建议 |
| `metrics.*.text` | ✅ 统计行 | ✅ 标签 | — | 给 LLM/前端的可读量 |
| `metrics.usage.value` | ❌ | ❌ | ✅ 合并父账 | 结构化数值，只给 token 记账 |
| `data.<产出键>` | ✅ 详情行 | ✅ raw_data「结果」视图 | — | 工具执行结果输出，键名按 3.1 各工具自定 |

证据：`observation_formatter.py:705-798`（format 渲染字段集，不含 `status.code`）、`sseParser.ts:980`（message→error_message）、`tool_executor.py:263-271`（usage.value 合并父账）。

#### 3.2.4 `status.message` 组装规范（两段：三态短语 + 关键高价值信息）

`status.message` 不进任何汇总表，单独定义。它是**两段拼接**：第1段恒必填；第2段**原则上必填**（承载观察行要展示的关键信息），仅当确实没有有价值的信息时才可为空：

```
status.message = <三态短语> [：<关键高价值信息>]
```

| 段 | 必填 | 内容 | 来源 / 形态 |
|---|---|---|---|
| 第1段 三态短语 | 是（恒） | 随 `exec_code` 三态：成功=`成功`、警告=`完成但有警告`、失败=`失败` | 固定词，不得改写/缺失 |
| 第2段 关键信息 | **是（原则必填，个别情况可为空）** | 工具使用或输出中**对使用者有极高了解价值**的关键信息（如目标对象、范围、关键结果状态）；前端 observation 行（content）渲染的核心内容就来自它 | 随态不同而不同，本身**也是三态**：成功态放"做成了什么"（如 `成功：{row_count}行`）、警告态放"告警要点"（如 `完成但有警告：结果不完整`）、失败态放"失败对象/概要"（如 `失败：{detail}`） |

**为什么第2段原则必填**：observation 行（`content`）给使用者看的就是"这次工具到底做了什么、结果如何"，这部分信息几乎全靠第2段承载；第1段三态短语在结果行已有（见下"双消费方"），单留三态短语时 observation 行近乎无信息。所以第2段是默认要填的内容，只有确实没有可展示的有价值信息（极端情况）才允许留空。

**三态各有第2段（实测本地代码）**：

| exec_code | 第1段（必填） | 第2段示例（原则必填） |
|---|---|---|
| success | `成功` | `成功：{row_count}行，{n}个数值列`、`成功：HTTP {status}`、`成功：共{total}项` |
| warning | `完成但有警告` | `完成但有警告：结果不完整`、`完成但有警告：目录内容不完整` |
| error | `失败` | `失败：{detail}`、`失败：工具 '{action}' 未找到` |

> 第2段三态均有，**不是只有失败态才有**；第1段始终是固定三态短语，第2段是因态而异的"关键信息"。

**双消费方（同一 message 两个用途）**：

1. **回传 LLM**：进入 `_format_llm_data` 的「观察:」行（`observation_formatter.py:742-751`）。注意三态短语已被结果行 `执行结果: 成功/失败/完成-[有警告]`（L733-737）覆盖，故 formatter 对**纯三态短语去重丢弃**（L744-746），只保留非三态的第2段信息（`_msg`）与 `summary` 拼接；即"第1段交给结果行、第2段交给观察行"。
2. **构建 observation 行**：`observation_content._build_item` 把 `status.message` 原样放入 `content_items[i].message`，`render_line`（`observation_content.py:397-399`）把它作为 Step 页 content 句子的结果短句段（详见 `[14]` §3.1.2）。

**边界（与 `detail` 分工）**：

- 第2段放"状态+关键结果"，**失败/警告的具体真因/细分仍归 `status.detail`**（formatter 渲染「✖ 错误:」/「⚠ 警告:」行）。
- 不要把 `detail` 原文整段塞进 `message`（如 `message=f"完成但有警告：{detail}"` 会与 detail 行重复）；第2段应是精炼要点，非原因全文。
- 第2段**原则上必须给**（它是 observation 行渲染的关键信息，不填前端几乎无可看内容）；只有确实无有价值信息时才允许为空、仅留三态短语（如 `"成功"`、`"失败"`）。

**observation 行（content）的组装字段与顺序**（`render_line`，`observation_content.py:367-404`）：

```
<tool> | <tool_zh> | <参数片段1> | <参数片段2> … | <message> | (<duration>s)
 └─段1─┘ └─段2──┘  └───────────── 段3 参数 ─────────────┘ └─段4─┘  └──段5──┘
```

| 顺序 | 段 | 来源 | 规则 |
|---|---|---|---|
| 1 | `tool` | `content_items[i].tool` | 英文工具名，恒显示 |
| 2 | `tool_zh` | `content_items[i].tool_zh` | 中文名；与 `tool` 相同则省略 |
| 3 | 参数片段 | `content_items[i].params` | 段内多项以 ` | ` 连接（与段间分隔同口径）；`MSG_DUP_KEYS` 跳过（read 的 limit/offset/tail、find 的 offset）；`PATH_LIKE` 只取首个、取 basename、不加键名；其余经 `_zh_value`（中文模板/布尔词，未登记键走 `键=值` 兜底，见下方登记规范） |
| 4 | `message` | `content_items[i].message` | 两段（三态短语+关键信息），作为结果短句段 |
| 5 | `(duration)s` | `content_items[i].duration_ms` | 仅 `>0` 显示，`duration/1000:.1f` 秒 |

> 顺序不可颠倒、空段自动跳过；`exec_code` / `detail` **不进入** content 句子（`detail` 供详情行，`exec_code` 供状态色）。这正说明 `message`（段4）是 content 行里唯一承载"结果如何"的文本段，其第2段关键信息不可省。

**字段竖线分隔与参数键名登记规范（所有 tool 必守）**：

- **竖线分隔是规范、不是偶然**：外层五段（tool / tool_zh / 参数段 / message / 耗时）一律以 ` | ` 拼接，空段跳过不留空竖线；参数段内部多项同样以 ` | ` 连接，与段间分隔同口径。`message` 三态短句同属一段，其后耗时段同样以竖线分隔。新工具天然走 `render_line` 同一出口，不再靠参数多寡偶然成形。
- **参数键必须登记中文模板**：新工具（或新参数键）进 `action.params` 前，必须在 `observation_content.PARAM_ZH` 登记中文模板（自解释的值登记裸值模板 `"{v}"`）；布尔键必须登记 `BOOL_ZH` 正反词。未登记的键走 `键=值` 兜底，句子里会泄漏英文键名（布尔值还会泄漏 `True/False`）——memory 两件套与 subagent 的 `scope`、`scope_ref`、`entity_type`、`importance`、`tags`、`agent`、`description`、`background` 曾漏登记，2026-12-11 补齐。
- **参数与 message 不得重复**：`action.params` 放本工具实际入参，`message` 第2段放结果信息，两段不得承载同一信息；message 已含的参数（如 read 的行范围覆盖 limit/offset/tail、find 的范围覆盖 offset）须登记进 `MSG_DUP_KEYS`，句子层跳过该参数片段（`content_items` 对象仍保留全量，不丢数据）。
- **参数段保真示例（read）**：用户未传的翻页/编码参数，只有实际生效值才进参数段——read 用户未传 encoding 时，`action.params` 回落实际检测编码，句子呈现「文件名 | 编码X」两片段；不得编造用户未传且未生效的参数。

### 3.3 tool 执行结果的输出（data）与任务产出物（artifacts）是两个概念

这是最容易搞错的地方（data/llm_data 区别见本章开头总纲表）。**"tool 执行结果的输出"和"任务产出物"是完全不同的两件事，严禁混淆。**

#### 3.3.1 tool 执行结果的输出 → 放 `data`

工具这一次调用实际算出来/读出来/生成出来的东西：**文件内容、查询 rows、搜索 items、生成结果的 URL/路径**。它是 tool 执行结果的输出，属于 `data`，和文件内容、rows 同口径。生成图片/视频成功后 `data={"url": ..., "type": "image"}`、`data={"file_path": ..., "attachment_id": ...}` 就是对的——**这是 tool 执行结果的输出，不是"产出物"，放 data**。

#### 3.3.2 任务产出物（artifacts）→ 另一个模块生成，终态落库

"产出物（artifacts）"是**任务级**概念：一个任务跑完，它到底产出了哪些文件/图片/视频的清单。它**不是 tool 返回体直接给的**，而是由 `agent_telemetry` 模块在任务运行中逐步生成、终态落库的：

| 环节 | 函数/位置 | 时机 |
|---|---|---|
| tool 声明 | 产出型工具在 `other_data` 里声明：`declare_artifact_file({}, path)`（本地单个）/ `declare_artifacts(other, items)`（多条目）/ `artifact_from_url(url, kind)`（公网 URL 造条目） | 每次 tool **成功或警告**（`exec_code ∈ {success, warning}`） |
| 遥测收集 | `agent_telemetry.collect_and_report` → `read_declared_artifacts`（读 `other_data["artifacts"]`）→ 拷贝条目注入 `tool_name` → `merge_artifacts` 合入 `telemetry._artifacts` | 每批工具执行后 |
| 终态落库 | `agent_runner` 终态 `db_ops.update_task(..., artifacts=telemetry._artifacts)` → `chat_tasks.artifacts` | 任务结束时 |
| 前端呈现 | `list_session_task_artifacts` 读 `chat_tasks.artifacts` → 会话「产出物」抽屉 | 前端打开抽屉时 |

所以产出物的**真源是 `chat_tasks.artifacts`**，由 `agent_telemetry` 生成、`agent_runner` 落库——是独立于单次 tool 返回的一整条链路。`other_data["artifacts"]` 只是这条链路的**输入声明**（tool 告诉遥测"我产出了什么"），不是产出物本身。

**产物声明契约（唯一实现 `app/utils/artifacts.py`，2026-11-21 起）**：

条目固定五字段，任何模块不得自行解释或另造字段：

| 字段 | 含义 | 来源 |
|---|---|---|
| `tool_name` | 产出工具名 | **收集器注入**（拷贝条目，不改写工具返回体里的原条目） |
| `name` | 展示名 | 本地取 `basename`；目录取目录名；URL 取末段文件名（签名查询串不进名字） |
| `path` | 资源地址 | 本地绝对路径 或 `http(s)` URL，**唯一地址字段** |
| `form` | 形态 | `file` / `dir` / `url`，**唯一形态字段**；前端只按它分派，不自行猜 |
| `type` | 展示类型 | 扩展名（小写无点）/ `dir` / 媒体类别 / `file` / `url` |

**声明入口（工具侧只用这三个，不要手搓条目 dict）**：

| 函数 | 角色 | 用法 |
|---|---|---|
| `declare_artifact_file(other_data, path)` | **单文件便捷入口**，内部走 `artifact_from_file` 判形态（目录自动 `form="dir"`） | 写文件/下载/压缩/解压/截图/改文件等约 15 个工具 |
| `declare_artifacts(other_data, items)` | **基座入口**，追加语义（`merge_artifacts` 去重+上限），不改入参 | 多条目清单、或配合 `artifact_from_url` 声明公网产物 |
| `artifact_from_url(url, kind)` | **条目构造器**，只返回条目、不挂载（`form="url"`，`type` 取 URL 后缀，认不出用 `kind`） | `generate_image` / `generate_video` 的公网产物 |

调用形态（唯一写法，与 `data` 分开给）：

```python
return build_success(
    data={"file_path": str(path)},
    llm_data=llm_data,
    other_data=declare_artifact_file({}, str(path)),
)
```

**为什么挂在 `other_data` 而不是 `llm_data.action`**：`action` 是动作描述（`tool`/`tool_zh`/`params`），往里面塞清单属职责混用（SRP）。产物声明是编排层信号，与 `attachment` 同层。

**为什么必须有 `form`**：只有 `path` 时下游无法判断它是文件、目录还是远程 URL——把 URL 当本地文件 `isfile()` 判会恒"已不存在"，把解压目录当文件判同样恒失效，前端也没法决定点击该开外链、进目录树还是加入本轮。

**去重与上限**：去重键统一由 `artifact_dedup_key` 给（URL 去 query/fragment——换签名参数仍是同一资源；本地 `normcase(abspath)`——Windows 大小写不敏感、相对路径归一）。上限 50 条，超限**丢最早、保留最新**并告警（长任务末尾产出的文件才是用户最关心的）。

**收集条件**：只有 `exec_code ∈ {success, warning}` 才收集。失败态即便工具误声明了产物也不进清单——没交付就不算产出。

#### 3.3.3 两者关系

- `data` 里的 tool 执行结果输出 = 本次调用的真实 payload（前端结果视图/LLM 详情读它）
- 任务产出物 artifacts = 跨 tool、跨轮次累加的任务级清单（遥测生成、终态落库、产物抽屉读它）

不要因为 gen 工具同时填了 `data={"url":...}` 和 `other_data.artifacts=[{path:url}]` 就以为"同一个东西放两处"——前者是这次 tool 的执行结果输出给 LLM/前端看，后者是向遥测申报一个任务产出物供终态汇总，用途和生命周期都不同。

两者的一致性靠契约保证：`data` 里的结果输出是给人/LLM 看的文本与指针，`other_data.artifacts` 是给编排层的结构化清单，字段口径统一由 `app/utils/artifacts.py` 裁定。

### 3.4 出口相关函数族（tool_response.py 真实源码）

前面 3.1~3.3 讲清了 data/llm_data 字段规则和产出物概念。**注意：工具出口函数不止 3 个 `build_*`**——`tool_response.py` 实际提供按职责分组的函数族，工具编写会用到其中的构建外壳、缺库错误体、状态判定、产物声明，外加工具自己的私有 builder：

| 组 | 函数 | 职责 |
|---|---|---|
| 构建外壳 | `build_success` / `build_error` / `build_warning`（L47/64/81） | 包 `{data, llm_data, other_data}` 三字段外壳 |
| 缺库错误体 | `build_missing_dep_error`（L98） | 缺依赖统一错误体，由 `tool_executor._missing_dep_guard` 调用 |
| 状态判定 | `is_success` / `is_warning` / `is_error`（L177/182/187） | 从 `llm_data.status.exec_code` 判态，编排层消费 |
| 产物声明 | `app/utils/artifacts.py` 的 `declare_artifact_file` / `declare_artifacts` / `artifact_from_url` | 声明产出物到 `other_data["artifacts"]`（**已迁出 `tool_response.py`**），详见 3.3.2 |
| 私有 builder | `_build_<tool>_llm_data`（各工具） | 造 `llm_data` 字段，见 3.4.2 |

#### 3.4.1 三个构建函数（tool_response.py，三者同构，只有默认 exec_code 不同）

```python
_RESERVED_TOP_KEYS: set = {"data", "llm_data", "other_data"}

def build_success(data: Any = None, llm_data: Optional[Dict] = None,
                  other_data: Optional[Dict] = None, **extra) -> Dict[str, Any]:
    """构建成功响应"""
    if llm_data is None:
        llm_data = {"status": {"exec_code": "success"}}
    result: Dict[str, Any] = {
        "data": data,
        "llm_data": llm_data,
        "other_data": other_data or {},
    }
    for k, v in extra.items():
        if k not in _RESERVED_TOP_KEYS:
            result[k] = v
    return result

def build_error(data: Any = None, llm_data: Optional[Dict] = None,
                other_data: Optional[Dict] = None, **extra) -> Dict[str, Any]:
    """构建错误响应"""
    if llm_data is None:
        llm_data = {"status": {"exec_code": "error"}}
    result: Dict[str, Any] = {
        "data": data,
        "llm_data": llm_data,
        "other_data": other_data or {},
    }
    for k, v in extra.items():
        if k not in _RESERVED_TOP_KEYS:
            result[k] = v
    return result

def build_warning(data: Any = None, llm_data: Optional[Dict] = None,
                  other_data: Optional[Dict] = None, **extra) -> Dict[str, Any]:
    """构建警告响应"""
    if llm_data is None:
        llm_data = {"status": {"exec_code": "warning"}}
    result: Dict[str, Any] = {
        "data": data,
        "llm_data": llm_data,
        "other_data": other_data or {},
    }
    for k, v in extra.items():
        if k not in _RESERVED_TOP_KEYS:
            result[k] = v
    return result
```

三者都返回 `{"data", "llm_data", "other_data"}` 三字段外壳，禁止顶层塞自定义字段（`**extra` 工具层不使用）。

#### 3.4.2 私有 builder（工具自造 llm_data，范本）

**合规范本**（以 `write_text_file._build_write_text_file_llm_data` 为结构底稿，按本规范当前版本收紧三态口径后的目标写法），新工具的 `_build_<tool>_llm_data` 照此结构写。

> ⚠️ **范本 ≠ 当前实际代码**：以下写法是**规范要求的目标态**；实际 `write_text_file.py`（截至 2026-12-08）仍是未收敛旧写法，差异见本节末「实际代码待收敛项」。不要照抄实际代码，照本范本写。

```python
def _build_write_text_file_llm_data(
    exec_code: str, duration_ms: int,
    file_path: str = "", bytes_written: int = 0, detail: str = "",
    hint: str = "", mtime_warning: str = "",
    user_encoding: Optional[str] = None, user_append: Optional[bool] = None,
) -> Dict[str, Any]:
    """write_text_file的llm_data构建函数 — 三态复用"""
    _act_params = {"path": file_path}
    if user_encoding:
        _act_params["encoding"] = user_encoding
    if user_append is not None:
        _act_params["append"] = user_append
    if exec_code == "error":
        return {
            "summary": f"写文件{file_path}，失败",
            "action": {"tool": "write", "tool_zh": "写文件", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": ERR_FILE_WRITE_FAILED,
                       "detail": detail, "hint": hint if hint else "请检查路径和写入权限"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    if exec_code == "warning" or bool(mtime_warning):
        if mtime_warning:
            hint = ("；".join([hint, mtime_warning]) if hint else mtime_warning)
        return {
            "summary": f"写文件{file_path}，完成但有警告：写入{bytes_written}字节",
            "action": {"tool": "write", "tool_zh": "写文件", "params": _act_params},
            "status": {"exec_code": "warning", "message": "完成但有警告",
                       "code": "", "detail": detail or mtime_warning, "hint": hint or "请确认编码是否正确"},
            "duration_ms": duration_ms,
            "metrics": {"bytes_written": {"value": bytes_written, "text": f"{bytes_written}字节"}},
        }
    return {
        "summary": f"写文件{file_path}，成功：写入{bytes_written}字节",
        "action": {"tool": "write", "tool_zh": "写文件", "params": _act_params},
        "status": {"exec_code": "success", "message": "成功", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {"bytes_written": {"value": bytes_written, "text": f"{bytes_written}字节"}},
    }
```

构建外壳与私有 builder 的关系：`build_*` 包外壳（data/llm_data/other_data），`_build_<tool>_llm_data` 造 llm_data 内容（字段规则见 3.1/3.2），主函数把两者组合后返回——调用方式见 3.5。其余三组函数见 3.4.3~3.4.5。范本中 `message` 只填了第1段三态短语——按 3.2.4 第2段原则必填，此处属"确无有价值信息"的个别可空情况，新工具应尽量补第2段关键信息。

**实际代码待收敛项**（`write_text_file.py` 的 `_build_write_text_file_llm_data`，截至 2026-12-09 对照本地代码）：

| 位置 | 本地实际写法 | 规范目标（范本） | 状态 |
|---|---|---|---|
| warning 态 `message` | `f"完成但有警告：{detail or mtime_warning}"`（把 detail 真因塞进状态字段） | `"完成但有警告"`（第1段三态短语；第2段按需补关键高价值信息，但不得是 detail 真因） | ✗ 待收敛 |
| warning 态 `summary` | `写文件…，完成但有警告：写入N字节` | `写文件…，完成但有警告：写入N字节` | ✓ 已一致 |
| success 态 `summary` | `写文件…，成功：写入N字节` | `写文件…，成功：写入N字节` | ✓ 已一致 |

warning 态 `message` 一处仍是旧写法，**不是规范错**，也**不是范本抄错**——范本是目标态。按规范写新工具时直接用范本，不要照抄实际旧代码。该处收敛另立任务，不在本规范内改代码。

#### 3.4.3 缺库错误体 `build_missing_dep_error`

工具缺依赖时**不要自己写"请安装 xxx"文案**，统一由 `tool_executor._missing_dep_guard`（`tool_executor.py:107/204/212/229`）在系统自动装库仍失败时调用 `build_missing_dep_error(tool_name, missing_deps)`（`tool_response.py:98`）。它按"系统装不上 → LLM 用 bash 自装 → 转管理员"三级给可执行出路，锁定依赖（httpx/httpcore 等）不给自装指示，错误码落 `ERR_MISSING_DEPENDENCY`。该函数由引擎调用，不属于工具出口的计时范围。

#### 3.4.4 状态判定 `is_success` / `is_warning` / `is_error`

编排层/工具用它们从 `llm_data.status.exec_code` 判态（`tool_response.py:177/182/187`）：`is_success` 认 `success`+`warning`；`is_warning` 仅认 `warning`；`is_error` 认 `error`，且对畸形结果（无 `llm_data`）视为错误。工具自身一般不需要调，但改写/复用工具结果时要按此口径判。

#### 3.4.5 产物声明三函数（已迁出本文件）

`declare_artifact_file` / `declare_artifacts` / `artifact_from_url` 现住在 `app/utils/artifacts.py`（2026-11-21 迁出），职责、字段契约与调用形态见 3.3.2，此处不重复。原 `tool_response.py` 的 `with_artifacts` / `with_artifact_file` / `artifact_from_url` / `extract_ext` 与 `_ARTIFACT_SUFFIXES` 已删除，**不留兼容别名**（禁 backward）。

### 3.5 主函数怎么用这些出口函数

出口函数族源码见 3.4（`build_*` 包外壳、`_build_<tool>_llm_data` 造 llm_data）。工具主函数里三态出口照这样调用它们：

```python
if <前置校验失败>:
    return build_error(data={}, llm_data=_build_<tool>_llm_data("error", duration_ms, ..., detail=..., hint=...))
try:
    result = <执行>
except <预期异常>:
    return build_error(data={}, llm_data=_build_<tool>_llm_data("error", ..., detail=..., hint=...))
if <结果需警告>:
    return build_warning(data=<部分产出>, llm_data=_build_<tool>_llm_data("warning", ..., detail=..., hint=...))
return build_success(data=<执行结果的输出>, llm_data=_build_<tool>_llm_data("success", ...))
```

要点：
- **三态都用对应的 `build_success/error/warning`**；llm_data 一律经私有 builder 三态复用（DRY），不在调用处内联重复拼；
- **失败/警告真因只在 `status.detail` 承载；`summary` 不重复真因**，不在 `data` 重复；
- 异常分支要给 `hint` 可执行出路，不让 ReAct 循环停摆；
- 大 payload（如媒体 base64）放 `data`，由 `observation_formatter` 受控截断/前端隐藏键处理，不塞进 `summary`。

### 3.6 `other_data` 契约（如实记录现状，与本地代码逐项核对）

`other_data` 是第三个顶层字段。**当前实际有 8 个键，状态参差**，新工具务必只使用"有明确消费方"的键，不要凭想象往 other_data 塞编排无关内容。逐键现状（2026-11-21 核对）：

| 键 | 写入者（证据） | 消费方（证据） | 状态 |
|---|---|---|---|
| `attachment` | `fetch_webpage.py:606`（抓图片/PDF 的 base64 媒体，`_build_media_result`） | `observation_builder.py:197-198` → `orchestration["attachments"]` → `attachment_wire`（原生多模态投喂/降级） | ✅ 生效 |
| `usage` | `generate_image` / `generate_video`（值来自 `vendor_spec.py:136` 的 token 用量） | 落库/遥测，不进 LLM | ✅ 生效 |
| `artifacts` | 产出型工具经 `app/utils/artifacts.py` 的 `declare_artifact_file` / `declare_artifacts` 声明（五字段条目，见 3.3.2） | `agent_telemetry.collect_and_report` → `read_declared_artifacts` → `merge_artifacts` → 终态 `chat_tasks.artifacts` → 产物抽屉 | ✅ 生效 |
| `retry_count` | 重试引擎 `tool_retry_engine.py:354/464/509/770` | 前端 `sseParser.ts:606/624` 读的是 `stats`/`final_stats` 帧的 `retry_count`，**不是** `tool_result.other_data.retry_count` | ⚠️ tool_result 侧仅落库，前端另走统计帧 |
| `synthetic` | `observation_builder.py:125`（安全拦截合成占位） | **无任何消费者**（前端 `synthetic` 0 处、后端无读取） | ❌ 只写不读 |
| `return_direct` | **无工具写入**（tools 目录 grep = 0） | `observation_builder.py:192-196` 读 | ❌ 死读取（工具侧已无人写） |
| `warning` | **无工具写进 other_data**（`line_pager.py:109` 的 `result["warning"]` 是业务 data，不是 other_data） | `observation_builder.py:199-201` 读 | ❌ 死读取 |
| `category` | **无工具写**（`tool_error_classifier.py:181` 是诊断 dict，非 other_data） | `tool_retry_engine.py:705` 可选读 | ⚠️ 无人写，读取待用 |

**结论**：真正在跑的只有 `attachment`（`fetch_webpage` 抓媒体）、`usage`（生成类 token）与 `artifacts`（产出物声明，五字段契约）；`synthetic` / `return_direct` / `warning` / `category` 是机制退役后未清理的残留。新工具**只应使用 `attachment` / `usage` / `artifacts` 这类有明确消费方的键**；历史残留的清理需单独立项，不在工具编写层擅动。

---

## 四、下游消费对照（为什么必须这样）

| 下游 | 读什么 | 不这样组装的后果 |
|---|---|---|
| LLM 观察文本 `observation_formatter.format_llm_observation(data, llm_data)` | `llm_data` → 观察行；`data` → 详情行 | summary 缺答案真值 → LLM 看不到结果；data 放入参 → 详情段重复噪声 |
| 前端工具行 `ToolCallLine` | `action.tools[].tool/params`、`content`、状态水滴读 `llm_data.status.exec_code` | 状态字段缺 → 水滴不显示状态；params 缺 → 浮层参数空 |
| 前端结果区 `ToolResultRenderer` | `tool_result[i].llm_data.summary/detail/hint/duration_ms/metrics` | 字段缺 → 结果区空白 |
| 落库/历史回放 `agent_runner._route_step_to_db` → `append_step` | 整个 step 帧 `ed`（含 `tool_result[i].data_text/raw_data/llm_data`）原样写 `chat_task_steps.step_json` | step 帧字段缺 → 历史回放内容丢失；`data_text` 缺 → 回放空白 |
| 产出物链路 `agent_telemetry.collect_and_report` → `update_task` | `other_data["artifacts"]`（五字段）→ `telemetry._artifacts` → `final_stats.artifacts` → `chat_tasks.artifacts` | 声明缺 → 产出物抽屉看不到该产出物；缺 `form` → 远程产物/目录被当本地文件判失效 |

---

## 五、自查清单（写工具/改工具后逐项核对）

- [ ] `async def` 或 `def`（按工具性质选，纯阻塞工具保持 `def`，见 2.1）+ 完整类型注解 + `-> Dict[str, Any]`
- [ ] 入口第一行 `t0`，所有出口 `duration_ms` 按实际耗时计算，不得硬编码 `0`（见 2.2）
- [ ] 出口只用 `build_success/error/warning`，顶层仅三字段；缺库走 `build_missing_dep_error`，不自造"请安装 xxx"
- [ ] `data` 是 tool 执行结果的输出，**无入参回显**
- [ ] `data` 形状合规：先选 formatter 已有类型组装，全部不适合才新增专用分支（handler＋分发＋映射表登记，见 3.1.1）；handler 渲染形状全部键，元数据走 `llm_data` 防双出
- [ ] `data.action` 与 `llm_data.action` 严格区分（同名不同层，见 3.2）
- [ ] `llm_data` 字段结构齐全（summary/action/status 五字段/duration_ms/metrics）；经私有 builder 三态复用构造
- [ ] `summary` 用 `{tool_zh}{target}，{成功/完成但有警告/失败}：{结果}` 口径（委托类工具按 3.2.2 例外截断）
- [ ] 委托类工具按 3.2.2 特殊处理：`llm_data.summary` 按上限截断+省略号，`data` 的 final.response 全文不截，`usage` 三字段归 `metrics.usage.value`
- [ ] `action` 有 tool/tool_zh，入参有意义时带 params
- [ ] `status` 五字段齐全（exec_code/message/code/detail/hint）；`message` 两段组装：第1段三态短语（必填）+第2段关键高价值信息（按需），回传 LLM 且用于 observation 行尾部结果短句，不塞 `detail` 真因；**细分必须做，全部体现在 `status.detail` 的分类详述中**（如「参数错误: …」「写入失败: …」）；`code` 复用 `tool_constants.ERR_*` 常量，不自造字符串
- [ ] `duration_ms` 三态都有；`metrics` 无量时为 `{}`
- [ ] tool 执行结果的输出放 `data`（url/路径/字节）；产出型工具用 `declare_artifact_file` / `declare_artifacts` / `artifact_from_url` 声明到 `other_data["artifacts"]`（五字段契约，产物声明 ≠ data 结果输出，别混）
- [ ] `other_data` 只放有明确消费方的键（当前 `attachment`/`usage`/`artifacts`，见 3.6 结论），不塞编排无关内容
- [ ] `hide_from_steps` 仅 `schedule`/`question` 声明；普通工具默认可见
- [ ] 失败/警告真因只在 status.detail 承载，summary 不重复真因，data 不重复
- [ ] 异常分支给 hint 出路

---

## 六、反面案例（本次生成工具整改实录）

生成工具曾出现三处违规，按本规范对照如下：

| 违规点 | 错误做法 | 正确做法（本规范） |
|---|---|---|
| `data` 放入参回显 | `data={prompt, model, mode}` | `data={url, type}`（执行结果的输出）；入参进 `action.params` |
| `status` 字段不全 | 只有 `{exec_code, message}` | 五字段齐全，补 `code/detail/hint` |
| 缺 `metrics` | 无 | `metrics={model: ...}` 或 `{}` |

三处均已按本规范整改（`generate_image.py` / `generate_video.py`，抽 `_build_image_llm_data` / `_build_video_llm_data` 统一构造）。

---

**（本规范总结自 write/read_text_file/read_media_file/query_sql/search_web/question/schedule 七个代表工具的实际代码，这七个都用私有 builder 三态复用——照好的学；新增工具一律按此字段结构 + builder 构造执行，与规范不符的既有工具按此收敛。）**
