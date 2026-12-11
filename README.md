# OmniAgentAs-desk

> 基于 ReAct 架构的 AI 桌面智能体全栈 Web 应用（React + FastAPI），提供 Windows 桌面自动化能力（非独立桌面客户端）

**系统版本**: v1.18.1 | **更新时间**: 2026-12-04 | **作者**: 北京老陈团队 | **更新人**: 小欧-2026-12-04（版本号对齐 version.txt v1.18.1；工具数 67→70、AGENT 类 2→5、首次注入 19→22、调优子组 10→9；第九章补知识库独立开发环境 .venv-kb）

## 一、项目概述

基于 **ReAct（Reasoning + Acting）** 架构的 AI 桌面智能体：

| 能力 | 说明 |
|------|------|
| 工具函数 | 70 个，覆盖 file / network / system / desktop / document / dataanalysis / fundamental / win_registry / timer / agent / media 共 11 类 |
| 推理引擎 | thought → action → observation 循环推理 |
| Agent | 单一 UniversalAgent（BaseAgent 子类，配置驱动） |
| AI Provider | 多模型适配：OpenCode、智谱AI、DeepSeek、Kimi 等 OpenAI 兼容 API |
| 响应方式 | SSE 流式推送，推理过程实时可见 |
| 会话管理 | 历史记录、搜索、标题自动生成、跨会话切换 |
| 安全防护 | 四层体系：全局开关 → 工具安全级别 → 已知风险检测 → 数据库事务编排 |

### 1.1 Tool 注入策略

"注册"与"注入"是两个不同概念：全部 70 个工具在启动时**注册**到 ToolRegistry，但只有被**注入**（写进 LLM 请求的 tools 字段）的工具，LLM 才能看到并调用。系统采用"首次注入少量核心工具 + 其余按需动态注入"的策略，避免一次性把 70 个工具塞进上下文：

- **首次注入**：只注入 FUNDAMENTAL（基础）、FILE（文件操作）、AGENT（智能体交互）3 个分类共 22 个工具（清单见下表），开箱即可完成基础文件读写、命令执行、网络请求与问询/计划交互。定义在 `universal_agent.py::_INITIAL_CATEGORIES`，`UniversalAgent` 实例化时经 `ToolLoader.init_tools()` 加载。
- **动态注入**：其余分类不预先注入；`patch_search_desc()` 把"当前未加载分类"追加进 `searchtool` 工具描述，LLM 需要时调用 `searchtool` 搜索，命中后由 `ToolLoader.load_category()` 把对应分类的工具动态加入 `_tools_dict`。
- **可见性判据**：工具是否进 LLM 工具列表由 `visible_to_llm`（= `expose_to_llm and available`，依赖齐备）统一判定；缺库工具仍注册但对 LLM 不可见，避免试调白耗一轮。
- **缓存**：已注入的工具定义经 TTL 缓存（`tuning.live_front.tool_cache_ttl`），工具注册/注销或动态加载后失效重算。

首次注入的 3 个分类与 22 个工具清单：

| 分类（value） | 中文名 | 数量 | 工具列表 |
|---------------|--------|------|----------|
| FILE（file） | 文件操作工具 | 11 | read、write、edit、listdir、tree、find、grep、move、copy、delete、rename |
| FUNDAMENTAL（fundamental） | 基础工具 | 6 | bash、fetchpage、notify、searchtool、searchweb、timenow |
| AGENT（agent） | 智能体交互工具 | 5 | create_memory、question、schedule、search_memory、subagent |

## 二、技术架构

### 2.1 技术栈

| 层级 | 技术 | 版本 |
|------|------|------|
| 后端 | Python / FastAPI / Uvicorn | 3.13 / ≥0.109.0 / ≥0.27.0 |
| 前端 | React / TypeScript / Vite / Ant Design | 18 / 5 / 5 / 5 |
| LLM 集成 | 多 Provider 适配层（OpenAI 兼容 API） | — |
| 数据库 | SQLAlchemy + aiosqlite，SQLite 5 库：chat_history.db / operations.db / task_tracker.db / timers.db / monitoring.db | — |
| 任务执行 | 请求内流式（SSE），`run_react_cycle` 单请求驱动，无独立任务队列/Redis | — |
| 测试 | pytest / Vitest / Playwright | — |

### 2.2 架构总览

```
前端（React + Vite）：ChatPage（会话主界面）/ History / Settings2
        │  SSE 流式 / REST
        ▼
后端 API 薄壳层（FastAPI，单进程，无独立网关）
        │  api/v1：chat / task / execution / health / messages / sessions
        │          config / settings / models / tool / task-queries / metrics / token-usage
        │          attachments / fs / files / material_packs / auth
        ▼
编排层（services/chat/stream_orchestrator → agent_runner → run_react_cycle）
        │
        ├── Agent：agent_runner → UniversalAgent + tool_loader
        ├── Tool：tool_executor（统一执行入口），ToolRegistry 11 类 70 工具
        └── LLM 客户端（app/llm，httpx 多 Provider）
        ▼
安全层（app/safety）L0-L3：全局开关 → 安全级别 → 已知风险 → DB 事务编排
        ▼
数据层：SQLite 5 库（chat_history / operations / task_tracker / timers / monitoring）
```

#### 2.2.1 前端架构图（React 18 + Vite + Ant Design 5）

```
┌────────────────────────────── 前端入口 src/main.tsx ──────────────────────────────┐
│                                                                                    │
│  路由 (react-router): /(ChatPage) · /history(HistoryPage) · /settings2(Settings2)    │
│                                                                                    │
│  ┌─ pages/ChatPage.tsx ─────────────── 单业务页，编排以下三块 ────────────────┐   │
│  │                                                                              │   │
│  │  contexts/AppContext ───── 全局单 Context（会话/任务/授权/设置共享状态）     │   │
│  │       │                                                                       │   │
│  │  features/chat/hooks/useChatFacade ── 7 个核心 hook 聚合                   │   │
│  │       │    useChatState · useChatCallbacks · useChatSession · useChatStreaming │   │
│  │       │    useChatPersistence · useChatSend · useChatTaskControl             │   │
│  │       ▼                                                                       │   │
│  │  features/chat/hooks/useChatPanels ── 组装 SessionPanel[]（6 插槽）           │   │
│  │       ▼                                                                       │   │
│  │  features/chat/components/layout/SessionLayout ── 插槽化骨架渲染              │   │
│  │                                                                              │   │
│  │  数据流: useSSE 接收 SSE → features/chat/services/sseParser 解析              │   │
│  │        → types/chat.ts 类型对齐 → RightViewer/PipelineRenderer 渲染           │   │
│  │       REST: services/api/*.api.ts（chat/task/execution/config/session…）     │   │
│  └──────────────────────────────────────────────────────────────────────────────┘   │
│                                                                                    │
│  features/settings2（SettingsPage/SettingsGroup/SettingRow/ProviderConfig/ModelParams/   │
│  能力底座: theme/tokens.ts 视觉令牌 · utils/stepStyles.ts 步骤样式 · lib/antd bridge │
└────────────────────────────────────────────────────────────────────────────────────┘
                        │                │
              SSE 流式(/api/v1/chat/stream)   REST(/api/v1)
                        ▼                ▼
                   后端 FastAPI 薄壳层（见 2.2 总览）
```

技术要点：

- FastAPI 直接对外提供 REST/SSE，未独立网关层（认证/权限/限流）
- 任务在单次请求内流式执行，无独立任务队列
- 附件链路：`app/attachments`（采集/解析/本地导入）+ `services/refs`（引用解析/预算/裁剪/渲染）
- 媒体链路：`services/model/model_service` 探测 + `media` 配置组 + `services/generation`（生图/生视频单一 HTTP 出口）

### 2.3 依赖分层

backend/app 采用分层单向依赖，禁止反向、双向、环形：

```
api/v1 ──> services ──> tools ──> utils / db / logger / config / constants
                       safety ──> tools（安全守卫被工具层调用，不反向依赖业务）
```

分层靠 code review 约定维持（原设定的守护测试 `tests/test_architecture_boundaries.py` 未落地）：api 不得引 tools/safety；tools 不得引 services/safety；safety 不得引 services。新增工具（含 tools/media）须自查依赖方向只向下。

### 2.4 与初始设计蓝图的差距

初始蓝图（`doc-2月发展/OmniAgentAst_系统设计方案.md`）规划了微服务化、网关层、Redis 任务队列、多端接入等形态；当前实现为**单进程紧凑架构**，未落地分布式组件：

| 维度 | 当前实现 | 蓝图规划 | 取舍说明 |
|------|---------|---------|---------|
| 接入端 | 仅 Web（React + FastAPI） | Web/桌面/移动多端 | 暂仅 Web，桌面能力由工具层提供 |
| API 网关 | 无独立 Gateway | 独立网关（JWT+OAuth2+限流） | 单机直接暴露，未拆分微服务 |
| 用户认证 | 仅 HITL 确认 + 敏感字段脱敏 | JWT + OAuth2 登录体系 | 未落地用户体系 |
| 权限 | 工具/文件路径级校验 | 用户级 RBAC | 保留工具级 |
| 限流 | 仅 LLM 429 检测 | 请求级/IP 限流 | 未做请求级 |
| 任务队列 | 无，请求内流式执行 | Celery + Redis | 未引入 Redis |
| 缓存 | 无 Redis；有内存级工具结果缓存（tuning.live_front.tool_cache_ttl）+ 会话缓存上限 | Redis | 未引入 Redis，内存缓存够用 |
| 数据存储 | SQLite 5 库 | PostgreSQL + Redis + MinIO + ES | 单机 SQLite |

以上取舍基于单机/单用户场景，属有意的范围收敛，而非技术债。

---

## 三、工具体系（70个）

### 3.1 工具分类（11 类 70 工具）

| 分类 | 数量 | 说明 |
|------|------|------|
| FILE | 11 | 读取、写入、编辑、搜索、复制移动删除重命名 |
| NETWORK | 3 | HTTP请求、下载、端口探测 |
| SYSTEM | 6 | 计划任务管理、事件日志、系统信息、命令查找 |
| DESKTOP | 11 | 窗口管理、鼠标键盘控制、截屏、剪贴板 |
| DOCUMENT | 11 | PDF/Word/Excel/PPT读写、压缩解压、媒体读取 |
| DATAANALYSIS | 6 | SQL查询/执行、图表生成、数据筛选分析 |
| FUNDAMENTAL | 6 | Shell执行、网页抓取、搜索工具、通知 |
| WIN_REGISTRY | 3 | 注册表读/写/删 |
| TIMER | 6 | 定时器设置/清除/列出、时间计算 |
| AGENT | 5 | question 阻塞问询、schedule 智能体交互（hide_from_steps，走 notice 通道）、记忆写入/检索（create_memory/search_memory）、子 Agent 委派（subagent） |
| MEDIA | 2 | 生成图像、生成视频（经 context 回调拿产物，不碰文件/网络工具链） |
| 合计 | 70 | |

### 3.2 工具注册架构

```
backend/app/tools/
├── registry.py              # ToolRegistry 单例 + ensure_tools_registered（含工具名别名归一化）
├── tools_alias_mapper.py    # 工具名/参数名别名映射（normalize_tool_name / normalize_param）
├── tool_types.py            # ToolCategory 枚举 / ToolMetadata
├── tool_constants.py        # CATEGORY_MODULES（分类→模块映射）、路径工具四类名单
├── tool_response.py         # 统一响应体构建（success/warning/error）
├── tool_fc_helper.py        # Function-Call 辅助（参数归一/结果格式化）
├── tool_retry_engine.py     # 工具重试引擎
├── tool_error_classifier.py # 工具错误分类
├── tool_description.py      # 工具描述/暴露面收口
├── conflict_detector.py     # 工具冲突检测
├── context.py / schema_utils.py / target_utils.py / file_tool_utils.py # 上下文/参数模型/目标/文件辅助
├── toolhelper/              # 工具辅助（错误提示/重试/行分页/语法护栏）
├── validate/                # 校验层（路径/URL/超时/注册表，非对外工具）
├── security/                # 安全守卫（path_safe_check / safety_result / temp_auth，非对外工具）
├── trust.py trust_db.py     # 工具信任管理（会话级信任 / 路径级精确撤销）
├── file/ network/ system/ desktop/ document/
├── dataanalysis/ fundamental/ win_registry/ timer/
├── agent/ media/                       # 11 个工具分类目录（agent=问询/计划交互，media=生成图像/视频）
└── {category}_schema.py     # Pydantic 参数模型（每个分类）
   {category}_register.py    # 注册入口（tool_methods 字典显式注册）
   └── {原子实现文件}.py     # 具体实现按原子文件散落（如 file/ 下 read_text_file.py 等，无 {category}_tools.py 大文件）
```
> `tool_loader.py`（按 category 加载、per-agent 集合）位于 `backend/app/services/agent/tool_loader.py`。

## 四、Agent 体系

### 4.1 当前架构

```
BaseAgent(ABC)            ← 抽象基类，含 run_react_cycle 编排钩子
    ↓ 继承
UniversalAgent(BaseAgent) ← 唯一实现类，配置驱动（模型/系统提示词/工具集）
```

请求链路：`api/v1` → `stream_orchestrator.chat_stream_orchestrator` → `agent_runner.run_agent_in_background` → `UniversalAgent.run_react_cycle`。

### 4.2 安全体系

| 层 | 职责 |
|----|------|
| L0 | config.yaml `security.system.enabled` 全局安全模块开关（细分硬拦见 `security.system.*`） |
| L1 | 工具安全级别（safe / destructive / dangerous）+ `security.hitl.*` 人工确认分项开关 |
| L2 | 已知风险检测：路径越权 / 写入污染 / 代码注入 / 删除安全（delete_safety R1-R6） |
| L3 | DB 事务编排：操作记录 → 状态追踪 → 备份 → 文件 hash → 审计（operations.db，支持回滚） |
| hooks | 安全 hooks 协议（`safety/default_hooks.py` 默认转发壳） |

### 4.3 Agent 2.0（规划中）

| 模块 | 状态 | 说明 |
|------|------|------|
| SemanticRouter | 规划中 | 工具子集推荐器 |
| ToolSafetyLayer | 规划中 | 工具声明式安全分级 |
| ToolObserver | 规划中 | 全量审计日志 + 异常检测 |
| HITL | 已实现 | DANGEROUS 工具人机协同确认 |

---

## 五、项目结构

```
OmniAgentAs-01/
├── backend/                    # Python FastAPI 后端
│   ├── app/
│   │   ├── api/v1/             # API 薄壳路由（config/settings/models/chat/task/execution/health/messages/sessions/tool/task-queries/metrics/token-usage/attachments/fs/files/material_packs/auth）
│   │   ├── attachments/        # 附件域采集/解析/本地导入（attachment_service / extract / local_import / collect）
│   │   ├── datafile/           # 内置数据文件（安全说明等）
│   │   ├── file_browse/        # 自研文件浏览器服务（盘符/目录树/本地文件系统）
│   │   ├── material_packs/     # 素材包
│   │   ├── db/                 # 数据库（SQLAlchemy + aiosqlite：database.py / db_initializer.py / operation_queries.py / models/ / migrations/）
│   │   ├── logger/             # 日志配置
│   │   ├── safety/             # 安全体系（顶层）：operation_record/operation_backup/operation_rollback/operation_maintenance/delete_safety/hash_helper/path_tool_safety_checker/default_hooks/models
│   │   ├── tools/              # 工具函数（11分类68工具，含 security 安全守卫 + validate 校验层 + toolhelper）
│   │   ├── llm/                # LLM 客户端（httpx 多Provider，顶层能力层）
│   │   ├── monitoring/         # 监控（collector / middleware，顶层能力层）
│   │   ├── services/
│   │   │   ├── agent/          # Agent体系（base_agent + universal_agent + agent_runner + react_cycle + tool_loader + handlers + steps + compaction）
│   │   │   ├── chat/           # 对话编排（stream_orchestrator 编排 + sse_events + storage + session/message_service + history_loader + migrate_steps）
│   │   │   ├── generation/     # 生图/生视频单一 HTTP 出口（generation_client：generate_image / generate_video）
│   │   │   ├── lifecycle/      # 生命周期管理
│   │   │   ├── model/          # 模型/配置解析（model_service + config_service + config_helpers）
│   │   │   ├── prompts/        # 系统提示词适配
│   │   │   ├── refs/           # 引用解析（resolver / budget / clip / limits / notice / pipeline / render）
│   │   │   ├── settings/       # 设置注册表（settings_registry + settings_service）
│   │   │   ├── task/           # 任务追踪（TaskTracker + task_db/task_state/task_registry/task_runtime，暂停/取消/恢复 / hitl_confirmation）
│   │   │   ├── tool/           # 工具门面（tool_facade）
│   │   │   └── visualization/  # 可视化报告（mermaid/html/tree 等）
│   │   └── utils/
│   ├── config.yaml.example     # 配置模板（复制到 config/config.yaml 后填写）
│   ├── e2etests/               # 端到端测试（P0-P5/PAR/重连/复合，test_e2e_*.py 67 + com-* 10 = 77 个）
│   ├── logs/                   # 运行日志
│   ├── migrations/             # DB 迁移
│   ├── scripts/                # 辅助脚本
│   ├── tests/                  # 后端测试（pytest）
│   └── requirements.txt
├── frontend/                   # React + TypeScript 前端（Web App，非桌面/移动端）
│   ├── src/
│   │   ├── features/           # 特性域（chat 全链路 + settings2 配置管理）
│   │   │   ├── chat/           # 聊天特性域（components/hooks/services/sseParser/streams）
│   │   │   │   ├── components/ #   layout(SessionLayout/TaskListPanel/SessionPanelRegistry)、
│   │   │   │   │               #   right(RightViewer/PipelineRenderer)、taskinfo、topbar、ChatInput 等
│   │   │   │   ├── hooks/      #   useChatPanels 面板组装 / useChatFacade 聚合 / 其余 chat hook
│   │   │   │   └── services/   #   sseParser.ts（SSE 解析）
│   │   │   └── settings2/      # 设置特性域（35 组件 + 12 hooks：SettingsPage/ModelTab/ModelLibraryTab/
│   │   │                       #   SettingRow/SettingsGroup/ProviderConfig/ParamOptionsModal/LegBadge/ProbeMemo 等）
│   │   ├── components/         # 通用 UI 组件（AuthorizationModal / 布局等；TrustPanel 在 features/chat/components/config/）
│   │   ├── contexts/           # React Context（AppContext）
│   │   ├── hooks/              # 顶层 Hook（useSSE / useStateWithRef / useBeforeUnload 等）；chat 聚合见 features/chat/hooks/useChatFacade
│   │   ├── lib/                # 库桥接（antd bridge）
│   │   ├── pages/              # 页面（ChatPage / History / Files / LoginPage / Settings2）
│   │   ├── services/           # API 层（api/*.api.ts + error/handler）
│   │   ├── theme/              # 视觉令牌（tokens.ts）
│   │   ├── types/              # TS 类型定义（chat/sse/execution，如 types/chat.ts）
│   │   ├── constants/          # 前端常量
│   │   └── utils/              # 工具函数（time / stepStyles / sse 处理等）
│   ├── src/tests/              # 前端单元测试（Vitest，git 忽略）
│   ├── e2e_front_lib/          # 前端 E2E 基座（POM/常量/夹具，必从 ../../e2e_front_lib 引用）
│   ├── e2e_case/               # Playwright E2E 用例（fre2e_01~24*.spec.ts + e2e.config/vite.e2e.config）
│   ├── scripts/                # 辅助脚本（CI/本地启动等）
│   ├── tests/                  # 前端测试与性能测量脚本
│   └── package.json
├── gateways/                   # 第三方 CLI 模型接入网关（通用层 + vendor 驱动）
├── opencli_gateway/              # 免费车道 opencli 网关母本（config.json/opencode2api.exe/opencli_gateway_start.bat/opencli_gateway_stop.bat/opencli_gateway_stop.ps1 + opencli的gateway使用说明）
├── OmniVPN/                    # 出口换桶配套服务（mihomo 精简内核 config.yaml/双击 bat+ps1/exit_probe.py/exit_rotator.py/nodepool 重建流水线 + OmniVPN使用说明；内核 exe/log/cache 不入库）
├── config/                     # 配置文件（config.yaml 主配置，已被 Git 忽略）
├── doc-5月优化/                # 5月优化（含 doc-5月agent2.0 架构设计文档，旧称 doc-agent2.0）
├── doc-*/                      # 各月优化/专题设计文档目录（doc-打包规范、doc-测试规范、doc-测试与审查等）
├── version.txt                 # 版本变更记录（append-only）
└── AGENTS.md                   # 开发规范
```

---

## 六、前端功能特点

> 前端为 React 18 + TypeScript + Vite + Ant Design 5 的单页应用，主业务页面 `ChatPage.tsx`，另有 `HistoryPage`（历史会话）和 `Settings2`（设置管理）页面。以下为已落地且经代码核实的关键能力。

### 6.1 页面与架构编排

| 层 | 要点 |
|----|------|
| 主业务页面 | `ChatPage.tsx` 单页，聊天主流程全部在其内组合 |
| 其他页面 | `History`（历史会话管理）/ `Files`（文件抽屉/自研浏览器）/ `Settings2`（9 组设置管理）/ `LoginPage`（访问口令登录） |
| 特性域 | `features/chat`（components/hooks/services/sseParser/streams）+ `features/settings2`（35 组件 + 12 hooks：SettingsPage/ModelTab/ModelLibraryTab/SettingRow/ProviderConfig/LegBadge/ProbeMemo 等） |
| 全局状态 | 单 Context `AppContext`（安全 Context 已并入） |
| Hook 编排 | `features/chat/hooks/useChatFacade` 聚合核心 hook：`useChatState` / `useChatCallbacks` / `useChatSession` / `useChatStreaming` / `useChatPersistence` / `useChatSend` / `useChatTaskControl`（另有顶层 `useSSE` 流接收、`useAuthorization` 授权、`useTaskInfo` 等） |

#### 6.1.1 界面布局图（SessionLayout 插槽化骨架 + useChatPanels 面板注册）

```
┌───────────────────────────── ChatPage ───────────────────────────────────────────┐
│  Column(flex)  height:100%                                                       │
│                                                                                  │
│  SessionLayout —— Column(flex:1, gap:8)  面板经 useChatPanels 组装后 prop 注入   │
│  ┌──────────────────────────────────────────────────────────────────────────┐  │
│  │ ① 顶栏区 topbar（全宽，flexWrap，高度自适应）                              │  │
│  │   ├─ [ChatHeader] 会话标题/版本/锁定/编辑                                   │  │
│  │   └─ [TopbarStats] 任务数+Token（会话/链）    右: [ChatToolbar] 新建会话     │  │
│  │   └─ 模型标签（ModelPicker effective 显示 provider+来源点）                  │  │
│  ├──────────────────────────────────────────────────────────────────────────┤  │
│  │ ② 中部区（flex:1, display:flex, gap:8, minHeight:0）                       │  │
│  │   ┌─ 左列 left（右栏展开: flex 1 1 25% + max560；收起: 1 1 0 填满）  ────┐  │  │
│  │   │   [TaskListPanel] 会话任务列表（active 高亮/最新任务锚点滚动/模型标签）│  │  │
│  │   └─────────────────────────────────────────────────────────────────────┘  │  │
│  │   │  右栏开关（收起=仅按钮宽条 marginLeft:auto；展开=75%）                 │  │
│  │   ┌─ 右侧查看区 right（flex 1 1 75%，滚动区 padding 0 12px 8px） ────────┐  │  │
│  │   │   [RightViewer] SSE 步骤流/工具卡/final.response/被拒名单/token 折叠  │  │  │
│  │   └─────────────────────────────────────────────────────────────────────┘  │  │
│  ├──────────────────────────────────────────────────────────────────────────┤  │
│  │ ③ 任务信息条 taskinfo　[TaskInfoBar] liveError 实时位 + 秒表/进度           │  │
│  │ ④ 信任操作区 config（默认收起；TrustPanel 已在 ③ 尾部，表计已移除）         │  │
│  │ ⑤ 输入区 input　[ChatInput] 会话键入/发送/停止/暂停 + [ModelPicker]         │  │
│  └──────────────────────────────────────────────────────────────────────────┘  │
│  页级浮层: [AuthorizationModal] HITL 授权弹窗（key=confirmId 每次绽放）          │
└────────────────────────────────────────────────────────────────────────────────┘
```

> 插槽类型由 `SessionPanelRegistry.ts` 定义（topbar/left/right/taskinfo/config/input 六种）；
> 面板注册走 `useChatPanels` hook（`SessionPanel[]` useMemo），骨架 `SessionLayout` 只按 slot 渲染、不感知面板内容（加新功能=注册新面板，符合 OCP）。

### 6.2 实时执行流水线

| 组件 | 职责 |
|------|------|
| `PipelineRenderer` | SSE 事件 → 步骤流（thought/action/observation/final）实时渲染 |
| `ToolCallLine` | 工具单行卡：折叠 params/observation，HITL 等待时高亮 |
| `ThinkingStream` / `TextStream` / `ResponseStream` | 推理过程与回复流式打字机 |
| `RightViewer` | 右侧信息板（任务信息/链式 tokens 统计） |

### 6.3 SSE 事件流契约

| 事件 | 说明 |
|------|------|
| start / chunk / action / preview / usage / final | 主流程事件（preview 为齿轮动画先行、不落库） |
| paused / resumed / rejected / error | 任务暂停（含 HITL）、恢复、拒绝、异常 |
| severity | paused 帧携带安全分级（safe/destructive/dangerous），前端据此渲染授权态 |

前端解析统一在 `frontend/src/features/chat/services/sseParser.ts`，事件结构与 `src/types/chat.ts` 对齐。

### 6.4 任务控制与断线重连

| 能力 | 实现 |
|------|------|
| 停止/取消 | `useChatTaskControl` + 后端 task_runtime 协作 |
| 断线续传 | SSE 中断后退避重试 `GET /chat/stream/{task_id}?after_seq=` 断点续传，`useSSE` 维护 `lastSeqRef` |
| HITL 等待态 | `hitlWaitingKeysRef` 集合追踪等待中的确认，避免超时竞态 |
| run-on 防重 | 续传若重发事件，`hasAdjacentDup` 逐行检测相邻重复拼接（`2026-09-10 thought 重复 Bug` 根治） |

### 6.5 HITL 人机授权闭环

| 能力 | 实现 |
|------|------|
| 授权弹窗 | `AuthorizationModal`（path_auth/shell/delete/execute 多类确认，HITLModalShell 统一外壳） |
| 授权流程 | paused 事件 → `useAuthorization` hook → 用户 confirm/deny → 后端 HITL 接口确认 |
| 会话信任 | `TrustPanel` 展示/管理信任工具，`TrustedTool` 带 path 字段，路径级精确撤销（`revokeTrust ?path=`） |
| 超时配置 | 与后端 `security.hitl.timeout` / `security.hitl.auto_confirm_delay` 对齐 |

### 6.6 安全看护（真实机制）

> 2026-09-19 核对：前端 `SecurityAlert`/`SecurityNotification`/`DangerConfirmModal` 死代码组件已删除（业务零引用，仅测试引用）。危险操作的实际处置链路如下：

| 环节 | 实现 |
|------|------|
| 后端判定 | `path_tool_safety_checker` 按 severity 分级（safe/destructive/dangerous），severity 9-10 分 blocked 直接拒绝执行（已知风险：路径越权/写入保护/注入） |
| 危险可见化 | 危险操作 → `hitl_gateway`/`safety_gate` 发 paused 帧 → 前端 `AuthorizationModal` 授权弹窗 + `ToolCallLine` 高亮边框（hitl-border） |
| 安全配置 UI | `Settings2` 安全组（`security.system.*` 硬拦开关 / `security.hitl.*` 人工确认 / `security.trust.ttl_days`）——仅透传保存至 config.yaml；危险防护硬底线无条件生效 |
| 信任会话 | TrustedTool 带 path 字段，路径级精确撤销 |
| 401 统一登出 | axios 响应拦截清 localStorage + 跳 /（client.ts） |

### 6.7 模型/配置管理

| 能力 | 实现 |
|------|------|
| 9 组设置页 | Settings2 页面：通用/模型/媒体/安全/沙箱/调优/系统/模型库/前端 9 组，`SettingsGroup` 动态渲染（分组定义 `settings_registry.GROUP_ORDER`） |
| 模型选择器 | `ModelSelector` Provider/模型切换，`CurrentModelRefCard` 当前全局模型展示 |
| Provider CRUD | `ProviderConfig` api_key/base_url/label/timeout/max_retries 配置 |
| 模型参数管理 | `ModelParams` 五分支渲染 + `ParamOptionsModal` 参数模板管理弹窗 |
| 模型库 | `ModelLibraryTab` 拉取/勾选模型，落 `ai.{provider}.models` 与 `model_meta`（上下文/最大输出/输入输出模态/能力） |
| 模型能力 | 输入模态 `input_modalities`（text/image）+ 输出模态 `output_modalities`（text/image/video）双维度；实测优先、无实测回落声明 |
| 媒体探测 | 设置页②选中模型参数就地「图片实测」（内联/外链/输出能力三徽标），结果落 `model_meta.media` |
| 生成验证 | 「生成验证」图/视频双腿实测，`services/generation` 单一出口，结果落 `model_meta.last_probe` |
| 模型切换弹窗 | `ModelSwitchModal` 独立切换弹框，DRY 唯一写链 `configApi.switchCurrentModel` |
| 调优配置 | 36 个 tuning 键（LLM 语义/网络/并发/Agent/裁剪/压缩/流/任务/HITL/内容，9 子组），前端自动出现调优 Tab |
| 配置运维台 | 配置文件路径展示、一键打开目录、在线查看、检测配置 |
| Provider 动态参数 | `provider_param_types` 透传 + 白名单校验 + 动态落盘 |

### 6.8 历史会话

| 能力 | 实现 |
|------|------|
| 历史切换 | 跨会话切换，列表 + 搜索 |
| 标题自动生成 | 消息首轮自动生成会话标题 |
| 会话持久化 | `useChatPersistence` + 后端 message_service 写入 chat_history.db |

### 6.9 视觉设计系统

| 能力 | 实现 |
|------|------|
| 视觉令牌 | `theme/tokens.ts` 集中设计变量 |
| 步骤配色 | `utils/stepStyles.ts` + `theme/Colors` 映射各状态（含 HITL 呼吸边框动画） |
| 状态徽章 | TopbarStats / TaskInfoBar 实时展示运行计数 |

### 6.10 工程化与测试

| 能力 | 实现 |
|------|------|
| 单元测试 | Vitest（`frontend/src/tests/`） |
| E2E | Playwright 真实浏览器 + 真实后端（`frontend/e2e_case/`，公共库 `e2e_front_lib/`） |
| 质量门禁 | `npm run check`（lint + format:check），提交前必跑 |

### 6.11 附件与媒体链路

| 能力 | 实现 |
|------|------|
| 附件采集 | `app/attachments`（`attachment_service` 归属/容量、`extract` 文本抽取、`local_import` 同机路径导入、`collect` 产物回传） |
| 引用解析 | `services/refs`（`resolver` 引用身份、`budget`/`clip` 预算闸门、`limits` 上限、`notice` 提示、`pipeline`/`render` 渲染） |
| 文件抽屉 | 三入口合门为唯一「附件」按钮；`Files` 页 + `file_browse` 自研浏览器（盘符/目录树/路径栏，同机只传路径 0 传输） |
| 素材台账 | `material_packs` + scope/promote/最近用过/收藏/预览 |
| 图片传输 | 内联（base64，超限压缩或退化为文字说明）与外链（`remote_url_passthrough`）双通道，由 `media` 配置组控制 |
| 能力判定 | 输入看 `input_modalities` + 实测 `model_meta.media`（结论分级：内联/外链/输出能力） |

### 6.12 输出模态生成验证

| 能力 | 实现 |
|------|------|
| 生成出口 | `services/generation/generation_client`（`generate_image` / `generate_video` 提交 + 轮询），生成端点禁直连 httpx |
| 双腿实测 | 设置页「生成验证」按输出模态分组跑图/视频腿，结果落 `model_meta.last_probe`（验证回执常驻） |
| 结论词 | `REJECT_STATUS` 单源；401/403 单列 `paid_model_required`；未定原因贴验证按钮右侧 |

---

## 七、配置文件说明

### 7.1 配置文件位置

**配置文件目录**：项目根 `config/`（即 `config/` 目录）。

| 文件/目录 | 说明 |
|------|------|
| `config/` | 配置文件目录（位于项目根，已被 Git 忽略，含密钥不入库） |
| `config/config.yaml` | 系统唯一生效的主配置 |
| `config/config.yaml.backup_*` | 历史自动备份（修前备份，勿删勿改） |
| `backend/config.yaml.example` | 配置模板，首次使用时复制到 `config/config.yaml` 后填写 |

**加载规则**：默认加载路径为项目根下 `config/config.yaml`，可用环境变量 `OMNIAGENT_CONFIG_PATH` 覆盖。配置文件缺失时后端会报错并提示手动创建该文件（也可在前端设置页生成）。**保存后立即生效，无需重启**：`get_config()` 每次调用按文件 mtime 检测，文件变化自动重读，下一工具/LLM 调用即用新值。

### 7.1.1 项目规则文件（OmniAgent.md）位置

`project_context.py` 读取**项目根目录下的 `OmniAgent.md`**（项目规则文件）注入 system prompt 的【项目上下文】：

| 项 | 规则 |
|----|------|
| 文件名 | `OmniAgent.md`（固定，`project_context.py` 中 `CONTEXT_FILE = "OmniAgent.md"`） |
| 位置 | **项目根目录** = `get_project_root()`（`workspace.project_root` 配置值） |
| 未配置 `workspace.project_root` | 回退用户主目录 `Path.home()` |
| 当前配置值 | `config/config.yaml` → `workspace.project_root: E:\test_dir`，即应为 `E:\test_dir\OmniAgent.md` |
| 注入上限 | `tuning.content.project_context_max_chars`（10000 字符，超限截断；`app/constants.py` 仅保留 fallback 默认值） |
| 用途 | 项目规则说明，LLM 执行任务时知晓项目约定 |

> 说明：该文件为**可选的**项目规则注入，不存在时 `_get_project_context()` 返回空串（忽略），不影响系统正常运行。

### 7.2 配置节总览

| 配置节 | 作用 |
|--------|------|
| `ai` | AI 模型与 Provider（多厂商 OpenAI 兼容 API，含 model_ref 单源、model_meta 能力/探测回执） |
| `workspace` | 工作区（project_root、allowed_dirs） |
| `agent` | Agent 参数（max_steps） |
| `media` | 媒体附件（内联上限、压缩、外链直传、探测图源） |
| `appearance` | 前端渲染（step_render 四开关：思考排版/推理内容/Content/Diff） |
| `llm` | LLM 采样与上下文兜底（sampling 6 键、context_length_default） |
| `network` | 网络（cors_origins 跨域白名单，系统组展示） |
| `app` | 应用参数（language、theme） |
| `logging` | 日志级别与轮转（level、debug、max_file_size、backup_count） |
| `security` | 安全体系（`security.system.*` 硬拦开关 / `security.hitl.*` 人工确认与只读白名单 / `security.trust.ttl_days`） |
| `sandbox` | 沙箱预检（工具执行前资源约束） |
| `tuning` | 调优参数（43 键，9 子组 + 3 直属键：LLM 语义/网络/并发/后台前台命令/Agent/裁剪/压缩/流任务/HITL/内容） |
| `system` | 系统（chat_retention_days 对话历史保留天数，0=不清理） |
| `tool_websearch_Tavily_key` | 顶层键：Web搜索 Tavily 密钥（env `TAVILY_API_KEY` 覆盖；留空不启用 Tavily 源，系统组「工具」小节展示） |
| `tool_websearch_parallel_merge` | 顶层键：Web搜索并行合并开关（bool 默认开；开=前3家 exa/tavily/parallel 并发+串行尾兜底，关=回退原串行链；热读即时生效） |

### 7.3 `ai` — 模型与 Provider

顶层键：

| 键 | 说明 |
|----|------|
| `ai.model_ref` | 当前选中模型的引用（`{provider, model}` 字典结构，单源真相；切换不落盘改纯前端焦点） |

每个 Provider 以键名（如 `opencode`、`qiniu`、`zhipuai`）作为一级键，可配置任意多个：

| 键 | 说明 |
|----|------|
| `api_base` | OpenAI 兼容 API 地址 |
| `api_key` | API 密钥 |
| `label` | Provider 显示名称（可编辑） |
| `models` | 可用模型列表（字符串数组） |
| `model_params` | 按模型的补充参数（见下方结构说明） |
| `model_meta` | 按模型的元数据：`context_length` / `max_output_length` / `input_modalities` / `output_modalities` / `supported_parameters` / `supported_features` / `param_options` / `media`（媒体探测）/ `last_probe`（验证回执） |
| `timeout` | 请求超时（秒），默认 60；0 为合法值（无超时） |
| `max_retries` | 失败重试次数，默认 3 |

`model_params` 为 **按模型名分组的 dict**，结构如下（解析逻辑见 `services/lifecycle/service.py::parse_model_params`）：

```yaml
model_params:
  kimi-k2.5-free:
    context_length: 262144  # 上下文窗口上限（tokens），LLM 侧覆盖；未配置时兜底 context_length_default
    reasoning_effort: low    # 其它键整体作为 extra_body 透传（如推理强度），支持任意键
```

**按模型配置**：`model_params.<模型名>` 下的每个键值对即为该模型的独立参数。不同模型可拥有不同参数集。

**null 值与摘除契约**：`null`/`false` **不是默认值**，而是**显式操作**——“从请求体中移除该默认键”。如上游拒收 `chat_template_kwargs`，配置 `chat_template_kwargs: null` 即可摘除，无需改代码（RFC 7396 merge-patch 同语义）。

**手动添加参数**：
- **设置页面**：模型 Tab → ② 参数区 → **+ 添加参数**，勾选常用参数或自定义输入，确认即生效，无需重启。
- **直接编辑文件**：改 `<包目录>\config\config.yaml`（不是 `.example`），改完后保存即热重载；改坏了可用 `config.yaml.backup.1` ~ `.5` 回滚。

**常见参数**：`temperature`（0.0~2.0）、`max_tokens`、`top_p`（0.0~1.0）、`frequency_penalty`（-2.0~2.0）、`presence_penalty`（-2.0~2.0）、`reasoning_effort`（low/medium/high，仅推理模型）、`seed`、`context_length`（1000~900000）、`chat_template_kwargs`（JSON 对象，如 `{"enable_thinking":true}`）。

`model_meta.param_options` 为 **按模型名分组的参数模板选项**（P1-P8 实现，三层解析：model_meta.param_options > provider 级 param_options > 代码兜底），结构如下：

```yaml
model_meta:
  glm-4.7-flash:
    param_options:
      reasoning_effort: [low, medium, high]   # 候选值列表，前端 ParamOptionsModal 管理
```

### 7.4 `workspace` + `agent` + `app` — 应用配置

**`workspace`** — 工作区：

| 键 | 说明 |
|----|------|
| `workspace.project_root` | 项目根 = tool 工作区；留空回退用户主目录 |
| `workspace.allowed_dirs` | 项目根之外额外授权的工作目录列表 |

**`agent`** — Agent 参数：

| 键 | 说明 |
|----|------|
| `agent.max_steps` | 单任务最大对话轮数/循环门限（默认 10000，消费点 `react_loop`）；历史保留轮数已迁 `tuning.trim.max_rounds` |

**`app`** — 应用外观：

| 键 | 说明 |
|----|------|
| `app.language` | 界面语言（`zh-CN` / `en-US`） |
| `app.theme` | 主题（`light` / `dark`，只读） |

### 7.5 `logging` — 日志配置

| 键 | 说明 |
|----|------|
| `logging.level` | 日志级别，一个值两种用法：后端控制台（黑窗口）只显示「等于该级别」的日志；日志文件按常规方式记录「该级别及以上」 |
| `logging.debug` | 调试模式（true/false）；true 时日志强制 DEBUG（仅文件，控制台仍按 `logging.level` 精确显示）、日志/文件落盘在 `backend/files/`+`backend/logs/`，false 落到用户级目录 |
| `logging.max_file_size` | 单日志文件大小上限（字节，需重启） |
| `logging.backup_count` | 轮转保留文件数（需重启） |

### 7.6 `security` — 安全配置

**准入控制（在设置页「前端」组展示，键名前缀仍为 `security.*`）**

| 键 | 说明 |
|----|------|
| `security.access_token` | 访问口令。**只能在服务端本机设置**；白名单设备只是免口令登录，不能改口令 |
| `security.access_token_allowlist` | 免口令 IP/CIDR 白名单，逗号或分号分隔。**白名单内等于无鉴权**（可读全部明文密钥），只应放可信网段 |

**系统段（设置页「安全」组，硬拦开关，无条件受危险底线约束）**

| 键 | 说明 |
|----|------|
| `security.system.enabled` | 安全模块总闸（关=路径/命令权限判定放行，参数初查仍生效） |
| `security.system.confirm_dangerous_ops` | 保存设置时二次确认（仅 UX，与后端拦截无关） |
| `security.system.forbidden_system_path_block` | 禁区系统目录拦截（磁盘根/系统保护目录） |
| `security.system.forbidden_non_system_path_block` | 禁区非系统目录拦截（代码库目录等） |
| `security.system.white_list_block` | 白名单外路径拦截 |
| `security.system.shell_danger_block` | bash 危险命令拦截 |
| `security.system.shell_risk_block` | bash 风险命令拦截 |

**HITL 人工确认段**

| 键 | 说明 |
|----|------|
| `security.hitl.enabled` | 人工确认总开关（关=免确认，但删根/系统目录等硬防线仍生效） |
| `security.hitl.write_confirm` | 写操作确认 |
| `security.hitl.delete_confirm` | 删除操作确认 |
| `security.hitl.dual_path_confirm` | 双路径（copy/move 等）操作确认 |
| `security.hitl.shell_path_confirm` | shell 命令内路径确认 |
| `security.hitl.auto_confirm_delay` | 自动确认倒计时（秒） |
| `security.hitl.timeout` | 人工确认超时（秒） |
| `security.hitl.shell_readonly_prefixes` | 只读命令免确认白名单（留空回退内置清单） |

**信任段**

| 键 | 说明 |
|----|------|
| `security.trust.ttl_days` | 会话信任有效期（天，默认 90） |

> 2026-10-18 起键名按前缀分命名空间（`security.system.*` / `security.hitl.*` / `security.trust.*`），禁旧键别名。旧版 `security.enabled`/`confirmDangerousOps`/`auto_confirm_delay`/`hitl_timeout` 已迁移。
> 2026-09-21 清理：旧版 `contentFilterEnabled` / `contentFilterLevel` / `whitelistEnabled` / `commandWhitelist` / `commandBlacklist` / `maxFileSize` / `strict_mode` 等 dead keys 已移除。

#### 7.6.1 请求方向（客户端 → 后端）：谁能免口令进（⚠️ 必读）

服务绑 `0.0.0.0` 是多机部署硬前提，因此**来源 IP 判定直接决定谁能免口令进**。后端只读 `request.client.host`，不自行解析 `X-Forwarded-For`（XFF 解析交由 uvicorn 的 `ProxyHeadersMiddleware`）。

| `--forwarded-allow-ips` | 含义 | 风险 |
|---|---|---|
| `127.0.0.1`（**默认**） | 只信任本机反代提交的 XFF | ✅ 安全。远程客户端伪造 XFF 改不了 `client.host` |
| 具体 IP 列表 | 只信任这些反代 | ✅ 安全 |
| `*` | **信任任意来源的 XFF** | ❌ **危险** |

**`*` 的危害**：任何客户端发一个 `X-Forwarded-For: 127.0.0.1` 就能让 `request.client.host` 变成 `127.0.0.1` → 被判为本机 → **免口令访问全部接口**（含读取所有 Provider 明文密钥、修改/更换访问口令）。

**本项目的三道防线**（`run_server.py` 已显式传参，不再依赖 uvicorn 隐式默认值）：

1. **显式参数**：`run_server.py` 新增 `--forwarded-allow-ips`，默认 `127.0.0.1`，部署者能看见、能改对
2. **启动告警**：传 `*` 时启动即打印醒目警告（不阻止启动，但让风险可见）
3. **应用层 fail-closed**：`deps._forwarded_allow_ips_all()` 检测到注入值为 `*` 时，**取消回环豁免**（`_is_trusted_localhost` 恒 False），一律要求口令。因为此时应用层已无法区分"真回环"与"伪造的 127.0.0.1"，只能选择更严的一侧。

> ⚠️ 已知边界：第 3 道防线依赖 `_forwarded_allow_ips` 模块变量，**只由 `run_server.py` 注入**。改用 `python -m uvicorn app.main:app --forwarded-allow-ips '*'` 等不经 `run_server.py` 的方式启动时注入不发生 → 应用层误判为"非 `*` 模式"而放行回环，伪造 XFF 即可免口令。应用启动时 `deps.warn_startup_checks()` 会对"未收到注入"打 WARNING 告警。
>
> 该检测的取舍：`*` 模式下**本机也无法设置/更换访问口令**（同一判据 `can_set_access_token`），首次部署需改用环境变量 `OMNIAGENT_ACCESS_TOKEN` 或配置文件 `security.access_token` 后重启。
>
> **正确做法**：确需在反代后运行时，只列该反代的 IP，例如 `--forwarded-allow-ips 192.168.1.10`；不要图省事填 `*`。且须经 `run_server.py` 启动。
>
> 本节只管**请求方向**（客户端 → 后端）的安全：谁能免口令进。经反代部署时响应方向另有硬要求 —— SSE 必须关闭代理缓冲，否则流式不下发 → 见 [7.6.2](#762-响应方向后端-客户端sse-必须关闭缓冲-必读)。

#### 7.6.2 响应方向（后端 → 客户端）：SSE 必须关闭缓冲（⚠️ 必读）

前端 REST 与 SSE 走**同一相对路径** `/api/v1`（`[75]` BUG-6 修复，见 `client.ts::getApiBaseUrl`）：未设 `VITE_API_BASE_URL` 时返回空串，由 **Vite proxy（开发）/ Nginx 反代（生产）** 转发到后端。生产静态托管不跑 Vite，必须由 Nginx 承担转发。

**Nginx 默认会缓冲响应**，SSE 事件被攒在代理侧不下发，前端表现为「流式卡住不出字」或「消息成批一次跳出」。开发期用 Vite proxy 不会出现（自动 flush），**只在生产暴露**。

```nginx
location /api/ {
    proxy_pass         http://127.0.0.1:8000;
    proxy_http_version 1.1;

    # SSE 必需三项
    proxy_set_header   Connection '';      # 保持长连接
    proxy_buffering    off;               # 关闭响应缓冲（否则流式被攒住）
    proxy_cache        off;

    # 长耗时：SSE 断线重连/长任务
    proxy_read_timeout 3600s;
}
```

| 项 | 不配的后果 |
|---|---|
| `proxy_buffering off` | **流式消息不下发**（最常见故障） |
| `Connection ''` + HTTP/1.1 | 连接被代理复用/断开，重连频繁 |
| `proxy_read_timeout` | 默认 60s，长任务中途被切断 |

> 前后端不同源且无反代时，改为设 `VITE_API_BASE_URL=http://<后端地址>:8100` 显式直连（此时需后端 CORS 白名单含前端来源，见 `backend/app/constants.py` `DEFAULT_CORS_ORIGINS`）。

#### 7.6.3 部署形态：只支持单 worker，禁止多进程共享同一 DB（⚠️ 必读）

生命周期事件（任务起停/状态/HITL 信封）的全局单调 `id` 由进程内计数器分配、启动时播种自 DB 最大值（`event_bus.start_persistence` → `lifecycle_journal.max_id`），落库用 `INSERT OR IGNORE` 防重复投递。**同一程序起多个 worker 进程共享同一 DB 时，各进程会播种到同一 max_id 后并行自增、id 撞号，后写入的事件被静默忽略而丢失**（前端凭游标续传会跳过该事件）。

- **只以单 worker 部署**：`run_server.py` 编程式启动 uvicorn，未传 `workers` 参数即单进程；不要用 `--workers N`、`WEB_CONCURRENCY`、`UVICORN_WORKERS`、`GUNICORN_WORKERS`、`WORKERS` 等把 worker 数设为 >1，也不要双击/多开两个实例指向同一数据目录。
- **启动期 fail-fast**：`event_bus.assert_single_worker()` 在持久通道启动前检查上述环境变量，任一 >1 直接抛 `RuntimeError` 拒绝启动（把口头约束升级为可检测断言）。
- **落库告警兜底**：`lifecycle_journal.append` 检查 `rowcount`，`INSERT OR IGNORE` 未插入（重复 id/撞号）时记 WARNING 日志 `[Lifecycle] 事件未落库...`，不再静默丢事件；日志出现该告警即说明部署形态违规或 id 异常，须按单 worker 排查。
- 多进程部署须先改由 DB 分配 id（独立高水位/自增），当前版本不支持，禁止以多 worker 扩容。

### 7.7 `tuning` — 调优参数（43 键，9 子组 + 3 直属键）

| 子组 | 键前缀 | 数量 | 说明 |
|------|--------|------|------|
| LLM 语义参数 | `tuning.llm.` | 5 | tool_choice, stream_max_retries, response_fallback, response_retries, stream_options |
| LLM 网络/超时/连接池 | `tuning.llm_net.` | 7 | read_timeout, connect_timeout, write_timeout, pool_timeout, max_connections, max_keepalive, stream_total_timeout |
| 并发配额 | `tuning.concurrency.` | 4 | soft_pool_wait_timeout, shell_max_processes, task_hub_global_max, task_hub_kind_max |
| 后台/前台命令输出与保留（tuning 直属键） | `tuning.shell_*` | 3 | shell_bg_max_output_mb, shell_bg_result_retain_hours, shell_fg_max_output_mb |
| Agent 循环参数 | `tuning.agent.` | 2 | max_chunks_without_promote, disabled_tools |
| 裁剪 | `tuning.trim.` | 5 | max_rounds, trigger_ratio, compaction_buffer, keep_recent_rounds, tools_token_reserve |
| 压缩 | `tuning.compaction.` | 4 | start_enabled, start_limit_ratio, summary_feed_max_chars, keep_tail |
| 前后端之间的流/任务/缓存 | `tuning.live_front.` | 5 | heartbeat_interval, task_timeout_hours, tool_cache_ttl, max_cache_size, journal_retention_days |
| 人工确认 | `tuning.hitl.` | 5 | hitl_confirm_lead, bypass_auto_lead, hitl_min_confirm_timeout, max_pending_confirmations, pause_auto_resume_timeout |
| 内容截断 | `tuning.content.` | 3 | project_context_max_chars, action_log_result_max_chars, temp_history_char_limit |

> `temperature`/`max_tokens` 等采样参数已迁顶层 `llm.sampling.*`（通用组）；`cors_origins` 已迁顶层 `network.cors_origins`（系统组）。
> 调优参数消费方分散在 `base_service.py`（LLM 超时/重试）、`client_sdk.py`（连接池）、`stream_orchestrator.py`（心跳/任务超时）、`llm_call.py`（LLM 语义参数）、`shell_engine.py`（Shell 池槽位）、`message_builder.py`（裁剪/压缩）等 16 个文件中，从 `constants.py` 硬编码迁移至配置驱动。前端设置页自动出现「调优」Tab（9 子组分块渲染）。

### 7.8 `sandbox` — 沙箱预检

| 键 | 说明 |
|----|------|
| `sandbox.enabled` | 总开关；false=完全关闭预检 |
| `sandbox.backend` | 后端实现键（当前唯一 `job_object`） |
| `sandbox.max_concurrent_sandboxes` | 并发预检上限 |
| `sandbox.max_workspace_mb` | 工作区大小上限，超限转 HITL 强确认 |
| `sandbox.max_shadow_mb` | 影子副本单文件上限 |
| `sandbox.process_memory_limit_mb` | Job Object 进程树内存上限 |
| `sandbox.default_timeout_sec` | 预检默认超时（秒） |
| `sandbox.max_timeout_sec` | 预检硬上限（秒） |

### 7.9 环境变量覆盖

| 环境变量 | 覆盖项 |
|----------|--------|
| `{PROVIDER}_API_KEY`（如 `AGNES_API_KEY`） | `ai.<provider>.api_key` |
| `AI_PROVIDER` | `ai.model_ref.provider` |
| `TAVILY_API_KEY` | `tool_websearch_Tavily_key`（Web搜索 Tavily 密钥，优先于配置文件） |
| `LOG_LEVEL` | `logging.level` |
| `OMNIAGENT_CONFIG_PATH` | 配置文件路径 |
| `CORS_ORIGINS` | `network.cors_origins`（CORS 跨域，逗号分隔） |
| `OMNIAGENT_ACCESS_TOKEN` | `security.access_token`（访问口令，优先于配置文件） |
| `OMNIAGENT_ACCESS_TOKEN_ALLOWLIST` | `security.access_token_allowlist`（免口令白名单，逗号/分号分隔） |
| `OMNIAGENT_REQUIRE_AUTH` | 设为 `0`/`false` 显式关闭鉴权（**仅本机开发/测试**，生产不得设置） |
| `OMNIAGENT_ENABLE_API_DOCS` | 设为 `1` 开启 `/docs` `/redoc` `/openapi.json`（**默认关闭**，多机部署下别开） |
| `FORWARDED_ALLOW_IPS` | uvicorn 信任哪些对端的 XFF。**默认 `127.0.0.1`；填 `*` 会导致回环豁免失效**（见 7.6.1） |

### 7.10 修改生效方式

保存 `config.yaml` 后立即生效，**无需重启**：`get_config()` 每次调用按文件 mtime 检测，文件变化自动重读，下一工具/LLM 调用即用新值。也可在前端设置页修改（写回 config.yaml 并自动重载）。

---

## 八、E2E 测试架构

E2E（端到端）用**真实环境**模拟真实用户操作，验证系统全链路：真实后端 + 真实 LLM + 真实工具 + 真实 SQLite + 真实浏览器。目的不是"跑通脚本"，而是**发现问题**。

配套文档与仓库：

| 资产 | 位置 |
|------|------|
| 后端执行手册（用例/铁律/数据结构，v2.20） | `doc-测试规范/[1]全链路E2E测试手册-小健-2026-05-23.md` |
| 前端执行手册（Playwright 隔离测试） | `doc-测试规范/[3]前端Playwright E2E隔离测试实操手册-小欧-2026-11-16.md` |
| 后端核心 helper（所有通用逻辑） | `backend/e2etests/e2emodel/e2e_helpers.py` |
| 后端 case 模板（四类） | `backend/e2etests/e2emodel/model-test_e2e_0*.py` |
| 前端 E2E 公共库（POM/进程/诊断） | `frontend/e2e_front_lib/` |
| 前端 UI 全链路用例（断线重连） | `frontend/e2e_case/fre2e_01_reconnect_ui.spec.ts` |

### 8.1 总则与铁律

| 铁律 | 说明 |
|------|------|
| 禁止 Mock | 一律真实后端 + 真实 LLM + 真实工具 + 真实 SQLite，能看到什么测什么 |
| 一次只跑一个 | 写完一个跑通验证后再写下一个；执行时一次一个 case，严禁批量 |
| 测试代码不入提交 | 严禁 commit 任何测试相关的代码文件（按仓库提交规范） |
| 通用逻辑只进公共库 | 逻辑严禁散落 case 脚本（详见 8.5.1） |
| 失败不得跳过 | 任何 FAIL 都要闭环：定位 → 修复 → 复测，禁止跳过 |

### 8.2 测试资产目录

**后端**（`backend/e2etests/`）：

```
backend/e2etests/
├── e2emodel/                              # 后端 E2E 公共库
│   ├── e2e_helpers.py                     #  全部通用逻辑（计时/SSE解析/DB校验/日志检查/测试记录）
│   ├── conftest.py                        #  pytest fixtures
│   └── model-test_e2e_0*.py              #  四类 case 模板（A无工具/B单工具/C多步/D数据持久化）
├── test_e2e_*.py                          # 实际 case（P0-P5/PAR/重连 ）+ com-* 
└── reports/                               # 报告输出（按需生成）
```

> 总手册《全链路E2E测试手册》已迁至 `doc-测试规范/`（见 8.1 配套文档表），本目录只留用例与公共库。

**后端执行落盘**（`backend/` 下）：

| 目录 | 内容 |
|------|------|
| `backend/tests/output/` | 执行 stdout/stderr 文本 + junitxml 结果（`XXX_stdout.txt` / `XXX_stderr.txt` / `XXX_result.xml`） |
| `backend/logs/` | 后端运行日志 `app_YYYY-MM-DD.log`（按日轮转） |
| `backend/logs/prompt-logs/` | Prompt 日志（prompt_*.json） |

**前端**（`frontend/` 下）：

```
frontend/
├── e2e_front_lib/                        # 前端 E2E 公共库（唯一来源，case 一律 import 此）
│   ├── index.ts                          #  统一出口（process + stream-diag + chat-page + normal-chat）
│   ├── process.ts                        #  killPort/startProxyServer/startDevServer/waitPortUp/Down
│   ├── stream-diag.ts                    #  attachStreamDiag/printDiag/日志基线/run-on 检测
│   ├── chat-page.ts                      #  ChatPage POM（六方法）
│   └── normal-chat.ts                    #  普通会话封装（日常/天气/股票/目录分析等）
└── e2e_case/                             # 前端 E2E 用例（fre2e_*.spec.ts）
    ├── api-proxy.ts                      #  页面 API 代理 B（:9000→:8100，SSE 直连）
    ├── e2e.config.ts / vite.e2e.config.ts#  Playwright / vite 测试配置
    └── fre2e_0*.spec.ts                  #  实际用例（断线重连/天气/股票/目录/历史切换/时钟/量化/模型参数模板）
```

**测试记录（日记）**（仓库根 `notes/`）：

| 目录/文件 | 内容 |
|-----------|------|
| `notes/测试记录-{test_id}-{日期}.md` | 每条 case 的测试记录（write_test_record 自动追加，见 8.8） |

### 8.3 库代码文件与核心功能

**后端 `e2e_helpers.py` 核心函数分组**（case 只调这些，不重复实现）：

| 函数 | 职责 |
|------|------|
| `register_pending_record` / `write_test_record` / `write_test_marker` / `verify_test_record_exists` | 测试记录（日记）写入与校验（见 8.8） |
| `ensure_backend_ready` | 第 1 步后端健康检查 |
| `send_chat` / `start_chat_stream_async` | POST /chat/stream → 收 SSE → 规整解析（返回值见 8.5.4） |
| `assert_stream_ended` | SSE 终止判定（completed/failed/cancelled/error/中断） |
| `check_db` | 三表（session/messages/steps）完整性 + step 字段校验（内置重试 8×2s） |
| `verify_consistency` / `verify_db_prompt_consistency` / `verify_db_steps_data_completeness` | SSE vs DB 一致性 |
| `verify_steps` | 步骤编号递增 + observation 存在性 |
| `verify_db_tool_usage` | 工具调用落库唯一校验入口（协议变更单点维护） |
| `check_logs` | ERROR/traceback 扫描（按本轮基线，防历史遗留误报） |
| `print_report` | PASS/FAIL 报告打印 |
| `cleanup` | 用例后清理生成文件 |

**前端 `e2e_front_lib/` 导出功能**（由 `index.ts` 统一导出）：

| 模块 | 导出 | 职责 |
|------|------|------|
| `process.ts` | `killPort` / `startProxyServer` / `startDevServer` / `waitPortUp` / `waitPortDown` | 进程/端口控制（Windows PowerShell） |
| `stream-diag.ts` | `attachStreamDiag` / `printDiag` / `logBaseOf` / `readLogSince` / `getTodayLogPath` / `hasAdjacentDup` | SSE 诊断挂载、日志基线对账、run-on 检测 |
| `chat-page.ts` | `ChatPage` | 页面对象（gotoChat/sendPrompt/waitReceiving/waitGreenDot/waitDone/getFinalText） |
| `normal-chat.ts` | `NormalChat` | 普通会话封装（日常/天气/股票/目录分析等） |

### 8.4 后端 E2E：环境与执行流程（4 步）

**第 1 步：重启后端（每次测试前必做）**：

| 操作 | 命令 |
|------|------|
| 杀 8100 旧进程 | `netstat -ano` 查 `:8100` 的 PID → `taskkill /F /PID <PID>` |
| 独立窗口启动 | `Start-Process powershell -ArgumentList "-NoExit","-Command","cd 'backend'; python -m uvicorn app.main:app --reload --reload-dir app --host 0.0.0.0 --port 8100" -WindowStyle Normal` |
| 验证就绪 | `Invoke-RestMethod http://127.0.0.1:8100/api/v1/health` 返回 `healthy` |

后端必须用**独立 PowerShell 窗口**启动（不走 OpenCode 的 bash 工具，避免日志混扰）；必须 `--reload`，修 Bug 后热重载免重启。

**第 2 步：编写用例**：一次只写一个（编写规范见 8.5）。

**第 3 步：执行脚本**：真实 LLM 单次调用常超 120s，**必须 `subprocess.Popen` 后台跑**（命令行直接 pytest 会被 bash 工具 120s 强杀整棵进程树，pytest 自身 timeout=3000 来不及生效）：

```
python -c "import subprocess; p=subprocess.Popen(['python','-m','pytest','e2etests/XXX.py','-x','--tb=long','-v','--timeout=2900','--junitxml=tests/output/YYY_result.xml'],stdout=open('tests/output/YYY_stdout.txt','w'),stderr=open('tests/output/YYY_stderr.txt','w'),cwd='backend'); print('PID:',p.pid)"
```

此后：轮询 Popen 的 PID 是否存活 → 读 `YYY_stdout.txt` / `YYY_stderr.txt` → 查 `YYY_result.xml`。**严禁再给启动脚本另设超时**。

**第 4 步：手动检查（3 项全过才算完成，检查结果追加到测试记录尾部才进下一个 case）**：

| 验证项 | 检查内容 |
|--------|---------|
| ① 代码错误/异常（最高优先级） | 日志 traceback/ERROR、SSE error 事件 → 有则立即停，走修复 |
| ② 调用链分析 | 工具选择/顺序、LLM 调用次数是否合理，输出 `[CALL CHAIN]` |
| ③ 参数正确性 | tool_params 中路径/关键词是否正确 |

### 8.4.1 铁律：清场只按端口杀，严禁按进程名批量杀

> 2026-10-05 小欧 新增（北京老陈裁定）。本节为**红线**，违反会连带杀死无关服务。

**禁止**（按进程名批量杀）：

```powershell
# ❌ 严禁：会杀死本机所有 node 进程
Get-Process -Name "node" -ErrorAction SilentlyContinue | Stop-Process -Force
# ❌ 严禁：会杀死本机所有 python 进程（含其他项目的解释器/服务）
Get-Process -Name "python*" -ErrorAction SilentlyContinue | Stop-Process -Force
# ❌ 严禁：等价批量杀
taskkill /F /IM node.exe
```

**真实事故（2026-10-05 实测）**：清场时误用 `Stop-Process -Name "node"`，
把三类进程一起杀掉——①前端 vite dev `:5173`；②E2E 后端代理 `:9000`；
③**OpenCode 自身的 Web UI `:3080`（它也是 node 进程）**，导致 AI 会话界面弹出「网络链接失效」。
现象极具迷惑性：vite 日志**无任何报错**、`vite-dev.err.log` 长度 0、进程数秒后凭空消失，
看起来像「服务自己崩了」，实为被外部批量清场误杀。

**正确做法（唯一允许的两种）**：

```powershell
# ✅ 方式一（推荐）：PowerShell 按端口精确杀，可重复执行、无竞态
Get-NetTCPConnection -LocalPort 8100 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }

# ✅ 方式二：先查 PID 再杀（需人工核对 PID 归属，勿复制粘贴盲用）
netstat -ano | findstr :8100
taskkill /F /PID <上一步确认的PID>
```

**本项目端口对照表**（清场时务必对号入座，勿按进程名猜）：

| 端口 | 进程 | 能否杀 |
|------|------|--------|
| 5173 | 前端 vite dev（长驻页面服务） | 仅前端 E2E 断流 case 需要，且优先复用不杀 |
| 8100 | 后端 uvicorn（`--reload` 双进程；env `BACKEND_PORT` 可覆盖） | 可杀，须连父进程一起（见下方提醒） |
| 9000 | E2E 后端代理 `api-proxy.ts` | 可杀，断流 case 专用手段 |
| 3080 | **OpenCode Web UI（非本项目）** | **严禁杀** |

**`--reload` 双进程提醒**：后端 `--reload` 会派生父子两进程，只杀监听 8100 的子进程，
父进程会立刻拉起新的；须 `Get-NetTCPConnection -LocalPort 8100 -State Listen` 取全部
`OwningProcess` 一并杀掉（上面的写法已含此能力），再 `Start-Sleep 3` 等端口释放。

**代码侧已合规**：`frontend/e2e_front_lib/process.ts` 的 `killPort(port)` 走
`Get-NetTCPConnection -LocalPort` 精确杀，**不按进程名**，无需改动；本节仅约束**手工命令**。

**附：后台启动服务被工具链误杀的规避**（2026-10-05 实测）——用 AI 的 bash 工具
`Start-Process` / `Win32_Process.Create` 拉起的长驻服务，其进程树挂在工具的 job object 内，
工具调用结束会被 `ChildProcess.kill` 连带清理，表现为「启动成功、数秒后无声消失、日志零报错」。
需长驻的 vite / uvicorn 应走**独立 PowerShell 窗口**（如 8.4 第 1 步）或**计划任务**
（`schtasks /create` + `/run`，由 Task Scheduler 服务派生，完全脱离工具进程树）。

### 8.5 后端 E2E：case 编写（重点）

#### 8.5.1 职责分层（核心原则）

| 层 | 文件 | 职责 |
|----|------|------|
| 核心脚本 | `e2e_helpers.py` | 全部通用逻辑：计时、SSE 流接收与解析、DB 校验、日志检查、测试记录写入、PASS/FAIL 判定 |
| case 脚本 | `backend/e2etests/test_e2e_*.py` | 只做三件事：① 组装参数（用户输入/断言条件）② 调用核心函数 ③ 断言验证 |

**通用逻辑严禁散落 case 脚本**：历史教训——19 个 case 曾各自复制粘贴"取数块"，协议一变（action_tool→action）全部碎裂；现统一收敛到 `verify_db_tool_usage()` 等公共函数单点维护。

#### 8.5.2 模板选型（backend/e2etests/e2emodel/，复制改场景，不重写框架）

| 模板 | 适用场景 | 验证重点 |
|------|---------|---------|
| A — 无工具调用 | 自我介绍、问答 | 收到 final、无 error、DB 有记录 |
| B — 单工具调用 | 创建/读取文件 | SSE 含 action 事件 + tool_calls |
| C — 多步推理 | 先读文件再回复 | 多 step 记录 + observation 存在 |
| D — 数据持久化 | 目录列表等 | DB 三表完整 + steps 字段完整 |

#### 8.5.3 脚本骨架（结构固定，只改业务）

```
"""用例头注释（手册第4章）：编号/用户输入/前置数据/预期调用链/通过标准/失败标准 + 铁律"""
@pytest.mark.e2e_full_link
@pytest.mark.asyncio
async def test_e2e_p0_xx_xxx():
    test_start = datetime.now()
    passed = False; r = None; sid = None; db = {}; ci = []; si = []; lc = {"errors": [], "tracebacks": []}
    elapsed = 0.0; error_info = None
    user_input = "..."          # 真实用户语句，LLM 看到什么就发什么

    try:
        register_pending_record("E2E-P0-xx", "场景名", user_input, {}, {}, [], [], lc, False)
        assert ensure_backend_ready(), "后端未启动(手册6.1)"
        r = await send_chat(user_input)          # POST /chat/stream → 收 SSE → 解析
        sid = r["session_id"]; elapsed = r["total_time_ms"] / 1000.0

        assert_stream_ended(r)                   # 结束方式: completed/failed/cancelled/error/中断
        assert r["total_steps"] >= 2, "至少 start+final (MUST)"
        assert r["unique_step_numbers"] < 300, f"疑似死循环 (MUST)"

        db = check_db(sid)                       # 三表完整性 + step 字段
        assert db["session_exists"] and db["is_valid"], "(MUST)"
        assert db["has_user_message"] and db["has_assistant_message"], "(MUST)"
        assert len(db["step_field_issues"]) == 0, "(MUST)"

        ci = verify_consistency(r, sid)          # SSE vs DB 一致性
        assert len(ci) == 0, f"(MUST): {ci}"
        si = verify_steps(r, sid)                # 步骤编号递增 + observation
        assert len(si) == 0, f"{si}"

        lc = check_logs(test_start, sid)         # ERROR/traceback 扫描
        assert len(lc["errors"]) == 0, "(MUST)"
        assert len(lc["tracebacks"]) == 0, "(MUST)"

        print_report("E2E-P0-xx", "场景名", r, db, lc, ci, si, True, elapsed,
                     extra={"LLM calls": r["llm_call_count"], "SSE total": r["total_steps"]})
        passed = True
    except Exception as e:
        passed = False; error_info = f"{type(e).__name__}: {e}"; raise
    finally:
        write_test_record("E2E-P0-xx", "场景名", user_input,
                          r or {}, db, ci, si, lc, passed, elapsed, error_info=error_info)
```

#### 8.5.4 send_chat 返回值（写断言前必读）

| 字段 | 含义 | 断言用途 |
|------|------|---------|
| `session_id` | 本次会话 ID | 传给 check_db / verify_consistency |
| `total_steps` | SSE 事件总数（含 chunk） | 至少 start+final |
| `unique_step_numbers` | 唯一步号数 | `<300` 防死循环 |
| `has_error` | SSE 出现 error 事件 | 终态判定辅助 |
| `final_event.outcome` | 终态 completed/failed/cancelled | `assert_stream_ended` 依据（FinalStep 多态，失败不再发 error 事件） |
| `llm_call_count` | 真实 LLM 调用次数 = usage 事件数 | 调用链合理性 |
| `tool_calls` | 工具调用（action.tools[] 规整，**preview 已过滤**） | SSE vs DB 一致性 |
| `response_text` | 最后一轮非推理 chunk 拼接（空则回退 final.response） | 回复语义断言 |
| `total_time_ms` | 全程耗时 | 响应时间 SHOULD |

注意：`llm_call_count` 是 usage 事件数（每次 LLM 完成必带一个），**不是** `len(tool_calls)+1`（历史误区，批量工具会翻倍）；`preview=true` 的 action 是齿轮动画先行、不落库，send_chat 已跳过——防止 SSE=2×DB 一致性误判。

#### 8.5.5 断言分层落地

| 层 | 写法 | 语义 |
|----|------|------|
| MUST | `assert x, "msg (MUST)"` | 必验，失败即 FAIL |
| SHOULD | `if cond: assert ...` | 有偏差但可容忍（如 `session_records_found` 确认性检查） |
| MAY | `if cond: print(...)` | 仅记录，不判定（如回复含错误关键词） |

#### 8.5.6 失败处理闭环

| 类别 | 特征 | 归因路径 |
|------|------|---------|
| A 运行时 | 超时/死循环/SSE 断流丢事件 | 查后端日志 traceback 与 SSE 中断点 |
| B 数据不一致 | session/messages/steps 缺失或顺序错 | SSE vs DB 对比（verify_consistency 输出） |
| C 用例自身 | 断言条件写错/参数不对 | 复盘 USER_INPUT 与断言，修完复测 |

修复按 10 大规范，修复后必须复测同一 case，禁止跳过。

### 8.6 后端 E2E：运行特殊情况

| 特殊情况 | 说明与对策 |
|----------|-----------|
| bash 工具 120s 强杀进程树 | 见 8.4 第 3 步 `subprocess.Popen` 方案 |
| 数据库未隔离 | 复用系统库 `~/.omniagent/chat_history.db`，污染生产数据；用例不删 DB 记录（保留供复盘） |
| 独立测试配置 | 测试用 `E:\test_dir\test_config\config.yaml`（security.system.enabled=false），不改系统 `config/config.yaml` |
| 测试数据目录 | 读写统一在 `E:\test_dir\`；用例后清理生成文件（报告/zip/新文档） |
| 记录竞态 | 大任务 SSE 结束后后台仍在大体积写库，check_db 内置重试 8 次×2s，勿手动加 sleep |

### 8.7 前端 E2E：case 编写（重点）

前端 E2E = Playwright **真实浏览器**（chromium）+ 真实后端（:8100）+ 真实 LLM + 真实 SQLite。用例 `frontend/e2e_case/*.spec.ts`，公共库唯一来源 `frontend/e2e_front_lib/`。

#### 8.7.1 架构与断流原理（认识"进程分离"，写断线类 case 的前提）

| 角色 | 进程 | 职责 |
|------|------|------|
| 页面服务 A | vite dev `:5173`（hmr:false） | 永活服务页面，**全程不杀**（页面永不 reload） |
| 后端代理 B | `e2e_case/api-proxy.ts :9000→8100` | 页面 API/SSE 直连目标（`VITE_API_BASE_URL=http://localhost:9000/api/v1` 注入） |
| 后端 C | uvicorn `:8100` | 内存任务持有者，断流期间任务存活 |

断线 → 重连剧本：`killPort(9000)` 杀 B → 浏览器↔A(5173) 完好、仅 API 链路断，前端 fetch 收到**真实 TCP RST**（真·断线，页面不 reload）→ C 任务后台存活 → 重启 B → 前端退避 `GET /chat/stream/{task_id}?after_seq=lastSeqRef+1` 断点续传。

**为什么必须杀"浏览器直连的进程"**：若经 vite http-proxy 中转，上游 RST 会被代理静默吞掉挂起，前端无感（已实测断不掉）；杀 B = 浏览器直接 RST，fetch 才感知。

**为什么不用 `context.setOffline`**：只拦截新请求，无法中断已建立的 in-flight SSE 流（已实测无效）。

#### 8.7.2 三件套：POM / 进程 / 诊断（一律从 ../../e2e_front_lib 导入）

**页面对象 ChatPage（chat-page.ts，六方法）**：

| 方法 | 行为 |
|------|------|
| `gotoChat()` | 打开聊天首页 |
| `sendPrompt(text)` | 输入并发送（发送后 isReceiving=true，切"停止"按钮） |
| `waitReceiving(90_000)` | 等"停止"按钮 = 流已启动 |
| `waitGreenDot(90_000)` | 等思考帧绿圈 = 实质开流（非强制，等不到 catch） |
| `waitDone(300_000)` | 等"发送"按钮复现 = 流结束 |
| `getFinalText()` | 取页面终态正文 |

**进程/端口 process.ts**：`killPort(port)` 杀 Listen 进程；`startProxyServer(dir)` 起代理 B；`startDevServer(dir, args, env)` 起 npm dev（隐藏窗口，返回 PID）；`waitPortUp/Down(port)` 轮询就绪/释放。

**SSE 诊断 stream-diag.ts**：`attachStreamDiag(page)` 挂 /chat/stream REQ/RES/FAIL + 全 console + reload 探针，返回 `streamReqs/reconnectLogs/sseErrors/consoleAll/allFailed` 五数组；`printDiag(...)` 无条件打全量证据链；`logBaseOf/readLogSince` 日志基线与"本轮新增"读取；`getTodayLogPath(dir)` 当日后端日志 `app_YYYY-MM-DD.log`；`hasAdjacentDup(text)` run-on 检测。

#### 8.7.3 脚本骨架（SOP，只改业务）

```
test.setTimeout(600_000);
const chat = new ChatPage(page);
const { streamReqs, reconnectLogs, sseErrors, consoleAll, allFailed } = attachStreamDiag(page);

// ① 环境就绪: killPort(9000)→waitPortDown→startProxyServer→waitPortUp; 5173 同理(起 vite.e2e.config)
// ② 本轮日志基线 logBase = logBaseOf(BLOG)   ← 只对账本次新增，防命中历史遗留
// ③ await chat.sendPrompt(真实用户语句)
// ④ await chat.waitReceiving(90_000)（失败先 printDiag 再 throw）
// ⑤ await chat.waitGreenDot(90_000)          // 非强制
// ⑥ 断流: killPort(9000) → waitPortDown      // 真进程断开
// ⑦ 断言前端进入重连: 轮询 reconnectLogs 含 "重连"（失败 printDiag + throw）
// ⑧ 恢复: startProxyServer → waitPortUp
// ⑨ await chat.waitDone(300_000)             // 恢复后流结束
// ⑩ 终态断言: expect(hasAdjacentDup(finalText)).toBe(false) + 正文长度
// ⑪ 后端日志对账: readLogSince(BLOG, logBase) 断言重连端点请求 after_seq>0
// ⑫ printDiag(...) 无条件打印全量诊断（供失败归因，不参与断言）
```

#### 8.7.4 关键机制详解

**① 日志对账防假通过（断线/重连类 case 必须）**：前端 console 出现"重连" ≠ 后端真收到重连。`logBaseOf` 记基线 → `readLogSince` 只读"本轮新增" → 断言补点日志 `重连请求接收...after_seq=(\d+)>0`。只对账本轮，防命中历史轮次遗留重连记录。

**② 真进程断流**：断流 = `killPort(9000)` 产生真实 TCP RST；恢复 = 重启 B + `waitPortUp` 轮询。禁 `setOffline`（无法断 in-flight SSE，已实测）。

**③ run-on 检测**：断点续传若重发事件，正文会二次拼接。`hasAdjacentDup` 逐行检测"行内相邻重复"（6~30 步长 3 的滑动窗口）；同一文本行内无换行的连续重复才是拼接特征，跨行重复（表格线/列表）不算。

**④ 诊断挂满+失败即打**：用例开头必 `attachStreamDiag`；任何一步失败先 `printDiag(streamReqs, reconnectLogs, sseErrors, consoleAll, 日志, allFailed)` 打印全量证据链再 throw。`[DIAG]` 输出不参与断言。

**⑤ 状态轮询禁 sleep**：等端口/按钮/console 就绪一律 `expect.poll`（500ms 间隔），断线感知等用带 deadline 的循环轮询；禁止固定 sleep 凑时序。

#### 8.7.5 运行方式

```
npx playwright test fre2e_01_reconnect_ui.spec.ts --headed --reporter=line   # 单 case
npm run test:e2e      # 整组（先 lint + format）
```

环境常量（`BACKEND_DIR/FRONTEND_DIR/BLOG`）收拢在 describe 顶部；Windows 专属——进程控制依赖 PowerShell，后端日志路径按日轮转，跨天运行须用当日路径。

### 8.8 测试记录（日记）

**目的**：每条 E2E case 的执行过程、诊断证据、结论沉淀为可追溯记录（日记），供复盘与回归依据。

| 项 | 规则 |
|----|------|
| 落盘位置 | 仓库根 `notes/测试记录-{test_id}-{日期}.md`（如 `notes/测试记录-E2E-P0-02-2026-09-19.md`） |
| 写入时机 | `finally` 中 `write_test_record(...)` 自动追加；`register_pending_record(...)` 先挂 pending 标记 |
| 校验 | `verify_test_record_exists()` 断言记录已落盘 |
| 状态标记 | `notes/.e2e_status/{test_id}.json`：防重复运行 / 记录挂起状态 |
| 内容结构 | 测试编号/场景名/用户输入/执行耗时/SSE 统计/DB 校验/一致性/日志错误/PASS-FAIL 结论/异常信息 |
| 4步手动检查 | 代码异常、调用链、参数正确性 3 项检查结果追加到记录尾部后，才进下一个 case |

---

## 九、开发环境和打包同源及Tauri发布环境说明

### 9.1 开发环境要求

| 依赖 | 版本 | 说明 |
|------|------|------|
| Python | ≥ 3.11 | 测试用 3.13 |
| Node.js | ≥ 18.x | — |
| npm | ≥ 9.0 | — |

> **虚拟环境建议**：Python 后端用虚拟环境隔离依赖，方便清理与复现（推荐）。
>
> **知识库重型栈独立环境（可选）**：知识库的多模态重型依赖（torch / transformers / 嵌入 / ASR / 视觉 / 说话人分离）体积大、版本敏感，**不装进主程序的全局解释器**，单独建 `backend\.venv-kb`（`--system-site-packages` 继承全局 base，venv 内安装不回写全局）。仅开发/调试知识库重型功能时需要；普通启动前后端用全局 Python 即可，无需此环境。模型权重放 `E:\AI-Models\`（见 9.6）。搭建步骤、实测验证与隔离边界详见《知识库子系统开发环境搭建方法》。主程序与知识库环境的完整归属对照见 9.7。

### 9.2 开发环境使用说明

后端和前端需**同时运行**，开**两个命令行窗口**。

---

**窗口 1 — 后端**（`cd backend`）：

**方式一（推荐，日常开发）：watchfiles 热重载**

```powershell
# 双击 backend\start_watch.bat，或
powershell -ExecutionPolicy Bypass -File backend\start_dev.ps1 -Reloader watch
```

内部调用：`watchfiles --filter python -- "python run_server.py --host 0.0.0.0 --port $env:BACKEND_PORT" app`

- watchfiles 盯 `app/` 目录，Python 文件改动后自动重启 `run_server.py`
- 走 `run_server.py` 而非裸 `uvicorn`：后者不注入 `forwarded_allow_ips`，后端会报"伪造 X-Forwarded-For 可冒充本机免口令"告警
- 监听 `0.0.0.0:8100`（env `BACKEND_PORT` 可覆盖），仅暴露 API，不托管前端
- API 文档默认关闭，设 `OMNIAGENT_ENABLE_API_DOCS=1` 环境变量可开启 `/docs`

---

**方式二（旧，别用）：uvicorn --reload**

```powershell
# 虚拟环境（推荐）
python -m venv .venv                        # 仅第一次
.venv\Scripts\pip install -r requirements.txt  # 仅第一次
.venv\Scripts\python -m uvicorn app.main:app --reload --reload-dir app --host 0.0.0.0 --port 8100

# 或全局 Python
python -m uvicorn app.main:app --reload --reload-dir app --host 0.0.0.0 --port 8100
```

⚠️ **Windows 上此方式有严重 bug**：uvicorn 的 `restart()` 用 `os.kill(子进程, CTRL_C_EVENT)` 停子进程，子进程收不到信号 → 父进程卡死在 `basereload.py:98 self.process.join()`。**从第一次保存文件起热重载永久失效**，改代码不再重载，Ctrl+C 也退不掉，只能 kill 进程。

判定方式二是否已死：`py-spy dump --pid <父进程>`，栈停在 `basereload.py:98` 即死。

> 另有辅助启动模式：`python run_server.py`（8500，模拟打包 exe 行为）和 `npm run preview`（4173，构建产物本地预览），详见第十章开发命令。

---

**窗口 2 — 前端**（`cd frontend`）：

```powershell
npm install        # 仅第一次
npm run dev
```

- 默认端口 **5173**，绑定 `0.0.0.0`（局域网可达）
- `/api` 请求通过 Vite proxy 转发至后端 `:8100`(env `BACKEND_PORT` 可覆盖)，同源无 CORS 问题
- Windows 下 Vite 使用 `usePolling` 轮询监听（`vite.config.ts`），解决 chokidar 长跑丢事件问题

---

**浏览器访问**：

| 地址 | 说明 |
|------|------|
| http://localhost:5173 | 前端页面（Vite HMR） |
| http://127.0.0.1:8100/api/v1/health | 后端探活接口 |
| http://127.0.0.1:8100/docs | API 交互式文档（需设 OMNIAGENT_ENABLE_API_DOCS=1） |

### 9.3 同源SPA打包

将前后端打成一个独立 exe，单端口 8500 同时提供 API 和前端页面。

---

#### 9.3.1 前置条件

- Python 3.13.11 安装于 `E:\Appsw\python31311\`
- 已安装依赖：`pip install -r requirements.txt`
- 已安装打包工具：`pip install pyinstaller platformdirs`
- 补装 `jaraco.text` / `jaraco.functools`（缺失会导致 exe 启动失败）

---

#### 9.3.2 前端打包

```powershell
cd F:\OmniAgentAs-01\frontend
npm run build        # tsc + vite build，约 1~2 分钟
```

产物：`frontend/dist/`（`index.html` + `assets/`，约 9 MB）。`dist/` 被 git 忽略，不入库。

**后端地址烘焙（重要）**

打包版 exe 前端静态托管在同端口 8500，API 走同源 `/api`，无需额外配置。
若需与非打包后端（开发模式 :8100）联调测试，构建时指定：

```powershell
# 后端源码开发模式（端口 8100）
$env:VITE_API_BASE_URL="http://127.0.0.1:8100"
npm run build

# 后端打包版 exe（端口 8500）
$env:VITE_API_BASE_URL="http://127.0.0.1:8500"
npm run build
```

烘进 JS 后**不可再改**，换后端地址必须重打。

---

#### 9.3.3 后端打包

```powershell
cd F:\OmniAgentAs-01\backend
E:\Appsw\python31311\python.exe -m pip install jaraco.text jaraco.functools
E:\Appsw\python31311\Scripts\pyinstaller.exe OmniAgentBackend.spec --noconfirm
```

产物：`backend/dist/OmniAgentBackend/`，包含：
- `OmniAgentBackend.exe` ≈ 95 MB
- `_internal/` ≈ 910 MB（依赖、源码）
- `version.txt`、`config.yaml.example`、`OmniAgent.md`（启动时自动部署）

spec 文件通过 `datas` 字段将 `frontend/dist/` 打包进 `_internal/web/`，exe 启动时由 `run_server.py` 自动解压到 exe 同级并挂载为静态目录。

---

#### 9.3.4 部署与升级

**首次部署**：将打包产物整体拷贝到目标机器任意位置（如 `G:\Omni-AI`）：

```powershell
Copy-Item -Path "F:\OmniAgentAs-01\backend\dist\OmniAgentBackend\*" -Destination "G:\Omni-AI" -Recurse
```

首次启动：
- 双击 `OmniAgentBackend.exe`，默认监听 `127.0.0.1:8500`
- 浏览器访问 `http://127.0.0.1:8500`
- 启动流程：自动部署必备文件 → 生成 `config/config.yaml`（若缺失）→ 挂载前端静态 → 启动 uvicorn

**升级**：整目录覆盖拷贝即可，`config/config.yaml` 与数据文件（`~/.omniagent/`）保留。

**多机反代场景**：通过 Nginx 反代到 `127.0.0.1:8500`，SSE 必须关闭缓冲：

```nginx
location /api/ {
    proxy_pass         http://127.0.0.1:8500;
    proxy_http_version 1.1;
    proxy_set_header   Connection '';
    proxy_buffering    off;
    proxy_cache        off;
    proxy_read_timeout 3600s;
}
```

详见 `doc-打包规范/同源SPA打包与部署说明-小杨-2026-10-27.md`。

---

### 9.4 Tauri发布环境说明

> 状态说明：当前主仓库尚未包含 `desktop/`（Tauri 壳）目录与 `tauri.conf.json`，本节为规划/独立分支的发布流程记录，主仓库当前实际发布形态为 9.3 同源 SPA exe。

在 PyInstaller 同源 SPA 基础上，用 Tauri 包一层原生桌面壳，生成 `.msi` 安装程序。

需额外安装：
- Rust toolchain (≥1.77)
- C 编译器（MSVC 或 MinGW-w64）
- Tauri CLI：`cargo install tauri-cli --version '^2' --locked`

```powershell
# 1. 前端构建（同 9.3.2）
cd F:\OmniAgentAs-01\frontend
npm run build

# 2. 后端打包（同 9.3.3）
cd F:\OmniAgentAs-01\backend
E:\Appsw\python31311\Scripts\pyinstaller.exe OmniAgentBackend.spec --noconfirm

# 3. 组装 sidecar 目录
$src = "F:\OmniAgentAs-01\backend\dist\OmniAgentBackend"
$dst = "F:\OmniAgentAs-01\desktop\src-tauri\sidecar"
if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
Copy-Item $src $dst -Recurse

# 4. 编译 Tauri 壳
cd F:\OmniAgentAs-01\desktop
cargo tauri build
```

产物：`desktop/src-tauri/target/release/bundle/msi/OmniAgentApp_x.x.x_x64_zh_CN.msi`

**分发方式**：
- **安装程序**：将 `.msi` 分发给用户，双击安装
- **绿色版**：打包 `target/release/` 下 `OmniAgentApp.exe`、`sidecar/` 目录、`_internal/` 等，用户解压即用

详细步骤见 `doc-打包规范/Tauri桌面打包与部署说明-小杨-2026-10-27.md`。

### 9.5 可选依赖（二级工具）

多数已含于 `requirements.txt`，如需单独安装：

```bash
pip install pandas matplotlib
pip install pdfplumber python-docx openpyxl
pip install pyautogui pywin32 pytesseract Pillow
pip install mss imageio numpy
```

### 9.6 目录根外模型资源（E:\AI-Models）

知识库的模型权重体积大、可重新下载，**不纳入 git**，统一放在项目根目录之外的 `E:\AI-Models\`。后续开发、运行、调试时，按用到的能力进入对应子目录：

| 开发/调试场景 | 需要的子目录 | 典型触发 |
|------|------|------|
| 调试音频/视频转写（ASR） | `asr\` | 入库音视频、跑 ASR 用例 |
| 调试文本嵌入与向量召回 | `embedding\` | 构建/检索知识库向量 |
| 调试图片、视频帧视觉嵌入 | `vision\` | 图片入库、跨模态检索 |
| 调试图片/扫描件理解（VLM） | `vlm\` | 图片描述、PDF 版面理解 |
| 跑 RAPTOR 摘要或本地 LLM | `llm\` | 树摘要、本地推理 |
| 首次搭建 / 换机后重装 | 按需下载到上表子目录 | 新环境准备 |

说明：

- **何时无需该目录**：仅启动前后端、做与知识库模型无关的普通功能时，不会加载这些模型，无需关心本目录。
- **如何指向**：代码按绝对路径或环境变量加载模型（路径约定见 `E:\AI-Models\README.md`）；仓库只保留依赖清单 `requirements-kb-base.txt` / `requirements-kb-heavy.txt`。
- **下载落点**：运行一次 `E:\AI-Models\set-model-env.ps1` 后，HuggingFace / ModelScope 新下载的权重自动落到本目录（`huggingface\`、`modelscope\`），不写 C 盘。
- **可重建资产**：向量库 / 索引 / 知识库数据在数据目录（`~/.omniagent` 等同源解析点）生成，删后可由原文件重建，同样不入库。

### 9.7 知识库环境总览（哪些环境属于知识库）

知识库功能依赖一套**独立于主程序**的环境。第九章里散落的知识库相关环境信息在此汇总，用下表快速判断某个解释器 / 依赖清单 / 目录是否知识库专属：

| 环境组成 | 归属 | 位置 / 文件 | 说明 |
|------|------|------|------|
| 主程序解释器 | 主程序 | 全局 Python 或 `backend\.venv` | 跑前后端、普通工具，不含知识库重型栈 |
| 知识库重型栈虚拟环境 | 知识库 | `backend\.venv-kb` | torch / transformers / 嵌入 / ASR / 视觉 / 说话人分离；`--system-site-packages` 继承全局 base，仅开发调试知识库重型功能时用（见 9.1） |
| 主程序依赖清单 | 主程序 | `requirements.txt` | 前后端运行所需 |
| 主程序可选依赖清单 | 主程序 | `requirements-optional.txt` | 二级工具按需补装（见 9.5） |
| 知识库依赖清单 | 知识库 | `requirements-kb-base.txt` / `requirements-kb-heavy.txt` | 知识库 base / heavy 两级依赖，装进 `.venv-kb` |
| 模型权重目录 | 知识库 | `E:\AI-Models\` | ASR / embedding / vision / vlm / llm 权重，不入库（见 9.6） |
| 向量库 / 索引 / 知识库数据 | 知识库（可重建） | 数据目录 `~/.omniagent` | 删后可由原文件重建，不入库（见 9.6） |

**判断口诀**：

- **只启动前后端、用普通工具** → 只需主程序解释器 + `requirements.txt`，**无需** `.venv-kb` 与 `E:\AI-Models\`。
- **开发 / 调试知识库重型功能**（入库、检索、ASR、视觉、跨模态）→ 需要 `.venv-kb` + `E:\AI-Models\` 对应子目录。

`.venv-kb` 的搭建步骤、实测验证与隔离边界详见《知识库子系统开发环境搭建方法》；模型权重的子目录划分与下载落点见 9.6。

**运行形态（与 Agent 服务本质不同）**：Agent 是常驻进程，无任务也挂着；知识库**不是常驻进程**，是"静态产物 + 按需拉起、用完即退"。运行期分**生产（磨粉，加载重型栈）/ 使用（用粉，轻量查询）/ 反馈（异步回流）**三段，**重型栈只在磨粉时加载、磨完即停**，用粉与平时都不驻留。运行形态、三阶段（开发/测试/生成）指导与易混点澄清详见《知识库运行形态指导原则》。

---

## 十、开发命令

### 后端（在 backend/ 目录，虚拟环境需先 `.venv\Scripts\activate`）

| 命令 | 说明 |
|------|------|
| `watchfiles --filter python -- "python run_server.py --host 0.0.0.0 --port 8100" app`（或双击 `backend\start_watch.bat`） | 模式 A：开发服务器（watchfiles 热重载，推荐，端口 8100） |
| `python run_server.py` | 模式 B：打包行为调试（模拟 exe，端口 8500） |
| `python -m uvicorn app.main:app --reload --reload-dir app --host 0.0.0.0 --port 8100`（或双击 `backend\start_uvicorn.bat`） | ⚠️ 不推荐：Windows 上 restart() 会卡死，改代码后热重载永久失效 |
| `pytest` | 运行全部测试 |
| `pytest tests/test_xxx.py -v` | 运行指定测试文件 |
| `pytest -k test_name -v` | 按名称匹配运行测试 |
| `pytest --runxfail` | 运行所有测试（含标记为 xfail 的） |
| `pytest e2etests/test_e2e_p0_02_tool_call.py -v --runxfail` | 指定 E2E 测试运行（e2etests 目录） |

### 前端（在 frontend/ 目录）

| 命令 | 说明 |
|------|------|
| `npm run dev` | 启动开发服务器 |
| `npm run build` | 生产构建（tsc + vite build） |
| `npm run preview` | 预览生产构建 |
| `npm run test` | 运行单元测试（Vitest） |
| `npm run test:watch` | Vitest 监听模式 |
| `npm run test:coverage` | 测试覆盖率 |
| `npm run test:e2e` | Playwright E2E 测试（先跑 lint + format 检查） |
| `npm run test:e2e:ui` | Playwright E2E 测试（UI 模式） |
| `npm run test:e2e:debug` | Playwright E2E 测试（调试模式） |
| `npm run lint` | ESLint 检查（src） |
| `npm run lint:e2e` | ESLint 检查（e2e_case / e2e_front_lib） |
| `npm run lint:fix` | 自动修复 ESLint 问题 |
| `npm run typecheck` | 类型检查（src） |
| `npm run typecheck:e2e` | 类型检查（e2e_case / e2e_front_lib） |
| `npm run format` | Prettier 格式化全部 |
| `npm run format:check` | Prettier 格式检查 |
| `npm run check` | 快速检查（lint + format:check） |
| `npm run check:full` | 提交前检查（typecheck + typecheck:e2e + lint + lint:e2e + format:check） |

---

## 十一、数据库

| 数据库 | 路径 | 用途 |
|--------|------|------|
| 聊天历史 | `~/.omniagent/chat_history.db` | 会话与消息 |
| 操作记录 | `~/.omniagent/operations.db` | 文件操作记录/回滚（L3） |
| 任务追踪 | `~/.omniagent/task_tracker.db` | 任务状态与暂停/取消/恢复 |
| 定时器 | `~/.omniagent/timers.db` | 定时器任务持久化 |
| 系统监控 | `~/.omniagent/monitoring.db` | 运行监控指标采集 |

---

## 十二、版本变更记录

> 版本变更明细见 `version.txt`（append-only）。

---

## 十三、故障排除

| 问题 | 解决方案 |
|------|---------|
| 后端启动失败 | 检查 Python ≥ 3.11，端口8100是否被占用 |
| 前端启动失败 | 检查 Node.js ≥ 18，清除 node_modules 后重装 |
| API连接失败 | 检查 config/config.yaml 中的 API 密钥是否有效 |
| 二级工具不可用 | 安装对应依赖库（见9.5节可选依赖） |

---

## 十四、团队成员

| 角色 | 名称 | 职责 |
|------|------|------|
| 产品负责人 | 北京老陈 | 需求决策、质量把控 |
| 后端开发 | 小沈 | 架构设计、后端实现、工具开发 |
| 后端审查 | 小健 | 代码审查、测试、风险分析 |
| 前端开发 | 小强 | 前端实现、UI/UE设计 |
| 前端审查 | 小资 | 前端代码检查、测试 |
| 风险分析 | 老杨 | 安全审查、疑难诊断 |
| 需求分析 | 小许 | 需求文档、规格说明 |

---

| 最后更新 | 2026-11-24 13:37 | 商量 |

