# [3] Memory 系统结构分析

## 一、存储类型（kind）与实时派生

单一真源：`backend/app/services/memory/candidate.py` 的 `KIND_POLICY`，**仅含落库两类**。

记忆的 kind 名统一为业界四分（`semantic/preference/episodic/procedural`），但只有前两类落库，后两类实时派生：

| kind | 含义 | 落库 | 缺省 scope | TTL | 注入范围 |
|---|---|---|---|---|---|
| `semantic` | 语义事实（用户/项目的稳定事实） | 是（KIND_POLICY） | global | long（不写 valid_to） | 走语义通道 |
| `preference` | 用户偏好 | 是（KIND_POLICY） | global | long | 走偏好通道 |
| `episodic` | 情景事件 | 否，实时派生 | session | — | session |
| `procedural` | 操作步骤 | 否，实时派生 | global | — | project |

**会话级无 scope_ref** 时回落 global（fail-closed，防无处可检索）。

**落库两类**（semantic/preference）TTL 均为 long、不再写 valid_to；

**不落库** episodic/procedural[情景事件/操作步骤]由 `episodic.py` / `procedural.py` 实时派生（数据源 `chat_tasks` / `chat_task_steps`），不进 `memory_items`、不走 `KIND_POLICY`。

## 二、存储的数据形式

落库单元 = `MemoryItem` 数据类（`services/memory/models.py`），字段与 `memory_items` 表一一对应，共 20 列：

```
mem_handle, scope, scope_ref, kind, subject, title, content, structured,
source_type, source_ref, confidence, importance, valid_from, valid_to,
recorded_at, superseded_by, status, last_used_at, use_count, content_hash
```

- `scope`：global | project | session；`scope_ref`：global 强制空串（SQLite UNIQUE 不约束 NULL）。
- `source_type`：user_stated | user_implicit | tool_observed | agent_inferred | doc_imported。
- `status`：candidate | active | superseded | archived | rejected。
- `structured`：JSON 字符串（如 `{"revises": "<旧条目 mem_handle>"}`）；`content_hash`：正文去空白小写后 sha256。
- 双时态：`valid_from` / `valid_to`（ISO 本地时间，无 Z）；`superseded_by` 指向替代条目。
- `mem_handle`：对外**语义句柄**，非内部身份。格式 `<kind前缀>-<标题slug>[-序号]`（语义→`fact`、偏好→`pref`、情景→`epi`、步骤→`proc`；slug 取标题/正文的中文/字母/数字、小写、截 16 字符；撞车按 `-2/-3` 递增）。让模型可理解、可回传、可经 `resolve_mem_handle` 语义自纠错，降低 identifier 幻觉。去重/冲突身份实为 `(scope, scope_ref, kind, content_hash)`，改句柄不影响去重/冲突链。


一条记录示例：

```json
{
  "mem_handle": "pref-偏好中文回复",
  "scope": "global", "scope_ref": "", "kind": "preference",
  "subject": "语言偏好", "title": "偏好中文回复",
  "content": "以后都用中文回复", "structured": "{}",
  "source_type": "user_implicit", "source_ref": "task_xxx",
  "confidence": 0.7, "importance": 0.6,
  "valid_from": null, "valid_to": null,
  "recorded_at": "2026-12-01T17:00:00", "superseded_by": null,
  "status": "active", "last_used_at": "2026-12-01T18:00:00",
  "use_count": 3, "content_hash": "9c1f..."
}
```

注入时渲染为 `MemoryBlock`（scope/kind/text/source_ref/source_refs/ref_kind/source_time/char_count/prefix/source_line），`ref_kind` 区分来源 id 空间：item=memory_items.mem_handle，task=chat_tasks.task_id。

## 三、物理存储位置

**所有记忆表都在同一个 SQLite 物理文件：`{数据根}/db/chat_history.db`**（db_name=`chat`）。

- 数据根解析唯一点：`app/db/database.py` 的 `resolve_data_dir()`：`OMNI_DATA_DIR` 环境变量优先，缺省 `Path.home() / ".omniagent"`；在 `get_conn` 内惰性解析（不在导入期冻结）。
- 库文件路径唯一拼装点：`db_file_path(db_name)` → `db_dir() / _DB_FILES[db_name]`；`_DB_FILES["chat"] = "chat_history.db"`，`_DB_SUBDIR = "db"`。
- 建表入口：`init_chat_db()` 内调 `_init_memory_tables(conn)`（`db_initializer.py:665`），幂等建表 + 双 FTS + 六触发器。
- 情景记忆的"实时派生"数据源 `chat_tasks` / `chat_task_steps` 也在同一个 `chat_history.db`。

同库内的记忆相关表：

| 表 | 作用 |
|---|---|
| `memory_items` | 主表，长期记忆条目（20 列）；`UNIQUE(scope, scope_ref, kind, content_hash)`；4 个索引（scope/subject/kind/status） |
| `memory_audit` | 审计链：id, mem_handle, action, actor, task_id, before_json, after_json, created_at |
| `memory_injection_log` | 每次注入观测：task_id, injected_ids, source_task_ids, chars_by_scope, retrieval_ms, omitted_ids, sources, created_at |
| `memory_fts_tri` | FTS5 虚拟表，`tokenize='trigram'`（≥3 字查询） |
| `memory_fts_uni` | FTS5 虚拟表，`tokenize='unicode61'`（2 字查询） |
| `memory_embeddings` | 可选增强，开关开启才建：mem_handle, model, embedding(BLOB), text_hash, created_at |
| `memory_edges` | 可选增强，实体两跳邻接：src, dst, relation |

双 FTS 均以 `content='memory_items', content_rowid='rowid'` 建外部内容表，6 个触发器（ai/ad/au 各两套）保证 title/content/subject 更新时索引同步。

## 四、写 memory 的三类触发路径

写记忆按**触发主体**分三类。三类最终都落到同一张 `memory_items` 表，但入口不同、对状态机的作用不同：模型工具与系统自动负责"产候选 / 做治理"，用户确认是"候选提升为生效"的主要出口。

```
                    ┌────────────────────────────────────────┐
                    │        memory_items（唯一落库表）        │
                    └────────────────────────────────────────┘
                          ▲              ▲              ▲
              写入 / 改状态 │     改状态    │    仅状态转换   │
             ┌────────────┴──┐ ┌─────────┴────┐ ┌───────┴──────┐
             │ ① 模型工具     │ │ ② 系统自动    │ │ ③ 用户确认    │
             │  LLM 调用      │ │ 任务收尾/定时 │ │ 管理页/对话   │
             └────────────────┘ └──────────────┘ └──────────────┘
                产候选、修正       抽候选 + 治理       候选↔生效
```

三条路径的共同点：写库前都要过**门控（classify）**决定落点状态与置信度，任何状态转换都要经 `memory_audit` 单一写口留痕；差异在于"谁能把内容变成什么状态"。

### 4.1 LLM 调用处理（模型工具，`app/tools/agent/memory.py`）

模型在对话中主动调用写工具。此类来源**固定为 `agent_inferred`**，所以默认只能产候选（candidate / 0.5），无法自证直写生效；涉及路径、凭据、破坏性操作的内容一票否决。

**新建 `create_memory`**

```
模型调用 create_memory
        │
        ▼
参数校验 → 枚举白名单（kind/scope 非法就地回落 semantic/global）
        │
        ▼
classify 门控（来源固定 agent_inferred）
        ├── 危险内容（路径/凭据/破坏性）──► rejected（只留脱敏审计壳）
        └── 正常 ──────────────────────► candidate / 0.5
        │
        ▼
按 (scope, scope_ref, kind, content_hash) 去重写入（upsert_item）
        │
        ▼
记 propose 审计
```

**修正 `update_memory`**：先判断这次修改是否"换了身份"（kind 或正文指纹变了），据此走两条分支。

```
模型调用 update_memory
        │
        ▼
对比新旧：kind / content_hash 是否变化？
        ├── 变了（身份变更）──► 生成新候选，旧条目用 structured.revises 链过去
        └── 没变（纯标注）───► 就地更新 title/subject/importance，记 amend 审计
```

**遗忘 `delete_memory`**：只把状态置 `rejected`，**不物理删除**，保留审计壳。

```
模型调用 delete_memory → 状态置 rejected（非物理删）→ 记 forget 审计
```

### 4.2 任务中间定时 / 结束处理（系统自动）

这一类**没有模型主动调用**，由系统在任务收尾或定时作业时触发，内部是三条彼此独立的机制。

```
任务进行中 ──定时──► ┌─────────────────────────────┐
任务结束   ──收尾──► │ A 收尾摄取 extract_from_task │ 新增候选
                     └─────────────────────────────┘
                     ┌─────────────────────────────┐
      定时作业 ────► │ B 巩固治理 consolidate.run    │ 只改状态/建边
                     └─────────────────────────────┘
                     ┌─────────────────────────────┐
      定时作业 ────► │ C 候选超时作废 expire_stale   │ 候选→rejected
                     └─────────────────────────────┘
```

**A 收尾摄取**：规则 + LLM 双通道抽取候选，统一经同一候选写入口落库，来源由命中规则决定。

```
任务结束
   │
   ├── 规则命中「记住我 / 我叫」 ──► user_stated（active / 1.0）
   ├── 规则命中「我喜欢 / 以后都」──► user_implicit（candidate / 0.7，频次达标自动 confirm）
   └── LLM 抽取 ─────────────────► agent_inferred（candidate / 0.5）
                                   │
                    路径/凭据先脱敏(redact_dangerous) → 再过门控 → 落库
```

**B 巩固治理**：对已有记忆做后台清理（类似人睡眠时整理记忆），只改状态/重要性/建边，**不改正文**。`consolidate.run(conn)` 按固定顺序串行执行五步，每步独立 try/except，单步失败不拖累其余。

```
_dedup(去重) → _conflict(冲突消解) → _decay(衰减) → _archive(归档) → _enhance(建边)
 同正文组保留最优   同 subject 按来源      按半衰期降         低重要且久未用      建向量/邻接边
 余者 superseded    权威留一，余者         importance         →archived           （不改正文）
                    superseded
```

**谁调用、何时调用**（两个入口，最终都汇入同一个 `run_once`，代码点只有两处）：

```
① 任务收尾（事件驱动）
   agent_runner.finally（任务终态必达，completed/failed/cancelled 都走）
        └─► consolidate.schedule_after_task()
              └─► run_once("after_task")        fire-and-forget，不阻塞收尾

② 定时循环（后台常驻）
   main.startup
        └─► main._start_memory_consolidation_task()
              └─► consolidate.periodic_loop()
                    └─► 延迟 120s 首轮 → 之后每 interval_minutes（默认 60 分钟）
                          └─► run_once("scheduled")

① ② ──► run_once（同一时刻只跑一轮；跑动期间后到的触发登记补跑，最多补 1 轮）
              │  门控：memory.enabled 且 consolidate.enabled，任一关闭即空跑
              ▼
        db.atxn("chat", consolidate.run)   ← 真正执行上面五步
```

所以"B 在什么时候被调用"由两个代码点决定：`agent_runner.py` 的 `finally` 里调 `schedule_after_task()`，以及 `main.py` 启动时拉起的 `periodic_loop()`；两者都不阻塞主链路。定时周期、来源权威判定、冲突消解的 subject 约束等参数细节见 §7.2。

程序记忆（procedural）已改为实时派生、不落库，本作业不再提炼它的正文。

**C 候选超时作废**：超过 30 天仍未被确认的候选，统一直置 `rejected`，防止候选无限堆积。

### 4.3 用户管理页面确认（用户，`app/api/v1/memory_routes.py`）

用户在前端管理页操作，或在对话里回复「记住」。这一类**只做状态转换、不新增正文**，是候选转生效的主要出口。但"候选"不等于"都要人工确认"：系统能自行判断真假的候选由频次与超时自动收敛，人工只接手系统判断不了真实性的那些。

#### 4.3.1 会产生哪些条目、哪些需人工确认

所有写入都经 `write_gate.propose_candidate → apply_gate` 统一门控落点。按"是否需要人工"分两张表。

**A. 不需要人工确认**（直接生效，或由系统自动收敛）

| 来源/情形 | 实际产生入口 | 门控落点 | 系统如何处理 |
|---|---|---|---|
| `user_stated` 用户明说 | 任务收尾 `ingest`（规则抽取，或 LLM 抽取且能在用户原文 grounding） | active / 1.0 | 直接生效 |
| `tool_observed` 工具观测 | 门控分支预留，**当前无生产入口** | active / 0.8 | 直接生效 |
| `user_implicit` 用户隐含 | 任务收尾 `ingest`（纠正、偏好等隐含表达） | candidate / 0.7 | 系统自动：`use_count+1 ≥ min_hits`（默认 3）自动确认；未达门槛则随「所有候选统一 30 天超时作废」一并清理 |
| 任意来源命中危险内容（路径/凭据/裸 token/破坏性操作） | 门控一票否决 | rejected / 0.0 | 直接拒绝，落脱敏壳且不可恢复 |

**B. 需要人工确认**（系统判断不了真实性，交管理页/对话「记住」）

| 来源/情形 | 实际产生入口 | 门控落点 | 确认分类 |
|---|---|---|---|
| `agent_inferred` 模型推断 | `create_memory` 工具固定来源；`ingest` 中 LLM 抽取无原文依据时降级 | candidate / 0.5 | `model_inference` |
| `agent_inferred` + `structured.revises` 修正覆盖 | `update_memory` 对已有记忆做身份变更 | candidate / 0.5 | `overwrite_active`（原条 active 时确认后 superseded；原条仍为 candidate 时生成即自动替代旧候选） |
| `doc_imported` 外部导入 | 门控分支预留，**当前无生产入口** | candidate / 0.4 | `low_authority`（接入后生效） |
| 未知 `source_type` | fail-closed | candidate / 0.5 | `model_inference` |

一句话：当前实际落地的条目里，**只有模型推断（`agent_inferred`）及其修正覆盖需要人工确认**；用户明说、工具观测直接生效，隐含偏好由系统自动收敛，危险内容直接拒绝，均不占用人工队列。

#### 4.3.2 人工确认流程（最新逻辑）

**取数与过滤**（`GET /memory/candidates`）：

1. `store.list_candidates` 取全部 `status='candidate'` 候选。
2. 逐条 `write_gate.review_plan(item)` 判定，返回 `None` 者计入 `auto_handled`、**不返回前端**（本列表只含候选，故实际就是 `user_implicit` 候选）。
3. 返回 `{items:[{...item, review}], auto_handled}`。`review` 含 `category / label / risk / reason / risk_if_wrong`，即前端"需确认原因"列的数据源。

`review_plan` 判定顺序（先到先得）：

| 顺序 | 条件 | 分类 |
|---|---|---|
| 1 | `status != candidate` 或 `source_type == user_implicit` | `None`，交系统自动收敛 |
| 2 | `structured.revises` 存在 | `overwrite_active` |
| 3 | `source_type == doc_imported` | `low_authority` |
| 4 | 其余（`agent_inferred`/未知来源） | `model_inference` |

**需人工确认的三类风险说明**（即 `_REVIEW_META`，随条目下发）：

| 分类 | 风险等级 | 为何需确认 | 确认错的后果 |
|---|---|---|---|
| 模型推断 `model_inference` | high | 内容由模型推断，无法追溯到用户原话，系统无从判断真假 | 错误事实参与后续检索与注入，持续误导后续回答 |
| 替换已有记忆 `overwrite_active` | high | 会用新内容替换一条已有记忆，属破坏性变更 | 新内容有误时原正确记忆被置为已取代，可能丢失 |
| 外部导入 `low_authority` | medium | 来源未经用户核实 | 错误信息长期保留并参与检索，污染后续判断 |

**状态转换**（每次均写 `memory_audit` 单一写口）：

```
                    confirm_items（提升前二次危险校验）
      candidate ───────────────────────────────────► active（1.0 生效）
          │  ▲                                          │
          │  │ restore_item                             │（structured.revises）
          │  │                                          ▼
   reject_items                                       旧条目 superseded
          ▼
      rejected
```

- `POST /memory/candidates/confirm` → `confirm_items`：带 `status='candidate'` 守卫；提升前二次危险校验，命中则改走 `reject_items`；通过则置 active/1.0 并推进 `last_used_at`；若 `structured.revises` 指向旧条目，旧条置 superseded。
- `POST /memory/candidates/reject` → `reject_items`：仅将仍为候选者置 rejected，非候选跳过，返回真实变更数。
- `POST /memory/items/{id}/restore` → `restore_item`：rejected → candidate（仅回候选，不直接回 active）；门控直接拒绝的脱敏壳不可恢复。
- `DELETE /memory/items/{id}` → `delete_item`：置 rejected，保留审计链。

**免人工的自动收敛**（不进人工队列）：

- 隐含偏好频次达标：`propose_candidate` 内 `use_count+1 ≥ min_hits`（默认 3）时自动走 `confirm_items`。
- 超时作废：`expire_stale_candidates` 把超过 30 天未确认且未再触发的**任一来源**候选经 `reject_items` 置 rejected（B 类待确认候选同样会到期作废）。
- 收尾提示：`proposal_hint` 只提示 `source_type != user_implicit` 的候选。

## 五、工具层（LLM 可见接口）

工具位于 `app/tools/agent/memory.py`，是暴露给模型的五件套接口，与底层核心读写函数分属不同层：工具只做参数归一化与转调，真正的读写在第六节的核心读写函数中完成。

| 工具 | 说明 |
|---|---|
| `search_memory(query, scope, scope_ref, top_k)` | 读：调 `retrieve.search`，返回命中条目摘要，成功回写观测 |
| `get_memory(mem_handle)` | 读：调 `store.get_item`，按句柄取完整条目 |
| `create_memory(content, entity_type, tags, scope, ...)` | 写候选：固定 agent_inferred，经 build_candidate + propose_candidate |
| `update_memory(mem_handle, content, title, entity_type, tags, importance)` | 修正：调 `write_gate.revise_item`，身份变更走候选新版本 |
| `delete_memory(mem_handle)` | 遗忘：调 `write_gate.forget_item` → `store.delete_item(action="forget")`，只置 rejected + 审计 |

## 六、核心读写函数说明

以下为 memory 系统内部真正落库与检索的核心函数，工具层只是其上层调用者，二者不是一回事。整个 memory 系统只有两条主干流程：**写入流**（门控 → 存储 → 审计）和**读取流**（检索 → 打分 → 注入 → 回写）。三层自上而下分工明确：门控层定「能不能写、写成什么状态」，存储层与检索层才真正读写 `memory_items`。

```
 写入流                                        读取流
 工具 / 系统 / 用户                             工具 search_memory / 注入 build_memory_context
        │                                              │
        ▼                                              ▼
 write_gate（门控层）                            retrieve（检索层）
 classify / apply_gate 定状态与置信度            base_filter 限定范围 → 双 FTS 召回
        │                                       → 兜底 → 扩召回 → 打分 → 去冗余 → top_k
        ▼                                              │
 store（存储层）                                        ▼
 upsert / supersede / archive / delete          inject（注入层）分档预算 → system 消息
        │                                              │
        ▼                                       touch_usage 命中回写 use_count / last_used_at
 memory_items + memory_audit
```

**写入流：谁写 → 过门控 → 落哪个状态**

```
 写入来源                  门控 classify                         存储 upsert_item          结果
 ────────                  ───────────────                       ─────────────────         ────
 create_memory ─┐
 ingest 抽取   ─┼─► 按 source_type 定 (status, confidence)
 用户明说/管理页 ┘         │
                          ├─ 危险内容（路径/凭据/破坏）─► rejected（脱敏壳，原文不入库）
                          ├─ user_stated   ────────────► active / 1.0
                          ├─ tool_observed ────────────► active / 0.8（附短 TTL）
                          ├─ user_implicit ────────────► candidate / 0.7（频次达标自动 confirm）
                          ├─ agent_inferred ───────────► candidate / 0.5
                          └─ doc_imported  ────────────► candidate / 0.4
                          │
                          ▼
                    按 (scope, scope_ref, kind, content_hash) 查重
                          ├─ 已存在 ──► 续期：use_count+1、last_used_at 前进，按来源权威合并状态
                          └─ 不存在 ──► INSERT 新行
                          │
                          ▼
                    memory_audit 落 propose / renew / revive（唯一审计写口）
```

**读取流：查什么 → 怎么召回 → 怎么排 → 注入谁**

```
 调用方                         retrieve.search                                  返回
 ──────                        ────────────────                                  ────
 search_memory ─┐
 build_memory_context ─┴─► 1. base_filter：status=active + 双时态有效 + scope/kind 范围
                                │
                                ▼
                             2. 词法召回
                                ├─ query ≥ 3 字：trigram + unicode61 双 FTS 取并集
                                └─ query < 3 字：unicode61；空则候选内 LIKE 兜底（绝不全表 LIKE）
                                │（FTS 异常降级：subject 精确匹配 → 再失败返回空）
                                ▼
                             3. 可选扩召回：向量余弦（开关）→ 同 subject 兄弟条目 → 实体两跳邻接
                                │
                                ▼
                             4. 打分：词法 + 重要性 + 置信度 + 时效等（memory.score.* 权重）
                                │
                                ▼
                             5. 去冗余：同 subject 只留来源最权威且最新的一条
                                │
                                ▼
                             6. 截断 top_k ────────────────────────────► 条目摘要 / 详情
                                │
                                ▼
                             仅注入路径（build_memory_context）：touch_usage 回写命中条目 use_count+1、last_used_at 前进
```

### 6.1 门控层（`services/memory/write_gate.py`）
| 函数 | 说明 |
|---|---|
| `classify(candidate)` | 纯函数，按 source_type 分派 (status, confidence)；危险内容全来源一票否决 |
| `apply_gate(candidate)` | 补 status/confidence + 解析正文有效期写 valid_from/valid_to |
| `propose_candidate(conn, candidate, actor, task_id)` | **唯一候选写入口**：过门控 → upsert → 写 propose 审计；user_implicit 频次达标自动 confirm |
| `confirm_items` / `reject_items` | 候选确认/拒绝，状态转换唯一入口，均写审计 |
| `revise_item` | 修正：身份变更走新候选，仅标注就地更新写 amend 审计 |
| `forget_item` | 遗忘，写审计 |
| `expire_stale_candidates` | 30 天超时候选作废（逾期未确认置 rejected） |

### 6.2 存储层（`services/memory/store.py`）
| 函数 | 说明 |
|---|---|
| `upsert_item(conn, item)` | 写入/冲突续期：同 `(scope, scope_ref, kind, content_hash)` 不重复插，use_count+1、last_used_at 前进，按来源权威合并状态 |
| `get_item` / `list_items` / `count_items` | 单条读 / 管理页分页列表 / 同口径总数 |
| `delete_item` / `restore_item` | 删除置 rejected（action 区分 delete/forget）/ 恢复为 candidate（仍须确认） |
| `supersede_item` / `archive_item` / `revive_item` | 统一状态写口，均写审计；revive 复用同身份墓碑行 |
| `touch_usage` | 命中回写：use_count+1、last_used_at 前进，只改使用字段 |
| `audit_log` | memory_audit 唯一写入口 |
| `compute_content_hash` / `normalize_text` | 正文归一化（去空白小写）→ sha256，去重唯一真源 |
| `base_filter` | 有效条目 WHERE 基座：status=active + 双时态有效 + scope/scope_ref/kind |

### 6.3 检索与注入层
| 函数 | 说明 |
|---|---|
| `retrieve.search(conn, query, ...)` | 双 FTS 混合检索（≥3 字 trigram，2 字 unicode61）→ 候选内 LIKE 兜底（绝不全表 LIKE）→ 同 subject 扩召回 → 配置化打分 → top_k；可选向量/图两跳扩召回 |
| `inject.build_memory_context(...)` | 分档预算（global→project→session 分配，session→project→global 裁剪）→ 产出 system 消息 → 落 memory_injection_log + 命中回写 |
| `episodic.recall_episodes` | 五场景只读派生：断点续跑/失败教训/决策溯源/唤醒续跑/成功经验，数据源 chat_tasks/chat_task_steps |
| `procedural.find_similar_tasks` / `render_procedural_block` | 操作步骤只读派生：按任务签名匹配同签名历史已完成任务，取 chat_task_steps 工具步骤渲染块 |
| `enhance.vector_candidates` / `build_edges` | 可选增强：本地字符 n-gram 哈希向量余弦召回 / scope 共现 + structured.entities 建邻接边 |




### 6.4 注入时机、入口与包裹格式

**两个获取时机（均走同一入口 `build_memory_context`）**

| 时机 | 代码入口 | 触发条件 | 结果去向 |
|---|---|---|---|
| 开场装配 | `services/agent/start_step.py` `run_start` | 每次任务启动，受记忆总开关保护 | 挂 `agent._memory_msgs`，只取数不注入 |
| 插话二次召回 | `services/agent/react_step.py` `_recall_memory_on_interjection` | 长任务中途有新 inbox 文本 `_last_inbox_text` | 传 `exclude_ids` 逐来源排除开场已注入项，只追加新来源 |

`_memory_msgs` 与 `_memory_injected_seen` 每轮由 `initialize_run_state.py` 清零。

**入口参数与下游取数**

`build_memory_context(signature, session_id, task_id, exclude_ids)`：
- `signature`：`task_signature(user_input)` 归一化签名（去路径/日期/季度/空白，保留数值与引号内对象）。
- `session_id` / `task_id`：取 `agent._start_meta`。
- 情景：`recall_episodes(conn, *, session_id, task_id, top_k)` 五场景只读派生，前四场景需 `session_id` 锚定，成功经验同会话优先、缺省跨会话。
- 程序：`find_similar_tasks(conn, signature, *, session_id, since, exclude_task_id, top_k, candidates)` 只取 `creation_source=user` 且 `status=completed` 的历史任务，签名严格相等，排除当前任务，带回看时间窗 `since_iso()`。

**取数输出与注入落点**

- 情景：`Episode`（scenario/task_id/summary/status/last_step/last_tool/error_message/user_input/created_at/detail）。
- 程序：`SignatureMatch` + `chat_task_steps` 步骤数组。
- 二者收敛为 `MemoryBlock`：情景块 scope=session、kind=episodic；程序块 scope=project、kind=procedural（`render_procedural_block`）。
- `_apply_budget` 按 scope 配额与总量上限裁剪，每块产出一条 `{"role": "system", "content": text}`。
- 开场经 `_build_injected_msgs` 置于注入区最前（紧贴 system）；插话经 `MessageBuilder.add_system_message` 追加 `conversation_history`。

**包裹格式（纯文本 + 块标签 + 来源行，非 JSON）**

```text
[情景记忆] 上次同一会话进展：
任务「…」状态=paused，最后步骤序号N，最后一步=…
任务「…」失败：…
延续此前决策：…
（来源任务 task_xxx）
```

```text
[程序性记忆] 同类历史任务的可复跑步骤（仅供参照，需按当前情况核验）：
任务task_xxx：
  1. 工具名(关键参数)
（来源任务 task_xxx，日期）
```

情景块每个场景只取一条；程序块每任务最多 `procedural_max_steps` 条步骤；超配额截断时保留 `prefix` 与 `source_line`，不截半行。程序块带"仅供参照、需核验"边界语，情景块只有陈述、无边界语，二者不对称。

**为什么恒为 role=system**

记忆是系统提供的背景事实，不是用户原话（user 会污染 `user_message_id` 回填锚点与用户消息四族分类）、不是模型决定（assistant 会诱导重复执行/幻觉）、不是工具结果（tool 须与上条 assistant 的 `tool_calls` 按 `tool_call_id` 严格配对，硬塞触发 provider 400）。故只能是 system；且 `inject_history` 只认 `{"role", "content"}` 两个键的字符串契约、不新增 LLM schema。

**包裹规矩的代码出处与规范文件**

包裹规矩的实际执行点在 `services/agent/message_builder.py`：`add_system_message`（构造 system 消息）、`inject_history`（插入位置：system 之后、task 之前）、`ensure_file_ref_rules`（幂等把格式约定并入 system 消息）；"行为准则属于 system 角色、不放进 user 消息"的 role 约定直接写在 `message_builder.py` 的 docstring 里。`doc-开发规范/` 目录未就此单独成文，定案散见设计文档 `[58]` §3.2.4 与 `[59]` §3.6（纯文本、带标签、带来源、非 JSON）。


## 七、任务中间定时 / 结束处理（系统自动）核查

第四节按触发主体把写入分为三类，本节专门核查「任务中间定时 / 结束处理（系统自动）」这一类：真实入口在哪、参数是否正确、写入什么 kind、可靠性、定时周期、什么算"结束"。该类实际由**三条彼此独立**的机制组成，不可混为一谈。

| 机制 | 入口 | 是否新增正文 | 作用 |
|---|---|---|---|
| A 收尾摄取 | `ingest.extract_from_task` | 是（新增 semantic/preference 候选） | 抽任务里的事实/偏好入 `memory_items` |
| B 巩固治理 | `consolidate.run` | 否（只改状态/重要性） | 对已有记忆去重、冲突消解、衰减、归档、建边 |
| C 候选超时作废 | `expire_stale_candidates` | 否（仅候选置 rejected） | 超 30 天未确认的候选作废（置 rejected），防无限堆积 |

### 7.1 收尾摄取 `ingest.extract_from_task`

签名 `async def extract_from_task(task_id, *, llm_agent=None) -> List[str]`，由 `agent_runner` 两处调用：

- **正常路径**（终态已随 final 落库、客户端关闭前）：传 `llm_agent=agent`，用当前模型跑「规则 + LLM」抽取。
- **finally 兜底**：只传 `task_id`，仅规则化；正常路径已产出（`agent._memory_ingested` 标记）则跳过，防 use_count 双计。

链路：`_fetch_row`(读 `chat_tasks`) → `_rule_candidates`/`_llm_candidates` → `build_candidate`(按 kind 策略补 title/scope/脱敏) → `write_gate.propose_candidate(conn, payload, actor="ingest", task_id=...)`(唯一候选写口，字段白名单过滤)。

写入 kind 仅 `semantic`/`preference`；分来源落状态：规则 `user_stated`→active/1.0、规则 `user_implicit`→candidate/0.7（累计达 `memory.write_gate.min_hits` 自动 confirm）、LLM `agent_inferred`→candidate/0.5（谎标 user_* 须 `_grounded_in_user` 整句对齐否则降级）、涉路径/凭据/破坏→rejected 脱敏壳。

可靠性：全程 try/except 静默降级不阻塞收尾；LLM 抽取 `asyncio.wait_for` 超时（默认 20s、下限 5s）；落库走 `db.atxn("chat")` 事务 + `upsert_item` 按 `(scope,scope_ref,kind,content_hash)` 去重幂等；`ingest_max_items`（默认 5）限额。

### 7.2 巩固治理 `consolidate.run`

**「巩固」= 对已落库记忆做后台整理**（类似人睡眠时整理记忆），不是新增记忆。`run(conn)` 顺序执行五步，每步独立 try/except，单步失败不影响其余：

| 步 | 函数 | 做什么 | 写口 |
|---|---|---|---|
| 去重 | `_dedup` | 同 `(scope,scope_ref,kind,归一正文)` 组内保留 `len(content)×importance` 最大者，余者 superseded | `supersede_item` |
| 冲突消解 | `_conflict` | 同 `(scope,scope_ref,kind,subject)` 按来源权威+最新留一，余者 superseded（只对带 subject 的条目生效，见下） | `supersede_item` |
| 衰减 | `_decay` | 仅当前有效（双时态）条目，按半衰期 `consolidate.half_life_days`（默认 30）降 importance，增量锚点幂等（同日连跑不二次复利） | 直接 UPDATE importance |
| 归档 | `_archive` | 仅当前有效（双时态）条目，importance < `consolidate.archive_below`（默认 0.2）且超 `ttl_days`（默认 90）未用 → archived | `archive_item` |
| 增强 | `_enhance` | 仅 `enhance.graph.enabled` 开启时按 scope 共现/实体建**邻接边**（向量是检索时惰性算，不在此建） | `build_edges` |

**均不新增正文、不物理删**，只改状态/重要性/建边。

**双时态取数**：去重/冲突/衰减/归档四步统一以 `store.base_filter`（`status=active` + 有效期未过 + 已生效）取数，排除 `valid_to` 已过期的异常存量，四步口径一致。

**冲突消解的唯一键：显式 `subject`（主题标签），严禁臆造**。`subject` 是破坏性语义键——`_conflict` 按它 supersede、`_expand_same_subject` 按它扩召回、graph 按它连边。系统只认写入方显式给出的主题（`create_memory`/`update_memory` 的 `tags`）；未给即 `subject=NULL`，该条只参与 `_dedup` 全文归一去重，**不参与**同主题收敛与扩召回。收尾摄取 `ingest` 的规则/LLM 抽取不产主题，同样为 NULL。
为什么不拿标题/正文前缀当 subject：前缀不是主题，两条「开头相同、内容不同」的不同事实会被误判同一主题并 supersede 掉一条，**静默丢数据**。主题只能由写入方显式表达；用户「改口」走 `create_memory`/管理页 amend 显式更新，不靠前缀猜测。

**谁调用、何时**（两个来源，代码注释里的"三触发"是误导——启动延迟与定时循环同属 `periodic_loop` 的首轮与后续轮）：
- 来源① 任务收尾：`agent_runner.finally`（每次任务终态必达）→ `schedule_after_task()` → `run_once("after_task")`，fire-and-forget，不阻塞收尾。
- 来源② 定时循环：应用启动 `main.startup → _start_memory_consolidation_task → periodic_loop()`，延迟 120s 首轮，之后每 `consolidate.interval_minutes`（默认 60 分钟）一轮。
- 两源都汇入 `run_once()`：同轮互斥不并发；互斥期后到的触发登记补跑，最多补 `_MAX_RERUNS=1` 轮，余者交下一周期幂等收敛。

**门控（已对齐）**：`run_once` 现同时判 `memory.enabled` 与 `memory.consolidate.enabled`，与 ingest（`ingest.py:253`）、expire（`main.py:506`）一致——memory 关闭即记忆零触点，不允许 consolidate 单独开启时越权读改库。

### 7.3 候选超时作废 `expire_stale_candidates`

**要解决什么**：候选（`status=candidate`）是待用户确认的临时条目，长期无人确认会无限堆积。本机制给候选设寿命：超 30 天未确认且未再被触发（`last_used_at` 亦陈旧），把它**作废**（`status→rejected`）——与用户在管理页点「拒绝」是同一终态、同一写口，只是执行者换成系统。
**为什么是「作废」不是「降级」**：降级指「退到更弱的运行模式」（如 FTS 失效改用 subject 精确匹配、LLM 抽取超时回退纯规则），系统仍照常服务；而这里条目不再参与任何流程，是**终止/拒绝**，故称「超时作废」。函数名 `expire`（过期）与此一致。
- 触发：`main._periodic_cleanup_loop` 每 3600s 扫一次，走 `write_gate.expire_stale_candidates`（`write_gate.py`），内部复用 `reject_items`（`actor="system"`），不另立状态机。
- 受 `memory.enabled` 门控：记忆关闭时连 `write_gate` 导入也跳过，零触点。
- 只改状态、不新增正文；只作用于候选，不碰 active 条目的去重/衰减。

### 7.4 触发时机与"结束"判定

| 机制 | 触发来源 | 入口 | 时机 |
|---|---|---|---|
| A 收尾摄取 | 任务收尾 | `agent_runner.finally → extract_from_task` | 每次任务终态（详见 7.1） |
| B 巩固治理 | 任务收尾 | `agent_runner.finally → schedule_after_task → run_once` | 每次任务终态后 fire-and-forget 一轮 |
| B 巩固治理 | 定时循环 | `main.startup → periodic_loop → run_once` | 延迟 120s 首轮，之后每 `interval_minutes`（默认 60 分钟） |
| C 候选超时作废 | 后台清理 | `_periodic_cleanup_loop → expire_stale_candidates` | 每 3600s 扫一次，候选超 30 天未确认且未再触发→rejected |

"任务结束"= agent 任务进入终态（completed/failed/cancelled），`agent_runner` 的 `finally` 必达；正常路径用当前模型跑规则+LLM 抽取，取消/异常走 finally 兜底规则化；同一 finally 内再 `schedule_after_task()` 触发治理轮。收尾摄取（A）纯事件驱动、无定时；巩固治理（B）除挂在 finally（来源①）外，还有独立的定时循环（来源②）。

### 7.5 开关默认值与实际配置

`settings_registry` 出厂默认全部关闭（`memory.enabled`、`memory.semantic.enabled`、`memory.preference.enabled`、`memory.consolidate.enabled`、`memory.enhance.vector/graph.enabled` 均为 False；仅 `memory.ingest.llm_enabled` 默认 True）。这**只是出厂默认值**，不是运行期强制值。

实际 `config/config.yaml` 的 `memory` 段已显式全开（`enabled/semantic/preference/consolidate/enhance.vector/enhance.graph` 皆 `true`；`ingest` 未写走默认 True）。按 `config_keys._get → get_config().get(key)` 逐键核对，上述 bool 运行期均读到 `true`，故任务完成时**实际会写入记忆**，与设置界面显示一致——"默认 False"与"不写入"是两个概念，用户已把默认值覆盖为 true。

### 7.6 配置键名与读取口径

`config.yaml` 的 `memory` 段键名与 `config_keys` 读取口径一致：检索时间窗为 `memory.episodic.lookback_days`（默认 30）、偏好开关为 `memory.preference.enabled`，界面/文件改动对这些键均生效；旧名 `episode`/`profile` 已随 `episode→episodic`、`profile→preference` 改名清理，无"写而不读"的死配置。


## 八、记忆的四维模型：状态 / 来源 / 类别 / 动作

记忆常被误读成"一张状态词表"，实际是**四个正交维度**被混在一起显示。它们回答四个不同问题，取值互不推导，不能当成同一层枚举并列：

| 维度 | 回答的问题 | 落库位置 | 词表 |
|---|---|---|---|
| ① 状态 status | 这条记忆现在处于什么生命周期？ | `memory_items.status` | candidate 候选 / active 生效 / superseded 已被取代 / archived 归档 / rejected 拒绝（移除） |
| ② 来源 source_type | 这条记忆是谁、怎么进来的？ | `memory_items.source_type` | user_stated 用户明说 / user_implicit 用户隐含 / agent_inferred 模型推断 / tool_observed 工具观测 / doc_imported 文档导入 |
| ③ 类别 kind | 记的是什么类型？ | `memory_items.kind` | semantic 语义事实 / preference 用户偏好 / episodic 情景事件 / procedural 操作步骤（后两类实时派生、不落库） |
| ④ 动作 action | 对它执行过什么操作？ | `memory_audit.action` | 事件流水，共 12 种，见 8.4 |

**正交关系**：一条记忆是 `(status, source_type, kind)` 的一个组合；动作只是 `memory_audit` 里追加的事件行，不改变这三字段的语义。所以"来源=user_stated"并不等于"状态一定=active"（危险内容可把 user_stated 直接判 rejected），"类别=preference"也不约束状态。状态、来源、类别是"它此刻是什么"，动作是"它经历过什么"，四者各答一问。

```
              ┌─────────────────────────────────────────────────┐
              │   一条记忆 = 三维坐标定位（当前值）+ 动作事件链    │
              └─────────────────────────────────────────────────┘

   ┌────────────────┐  ┌────────────────┐  ┌────────────────┐
   │ ① 状态 status   │  │ ② 来源 source   │  │ ③ 类别 kind     │
   │ 它现在到哪一步？ │  │ 谁·怎么进来的？ │  │ 记的是什么？    │
   └───────┬────────┘  └───────┬────────┘  └───────┬────────┘
           └───────────────────┼───────────────────┘
                               ▼
                 ┌──────────────────────────────┐
                 │ memory_items 中的一条记录      │   ← "它此刻是什么"
                 │ (status, source_type, kind)   │      三者各答一问、互不推导
                 └──────────────────────────────┘
                               ▲  同一条目
                               │  只追加、不改上面三字段语义
                 ┌─────────────┴────────────────┐
                 │ ④ 动作 action                 │   ← "它经历过什么"
                 │ memory_audit 事件流水          │
                 │ propose → confirm → supersede… │
                 └──────────────────────────────┘
```



### 8.1 状态 status（5 值）

| 值 | 含义 | 进入方式 | 参与召回 |
|---|---|---|---|
| candidate | 候选，待确认 | propose 产出（低权威来源、隐含偏好未达频次） | 否 |
| active | 生效 | 可信来源直写 / 候选确认 / 墓碑复活 | 是（且双时态有效） |
| superseded | 已被新版本取代 | 去重 / 冲突消解 / 身份变更修订 | 否（`superseded_by` 指向新条目） |
| archived | 归档，长期低价值 | 巩固归档（低重要度 + 久未使用） | 否 |
| rejected | 拒绝/移除（含危险内容一票否决） | 危险内容、用户拒绝、删除、超时作废 | 否（保留审计壳，原文不入库） |

候选制保证低权威与推断内容不能绕过确认直接生效；`rejected` 是唯一"终止"态，删除、遗忘与危险拒绝都汇入此态，一律不物理删。

```
                     入口：propose（新建，初始落点由来源直接决定）

     可信来源 / 工具观测            低权威 / 隐含 / 文档             危险内容
              │                            │                          │
              ▼                            ▼                          ▼
       ┌────────────┐    confirm     ┌────────────┐    reject    ┌────────────┐
       │   active   │◄───────────────│ candidate  │─────────────►│  rejected  │
       │    生效    │                │    候选    │              │    移除    │
       └────────────┘                └────────────┘              └────────────┘
         │       │                          │                        │    ▲
         │       │ supersede                │ supersede              │    │ delete / forget
         │       ▼                          ▼                        │    │ （来自任意状态）
         │  ┌────────────────────────────────────┐                 │    │
         │  │             superseded             │                 │    │
         │  │             已被取代               │                 │    │
         │  └────────────────────────────────────┘                 │    │
         │ archive                                                  │    │
         ▼                                                          │    │
      ┌────────────┐       restore（rejected → candidate）          │    │
      │  archived  │◄───────────────────────────────────────────────┘    │
      │    归档    │                                                     │
      └────────────┘                                                     │
            ▲                                                            │
            └───────── revive（非 active 态 + 权威达标 + 补正文 → active）┘
```

> 回流补全：`rejected → candidate`（restore，仅回候选仍需确认）；`rejected / superseded / archived → active`（revive，同身份再次触发且来源权威达标时复活并补正文）。`renew` 不改状态只记来源/置信度实变，`amend` 不改状态只改标注。



### 8.2 来源 source_type（5 值）

来源在写入时决定门控结果（status/confidence），是**由来源分派**，不是写入方随意指定：

| 来源 | 含义 | 门控默认落点 | 可信度 |
|---|---|---|---|
| user_stated | 用户明说或显式"记住" | active / 1.0 | 最高 |
| user_implicit | 用户隐含表达（纠正、偏好倾向） | candidate / 0.7，频次达标自动确认 | 中高 |
| tool_observed | 工具实测观测 | active / 0.8（无显式有效期则长期） | 高 |
| agent_inferred | 模型推断 | candidate / 0.5 | 低（模型工具写入固定此来源） |
| doc_imported | 外部文档导入 | candidate / 0.4 | 最低 |

危险内容（路径 / 凭据 / 破坏性操作）对**全部来源**一票否决 → rejected；未知来源 fail-closed 降为 candidate / 0.5。

```
              来源权威阶梯（左高 → 右低），来源在写入时决定门控落点

  置信 / 权威： 1.0 ─────────────────────────────────────────────────────► 0.4

   user_stated    tool_observed    user_implicit    agent_inferred   doc_imported
   用户明说        工具观测         用户隐含          模型推断          文档导入
       │              │                │                │                │
       ▼              ▼                ▼                ▼                ▼
  active / 1.0   active / 0.8    candidate / 0.7  candidate / 0.5  candidate / 0.4
    直写生效       直接生效        频次达标自动确认    工具写入固定     禁止自动提升

  ────────────────────────────────────────────────────────────────────────────
   全部来源：危险内容（路径 / 凭据 / 破坏性操作）→ 一票否决 rejected
             未知来源 → fail-closed 降为 candidate / 0.5
```



### 8.3 类别 kind（4 值）

| kind | 含义 | 落库 | 缺省 scope | 注入通道 |
|---|---|---|---|---|
| semantic | 语义事实 | 是 | global | 语义通道 |
| preference | 用户偏好 | 是 | global | 偏好通道 |
| episodic | 情景事件 | 否，实时派生自 `chat_tasks` / `chat_task_steps` | session | session 情景通道 |
| procedural | 操作步骤 | 否，实时派生自 `chat_task_steps` | global | 程序记忆通道 |

落库仅 semantic / preference；episodic / procedural 由只读派生模块实时生成，不进 `memory_items`。

```
                       类别 kind 的两条去向：落库 vs 实时派生

     ┌──────────────── memory_items 落库（可持久、参与检索）────────────────┐
     │    semantic 语义事实                    preference 用户偏好           │
     │    缺省 scope：global                   缺省 scope：global            │
     │    注入：语义通道                        注入：偏好通道                │
     └──────────────────────────────────────────────────────────────────────┘
                                    ▲
                          写入落库  │  （仅这两类进表）
     ┌──────────────────────────────┴───────────────────────────────────────┐
     │    episodic 情景事件                       procedural 操作步骤         │
     │    来源：chat_tasks / chat_task_steps      来源：chat_task_steps       │
     │    缺省 scope：session                     缺省 scope：global          │
     │    注入：session 情景通道                  注入：程序记忆通道           │
     └──────────────── 实时只读派生，不落 memory_items ──────────────────────┘
```



### 8.4 动作 action（审计事件，12 种）

动作是 `memory_audit` 里的事件流，回答"谁在何时对这条做了什么"，与状态当前值分离——同一词根不代表同层（动作里的 `confirm` 是操作，状态里的 `active` 是结果）：

> 每种动作如何驱动状态迁移，见 §8.1 状态机图上的边标签；本表补全动作的触发方与影响口径。

| action | 触发方 | 对 status 的影响 | 说明 |
|---|---|---|---|
| propose | 任务收尾摄取 / 工具新建 | 新建或续期，落 active / candidate / rejected | 唯一候选写入口，写后落 propose 审计 |
| confirm | 用户确认 / 隐含偏好达频次 | candidate → active | 确认前二次危险校验，命中转 reject |
| reject | 用户拒绝 / 危险内容 | → rejected | 拒绝即终止 |
| amend | 工具修正标注 | 不改状态（就地更新 title / subject / importance） | 身份不变，纯标注变更 |
| supersede | 去重 / 冲突 / 身份变更修订 | 旧 → superseded | `superseded_by` 链到新条目 |
| archive | 巩固归档 | active → archived | 低重要度 + 久未使用，不物理删 |
| revive | 同身份再次触发（upsert 命中） | 非 active 态 → active | 权威性达标才复活并补正文 |
| renew | 同身份再次触发但未复活 | 状态一般不变，记录来源 / 置信度实变 | use_count / last_used_at 前进 |
| restore | 管理页恢复 | rejected → candidate | 仅回候选，仍须确认才生效 |
| delete | 管理页删除 | → rejected | 不物理删 |
| forget | 工具 `delete_memory` | → rejected | 不物理删 |
| feedback | 采纳反馈回灌 | 可能置回 candidate 待复核 | 记录采纳结论，不改正文 |

**读法示例**：一条 `source_type=user_implicit, kind=preference, status=active` 的记忆，意为"用户隐含表达出的偏好，因反复出现达到频次门槛已被确认生效"；其审计链会依次出现 `propose`（首次候选）→ `confirm`（达频次提升）两条 action。状态是"此刻"，动作是"经过"，来源与类别是"它是什么"，四维各答一问，不可互相替代。


