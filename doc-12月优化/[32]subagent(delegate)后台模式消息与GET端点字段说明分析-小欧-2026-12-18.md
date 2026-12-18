# subagent（delegate）后台模式下后端消息与前端 GET 端点数据字段说明分析

> 编写人：小欧　2026-12-18
> 适用版本：以本地最新代码为准（backend FastAPI + frontend React/TS，开发目录 `F:\OmniAgentAs-01\backend`）
> 适用范围：子智能体（subagent）以**后台模式**（delegate 工具 `background=true`）运行时，后端经生命周期流下发的消息帧、运行态采样与终态结果的全部数据字段，以及前端主动拉取的 GET 端点出参字段。
> 依据文档：`[21]shell后台任务前端显示分析说明-小许-2026-12-11.md`（第 8 章为 shell 帧与端点的集中汇总基准，第 9 章为 delegate 专属结构的出发点）、`[31]后台shell任务前后端信息交换技术设计规范说明-小欧-2026-12-18.md`（通道选型与信封总则）

---

## 第 1 章　总则与定位

### 1.1 本文范围与依据

[21] 第 9 章已经给出 delegate 的帧与端点结构骨架（§9.1–§9.7），第 8 章给出 shell 的集中汇总（§8.4 出生帧、§8.5 心跳、§8.7 终态帧、§8.8 三 GET、§8.9 取消）。本文不再重复 shell 与 chat 的字段，只做 delegate 后台模式的一件事：**把每一个数据字段的键名、类型、是否带显示名、出现条件、生产者、前端读口逐项定死**，使后续任何字段增改都能按表核对、同步各守恒点。

需要先声明两个口径：

- **一切以代码为准**：凡本文与 [21] 的示例不一致处，以 2026-12-18 本地代码为准。[21] §9.1 的心跳示例曾出现五条目不带 `name` 的写法，2026-12-12 后的现行采样器是五项带名、仅 `status` 不带名（见 §2.7.2），本文按现行代码写。
- **只写 delegate 后台模式**：前台同步 delegate（`background=false` 或混合并行强制前台）是普通工具调用结果，不经本消息面，不在本文范围。sessions 三 GET 是前台 chat 台账读口，与 delegate 无关，仅在 §4.5 明确排除。

### 1.2 名词与键空间

| 名词 | 口径 |
|---|---|
| `kind` | 恒为 `delegate`（判别键，前端据此选子模型与渲染分支） |
| `delegate_id` | 本地任务 id，格式 `d-` + 12 位十六进制（`subagent_runner.py` 后台入口生成），**无 kind 前缀**；对外一切 `task_id` 字段都是这个值 |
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
| `GET /chat/bg-tasks/{task_key}/result` | 前→后拉 | `R` + `payload.result` | — | 输出区读摘要 |
| `POST /chat/bg-tasks/{task_key}/tool-cancel` | 前→后命令 | 停止回执 | — | 对照（§4.5），终态仍以帧为准 |

### 1.4 条目规则（全章通用）

所有展示与逻辑字段都住在条目表里，条目恒为 `{name?, value}`：

- `value` 必填（标量/数组/对象/null）；`name` 非空字符串即「可显示」，缺省或被剔除即「仅逻辑消费」。`name` 只决定是否显示，不限制读法——带名条目同样参与逻辑判定。
- 显示名、顺序、结构全部由后端组装；前端唯一通用规则是「遍历条目表，带 `name` 且 `value` 非空则渲染 `name: value`」（浮层显式读口除外，见 §5.2）。
- 同一事实只留一处：`status` 只在 `runtime`（机读码），结论只在 `result.summary`，互不复制。
- 键名稳定英文，不用纯数字键；同一键在它出现的帧与端点之间形状一致（不因通道而异）。

### 1.5 信息分级概要（一级、二级、三级各是什么）

给前端的信息分三级（出处：[11]§3.2 信息模型定案与浮层组件既有结构），三把尺子依次判：①所有后台工具都有、且用户查询时必显的基本信息 → 一级 base，不参与「挑不挑」；②不是一级、但是 tool 特有的轻量聚合、一屏能看完 → 二级；③原始全过程、体量大、必须展开详情才看 → 三级。后端按能力供数（base 必给、二/三级该 tool 支持才有），前端按拿到的层级叠加显示（有一级显一级、有二级连二级一起显），概要如下（二级的逐级定义与字段清单见第 7 章，本节只作总览）：

| 等级 | 是什么 | 包含（概要） | shell | delegate |
|---|---|---|---|---|
| 一级 base | 所有 tool 共用的统一契约层（架构不变量：现有 shell/delegate 与未来新增 tool 照此办理，不许另造一级契约） | base 10 项：身份 4 项（`kind`/`task_id`/`owner_task_id`/`session_id`）+ 显示 6 项（`label`/`state`/`reason`/`result`/`started_at_iso`/`finished_at_iso`）；最终状态、结果、耗时永远在这层（现行含 shell 命令明细输出字节/行数/退出码、delegate 状态行相位附显与摘要短显） | ✅ 都有 | ✅ 都有 |
| 二级 | 该 tool 特有的轻量聚合，一屏能看完 | delegate：轮数 / tool 调用链 / 有产出才列的产出物（一期原定三样），现行实现五行（增「当前动作」行与「工具调用」计数行，数据源都是 `runtime` 采样，见第 7 章）；整条 step、token/耗时/模型等重复或诊断字段不进二级 | ❌ 无独立二级（`exit_code`/`cwd`/`shell_type`/`output_tail` 等都是 shell tool result 或一级映射，不升二级） | ✅ 已接入（一期） |
| 三级 | 原始全过程，体量大、必须展开详情才看 | delegate 只有一样：详细 step 过程（完整 loop step 全套），不放任何 base 字段与二级聚合；二期，点图标开右侧抽屉才拉（`GET /chat/execution/task/{sub_task_id}/steps`，前提子任务 step 已持久化——现行子作用域已落库持久化步、读取口有数据，但前端抽屉未接） | ❌ 无三级 | ❌ 未接入（二期） |

边界纪律按 [11] 层级边界表：一个值只归一层，最终状态/结果/耗时永远在一级、不当二级候选；整条 step 只归三级，调用链只是从 step 抽出的摘要、归二级；`accumulated_usage`（token 四层）、模型/provider、`retry_count`、`tool_stats`（与调用链重复）等重复或诊断字段不进二/三级（按需诊断、产品要时才加）。`status` 是采样六项之一但只作一级状态行附显，引用时不要笼统称「六项都是二级」。

---

## 第 2 章　后端消息帧字段（SSE `/chat/events`）

### 2.1 信封与事实键白名单

每帧是 SSE `data:` 行的外层信封 `{event_id, type, session_id, data}`。`data` 内事实键须与 `EVENT_FACT_KEYS[type]` **精确相等**（`task_constant.py` 单源，多一键少一键拒发且不分配 `event_id`），心跳另允许控制面键 `heartbeat_interval_s`/`hb_seq`（`EVENT_CONTROL_KEYS`）。变化信息只进 `data.payload` 一个槽；`task_ended.payload` 必须恰含 `result` 与 `runtime` 两键。

delegate 涉及的四类业务帧事实键：

| 帧 `type` | `data` 事实键（精确集） | `payload` | `event_id` |
|---|---|---|---|
| `task_started` | `kind, task_id, owner_task_id, state, started_at_iso, heartbeat_interval_s, payload` | `{label}` | >0，落库回放 |
| `task_status_changed` | `kind, task_id, owner_task_id, state, payload` | 恒 `null` | >0，落库回放 |
| `task_heartbeat` | `task_id, kind, owner_task_id, session_id, state, elapsed_s, payload`（+控制面 `heartbeat_interval_s`、`hb_seq`） | `{runtime}` | 0，不落库不回放 |
| `task_ended` | `kind, task_id, owner_task_id, state, reason, finished_at_iso, payload` | `{result, runtime}` | >0，落库回放 |

同一条 `/chat/events` 连接上还有两帧**传输层帧**（与 shell 完全共用、与 kind 无关、不携带任何任务字段），先单独讲清，避免与 §2.6 内容流中的工具结果混淆：它们回答「这条连接还活着吗、游标到哪了」，不回答「哪个任务怎么样了」。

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

与心跳混淆的红线（数值同为默认 20s，极易认错）：`ping` 保的是**连接**（无任务字段、不进业务消费者），`task_heartbeat` 保的是**任务遥测**（带 `payload.runtime`、按 `hb_seq` 去重，§2.3）；心跳停发而 ping 正常时，任务会被判失联但通道仍标健康；ping 停发而心跳正常时，两者同断（同在一条连接上），前端先走假死重连。

下文 §2.2–§2.5 依次给四类业务帧的 `data` 全字段；§2.6 内容流结果、§2.7 runtime 六条目另述。

### 2.2 `task_started`（出生帧，只有这帧能让前端建出图标）

```json
{
  "kind": "delegate",
  "task_id": "d-9f2c41ab7e03",
  "owner_task_id": "task-父聊天任务",
  "state": "running",
  "started_at_iso": "2026-12-18T10:00:00",
  "heartbeat_interval_s": 20,
  "payload": {
    "label": {
      "agent":       { "name": "类型", "value": "explore" },
      "description": { "name": "描述", "value": "委托描述（description 前 200 字）" },
      "prompt":      { "name": "说明", "value": "执行规范（prompt 前 200 字）" }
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
| `heartbeat_interval_s` | number | 恒有 | 配置 `tuning.task_hub.heartbeat_interval_s`，缺省 20、下限 2；前端据此算失联阈值（3 拍） |
| `payload.label.agent` | 条目 | 恒有 | `name=类型`，`value` = 子智能体类型 `config.agent_id` |
| `payload.label.description` | 条目 | 恒有 | `name=描述`，`value` = 委托简述前 200 字 |
| `payload.label.prompt` | 条目 | 恒有 | `name=说明`，`value` = 执行规范前 200 字（短显，全文只在父任务的 delegate tool_call 参数中，不在此重复） |

生产点：`_delegate_label`（`app/services/agent/subagent_runner.py`）组装三条目，经台账 `event_fields[EVENT_TASK_STARTED]` 注入，`register` 成功后播报；同一份条目表落 `TaskRecord.label`，供快照投影复用（与本帧同源同形）。不下发 `context`（只宜进键名列表）、`background`（后台模式恒 true，无信息量）、独立 `delegate_id` 双写键（定位已在外壳 `task_id`）。

前端消费：`bgTasksStore.applyEvent` 的**唯一能新建视图**的帧；重复 started 已有视图则直接忽略本帧、绝不冲掉已有遥测；`label` 经 `labelEntries` 解包，`description.value` 为主文本。

### 2.3 `task_heartbeat`（运行期常态帧，携带 runtime 六条目）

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
      "llm_call_count": { "name": "LLM轮数", "value": 6 },
      "tool_calls":     { "name": "工具调用", "value": 9 },
      "tool_chain":     { "name": "工具链", "value": ["searchweb", "read"] },
      "current":        { "name": "当前动作", "value": { "type": "action", "tool": "read", "summary": "…" } },
      "status":         { "value": "running" },
      "artifacts":      { "name": "产出物", "value": ["报告.md"] }
    }
  }
}
```

外壳逐字段口径（`runtime` 内六条目见 §2.7）：

| 键 | 类型 | 出现 | 口径 |
|---|---|---|---|
| `task_id` / `kind` / `owner_task_id` / `session_id` | str | 恒有 | 身份四件套；`session_id` 在 `data` 与信封重复（HTTP 无信封，R 对象须自含） |
| `state` | str | 恒有 | 采样时刻的台账状态，运行期恒 `running` |
| `elapsed_s` | number | 恒有 | 任务自身耗时（登记到采样时刻），一位小数；终态以 `finished_at` 截止冻结 |
| `heartbeat_interval_s` | number | 控制面键 | 同 started；配置热更后随下一拍即时生效 |
| `hb_seq` | int | 仅 SSE | 已发射拍数，由发射层在采样后递增附加，失败拍也推进（防去重误判停滞）；不进任何 HTTP 响应 |
| `payload` | object | 恒有 | 恒为 `{"runtime": …}` 一槽（键恒在）；从未成功采样时 `runtime` 为 `null`，采样失败保留上一份成功快照；整包 `payload` 为 null 只出现在无采样模型的 chat（delegate 不会出现） |

节拍与消费：登记时首拍相位设为 `now + random.uniform(0, 间隔)` 抖开同批任务；之后默认每 20s 一拍（`event_id=0` 可再生，不落库、不占游标、不回放，丢一拍下拍自愈）。前端按 `(taskKey, hb_seq)` 去重并守单调，更新 `hbSeq/elapsedS/runtimePayload/heartbeatIntervalS/lastBeatAt` 并清 `stale`；**不新建视图**；终态视图不再消费心跳，迟到旧拍按序号直接丢弃。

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

- 键集恒定：`kind/task_id/owner_task_id/state/payload`，`payload` 恒 `null`，无 `reason`/`finished_at_iso`/`result`/`runtime`。
- delegate 记录 `can_pause` 缺省 false：运行期**不会**因暂停/恢复发此帧（`running↔paused` 只属于 chat；暂停 owner 的 chat 时 delegate 仍照常发心跳）。本帧对 delegate 的唯一实际形态是取消受理预告 `state="cancelled"`（`hub.cancel` 先行播报、台账仍是 running），权威终态以随后的 `task_ended` 为准（§3.4 的取消终局）。
- `event_id>0` 落库可回放；前端只更新已存在视图的 `state`，未知任务直接忽略、绝不新建。

### 2.5 `task_ended`（终态帧，外壳口径）

```json
{
  "kind": "delegate",
  "task_id": "d-9f2c41ab7e03",
  "owner_task_id": "task-父聊天任务",
  "state": "completed",
  "reason": "",
  "finished_at_iso": "2026-12-18T10:05:00",
  "payload": {
    "result": {
      "summary": { "name": "摘要", "value": "已汇总 3 份资料" }
    },
    "runtime": {
      "llm_call_count": { "name": "LLM轮数", "value": 6 },
      "tool_calls":     { "name": "工具调用", "value": 9 },
      "tool_chain":     { "name": "工具链", "value": ["searchweb", "read"] },
      "current":        { "name": "当前动作", "value": { "type": "final", "tool": "", "summary": "完成" } },
      "status":         { "value": "completed" },
      "artifacts":      { "name": "产出物", "value": ["报告.md"] }
    }
  }
}
```

外壳逐字段口径（两槽内条目见 §2.7 与第 3 章）：

| 键 | 类型 | 出现 | 口径 |
|---|---|---|---|
| `kind` / `task_id` / `owner_task_id` | str | 恒有 | 身份三件套 |
| `state` | str | 恒有 | `completed` / `failed` / `cancelled`（生命周期词表，非 tool 三态） |
| `reason` | str | 恒有 | 成功为 `""`；失败为 `timeout`（细分错误类型为 timeout 时）或 `error`（其余业务失败与异常路径）；取消收敛为 `""`/`killed`/`error`（组合矩阵见 §3.3） |
| `finished_at_iso` | str | 恒有 | 终态时刻 ISO 串 |
| `payload.result` | 条目表 | 恒有 | delegate 只两键：`summary` 恒有、`error_type` 仅失败（第 3 章） |
| `payload.runtime` | 条目表或 null | 键恒在 | 六条目快照：`finish`/`_converge` 落终态前收尾再采一次回填本槽，采不到保留最近心跳快照，从未成功采样才为 `null`；由 `_ended_data` 注入 |

生产路径三条、形状一份：正常完成/失败由后台协程 `finally` 中 `hub.finish` 落定（取消路径跳过 finish）；取消由看护 `_converge` 收敛；对账孤儿（执行体已退出未回报）由周期对账 `_converge` 收敛，差别只在 `reason`。前端收到后一次解包两槽写终态与结果，并立即触发一次全量快照对账。

### 2.6 内容流中的 delegate 启动工具结果（定位指针，非生命周期帧）

术语先行对齐（沿 [21] §2.1 与后端 `chat_routes.py` 的既有口径，不另造词）：

- **内容流**：`/chat/stream/{task_id}` 会话内容流——即父任务（chat）回合的执行流（thought/action/observation 等步骤帧走这条通道），与 `/chat/events` 生命周期流职责正交；
- **本节对象**：父任务在内容流中调用 delegate 工具（`background=true`）那一轮 FC 轮的 **tool result 消息**（与同轮 assistant 的 delegate tool_call 配对的 tool 消息）。它**不是 subagent 内部 loop 的步**：子 agent 的 loop 在后台协程内运行（`_execute_background_delegate` 建协程 → 子 agent 跑自己的 react 循环），其内部步骤不进内容流，只经采样进心跳 `runtime`（§2.7）；
- **定位指针**：该 tool result 的 `data{delegate_id}`——只定位台账记录，不承载状态机（同 shell 启动工具结果的 `{shell_id, output_file}`，[21] §2.1① 定位指针）；状态仍须去生命周期流（started/heartbeat/ended）与台账快照（第 4 章）取；
- 它与 §2.1.1/§2.1.2 的 `ready`/`ping` **没有对应关系**：那两帧是 `/chat/events` 连接层帧，本节是内容流中的 tool result 消息。

该 tool result 的 `data` 只带这一个键：

```json
{ "data": { "delegate_id": "d-9f2c41ab7e03" } }
```

外层仍是工具三态信封 `{code, data, message}` + `llm_data{summary, action, status{exec_code, message, hint}, duration_ms}`：成功启动时 `summary` 为短状态句、`status.hint` 承载行为约束（完成后自动通知、不要轮询或重复执行、继续不重叠工作或告知用户后结束本轮），`data` 只留 `delegate_id` 一键。

与 started 帧的关系是**两通道竞态**：内容流定位指针与生命周期流 `task_started` 分属两条独立通道，谁先到前端不保证；工具行拿到 `delegate_id` 后拼 `delegate:{id}` 键找顶栏图标，找不到（started 未到）就等快照对账补建，不自行造视图（[21] §2.2 注、§8.10.1 同口径）。

---

### 2.7 `runtime` 槽六条目（运行采样，`payload` 的流）

本节只讲 `payload` 的 **`runtime` 槽**：运行期由采样器现采的六个条目（轮数、尝试链、当前动作、状态、产出物）。它与下一章（第 3 章）的 `result` 槽同为 `{name?, value}` 条目表，分章依据只有一条——两者生产者与生命周期相反：`runtime` 是 Hub 采样产出的**流**（每拍替换）、`result` 是 adapter 一次性写入的**终态事实**（[21] §2.3.1 既有分工）。本节顺序固定为：§2.7.1 结构位置（JSON，由心跳帧、`/current` 与 `/result` 响应、终态帧三个载体位置依次给出，快照无此槽）→ §2.7.2 字段总表 → §2.7.3 采样生产与净化 → §2.7.4 三项单独口径。各通道携带关系见 §5.3 矩阵，本节不重复。

#### 2.7.1 结构位置：六条目住在 `payload.runtime`，四个载体同路径

采样器只生产这一份条目表，**不从属于任何一帧**；Hub 在下表四处调用它，结果放进同一路径（心跳只是周期性发送当前快照的载体之一）：

```json
// ① SSE 心跳帧：信封.data.payload.runtime（event_id=0，见 §2.3）
{ "event_id": 0, "type": "task_heartbeat", "session_id": "s1",
  "data": { "kind": "delegate", "task_id": "d-…", "owner_task_id": "…",
            "session_id": "s1", "state": "running", "elapsed_s": 62.3,
            "heartbeat_interval_s": 20, "hb_seq": 3,
            "payload": { "runtime": { "llm_call_count": { "name": "LLM轮数", "value": 6 },
                                      "tool_calls":     { "name": "工具调用", "value": 9 },
                                      "tool_chain":     { "name": "工具链", "value": ["…"] },
                                      "current":        { "name": "当前动作", "value": { "type": "action", "tool": "read", "summary": "…" } },
                                      "status":         { "value": "running" },
                                      "artifacts":      { "name": "产出物", "value": ["…"] } } } } }

// ② GET /current 与 GET /result 响应：data.payload.runtime（无 SSE 信封，data 即运行态对象 R；
//    /result 在同级另有 result 槽，见第 3 章）
{ "success": true, "message": "ok",
  "data": { "task_id": "d-…", "kind": "delegate", "owner_task_id": "…", "session_id": "s1",
            "state": "running", "elapsed_s": 62.3, "heartbeat_interval_s": 20,
            "payload": { "runtime": { "…六项同上…" } } } }

// ③ task_ended 帧：data.payload.runtime（终态收尾采样，结构与①②同形，见 §2.5、§2.7.3）
{ "event_id": 20, "type": "task_ended", "session_id": "s1",
  "data": { "kind": "delegate", "task_id": "d-…", "owner_task_id": "…",
            "state": "completed", "reason": "", "finished_at_iso": "…",
            "payload": { "result": { "summary": { "name": "摘要", "value": "结论前200字" } },
                         "runtime": { "llm_call_count": { "name": "LLM轮数", "value": 6 },
                                      "tool_calls":     { "name": "工具调用", "value": 9 },
                                      "tool_chain":     { "name": "工具链", "value": ["…"] },
                                      "current":        { "name": "当前动作", "value": { "type": "final", "tool": "", "summary": "完成" } },
                                      "status":         { "value": "completed" },
                                      "artifacts":      { "name": "产出物", "value": ["…"] } } } } }

// ④ GET /bg-tasks 快照：无 runtime 槽（§4.2 的 items[] 里没有这个键）
```

#### 2.7.2 字段总表（六个键一次列全，本节后面不再重复定义）

先看这六个键拼成的完整对象（即 §2.7.1 三个位置里 `runtime` 槽的内部结构，`artifacts` 有产出才加键）：

```json
"runtime": {
  "llm_call_count": { "name": "LLM轮数", "value": 6 },
  "tool_calls":     { "name": "工具调用", "value": 9 },
  "tool_chain":     { "name": "工具链", "value": ["searchweb", "read"] },
  "current":        { "name": "当前动作", "value": { "type": "action", "tool": "read", "summary": "…" } },
  "status":         { "value": "running" },
  "artifacts":      { "name": "产出物", "value": ["报告.md"] }
}
```

逐键说明（与上面 JSON 一一对应，不另列第二份字段定义）：

| 键 | 带 `name` | `value` 类型 | 出现条件 | 一句话口径 |
|---|---|---|---|---|
| `llm_call_count` | 有（`LLM轮数`） | int | 恒有 | 子 agent 已发生的 LLM 调用轮次 |
| `tool_calls` | 有（`工具调用`） | int | 恒有 | 尝试集去重计数 `len(chain)`（含被拦截/拒绝的尝试，见 §2.7.4 第 1 项），不是成功执行次数 |
| `tool_chain` | 有（`工具链`） | list[str] | 恒有（可为空数组） | 按尝试顺序的工具名序列，最近 20 项（见 §2.7.4 第 1 项） |
| `current` | 有（`当前动作`） | dict 或 null | 条目恒有 | 最近一个非 chunk 步骤的投影；无新步骤时 `value` 为 `null`（见 §2.7.4 第 2 项） |
| `status` | **无** | str | 恒有 | 子 agent 内部状态机位（机读码，见 §2.7.4 第 3 项） |
| `artifacts` | 有（`产出物`） | list[str] | **有产出才有此键** | 遥测产出物路径，上限 10 项；每项取产出物对象的 `path`（缺则 `name`）或字符串，空串丢弃 |

读表注意：只有 `current.value` 可以为 null；其余五项在采样成功时恒有值，缺键表示本拍没有这项采样、前端保留旧值（§5.1）。`artifacts` 缺键与空数组不是一回事——后端只在非空时才加这个键，前端以「键存在且为数组」承接。

#### 2.7.3 采样生产与净化（谁采、怎么采、采不到怎么办）

**谁生产、怎么调用。** 生产者只有一个：`sample_delegate_runtime`（`app/services/task/subagent_step_reader.py`）。后台入口把它注册为台账的采样回调 `rec.sample`，并持有增量游标 `{"i", "seen", "chain", "last"}` 与采样锁——每拍只处理游标之后的新步骤，不全量重扫。四个载体通道调用的是同一条链：`Hub._runtime_state(rec)` → `rec.sample()` → `sample_delegate_runtime(子 agent, cursor)` → 净化（见下）。差别仅在触发方：心跳由心跳循环到期触发（额外附加 `hb_seq`），`/current`、`/result` 由 GET 请求现场触发，终态帧由 `finish`/`_converge` 在落终态前收尾再采一次。

**采完先净化，再上路。** 结果经 `_sanitize_runtime_payload` 按三张表执法：`RUNTIME_PAYLOAD_KEYS[delegate]` 白名单（未知键剔除并记 error）、`RUNTIME_PAYLOAD_TYPES[delegate]` 类型表（错型字段单剔、合法字段保留）、`RUNTIME_DISPLAY_KEYS[delegate]` 带名白名单（五键可带 `name`，其余一律剥除——`status` 即使采样器带了名也会被剥）；`current` 还要按嵌套白名单 `NESTED_RUNTIME_KEYS` 递归净化（子字段非 str 剔除，见 §2.7.4 第 2 项）。

**采不到时保留什么。** 采样器返回 None（子 agent 尚未建出/已回收）或抛异常时，`_runtime_state` 不覆盖台账上的最近快照：`runtime` 保留最近一次成功采样，**从未成功过才为 `null`**（台账初始缺省即 null）。终态落定后 `rec.sample` 被断开（置 None），此后 `/current` 不再采样、只返回保留的最后快照。前端同理以末次成功采样显示，不画假数据。

#### 2.7.4 三项单独口径（链、当前步、状态码）

**第 1 项：`tool_chain` 是「尝试集」，不是「已执行清单」。** 链的数据源有两类步骤：action 步（预览帧给全部待执行 call、canonical 帧给实际执行集）和 rejected 步（被拦截/拒绝/超时/未注册的工具，取 `tool_name`）。同一步号内三者取并集，按 `(步号, 工具名)` 有序去重——预览先到、canonical 是其子集、rejected 补上被拦截的工具，去重后单计、保持尝试顺序。结果是链里会出现实际没执行成功的工具名（例如被拒的 `read`），这是刻意的审计口径，不要按「执行过的工具」解读；同理 `tool_calls` 计数（累积链截断前的长度）含这些尝试项。上限：回传只取最近 20 项（`_TOOL_CHAIN_MAX`），超限时 `tool_calls` 仍报全量去重计数（可大于 20），两者不要互相推导；前端浮层只显前 8 项并折叠（§5.2）。终态同口径：终态帧的链由持久化步骤按同一规则重建（`build_tool_chain`），未持久化时查空返回空链；运行期内存链与终态重建链在最后几项上若有差异，以终态帧为准。

**第 2 项：`current` 是三键小对象。** 它取最近一个非 `chunk` 步骤投影，恒为三键（净化后子键集与 `NESTED_RUNTIME_KEYS[delegate][current]` 断言守恒）：`type` 为步骤类型原样（`thought`/`action`/`observation`/`rejected`/`final` 等，`chunk` 步不更新）；`tool` 为该步首个工具名（action 步取 `tools[0].tool`，rejected 步取 `tool_name`，其余为 `""`）；`summary` 为该步 `summary`（缺则取 `response`）前 200 字。前端解包时三键各自按 str 校验（非 str 降级空串），条目 `value` 为 null 时整项置 null（§5.1）；浮层把 `tool` 与 `summary` 拼成「工具：摘要」首行展示，`type` 不单独成行。

**第 3 项：`status` 是机读码，注意新旧口径。** 现行口径（2026-12-17 起）取 `AgentStatus.value` 短名；前端浮层映射词表为 `idle` 空闲、`thinking` 思考中、`executing` 执行中、`completed` 已完成、`failed` 失败、`cancelled` 已取消、`retrying` 重试中、`suspended` 已暂停，未知值原样透出。修正前采样器用 `str(status)`，上报的是 `AgentStatus.THINKING` 一类裸枚举名——因心跳不落库不回放，此差异只影响修正前已下发的瞬时帧，排查历史日志须按时间判定，不要拿旧日志反推现契约。最后分清它与外壳 `state`：`state` 是后台任务生命周期（`running`/三终态，台账事实），`status` 是子 agent 内部相位（如 `thinking`/`executing` 同属 `state=running`）；前端状态行以 `state` 为准，仅不一致时附显子任务相位（§5.2）。

---

## 第 3 章　`result` 终态条目逐字段

本章只讲 `payload` 的 **`result` 槽**：任务终了时写入的一次性事实，只有两个键（`summary`、`error_type`）。它与 §2.7 `runtime` 槽的分工在 §2.7 开头已对照：`result` 由 adapter 在 `finish` 时写入台账 `rec.result`、落定后不变，运行期只是登记缺省空条目。本章顺序固定为：§3.1 结构位置（JSON）→ §3.2 字段总表 → §3.3 组合矩阵 → §3.4 缺省与取消终局 → §3.5 系统通知。

再强调一遍最易混的点：**本章内容不是采样得来的**——「采样」只指 §2.7 `runtime` 的 `rec.sample` 回调（运行中反复现采）；`result` 是子 agent 运行结束后由 adapter 把执行返回值**组装**成条目、经 `finish` 一次性写入的（组装点见 §3.2 逐键说明、§3.4 写入时机）。终态帧里与它同级的 `runtime` 快照才是收尾采样，两者在同一帧内来源不同，不要混为一谈。
### 3.1 结构位置：两个键住在三个位置，层级各不相同

```json
// 位置一：task_ended 帧（event_id>0）—— data.payload.result，adapter 经 finish 写入的终态真值
{ "event_id": 20, "type": "task_ended", "session_id": "s1",
  "data": { "kind": "delegate", "task_id": "d-…", "owner_task_id": "…",
            "state": "completed", "reason": "", "finished_at_iso": "…",
            "payload": { "result":  { "summary":    { "name": "摘要", "value": "结论前200字" },
                                      "error_type": { "name": "错误类型", "value": "<仅失败时出现>" } },
                         "runtime": { "…六项，见 §2.7…" } } } }

// 位置二：GET /result 响应 —— data.payload.result，与位置一同形同源（台账 result 条目表并入）
{ "success": true, "message": "ok",
  "data": { "task_id": "d-…", "kind": "delegate", "owner_task_id": "…", "session_id": "s1",
            "state": "completed", "elapsed_s": 240.5, "heartbeat_interval_s": 20,
            "payload": { "result":  { "summary": { "name": "摘要", "value": "结论前200字" } },
                         "runtime": { "…六项，见 §2.7…" } } } }
//   运行期调用时只有缺省空条目 summary:{value:""}，不得以「有 result」判终态（§3.4）。

// 位置三：GET /bg-tasks 快照项 —— data.items[].result，台账公开投影直挂项内，没有 payload 这一层
{ "success": true, "message": "ok",
  "data": { "count": 1, "metrics": null,
            "items": [ { "task_id": "d-…", "kind": "delegate", "owner_task_id": "…",
                         "session_id": "s1", "label": { "…三条目，见 §2.2…" },
                         "state": "completed", "reason": "", "started_at_iso": "…",
                         "finished_at_iso": "…",
                         "result": { "summary":    { "name": "摘要", "value": "结论前200字" },
                                     "error_type": { "name": "错误类型", "value": "<仅失败时出现>" } } } ] } }
```

不在场的两个通道同样定死：**心跳帧与 `GET /current` 都不带 `result` 槽**（心跳 `payload` 只有 `runtime` 一键，`/current` 的 `payload` 也只有 `runtime`）。所以终态结论的到达路径只有三条：终态帧直达、展开面板拉 `/result`、断线后快照对账补齐（§5.3 通道矩阵）。

### 3.2 字段总表（两个键一次列全）

| 键 | 带 `name` | `value` 类型 | 出现条件 | 口径 |
|---|---|---|---|---|
| `summary` | 有（`摘要`，仅真终态带名） | str | 真终态恒有；运行期/取消为缺省空条目 `{value:""}` 且无 `name` | 子 agent 结论原文节选（见下） |
| `error_type` | 有（`错误类型`） | str | **仅失败时出现**（成功与取消无此键，不留空值占位） | 细分错误类型（见下），不是 Hub 治理词 `reason` |

逐键说明：

- **`summary.value` 怎么来的**：后台协程执行返回后计算 `_result_summary`（业务路径与回灌父 LLM 的 inbox 全文同源——inbox 给全文，超长由父侧保尾兜底，Hub 台账只存短引用）。正常返回时：成功取结果正文，失败取正文（缺则错误消息，再缺则 message），均截前 200 字、超长加 `…`。未捕获异常路径不取文本，`value` 留空串——异常信息只进 `error_type` 类名与 inbox outcome（矩阵见 §3.3）。另注意与 shell 的 `summary` 不同：shell 是固定结论词表（执行完成/失败/超时…），delegate 是**结论原文节选**，每任务内容不同，前端不得按词表匹配它做判断。
- **`error_type.value` 怎么来的**：业务失败取执行结果的结构化 `error_type`（缺则 `reason`，再缺则字面 `error`）；未捕获异常取异常类名（如 `TimeoutError`）。它只进 `result` 条目做保真透传，不污染 Hub 治理用的 `reason` 词表——`reason` 只认 `"" / timeout / oversize / killed / error` 五值，delegate 实际产出 `""`/`timeout`/`error`（取消终局另有 `killed`），不出现 `oversize`。

### 3.3 组合矩阵：四种结局下四个键各是什么

| 键 | 成功 | 业务失败 | 异常失败 | 取消终局 |
|---|---|---|---|---|
| `state`（外壳） | `completed` | `failed` | `failed` | `cancelled` |
| `reason`（外壳） | `""` | `error_type=timeout` 时 `timeout`，其余 `error` | `error` | `""`（按时退出）/ `killed`（看护超时）/ `error`（对账孤儿收敛） |
| `result.summary` | 有（结论节选） | 有（失败正文节选） | 有条目（`value` 为空串） | 缺省空条目 `{value:""}` |
| `result.error_type` | **无** | 有 | 有（异常类名） | 无 |

读法：先看 `state` 定结局，再看 `reason` 定治理归类，最后看 `error_type` 定细分原因；成功与取消都不存在 `error_type` 键，前端不得用「无此键」之外的猜测补原因，失败细节文本读 `error_type`（浮层状态行附显）。

### 3.4 缺省条目与两种终局（正常写入 / 取消收敛）

按时间顺序读这一节，三个状态依次出现：

- **登记时（运行期）**：台账 `result` 按缺省键预置——delegate 只给 `summary` 一键，空条目 `{value: ""}` 且无 `name`。所以 `/result` 端点在运行期也会返回 `payload.result`（§4.4），前端**不得以「有 result」推断终态**，终态只看 `state`。
- **正常/失败终局**：`finish` 把真值条目写进同一槽（`summary` 带名，失败另加 `error_type` 带名），经 `RESULT_PAYLOAD_KEYS[delegate] = {summary, error_type}` 白名单执法（未知键拒收并记 error，Hub 不解释字段语义）。此后该槽不再变化，快照与 `/result` 读到的都是这份真值。
- **取消终局**：后台协程被取消时跳过 `finish`，由 Hub 看护收敛出 `task_ended(state=cancelled)`；这一路无人写入真值，`result` 保持登记缺省空条目（`summary` 空值、无 `error_type`），`runtime` 为收敛前再采一次的快照（采不到保留最近心跳快照，从未成功才为 null，与 `finish` 的终态补偿采样同口径，见 §2.7.3）。时序上先有受理帧（§2.4，`state=cancelled` 但台账仍 running）、后有终局帧，前端须容忍这段中间态。

---

### 3.5 运行完成后的系统通知（不在 result 槽内，与 `summary` 分工）

后台 subagent 完成后还有一条**给父 LLM 的通知链**，它不是 bg 帧、不进 `payload.result`/`runtime`，前端图标不靠它刷新（终态刷新靠 `task_ended` + 对账）。触发点在后台协程的 `finally`：落终态（`hub.finish`，§3.4）之后调 `handle_delegate_completion(delegate_id, session_id, parent_task_id, outcome)`，其中 `outcome` 是完成通知正文（成功为「委派subagent[描述] {id} 完成: {结论文本}」、失败为「…失败: {失败文本}」、异常为「…失败（异常类名）: {异常信息}」；取消传播期投递被取消捕获、不投）。

投递走 shell/subagent 共用的通用路由 `deliver_background_result`（`app/services/chat/background_notifier.py`），按会话活跃情况两级判定：

1. **会话有活跃任务且非僵尸** → `inject_system_notice(active_tid, outcome)` 投进该任务 inbox，父任务下一轮吸收为一条 `system_notice` 消息（父 LLM 由此得知后台委托已完成）；返回 `delivered` 或 `persisted`（inbox 满时已落库）都算已交付，不再重复落库；
2. **目标僵尸 / 无活跃任务 / 注入未落库且已非活跃** → 先看会话内有无新的活跃任务可注入，都没有再 `resume_session_with_notice(session_id, outcome, notice_id="delegate:{delegate_id}", source_task_id=父任务)` 自动续跑一轮（wake-on-idle）；若目标仍活跃（running/paused）但注入真失败，则返回未交付、**不走续跑**。

两级都失败时由 delegate 侧自己兜底（与 shell 落盘兜底是两种落法，在此分清）：`handle_delegate_completion` 在未交付且 `outcome` 非空时以 `insert_user_message(session_id, content=outcome, msg_kind="system_notice")` 落库（chat 库事务重试 3 次），父任务下次加载历史时吸收；无会话归属则跳过投递只记 warning，落库再失败也只记 warning、不反噬终态落定。

与本章 `summary` 的分工一句话：**同一份结论文本，台账 `result.summary` 是给前端看的前 200 字短引用，系统通知 `outcome` 是给父 LLM 看的全文**（超长由父侧临时历史保尾兜底）；异常路径前端只能从 `error_type` 看到类名，异常正文只存在于通知与 inbox 里。

**投递数据的组装结构（代码口径，逐字段）**——投递包里没有 JSON 结构化字段，只有一个拼好的正文字符串加路由参数，分三层看清：

```text
第 1 层｜正文 outcome（str，纯文本拼装，无子字段）:
  正常返回:  outcome = "委派subagent[{description}] {delegate_id} {完成|失败}: {_text}"
             ├ description = 本次委托简述原文（仅正常返回路径带此段）
             ├ delegate_id = "d-…" 本地 id
             ├ 状态词     = 执行结果 status 为 success 时「完成」，否则「失败」
             └ _text      = 成功时 result.content；业务失败时 result.content
                            （缺则 error_message，再缺则 message）
  异常路径:  outcome = "委派subagent {delegate_id} 失败（{异常类名}）: {异常信息}"（无 [description] 段）
  取消路径:  outcome = "委派subagent {delegate_id} 因任务取消而终止"（随后 raise，投递被取消捕获，实际不投）

第 2 层｜路由参数（handle_delegate_completion → deliver_background_result）:
  { session_id        = 父会话 id（分流前查得，无则整链跳过投递）
  , source_task_id    = parent_task_id（父聊天任务 id）
  , notice_id         = "delegate:{delegate_id}"（仅续跑分支作通知标识，注入分支不落字段）
  , text              = outcome（第 1 层原文）
  , log_tag           = "subagent" }

第 3 层｜落地消息（注入与续跑两分支共用同一落库形态）:
  insert_user_message(session_id, content=outcome, msg_kind="system_notice")
    → chat_user_message 行 {session_id, content=outcome 全文, msg_kind="system_notice"}
  注入分支: 再 bind_message_to_task(执行期归属) + inbox 元组 (content, user_message_id) 入队，
            父任务下一轮吸收为 system_notice 消息进 LLM 上下文；
  续跑分支: 同一条落库消息作为新任务的通知消息（SYSTEM_RESUME 新任务，last_message=outcome）。
```

---

## 第 4 章　前端 GET 端点字段（拉取口）

### 4.1 统一外壳与校验分工

三个 GET 与工具级停止共用外壳 `{success: bool, message: str, data}`，其中单条两 GET（`/current`、`/result`）无台账时 `data` 为 null（不 404，前端静默降级），列表 GET 的 `data` 恒为对象。执法分工与 shell 相同、此处只点 delegate 相关差异：

- **推送帧**不走 Pydantic，靠信封校验门（§2.1）；
- **GET 出参**挂 Pydantic 模型（`BgTasksResponse` / `BgTaskRuntimeResponse`）：条目类 `BgTaskField` 与采样子模型 `BgTaskDelegatePayload`、`BgTaskDelegateCurrent`、`BgTaskPayload` 均 `extra="forbid"`，且子模型字段集与 `RUNTIME_PAYLOAD_KEYS`/`RUNTIME_PAYLOAD_TYPES`/`NESTED_RUNTIME_KEYS` 在**导入期断言守恒**——改任一侧键集，启动即报错，不靠运行期发现；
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

delegate 项 `items[]` 十键（公开投影白名单，无 `payload`）：

| 键 | 类型 | 口径 |
|---|---|---|
| `task_id` | str | `delegate_id` 本地 id（无前缀） |
| `kind` | str | 恒 `delegate` |
| `owner_task_id` | str 或 null | 父聊天任务 id |
| `session_id` | str 或 null | 归属会话；传 `session_id` 过滤时为空项按 owner 归属兜底纳入 |
| `label` | 条目表 | 与 started 帧 `payload.label` 同源同形三键（`agent`/`description`/`prompt`，各带 name） |
| `state` | str | `running` / `paused` / `completed` / `failed` / `cancelled` |
| `reason` | str | 运行中 `""`，终态见 §3.3 词表 |
| `started_at_iso` | str | 非空 ISO 串 |
| `finished_at_iso` | str 或 null | 运行中 `null`，终态为时间串（与 `started_at_iso` 可空性不对称） |
| `result` | 条目表 | 运行期只有缺省 `summary:{value:""}`（无 name）；终态为 `summary`（带名）+ 失败时 `error_type`（带名） |

快照**不给**的东西：`runtime` 六项、`elapsed_s`、`heartbeat_interval_s`、`hb_seq` 一律不带（锁内纯内存投影，不采样）。前端对账时先留存旧视图的二级承接字段再重建（§5.1；二级信息全貌见第 7 章），否则运行期遥测会被快照冲掉。终态保留窗：后端默认 300s 且最多 64 条（配置 `terminal_retain_seconds`/`terminal_retain_count`，任一触发即淘汰），前端视图保留 60s——快照里没有终态项不等于任务不存在。

### 4.3 `GET /chat/bg-tasks/{task_key}/current` 单条运行态（浮层补帧口）

响应 `data` 为运行态对象 R（与心跳 `data` 同构、仅差 `hb_seq`），无台账为 `null`：

| 键 | 类型 | 口径 |
|---|---|---|
| `task_id` / `kind` / `owner_task_id` / `session_id` | str | 身份四件套（`kind` 恒 `delegate`，`session_id` 可 null） |
| `state` | str | 当前台账状态 |
| `elapsed_s` | number | 已运行秒数，一位小数；终态以 `finished_at` 冻结 |
| `heartbeat_interval_s` | number | 当前配置间隔（缺省 20.0），前端据此校正失联阈值 |
| `payload` | object 或 null | delegate 恒为 `{"runtime": …}`（键恒在）；整包 null 只出现在无采样模型 kind |
| `payload.runtime` | 条目表或 null | §2.7.2 六条目同形；采样失败保留最近成功快照，从未成功才为 `null`（§2.7.3） |

不携带 `label`、`reason`、`started_at_iso`、`finished_at_iso`、`result`、`hb_seq`——运行口只回答「现在什么样」。定位是**浮层打开边沿的一次性新鲜采样**，采样链与心跳完全同一条、没有第二套采样逻辑：`GET` 处理函数（`chat_routes.py`）→ `hub.current(task_key)`（锁外）→ `_runtime_state(rec)` → `rec.sample()` 现场调用采样器（§2.7.3 调用链）→ 净化后写 `payload.runtime`；采样返回 None/失败时回落 `rec.runtime_payload` 最近快照，从未成功才为 null；终态记录的 `sample` 已断开，此口只返回保留快照。只对非终态 delegate 发起，合并规矩见 §5.1；打开期间不再重复拉，靠心跳续刷。

### 4.4 `GET /chat/bg-tasks/{task_key}/result` 展开态结果（输出口）

与 `/current` 同一响应模型、同一 R 外壳，唯一差别：**任何状态都在 `payload` 里并列台账 `result` 条目表**（以 `hub.describe` 公开投影并入，delegate 缺 `summary` 条目时补 `{"name": "摘要", "value": ""}`）：

| 状态 | `payload.result` 内容 |
|---|---|
| 运行中 | 登记缺省条目：`summary:{value:""}`（无 name；补条目时为带名空摘要，读值均空） |
| 成功终态 | `summary:{name:"摘要", value:"结论前200字…"}` |
| 失败终态 | 上行 + `error_type:{name:"错误类型", value:"…"}` |

其余键与 §4.3 逐字同口径（`payload.runtime` 六条目、采不到为 null；无台账 `data=null`）。变化信息只进 `payload` 一槽，禁止平摊回顶层。前端输出区对 delegate 只读 `data.payload.result.summary.value`（§5.2），以 `success` 先验外壳：失败响应走可重试路径、不入终态缓存。

### 4.5 对照：工具级停止回执与明确排除项

工具级停止 `POST /chat/bg-tasks/{task_key}/tool-cancel`（无 body，`task_key` 只走路径，`source` 查询参缺省 `user_requested`）回执 `data` 五键：`task_key`（回显含冒号原串）、`state`（受理后台账状态，终态为终态词）、`matched`、`requested`、`already_requested`、`already_terminal`（四计数）。文案映射：`requested>0` → 「已请求取消」；命中但 `requested=0` → 「无需重复取消」（`success=true`）；`matched=0` → `success=false`「任务不存在或已释放」（`data` 仍带计数）；前缀非 `shell:`/`delegate:` → `success=false`「仅支持后台 shell/delegate 任务」、`data=null`。回执只是受理应答，真实终态以 §2.4/§2.5 两帧为准；前端无 store 级动作，浮层按钮组件内直调且不写假终态。

明确排除（不在 delegate 后台链路上）：

- **sessions 三 GET**（`GET /sessions/tasks/running`、`/sessions/tasks/{task_id}`、`/sessions/{session_id}/tasks`）读前台 `chat_tasks` 台账，delegate 不在其中，前端不得拿它们找 delegate 状态；
- **会话级取消** `POST /chat/stream/cancel/{task_id}` 杀 owner chat 并级联名下全部后台任务（含 delegate），只想停单个 delegate 必须用工具级停止；
- WebPush 不推 delegate 终态（只推 `kind=chat`），delegate 完成靠 inbox 回灌父 LLM 续跑（§6.1），不经推送通知。

---

## 第 5 章　前端承接与消费落点字段映射

### 5.1 `BgTaskView` 承接字段（单一解包口）

后端条目在前端只有一个解包口 `applyRuntimePayload`（心跳/`task_ended`/`/current` 三路共用），整表承接 `runtimePayload` 与 `result`，并对 delegate 同步六项逻辑承接字段（缺失保留旧值、类型不符丢弃本项）：

| 后端条目键 | `BgTaskView` 承接字段 | 承接条件 |
|---|---|---|
| `llm_call_count.value` | `llmCallCount` | number 才承接 |
| `tool_calls.value` | `toolCalls` | number 才承接 |
| `tool_chain.value` | `toolChain` | 数组才承接，元素过滤为 string |
| `artifacts.value` | `artifacts` | 数组才承接，元素过滤为 string |
| `status.value` | `delegateStatus` | string 才承接 |
| `current.value` | `delegateCurrent {type, tool, summary}` | 对象则三键各自按 string 降级（非 str 空串）；为 null 则整项置 null |
| `result`（整槽） | `result` | 对象时整表替换 |
| `runtime`（整槽） | `runtimePayload` | 对象时整表承接（条目 `name` 供浮层取显） |

`payload` 为 null/非对象时解包口直接返回、不动遥测；快照对账（§4.2）重建视图时按同名字段把旧视图的 `llmCallCount/toolChain/toolCalls/artifacts/delegateCurrent/delegateStatus` 六项留存回填，快照本身不带这些字段。

### 5.2 浮层与输出区读口（delegate 专项）

- **状态行**：外层 `state` 文案与 tone 走单源映射；非失联时 `delegateStatus` 与外层 `state` 一致不显、不一致才在状态行尾附「· 子任务{中文相位}」（§2.7.4 第 3 项词表，未知原样），失联时状态行只显失联文案、不附相位。
- **基础行**：`label` 条目表按后端顺序渲染（类型/描述/说明）；终态「输出结果」行对 delegate 是 `result.summary` 短显（60 字截断，`title` 全文悬停），无摘要时显「（无结果摘要）」。
- **代理明细分区（二级信息）**：字段来源链、五行组装与截断/字体规则集中见第 7 章（§7.2–§7.3），本节不重复；此处只定性：值读 §5.1 承接字段，行名优先取条目 `name`、缺省回落同名中文，无有效行时整分区不渲染。
- **输出区**（`BgOutputPanel`）：delegate 只读 `payload.result.summary.value`（运行期通常为空串，终态为结论节选）；非终态 delegate 不渲染输出区（无摘要也无 tail，不画「暂无输出」占位），shell 运行期照旧读 `tail`。输出区标题与 PillTip 分区标题同级加粗强色（§4.4 的拉取时机不变：展开才拉、终态 LRU 不重拉、失败可重试）。
- **标题与读屏**：浮层标题优先 `label.agent` 短标识（无则回落拼接文本），36 字截断；图标与浮层 dialog 的 aria-label 统一截 `ARIA_SUMMARY_MAX`（80 字）单源，长 prompt 全文由浮层承载。

---

### 5.3 两槽通道矩阵：各经哪条通道、给谁用

两个槽的采集成果不是给某一个端点专用的：**同一份采样/终态事实经多条通道下发，前端在各通道用同一个解包口（`applyRuntimePayload`）收口**，只是每条通道携带哪一槽、消费方读哪一槽不同。下表按通道逐行定死（`✅`=携带并被消费，`—`=不携带）：

| 通道 | `runtime` 槽 | `result` 槽 | 前端消费方与用途 |
|---|---|---|---|
| `task_heartbeat` 帧 | ✅ 六项（采样失败保留最近快照） | — | `applyHeartbeat` → 解包承接六项 + `runtimePayload`；是浮层代理明细的常态数据源（`/current` 仅开浮层边沿补一帧），`lastBeatAt` 同时驱动失联/新鲜度判定；不建视图 |
| `task_ended` 帧 | ✅ 收尾采样快照 | ✅ `summary`（失败另加 `error_type`） | `applyEvent` 一次解包两槽：`result` 整表承接写终态结论，`runtime` 承接六项终值；随即触发一次全量对账 |
| `GET /current` | ✅ 现场采样六项 | — | `refreshCurrent`：浮层打开边沿补帧，只合并 `state/elapsed_s/heartbeat_interval_s/payload`，以 `hbSeq` 水位防迟到覆盖；**不是终态结论来源**（终态/ chat 直接跳过不拉） |
| `GET /result` | ✅ 携带（同一采样器现场采样，响应与 `/current` 同形） | ✅ 并入台账 `result`（运行期为缺省空条目） | `BgOutputPanel` 展开时拉取：delegate **只读 `result.summary`**，响应里的 `runtime` 槽 delegate 面板不读（shell 才读 `runtime.tail`）；不得以「有 result」判终态，只看 `state` |
| `GET /bg-tasks` 快照 | —（不采样、不带遥测） | ✅ `items[].result` 整表 | `reconcile` 重建视图：`result` 整表承接，终态结论在终态帧丢失时由此补齐；`runtime` 六项与 `runtimePayload` 靠对账前留存的旧视图回填，快照本身不会凭空恢复 |
| 内容流（父回合） | — | — | 两槽都不经内容流下发前端；父 LLM 读的是 inbox 结论全文与启动定位指针（§2.6），不读 Hub 台账短摘要；WebPush 亦不推 delegate 终态（只推 `kind=chat`），工具行状态点只读视图 `state` |

一句话归纳分工：**心跳帧是 runtime 的日常渠道，`/current` 是浮层打开时的一次性补帧，终态帧是两槽的收尾交接，`/result` 是展开面板读结论的专用口，快照是断线重建时 result 的兜底真源、runtime 的留存（而非重采）来源。**

---

## 第 6 章　时序、可靠性与 shell 对照

本章回答两个问题：一条后台委托的消息**按什么顺序流动**（§6.1 时序图)、**丢了怎么补回来**（§6.2 可靠性图）；§6.3 是与 shell 的字段差异速查表。前面各章讲「每条消息里有什么字段」，本章讲「这些消息在时间上怎么排布、缺了靠什么兜」。

### 6.1 生命周期时序（delegate 后台模式）

本节回答：一条后台委托从启动到终态，消息按什么顺序流动。先看图 6-1，再看图下注记：

```text
图 6-1　一条后台委托的生命周期（delegate 后台模式）
┌─ ① 启动 ────────────────────────────────────────────────────────┐
│ 配额预占 → 登记 Hub ─┬─ 生命周期流: task_started（建图标，§2.2）   │
│                      └─ 内容流工具结果: delegate_id 定位指针（§2.6）│
│    两通道竞态：谁先到前端不保证；started 缺失时由快照对账补建图标   │
│    配额/登记失败 → 无帧，错误只在工具行显示（§1.2）                │
└──────────────────────────────┬───────────────────────────────────┘
                               ▼
┌─ ② 运行期（子 agent 在后台协程内自跑，不逐条推前端）──────────────┐
│ task_heartbeat 每拍：runtime 六项增量采样（§2.3、§2.7）            │
│ ping 每 20s：只保活连接（§2.1.2，与心跳互不相干）                  │
│ 前端按需拉取（不改变后台运行）：                                   │
│   浮层打开边沿 → GET /current 补一帧新鲜运行态（§4.3，只拉一次）   │
│   展开输出区   → GET /result 读 result.summary（运行中为空摘要）   │
└──────────────────────────────┬───────────────────────────────────┘
                               ▼
                      是否被取消？（工具级停止 / 会话级级联）
                     ┌─────────┴─────────┐
                    是                    否（正常跑完）
                     ▼                     ▼
┌─ ③ 取消两帧 ──────────────────┐  ┌─ ④ 终态 ──────────────────────┐
│ 受理帧 task_status_changed    │  │ task_ended 落库（completed/  │
│   (state=cancelled，先行预告)  │  │   failed，result 真值写入）   │
│ → 看护等执行体退出（默认 8s） │  └──────────────┬────────────────┘
│ → 终局帧 task_ended           │                 │
│   (state=cancelled，唯一权威) │                 │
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
2. 运行期前端能看到的只有心跳采样与按需拉取三口（`/current` 补帧、`/result` 看输出、快照对账），子 agent 内部每一步不逐条上屏。
3. 取消的中间态要容忍：受理帧后 `state` 已显示 cancelled，但台账仍 running、终局帧未到（§3.4）。
4. 终态后心跳停发，前端遇终态视图不再消费迟到心跳（§6.2 去重层）。

### 6.2 可靠性与补帧路径

本节回答：帧丢了、断线了、迟到了，靠什么补回来、靠什么防误判。先看图 6-2（六层防线，从下往上兜底）：

```text
图 6-2　可靠性分层（从真源到判定，共六层）
┌─ ⑥ 对账层（60s 周期 + 每次 ready/终态触发）─────────────────────┐
│ 全量快照对账为准；重建保留旧六项承接与遥测水位；在途增量先缓冲、   │
│ 落地后重放（防清表吞量）；形状校验失败拒绝应用、保留现量           │
├─ ⑤ 判定层（失联灰化）──────────────────────────────────────────┤
│ 通道健康（45s 内收到过任何帧，含 ping）∧ 非终态 ∧ 非暂停         │
│ ∧ 连续 3 拍无心跳 → 才标 stale；delegateStatus 相位不参与判定     │
├─ ④ 去重层（防重复/迟到）────────────────────────────────────────┤
│ 持久帧按 (taskKey, event_id)；心跳按 (taskKey, hb_seq) 守单调；    │
│ 迟到 /current 响应以 hbSeq 水位丢弃，不按到达时间猜新旧           │
├─ ③ 补帧层（心跳不可再生时的替补）────────────────────────────────┤
│ 心跳 event_id=0 不落库、断线补不回 → /current 现场采样补一帧、    │
│ 终态 runtime 收尾采样兜底；采样失败沿用上一份快照且照常推进 hb_seq │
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

本节是查表节：登录对照 shell 基准，一眼看清 delegate 差在哪几处。信封、两槽、条目规则、三 GET 外壳等其余维度与 shell 完全相同，不在此重复（见 [21] 第 8 章）。

| 维度 | shell | delegate（本文） |
|---|---|---|
| `label` 键 | `command` / `shell_type?` / `cwd?` | `agent` / `description` / `prompt` |
| 定位 id | `task_id=bgsh_*`，另有输出文件 `ref` | `task_id=delegate_id`，无 ref（不产出文件） |
| `runtime` 键 | 五项：`output_bytes/sampled_lines/tail/truncated/exit_code` | 六项：`llm_call_count/tool_calls/tool_chain/current/status/artifacts` |
| 带名 runtime 键 | `tail`、`exit_code` | 前五项（除 `status`）全部带名 |
| `result` 键 | `ref/summary/status` 恒有，`detail/exit_meaning/duration/output` 条件 | `summary` 恒有，`error_type` 仅失败 |
| 摘要形态 | 固定结论词表（数值另有条目） | 结论原文前 200 字 |
| 状态三态 | `result.status`（success/warning/error） | 无此键；成败看外壳 `state`，细分看 `error_type` |
| 退出码 | `runtime.exit_code` | 无退出码概念 |
| 输出读口 | `/result` 读 `runtime.tail` | `/result` 读 `result.summary` |
| 暂停 | 无（`can_pause=false`） | 无（同左） |
| 终态出口 | `_wait_and_notify` 收件箱续跑 | inbox 回灌父 LLM + usage 并父账 |
| WebPush 终态 | 不推 | 不推 |

---

## 第 7 章　二级信息（delegate 代理明细）

本章只讲**二级信息**：delegate 浮层里「代理明细」分区显示的五行运行期明细——当前动作、LLM 轮数、工具调用、工具链、产出物。先

定性：二级在后端有对应字段组——`runtime` 采样六项（[21] 称「二级采样」），前端把其中五项组装成「代理明细」展示分区（出处：`BgBasePopover` 文档注释与二级独立文件）；后端字段定义仍只有采样（§2.7）与终态（第 3 章）两套，
二级不是第三套后端字段表。shell 只有一级（见 §7.1），delegate 一级、二级已接入。字段定义以 §2.7.2 为准，本章只讲二级的来源对应与组装显示。

### 7.1 一级与二级的定义（后端字段组与浮层分区一一对应）

先定性：该分级在后端有对应物、在前端有落点，两头都要交代——后端侧归二级的是 `runtime` 采样六项（[21] 称「二级采样」），只住在 `payload.runtime`（§2.7.1）；前端侧其中五项显示为代理明细行、`status` 只作状态行附显（归一级）。除此之外没有第三套后端字段表。逐级定义如下：

- **二级（代理明细分区）：delegate 独有的运行期明细分区，已接入、已上线。** 包含五行，顺序固定：当前动作 → LLM 轮数 → 工具调用 → 工具链 → 产出物（无有效行整区不渲染）。代码载体：独立文件 `bgDelegateSecondary.ts` 的 `delegateSecondarySection`（§7.2 来源链、§7.3 组装规则）。数据源只有 `runtime` 采样承接字段（§7.2），不含 `label` 条目、不含 `result.summary`、不含 `status` 相位（`status` 只附在状态行，见一级定义）。shell 在此级无内容（`sections()` 对 shell 只返回命令明细分支，不调二级组装）。

**后端二级字段清单（哪些键算二级、在哪些帧/响应里出现）**——六项都住在 `payload.runtime` 条目表里（路径与完整帧形见 §2.7.1），出现通道共四处，前两处是帧、后两处是 GET 响应；快照与 started/status_changed 帧都不带：

| 后端二级字段（`runtime` 键） | 带 `name` | 出现的帧 / 响应 | 前端归级 |
|---|---|---|---|
| `llm_call_count` | 有（`LLM轮数`） | 心跳帧 · `GET /current` · `GET /result` · 终态帧（均在 `payload.runtime`） | 二级行「LLM轮数」 |
| `tool_calls` | 有（`工具调用`） | 同上四处 | 二级行「工具调用」 |
| `tool_chain` | 有（`工具链`） | 同上四处 | 二级行「工具链」 |
| `current` | 有（`当前动作`） | 同上四处（条目恒在，`value` 可为 null） | 二级首行「当前动作」 |
| `artifacts` | 有（`产出物`） | 同上四处（有产出才有此键） | 二级行「产出物」 |
| `status` | **无** | 同上四处 | 一级状态行附显（采样六项之一，展示不独立成行） |

读法：前五项是严格意义的二级字段（采样侧产出、展示侧成行，§7.2–§7.3）；`status` 是采样侧的第六项、展示侧归一级，两头归级不同，引用时必须按此表分开说，不要笼统称「六项都是二级行」。

### 7.2 二级信息的采集方法与逻辑（采什么、怎么采、装到哪些帧和端点）

二级信息不是新端点现产的字段，而是后端采样器在运行期反复现采的一份条目表，再由多个载体通道下发、前端单一解包口承接组装。本节按三步写清：§7.2.1 采什么（每项的取数来源）→ §7.2.2 怎么采（增量游标、净化、失败保留）→ §7.2.3 装到哪些帧和端点（同一路径、四处出现）→ §7.2.4 采到之后供哪一行用（承接链与映射表）。字段定义以 §2.7.2 为准，本节只记采集与装载。

#### 7.2.1 采集者与每项的取数来源

唯一采集者是 `sample_delegate_runtime`（`app/services/task/subagent_step_reader.py`），由后台入口注册为台账采样回调 `rec.sample`（`_sample` 闭包持增量游标与采样锁）。六项各自的取数来源：

| 条目 | 取数来源（现采对象上的什么） |
|---|---|
| `llm_call_count` | 子 agent 对象属性 `llm_call_count`（已发生的 LLM 调用轮次） |
| `tool_calls` | 游标累积链长度 `len(chain)`（尝试集去重计数，见 §2.7.4 第 1 项） |
| `tool_chain` | 游标累积链尾部窗口 `chain[-20:]`（按尝试顺序的工具名序列） |
| `current` | 游标 `last`（最近一个非 chunk 步骤的 `type`/`tool`/`summary` 投影，见 §2.7.4 第 2 项） |
| `status` | 子 agent 状态枚举的 `value`（见 §2.7.4 第 3 项） |
| `artifacts` | 子 agent 遥测产出物列表（每项取 `path`，缺则 `name`，上限 10；为空则不加此键） |

链与当前步的两个计数/投影都来自**增量扫步**，不是全量重算：采样器持游标 `{"i", "seen", "chain", "last"}`，每拍只处理游标之后的新步骤（action 步取工具名、rejected 步取 `tool_name`，按 `(步号, 工具名)` 有序去重进链，非 chunk 步刷新 `last`），`i` 推进后下拍不重扫。

#### 7.2.2 采集逻辑（统一调用链、净化、失败保留、终态断开）

调用链统一为 `Hub._runtime_state(rec)` → `rec.sample()` → `sample_delegate_runtime(子 agent, cursor)`（采样锁串行）→ `_sanitize_runtime_payload` 净化，四个载体通道共用这条链（见 §7.2.3），差别只在触发方。净化三表执法、采样失败保留最近快照、终态断开采样三项细则见 §2.7.3，本节不重复。

#### 7.2.3 装载到哪些帧和端点（同一 `payload.runtime` 路径，四个载体）

同一份采样条目表经四个载体下发，路径恒为 `payload.runtime`（完整帧形见 §2.7.1），差别只在触发时机与前端用途；快照与 started/status_changed 帧不装载此槽：

| 载体 | 怎么装（触发时机） | 前端用途 |
|---|---|---|
| `task_heartbeat` 帧 | 每拍到期时 `_runtime_state` 现采后装入 `data.payload.runtime` 并附加信封外 `hb_seq`（§2.3） | 常态数据源：解包承接五项 + `runtimePayload`，刷新 `lastBeatAt` |
| `GET /current` | 请求到达时 `hub.current` 现场走同一采样链，装入 `data.payload.runtime`（§4.3） | 浮层打开边沿补一帧新鲜采样，只合并进承接字段 |
| `GET /result` | 同上一次现场采样装入 `data.payload.runtime`，并同级并入 `payload.result`（§4.4） | 响应携带但 delegate 面板不读此槽（只读 `result.summary`），搭载是端点同口径所致 |
| `task_ended` 帧 | `finish`/`_converge` 落终态前收尾再采一次，装入 `data.payload.runtime`（§2.5） | 解包承接六项终值，与同帧 `result` 一并落终态 |

#### 7.2.4 采到之后供哪一行用（承接链与映射表）

```text
sample_delegate_runtime 六项（§2.7，唯一生产者）
  └─ 经 heartbeat 帧 / GET /current / GET /result / task_ended 的 payload.runtime 下发（§5.3 通道矩阵）
       └─ bgTasksStore.applyRuntimePayload 解包（§5.1）
            ├─ llm_call_count → llmCallCount ─→ 二级行「LLM轮数」
            ├─ tool_calls     → toolCalls     ─→ 二级行「工具调用」
            ├─ tool_chain     → toolChain     ─→ 二级行「工具链」
            ├─ artifacts      → artifacts     ─→ 二级行「产出物」
            ├─ current        → delegateCurrent ─→ 二级首行「当前动作」
            └─ status         → delegateStatus ─→ 只附在状态行尾（§5.2），不单独成二级行
       └─ runtimePayload 整表另存（条目 name 供行名优先取用）
快照不带六项：reconcile 时旧六项承接字段与 runtimePayload 原样留存回填（§6.2 对账层），
故断线重连后二级区不空白、也不会凭空恢复已丢失的采样值。
```

五行逐行对应关系（数据行与显示行一一对应，行名键即采样条目键）：

| 二级行（显示名缺省值） | 数据源承接字段 | 行名取键（`nameOf`） | `value` 拼法 | 出现条件 |
|---|---|---|---|---|
| 当前动作 | `delegateCurrent` | `current` → 回落「当前动作」 | `{tool}：{summary}`（全角冒号连接、滤空项），超 60 字截断加 `…`，`title` 放拼接全文 | `delegateCurrent` 存在且 `tool`/`summary` 至少一非空 |
| LLM轮数 | `llmCallCount` | `llm_call_count` → 回落「LLM轮数」 | `{N} 轮` | `typeof llmCallCount === 'number'` |
| 工具调用 | `toolCalls` | `tool_calls` → 回落「工具调用」 | `{N} 次`（N 为尝试集去重计数，见 §2.7.4 第 1 项） | `typeof toolCalls === 'number'` |
| 工具链 | `toolChain` | `tool_chain` → 回落「工具链」 | 前 8 项以 ` → ` 连接，超出追加 ` → …还有 {N} 项`；`title` 放全链（` → ` 连接）；等宽 mono | `toolChain` 非空数组 |
| 产出物 | `artifacts` | `artifacts` → 回落「产出物」 | 全部路径以 `、` 连接；`title` 放同一全文；等宽 mono | `artifacts` 非空数组 |

边界定死两条，避免把相邻信息误算进二级：`status` 的去处是状态行附显（属一级状态行的一部分），不占二级行；`result.summary` 的短显在输出结果行（属一级），二级区不重复展示摘要全文（全文归输出区，§5.2）。

### 7.3 二级分区的组装与显示规则

组装函数 `delegateSecondarySection(task)` 只读上方承接字段组行，产物是一个 `PillTipSection` 对象（数据结构如下，`rows` 按下表顺序、缺项不出现；无有效行时整体返回 `undefined` 而不是空对象）：

```json
{ "title": "代理明细",
  "rows": [
    { "label": "当前动作", "value": "read：读取配置文件", "title": "read：读取配置文件" },
    { "label": "LLM轮数", "value": "6 轮" },
    { "label": "工具调用", "value": "9 次" },
    { "label": "工具链", "value": "searchweb → read", "title": "searchweb → read", "mono": true },
    { "label": "产出物", "value": "报告.md", "title": "报告.md", "mono": true }
  ] }
```

规则如下：

- **行序与内容**：以 §7.2 五行对应关系表为准（拼法、截断与出现条件不另列第二份口径）；行序固定为当前动作 → LLM 轮数 → 工具调用 → 工具链 → 产出物，缺项跳过不留空行。
- **行名来源**：优先取 `runtimePayload` 条目自带的 `name`（后端显示名），缺省才回落与采样器同名的中文常量（当前动作/LLM轮数/工具调用/工具链/产出物）——前端不维护字段→中文映射表，新增行时后端给名、前端零映射。
- **字体边界**：工具链、产出物两行用等宽字体（它们是机器链与路径串）；当前动作与两个计数行走正文字体。这与 shell 命令明细整区等宽的口径不同（现行修正见 [21] §9.4）。
- **空态**：五项皆无有效行时返回 `undefined`，整分区不渲染、不留空标题框；`current` 的条目在但 `tool` 与 `summary` 皆空时同样不组行。

---

## 第 8 章　三级信息（delegate 详细 step 过程，未接入）

本章只讲**三级信息**：delegate 的详细 step 过程（完整 loop step）。先定性：三级按 [11] 定案只有这一样、没有其他——原始全过程、体量大，不进浮层、不进任何帧的 `payload`，设计形态是点图标开右侧抽屉才按需拉取；shell 无三级。本章按「定义 → 内容形态 → 数据现状 → 读取口 → 前端缺口」顺序写清，结论先行：**后端数据已落库、读取口现成，前端抽屉未接**（未接入指 UI 未接，不指无数据）。

### 8.1 定义与边界（按 [11] 层级边界表）

三级用判别尺子的第三条判定：原始全过程、体量大、必须展开详情才看。边界纪律：三级只放完整 loop step，不放二级聚合（轮数/调用链等摘要归二级）、不放任何 base 字段（状态/结果/耗时永远在一级）；本级是二期项，与一期（base + 二级，已接入）的期次分工见 §1.5。UI 定案形态（[11] 交互框架）：hover 图标出浮层看一、二级，click 图标开右侧抽屉看三级，同一图标两个手势两种面。

### 8.2 三级信息的采集方法与逻辑（谁产生、怎么落库、装到哪里）

三级没有采样器、也不走任何帧通道：内容由子 agent 执行流自然产生，经落库桥被动记录，最后只经一个 GET 读取口按需拉取。本节按三步写清：§8.2.1 采什么（落库步类型表）→ §8.2.2 怎么采（产生、过滤、落库与两个 id）→ §8.2.3 装载到哪里（不装帧、只走读取口）。

#### 8.2.1 采什么（落库步类型与关键字段）

三级数据不是新字段表，而是子 agent 自己那套执行步骤流的落库子集。读取口的响应结构（见 §8.3）外层只有三键，每条 step 是落库的 `step_json` 原样对象，各类型关键字段如下（公共键 `type`/`step`/`timestamp` 恒有）：

| step `type` | 关键字段（除公共键外） | 说明 |
|---|---|---|
| `thought` | `content`/`thought`（思考正文）、`reasoning` | 子 agent 思考步（业务步） |
| `action` | `exec_type`、`tools[]`（每项 `tool`/`target`/`params`） | 工具调用步（业务步） |
| `observation` | `content`、`content_items`、`tool_result[]`（每项含 `llm_data`/`data_text`） | 工具结果步（业务步） |
| `rejected` | `content`（拒绝文案）、`tool_name`、`reject_type` | 被拦截/拒绝步（业务步，落库例外，见 §8.2.2） |
| `final` | `content`/`response`、`outcome`、`error_type`/`error_message`、`model`/`provider`/`api_base`、`accumulated_usage` 等用量字段、`duration` | 子 agent 收口步（业务步） |
| `start`/`stats`/`history_context`/`final_stats` | 各自的会话统计与起止字段 | 非业务步（落库但不计业务步） |
| `chunk`/`thought-start`/`usage`/`notice`/`interact` 等 | —— | **不落库**（仅 SSE 下发类，见 §8.2.2），抽屉读不到流式增量帧 |

注意 chunk 不在数据里：抽屉看到的是落库步序列，不是子 agent 的流式正文；这正是按需拉取（而非订阅）能成立的原因。

#### 8.2.2 怎么采（子 agent 产步 → sink 过滤 → 按子任务 id 落库）

采集不是轮询采样，而是执行过程的被动记录，分三步：

1. **产生**：子 agent 在其私有子作用域内跑 react 循环，每步经 StreamBuffer 发出（与主任务同型的步骤流，§8.2.1 的类型表就是这套流落库后的子集）；
2. **过滤**：子作用域（`_delegate_scope`，`subagent_runner.py`）以 `journal_sink=_persist_sub_step_sink` 领 buffer，每步先过 sink——丢 `_live_only` 预览帧，丢仅 SSE 类（`SSE_ONLY_TYPES` 共十一类、除 `rejected` 外的十类：chunk/thought-start/error/usage/paused/resumed/retrying/cancelled/notice/interact），**唯独 `rejected` 例外保留落库**（否则尝试集统计会漏被拒工具，§2.7.4 第 1 项）；
3. **落库**：过滤后 `append_execution_step(task_id=sub_task_id)` 写进 `chat_task_steps`，按**子任务 id**分键存放；终态时内存 buffer 被回收，此后只能按 id 查库回放。

两个 id 必须分清，这是三级目前拉不到的根源：

| id | 格式 | 是什么 | 前端可见性 |
|---|---|---|---|
| `delegate_id` | `d-` + 12 位十六进制 | Hub 台账键（`delegate:{delegate_id}`）、一切帧/快照的 `task_id` | ✅ 已下发（§2.2 启动指针） |
| `sub_task_id` | `sub-{父task_id}-{agent_id}-{6 位十六进制}` | 子 agent 执行身份、steps 落库与查询键 | ❌ 不下发（快照/帧/GET 均无此字段，`BgTaskView` 无承接） |

#### 8.2.3 装载到哪里（不装任何帧，只经一个 GET 读取口）

与二级的四载体装载（§7.2.3）相反，三级步**不装进任何 SSE 帧、也不进任何 GET 的既有响应槽**，只经 §8.3 的专用读取口按需出现：

| 载体 | 三级步是否在内 | 说明 |
|---|---|---|
| `task_started` / `task_status_changed` / `task_heartbeat` / `task_ended` 帧 | ❌ 不在 | 四帧 `payload` 只有 `label`/`runtime`/`result`，无 step 序列槽（§2.1） |
| `GET /current`、`GET /result`、快照 `GET /bg-tasks` | ❌ 不在 | 响应只有运行态与结果条目，无 `steps` 数组（§4.3–§4.4、§4.2） |
| 内容流（父回合） | ❌ 不在 | 父回合只见启动指针与完成通知正文，不见子步序列（§2.6、§3.5） |
| `GET /chat/execution/task/{task_id}/steps` | ✅ 唯一装载口 | 入参传 `sub_task_id`，响应的 `steps` 数组即 §8.2.1 的落库步（§8.3），前端打开抽屉时拉一次、不订阅、不轮询 |

### 8.3 读取口（现成，通用非专用）

三级预期走既有步骤回放口，不新增端点：`GET /chat/execution/task/{task_id}/steps`（`task_execution.py`），入参 `task_id` 须传 `sub_task_id`，出参为裸 dict `{task_id, steps, count}`（不挂响应模型、不设条数上限），`steps` 即 §8.2.1 的落库步数组。这个口是 chat 主任务也在用的通用回放口，不是 bg delegate 专属端点；同族的 `GET /chat/execution/task/{task_id}`（详情+工具统计+用户消息，不存在返回 404）属任务详情面，三级抽屉不需要它。

### 8.4 前端现状与接入缺口（未接入的准确含义）

现状只有预留空壳：`bgDelegateTertiary.ts` 的 `delegateTertiarySection` 恒返回 `undefined`（不渲染空分区），图标 click 现行为开浮层（`PillShell` popover，与 hover 同一面），全仓没有三级抽屉组件、没有对 `/steps` 口的 bg 调用。缺口按依赖顺序三件，均为二期工作量（[11] 二期步骤 P2-S1~S3 的现行对应）：

1. **暴露映射键**：后端把 `delegate_id → sub_task_id` 对照下发（新增字段落点由实现时定，如快照项或 started 载荷），否则前端拿 `delegate_id` 查不到步；
2. **点击分流**：hover 浮层（一、二级）保持不动，click 改开右侧抽屉（或在浮层点击区）新组件，与浮层手势分离；
3. **抽屉拉取与渲染**：打开时按需拉 §8.3 读取口，渲染 §8.2.1 落库步，并做体积控制（截断或分页，只拉一次、不轮询）。

结论按层重申：三级**后端数据就绪、读取口现成，前端因缺映射键与抽屉 UI 未接入**；在接入前，任何界面都不得把二/三级混画、也不得臆造三级字段。

