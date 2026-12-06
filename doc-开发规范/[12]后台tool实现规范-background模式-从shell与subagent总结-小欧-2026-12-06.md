# [12] 后台 tool 实现规范（background 模式）

> 文档名称：[12] 后台tool实现规范-background模式-从shell与subagent总结
> 创建时间：2026-12-06 14:22:48
> 编写人：小欧
> 版本：v1.6
> 关联文档：[1] Omni系统Tool编写规范-入口与出口（`doc-开发规范/[1]Omni系统Tool编写规范-入口与出口-从file类工具总结-小欧-2026-11-20.md`）——本文是 [1] 在 `background=true` 下的专项补充；入口/出口三字段契约沿用 [1]，不重复。
> 基线实现：`backend/app/tools/fundamental/shell_background.py`（shell 启动）、`backend/app/services/agent/subagent_runner.py`（subagent 启动/执行）、`backend/app/tools/agent/subagent_delegate.py`（subagent 返回组装）、`backend/app/services/chat/background_notifier.py`（统一路由，shell/subagent 共用）。
> 版本历史：
>   - v1.6 2026-12-06 16:41:19 小欧 同步 shell 完成通知格式实现（A+B+C+D）：纠正"结论全文不硬截"一刀切口径——shell 输出文件是最终结果，通知给"全路径+部分内容"而非全文，全文按路径用 read 工具取；3.2/4.2/4.3/自查清单分类写明；新增 7.1 完成通知正文格式（底线结构+四增强+不塞全文+关键行仅失败分支）
>   - v1.5 2026-12-06 15:09:40 小欧 明确"失败 vs 取消"处理差异：总览图原把「取消/失败」合并成一支错误（失败也走通知/唤醒，取消才跳过），拆成两支并新增 6.2 对照表；6.2→6.3、6.3→6.4、6.4→6.5 顺延；自查清单补失败通知项；恢复被误删的 v1.1~v1.4 历史
>   - v1.4 2026-12-06 14:37:27 小欧 全文一致性/通顺性/逻辑核查整改：修"情况6"笔误、3.2 包壳补 build_error、3.2.4 message 细分口径说明、自查清单补 error 态项
>   - v1.3 2026-12-06 14:34:43 小欧 纠正概念混淆：出口三态(success/warning/error)与生命周期三情况(启动/父中/父后)是两个维度；3.2.4 改为出口三态组装表、3.2.5 结果载体维度
>   - v1.2 2026-12-06 14:32:01 小欧 3.2 重写为「启动返回的出口参数精准组装」：严格对应 [1] 出口体系（顶层三字段→llm_data 六字段→status 五字段）逐字段说明
>   - v1.1 2026-12-06 14:28:55 小欧 全文重写：以「三种情况 / 两种场景」为骨架重构，每种情况独立成章
>   - v1.0 2026-12-06 14:22:48 小欧 初版创建（已被 v1.1 全文重写替代）

---

## 一、本文要解决什么

[1] 规范描述**同步 tool**：调用即执行、执行完返回三字段（`data`/`llm_data`/`other_data`）。`background=true` 打破这个前提——**调用当场不返回执行结果，结果在后续轮次异步回灌**。

后台 tool 的完整生命周期有 **三种情况**，必须分别设计、分别组装返回：

| 情况 | 时机 | 本文章节 |
|---|---|---|
| **情况1：执行（启动）当场返回** | 调用当场，后台任务刚受理 | 第三章 |
| **情况2：完成后·父任务中** | 后台跑完，父 LLM 还在 ReAct 循环 | 第四章 |
| **情况3：完成后·父任务已完成** | 后台跑完，父 LLM 已终态、会话空闲 | 第五章 |

其中情况2、情况3合称「**两种完成场景**」——它们的处理**完全不同**，是后台模式最易写错的地方。取消与公共治理见第六章，两条基线实现对照见第七章。

**核心原则**：后台 tool = 当场返回"已受理"（不是假结果、不阻塞）+ 结果投递到有 LLM 消费者的通道（两种情况各一条）+ 全系统统一治理（配额/台账/取消/兜底）。

---

## 二、三种情况总览（一张图看懂）

```
主 Agent 调 tool(background=true)
  │
  ├─【情况1 启动当场】立即返回三字段"已受理" ──→ 父 LLM 本轮看到"已启动"
  │
  └─ 后台协程执行（与前台同一执行体）
        │
        ├─ 成功 或 失败（执行有结果）→ 组 outcome（含结论/失败原因）
        │     └─ 完成时父任务还在？ ── 是 ─→【情况2】投 inbox → 父下一轮读到结果
        │                            └─ 否 ─→【情况3】唤醒新轮次 → 新 LLM 读到结果
        │
        └─ 取消（CancelledError）→【公共】Hub 看护收敛 + 跳过通知（父主动取消不需被告知）
```

**关键区分（v1.5 修正）**：**失败也是"结果"**，与成功同走情况2/3（通知父亲/唤醒新轮次），让父 LLM 读到失败原因并决策；**只有取消**才跳过通知——二者处理完全不同，不可合并为一支。

---

## 三、情况1：执行（启动）当场的返回组装

**这一章专门讲"启动当场返回什么、怎么组装"——这是 v1.0 缺失的重点。**

### 3.1 返回时机与语义

启动当场**只返回"已受理"**，不返回执行结果（结果还没产生）。绝对禁止两种错法：
- 返回空 `data` 却让 LLM 以为"已完成"（假结果）；
- 阻塞等待后台跑完（失去后台意义）。

正确语义：`exec_code=success`、`status.message=成功`、结论摘要说明"已启动、结果后续通知"，行为约束放 hint。

### 3.2 启动返回的出口参数精准组装（严格对应 [1]）

启动当场返回的是**标准 tool 三字段**（按出口三态分别用 `build_success`/`build_warning`/`build_error` 包壳，沿用 [1] §3.0/§3.1）：受理成功用 success、带 warnings 用 warning、启动失败用 error。每个字段填的是"启动阶段的结果/状态"而非后台任务的执行结果。按 [1] 的出口参数体系逐层说明——**顶层三字段 → llm_data 六字段 → status 五字段**，字段名与 [1] §3.2 完全一致，不新造字段。三态的完整字段对照见 3.2.4。

#### 3.2.1 顶层三字段（[1] §3.0）

| [1] 出口字段 | 后台启动态填什么 | 为什么（与同步的差异） | 真实代码 |
|---|---|---|---|
| `data` | subagent：`{"delegate_id": "d-<12位hex>"}`；shell：`{}`（标识在 metrics） | [1] §3.1 规定 data=执行结果；启动态无结果本体，subagent 放标识供后续辨认，shell 标识走 metrics | `data = {"delegate_id": _delegate_id}` |
| `llm_data` | 完整六字段（见 3.2.2），全部按"已受理"填 | 同 [1] §3.2 结构 | `_build_subagent_llm_data(...)` |
| `other_data` | `{}` | 启动无产物清单 | `build_success(..., other_data={})` |

#### 3.2.2 `llm_data` 六字段（[1] §3.2/§3.2.1）

| [1] 出口字段 | 后台启动态填什么 | 为什么 | 真实代码依据 |
|---|---|---|---|
| `summary` | `后台执行subagent(<agent>)，已启动，结果后续通知` | [1] §3.2.1 口径 `{tool_zh}{target}，{状态}：{结果}`；此项是结论摘要，启动态无结论，故写短状态；前缀 `后台执行subagent` 由 builder 的 `summary_prefix` 参数区分前台的 `委派subagent`，**不带 `state=<exec_code>` 英文码**（LLM 看不懂） | builder: `f"{summary_prefix}({agent})，{_summary_text}"` |
| `action.tool` | `subagent` / `shell`（注册英文工具名） | 同 [1] | `action: {"tool": "subagent", ...}` |
| `action.tool_zh` | `委派` / `执行Shell` 等中文名 | 同 [1]，只展示不判等 | 同上 |
| `action.params` | 入参快照（非空值）+ `background:true` | [1] §3.2.1 规定只放非空入参；后台必须带 `background:true` 供复核 | `_build_action_params` |
| `status` | 完整五字段（见 3.2.3） | 三态之一 | builder 内 status dict |
| `duration_ms` | **启动动作真实墙钟耗时**（perf_counter 差值），不是后台任务运行时长 | [1] §2.2 计时纪律；启动动作结束即返回，硬编码 0 违反规范 | `_elapsed_ms(start)` / shell `_dur()` |
| `metrics` | 启动态通常 `{}`；shell 的 `shell_id`/`output_file` 放此处 | [1] §3.2 元信息归 metrics，data 只放结果 | `_build_metrics(...)` 空返回 `{}` |

#### 3.2.3 `status` 五字段（[1] §3.2.3）

| [1] 出口字段 | 后台启动态填什么 | 为什么 | 真实代码依据 |
|---|---|---|---|
| `exec_code` | `success`（warnings 非空时 `warning`） | 启动成功=已受理；三态之一，驱动 is_success/前端水滴 | `code = "warning" if warnings else "success"` |
| `message` | `成功` / `完成但有警告`（随 warnings，与前台对称） | [1] §3.2.1 严格状态词；不带"已启动"长句 | `message = "完成但有警告" if code=="warning" else "成功"` |
| `code` | 成功/警告态空串 `""` | [1] §3.2.3 成功态 code 留空；启动无错误码 | 默认 `""` |
| `detail` | 成功态空串；warnings 时 `；`.join(warnings)（如"context N 键超上限"） | [1] §3.2.3 detail=警告原因；启动态无失败原因 | `detail="；".join(warnings) if warnings else ""` |
| `hint` | **行为约束必填**："后台任务已启动，完成后自动通知。不要轮询或重复执行；继续不重叠工作，或告知用户后结束本轮。"（runner 原文，缺失时工具层补兜底；warnings 时追加"下次可少传 context 条目"，注意避免"。；"重复标点） | [1] §3.2.1 成功态 hint=后续可做动作；**这是后台启动唯一必须给 LLM 的行为指令**——否则 LLM 会轮询/重复委托/空等 | `_hint = str(result.get("message") or "")` + 兜底 |

#### 3.2.4 启动返回的出口三态组装（success / warning / error）

**[1] 的出口有三种状态**（`exec_code ∈ {success, warning, error}`，见 [1] §3.2.3）。启动当场必须按这三种状态分别组装三字段——**这是"出口三种情况"**，与"生命周期三种情况（启动/父中/父后）"是两个不同维度，不可混淆。

以 subagent 真实代码（`_build_background_success_result` / `_build_background_error_result`）为准：

| 出口状态 | 何时触发 | `data` | `status.exec_code` | `status.message` | `status.code` | `status.detail` | `status.hint` | `summary` |
|---|---|---|---|---|---|---|---|---|
| **success** | 后台受理成功、无 warnings | `{delegate_id}` | `success` | `成功` | `""` | `""` | 行为约束（别轮询/继续别的） | `后台执行subagent(<agent>)，已启动，结果后续通知` |
| **warning** | 后台受理成功、但 warnings 非空（如 context 键数超限） | `{delegate_id}` | `warning` | `完成但有警告` | `""` | `；`.join(warnings) | 行为约束 + "下次可少传 context 条目" | 同上 |
| **error** | 启动失败（配额满/未知 agent/禁止委托/深度超限/父取消） | `{}` | `error` | 按类型细分（配额不足/agent不可用/委托层级超限/委托已取消/委托失败） | 按类型（`ERR_DELEGATE`/`ERR_INVALID_PARAMS`/`ERR_PERMISSION_DENIED`） | error_message 原文 | 按类型给出路（可重试→"稍后重试或改前台"；不可重试→"换可用类型/主Agent直接完成/无需操作"） | `后台执行subagent(<agent>)，<原因>` |

**硬要求**：
- 错误态 `code`/`message`/`detail` 三者**同源同一 error_type**，严格一一对应（[1] §3.2.3）；分类用结构化 `error_type`，**不匹配 error_message 文案**（文案改了分类就失效）。
- `message` 的细分短词以 [1] §3.2.3「失败细分通道」为准（如配额不足/agent不可用/委托已取消）——[1] §3.2.1 的「成功/失败/警告」是三态总口径，失败态下按细分短词填写，二者不矛盾（总口径定状态、细分词定原因）。
- 不可重试类（未知 agent/禁止委托/深度超限/父取消）**禁止给"稍后重试"**——会让 LLM 在 ReAct 循环反复撞墙；可重试类（配额满）才给"稍后重试或改前台"。
- 警告态 `message` 必须随 warnings 改为「完成但有警告」（与前台对称），不能还是「成功」——否则结果行说有警告、观察行说成功，自相矛盾。

#### 3.2.5 结果出口载体（另一维度，非出口状态）

**区分两个维度**：3.2.4 讲的是**出口三态**（success/warning/error）；本小节讲的是**结果何时、通过什么载体到达 LLM**——生命周期的时机维度，不是出口状态维度。

| 生命周期情况 | 结果载体 | 原因 |
|---|---|---|
| 情况1 启动 | tool 返回三字段（本章 3.2） | 调用还在栈内，返回"已受理" |
| 情况2 父任务中 | `inject_system_notice` → inbox 消息（system_notice） | 调用已结束，只能异步注入 |
| 情况3 父已完成 | `resume_session_with_notice` → 新轮次 system_notice 消息 | 父任务已终态，只能唤醒新轮次 |

三者**信息载荷**（结果——subagent 结论全文 / shell 输出路径+片段；状态；标识）一致但**载体**不同：**不要把完成结果塞进启动时的 tool 返回体**（那时结果还没产生），也**不要把启动返回当成最终结果**（那是"已受理"）。情况2/3 的处理见第四、五章。

### 3.3 启动六步（顺序不可换）

```
① 环境校验：主循环/依赖未就绪 → build_error 立即返回，不建后台任务
② 配额先占：物理闸门(_BG_SEM) + 逻辑槽(Hub acquire_slot)，超限明确 error
③ 生成标识：shell_id / delegate_id = "d-"+uuid4[:12]
④ 建结果载体：shell 建 output_file；subagent 无文件（结果走内存→inbox）
⑤ 先 hub.register(TaskRecord) → 后 create_task 后台协程
   （先登记后建协程，根治"register 失败但协程已启动、无处取消"的竞态）
⑥ 按 3.2 表组装三字段，build_success 返回"已受理"
```

**TaskRecord 契约**：`kind`/`owner_task_id`/`session_id`/`deadline`/`handle`/`cancel` 同步回调 + `event_fields`（task_started/status_changed/ended）——Hub 统一治理的凭据。

---

## 四、情况2：完成后·父任务中（投 inbox）

**触发条件**：后台任务完成时，`has_active_task_in_session(session_id)` 找到父会话的活跃任务（父 LLM 还在 ReAct 循环）。

### 4.1 处理流程

```
后台完成 → 结论全文组 outcome
         → deliver_background_result 路由判定"有活跃任务"
         → inject_system_notice(active_tid, outcome) 投 inbox
         → 父 Agent 下一轮 LLM 调用前 drain_inbox(task_id)
         → 结果作为 user 消息并入对话历史 → LLM 读到
```

### 4.2 关键规则

- **结果投递按 tool 类型分**：
  - subagent：**结论全文**不硬截短；超长由父侧 `_absorb_inbox` 的 `temp_history_char_limit=50000` 保尾兜底（原 300 字硬截已废，父 LLM 只见片段会臆测补全）。
  - shell：输出文件是命令**最终结果本身**，通知正文给**全路径 + 部分内容**（结果全貌/头尾双段/关键行/明确 read 指令），不塞全文——全文按路径用 read 工具取；这是"结果可达"，不是"只见片段臆测"。
- **僵尸判活**：`is_task_stale(active_tid)` 为真则跳过该任务，找新活跃任务重试；都没有才走情况3（唤醒）。
- **成功判据**：`inject_system_notice` 返回结构化 `{delivered, persisted, reason}`——`delivered=True`（投 inbox）或 `persisted=True`（已落库，如 inbox 满）**都算已交付**；只有两者都 False 才走兜底。
- **去重**：`persisted=True` 且 `delivered=False` 时**不得再兜底落库**（否则双落库，实测验证过）。

### 4.3 父 LLM 看到的

一条 system_notice 消息（正文为 outcome 全文），下一轮经 `_absorb_inbox` 并入对话历史。LLM 读到的是完整结论（subagent）或结果文件路径与关键片段（shell），可据此继续决策。

---

## 五、情况3：完成后·父任务已完成（唤醒新轮次）

**触发条件**：后台任务完成时，父会话**无活跃任务**（父 LLM 已终态、会话空闲）。

### 5.1 处理流程

```
后台完成 → deliver_background_result 路由判定"无活跃任务"
         → resume_session_with_notice(session_id, outcome, notice_id, source_task_id)
         → 以 SYSTEM_RESUME 创建新任务 + 落库 system_notice 消息
         → 新任务跑一轮 → LLM 读到结果并继续
```

### 5.2 为什么必须唤醒而不是只落库

只落库存档 = LLM 永远不消费结果 = 后台白跑。业界做法一致：
- opencode 2.2.5：`sessions.synthetic()` 投合成消息 + `execution.wake(sessionID)` 唤醒空闲 session；
- Claude Code：后台完成 `task-notification` 唤醒父 turn。

**唤醒是本情况与情况2的本质区别**：情况2 复用现成的父任务；情况3 没有父任务了，必须新建一轮——这是后台 tool 与"假后台"的分界线。

### 5.3 关键规则

- **链式继承**：`resume_session_with_notice` 内 `resolve_resume_link_context` 处理链根继承（新任务 linked 继承链根），source_task_id 传触发后台的原始父任务。
- **竞态**：resume 判定后若有新任务抢先注册 → 改注入该活跃任务（走情况2 语义）并作废新任务，已落码。
- **全失败**：resume 返回 False → 调用方兜底（shell 落盘 output_file / subagent 落库 system_notice），保证可追溯。

---

## 六、公共治理：配额 / 台账 / 取消 / 状态同源

### 6.1 配额与台账

- 配额两级：物理闸门（线程/进程级）+ Hub 逻辑槽（可热更）；超限明确 error，不静默丢。
- 台账：所有后台任务走 `Hub.register(TaskRecord(kind=shell|delegate))`，取消/终态/快照/事件由 Hub 统一管。

### 6.2 失败与取消的处理差异（v1.5 明确）

**失败也是"结果"，取消不是**——二者在后台完成路径上处理完全不同：

| 维度 | 执行失败（status=failed/error / 异常） | 取消（CancelledError） |
|---|---|---|
| outcome | `委派subagent[...] d-xxx 失败: 失败原因`（含 error_type/reason） | `委派subagent d-xxx 因任务取消而终止` |
| Hub 终态 | `hub.finish(..., "failed", reason=error_type)` | 看护收敛为 cancelled（唯一入口） |
| 结果投递 | **与成功同走情况2/3**：父活跃投 inbox / 父已终态唤醒新轮次 | **跳过**（父主动取消不需被告知） |
| 兜底 | 投递失败才落库兜底 | 不兜底（无结果可追溯的必要，看护已收敛） |
| 父 LLM 看到什么 | 失败原因，据此决策（重试/换方案/放弃） | 看不到（父自己取消的） |

**为什么失败必须通知**：后台跑失败也是真实结果，父 Agent 需要知道才能继续决策；不通知等于让父 LLM 在不知情的情况下继续，是后台模式的严重缺陷。真实代码：`_background_task` finally 对 `failed` 和 `success` 一视同仁调 `handle_delegate_completion`（`subagent_runner.py:503-508`），只有 `cancelled` 被 `except CancelledError: pass` 跳过（`:509-510`）。

### 6.3 取消

- **Hub 看护统一收敛**（cancelled 唯一入口），后台协程 finally 不重复 `finish`。
- 取消传播期**跳过通知与兜底**（父主动取消不需被告知"取消成功"，Hub 已收敛、result_ref 留痕）。
- **不用 `asyncio.shield`**：shield 只保内部 coroutine、外层仍抛 CancelledError，会导致兜底与被保护通知双投递（实测证实）。

### 6.4 状态同源与错误分类

- 失败时 `code`/`message`/`detail` 同源同一错误类型（沿用 [1] §3.2.3）。
- 错误分类用结构化 `error_type`（`background_quota_exceeded`/`unknown_agent`/`timeout`/`construct_failed` 等），**禁止匹配 `error_message` 文案**——文案改了分类就失效。

### 6.5 统一路由契约（shell/subagent 共用）

`deliver_background_result(session_id, source_task_id, notice_id, text, log_tag)` → bool：
- 两级判定：有活跃任务→投 inbox（情况2）；无→唤醒（情况3）；
- True=已交付/已唤醒，False=两分支都失败→调用方各自兜底；
- 调用方：`handle_shell_completion`（shell，兜底落盘）/ `handle_delegate_completion`（subagent，兜底落库）——对称命名。

---

## 七、两条基线实现对照（真实代码锚点）

| 环节 | shell | subagent |
|---|---|---|
| 情况1 启动 | `run_shell_background()` | `_execute_background_delegate()` |
| 启动返回 | `llm_data.metrics` 放 shell_id/output_file，data={} | `data={delegate_id}`，summary_prefix=后台执行subagent |
| 后台协程 | `_wait_and_notify()`（工作线程→`run_coroutine_threadsafe` 提交主循环） | `_background_task()`（主循环内 `asyncio.create_task`） |
| 情况2/3 编排 | `handle_shell_completion()` | `handle_delegate_completion()` |
| 统一路由 | `deliver_background_result()`（共用） | 同左 |
| 兜底 | 落盘 output_file | 落库 system_notice |
| 台账 | Hub TaskRecord(kind=shell) | Hub TaskRecord(kind=delegate) |
| session 反查 | `get_task_session_id` DB 反查 | 同左（已统一） |

**差异合理性**：shell 是外部进程（输出在文件、跨线程、会话可能已删），需落盘兜底 + 会话存活校验；subagent 是协程（结果在内存、主循环内），落库兜底即可。差异来自执行载体不同；治理层（Hub）与路由层（deliver_background_result）已统一。

### 7.1 完成通知正文格式（shell 基线）

- **定性**：shell 输出文件是命令最终结果本身，不是中间过程；通知职责是让结果可达。
- **底线结构**：至少两部分——输出文件全路径 + 部分内容。路径是完整结果的锚点，片段是即时可用的摘要。
- **最优结构**：结果全貌（大小/行数/rc）；头尾双段（前 300 + 后 600 字符）；关键行提取（error/fatal/exception/traceback/failed/warning，带行号，仅失败分支展示）；明确 read 指令（"如需完整输出，用 read 工具读取此路径，建议按 offset/limit 分段"）。
- **不塞全文**：全文按路径按需读，通知只承载结果语义、不撑爆上下文；超扫描上限时行数标"≥N 行"下界。
- **实现落点**：`_build_notice_text` 拼正文，`_read_output_notice` 一次 open 拿开头/尾部/行数/关键行。

---

## 八、自查清单（写/改后台 tool 后逐项核对）

**情况1（启动）**
- [ ] 立即返回"已受理"（success + 标识 + hint 行为约束），不返回假结果、不阻塞
- [ ] 出口三态按 3.2.4 分别组装：success/warning/error 各自字段齐全
- [ ] 三字段按第三章表组装：data 只放标识、summary 前缀区分后台、hint 必填行为约束
- [ ] error 态 code/message/detail 同源 error_type、分类不用文案匹配；不可重试类禁给"稍后重试"
- [ ] warning 态 message 随 warnings 改为"完成但有警告"（不与结果行矛盾）
- [ ] duration_ms 是启动动作真实耗时，非硬编码 0
- [ ] 配额先占、先 register 后 create_task、取消回调同步闭包

**情况2（父任务中）**
- [ ] 有活跃任务走 inject_system_notice 投 inbox，下一轮 drain_inbox 消费
- [ ] 结果投递按 tool 分类核对：subagent 结论全文不硬截（50000 保尾兜底）；shell 通知含全路径 + 部分内容 + 明确 read 指令，不塞全文
- [ ] 僵尸判活 + 新活跃任务重试
- [ ] delivered/persisted 判据正确，已落库不重复兜底

**情况3（父任务已完成）**
- [ ] 无活跃任务走 resume_session_with_notice 唤醒新轮次（不是只落库）
- [ ] chain 继承/竞态处理沿用既有契约
- [ ] resume 失败才兜底

**公共**
- [ ] 失败也是结果：执行失败/异常与成功同走情况2/3（通知父亲或唤醒新轮次），只跳过取消的通知
- [ ] 失败分类用 error_type 不用文案匹配
- [ ] 取消由 Hub 看护收敛，不用 shield，取消期跳过通知与兜底
- [ ] 完成经 hub.finish 落终态（result_ref 短摘要）

---

**编写人**：小欧
**更新时间**：2026-12-06 15:09:40
**版本**：v1.5
