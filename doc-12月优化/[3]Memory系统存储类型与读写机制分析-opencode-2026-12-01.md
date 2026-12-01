# Memory 系统结构分析

## 一、存储类型（kind）与实时派生

单一真源：`backend/app/services/memory/candidate.py` 的 `KIND_POLICY`，**仅含落库两类**。

记忆的 kind 名统一为业界四分（`semantic/preference/episodic/procedural`），但只有前两类落库，后两类实时派生：

| kind | 含义 | 落库 | 缺省 scope | TTL | 注入范围 |
|---|---|---|---|---|---|
| `semantic` | 语义事实 | 是（KIND_POLICY） | global | long（不写 valid_to） | 走语义通道 |
| `preference` | 用户偏好 | 是（KIND_POLICY） | global | long | 走偏好通道 |
| `episodic` | 情景事件 | 否，实时派生 | session | — | session |
| `procedural` | 操作步骤 | 否，实时派生 | global | — | global |

会话级无 scope_ref 时回落 global（fail-closed，防无处可检索）。落库两类（semantic/preference）TTL 均为 long、不再写 valid_to；情景事件/操作步骤由 `episodic.py` / `procedural.py` 实时派生（数据源 `chat_tasks` / `chat_task_steps`），不进 `memory_items`、不走 `KIND_POLICY`。

## 二、存储的数据形式

落库单元 = `MemoryItem` 数据类（`services/memory/models.py`），字段与 `memory_items` 表一一对应，共 20 列：

```
id, scope, scope_ref, kind, subject, title, content, structured,
source_type, source_ref, confidence, importance, valid_from, valid_to,
recorded_at, superseded_by, status, last_used_at, use_count, content_hash
```

- `scope`：global | project | session；`scope_ref`：global 强制空串（SQLite UNIQUE 不约束 NULL）。
- `source_type`：user_stated | user_implicit | tool_observed | agent_inferred | doc_imported。
- `status`：candidate | active | superseded | archived | rejected。
- `structured`：JSON 字符串（如 `{"revises": "<旧条目id>"}`）；`content_hash`：正文去空白小写后 sha256。
- 双时态：`valid_from` / `valid_to`（ISO 本地时间，无 Z）；`superseded_by` 指向替代条目。
- `id`：对外**语义句柄**，非内部身份。格式 `<kind前缀>-<标题slug>[-序号]`（前缀语义→`fact`、偏好→`pref`、情景→`epi`、步骤→`proc`；slug 取标题/正文的中文/字母/数字、小写、截 16 字符；撞车按 `-2/-3` 递增）。让模型可理解、可回传、可经 `resolve_item_id` 语义自纠错，降低 identifier 幻觉。内部身份实为 `(kind, content_hash)`，改 id 不影响去重/冲突链。


一条记录示例：

```json
{
  "id": "pref-偏好中文回复",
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

注入时渲染为 `MemoryBlock`（scope/kind/text/source_ref/source_refs/ref_kind/source_time/char_count/prefix/source_line），`ref_kind` 区分来源 id 空间：item=memory_items.id，task=chat_tasks.task_id。

## 三、物理存储位置

**所有记忆表都在同一个 SQLite 物理文件：`{数据根}/db/chat_history.db`**（db_name=`chat`）。

- 数据根解析唯一点：`app/db/database.py` 的 `resolve_data_dir()`：`OMNI_DATA_DIR` 环境变量优先，缺省 `Path.home() / ".omniagent"`；在 `get_conn` 内惰性解析（不在导入期冻结）。
- 库文件路径唯一拼装点：`db_file_path(db_name)` → `db_dir() / _DB_FILES[db_name]`；`_DB_FILES["chat"] = "chat_history.db"`，`_DB_SUBDIR = "db"`。
- 建表入口：`init_chat_db()` 内调 `_init_memory_tables(conn)`（`db_initializer.py:660`），幂等建表 + 双 FTS + 六触发器。
- 情景记忆的"实时派生"数据源 `chat_tasks` / `chat_task_steps` 也在同一个 `chat_history.db`。

同库内的记忆相关表：

| 表 | 作用 |
|---|---|
| `memory_items` | 主表，长期记忆条目（20 列）；`UNIQUE(scope, scope_ref, kind, content_hash)`；4 个索引（scope/subject/kind/status） |
| `memory_audit` | 审计链：id, item_id, action, actor, task_id, before_json, after_json, created_at |
| `memory_injection_log` | 每次注入观测：task_id, injected_ids, source_task_ids, chars_by_scope, retrieval_ms, omitted_ids, sources, created_at |
| `memory_fts_tri` | FTS5 虚拟表，`tokenize='trigram'`（≥3 字查询） |
| `memory_fts_uni` | FTS5 虚拟表，`tokenize='unicode61'`（2 字查询） |
| `memory_embeddings` | 可选增强，开关开启才建：item_id, model, embedding(BLOB), text_hash, created_at |
| `memory_edges` | 可选增强，实体两跳邻接：src, dst, relation |

双 FTS 均以 `content='memory_items', content_rowid='rowid'` 建外部内容表，6 个触发器（ai/ad/au 各两套）保证 title/content/subject 更新时索引同步。

## 四、写 memory 的三类触发路径

写记忆按**触发主体**分三类：模型工具（LLM 调用）、任务中间定时/结束处理（系统自动）、用户管理页面确认（用户）。三类都落到同一张 `memory_items` 表，但入口与状态机不同：模型工具与系统自动产出候选或做状态治理，用户确认是候选提升为 active 的主要出口。

### 1. LLM 调用处理（模型工具，`app/tools/agent/memory.py`）
模型在对话中主动调用的三个写工具，来源固定 `agent_inferred`（candidate/0.5），涉路径/凭据/破坏性操作一票否决：
- `create_memory` → `write_gate.propose_candidate`（`memory.py:467` → `write_gate.py:203`）：参数校验 → 枚举白名单（kind/scope 非法回落 semantic/global）→ `classify` 门控 → `store.upsert_item` 按 `(scope, scope_ref, kind, content_hash)` 去重 → `audit_log(propose)`；危险内容落 `rejected` 只留脱敏审计壳。
- `update_memory` → `write_gate.revise_item`（`memory.py:597` → `write_gate.py:318`）：`_plan_revision` 判身份变更（kind/content_hash 变）走新候选、`structured.revises` 链旧条目；纯标注变更（title/subject/importance）走 `_revise_annotations` 就地 UPDATE + `amend` 审计。
- `delete_memory` → `write_gate.forget_item` → `store.delete_item`（`write_gate.py:311` → `store.py:496`，`action="forget"`）：状态置 `rejected`，非物理删。

### 2. 任务中间定时 / 结束处理（系统自动）
- 结束收尾 `ingest.extract_from_task`：规则 + LLM 双通道抽候选，统一经 `propose_candidate` 落库；规则命中"记住我/我叫" → `user_stated`（active/1.0）、"我喜欢/以后都" → `user_implicit`（candidate/0.7，频次达标经 confirm 提升），LLM 抽 `agent_inferred`（candidate/0.5）；路径/凭据先经 `redact_dangerous` 脱敏再过门控。
- 中间/定时 `consolidate.run`：顺序执行 `_dedup → _conflict → _decay → _archive → _enhance`（由 `run_once` / `periodic_loop` / `schedule_after_task` 触发，受 `memory.consolidate.enabled` 控制）；`_dedup` / `_conflict` 走 `store.supersede_item`，`_decay` / `_archive` 走 `store.archive_item`（只改状态不物理删），`_enhance` 只建向量/邻接边不改正文。已删除 `_distill`：procedural 改实时派生、不落库，本作业不再提炼程序记忆入库。

### 3. 用户管理页面确认（用户，`app/api/v1/memory_routes.py`）
用户在前端管理页操作或对话内回复「记住」，只做状态转换、不新增正文：
- `confirm_items`：candidate → active/1.0，提升前二次危险校验，命中转 `reject_items`。
- `reject_items`：candidate → rejected。
- `store.restore_item`：rejected → candidate，仍须确认才生效。
- 三条均经 `memory_audit` 单写口记录。

## 五、工具层（LLM 可见接口）

工具位于 `app/tools/agent/memory.py`，是暴露给模型的五件套接口，与底层核心读写函数分属不同层：工具只做参数归一化与转调，真正的读写在第六节的核心读写函数中完成。

| 工具 | 说明 |
|---|---|
| `search_memory(query, scope, scope_ref, top_k)` | 读：调 `retrieve.search`，返回命中条目摘要，成功回写观测 |
| `get_memory(memory_id)` | 读：调 `store.get_item`，按 id 取完整条目 |
| `create_memory(content, entity_type, tags, scope, ...)` | 写候选：固定 agent_inferred，经 build_candidate + propose_candidate |
| `update_memory(memory_id, content, title, entity_type, tags, importance)` | 修正：调 `write_gate.revise_item`，身份变更走候选新版本 |
| `delete_memory(memory_id)` | 软遗忘：调 `write_gate.forget_item` → `store.delete_item(action="forget")`，只置 rejected + 审计 |

## 六、核心读写函数说明

以下为 memory 系统内部真正落库与检索的核心函数，工具层只是其上层调用者，二者不是一回事。

### 门控层（`services/memory/write_gate.py`）
| 函数 | 说明 |
|---|---|
| `classify(candidate)` | 纯函数，按 source_type 分派 (status, confidence)；危险内容全来源一票否决 |
| `apply_gate(candidate)` | 补 status/confidence + 解析正文有效期写 valid_from/valid_to |
| `propose_candidate(conn, candidate, actor, task_id)` | **唯一候选写入口**：过门控 → upsert → 写 propose 审计；user_implicit 频次达标自动 confirm |
| `confirm_items` / `reject_items` | 候选确认/拒绝，状态转换唯一入口，均写审计 |
| `revise_item` | 修正：身份变更走新候选，仅标注就地更新写 amend 审计 |
| `forget_item` | 软遗忘，写审计 |
| `expire_stale_candidates` | 30 天超时候选降级 |

### 存储层（`services/memory/store.py`）
| 函数 | 说明 |
|---|---|
| `upsert_item(conn, item)` | 写入/冲突续期：同 `(scope, scope_ref, kind, content_hash)` 不重复插，use_count+1、last_used_at 前进，按来源权威合并状态 |
| `get_item` / `list_items` / `count_items` | 单条读 / 管理页分页列表 / 同口径总数 |
| `delete_item` / `restore_item` | 软删置 rejected（action 区分 delete/forget）/ 恢复为 candidate（仍须确认） |
| `supersede_item` / `archive_item` / `revive_item` | 统一状态写口，均写审计；revive 复用同身份墓碑行 |
| `touch_usage` | 命中回写：use_count+1、last_used_at 前进，只改使用字段 |
| `audit_log` | memory_audit 唯一写入口 |
| `compute_content_hash` / `normalize_text` | 正文归一化（去空白小写）→ sha256，去重唯一真源 |
| `base_filter` | 有效条目 WHERE 基座：status=active + 双时态有效 + scope/scope_ref/kind |

### 检索与注入层
| 函数 | 说明 |
|---|---|
| `retrieve.search(conn, query, ...)` | 双 FTS 混合检索（≥3 字 trigram，2 字 unicode61）→ 候选内 LIKE 兜底（绝不全表 LIKE）→ 同 subject 扩召回 → 配置化打分 → top_k；可选向量/图两跳扩召回 |
| `inject.build_memory_context(...)` | 分档预算（global→project→session 分配，session→project→global 裁剪）→ 产出 system 消息 → 落 memory_injection_log + 命中回写 |
| `episodic.recall_episodes` | 五场景只读派生：断点续跑/失败教训/决策溯源/唤醒续跑/成功经验，数据源 chat_tasks/chat_task_steps |
| `procedural.find_similar_tasks` / `render_procedural_block` | 操作步骤只读派生：按任务签名匹配同签名历史已完成任务，取 chat_task_steps 工具步骤渲染块 |
| `enhance.vector_candidates` / `build_edges` | 可选增强：本地字符 n-gram 哈希向量余弦召回 / scope 共现 + structured.entities 建邻接边 |
