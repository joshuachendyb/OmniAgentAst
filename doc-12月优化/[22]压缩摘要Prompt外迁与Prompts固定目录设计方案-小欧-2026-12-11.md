# [22] 压缩摘要 Prompt 外迁与 Prompt 资产固定目录设计方案

**版本**: v1.8
**创建时间**: 2026-12-11 14:42:24
**更新时间**: 2026-12-12 08:53:41
**编写人**: 小欧

## 版本历史

| 版本 | 时间 | 作者 | 修改简介 |
|------|------|------|----------|
| v1.0 | 2026-12-11 14:42:24 | 小欧 | 初版：压缩摘要 Prompt 外迁与 prompts 固定目录统一设计 |
| v1.1 | 2026-12-11 14:56:39 | 小欧 | 新增 3.3 模板文本格式规范：头部注释区与正式主体分层、头部/中部/尾部三分、L1 段标题与 L2 子项行格式及分级校验 |
| v1.2 | 2026-12-11 15:05:08 | 小欧 | 新增 3.6 选型说明：为何用 txt 而非 YAML/JSON/Markdown、解析差异对照与五重准确性保证 |
| v1.3 | 2026-12-11 15:11:05 | 小欧 | 自动解析提前到一期：L1/L2 段数由 txt 标题行解析定义（代码常量降级兜底），3.3/3.5/3.6 校验改结构自洽口径，六/七/八/九同步 |
| v1.4 | 2026-12-11 15:17:42 | 小欧 | 全文一致性审查整改：主体边界与尾区切分规则定义、五章隔离口径纠正、六章迁移时间线理顺、八章补金样比对、九章删段口径与自动解析对齐、数量词维护点与三套"级"术语区分 |
| v1.5 | 2026-12-11 15:45:00 | 小欧 | 评审问题整改：P1 增量规则句留 system 模板主体、user 尾句独立，消除角色二义并补角色断言；P2 段史纠正为六段→七段；P3 目录更名 promptassets/ 避与代码包 app/services/prompts/ 同名；P4 明确新建 tuning.subagent 节点并统一点路径读取；P5 段清单/正则/校验整体原子刷新；P6 L2 归属改按结构判定；P7 补 SPA 路径的 get_frozen_dir 依据 |
| v1.6 | 2026-12-11 15:58:00 | 小欧 | 目录命名去下划线统一为 promptassets（原下划线形式弃用）；全文路径与解析点同步为 get_promptassets_dir |
| v1.7 | 2026-12-11 18:55:00 | 小欧 | 三堂会审整改：L2 语义定音（可整体缺省、至多归属唯一 L1 段）并与 3.3/3.5 表述统一；3.4 接口名更正为 get_summary_spec |
| v1.8 | 2026-12-12 08:53:41 | 小欧 | 联合审查整改：配置键名订正为 `*_template_filename`/`baseline_filename`（与实现一致，不走双键兼容）；迁移步骤同步最终态——根目录回退已删、只认 promptassets/；校验清单中头部指令区非空、增量规则句非空降格为维护提醒（实现无此二分支）；三处路径行号刷新（config.py 300/284/275） |

---

## 一、背景与目标

压缩摘要（compaction summary）是长上下文任务的续命环节，其提示词质量直接决定摘要的完整性与后续任务的连续性。当前摘要 Prompt 全部写死在代码常量中，存在三个问题：

1. **改文案必须改代码**：调整摘要段名、段落说明、增量重写规则，必须改 Python 源码并重启服务，修改门槛高、反馈慢；
2. **双源同步风险**：模板段名在 `summary_prompt.py` 与 `summary.py` 的 `_SUMMARY_SECTIONS` 中各存一份，手工同步，漂移时摘要解析静默失效；且模板结构历史上已变更多次（见 `summary_prompt.py` 头部编辑历史：2026-08-17 定为六段固定结构 → 2026-10-26 段名对齐、删 Next Steps、增 Summary → 2026-11-01 增 Important Context 定为七段），段数本身是高频变更项，任何"恰好 N 段"的硬校验都会在下次增减时失效；
3. **同类文本散落**：子智能体边界文件 `SubagentTools.md` 已在代码外（仓库根目录），但与摘要模板分属两套定位机制，没有统一的外部文本目录与解析口径。

本方案目标：将摘要 Prompt 与子智能体边界文件统一收容到代码库根下的固定目录 `promptassets/`，代码只负责解析、校验与兜底，文案在代码外可直接编辑、免重启生效；文件名可由配置切换，目录名固定。

## 二、现状盘点

### 2.1 摘要 Prompt 现有三级结构（全部写死）

承载文件：`backend/app/services/agent/compaction/summary_prompt.py` 的 `SUMMARY_TEMPLATE` 常量（含末行增量重写规则句，随 system 消息发送）；独立的 user 尾句在 `summary.py` 的 `_SUMMARY_TAIL_USER`。

| 级 | 内容 | 说明 |
|----|------|------|
| 一级·头部指令 | 角色句（专业汇总分析助手）+ 铁规句（严格按七段格式输出） | 中文，模板第 1-3 行 |
| 二级·七段字段描述 | Previous Task Goal / Task Plan and Decisions / Important Details / Progress[Completed/InProgress/Blocked] / Summary / Important Context / Relevant Files，每段带英文填写说明 | 模板第 5-14 行；段名在 `summary.py._SUMMARY_SECTIONS` 另有同步副本 |
| 三级·尾部指令 | 增量重写规则句（基于[往次摘要]删过期信息、不重复不遗漏，仍属 system 模板）+ 尾部 user 消息 | 增量句在模板末行（随 system 发送），user 尾句 `_SUMMARY_TAIL_USER` 另发独立 user 消息，分属两个文件 |

当前模板全文（外迁时的初始内容来源）：

```text
你是专业的汇总分析助手。
根据**历史对话数据**。
铁规:严格按照下面的格式顺序输出七段 Markdown 摘要.

- Previous Task Goal: [one or two brief sentences describing the goal/requirements of the previous task]
- Task Plan and Decisions: [the task plan, key decisions made and why; or "(none)"]
- Important Details: [constraints, preferences, important facts/assumptions; or "(none)"]
- Progress:
  [1] Completed: [finished work, verified facts, or changes made; otherwise "(none)"]
  [2] InProgress: [current work, partial changes, or investigation state; otherwise "(none)"]
  [3] Blocked: [blockers, failing commands, or unknowns; otherwise "(none)"]
- Summary: [brief wrap-up of the previous round of work — what succeeded, what failed]
- Important Context: [exact context needed to continue the work — working environment state, pending dependencies, unresolved questions, anything the next session must know; or "(none)"]
- Relevant Files: [file or directory path: why it matters, or "(none)"]
如果提供了[往次摘要]，必须基于增量信息重写全部摘要: 务必删除过期或已被纠正的信息, 不重复不遗漏。
```

### 2.2 同类外部文本盘点

| # | 文本 | 现状 | 本期处理 |
|---|------|------|----------|
| 1 | 摘要模板 + 尾句 | 写死代码两处 | 外迁（本方案主体） |
| 2 | `SubagentTools.md`（子智能体工具边界、system_prompt、默认输出模板） | 已在仓库根目录，由 `subagent_baseline.py` 经 `get_code_root()` 定位、每次委托重读 | 移入 `promptassets/`，解析统一走新解析点 |
| 3 | `ingest.py` 的 `_EXTRACT_SYSTEM_PROMPT`（文档抽取提示） | 写死代码 | 二期候选，本期不动 |
| 4 | `generation_client.py` 的 `PROBE_PROMPT` 等探针字符串 | 写死代码 | 测试探针性质，建议留代码内 |

## 三、设计方案

### 3.1 固定目录与解析锚点

- 目录名固定为 `promptassets`（刻意避开与既有 Python 包 `backend/app/services/prompts/`（`system_prompts.py`/`system_adapter.py` 等，属代码包）同名：二者无关，前者是代码模块、后者是代码外文案资产目录），位于代码库根之下；解析锚点复用现成公开 API `get_code_root()`（`app/config.py:300`）：
  - 开发态：`F:\OmniAgentAs-01\promptassets\`
  - SPA 部署态：`E:\OmniAgent-SPA\promptassets\`（部署脚本加一行目录拷贝）。依据：`get_code_root()` 内部走 `_get_code_root()`（`app/config.py:284`），frozen 打包态经 `get_frozen_dir()`（`app/config.py:275`）返回 `sys.executable` 所在目录（exe 旁，资源由 spec datas 部署），故 SPA 固定取 exe 所在根。
- `app/config.py` 新增唯一解析点 `get_promptassets_dir()` 与文件名解析：只接受 basename，解析后路径必须位于 `promptassets/` 目录内，拒绝 `../` 等路径穿越；摘要模板与子智能体边界两个加载器统一经此解析，禁止各写一套找文件逻辑。

### 3.2 目录文件清单与配置键

| 文件（promptassets/ 内） | 内容 | 配置键（可改名，缺省即表中文件名） |
|----|------|----------|
| `compaction_summary_template.txt` | `%%TAIL%%` 分隔行以上为 system 模板主体（一级头部指令 + 二级段标题与描述〔初始七段，数量由文件定义〕 + 末行增量重写规则句，整段随 system 发送）；分隔行以下为独立的 user 尾句（即 `_SUMMARY_TAIL_USER`），不并入 system | `tuning.compaction.summary_template_filename`（现状 `tuning.compaction` 节点已存在，仅新增该键） |
| `SubagentTools.md` | 子智能体边界 frontmatter（defaults + types） | `tuning.subagent.baseline_filename`（现状 config.yaml 无 `tuning.subagent` 节点，需新建） |

### 3.3 模板文本格式规范（文件分层与标题分级）

`compaction_summary_template.txt` 不是自由文本，格式固定分层，加载器按层切分、按层校验（术语区分：本节"层"指文件层，2.1 的"一级/二级/三级"指模板内容分级，L1/L2 指中部区内的标题分级，三者分属三个维度）：

```text
<!-- 编辑历史区（注释，加载时剥离） -->
<!-- 2026-12-11 小欧 建档: 初版模板自 summary_prompt.py 外迁（同步改动见 [22] 设计方案） -->
<正式模板主体开始>          ← 以下至 %%TAIL%% 整段作为 system 消息
<头部指令区：角色句 + 格式铁规句>
<中部返回格式区：L1 标题行（数量由文件定义）+ L2 子项行（见下表）>
<增量重写规则句：模板主体末行，仍随 system 发送>
%%TAIL%%
<尾部 user 文本：即原 _SUMMARY_TAIL_USER，加载后单独作为 user 消息>
```

**第一层·头部注释区**：文件开头一个 HTML 注释块，只放文件说明与编辑历史（格式：`日期 署名 修改说明`，最新记录追加在块内最下行）；加载器整块剥离，不进模板。注释块缺失不算无效文件，但剥离规则恒定：剥离到第一个非空非注释行。

**第二层·正式模板主体**（注释区以下至文件尾），由 `%%TAIL%%` 分隔行为界：**分隔行以上整体 = system 模板（角色不变）**，**分隔行以下 = user 尾句（角色不变）**；该界线即消息角色边界，外迁严格保持现状角色构成，不做任何 system↔user 迁移。system 模板内部再分三区：

| 区段 | 界定 | 内容 | 消息角色 |
|------|------|------|----------|
| 头部指令区 | 主体首行至第一个 L1 标题行之前 | 角色句、输出格式铁规句（现模板第 1-3 行） | system |
| 中部返回格式区 | 第一个 L1 标题行至增量规则句之前 | 摘要返回格式说明本体：L1 段标题行 + 每段的填写说明括注；唯一带 L2 子项的 L1 段下带 L2 子项行 | system |
| 增量规则句 | 模板主体末行（`%%TAIL%%` 之前） | 增量重写规则句（基于[往次摘要]删过期、不重复不遗漏），保持原 `SUMMARY_TEMPLATE` 末行位置，仍随 system 发送 | system |
| user 尾句 | `%%TAIL%%` 分隔行之后至文件尾 | 原 `_SUMMARY_TAIL_USER` 文本，加载后作为独立 user 消息追加在历史 feed 之后 | user |

> 角色边界约定：`%%TAIL%%` 之上只出 system 模板，之下只出 user 尾句。若把增量规则句误移到分隔行以下，等于把它从 system 迁到 user、改变消息角色构成，属禁止变更；3.6 金样测试须同时断言"增量句在 system、尾句在 user"的消息角色与顺序（见第八章）。

**标题分级行格式**（中部返回格式区的结构标记，加载器据此切段与校验）：

| 级 | 行格式 | 现有实例 |
|----|--------|----------|
| L1 段标题行 | 行首 `- `（减号+空格）+ 段名 + `:`，同行后接该段填写说明括注 | `- Previous Task Goal: [...]`、`- Progress:` |
| L2 子项行 | 行首两空格 + `[n] ` + 子项名 + `:`，同行后接填写说明 | Progress 下 `[1] Completed:` / `[2] InProgress:` / `[3] Blocked:` |

**自动解析（段数由文件定义）**：加载器按上表行格式从中部返回格式区动态解析——L1 清单 = 全部 L1 标题行的段名（按文件顺序），L2 清单 = **唯一携带 L2 子项行的那个 L1 段**下的全部 L2 子项名（按结构定位，不依赖段名文本，段名本地化/改名不失配；L2 子项行可整体缺省，若出现多个 L1 段带 L2 行则判无效回退，即至多归属唯一 L1 段）。当前七段/三子项只是外迁时的初始内容，不是数量约束：txt 里加一段标题行即多一段定义，删一段即从定义中消失，代码零改动跟随。`summary.py` 的 `_SUMMARY_SECTIONS` 常量就此降级：仅在文件缺失/无效回退内建模板时作兜底清单，不再是常态定义源。

**原子刷新**：正文、L1/L2 清单、`_SECTION_RE` 正则与 `_sections_complete` 校验清单属于同一个解析产物，必须封成一个不可变缓存对象，按 (路径, mtime, size) 一次构建、整体替换；禁止分段刷新，避免"正文已换、校验清单仍旧"的中间态。

分级校验（3.5 的具体口径，只验结构自洽、不锁数量）：L1 清单非空且段名不重复；L2 清单内子项名不重复且至多归属唯一 L1 段（L2 可整体缺省）；`%%TAIL%%` 分隔行有且仅有一条、独占一行；user 尾句非空。任一不符 → 整文件判定无效，回退内建常量并 warning。维护提醒（2026-12-12 小欧 降格）：头部指令区与增量规则句的非空性为维护提醒、非硬校验（实现无此二分支，模板完整性由金样比对测试与 L1 清单校验间接保障）；头部指令区中的段数表述（如"输出七段"）是纯文本、解析器不校对，增删段时须同步手改该数字，否则模板与指令不一致（不影响校验通过，但影响模型输出）。

### 3.4 加载与热更新

- 摘要模板：`summary_prompt.py` 提供 `get_summary_spec()`，按 (路径, mtime, size) 缓存；每次摘要生成时 stat 一次，文件被编辑后下一次生成自动生效，免重启。缓存对象内含正文与校验清单（`_SECTION_RE`/`_sections_complete`），随键整体构建替换、不做分段刷新（见 3.3 原子刷新）。摘要为低频事件，stat 开销可忽略；
- SubagentTools.md：维持现行行为，每次子智能体委托调用 `load_baseline()` 时重读，改文件免重启；
- 两文件头部各设编辑历史注释块（日期 + 署名 + 修改说明），文案编辑留痕在文件本身。

### 3.5 校验规则

- 摘要模板文件按 3.3 分级校验（结构自洽口径）：L1 清单非空且段名不重复、L2 清单内不重复、`%%TAIL%%` 有且仅有一条、user 尾句非空；数量不设上下限，由文件定义，缺一即判定无效（头部指令区与增量规则句非空为维护提醒、非硬校验 — 小欧 2026-12-12）；
- SubagentTools.md 沿用现行校验（frontmatter 可解析、四个内置类型保留），不新增规则。

### 3.6 为什么用 txt：解析差异与准确性保证

模板的本质是"原样发给 LLM 的提示词文本"，不是结构化数据。三种候选格式的解析差异：

| 格式 | 解析方式 | 对本模板的实际问题 |
|------|----------|--------------------|
| YAML | 缩进敏感 + 标量转义 | 模板行满是冒号、方括号、引号（如 `- Previous Task Goal: [one or two ...]`），块外裸放必被误解析为键值对；块内放又受缩进宽度约束，编辑时多一个空格即静默错层；中文全角标点与引号转义极易写错且报错指向难懂 |
| JSON | 严格转义解析 | 换行、引号、反斜杠全要转义，人根本没法直接改；git diff 全是转义噪音，改错一个逗号整文件失效 |
| Markdown | 再套一层渲染语法 | 模板本体已经是 Markdown 列表结构，外面再套标题/代码块，多一层需要剥离的包装；且文档类工具可能顺手改写列表符号，污染发往 LLM 的原文 |
| **txt + 行规则** | **逐行状态机**（剥注释 → 按 `%%TAIL%%` 切分 → 按行首格式认 L1/L2） | **所见即所发**：文件主体逐字就是模板原文，无转义、无缩进语义；任何文本编辑器可改，git diff 干净 |

准确性靠五重保证，不靠格式运气：

1. **行格式严格**：L1 标题行须行首匹配 `- <段名>:`、L2 须匹配两空格 + `[n] <子项>:`、分隔行须整行等于 `%%TAIL%%`；不符合的"伪标题"不被认作结构，校验随即失败；
2. **分级校验 + 自动解析**（3.3/3.5）：L1 清单非空且不重复、L2 清单不重复、user 尾句非空（头部区与增量规则句为维护提醒、非硬校验），结构性错误在加载时被拦下；段数本身不限，由标题行解析结果定义、并同步为运行时校验清单（代码常量仅兜底），文件增删段与代码侧天然一致、不存在双源漂移；
3. **编码与换行归一**：按 UTF-8 严格解码（解码失败判无效，不做 GBK 兜底猜测，避免乱码静默发出）；CRLF 归一为 LF 后再切分；
4. **失效回退**：任一校验失败整文件回退代码内建常量并 warning（第四章），改坏文件最坏是"文案没换上"，不会产出错误结构的摘要；
5. **金样对比测试 + 角色断言**（第八章第 1 项扩充）：初版 txt 剥注释区后与外迁前代码常量逐行比对一致，保证不丢字、不增字；同时断言组装消息的角色与顺序——system 消息末尾含增量规则句、user 消息为 `_SUMMARY_TAIL_USER`，确保外迁未改变 system→历史→user 的角色构成；后续人工改文案则在编辑历史注释块留痕，diff 可审。

一句话：YAML/JSON 的解析能力对纯文本模板是过剩的规则负担，Markdown 是双层表示；txt + 行规则是本场景唯一的"零转义、逐行可验、所见即所发"选项。

## 四、失效与回退策略（两文件刻意不同）

| 文件 | 缺失/无效时行为 | 理由 |
|------|------------------|------|
| 摘要模板 | 回退代码内建 `SUMMARY_TEMPLATE` 常量并打 warning，压缩主链不中断 | 文案类资产，改坏文件不应瘫痪压缩 |
| SubagentTools.md | 维持 fail-closed 空清单（无硬编码回落）并 warning | 安全边界，兜底放行等于授权洞 |

代码内建常量保留不删：它是模板文件的兜底源与首次部署的初始内容来源。

## 五、可靠性与安全

1. 文件名只取 basename 且限定在 `promptassets/` 内，配置写错路径不会读到任意文件；
2. 模板校验失败只影响文案来源切换（回退内建并告警），不抛异常进入摘要主链；
3. 子智能体边界维持现行 fail-closed 语义，目录迁移不改变授权口径；
4. 配置隔离：promptassets 目录只由 `get_code_root()` 解析，与 config 路径无关（改 `OMNI_CONFIG_PATH` 不改变它）；单元测试须经 `summary_template_filename` 配置键指向测试副本（或置空文件名）验证，不得读仓库真实模板文件。

## 六、部署与迁移步骤

1. 仓库根新建 `promptassets/`（避与代码包 `app/services/prompts/` 同名），写入 `compaction_summary_template.txt`（`%%TAIL%%` 以上 = 2.1 全文，末行保留增量重写规则句仍作 system 模板；`%%TAIL%%` 以下 = `summary.py` 现行 `_SUMMARY_TAIL_USER` 原文，加载后作独立 user 消息）与迁入的 `SubagentTools.md`；
2. `app/config.py` 新增 `get_promptassets_dir()` 解析点；`summary_prompt.py` 增加加载器与校验（正文与校验清单作为同一缓存对象原子替换）；`summary.py` 的 `_SUMMARY_TAIL_USER` 改由加载结果驱动，`_SUMMARY_SECTIONS` 常量降级为兜底清单、`_SECTION_RE`/`_sections_complete` 改按解析清单运行时构建（旧摘要不重校验，只管新生成摘要）；
3. `subagent_baseline.py` 的 `_resolve_path()` 只读 `promptassets/` 内文件（2026-12-12 小欧 同步最终态：根目录回退与仓库根旧 `SubagentTools.md` 已于 `ac07b9c82` 删除，不再有回退链）；
4. 根目录旧 `SubagentTools.md` 已随上一步删除（原"下个版本删除"计划提前并已落地）；
5. SPA 部署脚本增加 `promptassets/` 目录拷贝（到 SPA 根 `promptassets/`，即 exe 旁，依据 3.1 的 `get_frozen_dir()` 结论），8100/8500 各重启验证一次；
6. `config.yaml` 新增两个文件名的配置键（缺省值即 3.2 表中文件名，仓库配置与 SPA 配置同步）：在既有 `tuning.compaction` 下新增 `summary_template_filename`；**当前无 `tuning.subagent` 节点，需新建该节点并加 `baseline_filename`**；两个加载器统一用 `get_config().get('tuning.compaction.summary_template_filename')` 与 `get_config().get('tuning.subagent.baseline_filename')` 点路径读取，与 `Config.get()` 现有点路径口径一致。

## 七、实施分期

| 期 | 范围 |
|----|------|
| 一期（本方案） | 统一解析点 + 摘要模板外迁 + SubagentTools 移位，含校验、回退、热更新 |
| 二期（候选） | `ingest.py` 抽取提示外迁（段名自动解析已在一期落地，不再单列） |

## 八、验证方案

1. 单元测试：模板文件缺失 → 回退内建；模板无 L1 标题行/段名重复/`%%TAIL%%` 缺失或重复 → 回退内建并告警；`%%TAIL%%` 切分正确；文件名含路径穿越 → 拒绝并回退默认名；金样比对：初版 txt 剥注释区后与外迁前代码常量逐行一致；**消息角色/顺序断言：增量重写规则句落在 system 模板、`_SUMMARY_TAIL_USER` 作为独立 user 消息，顺序为 system→历史→user**；
2. 配置切换：改 `summary_template_filename` 指向改名副本，生成摘要使用新模板，改回配置即恢复；
3. 热更新：修改模板文件内容后不重启，连续两次摘要生成第二次生效；
4. 子智能体：移位后委托边界（deny 清单、allow_tools）与移位前逐项一致；promptassets/ 内文件缺失时按空清单 fail-closed（无根目录回退，回退链已删）；
5. 回归：`test_client_sdk_adapter.py` 等相关测试全过；8100 新开 muse 长任务，摘要生成正常且段落结构与模板清单一致；
6. 段数增减：txt 中新增一节标题行 → 解析清单 +1、生成摘要含新节且校验通过；删除一节 → 清单同步缩小、下一次生成不再要求该节；Progress 下增删 L2 子项同理。

## 九、风险与边界

1. SPA 旧版不读 `promptassets/`：新部署前 8500 摘要仍用旧代码常量，行为不变，无兼容风险；
2. 模板结构被改坏（删至无 L1、段名重复、缺分隔行等结构自洽校验不过）时整文件静默回退内建，靠 warning 日志发现；删单个段名本身合法、不触发回退；建议改文件后看一次日志；
3. 段清单运行期由文件定义：txt 删段后，已生成的旧摘要按原文注入不重校验，新生成摘要按新清单校验；`_SUMMARY_SECTIONS` 常量只在文件回退时生效，与文件清单不一致属预期（兜底源），不是双源漂移；
4. 本方案只处理文案类外部资产；工具 schema、模型参数等结构化配置维持现有 config 体系，不混入本目录。
