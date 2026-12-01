# OmniAgent 已实施 Memory 能力核查分析（对照第9章四类长期记忆）

**创建时间**：2026-12-01 08:15:00
**更新时间**：2026-12-01 12:25:18
**版本**：v1.4

**版本历史**：
- v1.0　2026-12-01 08:15:00　opencode　创建：以第9章四类长期记忆为纲的 38 条问题核查分析
- v1.1　2026-12-01 09:59:34　小欧　10 轮三堂会审订正：修正 3 处事实错误与 6 处文档硬伤；MEM-04 由 P0 下调 P1 并移出地基层，MEM-35 移出地基层；补入 7 条漏报风险（MEM-39~MEM-45）；重写 MEM-01/MEM-06 互斥方案，收回 MEM-12 三元组方案
- v1.2　2026-12-01 10:15:01　opencode　MEM-01 定案方案 A 并删除互斥方案 B：补选型依据（一致性/单一真源/扩展落点/可靠性/零退化兜底），对 A 的候选→active 前置条件给出修正（巩固产物按可信来源落 active、归属 MEM-03，不放宽 base_filter）
- v1.3　2026-12-01 10:20:16　opencode　第十二章行动分段定稿为「必须做 / 这次做 / 后续做」：必须做 7 条（MEM-01/02/03/05/06/10/12）、这次做 10 条（MEM-04/07/15/17/36/39/40/41/43/44）、后续做 28 条，合计 45 条无遗漏
- v1.4　2026-12-01 12:25:18　小欧　两次代码提交 3 遍复核+case 实证后的整改落地记录：修复 2 处 P1 真 bug（episode 跨会话串味、`_grounded_in_user` 5 字子串伪造 user_stated）；单一真源收口（采纳结论只留 memory_audit、摄取唯一入口 extract_from_task、状态映射收口 status_table、store.row_to_item 公开替私有）；fail-closed（ref_kind 必填、未知 kind 跳过、裸 token 门控拦截）；确定性（replay expected 排序、截断常量单点、配置下限统一）；MEM-06 口径统一为主备关系（沉淀为真源/实时派生降级兜底）

**编写人**：opencode　**更新人**：小欧

> 核查对象：`F:\OmniAgentAs-01\backend\app\services\memory\` 全包（17 文件）+ 工具层 `tools/agent/memory.py` + 路由 `api/v1/memory_routes.py` + 建表 `db/db_initializer.py` + 时间口径 `utils/time_utils.py` + 渲染/运行时视图 `render.py`、`runtime_view.py` + 前端 memory 模块（`frontend/src/features/memory/`、`frontend/src/services/api/memory.api.ts`）
> 核查方法：逐文件精读，以第9章四类长期记忆（情景 / 语义 / 程序 / 用户画像）为纲，按「写入—存储—巩固—检索—注入—反馈—评测」全链路对照；v1.1 增加 10 轮三堂会审（证据复核 / 文档一致性 / 合理与关联 / 风险边界 / 整改可行性 / 10 大规范 / 前后端对照 / 反方辩护 / 终审仲裁）
> 写作原则：只说已实施代码的真实状态，做得好的一句带过，重点标「做得不好 / 不太好 / 不完美」并给证据行号；v1.1 对会审裁定为"夸大 / 有补偿机制"的条目如实标注订正，不隐去原分析脉络
> 编号说明：每个问题一个唯一编号 `MEM-01…MEM-45`，编号按章节顺序连续排布；`[P0/P1/P2]` 仅为严重度属性，不再充当问题标识。

---

## 一、总体结论

设计完成度很高（四类记忆 + 写入门控 + 双时态 + 软删审计 + 巩固五步 + 混合检索 + 候选确认 + 评测四项），**代码层面几乎每个理想机制都写了**；但**真正的运行闭环是断的**：

- 默认所有开关关闭，开箱即零记忆（v1.1 订正：属 `settings_registry` 明示的灰度策略，非架构缺陷，已从地基层移出）；
- 生产侧写入来源只有 `agent_inferred` 一条活路，门控里 5 类来源中 4 类不可达（v1.1 订正：属主动 fail-closed 安全预留，非疏漏；"用户明说"有 `confirm_phrase_in_session` 等效补偿）；
- 情景/程序记忆是"实时 SQL 视图"而非落库资产，且**自动注入侧**被 `session_id` 钉死（v1.1 订正：global 记忆与 `memory_search` 仍可跨会话，非"完全不召回"）；
- 三期提炼并落库的 `procedure` 条目**不进自动注入**（注入走一期实时派生）——写入与读取两套数据源不统一（v1.1 订正：`memory_search` 可按需检索落库条目，非"只写不读孤岛"）；
- 所谓"向量语义召回"实为字符 n-gram 哈希，不具备语义能力（该项经会审确认成立）。
- **v1.1 新增的最实质缺口**：全链路没有任何自动抽取摄取管道（MEM-05），记忆覆盖完全取决于模型是否主动调工具 + 用户是否确认。

一句话：**骨架完整、血肉偏秀；机制全写了，但连起来跑的那条主线只有 semantic(fact) + profile(preference) 真正在转；而决定"有没有记忆"的自动摄取管道完全缺失。**

严重度分布（v1.1 会审订正后）：P0 结构性断链/失效 4 项（MEM-01/02/03/05）、P1 明显不完美 19 项、P2 次要优化 22 项，合计 45 项。其中 MEM-39~MEM-45 为 10 轮会审新增的漏报风险。MEM-04 由 P0 下调为 P1，MEM-35 由"必须做"移入"后续做"（严重度仍为 P1）。

### 问题编号索引（全量 45 条，编号 = 正文出现顺序）

| 编号 | 严重度 | 问题 | 章节 |
|---|---|---|---|
| MEM-01 | P0 | 双轨并存：三期落库的 procedure 不进自动注入 | 三 |
| MEM-02 | P0 | 情景/程序被 session_id 钉死，自动注入侧跨会话不召回 | 三 |
| MEM-03 | P0 | 生产侧来源单一，门控多数分支不可达 | 三 |
| MEM-04 | P1 | 默认全线关闭，能力存在但不在线（v1.1 由 P0 下调，灰度策略） | 三 |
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
| MEM-15 | P2 | 双时态字段缺事实有效期业务语义 | 五 |
| MEM-16 | P1 | 画像=偏好条目集合，覆盖不了画像四要素 | 六 |
| MEM-17 | P1 | 只收 global 偏好，项目级偏好不进画像 | 六 |
| MEM-18 | P2 | 画像稳定存量与 importance 衰减互相打架 | 六 |
| MEM-19 | P2 | 无画像新鲜度/完整度治理、无缺失提示 | 六 |
| MEM-20 | P1 | 程序签名严格相等，召回面极窄 | 七 |
| MEM-21 | P1 | 无成功率驱动的程序演进闭环 | 七 |
| MEM-22 | P2 | 程序模板只渲染工具名+最多 3 个白名单参数 | 七 |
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
| MEM-33 | P1 | usage 信号被"注入即计用"污染（仅二期块） | 九 |
| MEM-34 | P2 | 情景/程序每轮实时查表且无缓存 | 九 |
| MEM-35 | P1 | 存储位置与形态选型合理但非最优（v1.1 移出地基层） | 十 |
| MEM-36 | P1 | 使用时机与注入方法可用但不完美（v1.1 上调优先做） | 十 |
| MEM-37 | P2 | _SOURCE_AUTHORITY 与 models 注释口径不一致 | 十一 |
| MEM-38 | P2 | tool_observed_ttl_days 属当前不可达的预留配置 | 十一 |
| MEM-39 | P1 | injected_ids 混用两个 id 空间，precision@k 口径失真 | 十二 |
| MEM-40 | P1 | 反馈回填在纯程序/情景注入下永远失败 | 十二 |
| MEM-41 | P1 | 整次注入结论放大到每条条目，precision 虚高 | 十二 |
| MEM-42 | P2 | 注入与观测跨两个独立事务，撞锁静默丢弃 | 十二 |
| MEM-43 | P1 | 签名归一抹掉金额/数量参数，制造误召回 | 十二 |
| MEM-44 | P1 | 打通 user_stated 会绕过危险内容门控（整改引入风险） | 十二 |
| MEM-45 | P2 | 前端写操作不传 task_id，观测回填恒空 | 十二 |

---

## 二、做得好的部分（公允记录，一句带过）

- 写入门控来源分级、危险内容（路径/凭据/破坏性操作）拦截、候选制（不直写 active）、修正候选 `revises` 链：设计严谨，`write_gate.py:77-101/120-157`。
- 存储层双时态、软删（rejected）+ `memory_audit` 审计链、`supersede/archive/revive/restore` 统一写口：治理最小集扎实，`store.py`。
- 冲突续期按来源权威阶梯（`store.py:61-72/182-200`）、FTS 六触发器自动同步（`db_initializer.py:713-761`）、本地时区口径统一：这三项经 10 轮会审核查无隐患，排除。
- 巩固五步（去重/冲突/提炼/衰减/归档）+ 增量衰减锚点防复利：思路正确，`consolidate.py:237-268`。
- 注入零退化（开关关/异常一律返回空、单块失败不拖垮）、命中回写：工程健壮性到位，`inject.py`。

---

## 三、跨类结构性缺陷（P0，最该先修；v1.1 订正：MEM-04 已降 P1 并移出本章地基层）

### MEM-01 [P0] 双轨并存：三期落库的 procedure 不进自动注入（写入≠读取）
- 现象：注入程序记忆时走**一期实时派生**——`find_similar_tasks` + `load_steps_by_task`（`inject.py:113-134`），**从不读 `memory_items` 里 kind=procedure 的条目**。
- 而三期 `_distill_procedures` 却把同类成功任务提炼成 procedure 候选落库（`consolidate.py:160-203`，带 `success_count/steps/signature`）。
- 影响：三期提炼的程序模板不参与**自动注入**；`procedure` 条目的 `success_count`、`structured.steps`、衰减归档、反馈纠错全部无法作用于自动注入。这是典型的写入路径与自动读取路径不一致，违反单一真源/DRY。
- 情景同理：`memory_items` 的 episode 条目只被 `_distill_episodes` 消费升 fact（`consolidate.py:110-133`），本身不进自动注入；注入的情景走一期派生。
- **v1.1 会审订正**：原"只写不读的孤岛"表述夸大。`memory_search`（`memory.py:301-349`）不限制 kind，可按任意 query 检索落库 procedure/episode 条目，`memory_read` 可按 id 读取，故落库条目并非无人消费，只是不进**自动注入**。仍成立的是：注入日志 `sources`/`injected_ids` 永远不会出现落库 procedure 的 id，整改验收须以此为判据。

### MEM-02 [P0] 情景/程序记忆被 session_id 钉死，自动注入侧跨会话不召回
- 证据：情景四场景全部 `WHERE session_id=?`（`episodic.py:78/101/122/151`）；程序 `find_similar_tasks(..., session_id=session_id, ...)`（`inject.py:115`）；语义 `recall_facts(..., scope_ref=session_id)` 只召回会话+全局（`inject.py:156`）。
- 影响：情景/程序两类在**自动注入侧**被会话硬过滤，换会话后同类任务的历史步骤与教训不再自动带入。"长期"名不副实，本质是"会话内历史视图"。评测里 `resume_success_rate`（`eval.py:43`）想测的跨会话续做，恰恰没有自动记忆支撑。
- **v1.1 会审订正**：原"跨会话完全不召回"表述夸大——`base_filter`（`store.py:90-97`）在限定 scope_ref 时保留 global 常驻条目，`profile.py:29` 画像固定 global，`memory_search` 允许模型按任意 scope/scope_ref 主动检索；且 `find_similar_tasks` 的 `session_id` 本就是可选参数（`procedural.py:65-84`），是注入调用方传值而非机制写死。会话锚定亦含防串话的安全意图（`inject.py:152-153`、`runtime_view.py:16-26`）。整改应为"显式授权 + 同会话加权"，不可简单解除。

### MEM-03 [P0] 生产侧来源单一，门控多数分支实际不可达
- 证据：工具写入来源固定 `agent_inferred`（`memory.py:422`，接口已去掉 source_type 入参）；`write_gate.py:29-31` 自陈："生产侧暂无 user_stated/user_implicit/tool_observed/doc_imported 摄取入口，这些分支与 write_gate.min_hits、tool_observed.ttl_days 当前不可达"。
- 影响：所有记忆一律 `candidate/0.5`，须人工确认才 `active`。第9章赖以提升体验的三大机制**实际不运行**：
  - "用户明说即生效"（`user_stated`→active/1.0）；
  - "隐含偏好频次提升"（`user_implicit` + `min_hits=3`）；
  - "工具观测短 TTL"（`tool_observed` + 7 天）。
  门控写了 5 类来源，只有 1 类活。
- **v1.1 会审订正**：上述分支不可达属实，但属主动 fail-closed 安全设计（`write_gate.py:29-31` 明示"严禁开放模型自证来源"），非实现疏漏；"用户明说即生效"已有等效补偿——用户显式回复「记住」经 `confirm_phrase_in_session`（`write_gate.py:430-444`）→ `confirm_items` → active/1.0。真正未被补偿的是 `user_implicit + min_hits`（`write_gate.py:144-148` 已实现但无入口打标）与"用户说'记住我的邮箱 X'不即时落库"。整改须同步堵住 MEM-44 的凭据绕过风险。

### MEM-04 [P1] 默认全线关闭，能力"存在但不在线"（v1.1 由 P0 下调）
- 证据：`memory.enabled` / `semantic.enabled` / `profile.enabled` / `consolidate.enabled` / `enhance.vector` / `enhance.graph` 默认全 `False`（`config_keys.py:15/28/29/33/39/40`），与设置注册表默认值逐项一致（`settings_registry.py:628/647/649/669/677/679`）。
- 影响：开箱即零记忆、零巩固、零衰减、零评测。设计再全，默认体验是"没有记忆"；管理员须显式开启后主链路才会注入。
- **v1.1 会审订正**：`settings_registry.py:628-630/669` 明文标注"默认关闭，实测通过后再开"，属灰度/fail-safe 产品策略，不违反任何架构规范，故由 P0 下调为 P1、移出"必须做"地基层。前端管理页（`MemoryAdminPage.tsx`）可查看状态并作人工兜底，故"完全不可用"亦属高估。

### MEM-05 [P0] 缺"对话/任务结束自动抽取记忆"的摄取管道（生产时机最薄弱）
- 现象：唯一真正的内容抽取入口是模型在任务进行中主动调 `memory_write`（`memory.py:398`）；覆盖稀疏、召回率不可控。
- 任务收尾虽有异步巩固 `schedule_after_task`（`agent_runner.py:852` → `consolidate.py:347`），但默认关（`config_keys.py:33`）；且其"提炼"输入是 `memory_items` 里 `kind='episode' AND status='active'`（`consolidate.py:112-113`），而**系统没有自动写入 episode 条目的路径**（episode 仅能由 `memory_write` 手工写入或作为 `episodic.py` 实时派生视图，不落库），故 `_distill_episodes` 近乎空转；`_distill_procedures` 的产物又不进自动注入（见 MEM-01）。
- 影响：**"模型记得才记、忘了就没了"**。缺的不是门控而是摄取管道——业界在任务终态/每轮结束用 LLM 自动抽取"值得记的事实/偏好/事件"再入库，本系统完全缺失；用户说"记住我的邮箱是 X"也不会即时落库（`user_stated` 分支不可达，见 MEM-03）。这是全链路最不合理、最该补的时机缺口。
- **v1.1 会审订正**：原括注"episode 只是实时派生视图、不落库"为事实错误——`memory.py:96` `_VALID_KINDS` 含 `episode`，工具可落库并经用户确认生效；准确表述是"episode 无**自动**落库路径"（全仓确认无第二条自动写入路径）。本条是 10 轮会审中唯一"反方辩护失败"的真 P0 缺口，但与 MEM-03 同根因，整改应合并。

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
- **v1.1 会审订正**：每场景一条是公平性整改（`episodic.py:6` 编辑历史明示），属有意取舍而非疏漏；保留 P2 作为信息量上限记录。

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
- **v1.1 会审订正**：`recorded_at` 仅用于检索打分 `_score`（`retrieve.py:174-193`）；衰减锚点 `_decay_anchor`（`consolidate.py:214-234`）、归档（`consolidate.py:275-278`）、TTL 子句（`retrieve.py:55-59`）、候选超时（`write_gate.py:353-356`）均使用 `last_used_at`，故影响面限于排序，原表述偏重。

### MEM-15 [P2] 双时态字段缺事实有效期业务语义
- 工具写入不设 `valid_from/valid_to`（`memory.py:398` 起无这两个入参，默认 None），缺少"事实有效期"业务语义（如"该结论 2026 年前有效"）。该字段当前仅用于治理与工具 TTL：`supersede_item` 时置 `valid_to` 终结旧条目、`tool_observed` 短 TTL 由 `apply_gate` 置 `valid_to`，`base_filter` 据此兜底过滤（`store.py:84-85`）。事实型时序管理实际未启用。
- **v1.1 会审订正**：索引表原概括"双时态字段是空壳"与本条正文"字段用于治理与 TTL 过滤"自相矛盾，已统一为本标题；准确表述是"字段非空壳，但缺业务有效期写入通道"。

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

> 本章的两条根因性问题已在 MEM-01（三期 procedure 不进自动注入）与 MEM-02（自动注入侧跨会话不召回）定义，此处不再单列编号，仅补充程序专项自身问题。

### MEM-20 [P1] 签名"严格相等"，召回面极窄
- `find_similar_tasks` 归一后严格 `sig == signature`（`procedural.py:100`）。用户换个说法（"整理这份报告" vs "帮我把这个报告整理一下"）签名不同即不召回。缺语义相似度。

### MEM-21 [P1] 无成功率驱动的程序演进闭环
- 一期派生无 success_count；三期落库虽有 `success_count`（`consolidate.py:199`），但该条目不被注入（MEM-01），"按成功率演化程序记忆"的回路断裂。失败任务被整体排除（`consolidate.py:171-172`），步骤不带"易错点/教训"。

### MEM-22 [P2] 模板只是"工具名+参数"流水账
- `extract_tool_steps` 只渲染工具名与 7 键白名单参数（`procedural.py:40,112-142`，每条最多取 3 个参数，`_MAX_PARAM_ITEMS=3`），无决策分支/前置条件/异常处理，复用价值有限。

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
- **v1.1 会审订正**：`_EDGE_PAIR_CAP=2000` 是有意的防边爆炸上限，非逻辑错误；默认关且仅首组 subject 数 ≥65 时才触发，保留 P2 记录。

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

### MEM-33 [P1] usage 信号被"注入即计用"污染（仅二期块）
- `touch_usage` 对注入消息中的 `injected_ids` 一律 `use_count + 1`（`inject.py:178-182` → `store.py:484-493`），不区分模型是否采纳；但只有能匹配 `memory_items.id` 的条目（语义/画像块的 `mem_xxx`）实际 +1，程序/情景块的来源是 `task_id`（`procedural.py:169`/`episodic.py:227`），UPDATE 匹配 0 行。故污染面仅覆盖二期块；只有人工 `feedback.accepted` 才真正区分采纳（`feedback.py:43-73`）。usage 权重仅 0.10，影响被稀释。

### MEM-34 [P2] 情景/程序每轮实时查 chat 表并逐任务读步骤，注入延迟随历史增长
- `_collect` 每轮现查 `recall_episodes` + `find_similar_tasks` 并逐任务 `load_steps_by_task`（`inject.py:109-149`），有 `retrieval_ms` 观测（`inject.py:201`）但无缓存。

---

## 十、全链路工程三问专项（存储形态 / 生产时机 / 使用与注入）

> 前四~九章按"记忆类型"与"治理环节"拆解；本章换一个正交视角，就整条链路的三个工程问题做整体定性。生产时机一条已在 MEM-05 定义，本章不单列新编号，仅在下文以一小节做归纳与交叉引用。

### MEM-35 [P1] 存储位置与形态：选型合理，但不算最优（v1.1 移出地基层）
- 位置：记忆与 `chat_tasks/chat_task_steps` 同库同文件，全部读写走 `db.atxn("chat")`（`memory.py:450`、`consolidate.py:322`）。
- 形态：单宽表 `memory_items`（双时态 + `structured` JSON 列，`db_initializer.py:656-678`）+ 双 FTS5 external-content 表 `memory_fts_tri/uni`（`content='memory_items', content_rowid='rowid'`，`db_initializer.py:722-729`）与六触发器（`db_initializer.py:731-761`）+ 独立 `memory_audit`、`memory_injection_log`（`:684-706`）；可选 `memory_embeddings`（256 维 BLOB）、`memory_edges`（`enhance.py:36-57`，开关开启才建）。
- 定性：**关系库 + FTS 的轻量选型方向正确**（零外部依赖、事务/软删/审计齐全），但有四处不最优：
  1. **同库写竞争**：记忆写入、巩固、以及**每轮注入命中的 `touch_usage` 回写**（`inject.py:178-182`）都往 chat 主库 UPDATE。SQLite 单写者，记忆写放大与主链路抢写锁；记忆宜独立库/独立连接，至少与任务主库分离。（v1.1 订正：全库统一 WAL + `busy_timeout=500ms` + 连接/提交期指数退避 + 专用 DB 线程池 `database.py:346/347/451-485` 已大幅缓解，且 `timers.db`/`monitoring.db` 已有独立库先例，属低风险本地化性能优化，非"推倒重来"级地基缺陷。）
  2. **粒度太粗**：一条记忆即一段 `content` 全文（`memory_items.content`），不做"事实原子化"拆分，去冗余与冲突消解精度受限（另见 MEM-12/MEM-13）。
  3. **实体只有单列文本 `subject`**（`db_initializer.py:661`），非"实体-关系-值"结构，`memory_edges` 只能靠共现凑边（`enhance.py:176-217`）。
  4. **无归档分区**：`archived` 仍留主表，巩固按 `status='active'` 全表扫（`consolidate.py:245-247`），量级上升后 O(N)（另见 MEM-25/MEM-30）；业务有效期未启用（见 MEM-15）。
- **v1.1 会审订正**：原"双 FTS5 contentless 表"为术语误用，实为 external-content 表；条目标题"选型合理但不算最优"与"必须做地基层"自相矛盾，已移入"后续做·性能优化"。第 2/3/4 点属轻量模型的设计取舍，强推三元组/分区会违反 KISS-DIRECT/YAGNI，应结合 MEM-12 的 subject 必填方案一并评估。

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
> 三问合看：**存储"合理非最优"（MEM-35）、生产时机"最不合理"（MEM-05）、使用注入"可用不完美"（MEM-36）**。抓手优先级（v1.1 会审订正）：先补生产摄取管道（MEM-05，决定"有没有记忆"，必须做）；再调注入时机与位置（MEM-36，决定"记忆用不用得上"，优先做）；存储锁竞争与事实粒度（MEM-35，决定"记忆扛不扛量"）经核查已有 WAL/退避缓解，移入后续做·性能优化，不作为本轮抓手。

---

## 十一、命名/一致性小瑕疵

### MEM-37 [P2] `_SOURCE_AUTHORITY` 与 `MemoryItem.source_type` 注释口径不一致
- `_SOURCE_AUTHORITY` 含 `user_implicit`（`store.py:61-67`），但 `MemoryItem.source_type` 注释只列 4 种（`models.py`），文档口径不一致。

### MEM-38 [P2] `tool_observed_ttl_days()` 属当前不可达的预留配置
- 配置读取存在（`config_keys.py:131-134`），但 `tool_observed` 来源不可达（见 MEM-03），属当前不可达的预留配置。
- **v1.1 会审订正**：`write_gate.py:29-31` 编辑历史明示该项为"受信摄取预留，非死代码"，且已在设置注册表登记并配 notice（`settings_registry.py:655-656`）；准确表述是"当前不可达的预留配置"，非意外死代码。MEM-03 打通来源后即可启用。

---

## 十二、10 轮三堂会审补充发现（MEM-39~MEM-45）

> 本章为 v1.1 新增。以下 7 条为 10 轮三堂会审（证据复核 / 文档一致性 / 合理与关联 / 风险边界 / 整改可行性 / 10 大规范 / 前后端对照 / 反方辩护 / 终审仲裁）中发现的、原 38 条未覆盖的真实风险，均已逐行落实代码真伪。编号接续 MEM-38，严重度并入第一章统计。

### MEM-39 [P1] injected_ids 混用两个 id 空间，precision@k 口径失真
- 现象：程序块 `source_refs.append(match.task_id)`（`procedural.py:169`）、情景块 `source_refs.append(e.task_id)`（`episodic.py:227`）写入的是 **chat_tasks.task_id**；语义/画像块 `refs = [it.id for it in items]`（`render.py:19`）写入的是 **memory_items.id**（`mem_xxx`）。`inject.py:92-93` 把两个 id 空间无区分合并进 `injected_ids`，`feedback.log_injection`（`feedback.py:33-40`）原样落表。
- 影响：`eval.precision_at_k`（`eval.py:88-105`）把日志中每个 id 一律当"注入记忆条目"计数。默认 semantic/profile 关闭时日志里全是 task_id，precision 的分母变成任务数而非记忆条目数，指标语义失真。
- 整改：`injected_ids` 只保留 memory 条目 id，task_id 另立 `source_task_ids` 字段；`eval` 只按 memory id 统计。

### MEM-40 [P1] 反馈回填在纯程序/情景注入下永远失败
- 现象：`feedback.py:96-101` 的 `UPDATE ... WHERE task_id=? AND EXISTS (SELECT 1 FROM json_each(injected_ids) WHERE value=?)` 中，`value` 是前端提交的 memory id；纯程序/情景注入的 `injected_ids` 只有 task_id，`EXISTS` 恒为假。
- 影响：`memory_injection_log.accepted` 永不回填；`eval.py:90` 的 `WHERE accepted IS NOT NULL` 把这类日志全部排除，评测数据被系统性丢弃。
- 整改：与 MEM-39 同源，统一 id 语义后回填即可生效。

### MEM-41 [P1] 整次注入结论放大到每条条目，precision 虚高
- 现象：`feedback.py:99` 按 `task_id` 整行更新 `accepted`（整次注入一个结论）；`eval.py:102-103` 在 `accepted==1` 时把该日志前 k 条全部计入分子。
- 影响：用户采纳 1 条 → k 条全部记为已采纳，k=5 时最高放大 5 倍。
- 整改：反馈下沉到条目级（`item_ids` 逐条标注），`precision_at_k` 按条目 accepted 统计。

### MEM-42 [P2] 注入与观测跨两个独立事务，撞锁静默丢弃
- 现象：`inject.py:195` 的 `db.atxn("chat", _collect, ...)` 与 `inject.py:206` 的 `db.atxn("chat", feedback.log_injection, ...)` 是两个事务；`database.py:451` 的 `atxn` 默认 `retry_locked=0`，body 执行期撞锁不重试（`database.py:463-471`），调用方 `inject.py:197-199/207-208` 捕获异常零退化。
- 影响：写竞争下可出现"touch_usage 已 +1 但观测日志缺失"或注入消息整轮丢失，且无告警可对齐。
- 整改：合并为单事务或显式开启 `retry_locked`，并对丢弃量加计数观测。

### MEM-43 [P1] 签名归一抹掉金额/数量参数，制造误召回
- 现象：`procedural.py:35` `_DIGITS_RE = re.compile(r"(?<!\w)\d+(?!\w)")`，`:60` 用它删除数字；Python Unicode 下中文属 `\w`，故"转账1000元"数字前后是中文→保留，"转账 1000 元"前后是空格→被抹掉成"转账元"。
- 影响："转账 1000 元"与"转账 2000 元"归一为同一签名→误召回错误模板；无空格写法则签名不同→漏召回。另 `_PATH_RE`（`procedural.py:31`）要求两段以上相对路径，"summary.md"不删而"reports/summary.md"删，同类任务写法差异导致漏召回。
- 整改：数字归一改为"保留数值但归一单位/量纲"或按 token 类型分派，不整段剥离；路径识别规则统一。

### MEM-44 [P1] 打通 user_stated 会绕过危险内容门控（整改引入风险）
- 现象：`write_gate.py:88` 的 `_looks_dangerous` 仅对 `doc_imported`/`agent_inferred` 生效；`user_stated → active/1.0`、`tool_observed → active/0.8`（`write_gate.py:90-95`）直通，不过滤凭据/路径/破坏性操作。
- 影响：MEM-03 整改建议把用户明说打标为 `user_stated`，一旦落地，用户说"我的密码是 XXX"将直接 active 且不过滤，凭据词表（`write_gate.py:58`）形同虚设。
- 整改：危险内容拦截扩到全部来源（至少对 `doc_imported`/`user_stated`/`tool_observed` 一律执行），这是 MEM-03 的前置约束。

### MEM-45 [P2] 前端写操作不传 task_id，观测回填恒空
- 现象：前端 `MemoryAdminPage.tsx` 的 confirm/reject/feedback/delete/restore 调用均不传可选 `task_id`，而后端 `memory_routes.py:28/34/123/136` 声明该参数"用于审计与观测回填"。
- 影响：管理页路径上 `task_id` 恒为 None，审计链与 `memory_injection_log.accepted` 回填缺失（`feedback.py:96-101`）。
- 整改：前端在各操作上下文补传 task_id；符合"前端薄后端厚"，不改后端契约。

---

## 十三、整改建议（按「必须做 / 可选做」归类，可选做再分优先/后续）

> 分类判据（v1.1 会审订正后以「是否必须现在修」为行动口径，替代 P0/P1/P2「严重程度」排序）：
> - **必须做**：系统性 / 架构性 / 功能性缺陷。代码虽有实现，但架构或功能缺陷使记忆的「数据产生链路 / 数据消费链路 / 数据模型 / 资产形态 / 存储结构」从根上不成立，会形成遗传问题——越晚改，迁移与重建成本越高；后续扩展升级若求完美，必然被迫改动系统架构。此类不现在修，后续任何扩展都建立在错误地基上。
> - **可选做**：在正确地基之上做打磨、增强、参数调优、治理补全、场景扩充、在线闭环。改与不改都不动系统架构，可随资源与需求排期。
> 说明：本章已用「必须做 / 可选做」两分类替代原 P0/P1/P2 行动口径。必须做段各条统一标 `[必须做]`；可选做段再细分为「优先做（这次做）」与「后续做」——优先做各条标 `[这次做]`，后续做各条沿用原 `[P1/P2]` 仅为历史「严重度」参考、行动上均归后续。正文三~十二章仍以 `[P0/P1/P2]` 表示严重度。
> **v1.1 会审调整**：MEM-04（默认关属灰度策略）由 P0 下调为 P1 并移出地基层；MEM-35（选型合理非最优、写竞争已有 WAL/退避缓解）由地基层移入"后续做·性能优化"；新增 MEM-39~MEM-45 共 7 条漏报风险，按性质分别并入"优先做"（MEM-39/40/41/43/44）与"后续做"（MEM-42/45）。

### 必须做段（地基层：不做则后续扩展推倒重来）

> 编号：MEM-01、02、03、05、06、10、12
> 分布：MEM-01/02/03/05 为数据产生与消费的双轨断链、自动注入侧跨会话召回失效、来源体系空转、无自动摄取；MEM-06 为情景非沉淀资产；MEM-10 为语义召回词法硬门槛；MEM-12 为 subject 未升为一等公民。以上均为「结构 / 架构 / 功能根基」层，修不好则后续扩展须重构骨架或从零无数据。MEM-04、MEM-35 经会审移出本段（见本节说明）。

#### MEM-01 [必须做] 打通 procedure/episode 双轨断链
- 目标：自动注入的写入与读取单一真源，消除"只写不注入"的不一致；不得误伤 `memory_search` 对落库条目的按需检索。
- 定案：选**方案 A**（禁止两套并存），废弃方案 B。
  - 方案 A：注入侧 `inject._collect` 的程序/情景块改为优先读 `memory_items`（kind=procedure/episode、status=active 经 `store.base_filter`），按 `success_count/steps` 渲染，一期派生（`find_similar_tasks`+`load_steps_by_task`、`recall_episodes`）降级为兜底。
  - 选型依据：语义/画像两类已走 `memory_items` 单一真源，仅 procedure/episode 走 `chat_tasks` 实时派生，选 A 后四类统一到门控/审计/软删/衰减/隔离一套口径。方案 B 废弃落库会使三期提炼的 `success_count`、`structured.steps`、衰减归档、反馈纠错全部作废；且 `memory_search`（`retrieve.search` 只查 `memory_items`，`retrieve.py:215`）彻底失去 procedure/episode 按需检索，`chat_tasks` 清理或超回看窗后记忆永久丢失。A 还保留「active 条目缺失→一期派生兜底」的零退化路径。
- 方案 A 的问题修正（原前置条件"须先定义 procedure 候选如何自动转 active"）：
  - 问题：`_distill_procedures`/`_distill_episodes` 现以 `source_type=agent_inferred` 落 `candidate/0.5`（`consolidate.py:128,196-197`），而 `base_filter` 只认 `status=active`，候选永远进不了注入。
  - 修正：不放宽 `base_filter` 去读 candidate（会绕过候选门控污染注入）。巩固产物是基于"真实成功任务≥3次"的系统派生结论，应按可信来源（`tool_observed`，active/0.8 短 TTL）语义落 active；此即 MEM-03 来源体系落地的一部分，须与 MEM-03 同步实施，A 的生效依赖该来源晋升打通。
- 验收：
  - 开启 consolidate 且 procedure/episode 派生条目以 active 落库后，注入日志 `sources`/`injected_ids` 出现其 memory_id。
  - active 条目缺失时回落一期派生，注入不报错、不丢现有能力（零退化）。
- **v1.1 会审订正**：原验收"存在 procedure 条目时注入日志能出现其 id"在默认配置下不可达（candidate + consolidate 默认关），已重写。
- **v1.2 定案**：基于系统全局一致性、逻辑单一真源、扩展落点、可靠性四维度对比定为方案 A 并删除互斥的 B 方案；针对 A 的候选→active 前置条件给出修正（巩固产物按可信来源落 active、归属 MEM-03），不放宽 base_filter。

#### MEM-02 [必须做] 解除 session_id 钉死，支持跨会话召回
- 目标：与"长期记忆"定位对齐。
- 整改：`episodic._recall_*` 与 `procedural.find_similar_tasks` 的 `session_id` 改为可选收敛——同会话优先、缺省允许按签名/scope 跨会话召回（同会话加权重而非硬过滤）；语义 `recall_facts` 的 `scope_ref` 同理放开到 project/global。
- 验收：新会话下相同签名任务能召回上一会话的程序模板与失败教训。

#### MEM-03 [必须做] 补真实摄取入口，激活门控分支
- 目标：让门控 5 类来源里除 agent_inferred 外至少有 user_stated/user_implicit 可达。
- 整改：新增摄取通道（见 MEM-05 的 LLM 抽取）按来源打标：用户明说→`user_stated`（`classify` 已定义 active/1.0），隐含偏好→`user_implicit`（candidate/0.7，`write_gate.py:92-93` 与 `min_hits` 提升已实现）；严禁开放模型自证来源绕过候选门控。
- 验收：用户明确陈述类信息可落 active；隐含偏好累计达 `write_gate.min_hits` 自动提升。

#### MEM-05 [必须做] 补"任务终态/每轮结束"自动抽取摄取管道
- 目标：解决"模型记得才记"的根本缺口，让"有没有记忆"不取决于模型是否主动调 `memory_write`。
- 整改：抽取逻辑下沉为 memory 包内独立函数（如 `ingest.extract_from_task`），由 `agent_runner.py:852` 收尾点调用**单一入口**——编排层不内联 LLM 抽取与门控细节（遵循 `write_gate.py:16-17` 已确立的 SLAP 先例）；从对话/任务步骤提炼候选事实/偏好/事件，经 `write_gate.propose_candidate` 唯一入口入库（来源按 MEM-03 打标，并先满足 MEM-44 危险内容全来源拦截）；同时为 episode 落库建立路径，使 `_distill_episodes`（`consolidate.py:110-133`）有真实输入。
- 验收：完成一个正常任务后，无需模型显式 `memory_write`，`memory_items` 也能新增经门控的候选条目。
- **v1.1 会审订正**：原方案在 `agent_runner.py:852` 旁内联 LLM 抽取 + 门控落库违反 SLAP；已改为"下沉领域逻辑、编排层只调单一入口"。

#### MEM-06 [必须做] 情景从"实时 SQL 视图"升级为可沉淀资产
- 整改：任务收尾把关键情景（成功/失败教训）落 `memory_items`（kind=episode），由 MEM-05 的 episode 落库路径承接；注入侧统一改读 `memory_items`（与 MEM-01 方案 A 合并）。
- **v1.4 口径统一**：`memory_items` 沉淀条目为**唯一真源**；`episodic.py` 实时派生仅在沉淀为空时作**降级兜底**（与 MEM-01 定案的"零退化兜底"一致），不再是并列第二数据源——兜底与真源是主/备关系，非双轨并存。v1.0 原文"不保留 `episodic.py` 实时视图作为第二数据源"即指此主备收口，v1.2 定案的兜底 clause 是同一含义的落地，两者不矛盾。整改落地后兜底路径已按 `session_id` 收敛（见 MEM-02）。
- 验收：`chat_tasks` 清理后，已落库情景仍能由注入侧召回且注入日志出现其 memory_id。
- **v1.1 会审订正**：原文"`episodic.py` 保留为视图兜底"与 MEM-01"禁止两套并存"直接冲突，且违反"禁止 backward 兼容"与 DRY，已删除该表述；本条依赖 MEM-01 方案 A，须同步实施。

#### MEM-10 [必须做] 语义检索去掉"必须关键词命中"的硬门槛
- 整改：`semantic.recall_facts`（`semantic.py:24-26`）无 keyword 时改为按 scope/importance 兜底召回（有界），或接入向量（配合 MEM-11）；注入侧 `inject.py:154` 不再强依赖 signature。
- 验收：与任务动作无关但相关的事实（项目技术栈等）可在合适范围被召回。

#### MEM-12 [必须做] subject 提升为一等公民
- 整改：写入时自动生成/要求 subject（实体+属性），工具 `memory.py:420` 不再默认 None（须同步改 `agent_schema` 工具契约）；让 `consolidate._conflict`（`consolidate.py:88-91`）、同 subject 扩召回（`retrieve.py:113-138`）、两跳真正生效。
- 验收：同实体不同属性值的事实能被冲突消解、只留最权威一条。
- **v1.1 会审订正**：原文"或改用'实体-属性-值'三元组结构"违反 YAGNI/KISS-DIRECT，且与本文 MEM-35"轻量关系库 + FTS 选型正确"自相矛盾，已收回；`subject` 必填 + 现有 `structured` JSON 足以承载实体属性，不新建表。

---

### 可选做段（在正确地基上打磨增强，按需排期）

> 细分判据：本段再分「优先做（这次做）」与「后续做」两类。**优先做**＝补齐「基础数据完整性 / 可用性」的硬缺口——造成记忆类别缺失、数据字段能力断层、或已产生数据的自动消费断链，不补则记忆信息缺胳膊少腿或存而不用；**后续做**＝在完整数据之上做质量、排序、性能、治理、评测、口径等修修补补，不改变「数据有没有、能不能被自动用上」。

#### 优先做（这次做——让基础数据不残缺、能被自动消费）

> 编号：MEM-04、07、15、17、36、39、40、41、43、44。判据：MEM-04 默认全关使能力零数据（灰度策略，非地基，但须给出开启引导）；MEM-07 情景缺「成功经验」类别；MEM-15 时序事实无有效期写入通道；MEM-17 项目级偏好无自动消费通道；MEM-36 决定长任务中途能否用上记忆；MEM-39/40/41/43/44 为会审新增的观测口径失真、反馈失效、签名误召回与整改引入的门控绕过，均直接影响"数据能不能被正确用上"。其余为质量、性能、治理、评测等打磨项，列入后续。

##### MEM-07 [这次做] 情景补充"成功经验"场景
- 整改：`recall_episodes`（`episodic.py:168-182`）增"同类成功关键做法"场景（非仅失败/断点/决策/唤醒）。
- 验收：成功任务的可复用做法作为情景被召回。

##### MEM-15 [这次做] 启用双时态真实语义
- 整改：有效期由**系统侧/门控侧按规则计算**（如按来源类型与内容类型推导），不向模型工具暴露 `valid_from/valid_to` 入参——`memory.py:398-400` 刚去除 `source_type` 入参以防模型自证，再开放有效期参数会破坏封装边界（ISP）；须同步更新 `agent_schema` 工具契约描述（如涉及）。`base_filter`（`store.py:84-85`）继续承载有效期过滤。
- 验收：时序事实能按有效期自动失效/生效，且模型无法绕过门控自定有效期。

##### MEM-17 [这次做] 项目级偏好纳入可配置画像
- 整改：`load_profile` 的 `base_filter("global", "", "preference")` 拓展为"global + 当前 project"可配置多 scope，项目偏好进入常驻画像。
- 验收：项目特定偏好无需关键词命中即随画像常驻注入。

##### MEM-04 [这次做] 默认值策略与开启引导
- 整改：保留 `memory.enabled` 默认关的灰度策略；在管理页/设置页对"记忆已关闭"给出明确引导（说明开启后才会注入），`consolidate` 提供开箱可用的轻量默认或文档引导；`enhance` 维持默认关。
- 验收：管理员能一键识别"记忆未启用"并知道开启路径；开启后 semantic/profile 有实际注入记录（巩固由 MEM-24 的独立开关控制，不并入本条验收）。

##### MEM-39 [这次做] 统一 injected_ids 的 id 语义
- 整改：`injected_ids` 只保留 memory 条目 id（`mem_xxx`），task_id 另立 `source_task_ids` 字段；渲染层 `render.py`、`procedural.py`、`episodic.py` 统一输出口径；`eval.precision_at_k` 与 `feedback.log_injection` 同步适配。
- 验收：注入日志中每个 `injected_ids` 元素都能在 `memory_items` 中查到；`precision_at_5` 分母为记忆条目数而非任务数。

##### MEM-40 [这次做] 修复反馈回填
- 整改：与 MEM-39 同源，统一 id 语义后使 `feedback.py:96-101` 的 `json_each(injected_ids)` 能匹配到 memory id；无 task_id 的注入日志亦须可标注。
- 验收：对含语义/画像块的注入执行采纳/纠正后，对应 `memory_injection_log.accepted` 被回填。

##### MEM-41 [这次做] 反馈下沉到条目级
- 整改：`feedback.apply` 保持按 `item_ids` 逐条标注；`eval.precision_at_k` 按条目 accepted 统计，不再按整次注入结论放大。
- 验收：采纳 1 条时 k=5 的 precision 分子只增加 1，不再放大 5 倍。

##### MEM-43 [这次做] 修正签名归一的数字/路径处理
- 整改：`procedural.task_signature` 不再整段剥离独立数字串；改为"保留数值、归一单位/量纲"或按 token 类型分派；统一 `_PATH_RE` 识别规则，避免空格写法差异导致同任务签名不同。
- 验收："转账 1000 元"与"转账1000元"归一为同一签名，且与"转账 2000 元"签名不同；回归现有签名用例不退化。

##### MEM-44 [这次做] 危险内容门控扩到全部来源（MEM-03 前置约束）
- 整改：`write_gate._looks_dangerous`（`write_gate.py:68-74/88`）对 `doc_imported`/`agent_inferred`/`user_stated`/`tool_observed` 一律执行；确认链路 `confirm_items` 提升时亦不绕过。
- 验收：模拟用户明说"我的密码是 XXX"经 `user_stated` 写入，结果为 rejected 或脱敏壳，不出现 active 明文。

##### MEM-36 [这次做] 注入时机与位置优化
- 整改：由"仅 start 一次"改为"关键节点按需追加召回"——复用 `build_memory_context` 唯一入口（`inject.py:186`）与 `_build_injected_msgs` 唯一装配出口（`start_step.py:276/295`），不新建第二套注入编排层；记忆块并入 system prompt 固定区靠前，而非追加在历史末尾；放宽语义检索触发面（与 MEM-02/MEM-10 合并）。
- 验收：长任务中途出现的新上下文可被二次召回；记忆块不被后续消息稀释。
- **v1.1 会审订正**：本条决定"长任务中途能不能用上记忆"，按本章判据应属优先做，已由"后续做"上调；实现须严格复用现有唯一入口。

#### 后续做（在完整数据之上修修补补：质量 / 排序 / 性能 / 治理 / 评测 / 口径）

> 编号：MEM-08、09、11、13、14、16、18、19、20、21、22、23、24、25、26、27、28、29、30、31、32、33、34、35、37、38、42、45。以下条目均可在现有结构内改进 / 扩展，不改动系统架构，且不决定「数据有没有、能不能被自动用上」。MEM-35（存储优化）与 MEM-42/45（事务与前端接线）为 v1.1 新增/移入项。

##### MEM-11 [P1] 诚实命名或接入真嵌入
- 整改：要么把"向量语义召回"改名为"字符 n-gram 字面召回"；要么在 `enhance.embed_text`（`enhance.py:81-92`）接入真嵌入模型（模型不可用/缺失时降级为空或字面召回，不保留双写并行，避免 backward 兼容层）。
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
- 整改：默认值维持灰度关，由运营评估后开启（见 MEM-04，不再要求改默认值）；`_running`（`consolidate.py:45`）改为跨进程可感知的锁（DB 锁行/文件锁），避免多 worker 重入。
- 验收：多 worker 下同一时刻只跑一轮巩固。

##### MEM-28 [P1] 评测接入在线闭环
- 整改：把 `repeat_error_rate`/`precision_at_k`（`eval.py:18-105`）接看板与自动降权，形成"评测→反馈→检索"回路；减少对人工 `feedback.accepted` 的强依赖（可用注入后行为信号弱标注）。
- 验收：高频失败签名可自动触发记忆/程序降权或提示。

##### MEM-33 [P1] 修正"注入即计用"的信号污染
- 整改：`touch_usage`（`inject.py:178-182`）区分"注入"与"实际采纳"——注入只记 `last_used_at` 或轻量计数，采纳（模型引用/用户确认）才 `use_count+1`；usage 打分改用采纳信号。
- 验收：usage 分数不再随反复注入虚高，排序反映真实采纳。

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

##### MEM-38 [P2] 明确预留配置保留原因
- 整改：`tool_observed_ttl_days`（`config_keys.py:131-134`）在 MEM-03 打通 tool_observed 前标注保留原因，或随来源打通启用。
- 验收：无"读了但永不可达"的配置歧义。

##### MEM-35 [P2] 存储解耦与事实细化（v1.1 由地基层移入）
- 整改：记忆写入/回写迁出 chat 主库或改独立连接，规避 SQLite 单写者锁竞争；事实做原子化拆分；`subject` 提升为一等公民（与 MEM-12 合并，不重复实现）。
- 验收：记忆写放大不再与任务主链路抢锁（须定义锁等待/冲突计数等可测指标，不再用空泛的"不抢锁"）；冲突消解精度提升。
- 前置说明：WAL + 退避 + 专用池已缓解竞争，独立库存在 `timers.db`/`monitoring.db` 先例，属低风险本地化改造。

##### MEM-42 [P2] 合并注入与观测事务
- 整改：`inject.py:195/206` 两次 `db.atxn("chat", ...)` 合并为单事务，或对观测落表显式开启 `retry_locked`；对静默丢弃量加计数观测。
- 验收：写竞争下不再出现"usage 已 +1 但观测日志缺失"，丢弃量可观测。

##### MEM-45 [P2] 前端补传 task_id
- 整改：前端 `MemoryAdminPage.tsx` 的 confirm/reject/feedback/delete/restore 操作在各上下文补传可选 `task_id`；不改后端契约。
- 验收：管理页操作后 `memory_audit.task_id` 与 `memory_injection_log.accepted` 可回填。

---

## 十四、核查证据文件索引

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
| 记忆块渲染（v1.1 补） | `services/memory/render.py` |
| 运行时只读视图（v1.1 补） | `services/memory/runtime_view.py` |
| 前端管理页/API（v1.1 补） | `frontend/src/features/memory/`、`frontend/src/services/api/memory.api.ts` |
| 候选确认/观测回填（v1.1 补） | `write_gate.py:372-444`、`feedback.py:28-40/95-101` |
| 默认值注册表（v1.1 补） | `services/settings/settings_registry.py:625-681` |

---

分析人：opencode　**更新人**：小欧　时间：2026-12-01 10:20:16
