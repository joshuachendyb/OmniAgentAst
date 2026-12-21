# subagent（delegate）后台模式下后端消息与前端 GET 端点数据字段说明分析

> 编写人：小欧　2026-12-18

> 修订：v15　2026-12-21　小欧　三级信息落地同步：`tertiary`三子槽已落地（started/快照`ref`、心跳`runtime`轻量步数+最新步、终态`result`定稿），点击图标开右侧500宽弹窗看逐轮step（text+toolcall+执行content简化渲染），键盘经浮层底栏「详细过程」到达；全文目标态表述与附录勾选同步订正；
> 修订：v14　2026-12-21　小欧　全文一级/二级与代码对账整改：§1–§6现行态同步（信封payload集/心跳下限回落/label中文名/缺省摘要恒带名/快照投影/工具停止无source参/浮层读口与通道矩阵/output区收敛shell专用）；§7计数徽章改普通行回写；附录迁移清单按落地状态订正勾选；`error_type`前端读口补接输出结果行附显（代码同步）；
> 修订：v13　2026-12-20　小欧　二级槽落地对齐与 LLM 归一级：`secondary` 槽已落地（第 7 章现行化，订正现行态/行号/常量名/终态链数据源表述，`current` 为 null 整项置空口径保留）；`llm_call_count` 移回一级 `runtime` 成 base 行（§2.7.2/§7.1），二级 `runtime` 收敛三键；§7.3 计数徽章与子任务独立行形态回写；
> 修订：v12　2026-12-20　小欧　摘要示例与说明去残留：全文口径统一到 §1.5 全景、§3.1 示例、§3.2 对照表、§5 承接表、§6 输出区、§8.2.4 三级小结；
> 修订：v11　2026-12-20　小欧　§3.2/§3.5/§5/§6 摘要口径：`result.summary` 后端不截断（全文），前端折叠显示；
> 修订：v10　2026-12-20　小欧　§2.2 started 结构：`label` 的 `description`/`prompt` 后端不截断（全文），前端折叠可展开，并记体积权衡；
> 修订：v9　2026-12-20　小欧　§3.5 补系统通知结构：outcome 四种文本形态、投递参数、落库兜底与三处信息分工；
> 修订：v8　2026-12-20　小欧　二级字段口径：工具链/summary/产出物前后端均不截断，前端折叠可展开仅显示态；
>    浮层标题与三级 action 行同口径，基础行摘要前端不二次截断；§7.3 增不截断原则；
> 修订：v7　2026-12-20　小欧　设计核查整改：第 2/7/8 章逐行对照代码，补全目标态标注（started/heartbeat 子槽、ended runtime、base runtime 视图）、
>    订正现行态误述（artifacts 现行在采样链内、secondaryPayload 现行不存在、行名取 runtimePayload）、公共基键补 content、
>    工具链展示窗口方向列为开放项；
> 修订：v6　2026-12-19　小欧　双态标注整改：全文区分现行态（代码已落地）与目标态（迁移未落地），
>    保留目标结构章节不重写；硬错误修正（`task_id` 示例无前缀、键数表述、示例路径）；
>    `ended` 槽集单源化，以 §7.2.3 为唯一定义处；
> 修订：v5　2026-12-19　小欧　按北京老陈定案纯化章节分工：第 2–6 章只讲 base 一级技术说明，
>    原散落于其中的二级/三级字段口径、示例与承接表全部迁出（§2.1/§2.2/§2.3/§2.5/§2.7/§3.1/§3.4/
>    §4.1–§4.4/§5.1–§5.3/§6.1/§6.3），仅保留「另携 N 级槽，见第 7/8 章」指针句；
>    第 7 章为二级增量型说明、第 8 章为三级增量型说明，各自自含（迁入内容并入 §7.2，新增 §7.2.5）；
>    全文交叉引用同步改指。

> 修订：v4　2026-12-19　小欧　按北京老陈定案整改分级模型：
> ① 各级统一为「{runtime, result} 对称模子」：一级 base 的 runtime/result 形态直接推广到
>    二级（`secondary{runtime, result}`）与三级（`tertiary{runtime, result}` + `ref` 定位符），
>    取代 v3 的 `{live, final}` 双子槽与「tertiary 仅 ref」形态；键的时间语义由 schema 的
>    `slot: runtime|result` 声明（原 live→runtime、原 final→result，纯改名无语义变化）；
> ② 二级定性为「时刻快照信息」：与一级 runtime 同性质——查看时刻的即时可采集快照，
>    每拍覆盖、不累积，废 v3 的 live 滚动流表述；
> ③ 三级从「只发 ref」扩为「轻量增量 + ref」：`tertiary.runtime` 随心跳携带
>    `{step_count, latest_step}` 供右侧弹窗实时追加，全量明细仍只走 GET 拉取；
>    新增右侧左弹弹窗 UI 形态与渲染简化规则（第 8 章）；
> ④ 第 2–6 章为 base 一级已定案设计，主体不动，仅同步术语与允许槽集合；
>    二级/三级的前端时序、渲染与承接说明集中收归第 7、8 章。
> 修订：v3　2026-12-19　小欧　按全系统扩展性复审，将二级/三级升级为通用架构：
> ① 五主槽固化为 kind 无关的通用不变量，槽内容改为按 kind 注册的 schema（`SECONDARY_SCHEMA`），
>    校验门白名单 / Pydantic 子模型 / 前端承接映射全部由注册表单源派生并导入期断言守恒；
> ② `secondary` 结构化为双子槽 `{live, final}`：键的时间语义（每拍流 / 终态一次性）由结构本身表达，
>    不再靠文档约定某个键何时出现（`artifacts` 归 `final`）；
> ③ `tertiary` 泛化为机读定位符 `ref{provider, id}` + provider 注册表，新增 tool 的三级只需注册 provider 与读取口；
> ④ 新增后台 tool 的全部工作是三件事：注册 schema、提供采样器、（可选）注册三级 provider——
>    槽位、帧类型、通道、信封校验门结构、前端框架零改动（开闭原则）。
> 修订：v2　2026-12-19　小欧　按分级评审定案整改：
> ① 一级 base 维持不变，并明确「一级字段与 tool 参数挂钩，不要求跨 tool 逐键一致」；
> ② 二级、三级升格为 `payload` 内各自独立的主字段（`secondary` / `tertiary`），不再借用/混居于 `runtime` 槽；
> ③ 二级内部按流/终态分工拆分：「当前动作/LLM轮数/工具调用/工具链」为流子字段，「产出物」为终态子字段（自 `runtime` 迁出）；
> ④ 三级定位键 `sub_task_id` 以 `tertiary` 主字段下发（started 帧 + 快照），补齐三级读取链缺口。
> v1 旧模型（`runtime` 六条目混居、无独立二/三级槽）的沿革见本文 §2.7 注记；
> v3 的 `{live, final}` 双子槽与「tertiary 仅 ref」形态已被 v4 取代，术语映射为纯改名。
> 适用版本：以本地最新代码为准（backend FastAPI + frontend React/TS，开发目录 `F:\OmniAgentAs-01\backend`）
> 适用范围：子智能体（subagent）以**后台模式**（delegate 工具 `background=true`）运行时，后端经生命周期流下发的消息帧、运行态采样与终态结果的全部数据字段，以及前端主动拉取的 GET 端点出参字段。
> 依据文档：`[21]shell后台任务前端显示分析说明-小许-2026-12-11.md`、`[31]后台shell任务前后端信息交换技术设计规范说明-小欧-2026-12-18.md`（通道选型、信封总则与规范条文）

---

## 第 1 章　总则与定位

### 1.1 本文范围与依据

[21] 第 9 章给出 delegate 的帧与端点结构骨架，第 8 章给出 shell 的集中汇总基准。本文不再重复 shell 与 chat 的字段，只做 delegate 后台模式的一件事：**把每一个数据字段的键名、类型、是否带显示名、出现条件、生产者、前端读口逐项定死**，使后续任何字段增改都能按表核对、同步各守恒点。

需要先声明两个口径：

- **一切以代码为准（双态口径）**：凡本文与 [21] 的示例不一致处，以最新本地代码为准。本文 v4 起按「{runtime, result} 对称模子 + schema 注册」新契约书写；其中 `secondary` 槽已于 2026-12-20 落地（见第 7 章），`tertiary` 仍为目标态未落地。**现行态（代码已落地）**载体为：`payload` 三槽 `runtime`/`result`/`secondary`；delegate 一级 `runtime` 为 `{status, llm_call_count}` 两键（LLM轮数归 base，见 §2.7.2），`secondary.runtime` 为 `{current, tool_calls, tool_chain}` 三键、`secondary.result` 为 `{artifacts}`；`tertiary` 已落地三子槽分载体下发（started/快照 `ref`、心跳 `runtime`、终态 `result`，见第 8 章；`bgDelegateTertiary` 分区仍恒空，三级只经右侧弹窗呈现、不进浮层分区）。目标态见各章标注，落地进度见附录迁移清单勾选位。
- **只写 delegate 后台模式**：前台同步 delegate（`background=false` 或混合并行强制前台）是普通工具调用结果，不经本消息面，不在本文范围。sessions 三 GET 是前台 chat 台账读口，与 delegate 无关，仅在 §4.5 明确排除。

### 1.2 名词与键空间

| 名词 | 口径 |
|---|---|
| `kind` | 恒为 `delegate`（判别键，前端据此选子模型与渲染分支） |
| `delegate_id` | 本地任务 id，格式 `d-` + 12 位十六进制（`subagent_runner.py` 后台入口生成），**无 kind 前缀**；对外一切 `task_id` 字段都是这个值 |
| `sub_task_id` | 子 agent 执行身份 id，格式 `sub-{父task_id}-{agent_id}-{6位十六进制}`；三级 step 落库与查询键，经 `tertiary.ref{provider,id}` 下发（目标态，现行未下发；§2.2、§4.2、第 8 章） |
| `task_key` | 台账/路由内部复合键 `delegate:{delegate_id}`；快照与运行态对象**不下发**此键，前端按 `{kind}:{task_id}` 自行合成（`BgTaskView.taskKey`） |
| `owner_task_id` | 发起委托的父聊天任务 id |
| `session_id` | 归属会话 id；由分流前查得并传入登记，root 场景可为 `null` |
| 后台模式 | delegate 工具 `background=true` 且非混合并行时走 `_execute_background_delegate`：占配额 → 登记 Hub（`task_started`）→ 协程执行 → 立即向父返回 running 指针 → 完成后经 inbox 回灌父 LLM 并在 Hub 落终态。四类生命周期帧由此产生 |

配额与登记失败都没有帧：逻辑槽 `acquire_slot(KIND_DELEGATE)` 失败、或 `hub.register` 失败，都在登记之前直接返回工具错误（`background_quota_exceeded`），前端不建图标、错误只显示在工具行——与 shell 的无帧路径同构（[21] §8.3.5）。

### 1.3 消息面总览

delegate 后台模式的消息面与 shell 同构，只有两条通道加三个只读 GET（外加一个工具级停止命令作对照）：

| 通道/端点 | 方向 | 帧或响应 | 落库 | 前端消费口 |
|---|---|---|---|---|
| 内容流 `POST /chat/stream` 的工具结果 | 后→前 | 启动定位指针 `data{delegate_id}`（非帧，见 §2.6） | 随回合落库 | 工具行拼 `delegate:{id}` 找图标 |
| 生命周期流 `GET /chat/events` | 后→前 | `ready` / `ping`（传输层） | 否 | 游标播种/保活，不进业务 |
| 同上 | 后→前 | `task_started` | 是（`event_id>0`） | **唯一建视图帧**（`applyEvent`） |
| 同上 | 后→前 | `task_heartbeat` | 否（`event_id=0`） | `applyHeartbeat` 刷遥测 |
| 同上 | 后→前 | `task_status_changed` | 是 | 仅取消受理帧（见 §2.4） |
| 同上 | 后→前 | `task_ended` | 是 | 落终态 + 触发对账 |
| `GET /chat/bg-tasks` | 前→后拉 | 快照列表 | — | `reconcile` 对账建图 |
| `GET /chat/bg-tasks/{task_key}/current` | 前→后拉 | 单条运行态 `R` | — | 浮层打开边沿补帧 |
| `GET /chat/bg-tasks/{task_key}/result` | 前→后拉 | `R` + `payload.result`（终态另带 `secondary.result`） | — | shell输出区读尾部/摘要；delegate终态摘要经 ended/快照整槽承接进base输出结果行（面板不消费delegate，见 §5.2） |
| `POST /chat/bg-tasks/{task_key}/tool-cancel` | 前→后命令 | 停止回执 | — | 对照（§4.5），终态仍以帧为准 |

### 1.4 条目规则（全章通用）

所有展示与逻辑字段都住在条目表里，条目恒为 `{name?, value}`：

- `value` 必填（标量/数组/对象/null）；`name` 非空字符串即「可显示」，缺省或被剔除即「仅逻辑消费」。`name` 只决定是否显示，不限制读法——带名条目同样参与逻辑判定。
- 显示名、顺序、结构全部由后端组装；前端唯一通用规则是「遍历条目表，带 `name` 且 `value` 非空则渲染 `name: value`」（浮层显式读口除外，见 §5.2）。
- 同一事实只留一处：`status` 只在 `runtime`（机读码），结论只在 `result.summary`，产出物只在 `secondary.result`，互不复制。
- 键名稳定英文，不用纯数字键；同一键在它出现的帧与端点之间形状一致（不因通道而异）。


### 1.5 信封与 payload 五槽全景（一帧看全三级摆放）

先看整体：下面是一条 **`task_ended` 终态帧**的完整 JSON（终态帧是携带槽位最多的一帧），信封、事实键区、payload 五槽一次看全。二级/三级具体怎么放、每个子槽随哪类帧出现，全部以行内注释标明。

```json
{
  // ══════ 信封（封皮）：SSE data: 行外层，所有 tool 通用，零业务数据 ══════
  "event_id": 120,                            // 帧序号：>0 落库可回放；心跳帧恒 0 不落库
  "type": "task_ended",                       // 帧类型：四类业务帧之一（§2.1）
  "session_id": "sess-9f2c…",                 // 会话路由键
  "data": {                                   // ── 事实键区：EVENT_FACT_KEYS[type] 精确集，多一键少一键拒发 ──
    "kind": "delegate",                       // tool 种类（delegate / shell / …）
    "task_id": "d-1a2b3c4d5e6f",     // 本地 id，见 §1.2
    "owner_task_id": "task-01d8…",             // 父聊天任务 id（工具行定位）
    "state": "completed",                      // 生命周期状态
    "reason": "",                             // 终止原因（词表见 §3.3）
    "finished_at_iso": "2026-12-19T13:40:32.100+08:00",
    "payload": {                              // ══════ 变化信息只进这一个槽 ══════

      // ── 一级 result：终态结论（仅终态载体出现：终态帧/终态 /result/快照）──
      "result": {
        "summary":    { "name": "摘要",     "value": "结论全文" },
        "error_type": { "name": "错误类型", "value": "<仅失败时出现，成功帧无此键>" }
      },

      // ── 一级 runtime：运行遥测快照（心跳/拉取每拍覆盖；终态帧里是收尾终值）──
      "runtime": {
        "status": { "value": "completed" },
        "llm_call_count": { "name": "LLM轮数", "value": 6 }
      },   // status 机读码无 name；llm_call_count 带名供 base 行

      // ── 一级 label：仅 task_started 与快照携带（终态帧无此槽，此处注释示意）──
      // "label": { "agent": {…}, "description": {…}, "prompt": {…} },

      // ── 二级 secondary：{runtime, result} 对称模子 ──
      "secondary": {
        "runtime": {                          // 执行中快照：心跳/拉取每拍覆盖、不累积
          "current":        { "name": "当前动作", "value": { "type": "final", "tool": "", "summary": "完成" } },
          "tool_calls":     { "name": "工具调用", "value": 9 },
          "tool_chain":     { "name": "工具链",   "value": ["searchweb", "read"] }
        },
        "result": {                           // 终态一次性写入（仅终态载体出现）
          "artifacts": { "name": "产出物", "value": ["F:\\…\\示例报告.md"] }
        }
      },

      // ── 三级 tertiary（{runtime, result} 同模子 + ref 定位符；各载体只带其一子槽，终态帧只带 result）──
      "tertiary": {
        "runtime": {                          // 轻量增量：心跳每拍（终态帧无此子槽，注释示意）
          "step_count":  { "value": 14 },      // 累计步数（图标角标/追加判定）
          "latest_step": { "value": { "step": 14, "type": "action", "tool": "grep", "summary": "检索第7节…" } }
        },
        "result": {                           // 终态一次性写入（本帧携带的子槽）
          "step_count":    { "value": 14 },
          "final_summary": { "value": "产出 1 份报告，5 条全部整改" }
        },
        "ref": {                              // 定位符：仅 task_started 与快照（终态帧无此键，注释示意）
          "value": { "provider": "execution_steps", "id": "sub-task-01-explore-a1b2c3" }
        }                                     //   → GET /chat/execution/task/{id}/steps 拉全量明细
      }
    }
  }
}
```

读图要点：

| 层 | 槽/子槽 | 随哪些载体出现 | 时间语义 |
|---|---|---|---|
| 信封 | `event_id/type/session_id` | 每帧 | 纯路由，零业务 |
| 事实键区 | `kind/task_id/owner_task_id/state/reason/时间戳` | 每帧（按 type 精确集） | 外壳事实 |
| 一级 | `label` | `task_started`、快照 | 出生即定 |
| 一级 | `runtime` | 心跳、`/current`、`/result`、终态帧 | 每拍覆盖 |
| 一级 | `result` | 终态帧、终态 `/result`、快照 | 一次性写入 |
| 二级 | `secondary.runtime` | 心跳、`/current`、`/result`、终态帧 | 每拍覆盖 |
| 二级 | `secondary.result` | 终态帧、终态 `/result`、快照 | 一次性写入 |
| 三级 | `tertiary.runtime` | 心跳、`/current` | 每拍覆盖（轻量） |
| 三级 | `tertiary.result` | 终态帧 | 一次性写入 |
| 三级 | `tertiary.ref` | `task_started`、快照 | 出生即定 |
| 三级全量 | steps 明细 | 仅 GET 按需拉取 | 落库历史序列 |

现行 `task_ended` 槽集以 §7.2.3 为唯一定义（`secondary.runtime` 终值 + `secondary.result` 已落地，`tertiary.result` 同帧定稿）；现行态见 §1.1 对照块。各槽的判定依据、执法机制与演进规则概要见 §1.6。


### 1.6 分级模型概要说明（对 §1.5 全景各部分的展开）

本节对 §1.5 全景 JSON 里每个槽的判定依据、执法机制与演进规则逐一概要说明（共七项）：怎么判一级/二级/三级（第 1/2 项）、每级内部的 {runtime, result} 对称模子（第 3 项）、键集由 schema 注册表单源派生（第 4 项）、三级的轻量增量与 ref 定位符（第 5 项）、演进兼容（第 6 项）、边界纪律（第 7 项）。

给前端的信息分三级（出处：[11]§3.2 信息模型与浮层组件既有结构），三把尺子依次判：①所有后台工具都有、且用户查询时必显的基本信息 → 一级 base，不参与「挑不挑」；②不是一级、但是 tool 特有的轻量聚合、一屏能看完 → 二级；③原始全过程、体量大、必须展开详情才看 → 三级。后端按能力供数（base 必给、二/三级该 tool 支持才有），前端按拿到的层级叠加显示。

**设计总原则：槽位是 kind 无关的通用不变量，内容是按 kind 注册的 schema。**
新增任何后台 tool，不改槽、不改帧类型、不改通道、不改信封结构、不改前端框架——只做三件事：注册 schema、提供采样器、（可选）注册三级 provider。这是本模型的开闭原则落点，也是二级/三级方案对全系统的承诺。

**（1）五级主槽（通用不变量）。** `payload` 内的主槽按分级一一对应，前后端只认一张规则表：

```json
"payload": {
  "label":     { "…一级档案条目（仅 started/快照）…" },
  "runtime":   { "…一级运行遥测（机读快照，每拍覆盖）…" },
  "result":    { "…一级终态结论（一次性写入）…" },
  "secondary": { "…二级 {runtime, result}（与一级同模子）…" },
  "tertiary":  { "…三级 {runtime, result} + ref 定位符…" }
}
```

| 主槽 | 归级 | 出现通道 | delegate 内容 |
|---|---|---|---|
| `label` | 一级 | `task_started`、快照 `items[]` | `agent` / `description` / `prompt`（带名） |
| `runtime` | 一级 | 心跳、`/current`、`/result`、`task_ended` | `status`（机读，无 name）+ `llm_call_count`（带名，base行） |
| `result` | 一级 | `task_ended`、`/result`、快照 `items[]` | `summary`（带名）+ `error_type`（仅失败） |
| `secondary` | 二级 | 心跳、`/current`、`/result`、`task_ended`（`result` 子槽仅终态载体） | `{runtime: 三键快照, result: artifacts}` |
| `tertiary` | 三级 | 心跳（`runtime` 轻量）、`task_started` 与快照（`ref`）、`task_ended`（`result`）（三子槽分载体出现） | `{runtime: {step_count, latest_step}, result: {step_count, final_summary}, ref{provider, id}}` |

槽的缺席语义统一：某 tool 无该级能力 → 槽整个不出现（shell 无 `secondary`/`tertiary`），前端按「有则叠加显示」处理，不画空分区、不造假。

**（2）一级的「统一」在槽位契约，不在逐键一致。** 一级 base 维持不变；`label` 条目直接挂在各 tool 的启动参数上——shell 是 `command`/`shell_type`/`cwd`，delegate 是 `agent`/`description`/`prompt`（含执行规范 `prompt`，它是用户发起委托的输入说明，与 shell 命令明细同性质，属一级基础行，不降级）。最终状态、结果、耗时永远在一级。

**（3）{runtime, result} 对称模子：时间语义结构化。** v4 起每一级内部——一级 base 自身、`secondary`、`tertiary`——统一按两个子槽组织：

```json
"secondary": {
  "runtime": { "…执行中的时刻快照，随心跳/拉取每拍覆盖、不累积…" },
  "result":  { "…终态一次性写入的事实，只在终态载体出现…" }
}
```

- `runtime` 随心跳、`/current` 每拍携带（`tertiary.runtime` 目标态同为每拍携带的轻量增量，现行未下发）；`result` 只在终态载体出现（终态帧、终态 `/result`、快照 `items[]`），运行期不携带 `result` 子槽键。
- 每个键归哪个子槽，不靠实现临时决定、也不靠文档约定，而由 schema 的 `slot: runtime|result` 声明——**键的时间语义是 schema 的一部分**，新增键时必须显式选择，从结构上杜绝「产出物式的归层争议」重演。
- 对称模子的收益：一级/二级/三级共用同一对时间语义（执行中=runtime、执行完=result），前端解包、校验门、快照投影只认这一对子槽名，新增 tool 零额外心智成本。

**（4）schema 注册表：单源派生一切执法点。** 每个 kind 的二级内容在 `SECONDARY_SCHEMA[kind]` 注册一次（三级内容同法在 `TERTIARY_SCHEMA[kind]` 注册）：

```python
SECONDARY_SCHEMA["delegate"] = {
  "current":        {"slot": "runtime", "name": "当前动作", "type": "dict|null", "nested": {"type", "tool", "summary"}},
  "tool_calls":     {"slot": "runtime", "name": "工具调用", "type": "int"},
  "tool_chain":     {"slot": "runtime", "name": "工具链",  "type": "list[str]"},
  "artifacts":      {"slot": "result", "name": "产出物",  "type": "list[str]"},
}
TERTIARY_SCHEMA["delegate"] = {
  "step_count":    {"slot": "runtime", "type": "int"},
  "latest_step":   {"slot": "runtime", "type": "dict|null", "nested": {"step", "type", "tool", "summary"}},
  "final_summary": {"slot": "result",  "type": "str"},
}
```

校验门白名单、Pydantic 子模型（`extra="forbid"`）、前端契约对账键集均由该注册表**单源派生**并在导入期断言守恒（前端行序与 mono/joiner 等显示提示由 kind 专属 builder 按键集组装，非自动派生渲染）；未注册的 kind 无 secondary/tertiary（缺席语义）。新增 tool 的二级 = 写一段 schema + 一个采样器，三级另加一段 schema 与轻量采样项，通道/帧/端点/前端组件零改动。

**（5）`tertiary`：轻量增量 + 定位符 `ref` + provider 注册表。** 三级是「内容在别处、按需拉取」的级别，v4 起槽内为「{runtime, result} 同模子 + ref」三部分：

```json
"tertiary": {
  "runtime": { "step_count":  { "value": 14 },
               "latest_step": { "value": { "step": 14, "type": "action", "tool": "grep", "summary": "…" } } },
  "result":  { "step_count":    { "value": 14 },
               "final_summary": { "value": "…终态小结…" } },
  "ref":     { "value": { "provider": "execution_steps", "id": "sub-task-01-explore-a1b2c3" } }
}
```

- `ref` 无 name（纯逻辑消费），出生即定、终生不变，只随 `task_started` 与快照下发、不进心跳——身份定位不是遥测。
- `runtime` 是轻量增量（`step_count` 累计步数 + `latest_step` 最近一步四键小对象），随心跳每拍携带，供前端三级弹窗实时追加（第 8 章）；**它只是最新一步的投影，绝不携带全量 steps**。
- `result` 终态一次性写入（累计步数定稿 + 终态小结），只随终态载体出现。
- 全量明细只走 GET：`provider` 注册表把提供者类型映射到读取口：`execution_steps` → `GET /chat/execution/task/{id}/steps`；未来 tool 可注册 `log_file`（shell 输出文件回放）、`artifact_bundle` 等 provider 与对应读取口，前端弹窗按 `provider` 分派渲染器——**新增 provider 不动任何既有 provider 与通道**。
- 无三级能力的 tool：`tertiary` 槽整个缺席，前端不渲染弹窗入口。

**（6）演进与兼容规则。** 增键即扩展：在 schema 增一个 `runtime`/`result` 键是唯一变更点，前端对未知键按通用条目规则兜底渲染、旧版前端不崩；禁改既有键的语义与槽归属；废弃键先停发、后除名。前端框架零 per-kind 分支：二级区 = 按 schema 声明顺序遍历渲染，三级 = 按 provider 分派（目标态）。

**（7）边界纪律（沿用 [11] 层级边界表）。** 一个值只归一层：最终状态/结果/耗时永远在一级、不当二级候选；整条 step 只归三级（全量走 GET），调用链只是从 step 抽出的摘要、归 `secondary.runtime`；`accumulated_usage`（token 四层）、模型/provider、`retry_count`、`tool_stats`（与调用链重复）等重复或诊断字段不进二/三级的下发槽——它们已躺在三级 `final` 类型步的落库数据里，弹窗展开即可见，不为它们新开任何通道。

---

## 第 2 章　[base 一级]后端消息帧字段（SSE `/chat/events`）

### 2.1 信封与事实键白名单

每帧是 SSE `data:` 行的外层信封 `{event_id, type, session_id, data}`（全景见 §1.5）。`data` 内事实键须与 `EVENT_FACT_KEYS[type]` **精确相等**（`task_constant.py` 单源，多一键少一键拒发且不分配 `event_id`），心跳另允许控制面键 `heartbeat_interval_s`/`hb_seq`（`EVENT_CONTROL_KEYS`）。变化信息只进 `data.payload` 一个槽；各帧 `payload` 的 base 主槽集按 §1.6 模型执法：`task_started` 恰含 `{label}`、`task_status_changed` 恒为 `null`、`task_heartbeat` base 恰含 `{runtime}`（delegate 另并列 `secondary`）、`task_ended` base 恰含 `{result, runtime}`（delegate 另并列 `secondary` 双子槽）；shell 无 `secondary`，与 delegate 的差异见各章注记。delegate 的 `payload` 现行并列携带二级槽 `secondary`（心跳/拉取仅 `runtime` 子槽、终态帧与终态 `/result` 另带 `result` 子槽，见 §7.2.3）与三级槽 `tertiary`（started/快照带 `ref`、心跳/拉取带 `runtime`、终态带 `result`，见第 8 章）；第 2–6 章只讲 base 槽，二/三级口径集中见第 7、8 章。

delegate 涉及的四类业务帧事实键：

| 帧 `type` | `data` 事实键（精确集） | `payload` | `event_id` |
|---|---|---|---|
| `task_started` | `kind, task_id, owner_task_id, state, started_at_iso, heartbeat_interval_s, payload` | `{label}`（delegate 现行另附 `tertiary.ref`，见第 8 章） | >0，落库回放 |
| `task_status_changed` | `kind, task_id, owner_task_id, state, payload` | 恒 `null` | >0，落库回放 |
| `task_heartbeat` | `task_id, kind, owner_task_id, session_id, state, elapsed_s, payload`（+控制面 `heartbeat_interval_s`、`hb_seq`） | `{runtime}`（delegate 现行另并列 `secondary.runtime` 与 `tertiary.runtime`，见第 7/8 章） | 0，不落库不回放 |
| `task_ended` | `kind, task_id, owner_task_id, state, reason, finished_at_iso, payload` | `{result, runtime}`（delegate 现行另带 `secondary` 双子槽与 `tertiary.result` 终值，槽集见 §7.2.3） | >0，落库回放 |

同一条 `/chat/events` 连接上还有两帧**传输层帧**（与 shell 完全共用、与 kind 无关、不携带任何任务字段），先单独讲清：它们回答「这条连接还活着吗、游标到哪了」，不回答「哪个任务怎么样了」。

#### 2.1.1 `ready`：建连首帧（游标播种 + 触发对账）

```json
{ "event_id": 0, "type": "ready", "session_id": null, "data": { "max_event_id": 12345 } }
```

| 键 | 值 | 口径 |
|---|---|---|
| `event_id` | 恒 `0` | 不占全局游标（心跳同为 0，但语义不同：ready 是握手，心跳是遥测） |
| `type` | 恒 `ready` | 非业务事件，前端收到后只做两件事、不分发给业务消费者 |
| `session_id` | 恒 `null` | 全局连接帧，不属于任何会话 |
| `data.max_event_id` | 库内最大事件 id | 前端据此定历史回放丢弃界并落盘游标；游标越界（库被重置）时归零 |

何时出现：每次建立 `/chat/events` 连接的第一帧，由 SSE 端点路由直接构造写帧，不经 EventBus 信封校验门。与 delegate 的关系只有一条：**started 丢失时的收口靠它**——ready 到达同时触发一次快照对账（`reconcile()` 拉 §4.2 快照），图标在对账时补建。所以 delegate 任务若建连后迟迟没图标，先看这一拍的对账，而不是看心跳。

#### 2.1.2 `ping`：保活帧（防代理切流 + 维持通道健康判定）

```json
{ "event_id": -1, "type": "ping", "session_id": null, "data": {} }
```

| 键 | 值 | 口径 |
|---|---|---|
| `event_id` | 恒 `-1` | 连游标都不参与，唯一为负值的下发帧 |
| `type` | 恒 `ping` | 非业务事件，前端只刷新「最近收帧时刻」即返回 |
| `session_id` / `data` | `null` / `{}` | 无任何载荷 |

何时出现：端点心跳泵每 20s 直接塞入订阅队列，不经 EventBus、不落库、不回放；同时让服务端主循环的阻塞等待有机会检测半开连接。与 delegate 的关系同样只有一条：**通道健康判定（45s 窗口内收到过任何帧）决定要不要标疑似失联**——ping 断了就等重连对账，不拿它误标 delegate 失联。

与心跳混淆的红线（数值同为默认 20s，极易认错）：`ping` 保的是**连接**（无任务字段、不进业务消费者），`task_heartbeat` 保的是**任务遥测**（带 `payload`，按 `hb_seq` 去重，§2.3）；心跳停发而 ping 正常时，任务会被判失联但通道仍标健康；ping 停发而心跳正常时，两者同断（同在一条连接上），前端先走假死重连。

### 2.2 `task_started`（出生帧，只有这帧能让前端建出图标）

```json
{
  "kind": "delegate",
  "task_id": "d-9f2c41ab7e03",
  "owner_task_id": "task-父聊天任务",
  "state": "running",
  "started_at_iso": "2026-12-19T10:00:00",
  "heartbeat_interval_s": 20,
  "payload": {
    "label": {
      "agent":       { "name": "类型", "value": "探索顾问" },
      "description": { "name": "描述", "value": "委托描述（全文）" },
      "prompt":      { "name": "说明", "value": "执行规范（全文）" }
    }
  }
}
```

逐字段口径：

| 键 | 类型 | 出现 | 生产者与口径 |
|---|---|---|---|
| `kind` | str | 恒有 | 恒 `delegate` |
| `task_id` | str | 恒有 | 即 `delegate_id`（无前缀本地 id） |
| `owner_task_id` | str | 恒有 | 父聊天任务 id |
| `state` | str | 恒有 | 登记即 `running`；缺此键前端视为契约违约不建视图 |
| `started_at_iso` | str | 恒有 | 登记时刻 ISO 串 |
| `heartbeat_interval_s` | number | 恒有 | 配置 `tuning.task_hub.heartbeat_interval_s`，缺省 20、低于 2 回落缺省 20（2 为合法门槛非钳制值）；前端据此算失联阈值（3 拍） |
| `payload.label.agent` | 条目 | 恒有 | `name=类型`，`value` = `BUILTIN_AGENT_NAMES[config.agent_id]` 中文显示名（未知类型回落 `agent_id` 原样） |
| `payload.label.description` | 条目 | 恒有 | `name=描述`，`value` = 委托描述全文（后端不截断，前端折叠可展开） |
| `payload.label.prompt` | 条目 | 恒有 | `name=说明`，`value` = 执行规范全文（后端不截断；一级基础行，见 §1.6 第 2 项；与父任务 delegate tool_call 参数同源，前端折叠可展开） |
| `payload.tertiary.ref` | 对象 | 恒有（delegate） | 三级定位槽（`{provider, id}` 机读定位符，无 name），字段口径与消费见第 8 章（§8.2.2/§8.2.3）；本帧 `tertiary` 仅含 `ref` 一键（子 agent 尚未产步） |

生产点：`_delegate_label`（`app/services/agent/subagent_runner.py`）组装 label 三条目；`tertiary.ref` 由后台入口预生成 `sub_task_id` 后在登记处注入（与快照投影同源，见第 8 章），经台账 `event_fields[EVENT_TASK_STARTED]` 一并注入，`register` 成功后播报；同一份条目表落 `TaskRecord.label` 与公开投影，供快照复用（与本帧同源同形）。不下发 `context`（只宜进键名列表）、`background`（后台模式恒 true，无信息量）、独立 `delegate_id` 双写键（定位已在外壳 `task_id`）。

started 结构的显示与体积口径：`label` 三条目后端均不截断（`description`/`prompt` 全文），前端折叠短显、可展开全文（不截断原则见 §7.3）；代价是 started 帧与 `/bg-tasks` 快照每项都携带 `prompt` 全文，按完整性优先接受；若日后需压缩，应新增引用型字段而不是回退截断。

前端消费：`bgTasksStore.applyEvent` 的**唯一能新建视图**的帧；重复 started 已有视图则直接忽略本帧、绝不冲掉已有遥测；`label` 经 `labelEntries` 解包，`description.value` 为主文本。`payload.tertiary.ref` 的承接与消费见第 8 章（§8.5）。

### 2.3 `task_heartbeat`（运行期常态帧，携带 base runtime 快照）

```json
{
  "kind": "delegate",
  "task_id": "d-9f2c41ab7e03",
  "owner_task_id": "task-父聊天任务",
  "session_id": "s1",
  "state": "running",
  "elapsed_s": 62.3,
  "heartbeat_interval_s": 20,
  "hb_seq": 3,
  "payload": {
    "runtime": {
      "status": { "value": "running" },
      "llm_call_count": { "name": "LLM轮数", "value": 3 }
    },
    "secondary": {
      "runtime": {
        "current": { "name": "当前动作", "value": { "type": "action", "tool": "read", "summary": "…" } },
        "tool_calls": { "name": "工具调用", "value": 2 },
        "tool_chain": { "name": "工具链", "value": ["searchweb", "read"] }
      }
    },
    "tertiary": {
      "runtime": {
        "step_count": { "value": 5 },
        "latest_step": { "value": { "step": 2, "type": "action", "tool": "read", "summary": "…" } }
      }
    }
  }
}
```

外壳逐字段口径（`runtime` 槽条目见 §2.7，`secondary` 子槽见第 7 章）：

| 键 | 类型 | 出现 | 口径 |
|---|---|---|---|
| `task_id` / `kind` / `owner_task_id` / `session_id` | str | 恒有 | 身份四件套；`session_id` 在 `data` 与信封重复（HTTP 无信封，R 对象须自含） |
| `state` | str | 恒有 | 采样时刻的台账状态，运行期恒 `running` |
| `elapsed_s` | number | 恒有 | 任务自身耗时（登记到采样时刻），一位小数；终态以 `finished_at` 截止冻结 |
| `heartbeat_interval_s` | number | 控制面键 | 同 started；配置热更后随下一拍即时生效 |
| `hb_seq` | int | 仅 SSE | 已发射拍数，由发射层在采样后递增附加，失败拍也推进（防去重误判停滞）；不进任何 HTTP 响应 |
| `payload` | object | 恒有 | delegate 恒为 `{runtime, secondary.runtime, tertiary.runtime}`（键恒在）；从未成功采样时为 `null`，采样失败保留上一份成功快照（§2.7.3）。三级轻量增量（步数+最新步）同帧并列，见第 7/8 章 |

节拍与消费：登记时首拍相位设为 `now + random.uniform(0, 间隔)` 抖开同批任务；之后默认每 20s 一拍（`event_id=0` 可再生，不落库、不占游标、不回放，丢一拍下拍自愈）。前端按 `(taskKey, hb_seq)` 去重并守单调，更新 `hbSeq/elapsedS/payload/heartbeatIntervalS/lastBeatAt` 并清 `stale`；**不新建视图**；终态视图不再消费心跳，迟到旧拍按序号直接丢弃。

### 2.4 `task_status_changed`（delegate 只有取消受理一种实际形态）

```json
{
  "kind": "delegate",
  "task_id": "d-9f2c41ab7e03",
  "owner_task_id": "task-父聊天任务",
  "state": "cancelled",
  "payload": null
}
```

- 键集恒定：`kind/task_id/owner_task_id/state/payload`，`payload` 恒 `null`，无 `reason`/`finished_at_iso`/`result` 等。
- delegate 记录 `can_pause` 缺省 false：运行期**不会**因暂停/恢复发此帧（`running↔paused` 只属于 chat）。本帧对 delegate 的唯一实际形态是取消受理预告 `state="cancelled"`（`hub.cancel` 先行播报、台账仍是 running），权威终态以随后的 `task_ended` 为准（§3.4 的取消终局）。
- `event_id>0` 落库可回放；前端只更新已存在视图的 `state`，未知任务直接忽略、绝不新建。

### 2.5 `task_ended`（终态帧，外壳口径）

```json
{
  "kind": "delegate",
  "task_id": "d-9f2c41ab7e03",
  "owner_task_id": "task-父聊天任务",
  "state": "completed",
  "reason": "",
  "finished_at_iso": "2026-12-19T10:05:00",
  "payload": {
    // ended 另附 secondary 双子槽终值，见 §7.2.3 唯一定义（tertiary.result 目标态未落地）
    "result": {
      "summary": { "name": "摘要", "value": "已汇总 3 份资料" }
    },
    "runtime": {
      "status": { "value": "completed" },
      "llm_call_count": { "name": "LLM轮数", "value": 6 }
    },
    "secondary": {
      "runtime": { "current": { "name": "当前动作", "value": { "type": "final", "tool": "", "summary": "完成" } }, "tool_calls": { "name": "工具调用", "value": 9 }, "tool_chain": { "name": "工具链", "value": ["searchweb", "read"] } },
      "result": { "artifacts": { "name": "产出物", "value": ["报告.md"] } }
    }
  }
}
```

外壳逐字段口径（`runtime`/`result` 两槽内条目见 §2.7 与第 3 章）：

| 键 | 类型 | 出现 | 口径 |
|---|---|---|---|
| `kind` / `task_id` / `owner_task_id` | str | 恒有 | 身份三件套 |
| `state` | str | 恒有 | `completed` / `failed` / `cancelled`（生命周期词表，非 tool 三态） |
| `reason` | str | 恒有 | 成功为 `""`；失败为 `timeout`（细分错误类型为 timeout 时）或 `error`（其余业务失败与异常路径）；取消收敛为 `""`/`killed`/`error`（组合矩阵见 §3.3） |
| `finished_at_iso` | str | 恒有 | 终态时刻 ISO 串 |
| `payload.result` | 条目表 | 恒有 | delegate 只两键：`summary` 恒有、`error_type` 仅失败（第 3 章） |
| `payload.runtime` | 条目表或 null | 键恒在 | 现行 `status`+`llm_call_count` 两项（终态收尾回填子 agent 最终相位与轮数终值，见 §2.7.3），采不到保留最近快照，从未成功采样才为 `null` |
| `payload.secondary` / `payload.tertiary` | 条目表或 null | delegate恒在 | `task_ended` 另带 `secondary.runtime` 终值与 `secondary.result` 及 `tertiary.result` 定稿，与一级收尾快照并存，槽集以 §7.2.3 为唯一定义 |

生产路径三条、形状一份：正常完成/失败由后台协程 `finally` 中 `hub.finish` 落定（取消路径跳过 finish）；取消由看护 `_converge` 收敛；对账孤儿（执行体已退出未回报）由周期对账 `_converge` 收敛，差别只在 `reason`。前端收到后一次解包 base 槽写终态与结果（二/三级终态子槽见第 7/8 章），并立即触发一次全量快照对账。

### 2.6 内容流中的 delegate 启动工具结果（定位指针，非生命周期帧）

术语先行对齐（沿 [21] §2.1 与后端 `chat_routes.py` 的既有口径，不另造词）：

- **内容流**：`/chat/stream/{task_id}` 会话内容流——即父任务（chat）回合的执行流（thought/action/observation 等步骤帧走这条通道），与 `/chat/events` 生命周期流职责正交；
- **本节对象**：父任务在内容流中调用 delegate 工具（`background=true`）那一轮 FC 轮的 **tool result 消息**。它**不是 subagent 内部 loop 的步**：子 agent 的 loop 在后台协程内运行，其内部步骤不进内容流，只经采样进心跳 `secondary`（§7.2）、按子任务 id 落库（第 8 章）；
- **定位指针**：该 tool result 的 `data{delegate_id}`——只定位台账记录，不承载状态机（同 shell 启动工具结果的 `{shell_id, output_file}`）；
- 它与 §2.1.1/§2.1.2 的 `ready`/`ping` **没有对应关系**：那两帧是 `/chat/events` 连接层帧，本节是内容流中的 tool result 消息。

该 tool result 的 `data` 只带这一个键：

```json
{ "data": { "delegate_id": "d-9f2c41ab7e03" } }
```

外层仍是工具三态信封 `{code, data, message}` + `llm_data{summary, action, status{exec_code, message, hint}, duration_ms}`：成功启动时 `summary` 为短状态句、`status.hint` 承载行为约束（完成后自动通知、不要轮询或重复执行、继续不重叠工作或告知用户后结束本轮），`data` 只留 `delegate_id` 一键。

与 started 帧的关系是**两通道竞态**：内容流定位指针与生命周期流 `task_started` 分属两条独立通道，谁先到前端不保证；工具行拿到 `delegate_id` 后拼 `delegate:{id}` 键找顶栏图标，找不到（started 未到）就等快照对账补建，不自行造视图。

---

### 2.7 `runtime` 槽条目（base 一级运行采样，`payload` 的流）

> 沿革注记：v1 曾为 `runtime` 六条目混居模型（二级展示键与 `artifacts` 混居于此槽）；v2 起按归级拆槽——`runtime` 收敛为 `status`+`llm_call_count` 两键（LLM轮数归一级），其余二级键迁 `secondary` 槽（见第 7 章）。旧瞬时帧（心跳不落库）无历史包袱；文档与排查以本模型为准。

`runtime` 是 `{name?, value}` 条目表、「每拍覆盖」的时刻快照——一级机读快照（相位判定、状态行后子任务行与 LLM轮数行数据源）。采样器同时产出二级展示快照与三级轻量增量（同一条采样链，第 7/8 章），本节只讲 base 的 `runtime` 槽。

#### 2.7.1 结构位置与载体

采样器只生产这一份条目表，**不从属于任何一帧**；Hub 在四个载体调用它，结果放进同一路径（心跳只是周期性发送当前快照的载体之一）。本节只讲 base 的 `runtime` 槽——同一采样链在 delegate 上还并列产出 `secondary` 槽（第 7 章；`tertiary` 目标态见第 8 章）：

```json
"payload": {
  "runtime": { "status": { "value": "running" },
  "llm_call_count": { "name": "LLM轮数", "value": 6 } }
}

// ① SSE 心跳帧：信封.data.payload.runtime（event_id=0，见 §2.3）
// ② GET /current 与 GET /result 响应：data.payload.runtime
//    （无 SSE 信封，data 即运行态对象 R；/result 在同级另有 result 槽，见第 3 章）
// ③ task_ended 帧：data.payload.{result, runtime}（见 §2.5）
// ④ GET /bg-tasks 快照：不带 runtime（锁内纯内存投影，不采样，§4.2）
```

#### 2.7.2 字段总表（base 一级）

```json
"runtime": { "status": { "value": "running" }, "llm_call_count": { "name": "LLM轮数", "value": 6 } }
```

| 键 | 带 `name` | `value` 类型 | 出现条件 | 一句话口径 |
|---|---|---|---|---|
| `status` | **无** | str | 恒有 | 子 agent 内部状态机位（机读码，见 §2.7.4）；一级子任务行数据源 |
| `llm_call_count` | 有（`LLM轮数`） | int | 恒有 | 已发生的 LLM 调用轮次；一级 base 行「LLM轮数」数据源（不属二级，见 §7.1） |

二级四键（`current`/`tool_calls`/`tool_chain`/`artifacts`）的字段总表与读表注意（含 `current.value` 可为 null、缺键保留旧值、`artifacts` 时机未到与无产出的区分）整体迁至第 7 章（§7.1/§7.2），本节不再列。§2.7.2 表即现行 base 视图（`runtime` = `{status, llm_call_count}`）；`secondary` 三运行键见 §2.7.3。

#### 2.7.3 采样生产与净化（谁采、怎么采、采不到怎么办）

**谁生产、怎么调用。** 生产者只有一个：`sample_delegate_runtime`（`app/services/task/subagent_step_reader.py`）。后台入口把它注册为台账的采样回调 `rec.sample`，并持有增量游标 `{"i", "seen", "chain", "last"}` 与采样锁——每拍只处理游标之后的新步骤，不全量重扫。四个载体通道调用的是同一条链：`Hub._runtime_state(rec)` → `rec.sample()` → `sample_delegate_runtime(子 agent, cursor)` → 净化（见下）。差别仅在触发方：心跳由心跳循环到期触发（额外附加 `hb_seq`），`/current`、`/result` 由 GET 请求现场触发，终态帧由 `finish`/`_converge` 在落终态前收尾再采一次。base 视角下采样器产 `status` 与 `llm_call_count` 两键（同属一级 runtime）；同一调用另产出二级三键（第 7 章），`artifacts` 由 finish 一次性组装（§7.2.1）。现行采样器实际产出五键（`status`/`llm_call_count` + 二级三项），不产 `artifacts`。

**采完先净化，再上路。** 结果经 Hub 按键集分区后净化：一级 `runtime`（`{status, llm_call_count}`）走 `_sanitize_runtime_payload`，二级 `secondary.runtime`（三键）走 `_sanitize_secondary_runtime`，均由 `SECONDARY_SCHEMA` 单源派生白名单执法。白名单执法口径：键集（未知键剔除并记 error）、类型表（错型字段单剔、合法字段保留）、带名白名单（`llm_call_count` 与二级键可带名，`status` 即使采样器带了名也会被剥）。

**采不到时保留什么。** 采样器返回 None（子 agent 尚未建出/已回收）或抛异常时，`_runtime_state` 不覆盖台账上的最近快照：`runtime` 保留最近一次成功采样，**从未成功过才为 `null`**。终态落定后 `rec.sample` 被断开（置 None），此后 `/current` 不再采样、只返回保留的最后快照。前端同理以末次成功采样显示，不画假数据。

#### 2.7.4 `status` 状态码单独口径

`status` 是机读码，注意新旧口径。 现行口径取 `AgentStatus.value` 短名；前端浮层映射词表为 `idle` 空闲、`thinking` 思考中、`executing` 执行中、`completed` 已完成、`failed` 失败、`cancelled` 已取消、`retrying` 重试中、`suspended` 已暂停，未知值原样透出。最后分清它与外壳 `state`：`state` 是后台任务生命周期（`running`/三终态，台账事实），`status` 是子 agent 内部相位（如 `thinking`/`executing` 同属 `state=running`）；前端状态行以 `state` 为准，`status` 与外层不一致时在其后单独成一级子任务行（§5.2）。

---

## 第 3 章　[base一级+tool通知消息]`result` 终态条目逐字段

本章只讲 `payload` 的 **`result` 槽**：任务终了时写入的一次性事实，只有两个键（`summary`、`error_type`）。它与 §2.7 的 runtime 流槽的分工在 §2.7 开头已对照：`result` 由 adapter 在 `finish` 时写入台账 `rec.result`、落定后不变，运行期只是登记缺省空条目。本章顺序固定为：§3.1 结构位置（JSON）→ §3.2 字段总表 → §3.3 组合矩阵 → §3.4 缺省与取消终局 → §3.5 系统通知。

再强调一遍最易混的点：**本章内容不是采样得来的**——「采样」只指 §2.7 流槽的 `rec.sample` 回调（运行中反复现采）；`result` 是子 agent 运行结束后由 adapter 把执行返回值**组装**成条目、经 `finish` 一次性写入的。终态帧里与它同级的 `runtime` 快照才是收尾采样（二/三级槽见第 7/8 章），来源不同，不要混为一谈。

### 3.1 结构位置：两个键住在三个位置，层级各不相同

```json
// 位置一：task_ended 帧（event_id>0）—— data.payload.result，adapter 经 finish 写入的终态真值
{ "event_id": 20, "type": "task_ended", "session_id": "s1",
  "data": { "kind": "delegate", "task_id": "d-…", "owner_task_id": "…",
            "state": "completed", "reason": "", "finished_at_iso": "…",
            "payload": { "result":  { "summary":    { "name": "摘要", "value": "结论全文" },
                                      "error_type": { "name": "错误类型", "value": "<仅失败时出现>" } },
                         "runtime": { "status": { "value": "completed" }, "llm_call_count": { "name": "LLM轮数", "value": 6 } } } } }

// 位置二：GET /result 响应 —— data.payload.result，与位置一同形同源（台账 result 条目表并入）
//   运行期调用时只有缺省空条目 summary:{name:"摘要",value:""}，不得以「有 result」判终态（§3.4）。

// 位置三：GET /bg-tasks 快照项 —— data.items[].result，台账公开投影直挂项内，没有 payload 这一层
{ "success": true, "message": "ok",
  "data": { "count": 1, "metrics": null,
            "items": [ { "task_id": "d-…", "kind": "delegate", "owner_task_id": "…",
                         "session_id": "s1", "label": { "…三条目，见 §2.2…" },
                         "state": "completed", "reason": "", "started_at_iso": "…",
                         "finished_at_iso": "…",
                         "result": { "summary":    { "name": "摘要", "value": "结论全文" },
                                     "error_type": { "name": "错误类型", "value": "<仅失败时出现>" } } ] } }
```

不在场的两个通道同样定死：**心跳帧与 `GET /current` 都不带一级 `result` 槽**（心跳 `payload` 的 base 槽只有 `runtime`）。所以终态结论的到达路径只有两条：终态帧直达、断线后快照对账补齐（delegate 不经面板拉 `/result`，见 §5.2/§5.3 通道矩阵）。

### 3.2 字段总表（两个键一次列全）

| 键 | 带 `name` | `value` 类型 | 出现条件 | 口径 |
|---|---|---|---|---|
| `summary` | 有（`摘要`，缺省与真值同名单源） | str | 恒有；运行期/取消为缺省空条目 `{name:"摘要", value:""}` | 子 agent 结论原文全文（见下） |
| `error_type` | 有（`错误类型`） | str | **仅失败时出现**（成功与取消无此键，不留空值占位） | 细分错误类型（见下），不是 Hub 治理词 `reason` |

逐键说明：

- **`summary.value` 怎么来的**：后台协程执行返回后计算 `_result_summary`（业务路径与回灌父 LLM 的 inbox 全文同源——两处均存全文、不截断；inbox 的超长保尾是其独立一层兜底）。正常返回时：成功取结果正文，失败取正文（缺则错误消息，再缺则 message），全文原样写入。未捕获异常路径不取文本，`value` 留空串——异常信息只进 `error_type` 类名与 inbox outcome（矩阵见 §3.3）。另注意与 shell 的 `summary` 不同：shell 是固定结论词表（执行完成/失败/超时…），delegate 是**结论原文**，每任务内容不同，前端不得按词表匹配它做判断。
- **`error_type.value` 怎么来的**：业务失败取执行结果的结构化 `error_type`（缺则 `reason`，再缺则字面 `error`）；未捕获异常取异常类名（如 `TimeoutError`）。它只进 `result` 条目做保真透传，不污染 Hub 治理用的 `reason` 词表——`reason` 只认 `"" / timeout / oversize / killed / error` 五值，delegate 实际产出 `""`/`timeout`/`error`（取消终局另有 `killed`），不出现 `oversize`。

### 3.3 组合矩阵：四种结局下四个键各是什么

| 键 | 成功 | 业务失败 | 异常失败 | 取消终局 |
|---|---|---|---|---|
| `state`（外壳） | `completed` | `failed` | `failed` | `cancelled` |
| `reason`（外壳） | `""` | `error_type=timeout` 时 `timeout`，其余 `error` | `error` | `""`（按时退出）/ `killed`（看护超时）/ `error`（对账孤儿收敛） |
| `result.summary` | 有（结论全文） | 有（失败正文全文） | 有条目（`value` 为空串） | 缺省空条目 `{value:""}` |
| `result.error_type` | **无** | 有 | 有（异常类名） | 无 |

读法：先看 `state` 定结局，再看 `reason` 定治理归类，最后看 `error_type` 定细分原因；成功与取消都不存在 `error_type` 键，前端不得用「无此键」之外的猜测补原因，失败细分文本由终态输出结果行在摘要后附显 `错误类型：{error_type}`（状态行本身只显 `reason` 映射文案）。

### 3.4 缺省条目与两种终局（正常写入 / 取消收敛）

按时间顺序读这一节，三个状态依次出现：

- **登记时（运行期）**：台账 `result` 按缺省键预置——delegate 只给 `summary` 一键，缺省条目 `{name: "摘要", value: ""}`（名走 `RESULT_DEFAULT_NAMES` 单源，登记即带名）。所以 `/result` 端点在运行期也会返回 `payload.result`（§4.4），前端**不得以「有 result」推断终态**，终态只看 `state`。
- **正常/失败终局**：`finish` 把真值条目写进同一槽（`summary` 带名，失败另加 `error_type` 带名），经 `RESULT_PAYLOAD_KEYS[delegate] = {summary, error_type}` 白名单执法（未知键拒收并记 error，Hub 不解释字段语义）。此后该槽不再变化，快照与 `/result` 读到的都是这份真值。
- **取消终局**：后台协程被取消时跳过 `finish`，由 Hub 看护收敛出 `task_ended(state=cancelled)`；这一路无人写入真值，`result` 保持登记缺省空条目（`summary` 空值、无 `error_type`），`runtime` 同口径保留（二/三级槽同为收敛前快照，见第 7/8 章）。时序上先有受理帧（§2.4，`state=cancelled` 但台账仍 running）、后有终局帧，前端须容忍这段中间态。

---

### 3.5 运行完成后的系统通知（不在 result 槽内，与 `summary` 分工）

后台 subagent 完成后还有一条**给父 LLM 的通知链**，它不是 bg 帧、不进 `payload` 任何槽，前端图标不靠它刷新（终态刷新靠 `task_ended` + 对账）。触发点在后台协程的 `finally`：落终态（`hub.finish`，§3.4）之后调 `handle_delegate_completion(delegate_id, session_id, parent_task_id, outcome)`，其中 `outcome` 是完成通知正文（成功为「委派subagent[描述] {id} 完成: {结论文本}」、失败为「…失败: {失败文本}」、异常为「…失败（异常类名）: {异常信息}」；取消传播期投递被取消捕获、不投）。

投递走 shell/subagent 共用的通用路由 `deliver_background_result`（`app/services/chat/background_notifier.py`），按会话活跃情况两级判定：

1. **会话有活跃任务且非僵尸** → `inject_system_notice(active_tid, outcome)` 投进该任务 inbox，父任务下一轮吸收为一条 `system_notice` 消息；返回 `delivered` 或 `persisted`（inbox 满时已落库）都算已交付，不再重复落库；
2. **目标僵尸 / 无活跃任务 / 注入未落库且已非活跃** → 先看会话内有无新的活跃任务可注入，都没有再 `resume_session_with_notice(session_id, outcome, notice_id="delegate:{delegate_id}", source_task_id=父任务)` 自动续跑一轮（wake-on-idle）；若目标仍活跃（running/paused）但注入真失败，则返回未交付、**不走续跑**。

两级都失败时由 delegate 侧自己兜底：`handle_delegate_completion` 在未交付且 `outcome` 非空时以 `insert_user_message(session_id, content=outcome, msg_kind="system_notice")` 落库（chat 库事务重试 3 次），父任务下次加载历史时吸收；无会话归属则跳过投递只记 warning，落库再失败也只记 warning、不反噬终态落定。

与本章 `summary` 的分工一句话：**同一份结论文本，台账 `result.summary` 与系统通知 `outcome` 均为全文**（前者供前端浮层折叠显示，后者供父 LLM 阅读）；异常路径前端在终态输出结果行行尾看到 `error_type` 类名，异常正文只存在于通知与 inbox 里。

通知结构与字段口径（无 JSON 信封，是「纯文本正文 + 投递参数」两段式）：

```text
① outcome 文本（后台协程 finally 组装，四种形态）
   成功  委派subagent[{description}] {delegate_id} 完成: {结论文本}
   失败  委派subagent[{description}] {delegate_id} 失败: {结论文本|错误消息|message}
   取消  委派subagent {delegate_id} 因任务取消而终止
   异常  委派subagent {delegate_id} 失败（{异常类名}）: {异常信息}

② 投递调用（通用路由 deliver_background_result）
   deliver_background_result(
       session_id:     str,         # 父会话 id
       source_task_id: str,         # 父 chat 任务 id
       notice_id:      str | None,  # "delegate:{delegate_id}"
       text:           str,         # 即 outcome 全文
       *, log_tag:    str = "subagent",  # delegate 调用实参(函数缺省 "bg")
   ) -> bool                        # True=已投递或已落库; False=两级路由都不支持

③ 落库兜底（未交付且 outcome 非空）
   insert_user_message(session_id, content=outcome, msg_kind="system_notice")
```

结构说明：通知没有独立的对象字段表，`outcome` 是唯一正文，其余均为投递参数；`notice_id` 只作路由标识（`delegate:{delegate_id}`），不承载状态机。
三处信息分工：
`result.summary` 为全文（Hub 台账/前端浮层，前端折叠显示）、
`outcome` 为全文（父 LLM inbox/系统通知）、
`error_type` 为异常类名（result 条目，前端于输出结果行附显类名）。

---

## 第 4 章　[base一级]前端 GET 端点字段（拉取口）

### 4.1 统一外壳与校验分工

三个 GET 与工具级停止共用外壳 `{success: bool, message: str, data}`，其中单条两 GET（`/current`、`/result`）无台账时 `data` 为 null（不 404，前端静默降级），列表 GET 的 `data` 恒为对象。执法分工与 shell 相同、此处只点 delegate 相关差异：

- **推送帧**不走 Pydantic，靠信封校验门（§2.1）；
- **GET 出参**挂 Pydantic 模型（`BgTasksResponse` / `BgTaskRuntimeResponse`）：条目类 `BgTaskField` 与采样子模型（`BgTaskDelegatePayload`/`BgTaskDelegateSecondaryRuntime` 等）均 `extra="forbid"`，且子模型字段集与 `RUNTIME_PAYLOAD_KEYS`/`SECONDARY_RUNTIME_KEYS`/`SECONDARY_NESTED_KEYS` 在**导入期断言守恒**——改任一侧键集，启动即报错，不靠运行期发现（二级/三级子模型同法守恒，见附录迁移清单）；
- **不对称点（现存事实）**：外壳类 `BgTaskItem`、`BgTaskRuntimeState`、`BgTaskToolCancelData` 未设 `model_config`，走 v2 默认 `ignore`，外壳多键会被静默丢弃；目前靠 Hub 白名单投影兜住，与子模型的严格口径不同，读代码时不要假设外壳层也会对多键大声失败。

路径参数 `task_key` 恒为 `delegate:{delegate_id}`，前端经 `encodeURIComponent` 编码（冒号为 `%3A`），三端点同口径。

### 4.2 `GET /chat/bg-tasks` 台账快照（对账口）

请求：`GET /chat/bg-tasks?session_id=s1&include_terminal=1&include_metrics=0`（三参均可选，`include_terminal`/`include_metrics` 缺省 0）。

响应 `data`：

| 键 | 类型 | 口径 |
|---|---|---|
| `items` | array | `BgTaskItem[]`，可空数组，按开始时间升序 |
| `count` | int | 恒等于 `items.length`（前端据此校验截断/错配快照） |
| `metrics` | array 或 null | `include_metrics=1` 时为治理指标环 `[{ts, name, value, dims}]`（`dims` 值一律字符串化），否则恒 `null` |

delegate 项 `items[]` 键（公开投影白名单，无 `payload`）：

| 键 | 类型 | 口径 |
|---|---|---|
| `task_id` | str | `delegate_id` 本地 id（无前缀） |
| `kind` | str | 恒 `delegate` |
| `owner_task_id` | str 或 null | 父聊天任务 id |
| `session_id` | str 或 null | 归属会话；传 `session_id` 过滤时为空项按 owner 归属兜底纳入 |
| `label` | 条目表 | 与 started 帧 `payload.label` 同源同形三键（`agent`/`description`/`prompt`，各带 name） |
| `secondary` | 条目表或 null | 二级槽（现行已落地）：仅终态投影 `result` 子槽（`artifacts`），无产出/运行期为 `null`，字段口径见第 7 章 |
| `tertiary` | 条目表或 null | 三级槽（现行已落地）：快照仅投影 `ref` 定位符（无 ref 为 `null`），字段口径见第 8 章 |
| `state` | str | `running` / `paused` / `completed` / `failed` / `cancelled` |
| `reason` | str | 运行中 `""`，终态见 §3.3 词表 |
| `started_at_iso` | str | 非空 ISO 串 |
| `finished_at_iso` | str 或 null | 运行中 `null`，终态为时间串（与 `started_at_iso` 可空性不对称） |
| `result` | 条目表 | 运行期只有缺省 `summary:{name:"摘要", value:""}`；终态为 `summary`（带名）+ 失败时 `error_type`（带名） |

快照**不给**的东西：`runtime`（status）及二/三级槽的 `runtime` 子槽（见第 7/8 章）、`elapsed_s`、`heartbeat_interval_s`、`hb_seq` 一律不带（锁内纯内存投影，不采样）。前端对账时先留存旧视图的承接字段再重建（§5.1），否则运行期遥测会被快照冲掉。终态保留窗：后端默认 300s 且最多 64 条（配置 `terminal_retain_seconds`/`terminal_retain_count`，任一触发即淘汰），前端视图保留 60s——快照里没有终态项不等于任务不存在。

### 4.3 `GET /chat/bg-tasks/{task_key}/current` 单条运行态（浮层补帧口）

响应 `data` 为运行态对象 R（与心跳 `data` 同构、仅差 `hb_seq`），无台账为 `null`：

| 键 | 类型 | 口径 |
|---|---|---|
| `task_id` / `kind` / `owner_task_id` / `session_id` | str | 身份四件套（`kind` 恒 `delegate`，`session_id` 可 null） |
| `state` | str | 当前台账状态 |
| `elapsed_s` | number | 已运行秒数，一位小数；终态以 `finished_at` 冻结 |
| `heartbeat_interval_s` | number | 当前配置间隔（缺省 20.0），前端据此校正失联阈值 |
| `payload` | object 或 null | delegate 恒为 `{runtime, secondary.runtime}`（键恒在）；`tertiary` 目标态未下发（见第 7/8 章）；整包 null 只出现在无采样模型 kind |
| `payload.runtime` | 条目表或 null | `status`+`llm_call_count` 两项；采样失败保留最近成功快照，从未成功才为 `null`（§2.7.3） |

不携带 `label`、`reason`、`started_at_iso`、`finished_at_iso`、`result`、`hb_seq`——运行口只回答「现在什么样」（三级 `ref` 也不在此口，见第 8 章）。定位是**浮层打开边沿的一次性新鲜采样**，采样链与心跳完全同一条、没有第二套采样逻辑：`GET` 处理函数 → `hub.current(task_key)`（锁外）→ `_runtime_state(rec)` → `rec.sample()` 现场调用采样器 → 净化后写 `payload`；采样返回 None/失败时回落最近快照，从未成功才为 null；终态记录的 `sample` 已断开，此口只返回保留快照。只对非终态 delegate 发起，合并规矩见 §5.1；打开期间不再重复拉，靠心跳续刷。

### 4.4 `GET /chat/bg-tasks/{task_key}/result` 展开态结果（输出口）

与 `/current` 同一响应模型、同一 R 外壳，唯一差别：**任何状态都在 `payload` 里并列台账 `result` 条目表**（以 `hub.describe` 公开投影并入；delegate 运行期条目即登记时 `_default_result` 预置的带名空摘要）：

| 状态 | `payload.result` 内容 |
|---|---|
| 运行中 | 登记缺省条目：`summary:{name:"摘要", value:""}`（值空、名恒有） |
| 成功终态 | `summary:{name:"摘要", value:"结论全文"}` |
| 失败终态 | 上行 + `error_type:{name:"错误类型", value:"…"}` |

其余键与 §4.3 逐字同口径（二/三级槽终态另附各自 `result` 子槽，见第 7/8 章；无台账 `data=null`）。变化信息只进 `payload` 一槽，禁止平摊回顶层。前端输出区对 delegate 只读 `data.payload.result.summary.value`（§5.2），以 `success` 先验外壳：失败响应走可重试路径、不入终态缓存。

### 4.5 对照：工具级停止回执与明确排除项

工具级停止 `POST /chat/bg-tasks/{task_key}/tool-cancel`（无 body、无查询参，`task_key` 只走路径）回执 `data` 六键（2 回显键+4 计数键）：`task_key`（回显含冒号原串）、`state`（受理后台账状态，终态为终态词）、`matched`、`requested`、`already_requested`、`already_terminal`（四计数）。文案映射：`requested>0` → 「已请求取消」；命中但 `requested=0` → 「无需重复取消」（`success=true`）；`matched=0` → `success=false`「任务不存在或已释放」（`data` 仍带计数）；前缀非 `shell:`/`delegate:` → `success=false`「仅支持后台 shell/delegate 任务」、`data=null`。回执只是受理应答，真实终态以 §2.4/§2.5 两帧为准；前端无 store 级动作，浮层按钮组件内直调且不写假终态。

明确排除（不在 delegate 后台链路上）：

- **sessions 三 GET**（`GET /sessions/tasks/running`、`/sessions/tasks/{task_id}`、`/sessions/{session_id}/tasks`）读前台 `chat_tasks` 台账，delegate 不在其中，前端不得拿它们找 delegate 状态；
- **会话级取消** `POST /chat/stream/cancel/{task_id}` 杀 owner chat 并级联名下全部后台任务（含 delegate），只想停单个 delegate 必须用工具级停止；
- WebPush 不推 delegate 终态（只推 `kind=chat`），delegate 完成靠 inbox 回灌父 LLM 续跑（§6.1），不经推送通知。

---

## 第 5 章　前端承接与消费落点字段映射

### 5.1 `BgTaskView` 承接字段（单一解包口）

后端条目在前端只有一个解包口 `applyRuntimePayload`（心跳/`task_ended`/`/current` 三路共用），整表承接 base 的 `runtime`/`result` 并同步逻辑承接字段（缺失保留旧值、类型不符丢弃本项）；二级/三级承接字段见第 7 章 §7.2.4 与第 8 章 §8.5：

| 后端条目键 | `BgTaskView` 承接字段 | 承接条件 |
|---|---|---|
| `runtime.status.value` | `delegateStatus` | string 才承接 |
| `runtime.llm_call_count.value` | `llmCallCount` | number 才承接（缺失保留旧值） |
| `result`（整槽） | `result` | 对象时整表替换 |
| `runtime`（整槽） | `runtimePayload` | 对象时整表承接（条目 `name` 供浮层取显） |

`payload` 为 null/非对象时解包口直接返回、不动遥测；快照对账（§4.2）重建视图时按同名字段把旧视图的 `delegateStatus` 等 base 承接字段留存回填（二级/三级承接字段的留存回填见第 7/8 章），快照本身不恢复已丢失的运行期采样值。

### 5.2 浮层与输出区读口（delegate 专项）

- **状态行**：外层 `state` 文案与 tone 走单源映射；`delegateStatus` 与外层 `state` 一致不显、不一致时在其后单独成一级「子任务」行（带语义色，§2.7.4 词表，未知原样透出），不拼进状态行尾。
- **基础行**：行序为状态簇（状态→子任务→LLM轮数→耗时）→身份簇（所属任务→合并起止时间→任务行）；delegate `label` 三条目（类型/描述/说明）合一行折叠渲染（首行见类型·描述、展开看全说明，§1.6 第 2 项），shell 仍逐条渲染。终态「输出结果」行对 delegate 是 `result.summary` 全文（失败在摘要后附一行错误类型，默认折叠、可展开；前端不二次截断），无摘要时显「（无结果摘要）」。delegate 一级 `runtime.llm_call_count` 在子任务行之后成「LLM轮数」base 行（§2.7.2），不属代理明细分区。
- **代理明细分区（二级信息）与三级弹窗**：非 base 内容，字段来源链、组装与渲染规则集中见第 7 章（§7.2–§7.3）与第 8 章（§8.3），本节不重复。
- **输出区**（`BgOutputPanel`，shell 专用——delegate 输出区已于 2026-12-20 收敛移除）：shell 运行期读 `runtime.tail`、终态拉 `/result` 读尾部/摘要；delegate 终态摘要由 base「输出结果」行读 store `result` 整槽显示（ended 帧/快照到达即显，不经面板拉取）。输出区标题与分区标题同级加粗强色（§4.4 的拉取时机不变：展开才拉、终态 LRU 不重拉、失败可重试）。
- **标题与读屏**：浮层标题优先 `label.description`（次选类型名，再回落拼接文本），默认短显、悬停见全文（`title` 放全文，前端不丢数据）；图标与浮层 dialog 的 aria-label 统一截 `ARIA_SUMMARY_MAX`（80 字）单源，读屏摘要非数据面，上限属无障碍口径。

---

### 5.3 base 槽通道矩阵：各经哪条通道、给谁用

同一份采样/终态事实经多条通道下发，前端在各通道用同一个解包口（`applyRuntimePayload`）收口，只是每条通道携带哪一槽、消费方读哪一槽不同（`✅`=携带并被消费，`—`=不携带）。本表只列 base 槽；二级槽 `secondary` 与三级槽 `tertiary` 的通道矩阵分别见 §7.2.3 与 §8.2.3 的载体表：

| 通道 | `runtime`（status+llm_call_count） | `result` | 前端消费方与用途 |
|---|---|---|---|
| `task_started` 帧 | — | — | 唯一建视图帧（`label` 承接） |
| `task_heartbeat` 帧 | ✅ | — | `applyHeartbeat` → 解包承接；`lastBeatAt` 驱动失联/新鲜度判定；不建视图 |
| `task_ended` 帧 | ✅ 收尾快照 | ✅ `summary`（失败另加 `error_type`） | `applyEvent` 一次解包：写终态结论与终值；随即触发一次全量对账 |
| `GET /current` | ✅ 现场采样 | — | `refreshCurrent`：浮层打开边沿补帧，只合并 `state/elapsed_s/heartbeat_interval_s/payload`，以 `hbSeq` 水位防迟到覆盖 |
| `GET /result` | ✅ 携带 | ✅ 并入台账 `result`（运行期为缺省空条目） | shell `BgOutputPanel` 展开时拉取读尾部/摘要；delegate 面板不消费此口（摘要经 ended/快照整槽进 base 输出结果行）；不得以「有 result」判终态，只看 `state` |
| `GET /bg-tasks` 快照 | — | ✅ `items[].result` 整表 | `reconcile` 重建视图：终态结论在帧丢失时由此补齐；runtime 键靠对账前留存的旧视图回填 |
| 内容流（父回合） | — | — | 各槽都不经内容流下发前端；父 LLM 读的是 inbox 结论全文与启动定位指针（§2.6）；工具行状态点只读视图 `state` |

一句话归纳分工：**心跳帧是运行期 runtime 的日常渠道，`/current` 是打开浮层时的一次性补帧，终态帧是各槽的收尾交接，`/result` 是展开面板读结论的专用口，快照是断线重建时 result 的兜底真源、runtime 键的留存（而非重采）来源。**

---

## 第 6 章　时序、可靠性与 shell 对照

本章回答两个问题：一条后台委托的消息**按什么顺序流动**（§6.1 时序图）、**丢了怎么补回来**（§6.2 可靠性图）；§6.3 是与 shell 的字段差异速查表。

### 6.1 生命周期时序（delegate 后台模式）

```text
图 6-1　一条后台委托的生命周期（delegate 后台模式）
┌─ ① 启动 ────────────────────────────────────────────────────────┐
│ 配额预占 → 登记 Hub ─┬─ 生命周期流: task_started（建图标，§2.2）   │
│                      │   payload{label}（三级 ref 见第 8 章）      │
│                      └─ 内容流工具结果: delegate_id 定位指针（§2.6）│
│    两通道竞态：谁先到前端不保证；started 缺失时由快照对账补建图标   │
│    配额/登记失败 → 无帧，错误只在工具行显示（§1.2）                │
└──────────────────────────────┬───────────────────────────────────┘
                               ▼
┌─ ② 运行期（子 agent 在后台协程内自跑，不逐条推前端）──────────────┐
│ task_heartbeat 每拍：runtime(status+llm) 增量采样（§2.3、§2.7）；│
│   delegate 现行另携 secondary.runtime 三键与 tertiary.runtime 增量，│
│   各 result 子槽运行期不出现                                       │
│ ping 每 20s：只保活连接（§2.1.2，与心跳互不相干）                  │
│ 前端按需拉取（不改变后台运行）：                                   │
│   浮层打开边沿 → GET /current 补一帧新鲜运行态（§4.3，只拉一次）   │
│   展开输出区(仅shell) → GET /result 读尾部/摘要；delegate 终态摘要 │
│   经 ended/快照整槽承接不拉 /result（§5.2）                        │
└──────────────────────────────┬───────────────────────────────────┘
                               ▼
                      是否被取消？（工具级停止 / 会话级级联）
                     ┌─────────┴─────────┐
                    是                    否（正常跑完）
                     ▼                     ▼
┌─ ③ 取消两帧 ──────────────────┐  ┌─ ④ 终态 ──────────────────────┐
│ 受理帧 task_status_changed    │  │ task_ended 落库（completed/  │
│   (state=cancelled，先行预告)  │  │   failed，result 真值写入；    │
│ → 看护等执行体退出（默认 8s） │  │   二/三级 result 子槽同拍，  │
│ → 终局帧 task_ended           │  │   见第 7/8 章）                │
│   (state=cancelled，唯一权威) │  └──────────────┬────────────────┘
│ 父被级联取消时子协程收        │                 │
│ CancelledError：跳过 finish   │                 │
│ 与 inbox，只留 Hub 终局       │                 │
└──────────────┬────────────────┘                 │
               └──────────────┬───────────────────┘
                              ▼
┌─ ⑤ 终态收尾（两条路同时发生，互不替代）─────────────────────────┐
│ 前端路：写终态 → 触发全量对账 → holding 15s 高亮 → 灰化保留 60s 清理 │
│ 父 LLM 路：inbox 结论全文回灌父任务下一轮（非 bg 帧，§3.5）        │
│           + 子任务 usage 并入父账                                 │
└──────────────────────────────────────────────────────────────────┘
```

注记（图上没写全的，按出现顺序）：

1. 启动双通道的竞态窗口：工具行可能先拿到 `delegate_id` 却找不到图标（started 未到），此时不猜、不造视图，等对账补建（§2.6）。
2. 运行期前端能看到的只有心跳采样与按需拉取三口（`/current` 补帧、`/result` 看输出、快照对账），子 agent 内部每一步不逐条上屏（二级明细与三级过程分别见第 7、8 章）。
3. 取消的中间态要容忍：受理帧后 `state` 已显示 cancelled，但台账仍 running、终局帧未到（§3.4）。
4. 终态后心跳停发，前端遇终态视图不再消费迟到心跳（§6.2 去重层）。

### 6.2 可靠性与补帧路径

```text
图 6-2　可靠性分层（从真源到判定，共六层）
┌─ ⑥ 对账层（60s 周期 + 每次 ready/终态触发）─────────────────────┐
│ 全量快照对账为准；重建保留旧承接字段与遥测水位；在途增量先缓冲、   │
│ 落地后重放（防清表吞量）；形状校验失败拒绝应用、保留现量           │
├─ ⑤ 判定层（失联灰化）──────────────────────────────────────────┤
│ 通道健康（45s 内收到过任何帧，含 ping）∧ 非终态 ∧ 非暂停         │
│ ∧ 连续 3 拍无心跳 → 才标 stale；delegateStatus 相位不参与判定     │
├─ ④ 去重层（防重复/迟到）────────────────────────────────────────┤
│ 持久帧按 (taskKey, event_id)；心跳按 (taskKey, hb_seq) 守单调；    │
│ 迟到 /current 响应以 hbSeq 水位丢弃，不按到达时间猜新旧           │
├─ ③ 补帧层（心跳不可再生时的替补）────────────────────────────────┤
│ 心跳 event_id=0 不落库、断线补不回 → /current 现场采样补一帧、    │
│ 终态收尾采样兜底；采样失败沿用上一份快照且照常推进 hb_seq          │
├─ ② 回放层（断线重连）──────────────────────────────────────────┤
│ started/status_changed/ended 落库，重连带 last_event_id 回放补齐； │
│ 与实时重叠按同一 event_id 去重（不是两套编号）                    │
├─ ① 真源层 ────────────────────────────────────────────────────┤
│ 状态与终态永远以 Hub 台账（快照）为准；帧只是「叫醒」，          │
│ 心跳只是「活性 + 遥测」，出现缺口先问快照能否收口                │
└──────────────────────────────────────────────────────────────────┘
```

读图要点（按层对应）：真源在台账不在帧里（层①）；断线缺口三路补齐——回放（层②）、`/current` 现场采样（层③）、周期对账（层⑥）；新鲜度以心跳到达时刻 `lastBeatAt` 为准（层③⑤）；对账留存细则见 §5.1。每层只兜自己那类缺口，互不替代：例如心跳丢拍不会靠回放补（它不可再生，层③替补），started 丢失不会靠心跳猜建（层⑥对账补建）。

### 6.3 与 shell 字段差异对照表

| 维度 | shell | delegate（本文 v4） |
|---|---|---|
| `label` 键 | `command` / `shell_type?` / `cwd?` | `agent` / `description` / `prompt` |
| 定位 id | `task_id=bgsh_*`，另有输出文件 `ref` | `task_id=delegate_id`（三级定位符见第 8 章） |
| `runtime` 键 | 五项：`output_bytes/sampled_lines/tail/truncated/exit_code` | 两项：`status`（机读，无 name）+ `llm_call_count`（带名） |
| `secondary` 槽 | 无（shell 无独立二级） | 有（`{runtime, result}` 双子槽，见第 7 章） |
| `tertiary` 槽 | 无（shell 无三级） | 有（`{runtime, result}` + `ref` 定位符，见第 8 章） |
| `result` 键 | `ref/summary/status` 恒有，`detail/exit_meaning/duration/output` 条件 | `summary` 恒有，`error_type` 仅失败 |
| 摘要形态 | 固定结论词表（数值另有条目） | 结论原文全文 |
| 状态三态 | `result.status`（success/warning/error） | 无此键；成败看外壳 `state`，细分看 `error_type` |
| 输出读口 | `/result` 读 `runtime.tail` | ended/快照整槽读 `result.summary`（base 输出结果行；面板不消费 delegate） |
| 暂停 | 无（`can_pause=false`） | 无（同左） |
| 终态出口 | `_wait_and_notify` 收件箱续跑 | inbox 回灌父 LLM + usage 并父账 |
| WebPush 终态 | 不推 | 不推 |

---

## 第 7 章　二级信息（delegate 代理明细）

本章只讲**二级信息**：delegate 浮层里「代理明细」分区显示的运行期明细。v4 起目标态二级在后端有独立主槽 `secondary`（`{runtime, result}` 双子槽，与一级 base 同模子，§1.6），键集由 `SECONDARY_SCHEMA[delegate]` 注册；前端把它组装成展示分区。二级不是第三套后端字段表——它是 `payload` 主槽家族的一员，与一级 `runtime`/`result` 同纪律（`runtime` 子槽每拍覆盖、`result` 子槽一次性写入）。shell 只有一级（无 `secondary` 槽）。槽契约已落地（2026-12-20）：现行经 `secondary` 槽承接、二级 UI 读 `secondaryPayload` 条目（见 §1.1；LLM轮数已归一级 `runtime`，见 §7.1）。

**二级的定性：二级与一级 runtime 同为「时刻信息」**——查看时刻的即时可采集快照。它不是流、不累积：每拍采样结果整体覆盖上一拍，任何时刻打开浮层看到的都是「此刻」的聚合值（当前动作/调用计数/链尾窗口），不是历史序列。这一点与三级形成对照：三级的全量明细才是历史序列（落库 steps），二级只是从它身上抽出的当前截面。

### 7.1 一级与二级的定义（后端字段组与浮层分区一一对应）

- **一级**：身份四件套 + `label`（类型/描述/说明，与 tool 参数挂钩）+ `state`/`reason`/时间戳 + `result`（结论）+ `runtime.status` 相位与 `runtime.llm_call_count` 轮数（同属一级 runtime 遥测，浮层 base 行显示，见 §2.7.2）。
- **二级（代理明细分区）：delegate 独有的运行期明细分区。** 槽契约已落地：现行经 `secondary` 槽承接、二级 UI 读 `secondaryPayload` 条目。包含四项：当前动作 → 工具调用 → 工具链 → 产出物（无有效行整区不渲染；LLM轮数已归一级 base 行，见 §2.7.2）。代码载体：独立文件 `bgDelegateSecondary.ts` 的 `delegateSecondarySection`。数据源为 `secondary` 槽承接字段（§7.2.4），不含 `label` 条目、不含 `result.summary`、不含 `runtime.status` 与 `runtime.llm_call_count`（相位与轮数同属一级 runtime 遥测，归一级）。

**后端二级字段清单（现行，`secondary` 槽已落地）**——四键都住在 `payload.secondary` 条目表里、按 schema 的 `slot` 分双子槽（路径与完整帧形见 §1.5 全景与 §7.2.3 载体表）：

| 后端二级字段（schema 键） | 子槽 | 带 `name` | 出现的帧 / 响应 | 前端归级 |
|---|---|---|---|---|
| `current` | `runtime` | 有（`当前动作`） | 心跳帧 · `GET /current` · `GET /result` · 终态帧 | 二级首行「当前动作」 |
| `tool_calls` | `runtime` | 有（`工具调用`） | 同上四处 | 二级行「工具调用」 |
| `tool_chain` | `runtime` | 有（`工具链`） | 同上四处 | 二级行「工具链」 |
| `artifacts` | `result` | 有（`产出物`） | 终态帧 · `GET /result`（终态）· 快照 `items[].secondary.result` | 二级行「产出物」 |

读法：`runtime` 键在心跳期就有，`artifacts` 只在终态后出现——二级区的「产出物」行因此是**终态补显行**：任务运行中二级区最多三项（当前动作/工具调用/工具链），终态帧（或终态快照对账）到达后补产出物行。这是 §1.6 第 3 项对称模子语义的直接推论，实现时不得为「运行期也想看到产出物」而把 artifacts 塞回 runtime 子槽——同一事实只留一处。

### 7.2 二级信息的采集方法与逻辑（采什么、怎么采、装到哪些帧和端点）

#### 7.2.1 采集者与每项的取数来源

现行：`runtime` 三键的唯一采集者是 `sample_delegate_runtime`（`app/services/task/subagent_step_reader.py`），由后台入口注册为台账采样回调 `rec.sample`（闭包持增量游标与采样锁；一级 `llm_call_count` 同采样产出、Hub 分区归一级 `runtime`）；`artifacts` 不经采样器，由 `finish`（取消时经 `terminal_result`）从子 agent 遥测产出物列表一次性组装写入 `result` 子槽。各键取数来源（现行）：

| 条目 | 取数来源 |
|---|---|
| `llm_call_count` | 子 agent 对象属性 `llm_call_count`（已发生的 LLM 调用轮次） |
| `tool_calls` | 游标累积链长度 `len(chain)`（尝试集去重计数，见 §7.2.5 第 1 项） |
| `tool_chain` | 游标累积全链（按尝试顺序的工具名序列，不截断） |
| `current` | 游标 `last`（最近一个非 chunk 步骤的 `type`/`tool`/`summary` 投影，见 §7.2.5 第 2 项） |
| `artifacts` | finish 时读子 agent 遥测产出物列表（每项取 `path`，缺则 `name`，不设上限；为空则不加此键），取消时由 `terminal_result` 读同一列表（`artifacts_paths`） |

链与当前步的计数/投影都来自**增量扫步**，不是全量重算：采样器持游标 `{"i", "seen", "chain", "last"}`，每拍只处理游标之后的新步骤（action 步取工具名、rejected 步取 `tool_name`，按 `(步号, 工具名)` 有序去重进链，非 chunk 步刷新 `last`），`i` 推进后下拍不重扫。

#### 7.2.2 采集逻辑（统一调用链、净化、失败保留、终态断开）

调用链统一为 `Hub._runtime_state(rec)` → `rec.sample()` → `sample_delegate_runtime(子 agent, cursor)`（采样锁串行）→ 分区后双口净化，四个载体通道共用这条链（见 §7.2.3），差别只在触发方。净化分态：现行 Hub 先按键集分区——一级 `RUNTIME_PAYLOAD_KEYS[delegate] = {status, llm_call_count}` 与 `SECONDARY_SCHEMA[delegate]` 单源派生白名单分别执法（`_sanitize_runtime_payload`/`_sanitize_secondary_runtime`，共用 `_sanitize_entries` 单口，空表合法缺席不记错误）。执法口径：键集（未知键剔除并记 error）、`slot` 归属（runtime 键不得出现在 result 子槽、反之亦然）、类型表（错型字段单剔、合法字段保留）、带名白名单（二级四键与 `llm_call_count` 可带 `name`，`status` 带名也剥）；`current` 按 schema 的 `nested` 声明递归净化（子字段非 str 剔除）。采样失败保留最近快照、终态断开采样，口径与 §2.7.3 相同。

#### 7.2.3 装载到哪些帧和端点（同一 `payload.secondary` 路径）

本表为现行槽契约，为全文 `ended` 槽集唯一定义处；二级经 `secondary` 槽承接、二级 UI 读 `secondaryPayload` 条目（见 §1.1）。

| 载体 | 怎么装（触发时机） | 前端用途 |
|---|---|---|
| `task_heartbeat` 帧 | 每拍到期时 `_runtime_state` 现采后装入 `data.payload.secondary.runtime`（三键），附加信封外 `hb_seq` | 常态数据源：解包承接三项 + `secondaryPayload`（一级 `llm_call_count` 随同帧 `payload.runtime` 承接），刷新 `lastBeatAt` |
| `GET /current` | 请求到达时 `hub.current` 现场走同一采样链装入 | 浮层打开边沿补一帧新鲜采样，只合并进承接字段 |
| `GET /result` | 同上一次现场采样装入，并同级并入 `payload.result`（终态另并 `secondary.result`） | 响应携带但 delegate 面板不消费此口（二级区读承接字段、摘要经 store `result` 整槽进 base 输出结果行）；shell 输出区读尾部/摘要 |
| `task_ended` 帧 | 现行：`finish`/`_converge` 落终态前收尾再采装 `secondary.runtime` 终值 + `secondary.result.artifacts` 一次性写入，与一级 `{result, runtime}` 并存（`tertiary.result` 未落地，见 §8.2.3） | 解包承接终值，与同帧 `result` 一并落终态 |
| `GET /bg-tasks` 快照 | 终态项 `items[].secondary.result` 仅投影 `artifacts` | 断线重建时产出物的兜底真源 |

#### 7.2.4 采到之后供哪一行用（承接链与映射表）

```text
sample_delegate_runtime（一级 status/llm_call_count + 二级 runtime 三键，唯一生产者）+ finish 组装 artifacts（result 键）
  └─ 经 heartbeat 帧 / GET /current / GET /result / task_ended / 快照(仅 result) 的
     payload.secondary（或 items[].secondary.result）下发（§5.3 通道矩阵）
       └─ bgTasksStore.applyRuntimePayload 解包（承接映射即本节下表）
            ├─ llm_call_count → llmCallCount ─→ 一级 base 行「LLM轮数」（§2.7.2，非二级）
            ├─ tool_calls     → toolCalls     ─→ 二级计数「工具调用」
            ├─ tool_chain     → toolChain     ─→ 二级行「工具链」
            ├─ artifacts      → artifacts     ─→ 二级行「产出物」（终态补显）
            ├─ current        → delegateCurrent ─→ 二级首行「当前动作」
            └─（runtime.status → delegateStatus ─→ 状态行后单独成一级子任务行，不成二级行）
       └─ secondaryPayload 整表另存（条目 name 供行名优先取用）
快照不带 runtime 键：reconcile 时旧承接字段原样留存回填（§6.2 对账层），
故断线重连后二级区不空白、也不会凭空恢复已丢失的采样值。
```

注：上图即现行映射形（2026-12-20 落地）。

四项逐行对应关系（数据行与显示行一一对应，行名键即采样条目键；`llm_call_count` 归一级 base 行见 §2.7.2，表内从略）：

| 二级行（显示名缺省值） | 数据源承接字段 | 行名取键（`nameOf`） | `value` 拼法 | 出现条件 |
|---|---|---|---|---|
| 当前动作 | `delegateCurrent` | `current` → 回落「当前动作」 | `{tool}：{summary}`（全角冒号连接、滤空项），不截断数据；默认折叠单行、可展开全文，`title` 放拼接全文 | `delegateCurrent` 存在且 `tool`/`summary` 至少一非空 |
| 工具调用 | `toolCalls` | `tool_calls` → 回落「工具调用」 | `{N} 次`（N 为尝试集去重计数，见 §7.2.5 第 1 项） | `typeof toolCalls === 'number'` |
| 工具链 | `toolChain` | `tool_chain` → 回落「工具链」 | 全量以 ` → ` 连接；默认折叠短显、可展开全部（折叠不丢数据）；`title` 放全链（` → ` 连接）；等宽 mono | `toolChain` 非空数组 |
| 产出物 | `artifacts` | `artifacts` → 回落「产出物」 | 全量路径以 `、` 连接（不截断，默认折叠可展开）；`title` 放同一全文；等宽 mono | `artifacts` 非空数组（仅终态后出现） |

边界定死两条，避免把相邻信息误算进二级：`runtime.status` 与 `runtime.llm_call_count` 的去处是状态行后的一级子任务行与 LLM轮数行（属一级），不占二级行；`result.summary` 的短显在输出结果行（属一级），二级区不重复展示摘要全文（全文归输出区，§5.2）。


#### 7.2.5 链与当前步的单独口径（自 §2.7 迁入）

**第 1 项：`tool_chain` 是「尝试集」，不是「已执行清单」。** 链的数据源有两类步骤：action 步（预览帧给全部待执行 call、canonical 帧给实际执行集）和 rejected 步（被拦截/拒绝/超时/未注册的工具，取 `tool_name`）。同一步号内三者取并集，按 `(步号, 工具名)` 有序去重——预览先到、canonical 是其子集、rejected 补上被拦截的工具，去重后单计、保持尝试顺序。结果是链里会出现实际没执行成功的工具名（例如被拒的 `read`），这是刻意的审计口径，不要按「执行过的工具」解读；同理 `tool_calls` 计数含这些尝试项。不截断：后端回传完整去重链（不按 `_TOOL_CHAIN_MAX` 截尾），`tool_calls` 恒等于链长度、两者可互相推导；前端默认折叠短显、可展开全文，折叠只是显示态、不丢数据（§7.3）。体积权衡：全链每拍随心跳下发，链很长时心跳包变大，以完整审计信息优先，暂不设计增量链协议。终态同口径：终态帧的链由 Hub 终态采样取内存游标链终值（与 `build_tool_chain` 同为尝试集规则；DB 重建链经执行返回值供父任务，收尾步已全量在内存，以终态帧为准）。

**第 2 项：`current` 是三键小对象。** 它取最近一个非 `chunk` 步骤投影，恒为三键（净化后子键集由 `SECONDARY_NESTED_KEYS[delegate][current]` 声明并断言守恒）：`type` 为步骤类型原样（`thought`/`action`/`observation`/`rejected`/`final` 等，`chunk` 步不更新）；`tool` 为该步首个工具名（action 步取 `tools[0].tool`，rejected 步取 `tool_name`，其余为 `""`）；`summary` 为该步 `summary`（缺则取 `response`）全量原文（不截断）。前端解包时三键各自按 str 校验（非 str 降级空串），条目 `value` 为 null 时整项置 null（§7.2.4）；浮层把 `tool` 与 `summary` 拼成「工具：摘要」首行展示，`type` 不单独成行。

**读表注意（承接侧）。** 只有 `current.value` 可以为 null（条目在而值为 null 时前端整项置空，见上）；其余各键在采样成功时恒有值，缺键表示本拍没有这项采样、前端保留旧值（§7.2.4）。`artifacts` 的「键不存在」有两个含义要分清：运行期不存在是**时机未到**（`result` 子槽终态才写入），终态不存在是**无产出**——前端以前者不画行、以后者显示「无产出物」均不妥，统一规则是「`result` 子槽存在、键存在且为非空数组才组行」。


### 7.3 二级分区的组装与显示规则

组装函数 `delegateSecondarySection(task)` 只读上方承接字段组行，产物是一个 `PillTipSection` 对象（数据结构如下，`rows` 按下表顺序、缺项不出现；无有效行时整体返回 `undefined` 而不是空对象）：

```json
{ "title": "代理明细",
  "rows": [
    { "label": "当前动作", "value": "read：读取配置文件", "title": "read：读取配置文件" },
    { "label": "工具调用", "value": "9 次" },
    { "label": "工具链", "value": "searchweb → read", "title": "searchweb → read", "mono": true },
    { "label": "产出物", "value": "报告.md", "title": "报告.md", "mono": true }
  ] }
```

规则如下：

- **不截断原则**：前端任何位置都不得对数据做不可恢复的截断；超长内容用折叠、短显等灵活显示，但必须可展开或悬停（`title`）看到全文。ARIA 摘要上限属无障碍口径，不在数据面之内。
- **行序与内容**：以 §7.2 四项对应关系表为准（拼法、折叠与出现条件不另列第二份口径）；行序固定为当前动作 → 工具调用 → 工具链 → 产出物，缺项跳过不留空行；LLM轮数不在本分区（归一级 base 行，见 §2.7.2）。
- **行名来源**：优先取 `secondaryPayload` 条目自带的 `name`（后端显示名；一级 LLM轮数行同理取一级 `runtime` 条目 `name`）。缺省才回落与采样器同名的中文常量——前端不维护字段→中文映射表，新增行时后端给名、前端零映射。
- **字体边界**：工具链、产出物两行用等宽字体（它们是机器链与路径串）；当前动作与工具调用计数行走正文字体。
- **空态**：四项皆无有效行时返回 `undefined`，整分区不渲染、不留空标题框；`current` 的条目在但 `tool` 与 `summary` 皆空时同样不组行。

---

## 第 8 章　三级信息（delegate 详细 step 过程）

本章只讲**三级信息**：delegate 的详细 step 过程（完整 loop step）。三级按 [11] 层级边界只有这一样、没有其他——原始全过程、体量大，不进浮层、不全量进任何帧的 `payload` 内容槽；shell 无三级。v4 起目标态三级槽为「{runtime, result} 同模子 + ref」三部分（§1.6 第 5 项）：`tertiary.runtime` 轻量增量随心跳每拍下发（`step_count` + `latest_step`，只投影最近一步、绝不携带全量 steps），供弹窗实时追加；`tertiary.result` 终态一次性写入；`ref` 定位符出生即定、只随 started/快照下发；**全量明细仍只经一个 GET 按需拉取**。目标态读取链：后端数据已落库、读取口现成；轻量增量与定位符的下发已落地（2026-12-21，见 §1.1），前端弹窗 UI 见 §8.3。

### 8.1 定义与边界（按 [11] 层级边界表）

三级用判别尺子的第三条判定：原始全过程、体量大、必须展开详情才看。边界纪律：三级只放完整 loop step，不放二级聚合（调用链等摘要归二级、轮数归一级）、不放任何 base 字段（状态/结果/耗时永远在一级）。UI 形态（[11] 交互框架，v4 细化见 §8.3）：hover 图标出浮层看一、二级，click 图标开右侧向左弹出的弹窗看三级，同一图标两个手势两种面。

### 8.2 三级信息的采集方法与逻辑（谁产生、怎么落库、装到哪里）

三级没有采样器、也不走任何帧通道：内容由子 agent 执行流自然产生，经落库桥被动记录，最后只经一个 GET 读取口按需拉取。

#### 8.2.1 采什么（落库步类型与关键字段）

三级数据不是新字段表，而是子 agent 自己那套执行步骤流的落库子集。读取口的响应结构（见 §8.4）外层只有三键，每条 step 是落库的 `step_json` 原样对象，各类型关键字段如下（公共键 `type`/`step`/`timestamp`/`content` 恒有，与 `ReasoningStep.to_dict` 四基键一致）：

| step `type` | 关键字段（除公共键外） | 说明 |
|---|---|---|
| `thought` | `content`/`thought`（思考正文）、`reasoning` | 子 agent 思考步（业务步） |
| `action` | `exec_type`、`tools[]`（每项 `tool`/`target`/`params`） | 工具调用步（业务步） |
| `observation` | `content`、`content_items`、`tool_result[]`（每项含 `llm_data`/`data_text`） | 工具结果步（业务步） |
| `rejected` | `content`（拒绝文案）、`tool_name`、`reject_type` | 被拦截/拒绝步（业务步，落库例外，见 §8.2.2） |
| `final` | `content`/`response`、`outcome`、`error_type`/`error_message`、`model`/`provider`/`api_base`、`accumulated_usage` 等用量字段、`duration` | 子 agent 收口步（业务步；诊断级字段的天然归宿，§1.6） |
| `start`/`stats`/`history_context`/`final_stats` | 各自的会话统计与起止字段 | 非业务步（落库但不计业务步） |
| `chunk`/`thought-start`/`usage`/`notice`/`interact` 等 | —— | **不落库**（仅 SSE 下发类），弹窗读不到流式增量帧 |

注意 chunk 不在数据里：弹窗看到的是落库步序列，不是子 agent 的流式正文；这正是按需拉取（而非订阅）能成立的原因。

#### 8.2.2 怎么采（子 agent 产步 → sink 过滤 → 按子任务 id 落库）

采集不是轮询采样，而是执行过程的被动记录，分三步：

1. **产生**：子 agent 在其私有子作用域内跑 react 循环，每步经 StreamBuffer 发出（与主任务同型的步骤流）；
2. **过滤**：子作用域（`_delegate_scope`，`subagent_runner.py`）以 `journal_sink=_persist_sub_step_sink` 领 buffer，每步先过 sink——丢 `_live_only` 预览帧，丢仅 SSE 类（`SSE_ONLY_TYPES` 共十一类、除 `rejected` 外的十类），**唯独 `rejected` 例外保留落库**（否则尝试集统计会漏被拒工具，§7.2.5 第 1 项）；
3. **落库**：过滤后 `append_execution_step(task_id=sub_task_id)` 写进 `chat_task_steps`，按**子任务 id** 分键存放；终态时内存 buffer 被回收，此后只能按 id 查库回放。

两个 id 的分工（经 `tertiary.ref` 下发，现行已落地；落库与读取口现成）：

| id | 格式 | 是什么 | 前端可见性 |
|---|---|---|---|
| `delegate_id` | `d-` + 12 位十六进制 | Hub 台账键（`delegate:{delegate_id}`）、一切帧/快照的 `task_id` | ✅ 已下发（§2.2 外壳 + §2.6 启动指针） |
| `sub_task_id` | `sub-{父task_id}-{agent_id}-{12 位十六进制}` | 子 agent 执行身份、steps 落库与查询键 | 现行经 `tertiary.ref{provider="execution_steps", id}` 下发（started 帧 + 快照，见 §8.2.3；承接为 `BgTaskView.tertiaryRef`，§8.5） |

#### 8.2.3 装载到哪里（轻量走帧、定位走帧与快照、全量只经一个 GET）

下表为现行装载口径（`tertiary` 已落地，见 §1.1）；三级的「轻量」「定位」与「全量内容」分走三条路，互不混装：

| 载体 | 装载什么 | 说明 |
|---|---|---|
| `task_started` 帧 `payload.tertiary.ref` | `ref{provider,id}` | 出生即定的定位符，随建视图帧下发（§2.2） |
| `GET /bg-tasks` 快照 `items[].tertiary.ref` | `ref{provider,id}` | 断线重建时定位符的兜底真源（§4.2） |
| `task_heartbeat` 帧 `payload.tertiary.runtime` | `{step_count, latest_step}` | **轻量增量**：弹窗实时追加的数据源；只是最近一步的投影，绝不携带全量 steps（体量大，会污染心跳通道） |
| `task_ended` 帧 `payload.tertiary.result` | `{step_count, final_summary}` | 终态定稿，一次性写入；`task_ended` 的 `secondary` 槽集见 §7.2.3 唯一定义 |
| `task_status_changed` 帧 | 不装 | `payload` 恒 `null`（§2.4） |
| `GET /current`、`GET /result` | `tertiary.runtime`；仅 `/result` 另附终态 `tertiary.result`（`/current` 两态都不带 result） | 弹窗打开边沿的补帧，与心跳同一采样链（§4.3） |
| `GET /chat/execution/task/{task_id}/steps` | ✅ 全量明细唯一装载口 | 入参传 `sub_task_id`（即 `ref.id`），响应的 `steps` 数组即 §8.2.1 的落库步（§8.4），前端打开弹窗时拉一次存量、不订阅、不轮询 |


目标态 `ref` 字段口径：`provider` 现仅 `execution_steps`（映射到 §8.4 读取口；未来可注册 `log_file` 等 provider，§1.6 第 5 项）；`id` 即 `sub_task_id`；无 `name`（机读定位符），出生即定、终生不变，只随 `task_started` 帧与快照下发、不进心跳。


#### 8.2.4 轻量增量的生产（runtime 子槽从哪来，零新增采样器）

`tertiary.runtime` 与二级同一条采样链、同一个增量游标，**不新增采样器**：

| 键 | 取数来源 |
|---|---|
| `step_count` | 采样已处理口径逐行计数：按落库谓词（预览帧与 SSE-only 剔除、`rejected` 例外）对游标已处理事件每行计一次，与 §8.4 GET **同谓词**口径；落库为异步队列在飞时该值可暂时高于库内行数（落库失败或唯一索引去重时亦可永久高于），故仅作进度近似，弹窗以 GET 的 `total` 为最终真值（未达标不消费水位、终态强制对账拉取） |
| `latest_step` | 游标 `last`（最近一个**落库**步骤的投影，SSE-only 步不刷新），在二级 `current` 的 `{type, tool, summary}` 上补 `step` 步号即成四键小对象 |
| `result.step_count` / `result.final_summary` | `finish`/取消收敛定稿：步数取最近成功采样快照的 `step_count` 条目值（采样已处理口径计数；终采失败保留上次快照时可能落后一拍），小结取一级 `result.summary` 条目值（同源） |

净化与 schema 执法同二级：`TERTIARY_SCHEMA[delegate]` 单源派生白名单（§1.6 第 4 项），`latest_step` 按 `nested` 声明递归净化，采样失败保留最近快照、从未成功为 `null`（§7.2.2 同口径）。

### 8.3 弹窗 UI 形态与渲染简化规则（目标态）

#### 8.3.1 形态与数据流

- **形态**：点击图标 → 右侧向左弹出 500px 窄 Drawer（北京老陈定案：必然500宽、无遮罩可边看边操作聊天区，盖过浮层），与 hover 浮层（一、二级）手势分离；键盘 Enter 仍开浮层，详细过程经浮层底栏「详细过程」按钮到达；弹窗内实时显示 subagent 的 step 过程。
- **打开**：以 `tertiaryRef.id` 为入参拉一次全量存量 steps 渲染。现只有一个读取口 `execution_steps`（§8.4），前端暂未建 provider 分派表——新增 provider 时才加单条分派，不提前抽象。
- **实时（双触发，均走同一增量拉取）**：①弹窗打开期间按自刷新节拍 `DRAWER_REFRESH_MS=3000` 定时以 `since_index` 增量续拉（独立于20s心跳，取3秒兼顾即时感与索引查询成本；在飞请求跳过本拍，无新行时保留原引用不重渲）；②心跳 `tertiary.runtime.step_count` 增长时立即补拉（若自刷新正在飞则本拍跳过，3秒内会补齐）。二者共用按 `step_index` 去重守序的合并，不逐拍重拉全量。头上显示「已加载/总数」，两者不符时提示「部分步骤未能加载」——该提示只反映增量未拉齐的瞬时窗口；真丢步时库内总数同样减少，需后端降级标记外露才能感知，不在本提示范围。
- **跟随最新**：弹窗标题栏右侧有「跟随最新」开关（默认开、`aria-pressed` 表达状态）。开启时新步到达自动滚到底；用户上翻超过距底 24px 阈值即视为离开底部，后续新步不再打扰；关闭后手动点击可回到底部并复位开关。
- **终态**：`tertiary.result` 到达后钉顶显示累计步数与终态小结（含错误类型），列内 `final` 卡不再重复；此后无心跳，自然停止续拉。
- **角标**：未落地（二期）——步数进度现行只在弹窗头显示，图标步数角标待后续。

#### 8.3.2 渲染简化规则（每步一行，对照主 agent 渲染做减法）

| step 类型 | 弹窗渲染 | 剥离不渲染 |
|---|---|---|
| `action` | 工具名（粗体）+ `target` 一行（等宽目标，多工具逐行） | `params` 大对象、`execution_result`/`data-result` 回显全量 |
| `rejected` | 工具名 + 拦截原因一行（警示色） | 完整错误堆栈 |
| `thought` | 灰色摘要，默认折三行可展开（连续空行归一对齐主链落库口径） | `reasoning` 长链 |
| `observation` | 独立卡片显示执行 content（一工具一句人话；缺时回落 `tool_result[]` 各项的 content/result 文本），不渲染 `tool_result[]`/`content_items` 原对象 | 原对象全量 |
| `final` | 结论卡；终态已钉顶小结时列内不再重复，错误类型并入钉顶块 | 原始 payload、`accumulated_usage` 明细（归 §8.2.1 全量数据） |
| `final_stats` | 尾行统计（耗时/LLM轮数/重试/步数） | `tool_stats` 明细 |
| `chunk`/`thought-start`/`usage` 等 | **不显示** | 全部（本就不落库，§8.2.1） |
| `start`/`startinfo`/`stats`/`history_context`/`authorization_required`/`truncated` | **不显示**（非业务过程步） | 全部 |

**简化铁律**：弹窗里**永远不渲染 `data-result`/工具回显大对象**——想看完整数据，行尾「查看详情」跳主对话区对应任务（或展开单步二次面板读 §8.4 全量）。三级弹窗的定位是**过程概览**，不是数据浏览器。

### 8.4 读取口（现成，通用非专用）

三级内容走既有步骤回放口，不新增端点：`GET /chat/execution/task/{task_id}/steps`（`task_execution.py`），入参 `task_id` 须传 `sub_task_id`，可选 `since_index`（缺省 -1=全量含首行，兼容旧调用；给出时只返回严格大于它的 `step_index`，防运行期全量重拉 O(n²)），出参为裸 dict `{task_id, steps, count, total}`（不挂响应模型、不设条数上限；每步附 `step_index` 供增量合并与断号检测，`total` 为库内该任务总步数），`steps` 即 §8.2.1 的落库步数组。这个口是 chat 主任务也在用的通用回放口，不是 bg delegate 专属端点；同族的 `GET /chat/execution/task/{task_id}`（详情+工具统计+用户消息，不存在返回 404）属任务详情面，三级弹窗不需要它。

### 8.5 前端现状与接入清单（已落地）

本节已落地（2026-12-21）：`tertiary.ref` + `tertiary.runtime` + `tertiary.result` 已下发并由 `BgTaskView.tertiaryRef/tertiaryStepCount/tertiaryLatestStep/tertiaryFinalSummary` 承接；`bgDelegateTertiary` 浮层分区仍恒空（弹窗不进浮层分区，见 §8.3.1），弹窗组件为新文件 `BgDelegateDrawer`：

1. **点击分流**（已落地）：hover 浮层（一、二级）保持不动，click 开右侧 500 宽弹窗（`BgTaskIcon.onActivate` 由工具栏按 `tertiaryRef` 有无接线，键盘 Enter 仍开浮层、详细过程经浮层底栏按钮到达）；
2. **弹窗拉取与渲染**（已落地）：以 `tertiaryRef.id` 为入参经读取口（`execution_steps` → §8.4）拉一次存量（单 provider 暂不分派），按 §8.3.2 简化规则渲染（每轮 text 正文+toolcall+执行 content）；随后按打开期间3秒自刷新节拍 + 心跳步数增长双触发以 `since_index` 增量续拉合并（按 `step_index` 去重守序，在飞跳过、无新行保留原引用不重渲、不逐拍重拉全量；拉取后库内 `total` 未达该步数时不消费水位、下一拍重试），头显已加载/总数、两者不符提示「部分步骤未能加载」，终态到达强制对账拉取一次，`tertiaryFinalSummary` 钉顶；
3. **空态与降级**（已落地）：`tertiaryRef` 缺失（旧任务或快照未含）时弹窗入口不渲染，不臆造定位符；任务离保留窗后凭打开瞬间快照的 ref 仍可拉存量。

任何界面都不得把二/三级混画、也不得臆造三级字段。

---

## 附　迁移清单（落地同步变更点，v4）

按 [31] 规范 5.2.5「先定义真源常量，再接执法者，最后写生产代码」，本次整改的同步变更点一次列全。勾选状态与代码对账日期 2026-12-21（`secondary` 与 `tertiary` 均已落地）：

1. [x] **真源常量**的 secondary 部分（`task_constant.py`）：`RUNTIME_PAYLOAD_KEYS[delegate]` 收敛为 `{status, llm_call_count}`（LLM轮数归一级）；`SECONDARY_SCHEMA[delegate]` 四键（`slot: runtime|result`/`name`/`type`/`nested` 声明，§1.6 第 4 项）已注册，键集、类型表、带名白名单、嵌套白名单全部由 schema 派生并导入期断言守恒，不再另立平行常量；`TERTIARY_SCHEMA[delegate]`（`step_count` 双槽同名/`latest_step`/`final_summary` 三键）已注册 [x]；`RESULT_PAYLOAD_KEYS[delegate]` 不变；`EVENT_FACT_KEYS` 事实键不变（`secondary`/`tertiary` 在 payload 内，不动事实键白名单）。
2. [x] **信封校验门**的 secondary 部分：`task_started.payload` = `{label}`；`task_heartbeat.payload` 允许 `{runtime, secondary}`（delegate；`secondary` 仅 `runtime` 子槽）；`task_ended.payload` 允许 `{result, runtime, secondary}`（delegate；`secondary` 双子槽），子槽键集精确校验；`tertiary` 部分（`started{label, tertiary{ref}}` 按 `kind` 查 `TERTIARY_REF_PROVIDERS` 执法——无登记 kind 拒发 `tertiary`、`provider` 与登记不符拒发；heartbeat `tertiary{runtime}`、ended `tertiary{result}` 按 `kind` 从 `TERTIARY_SCHEMA` 派生子槽键集——无该槽声明拒发，精确子槽校验）已落地 [x]。
3. [x] **采样器**的 secondary 部分（`subagent_step_reader.py`）：`sample_delegate_runtime` 产出五键经 Hub 分区——`status`/`llm_call_count` 归一级 `runtime`、三键（`current`/`tool_calls`/`tool_chain`）归 `secondary.runtime`（同一游标，§8.2.4）；`artifacts` 已自采样链移除，改由 `finish`（取消经 `terminal_result`）组装写入 `secondary.result`；`{step_count, latest_step}` 归 `tertiary.runtime` 与 `tertiary.result`（步数定稿取游标已处理数、小结与一级 `summary` 同源）已落地 [x]。
4. [x] **登记与投影**的 secondary 部分：`TaskRecord` 增 `secondary_runtime`/`secondary_result` 双快照，公开投影 `to_public_dict()` 终态投影 `secondary={result:{artifacts}}`（无产出为 `null`）；登记处注入 `payload.tertiary.ref{provider,id}`（后台入口预生成 `sub_task_id`，与登记同源）与投影 `tertiary={ref}`（delegate 项）已落地 [x]。
5. [x] **Pydantic 子模型**的 secondary 部分：`BgTaskDelegatePayload`（`{status, llm_call_count}`）、`BgTaskDelegateSecondaryRuntime`（三键）、`BgTaskSecondary`（`{runtime, result}` 双子槽，由 schema 派生键集）、`BgTaskDelegateCurrent` 均 `extra="forbid"` 并与常数导入期断言守恒，快照项模型含 `secondary` 键；`BgTaskTertiary`（`{runtime, result, ref}`）与快照项 `tertiary` 键已落地 [x]。
6. [x] **前端**的 secondary 部分：`bgTasksStore` 解包口按 §7.2.4 分槽承接（`secondary.runtime.*`/`secondary.result.*` + `secondaryPayload` 整表，`llm_call_count` 改由一级 `runtime` 承接成 base 行）；`bgDelegateSecondary.ts` 行源改读 `secondaryPayload`；浮层状态行改读 `runtime.status`；tertiary 承接字段（`tertiaryStepCount`/`tertiaryLatestStep`/`tertiaryFinalSummary`/`tertiaryRef`）与弹窗组件（§8.3，新文件 `BgDelegateDrawer`）已落地 [x]；`FUNCTIONS_FRONT.md` 已同步登记。
7. [~] **新增 tool 接入范式**（开闭原则验证口）：`SECONDARY_SCHEMA[kind]` + 采样器范式已由 delegate 验证落地（shell 无二级即缺席语义）；`TERTIARY_SCHEMA[kind]` 与三级 provider（仅 `execution_steps` 一例已验证，扩展注册未验证）[~]；槽位、帧类型、通道、信封结构、前端框架均未被占用性改动。
8. [x] **不改的部分**（已遵守）：四类业务帧类型与 `event_id` 语义、心跳节拍与失联判定、三 GET 路径与外壳、`tool-cancel` 回执、可靠性六层防线——本次整改只动 payload 内部分槽与承接映射，通道层零变更（次轮 UI 整改仅动浮层版式与字段归行，不动线缆契约）。
