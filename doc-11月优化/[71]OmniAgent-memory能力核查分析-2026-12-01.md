# OmniAgent 已实施 Memory 能力核查分析（对照第9章四类长期记忆）

> 核查对象：`F:\OmniAgentAs-01\backend\app\services\memory\` 全包（17 文件）+ 工具层 `tools/agent/memory.py` + 路由 `api/v1/memory_routes.py` + 建表 `db/db_initializer.py` + 时间口径 `utils/time_utils.py`
> 核查方法：逐文件精读，以第9章四类长期记忆（情景 / 语义 / 程序 / 用户画像）为纲，按「写入—存储—巩固—检索—注入—反馈—评测」全链路对照
> 写作原则：只说已实施代码的真实状态，做得好的一句带过，重点标「做得不好 / 不太好 / 不完美」并给证据行号
> 编号说明：每个问题一个唯一编号 `MEM-01…MEM-38`，编号按章节顺序连续排布；`[P0/P1/P2]` 仅为严重度属性，不再充当问题标识。

---

## 一、总体结论

设计完成度很高（四类记忆 + 写入门控 + 双时态 + 软删审计 + 巩固五步 + 混合检索 + 候选确认 + 评测四项），**代码层面几乎每个理想机制都写了**；但**真正的运行闭环是断的**：

- 默认所有开关关闭，开箱即零记忆；
- 生产侧写入来源只有 `agent_inferred` 一条活路，门控里 5 类来源中 4 类是"预留死分支"；
- 情景/程序记忆是"实时 SQL 视图"而非落库资产，且被 `session_id` 钉死，跨会话不召回；
- 三期辛苦提炼并落库的 `procedure` 条目**根本不进注入**（注入走一期实时派生）——写入与读取两套数据源不统一；
- 所谓"向量语义召回"实为字符 n-gram 哈希，不具备语义能力。

一句话：**骨架完整、血肉偏秀；机制全写了，但连起来跑的那条主线只有 semantic(fact) + profile(preference) 真正在转。**

严重度分布：P0 结构性断链/失效 5 项（MEM-01…05）、P1 明显不完美 13 项、P2 次要优化 20 项，合计 38 项。

### 问题编号索引（全量 38 条，编号 = 正文出现顺序）

| 编号 | 严重度 | 问题 | 章节 |
|---|---|---|---|
| MEM-01 | P0 | 双轨并存：三期落库的 procedure 不进注入 | 三 |
| MEM-02 | P0 | 情景/程序被 session_id 钉死，跨会话不召回 | 三 |
| MEM-03 | P0 | 生产侧来源单一，门控多数分支不可达 | 三 |
| MEM-04 | P0 | 默认全线关闭，能力存在但不在线 | 三 |
| MEM-05 | P0 | 缺"对话/任务结束自动抽取记忆"的摄取管道 | 三 |
| MEM-06 | P1 | 情景不是记忆资产，是实时 SQL 视图 | 四 |
| MEM-07 | P2 | 情景场景偏窄，只有失败教训没有成功经验 | 四 |
| MEM-08 | P2 | 决策溯源靠关键词命中 thought，抽取粗糙 | 四 |
| MEM-09 | P2 | 情景块每场景只取一条，信息量天花板低 | 四 |
| MEM-10 | P1 | 语义必须关键词命中才召回，本质词法而非语义 | 五 |
| MEM-11 | P1 | "向量语义召回"名不副实 | 五 |
| MEM-12 | P1 | 冲突消解依赖 subject，但 subject 非必填 | 五 |
| MEM-13 | P2 | 去重只有精确 hash + 去标点，无同义合并 | 五 |
| MEM-14 | P2 | recency 打分用 recorded_at 而非 last_used_at | 五 |
| MEM-15 | P2 | 双时态字段是空壳 | 五 |
| MEM-16 | P1 | 画像=偏好条目集合，覆盖不了画像四要素 | 六 |
| MEM-17 | P1 | 只收 global 偏好，项目级偏好不进画像 | 六 |
| MEM-18 | P2 | 画像稳定存量与 importance 衰减互相打架 | 六 |
| MEM-19 | P2 | 无画像新鲜度/完整度治理、无缺失提示 | 六 |
| MEM-20 | P1 | 程序签名严格相等，召回面极窄 | 七 |
| MEM-21 | P1 | 无成功率驱动的程序演进闭环 | 七 |
| MEM-22 | P2 | 程序模板只是"工具名+参数"流水账 | 七 |
| MEM-23 | P2 | 评测与学习不闭环 | 七 |
| MEM-24 | P1 | 巩固以开关为前提，_running 是进程内布尔 | 八 |
| MEM-25 | P2 | 巩固是全表扫描式批量作业 | 八 |
| MEM-26 | P2 | episode 升 fact 是整段原样复制，不抽取 | 八 |
| MEM-27 | P2 | 两跳建边有越界 break | 八 |
| MEM-28 | P1 | 评测是离线统计，无在线闭环 | 八 |
| MEM-29 | P2 | 反馈只调 importance，不调 confidence/source_type | 八 |
| MEM-30 | P2 | 无记忆总量/容量上限与淘汰策略 | 八 |
| MEM-31 | P2 | 预算按 scope 分档，不按记忆类型分档 | 九 |
| MEM-32 | P2 | 块级截断按块一刀切 | 九 |
| MEM-33 | P1 | usage 信号被"注入即计用"污染 | 九 |
| MEM-34 | P2 | 情景/程序每轮实时查表且无缓存 | 九 |
| MEM-35 | P1 | 存储位置与形态选型合理但非最优 | 十 |
| MEM-36 | P1 | 使用时机与注入方法可用但不完美 | 十 |
| MEM-37 | P2 | _SOURCE_AUTHORITY 与 models 注释口径不一致 | 十一 |
| MEM-38 | P2 | tool_observed_ttl_days 属死配置 | 十一 |

---

## 二、做得好的部分（公允记录，一句带过）

- 写入门控来源分级、危险内容（路径/凭据/破坏性操作）拦截、候选制（不直写 active）、修正候选 `revises` 链：设计严谨，`write_gate.py:77-101/120-157`。
- 存储层双时态、软删（rejected）+ `memory_audit` 审计链、`supersede/archive/revive/restore` 统一写口：治理最小集扎实，`store.py`。
- 冲突续期按来源权威阶梯（`store.py:61-72/182-200`）、FTS 六触发器自动同步（`db_initializer.py:713-761`）、本地时区口径统一：这两项经核查无隐患，排除。
- 巩固五步（去重/冲突/提炼/衰减/归档）+ 增量衰减锚点防复利：思路正确，`consolidate.py:237-268`。
- 注入零退化（开关关/异常一律返回空、单块失败不拖垮）、命中回写：工程健壮性到位，`inject.py`。

---

## 三、跨类结构性缺陷（P0，最该先修）

### MEM-01 [P0] 双轨并存：三期落库的 procedure 不进注入（写入≠读取，最严重）
- 现象：注入程序记忆时走**一期实时派生**——`find_similar_tasks` + `load_steps_by_task`（`inject.py:113-134`），**从不读 `memory_items` 里 kind=procedure 的条目**。
- 而三期 `_distill_procedures` 却把同类成功任务提炼成 procedure 候选落库（`consolidate.py:160-203`，带 `success_count/steps/signature`）。
- 影响：三期提炼的程序模板成了"只写不读"的孤岛；`procedure` 条目的 `success_count`、`structured.steps`、衰减归档、反馈纠错全部无法作用于实际注入。这是典型的写入路径与读取路径不一致，违反单一真源/DRY。
- 情景同理：`memory_items` 的 episode 条目只被 `_distill_episodes` 消费升 fact（`consolidate.py:110-133`），本身不进注入；注入的情景走一期派生。

### MEM-02 [P0] 情景/程序记忆被 session_id 钉死，跨会话完全不召回
- 证据：情景四场景全部 `WHERE session_id=?`（`episodic.py:78/101/122/151`）；程序 `find_similar_tasks(..., session_id=session_id, ...)`（`inject.py:115`）；语义 `recall_facts(..., scope_ref=session_id)` 只召回会话+全局（`inject.py:156`）。
- 影响：长期记忆的核心价值是跨会话/跨任务复用。换一个会话，相同的任务，程序模板与历史教训完全不召回。"长期"名不副实，本质是"会话内历史视图"。评测里 `resume_success_rate`（`eval.py:43`）想测的跨会话续做，恰恰没有记忆支撑。

### MEM-03 [P0] 生产侧来源单一，门控多数分支实际不可达
- 证据：工具写入来源固定 `agent_inferred`（`memory.py:422`，接口已去掉 source_type 入参）；`write_gate.py:29-31` 自陈："生产侧暂无 user_stated/user_implicit/tool_observed/doc_imported 摄取入口，这些分支与 write_gate.min_hits、tool_observed.ttl_days 当前不可达"。
- 影响：所有记忆一律 `candidate/0.5`，须人工确认才 `active`。第9章赖以提升体验的三大机制**实际不运行**：
  - "用户明说即生效"（`user_stated`→active/1.0）；
  - "隐含偏好频次提升"（`user_implicit` + `min_hits=3`）；
  - "工具观测短 TTL"（`tool_observed` + 7 天）。
  门控写了 5 类来源，只有 1 类活。

### MEM-04 [P0] 默认全线关闭，能力"存在但不在线"
- 证据：`memory.enabled` / `semantic.enabled` / `profile.enabled` / `consolidate.enabled` / `enhance.vector` / `enhance.graph` 默认全 `False`（`config_keys.py:15/28/29/33/39/40`）。
- 影响：开箱即零记忆、零巩固、零衰减、零评测。设计再全，默认体验是"没有记忆"。

### MEM-05 [P0] 缺"对话/任务结束自动抽取记忆"的摄取管道（生产时机最薄弱）
- 现象：唯一真正的内容抽取入口是模型在任务进行中主动调 `memory_write`（`memory.py:398`）；覆盖稀疏、召回率不可控。
- 任务收尾虽有异步巩固 `schedule_after_task`（`agent_runner.py:852` → `consolidate.py:347`），但默认关（`config_keys.py:33`）；且其"提炼"输入是 `memory_items` 里 `kind='episode' AND status='active'`（`consolidate.py:112-113`），而**系统没有任何自动写入 episode 条目的路径**（episode 只是 `episodic.py` 实时派生视图，不落库），故 `_distill_episodes` 近乎空转；`_distill_procedures` 的产物又不进注入（见 MEM-01）。
- 影响：**"模型记得才记、忘了就没了"**。缺的不是门控而是摄取管道——业界在任务终态/每轮结束用 LLM 自动抽取"值得记的事实/偏好/事件"再入库，本系统完全缺失；用户说"记住我的邮箱是 X"也不会即时落库（`user_stated` 分支不可达，见 MEM-03）。这是全链路最不合理、最该补的时机缺口。

---

## 四、情景记忆（episodic）专项

### MEM-06 [P1] 不是"记忆资产"，是实时 SQL 视图
- 直接现查 `chat_tasks/chat_task_steps` 现算（`episodic.py:75-182`），不落库、无独立生命周期、无巩固/遗忘/合并。任务/步骤表一旦清理，情景记忆随之消失，无经验沉淀。

### MEM-07 [P2] 场景偏窄，只有"失败教训"没有"成功经验"
- 四场景：断点续跑 / 失败教训 / 决策溯源 / 唤醒续跑（`episodic.py:75/99/119/149`）。缺正向的"同类成功关键做法"作为情景。

### MEM-08 [P2] 决策溯源靠关键词命中 thought，抽取粗糙
- `_DECISION_HINTS = ("决定","选择","采用","方案","因为","原因","改为")`（`episodic.py:29`，命中判定 `:135`），易误判普通思考、漏掉无关键词的关键决策；每任务至多 3 条、每条 100 字（`episodic.py:24-25/137-138`）。

### MEM-09 [P2] 情景块每场景只取一条，信息量天花板低
- `render_episodic_block` 按场景去重仅留首条（`episodic.py:194-200`，编辑历史注明为"避免先追加场景占满条数"的整改），单场景信息上限被压到 1 条。

---

## 五、语义记忆（semantic / fact）专项

### MEM-10 [P1] 必须关键词命中才召回，本质是词法而非语义
- 无 keyword 直接返回空（`semantic.py:24-26`）；keyword=任务签名（`inject.py:156`），而签名是"去路径/日期/数字"的归一串（`procedural.py:47-62`）。大量与任务动作无关的事实（用户所在公司、项目技术栈等）匹配不上签名就召回不到，召回率低。

### MEM-11 [P1] "向量语义召回"名不副实
- 双 FTS trigram/unicode61 + LIKE 兜底（`retrieve.py:62-102`）；"向量"是字符 n-gram 特征哈希 + 固定 256 维（`enhance.py:26-27/81-92`，`_VECTOR_MODEL="hash-ngram-v1"`），本质是稀疏词袋随机投影，**不具语义相似能力**。
- 影响：同义/近义改写（"用户喜欢简洁" vs "用户偏好简短回答"）无法召回。若文档宣称"向量语义召回"，应纠正为"字符 n-gram 字面召回"。

### MEM-12 [P1] 冲突消解依赖 subject，但 subject 非必填、实际大概率缺失
- `_conflict` 只处理 `subject IS NOT NULL`（`consolidate.py:88-91`）；工具 `tags(→subject)` 是可选参数（`memory.py:420`，`subject = (tags or "").strip() or None`）。
- 影响：同实体不同属性值的语义冲突绝大多数不被识别，多条矛盾事实可同时 `active`、一起注入，模型看到自相矛盾的"历史事实"。（检索侧的同 subject 扩召回 `retrieve.py:113-138`、去冗余、两跳建边也同样因 subject 缺失而失效。）

### MEM-13 [P2] 去重只有"精确 hash + 去标点近重复"，无同义合并
- `compute_content_hash` 去空白小写精确判重（`store.py:41-44`）；`_dedup` 去标点归一（`consolidate.py:50-79`）。措辞不同而语义相同者仍堆叠。

### MEM-14 [P2] recency 打分用 recorded_at 而非 last_used_at
- 老而频繁命中被使用的事实，不会因"近期使用"提升 recency（`retrieve.py:174-193` 仅用 `recorded_at`）；外加 usage 权重仅 0.10、importance 0.15（`config_keys.py:45-46`），反馈 ±0.05/0.10 对最终排序影响被稀释。

### MEM-15 [P2] 双时态字段缺事实有效期业务语义
- 工具写入不设 `valid_from/valid_to`（`memory.py:398` 起无这两个入参，默认 None），缺少"事实有效期"业务语义（如"该结论 2026 年前有效"）。该字段当前仅用于治理与工具 TTL：`supersede_item` 时置 `valid_to` 终结旧条目、`tool_observed` 短 TTL 由 `apply_gate` 置 `valid_to`，`base_filter` 据此兜底过滤（`store.py:84-85`）。事实型时序管理实际未启用。

---

## 六、用户画像（profile）专项

### MEM-16 [P1] 画像=偏好条目集合，覆盖不了画像四要素
- `load_profile` 只取 `scope=global + kind=preference`（`profile.py:29`）。没有身份（姓名/角色）、协作风格、语言/时区、禁忌/约束等结构化画像维度。第9章画像的"是谁/偏好/约束/协作"只落实了"偏好"一项。

### MEM-17 [P1] 只收 global 偏好，项目级偏好不进画像
- 固定 `base_filter("global", "", "preference")`（`profile.py:29`）；项目特定偏好（"本项目用 pnpm"）进不了常驻画像，只能指望语义检索命中——而 MEM-10 又要求签名匹配，大概率漏。

### MEM-18 [P2] 画像"稳定存量"与 importance 衰减互相打架
- 画像端刻意不叠 TTL 以保稳定（`profile.py:9-10` 编辑历史）；但 `_decay` 直接按半衰期降 importance（`consolidate.py:237-268`），反馈也改 importance。画像 top_k 默认仅 3（`config_keys.py:21`），长期不用偏好被衰减后会被挤出画像。两个机制目标冲突，画像稳定性并未真正保证。

### MEM-19 [P2] 无画像新鲜度/完整度治理、无缺失字段提示、无更新冷却策略
- 画像读取仅按 importance 取 top_k（`profile.py:26-38`），缺失维度、过期偏好、更新频率均无治理。

---

## 七、程序记忆（procedural）专项

> 本章的两条根因性问题已在 MEM-01（三期 procedure 不进注入）与 MEM-02（跨会话钉死）定义，此处不再单列编号，仅补充程序专项自身问题。

### MEM-20 [P1] 签名"严格相等"，召回面极窄
- `find_similar_tasks` 归一后严格 `sig == signature`（`procedural.py:100`）。用户换个说法（"整理这份报告" vs "帮我把这个报告整理一下"）签名不同即不召回。缺语义相似度。

### MEM-21 [P1] 无成功率驱动的程序演进闭环
- 一期派生无 success_count；三期落库虽有 `success_count`（`consolidate.py:199`），但该条目不被注入（MEM-01），"按成功率演化程序记忆"的回路断裂。失败任务被整体排除（`consolidate.py:171-172`），步骤不带"易错点/教训"。

### MEM-22 [P2] 模板只是"工具名+参数"流水账
- `extract_tool_steps` 只渲染工具名与 7 个白名单参数（`procedural.py:40,112-142`），无决策分支/前置条件/异常处理，复用价值有限。

### MEM-23 [P2] 评测与学习不闭环
- `eval.repeat_error_rate` 能统计重复错误率（`eval.py:18-40`），但没有任何机制把"高频失败签名"回灌程序记忆去规避，只统计不学习。

---

## 八、巩固 / 治理 / 评测专项

### MEM-24 [P1] 巩固以开关为前提（默认关），且 `_running` 是进程内布尔
- `run_once` 先判 `consolidate_enabled()`（默认 False→永不复利）（`consolidate.py:315`）；`_running` 单锁仅进程内（`consolidate.py:45`），多 worker/多进程下有重入风险。

### MEM-25 [P2] 巩固是全表扫描式批量作业
- `_dedup/_conflict/_decay` 每次 `SELECT` 全部 active 条目（`consolidate.py:55-60/88-91/245-247`），量级上来后 O(N) 全表 + 定时每 60 分钟全扫，扩展性差。

### MEM-26 [P2] episode 升 fact 是"整段原样复制"，不抽取
- `_distill_episodes` 直接把 episode 正文当 fact 落候选（`consolidate.py:125-131`），可能把带情境的叙述当通用事实，语义质量低。

### MEM-27 [P2] 两跳建边有越界 break（默认关，影响小）
- `build_edges` 的 `examined` 为全局累计（`enhance.py:188`），一旦累计达 `_EDGE_PAIR_CAP`（默认 2000），内层与外层 groups 循环相继 break（`enhance.py:194-203`），导致**后续 scope 组被整体跳过**；仅当先遍历组内 subject 数较大（配对数 ≥2000）时才会在首组耗尽 CAP，通常影响小且默认关。

### MEM-28 [P1] 评测是离线统计，无在线闭环
- `eval.py` 四项指标靠离线算（`:167-175`），`calibrate` 需手动跑；`precision@k` 依赖人工 `feedback.accepted` 标注（`:82-105`），无人标注则无数据，评测形同虚设。无记忆污染检测、无预算触顶率报警。

### MEM-29 [P2] 反馈只调 importance，不调 confidence/source_type
- 纠正降级到 candidate 后再确认仍是来源不区分的 1.0（`write_gate.py:160-183`）。反馈信号维度单一。

### MEM-30 [P2] 无记忆总量/容量上限与淘汰策略
- 仅靠 importance 归档；`archived` 不物理删可长期滞留占空间（`consolidate.py:271-282`，设计取舍，但缺容量治理）。

---

## 九、注入 / 预算专项

### MEM-31 [P2] 预算按 scope 分档，不按记忆类型分档
- `_apply_budget` 只按 global/project/session 三档配额（`inject.py:64-97`，默认 400/600/400、总 2200，`config_keys.py:16-19`），缺"按记忆类型保底配额"。各块实际归属：程序块固定 `scope="project"`（`procedural.py:176`）、情景块 `scope="session"`（`episodic.py:234`）、画像块 `scope="global"`（`profile.py`）、语义块按命中条目实际 scope 分组。同类块及跨块会在对应 scope 档内相互挤占，但配额不按记忆类型分配。

### MEM-32 [P2] 块级截断按块一刀切
- `_truncate_text` 对超配额块整体截断（`inject.py:44-61`），可能截掉块内靠后的相关条目。

### MEM-33 [P1] usage 信号被"注入即计用"污染
- `touch_usage` 对全部 `injected_ids` 一律 +use_count（`inject.py:178-182` → `store.py:484-493`），不管模型是否真的采纳；只有人工 `feedback.accepted` 才区分。usage 打分因此失真，反过来又反馈到检索排序。

### MEM-34 [P2] 情景/程序每轮实时查 chat 表并逐任务读步骤，注入延迟随历史增长
- `_collect` 每轮现查 `recall_episodes` + `find_similar_tasks` 并逐任务 `load_steps_by_task`（`inject.py:109-149`），有 `retrieval_ms` 观测（`inject.py:201`）但无缓存。

---

## 十、全链路工程三问专项（存储形态 / 生产时机 / 使用与注入）

> 前四~九章按"记忆类型"与"治理环节"拆解；本章换一个正交视角，就整条链路的三个工程问题做整体定性。生产时机一条已在 MEM-05 定义，本章不再重复展开，只做归纳与交叉引用。

### MEM-35 [P1] 存储位置与形态：选型合理，但不算最优
- 位置：记忆与 `chat_tasks/chat_task_steps` 同库同文件，全部读写走 `db.atxn("chat")`（`memory.py:450`、`consolidate.py:322`）。
- 形态：单宽表 `memory_items`（双时态 + `structured` JSON 列，`db_initializer.py:656-678`）+ 双 FTS5 contentless 表 `memory_fts_tri/uni` 与六触发器（`db_initializer.py:721-761`）+ 独立 `memory_audit`、`memory_injection_log`（`:684-706`）；可选 `memory_embeddings`（256 维 BLOB）、`memory_edges`（`enhance.py:36-57`，开关开启才建）。
- 定性：**关系库 + FTS 的轻量选型方向正确**（零外部依赖、事务/软删/审计齐全），但有四处不最优：
  1. **同库写竞争**：记忆写入、巩固、以及**每轮注入命中的 `touch_usage` 回写**（`inject.py:178-182`）都往 chat 主库 UPDATE。SQLite 单写者，记忆写放大与主链路抢写锁；记忆宜独立库/独立连接，至少与任务主库分离。
  2. **粒度太粗**：一条记忆即一段 `content` 全文（`memory_items.content`），不做"事实原子化"拆分，去冗余与冲突消解精度受限（另见 MEM-12/MEM-13）。
  3. **实体只有单列文本 `subject`**（`db_initializer.py:661`），非"实体-关系-值"结构，`memory_edges` 只能靠共现凑边（`enhance.py:176-217`）。
  4. **无归档分区**：`archived` 仍留主表，巩固按 `status='active'` 全表扫（`consolidate.py:245-247`），量级上升后 O(N)（另见 MEM-25/MEM-30）；双时态字段实际未启用（见 MEM-15）。

### 生产时机（见 MEM-05）— 整条链路最薄弱的一环
- 归纳：现有生产入口仅三条——模型主动 `memory_write`、任务收尾异步巩固（默认关且提炼输入空转）、下一轮短语确认（只提升已有候选不产生新内容）。缺的是**自动抽取摄取管道**（LLM 在任务终态/每轮结束抽取事实/偏好/事件），详见 MEM-05。

### MEM-36 [P1] 使用时机与注入方法：方向对、够健壮，但不完美
- 时机：**只在任务 start 装配一次**（`assemble_start_step` → `build_memory_context`，`start_step.py:779`）；ReAct 多步循环中途不再刷新。
- 方法：`build_memory_context` 产出若干 `role=system` 消息，追加在摘要块之后（`_build_injected_msgs` 三分支唯一出口 `base + _memory_msgs`，`start_step.py:276/295`），参与超窗判定、不写 `conversation_history`；零退化/单块失败降级（`inject.py:186-214`）。
- 不完美处（预算/信号/实时查表见 MEM-31/33/34，此处只列"时机与方法"特有的）：
  1. **只开场注入、中途不刷新**：长任务/多步工具链执行中新出现的上下文不会再召回，记忆成了"一次性开场白"。
  2. **注入位置靠后**：记忆作为独立 `system` 块追加在历史末尾，而非并入 system prompt 固定区/任务输入顶部；多块 system 分散且靠后被后续消息稀释。
  3. **检索触发窄**：语义块要求 `session_id` 且无 keyword 不召回（`inject.py:154-156`），scope 收敛本会话 + global，项目级/跨会话事实召不回（另见 MEM-02/MEM-10）。
- 结论：**使用/注入"可用但不完美"**——时机（仅开场）、位置（末尾）、触发面（窄）三处是"方法层"可直接改进的点。

### 三问小结
> 三问合看：**存储"合理非最优"（MEM-35）、生产时机"最不合理"（MEM-05）、使用注入"可用不完美"（MEM-36）**。抓手优先级：先补生产摄取管道（MEM-05，决定"有没有记忆"），再修存储锁竞争与事实粒度（MEM-35，决定"记忆扛不扛量"），最后调注入时机与位置（MEM-36，决定"记忆用不用得上"）。

---

## 十一、命名/一致性小瑕疵

### MEM-37 [P2] `_SOURCE_AUTHORITY` 与 `MemoryItem.source_type` 注释口径不一致
- `_SOURCE_AUTHORITY` 含 `user_implicit`（`store.py:61-67`），但 `MemoryItem.source_type` 注释只列 4 种（`models.py`），文档口径不一致。

### MEM-38 [P2] `tool_observed_ttl_days()` 属死配置
- 配置读取存在（`config_keys.py:131-134`），但 `tool_observed` 来源不可达（见 MEM-03），属死配置。

---

## 十二、整改建议（按「必须做 / 可选做」归类，可选做再分优先/后续）

> 分类判据（本版以「是否必须现在修」为行动口径，替代原 P0/P1/P2「严重程度」排序）：
> - **必须做**：系统性 / 架构性 / 功能性缺陷。代码虽有实现，但架构或功能缺陷使记忆的「数据产生链路 / 数据消费链路 / 数据模型 / 资产形态 / 存储结构」从根上不成立，会形成遗传问题——越晚改，迁移与重建成本越高；后续扩展升级若求完美，必然被迫改动系统架构。此类不现在修，后续任何扩展都建立在错误地基上。
> - **可选做**：在正确地基之上做打磨、增强、参数调优、治理补全、场景扩充、在线闭环。改与不改都不动系统架构，可随资源与需求排期。
> 说明：本章已用「必须做 / 可选做」两分类替代原 P0/P1/P2 行动口径。必须做段各条统一标 `[必须做]`；可选做段再细分为「优先做（这次做）」与「后续做」——优先做各条标 `[这次做]`，后续做各条沿用原 `[P1/P2]` 仅为历史「严重度」参考、行动上均归后续。正文三~十一章仍以 `[P0/P1/P2]` 表示严重度。

### 必须做段（地基层：不做则后续扩展推倒重来）

> 编号：MEM-01、02、03、04、05、06、10、12、35
> 分布：MEM-01/02/03/05 为数据产生与消费的双轨断链、跨会话召回失效、来源体系空转、无自动摄取；MEM-04 默认值默认全关使能力零数据、属功能根基；MEM-06 为情景非沉淀资产；MEM-10 为语义召回词法硬门槛；MEM-12 为 subject 未升为一等公民；MEM-35 为存储同库写竞争与事实/实体粒度。以上均为「结构 / 架构 / 功能根基」层，修不好则后续扩展须重构骨架或从零无数据。

#### MEM-01 [必须做] 打通 procedure/episode 双轨断链
- 目标：写入与读取单一真源，消除"只写不读"孤岛。
- 整改：注入侧 `inject._collect` 的程序/情景块改为优先读 `memory_items`（kind=procedure/episode、status=active 经 `store.base_filter`）并按 `success_count/steps` 渲染；或明确废弃三期 procedure 落库、只保留一期派生。二选一，禁止两套并存。
- 验收：`memory_items` 中存在 procedure 条目时，注入日志 `sources`/`injected_ids` 能出现其 id。

#### MEM-02 [必须做] 解除 session_id 钉死，支持跨会话召回
- 目标：与"长期记忆"定位对齐。
- 整改：`episodic._recall_*` 与 `procedural.find_similar_tasks` 的 `session_id` 改为可选收敛——同会话优先、缺省允许按签名/scope 跨会话召回（同会话加权重而非硬过滤）；语义 `recall_facts` 的 `scope_ref` 同理放开到 project/global。
- 验收：新会话下相同签名任务能召回上一会话的程序模板与失败教训。

#### MEM-03 [必须做] 补真实摄取入口，激活门控分支
- 目标：让门控 5 类来源里除 agent_inferred 外至少有 user_stated/user_implicit 可达。
- 整改：新增摄取通道（见 MEM-05 的 LLM 抽取）按来源打标：用户明说→`user_stated`（`classify` 已定义 active/1.0），隐含偏好→`user_implicit`（candidate/0.7，`write_gate.py:92-93` 与 `min_hits` 提升已实现）；严禁开放模型自证来源绕过候选门控。
- 验收：用户明确陈述类信息可落 active；隐含偏好累计达 `write_gate.min_hits` 自动提升。

#### MEM-04 [必须做] 默认值策略
- 目标：避免"默认全关=永远没被验证"、能力零数据。
- 整改：至少让 `semantic/profile` 在 `memory.enabled` 开启时进入可评估状态；`consolidate` 提供开箱可用的轻量默认或明确引导；保留 enhance 默认关。
- 验收：`memory.enabled=true` 后主链路 semantic/profile 有实际注入与巩固记录。

#### MEM-05 [必须做] 补"任务终态/每轮结束"自动抽取摄取管道
- 目标：解决"模型记得才记"的根本缺口，让"有没有记忆"不取决于模型是否主动调 `memory_write`。
- 整改：在任务终态（`agent_runner.py:852` 收尾点旁）或每轮结束，增加一次 LLM 抽取：从对话/任务步骤提炼候选事实/偏好/事件，经 `write_gate.propose_candidate` 入库（来源按 MEM-03 打标）；同时为 episode 落库建立路径，使 `consolidate._distill_episodes`（`consolidate.py:110-133`）有真实输入。
- 验收：完成一个正常任务后，无需模型显式 `memory_write`，`memory_items` 也能新增经门控的候选条目。

#### MEM-06 [必须做] 情景从"实时 SQL 视图"升级为可沉淀资产
- 整改：任务收尾把关键情景（成功/失败教训）落 `memory_items`（kind=episode），由 MEM-05 的 episode 落库路径承接；`episodic.py` 保留为视图兜底。
- 验收：任务清理 `chat_tasks` 后，已落库情景仍可召回。

#### MEM-10 [必须做] 语义检索去掉"必须关键词命中"的硬门槛
- 整改：`semantic.recall_facts`（`semantic.py:24-26`）无 keyword 时改为按 scope/importance 兜底召回（有界），或接入向量（配合 MEM-11）；注入侧 `inject.py:154` 不再强依赖 signature。
- 验收：与任务动作无关但相关的事实（项目技术栈等）可在合适范围被召回。

#### MEM-12 [必须做] subject 提升为一等公民
- 整改：写入时自动生成/要求 subject（实体+属性），工具 `memory.py:420` 不再默认 None；或改用"实体-属性-值"三元组结构。让 `consolidate._conflict`（`consolidate.py:88-91`）、同 subject 扩召回（`retrieve.py:113-138`）、两跳真正生效。
- 验收：同实体不同属性值的事实能被冲突消解、只留最权威一条。

#### MEM-35 [必须做] 存储解耦与事实细化
- 整改：记忆写入/回写迁出 chat 主库或改独立连接，规避 SQLite 单写者锁竞争；事实做原子化拆分；`subject` 提升为一等公民（与 MEM-12 合并）。
- 验收：记忆写放大不再与任务主链路抢锁；冲突消解精度提升。

---

### 可选做段（在正确地基上打磨增强，按需排期）

> 细分判据：本段再分「优先做（这次做）」与「后续做」两类。**优先做**＝补齐「基础数据完整性 / 可用性」的硬缺口——造成记忆类别缺失、数据字段能力断层、或已产生数据的自动消费断链，不补则记忆信息缺胳膊少腿或存而不用；**后续做**＝在完整数据之上做质量、排序、性能、治理、评测、口径等修修补补，不改变「数据有没有、能不能被自动用上」。

#### 优先做（这次做——让基础数据不残缺、能被自动消费）

> 编号：MEM-07、15、17。判据：MEM-07 情景缺「成功经验」类别；MEM-15 时序事实无有效期写入通道；MEM-17 项目级偏好自动注入无消费通道。三者均为「该有的数据必须有 / 能表达 / 能被用」的硬缺口，排本轮优先；其余为质量、性能、治理、评测等打磨项，列入后续。

##### MEM-07 [这次做] 情景补充"成功经验"场景
- 整改：`recall_episodes`（`episodic.py:168-182`）增"同类成功关键做法"场景（非仅失败/断点/决策/唤醒）。
- 验收：成功任务的可复用做法作为情景被召回。

##### MEM-15 [这次做] 启用双时态真实语义
- 整改：写入路径（`memory.py:398`）增加 `valid_from/valid_to` 入参与业务语义（如"该结论有效期"），`base_filter` 真正承载有效期过滤。
- 验收：时序事实能按有效期自动失效/生效。

##### MEM-17 [这次做] 项目级偏好纳入可配置画像
- 整改：`load_profile` 的 `base_filter("global", "", "preference")` 拓展为"global + 当前 project"可配置多 scope，项目偏好进入常驻画像。
- 验收：项目特定偏好无需关键词命中即随画像常驻注入。

#### 后续做（在完整数据之上修修补补：质量 / 排序 / 性能 / 治理 / 评测 / 口径）

> 编号：MEM-08、09、11、13、14、16、18、19、20、21、22、23、24、25、26、27、28、29、30、31、32、33、34、36、37、38。以下条目均可在现有结构内改进 / 扩展，不改动系统架构，且不决定「数据有没有、能不能被自动用上」。

##### MEM-11 [P1] 诚实命名或接入真嵌入
- 整改：要么把"向量语义召回"改名为"字符 n-gram 字面召回"；要么在 `enhance.embed_text`（`enhance.py:81-92`）接入真嵌入模型（保留 hash 兜底）。
- 验收：文档口径与实现一致；若接入真模型，同义改写可召回。

##### MEM-16 [P1] 画像升级为多维结构化
- 整改：在 `profile.load_profile`（`profile.py:26-38`）之外增加身份/风格/约束维度（可借 `structured` 或专门 kind），不再只取 preference。
- 验收：画像块能体现"是谁/偏好/约束/协作"至少四类中的多类。

##### MEM-20 [P1] 程序签名从"严格相等"放宽到相似匹配
- 整改：`find_similar_tasks`（`procedural.py:100` 的 `sig == signature`）改为归一签名 + 相似度阈值（编辑距离/向量/关键词相似），同会话优先。
- 验收：换措辞的同类任务能召回既有程序模板。

##### MEM-21 [P1] 建成功率驱动的程序演进闭环
- 整改：让 procedure 条目进入注入（依赖 MEM-01），用 `success_count` 与反馈 `accepted` 驱动其 importance/排序；失败任务提炼"易错点"而非整条排除（`consolidate.py:171-172`）。
- 验收：高成功率程序模板在同类任务注入中排序上升，失败教训影响后续步骤提示。

##### MEM-24 [P1] 巩固触发与并发治理
- 整改：默认值按 MEM-04 调整；`_running`（`consolidate.py:45`）改为跨进程可感知的锁（DB 锁行/文件锁），避免多 worker 重入。
- 验收：多 worker 下同一时刻只跑一轮巩固。

##### MEM-28 [P1] 评测接入在线闭环
- 整改：把 `repeat_error_rate`/`precision_at_k`（`eval.py:18-105`）接看板与自动降权，形成"评测→反馈→检索"回路；减少对人工 `feedback.accepted` 的强依赖（可用注入后行为信号弱标注）。
- 验收：高频失败签名可自动触发记忆/程序降权或提示。

##### MEM-33 [P1] 修正"注入即计用"的信号污染
- 整改：`touch_usage`（`inject.py:178-182`）区分"注入"与"实际采纳"——注入只记 `last_used_at` 或轻量计数，采纳（模型引用/用户确认）才 `use_count+1`；usage 打分改用采纳信号。
- 验收：usage 分数不再随反复注入虚高，排序反映真实采纳。

##### MEM-36 [P1] 注入时机与位置优化
- 整改：由"仅 start 一次"改为"关键节点按需追加召回"；记忆块并入 system prompt 固定区靠前，而非追加在历史末尾；放宽语义检索触发面（与 MEM-02/MEM-10 合并）。
- 验收：长任务中途出现的新上下文可被二次召回；记忆块不被后续消息稀释。

##### MEM-08 [P2] 决策溯源细化
- 整改：`_DECISION_HINTS`（`episodic.py:29`）与 thought 命中逻辑升级为结构化标记（显式决策字段）或更强判定，降低误判/漏判。
- 验收：关键决策漏抽率下降，普通思考误判减少。

##### MEM-09 [P2] 情景块按场景配比取多条
- 整改：`render_episodic_block`（`episodic.py:194-200`）在配额内改为每场景可配比多条，而非硬性 1 条。
- 验收：多场景情景信息量提升且不互相挤占。

##### MEM-13 [P2] 去重增加同义合并
- 整改：`_dedup`（`consolidate.py:50-79`）在精确 hash + 去标点之外，叠加向量/相似度近重复判定（依赖 MEM-11 若接真向量）。
- 验收：同义不同措辞的重复事实被合并。

##### MEM-14 [P2] recency 改用 last_used_at
- 整改：`retrieve._score`（`retrieve.py:174-193`）recency 取 `max(recorded_at, last_used_at)`；并评估提高 usage/importance 权重或反馈幅度。
- 验收：频繁被用的事实 recency 提升并稳定排前。

##### MEM-18 [P2] 调解画像稳定性与衰减冲突
- 整改：画像条目（global preference）在 `_decay`（`consolidate.py:237-268`）中豁免或降低衰减速率，避免与"稳定存量"目标打架。
- 验收：长期不用偏好不被衰减挤出画像 top_k。

##### MEM-19 [P2] 补画像治理
- 整改：为画像增加缺失维度提示、过期检测、更新冷却（写入门控侧节流）。
- 验收：画像完整度/新鲜度可观测、可维护。

##### MEM-22 [P2] 程序模板升级为含分支/前置/异常
- 整改：`extract_tool_steps`（`procedural.py:112-142`）扩展提取决策分支、前置条件、异常处理，而非仅"工具名+参数"。
- 验收：程序模板复用价值提升。

##### MEM-23 [P2] 让评测驱动程序学习
- 整改：把高频失败签名（`eval.py:18-40`）回灌程序/记忆，生成规避提示或降权。
- 验收：重复错误率随迭代下降。

##### MEM-25 [P2] 巩固增量/分页替代全表扫
- 整改：`_dedup/_conflict/_decay`（`consolidate.py:55/88/245`）改为按时间窗/游标增量处理或分页。
- 验收：数据量增长后巩固耗时可控。

##### MEM-26 [P2] episode 升 fact 改为抽取而非复制
- 整改：`_distill_episodes`（`consolidate.py:110-133`）用 LLM 抽取通用事实，剥离情境叙述。
- 验收：升 fact 的语义质量提升，噪声下降。

##### MEM-27 [P2] 修复两跳建边越界 break
- 整改：`build_edges`（`enhance.py:189-203`）把外层 break 改为 continue/分组预算，避免只处理首个 scope 组。
- 验收：多 scope 组均参与建边。

##### MEM-29 [P2] 反馈扩展到 confidence/source_type
- 整改：反馈（`write_gate.py:160-183` 确认链路）按来源区分置信度，而非一律 1.0。
- 验收：反馈信号更符合来源可信度。

##### MEM-30 [P2] 增加容量上限与淘汰
- 整改：为 `memory_items` 设总量/容量阈值，archived 定期冷存或清理（`consolidate.py:271-282`）。
- 验收：库规模有界，长滞留可控。

##### MEM-31 [P2] 预算按记忆类型保底
- 整改：`_apply_budget`（`inject.py:64-97`）在 scope 配额之外增"按类型保底配额"，防语义/画像挤占情景/程序。
- 验收：各记忆类型均有最低注入机会。

##### MEM-32 [P2] 截断改为按条目保持完整
- 整改：`_truncate_text`（`inject.py:44-61`）按条目粒度取舍，保留靠后相关条目而非块尾一刀切。
- 验收：截断后块内相关条目损失降低。

##### MEM-34 [P2] 情景/程序注入缓存
- 整改：为 `_collect`（`inject.py:109-149`）的实时查表加短 TTL 缓存或预计算，降低随历史增长的延迟。
- 验收：`retrieval_ms` 随历史增长趋稳。

##### MEM-37 [P2] 统一来源类型口径
- 整改：`store.py:61-67` 与 `models.py` 的 source_type 注释对齐（补 user_implicit 等）。
- 验收：文档与代码来源集合一致。

##### MEM-38 [P2] 清理死配置
- 整改：`tool_observed_ttl_days`（`config_keys.py:131-134`）在 MEM-03 打通 tool_observed 前标注保留原因，或随来源打通启用。
- 验收：无"读了但永不可达"的配置歧义。

---

## 十三、核查证据文件索引

| 关注点 | 文件 |
|---|---|
| 四类记忆定义/数据类 | `services/memory/models.py` |
| 语义召回 | `services/memory/semantic.py` / `retrieve.py` |
| 用户画像 | `services/memory/profile.py` |
| 情景（实时派生） | `services/memory/episodic.py` |
| 程序（实时派生） | `services/memory/procedural.py` |
| 存储/双时态/审计 | `services/memory/store.py` |
| 写入门控/候选制 | `services/memory/write_gate.py` |
| 巩固五步/触发 | `services/memory/consolidate.py` |
| 向量/两跳增强 | `services/memory/enhance.py` |
| 注入编排/预算 | `services/memory/inject.py` |
| 反馈/观测 | `services/memory/feedback.py` |
| 评测 | `services/memory/eval.py` |
| 配置默认值 | `services/memory/config_keys.py` |
| 工具入口/来源固定 | `tools/agent/memory.py` |
| 管理路由 | `api/v1/memory_routes.py` |
| 注入装配/确认接入 | `services/agent/start_step.py:744/775/779` |
| 巩固收尾调度 | `services/agent/agent_runner.py:852` |
| FTS 触发器/建表 | `db/db_initializer.py:656-770` |
| 时区口径 | `utils/time_utils.py:39-47` |

---

分析人：opencode　时间：2026-12-01 08:15
