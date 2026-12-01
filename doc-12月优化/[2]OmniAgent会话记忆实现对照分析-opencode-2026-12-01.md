# [2] OmniAgent 会话记忆实现对照分析

创建时间：2026-12-01 08:10:00
更新时间：2026-12-01 08:10:00
版本：v1.0
编写人：opencode（签名：opencode-2026-12-01）

版本历史：

| 版本 | 时间 | 更新人 | 修改简介 |
|---|---|---|---|
| v1.0 | 2026-12-01 08:10:00 | opencode | 初稿：以 [1]《业界 Agent 记忆架构研究》§1.1 的会话记忆定义为基准，逐项对照 OmniAgent 源码，判定其工作/会话/长期三层记忆是否具备，并给出文件行号级证据与三处易误判澄清 |

---

## 零、本文目的与判定基准

### 0.1 要回答的问题

[1] 提出记忆按生命周期分三层：工作记忆、会话记忆、长期记忆。本文不讨论业界通用做法（那是 [1] 的范围），只回答一个落地问题：

**OmniAgent 这套系统里，到底有没有"会话记忆"这个东西？它在哪里、怎么实现、边界在哪、和另外两层怎么衔接？**

### 0.2 判定基准

直接沿用 [1] §1.1 对会话记忆的定义，不另立标准：

> 会话记忆（session）：本次会话/任务的进度、摘要、检查点。典型载体：滚动摘要、任务摘要、checkpoint。生命周期：单会话，可续接。

据此刻画两个硬特征，作为本文判定"是不是会话记忆"的尺子：

1. **装得下**——本次会话/任务超长、超出上下文窗口时，能把早期内容"浓缩"而不是丢弃，保证任务不因上下文爆窗而中断。
2. **接得上**——会话或任务链中断、续做时，能靠已存档的进度/摘要恢复上下文，而不必人工复述。

凡同时满足这两点且落库、可续接的机制，即认定为会话记忆层；仅有上下文滑窗或原始记录回放的不算。

### 0.3 方法

全部结论以 `backend/app` 实际源码为依据，逐文件、逐函数给出证据（标注 `文件:行号`）。不臆断、不照搬设计文档，以代码现状为准。

---

## 一、总判定

OmniAgent 工作记忆、会话记忆、长期记忆三层**齐全**，且会话记忆是其中工程化程度最高、承上启下的一层。

| 记忆层 | OmniAgent 对应实现 | 有无 | 核心证据 |
|---|---|---|---|
| 工作记忆 | ReAct 循环运行态上下文（conversation_history / _injected_history_msgs） | 有 | `react_step.py`、`start_step.py` 注入历史 |
| **会话记忆** | **compaction 压缩包 + `chat_tasks.task_summary` 锚点续接** | **有（完整）** | `compaction/`（7 文件）、`storage.py:738/769` |
| 长期记忆 | memory 包（episodic/semantic/procedural + store/write_gate/consolidate） | 有 | `memory/store.py`、`memory_items` 表 |

一句话结论：会话记忆**不是**那个叫 `checkpoint` 的东西，也**不是**长期记忆（memory 包）；它是 `compaction/` 压缩 + `task_summary` 锚点这套机制，专门解决"任务太长装不下、链路太长接不上"，并把运行态存档后交给长期记忆去提炼。

---

## 二、会话记忆的两大特征逐项验证

### 2.1 特征一：装得下（超窗压缩）

OmniAgent 用 `app/services/agent/compaction/` 一整个包来实现"滚动摘要 + 保尾"。模块能力集见 `compaction/__init__.py:12-24`，分五组：

| 能力组 | 文件 | 关键函数 | 作用 |
|---|---|---|---|
| 触发判定 | `compaction/trigger.py` | `should_compact_now`（`trigger.py:29`） | token 超窗或消息数≥80（`TRIGGER_MAX_MSGS`）兜底触发 |
| 冷却节流 | `compaction/trigger.py` | `CompactionCooldown`（`trigger.py:53`） | 压完冷却 `COOLDOWN_ROUNDS=2` 轮，防每轮烧 LLM |
| 剪枝压缩 | `compaction/prune.py` | `clear_tool_outputs` / `prune_tool_output_keeping_tail` / `use_tool_summary` | 长工具输出不丢语义只清体积，保尾区保留原文 |
| 语义摘要 | `compaction/summary.py` | `generate_anchored_summary` / `generate_chunked_summary` | 把早期对话压成一段摘要（C4 锚定） |
| 保尾切分 | `compaction/split_turn.py` | `preserve_recent_budget` / `find_tail_start` / `truncate_oversized_message` | 最近 N 轮保原文，只压更早的 |
| 装配收缩 | `compaction/assembler.py` | `split_history_window` / `shrink_to_budget` | 压前先阶梯收缩到预算内，防摘要请求本身撞窗 |

这是标准的"滚动摘要（rolling summary）+ 保尾（keep recent turns）"实现：越近的越保原文，越远的越压成摘要，工具大输出单独剪枝。**特征一满足。**

### 2.2 特征二：接得上（摘要落库 + 锚点续接）

会话记忆"可续接"的关键，是摘要不能只活在内存里，必须落库并能被下次找回。OmniAgent 的做法：

1. **落库位置**：摘要写入 `chat_tasks.task_summary` 列（建表 `db/db_initializer.py:186`，兼容迁移增列 `db_initializer.py:444`；来源说明 `db_initializer.py:83`）。
2. **取锚点**：`services/chat/storage.py:738` `get_chain_summary_anchor`——按 `context_root_task_id` 取"同链最近一条非空摘要任务行"，返回摘要文本与增量加载下界 `delta_lower_message_id`。
3. **写锚点**：`services/chat/storage.py:769` `save_chain_cover_summary`——把本次摘要写回"链内紧邻本任务之前的覆盖上界任务行"，即下次续接的锚点。
4. **增量压缩**：`services/agent/start_step.py:573` linked 增量摘要——同链已压过摘要时，只压"锚点之后新增的 delta"，常态零 LLM 调用；无锚点/失败一律走老路全量判定，零退化（`start_step.py:155`）。

即：本次任务把长对话压成摘要写进 `task_summary` → 下一个同链任务启动时读回该摘要当锚点 → 只补压新增部分。**这就是"进度存档 + 断点续压"，特征二满足。**

### 2.3 小结

两个特征均满足，且实现完整、有冷却、有降级、有增量优化。**OmniAgent 具备独立完整的会话记忆层。**

---

## 三、三层记忆的衔接：逐级沉淀链

三层不是并列孤立，而是"运行态 → 存档 → 提炼"的逐级沉淀，代码里有明确链路：

```
工作记忆（ReAct 运行态上下文 conversation_history / _injected_history_msgs）
   │ 超窗触发 compaction
   ▼
会话记忆（compaction 压缩摘要 → 落 chat_tasks.task_summary，供续压/续接）
   │ 任务结束
   ▼
长期记忆（memory/episodic.py 读 task_summary 派生情景记忆 → memory_items
          → consolidate 巩固 / write_gate 门控 / store 软删+审计）
```

铁证：`services/memory/episodic.py` 直接 `SELECT ... task_summary` 作为派生源（`episodic.py:77/100/150`），其模块定位即"情景记忆（一期）：断点续跑/失败教训/决策溯源/唤醒续跑四场景只读派生"（`episodic.py:12`）。这说明**会话记忆是工作记忆的存档，长期记忆是从会话记忆里提炼**——会话记忆正是承上启下的那层。

长期记忆侧的实体落在 `memory_items` 表，含冲突续期、软删审计、巩固归档等治理（`services/memory/store.py:27` 及其编辑历史）。

---

## 四、三处必须澄清的易误判点

理解会话记忆时最容易踩的三个坑，逐条纠正。

### 4.1 `checkpoint` ≠ 会话记忆

按名字搜 `checkpoint` 会搜到三类，**没有一个是会话记忆**：

| 出现位置 | 实际含义 |
|---|---|
| `main.py:516` `checkpoint_wal()` | SQLite WAL 落盘（数据库机制，`stream_event_journal.py:91`） |
| `monitoring/agent_telemetry.py:564` `checkpoint_llm_calls()` | 运行中把监控数据中途落库 |
| `services/agent/react_step.py:545` | 调用上述 telemetry 的监控落库点 |

OmniAgent 里"进度检查点"的实际承担者，是 **`task_summary` 锚点 + `chat_tasks` 任务状态**，不是任何名为 checkpoint 的模块。拿 "checkpoint" 去找会话记忆会找错方向。

### 4.2 会话记忆的"续接"是同链任务续做，不是任意跨会话

锚点查询限定 `context_root_task_id`（`storage.py:752-757`）——是**同一会话内 linked 任务链**：上一个 task 的摘要喂给下一个 task。这属于"会话内/任务链内续接"。真正的**跨会话经验复用交给长期记忆（memory 包）**，不经 compaction。二者分工与 [1] 的定义完全吻合：会话记忆管"这次链做到哪"，长期记忆管"以后都用得上"。

### 4.3 三层职责边界清晰，不混用

- 工作记忆：随任务结束即消散的运行态；
- 会话记忆：单会话/单链可续接的进度摘要，落 `task_summary`；
- 长期记忆：跨会话资产，落 `memory_items`，靠 write_gate 门控与 consolidate 巩固治理。

三者存储介质、生命周期、消费方各不同，不存在"会话记忆被当成长期记忆用"或反向的混用。

---

## 五、结论

1. OmniAgent **有**会话记忆，且是独立完整的一层。
2. 其实现为 **`compaction/` 压缩摘要 + `chat_tasks.task_summary` 锚点续接**，完整满足"装得下、接得上"两个特征。
3. 它与工作记忆、长期记忆构成"运行态 → 存档 → 提炼"的逐级沉淀链，会话记忆居中承上启下。
4. 会话记忆**不等于** `checkpoint`（那是 WAL/遥测），**不等于**长期记忆（那是 memory 包）；其续接范围限同一会话任务链，跨会话复用由长期记忆承担。

一句话：会话记忆在 OmniAgent 里确实存在，位置是 `compaction/` + `task_summary`，作用是"把工作记忆存档、再喂给长期记忆提炼"。

---

签名：opencode-2026-12-01
