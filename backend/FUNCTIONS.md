# 公用函数清单

**创建时间**: 2026-05-29 07:50:00
**维护人**: 小沈
**最后更新时间**: 2026-12-22 17:42:38（小欧）
**严禁^^ 写又臭又长的更新说明
---

## 使用规则

1. **写代码前先查本清单**
2. **有公用函数必须使用，禁止重复实现**
3. **没有才创建新的**
4. **新函数必须添加到本清单**
5. **禁止向后兼容：不保留旧名称别名**

---

## 一、全局层（app/utils/）与进程域（app/proc/）

### 1.1 时间处理（time_utils.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `create_timestamp` | 创建毫秒时间戳 | 无 | int |
| `get_utc_timestamp` | 获取UTC时间戳ISO格式 | 无 | str |
| `convert_to_utc` | 转换为UTC ISO格式 | time_value | str |
| `ensure_timestamp_milliseconds` | 确保时间戳转为毫秒 | ts_value | int |
| `timestamp_for_filename` | 文件名时间戳 YYYYMMDD_HHMMSS | 无 | str |
| `now_str` | 当前时间格式化字符串，默认 YYYY-MM-DD HH:MM:SS | fmt | str |

### 1.1b 数值归一（coerce.py）— 小欧 2026-12-12

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `coerce_nonneg_int` | 配置归一为非负整数：None/bool/非有限(.inf)/小数/非数字回落默认 | value, default | int |

### 1.2 通用函数（display_utils.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `extract_display_name_from_steps` | 从步骤提取显示名称 | execution_steps_data | str或None |
| `build_display_name` | 构建显示名称 | provider, model | str |
| `extract_metadata_from_steps` | 从步骤提取元数据 | execution_steps | dict |
| `format_param_value` | 将参数默认值格式化为字符串（供LLM提示文本使用），None→""、bool→"true"/"false" | val | str |
| `format_llm_data_text` | 将工具结果 llm_data 格式化为前端展示文本（JSON美化，失败回退str）；2026-08-25 小欧 从 action_handler 内嵌闭包拆出至全局层（纯函数，零改动） | llm_data | str |
| `is_blank_secret` | 判定密钥/敏感值是否"未配置"（None/空串/纯空白/非字符串均算未配置）。[72]第二章「key 空白即失败」一致语义的唯一权威，`lifecycle/validation.py` 与 `model/resolver.py` 两处复用（DRY，避免第三份不一致写法）；2026-09-26 小欧 新建于 secret_utils.py | value: Any | bool |
| `redact_sensitive_params` | 敏感参数脱敏（系统级唯一出口）：`SENSITIVE_PARAM_KEYS`（password/token/api_key/secret/authorization/credential/connection_string）中的键值统一替换为 `***`，其余原样；非 dict/无敏感键零拷贝原样返回。`handle_action`（日志/预览 SSE/canonical 落库）、`tool_runner`（工具结果日志）、`hitl_gateway._desensitize`（确认弹窗）复用；`tool_constants.SENSITIVE_FIELDS` 派生自同源 `SENSITIVE_PARAM_KEYS`；2026-10-19 小欧 新建于 secret_utils.py（取代 redact_params_for_log） | params: Any | Any |
| `SENSITIVE_PARAM_KEYS` | 敏感参数键的全局权威集合（含 `connection_string`）；供 `redact_sensitive_params` 与 `tool_constants.SENSITIVE_FIELDS`（派生、排除 connection_string）共用，杜绝敏感键集合多处维护漂移；2026-10-19 小欧 定义于 secret_utils.py | — | frozenset |

### 1.2.1 窗口句柄操作（desktop/window_ops.py）

| 函数 | 说明 | 入参 | 返回 |
| --- | --- | --- | --- |
| `is_zoomed` | 窗口是否最大化；**不用 `win32gui.IsZoomed`**（当前 pywin32 build 无该属性，实测 `hasattr=False`，调用即 AttributeError），改判 `GetWindowPlacement` 的 showCmd 是否 `SW_SHOWMAXIMIZED`。`set_window_state` 与 `window_resize` 共用此单源；2026-10-19 小欧 新建于 window_ops.py | hwnd: int | bool |
| `focus_window` | 窗口切前台；Windows 前台锁下裸调 `SetForegroundWindow` 必被系统拒，故按 Alt 解锁 → `ShowWindow(SW_RESTORE)` → `BringWindowToTop`+`SetActiveWindow` → `SetForegroundWindow` 逐级尝试，并以 `GetForegroundWindow()` 实测是否真切换（**返回值不可靠**，不返 BOOL/返 0）；最多 3 轮 × 0.2s。`AttachThreadInput` 经实测排除（不返 BOOL 无法判成败，且目标与前台常同线程致系统拒 error 5）；2026-10-19 小欧 新建于 window_ops.py | hwnd: int, attempts: int = 3, interval: float = 0.2 | bool |

### 1.3 JSON解析（json_utils.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `parse_json` | 解析JSON字符串 | json_str, label, raise_on_error | 解析结果或None |
| `coerce_json` | 若值为JSON字符串则解析为dict/list，否则原样返回 | value: Any | Any |
| `read_json_file` | 读取JSON文件 | file_path, label, raise_on_error | 解析结果或None |
| `_try_fix_incomplete_json` | 修复不完整/非标准JSON字符串(缺括号/单引号Python dict) | json_str: str | Optional[Dict] |
| `_normalize_tool_params` | 递归归一化tool params，修复LLM双倍编码字符串→还原为list/dict | params: Any | Any |

### 1.4 响应工具（response_utils.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `api_success` | 统一成功响应 {"success":True, "message":xxx} | message, **extra | dict |
| `api_failure` | 统一失败响应 {"success":False, "message":xxx} | message, errors, **extra | dict |
| `api_error` | 记录日志并抛 HTTPException | status_code, detail, log_msg | None |
| `handle_api_errors` | 通用API异常处理装饰器 | operation_name | decorator |

### 1.5 依赖安装（dependency.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `ensure_dependency` | 确保Python依赖可用，缺失自动安装 | import_name, pip_package, pre_install | bool |
| `dependency_status` | **纯检查**依赖是否可用，零 subprocess（不装任何东西） | import_name, pip_package, version | bool |
| `install_missing` | **唯一装包入口**：纯检查→一次 pip 装全部缺失→复检，返回仍缺的 | Iterable[(imp,pkg,ver,pre)] | list[tuple] |
| `resolve_missing` | 从归一依赖元组里筛出不可用的（纯检查） | Iterable[tuple] | list[tuple] |
| `normalize_dep` | str/dict 两种依赖声明归一为 (import_name, pip_package, version, pre_install) | str \| dict | tuple |
| `dep_install_spec` | 依赖的可读 pip 规格串（供日志与缺库提示指名该装什么） | imp, pkg, version | str |
| `install_batch` | 一次 pip 调用装多个包 | Iterable[str] | None |
| `locked_conflict` | 该安装请求是否会顶掉锁定包 | pkg, version | bool |

**实现要点**

- `dependency_status` 与安装必须分开：`ensure_dependency` 早期把"检查+安装"混在一处，导致批量预装空转（判缺失那一步自己就把包单装掉，N 个依赖仍起 N 次 pip）。要批量化必须先有只看不装的判定源。
- `normalize_dep` 存在的原因：`import_name` 与 `pip_package` 不可混用 —— pip 名 `python-docx` 不可 `import`，import 名 `docx` 装不上，混用必判缺库。
- 锁定包（`LOCKED_PACKAGES`：httpx/httpcore）由 `_constraints_file()` 生成 pip 约束文件，随每次装包以 `-c` 带上：装任意新包时其传递依赖若想抬升锁定版本，pip 直接判冲突而非静默换版本。
- `install_missing` 是启动期预装与运行期自愈的共同入口（DRY）：两处各写一遍判定逻辑正是假修复的温床。

### 1.6 表格辅助（table_helper.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `parse_markdown_table` | 解析Markdown表格，返回(表格数据, 结束索引) | lines, start_idx | Tuple[List[List[str]], int] |
| `calculate_column_widths` | 计算列宽比例（按内容长度自适应） | table_data, total_width=1.0 | List[float] |
| `get_table_header_style_config` | 获取表头样式配置（共享配置） | 无 | Dict[str, Any] |
| `get_table_border_config` | 获取表格边框配置（共享配置） | 无 | Dict[str, Any] |
| `dict_table_to_rows` | dict{headers,rows}转list[list] | dict_table | List[List[str]] |
| `normalize_table_data` | 归一化表格数据，支持list[list]/dict/list[dict]/None | table_data | Optional[List[List[str]]] |

### 1.7 文本处理（text_utils.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `truncate_text` | 通用尾部截断,返回(截断后文本, 是否截断) | text, max_chars, suffix | tuple |
| `smart_truncate_text` | 智能截断(保留头尾省略中间) | content, budget, head_ratio | str |
| `add_line_numbers` | 添加行号前缀 | content, offset | str |
| `extract_tool_call_xml` | 从文本提取 `<tool_call>` XML 工具调用(非破坏性, reasoning/content中LLM降级旧格式时的恢复路径) | text | Optional[Dict[str, Any]] |
| `format_tool_call_markup` | 将LLM输出XML/JSON tool call标记格式化为纯文本(破坏性) | text | str |
| `normalize_blank_lines` | 空行规约(13.11): 连续空行(含整行空格/制表)折叠为一个空行, 段首尾trim, 幂等; 落库收口入口(与前端 normalizeBlankLines 同一张规则表) | text | str |

### 1.8 类型转换（type_utils.py）

> 无依赖叶子模块（刻意不 import 项目内模块，否则 app.config 无法复用 → 循环导入）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `to_int_or` | 配置值转 int；None/非数字回落默认值，**0 视为合法值不吞** | value, default | int |
| `to_dict_or` | 任意值归一为 dict；dict 原样，None/str/list 等一律空 dict（`(v or {})` 防不住真值 str） | value | dict |
| `safe_sub_dict` | 嵌套安全取子字典：`safe_sub_dict(safe_sub_dict(llm_data,"action"),"params")`；逐层非 dict 归一为空，取代 `.get(k,{}).get(...)` | data, key | dict |

### 1.9 ID生成（id_utils.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `generate_operation_id` | 生成统一格式 op-{hex}, 全链路文件/任务操作 ID 同源(替代各处重复的 f"op-{uuid4().hex}") | 无 | str |
| `generate_prefixed_id` | 新代码唯一的前缀 ID 生成器: `<prefix>_<hex>`, 默认 12 位(48bit); 前缀须小写语义词、位宽限 8~32, 非法抛 ValueError; 存量契约 ID 不走此函数不改名(见《[13] ID 命名规范》) | prefix: str, hex_len: int=12 | str |

### 1.10 路径处理（path_utils.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `to_win_long_path` | Windows长路径 `\\?\` 前缀绕过MAX_PATH(260)限制；仅NT生效，已带前缀或非绝对路径保持原样 | path: Path | str |
| `path_has_reserved_char` | 文件名(basename)含 Windows 保留字符则返回该字符，否则 None；纯拼写零IO | basename: str | Optional[str] |
| `path_has_reserved_name` | 路径任一分段是 Windows 保留名则返回该分段，否则 None；纯拼写零IO | file_path: str | Optional[str] |
| `path_has_extra_drive` | 路径尾部含多余盘符则返回原因，否则 None；纯拼写零IO | file_path: str | Optional[str] |
| `validate_str_param` | 字符串参数基础校验（非路径通用参数用；路径非空由 SA1 覆盖）；None/非str/空串返回错误信息 | value: Any, param_name: str | Optional[str] |
| `get_tool_dir` | tool 落盘目录唯一分配口：会话默认目录(任务快照 is_default 条目)优先，兜底项目根；kind 限 attachments/output/temp，建目录后返回绝对路径 | kind: str | str |
| `get_tool_dir_path` | 同 `get_tool_dir` 的解析规则但**不建目录**（只读场景用：边界校验/枚举/查询；读口调分配口会把空目录建到用户项目根） — 小欧-2026-11-21 | kind: str | Path |

> 注：备份(operation_backup)与回收站维护(operation_maintenance)链路的深嵌套路径统一走 `to_win_long_path`，保证备份能写入亦能清理。

### 1.11 文件处理（file_utils.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `backup_file` | 文件备份(.bak) | file_path, backup_dir, suffix | Dict |
| `remove_readonly` | 去除文件只读属性(供删除/清理重试) | func, path, excinfo | None |

### 1.12 白名单语法（allowlist.py，位于 app/utils/）

免口令 IP 白名单的语法单一权威。写侧（settings_service 落盘前校验+归一）与读侧（deps 准入匹配）共用，规则无法各写一套而漂移。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `normalize` | 任意来源形态→干净条目列表（拆 , ; 换行及全角、去空白、去空项），落盘恒为 list | raw: str \| list \| None | List[str] |
| `invalid_entries` | 返回非法 IP/网段原文，供落盘前报错（全部合法则空列表） | raw: str \| list \| None | List[str] |
| `matches` | 来源 IP 是否命中白名单（支持单 IP 与 CIDR）；fail-closed：IP 非法/白名单空/条目非法均不命中 | ip: str, raw: str \| list \| None | bool |

### 1.13 控制台镜像（app/logger/）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `console_put` | 控制台镜像写(非阻塞): 全局 queue+daemon写线程, stdout阻塞时队列满则丢弃新消息, 绝不阻塞调用线程; log_and_print(logger/__init__.py)及裸print收口点(action_handler/main/config)统一出口 | msg: str | None |
| `log_and_print` | 【公共函数, __all__ 导出】日志文件+控制台双通道单点输出: 一条消息既进日志文件又上控制台, 收口"logger.info(msg)+print(msg)"为单点。文件通道=_file_logger(不挂控制台 handler)按"该行声明档位"落盘(>=阈值); 控制台通道=console_put 唯一一条, 上屏判定=**精确匹配(==)** logging.level(非>=阈值)。level 是"该行属于哪一档"的声明(默认 DEBUG), 业务/异常/取消/任务起止/冷却等观测行须显式传 level="WARNING" 才在 WARNING 档上屏(默认 DEBUG 不上屏只落文件)。2026-11-08 小欧 补登记+上屏机制速查(见函数 docstring) | msg: str, level: str = "DEBUG" | None |
| `sweep_old_logs` | 【log_retention.py】日志目录按保留天数整体清理(启动一次)：递归 `{LOG_DIR}` 全树，mtime 超期的文件一律删、清空后的子目录一并删、日志根保留；不设文件名白名单(新增日志形态自动纳入)；正在写的文件占用删不掉则跳过。天数缺省读 `logging.retention_days`(10)，<=0 不清理 — 小欧-2026-11-21 | days: int = 0 | Dict[str, int]（files/dirs/total） |

### 1.14 shell 命令静态守卫（shell_static_guard.py，位于 app/tools/fundamental/）

shell 命令执行前的**静态风险判定**单一权威。三类同域关注点合居一处（同属「这条 shell 命令静态看起来有什么风险」）：**只读白名单**（可否免预检直放）、**命令规范化**（拼接折叠，供前两者前置）、**杀进程防护**（不可隔离动词 + 受保护进程）。常量 `READONLY_PREFIXES` / `FAST_CHANNEL_FORBIDDEN` / `UNCONTAINABLE_VERBS` 同在此模块。

> **2026-10-10 小欧 位置与命名更正（北京老陈指出"代码名称确实要名副其实"）**：本节函数原在 `app/utils/shell_readonly.py`。原落点理由是"架构边界要求 tools 禁 import safety"，但 `tests/test_architecture_boundaries.py` 的强制规则为 `"tools": {"app.services", "app.safety"}` —— **只单向禁止，`safety → tools` 合法**（先例：`tool_safety_checker` 一直 import `execute_shell_command_safety`），故无需中转 utils。同日曾按 SRP 拆为三个文件，复核后判定属**过度拆分**（`normalize_for_intent` 只服务杀进程判定、非独立可复用能力，单独成文件违反 YAGNI），遂并回一处。按 AGENTS.md 1.4「能复制就复制，不重写」逐行合并未改业务逻辑，仅调整文件位置与导入路径。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `is_readonly_whitelisted` | 只读白名单快速通道判定：前缀命中且无管道/分号/重定向符（须在写意图扫描之后调用的定序约束见函数 docstring） | command: str | bool |
| `normalize_for_intent` | 折叠字符串拼接（循环至不动点，`'a'+'b'+'c'` 三段拼接单趟必漏）后去引号，使 `'Stop'+'-Process'` 还原为 `Stop-Process`；2026-10-10 猎杀补 `[char]N` 解码 + `()[]{}` 噪音剥离（顺序解码→剥噪音→折叠→去引号）。**只服务"检测"不服务"执行"**：归一只可能让词更易命中、不会让已命中的词消失，故只增不减（取严）。根因：字面量被 `+` 拆开时词表查不到连续动词 → 判定放行 → 预检在宿主真跑 → 后端自杀（审计 P1-1） | command: str | str |
| `has_uncontainable_intent` | 不可隔离动词判定：杀进程（Stop-Process 任意形态 / taskkill / wmic process / pkill / killall / kill）与停服务（Stop-Service / Restart-Service）；大小写不敏感，只认完整独立动词；取原文与归一文并集；2026-10-10 猎杀补 `.Terminate()`/`.Kill()` 方法调用（只认调用点，不认裸词）、`Invoke-CimMethod`、`-EncodedCommand`/`-enc`（内容不可见，转 HITL 为残留风险）。根因：shell 沙箱预检会在宿主**真跑一遍**命令，而 Job Object 非硬墙拦不住子进程杀别的进程 —— 词表漏判则预检即真跑，E2E P9-03 实录后端被 agent 的 `Get-Process python \| Stop-Process -Force` 杀掉。命中即须转 HITL，**不得进入预检 run** | command: str | bool |
| `extract_kill_target_pids` | 提取命令显式指定的杀进程目标 PID：覆盖 `Stop-Process -Id a,b` / `taskkill /PID n` / `kill [-9] n` 三形态；2026-10-10 猎杀补 `taskkill /FI "PID eq N"`；按名与 pkill 形态目标由名字决定、静态枚举不了，返回空集 | command: str | set[int] |
| `is_process_kill_protected` | 命令目标是否命中受保护进程（后端自身/父进程/shell 池），命中即 blocked。**PID + 名字双口径**：2026-10-10 审计 P1-3 补按名匹配（`-Name` / 管道 / `/IM` / `killall` 四形态），修掉原只抽显式 PID 时对事故原形恒返空集的盲区；2026-10-10 猎杀补引号名（同步扫归一文）、`/FI IMAGENAME`、WMI `where`/`Name=`、pkill 实参（含 `-f` 模式串，fnmatch 双向匹配）；名字归一化（去 `.exe` + casefold + fnmatch 通配）在内。**无目标兜底**：有杀意但抽不出任何目标（管线裸杀/无参 taskkill/wmic 质量动作/方法杀无名/`kill %1` 之类）直接 blocked（停服务动词、`/?`/`--help`/`-WhatIf`、wmic 裸查询、引号内纯提及不在此列）。`protected_pids`/`protected_names` 均由调用方注入（组装归 safety 侧，见 8.4） | command: str, protected_pids: set, protected_names: set = None | bool |

> 曾用条目 **1.15 shell 杀进程/停服务防护**、**1.17 shell 命令规范化** —— 2026-10-10 已随位置更正并入本节，历史见版本历史 v5.0/v5.1。

### 1.16 异步流收尾（astream.py，位于 app/utils/）

异步生成器上抛收尾的统一入口（2026-10-07 新增）。上游流在提前退出（取消/异常/break）时若不关闭会残留连接与协程；本函数做能力探测式关闭，兼容无 `aclose()` 的测试 mock。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `aclose_stream` | 安全关闭异步流：存在 `aclose()` 则 await 并吞掉收尾期异常（收尾失败不应掩盖主流程异常），无则退化为 `close()`；供 `llm_call.py` / `base_service.py` 的 finally 复用 | stream: Any | None |

### 1.17 后台任务生成（background_tasks.py，位于 app/utils/）

fire-and-forget 后台协程的统一生成口（2026-11-03 新建）。裸 `asyncio.create_task` 只被事件循环弱引用，挂起中的任务可被 GC 中途销毁（销毁不走 except，落盘/统计静默丢失）；本函数由模块级集合持强引用、done 后自动 discard，与 main.py「存引用防 GC」纪律、agent_runner `_background_tasks` 模式同源收口。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `spawn_bg` | 生成引用受保护的后台任务：语义同 create_task（立即调度立即返回），done 回调自摘引用并对非取消任务 retrieve 消化 exception 防 "never retrieved" 日志噪音；任务异常仍由任务内部自捕获落日志。接入面：`monitoring/middleware.py` 持久化任务 + `app/main.py` 四处常驻循环（`_cleanup_task_ref`/`_journal_retention_ref`/`_monitoring_retention_ref`/`_log_watcher_ref`，shutdown 仍按引用 cancel） | coro: Coroutine | asyncio.Task |
| `await_shielded` | 终态/关键协程防二次取消等待（2026-12-20 自 `agent_runner._persist_final` 迁入）：shield 保内层任务，首次 cancel 后立即重试等待一次；再次 cancel 时内层仍独立跑完（loop 存活即必达），done 回调无条件 retrieve 异常防 "never retrieved" 日志噪声；双重 cancel 返回 None 降级、不 re-raise 防取消重入。等待有界由传入协程自身保证（如落库锁退避上限） | coro: Coroutine | Any（内层结果；双重 cancel 为 None） |

---

### 1.18 进程 I/O 零线程读（app/proc/proc_io.py）

`Popen.communicate()` 每次调用起 1~3 条 `_readerthread`，Windows 上新线程 bootstrap 要 loader lock，与 `CreateProcessW` 并发即互锁（2026-11-04 shell 卡死事故根因）。本模块用"非阻塞 fd + 有界退避轮询"读管道，全程零建线程且可被超时硬中断。分工：只读/等退出，不杀；超时后由调用方 `kill_process_tree` 再 `drain_after_exit` 收残存（SRP）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `drain_until_exit` | 轮询读 stdout/stderr 直到"进程退出 + 管道 EOF"；`timeout=None` 等同不限时；进程已退出但管道被孙进程持有→有界静默 `IDLE_AFTER_EXIT` 后截断并置 `truncated` | proc: Popen, timeout: Optional[float] | (out: bytes, err: bytes, timed_out: bool, truncated: bool) |
| `drain_after_exit` | 进程已结束/刚被杀后读残存输出（有界 wait） | proc: Popen, wait: float = 0.5 | (out: bytes, err: bytes) |
| `run` | `subprocess.run` 的零线程等价（支持 timeout/cwd/env/shell/encoding/errors/text）；超时=杀进程树后抛 `TimeoutExpired`（携带已读输出）；截断时向 stderr 追加 `TRUNCATED_NOTE` | args, timeout, cwd, env, shell, encoding, errors, text, capture_output | CompletedProcess |
| `TRUNCATED_NOTE` | 管道未 EOF 被有界截断时的可见提示（UTF-8 bytes），供工具层追加到 stderr 并置 `_truncated` | — | bytes |

### 1.19 进程树清杀（app/proc/proc_utils.py）

零 `CreateProcess` 的树杀：psutil 按 **ppid 全量映射 + BFS** 枚举后代（不依赖根进程存活——根退出后 `Process(pid).children()` 抛 `NoSuchProcess`，而 Windows 父死子不重挂），随后 `TerminateProcess` 逐个击杀，先叶子后父。用于 shell/sandbox 超时清理链。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `kill_process_tree` | 幂等清杀整棵树；根已退出也继续清后代（防孤儿 ping/pwsh） | proc: Optional[Popen] | None |
| `kill_pid_descendants` | 按 ppid 映射 BFS 枚举并清杀 root 的全部后代（先叶子后父） | root_pid: Optional[int] | None |

### 1.20 常驻线程池（app/proc/workers.py）

启动期一次建满 daemon 线程，运行期只入队（`queue.put`），彻底消除"运行期 `Thread.start` × `CreateProcessW`"互锁。两类语义不合并：一次性任务用 `WorkerPool.submit`（有界等待 `future.result(timeout)`），长期服务用 `ThreadLeasePool.lease`（任务返回即归还，卡死则槽位永久损失、有界失败）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `WorkerPool(n, name)` | 构造期建满 n 条常驻 worker；`submit(fn)` 只入队 | n: int, name: str | WorkerPool |
| `WorkerPool.submit` | 投递一次性任务，异常回填 future 且 worker 不死 | fn: Callable | concurrent.futures.Future |
| `ThreadLeasePool(n, name)` | 构造期建满 n 条常驻 worker；`lease(fn, timeout)` 租一个 worker 长期执行 fn | n: int, name: str | ThreadLeasePool |
| `ThreadLeasePool.lease` | 有界租借：池满/全卡住返回 False（调用方判损坏，绝不兜底新建线程） | fn: Callable[[], None], timeout: float | bool |

### 1.21 进程/线程创建闸门（app/proc/spawn_gate.py）

`CreateProcessW` × `Thread.start` 的全局互斥闸门。旧实现用 RLock 包住无界等待，持锁方卡死即全站排队死；现为**可回收租约**：持有者带线程名/ident/起始时刻登记，看门狗每 0.5s 巡检，持锁超 `HOLD_LIMIT` 即强制回收并落盘全线程栈（落盘投常驻 worker，不阻塞巡检）。等锁侧有界，超限抛 `SpawnGateBusy`。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `install_spawn_gate` | 幂等安装：patch `Popen.__init__` 与 `Thread.start`，并先起看门狗 | — | None |
| `mark_runtime_started` | 标记启动期结束，此后每次 `Thread.start` 计入 `runtime_thread_starts`（验收须为 0） | — | None |
| `snapshot` | 运行指标：popen_calls/thread_start_calls/runtime_thread_starts/gate_timeouts/forced_reclaims/wait_max_ms/popen_max_ms/holder/runtime_samples/threads | — | dict |
| `SpawnGateBusy` | 等锁超上限异常（含持有者诊断信息），供工具层快速失败 | — | RuntimeError |

### 1.22 通配模式花括号展开（glob_pattern.py）

文件名通配模式的花括号展开**唯一真源**。`fnmatch` 只支持 `*` `?` `[seq]`，**不认 `{a,b}`**（那是 shell 展开特性）→ LLM 写 `"*.{py,ts,tsx}"` 表达多扩展名过滤时必然 0 命中，且工具层无任何报错，表现为"明明有文件却搜不到"，极难自纠。本模块只做展开、**不做匹配**（匹配仍由调用方的 fnmatch 完成，保留各调用点原有的大小写语义）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `expand_braces` | 展开花括号组：`"*.{py,ts}"` → `["*.py", "*.ts"]`；支持嵌套（`"{a,{b,c}}"` → `["a","b","c"]`）；无逗号的组（`"{a}"`）与未配对 `{` 按字面量处理不报错；展开数超 64 即截断（防 `{a,b}`×N 组组合爆炸） | pattern: str, max_patterns: int = 64 | list[str]（无可展开组时返回单元素列表） |

**消费点**：`app/tools/file/grep_file_content.py`（grep 工具的 `glob` 参数）、`app/tools/file/search_files.py`（find 工具的 `pattern` 参数）——两者共用此单源，不重复实现。

### 1.23 产物声明契约（artifacts.py）

产物条目（工具产出物清单）的**字段定义、规范化、去重、存在性判定唯一真源**。声明端（产出型工具）、收集端（`agent_telemetry`）、读口（`storage.list_session_task_artifacts`）、前端类型全部以此为准，任何模块不得再自行解释条目字段。

**五字段契约**：

| 字段 | 含义 | 来源 |
|------|------|------|
| `tool_name` | 产出工具名 | 收集器注入（拷贝条目，不改写生产者数据） |
| `name` | 展示名 | 本地取 `basename`；目录取目录名；URL 取末段文件名（去签名查询串） |
| `path` | 资源地址 | 本地绝对路径 或 `http(s)` URL，唯一地址字段 |
| `form` | 形态 | `file` / `dir` / `url`，唯一形态字段；前端只按它分派，不自行猜 |
| `type` | 展示类型 | 扩展名（小写无点）/ `dir` / 媒体类别 / `file` / `url` |

**落点**：`other_data["artifacts"]`（不是 `llm_data.action`——`action` 是动作描述，塞清单属职责混用）。**收集条件**：`exec_code ∈ {success, warning}`（失败态即便误声明也不进清单）。**去重键**：URL 去 query/fragment（换签名参数仍是同一资源）；本地 `normcase(abspath)`（Windows 大小写不敏感）。**上限**：50 条，超限丢最早、保留最新并告警。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `normalize_artifact` | 任意来源条目 → 五字段标准条目（幂等）；`form` 已存在则信任不重探磁盘（历史数据形态必须稳定） | raw: Any | Optional[Dict[str, str]]（不可成立为 None） |
| `artifact_dedup_key` | 去重键：形态 + 去签名资源地址（URL 去 query/fragment；本地 normcase+abspath） | item: Dict | str |
| `artifact_exists` | 产物是否仍可达：url 不探网（抽屉渲染不能打外网），dir 用 `isdir`，file 用 `isfile` | item: Dict | bool |
| `artifact_from_file` | 本地文件/目录 → 标准条目（目录判 `dir`，其余 `file`） | path: str, name: str = "" | Dict |
| `artifact_from_url` | 公网产物 URL → 标准条目（name 取末段文件名，type 取后缀，认不出用 kind） | url: str, kind: str = "" | Dict |
| `merge_artifacts` | 唯一合并入口：规范化 + 按去重键合并（后到覆盖先到）+ 保留最新 `MAX_ARTIFACTS` 条 | existing: list = None, new_items: list = None | list[Dict] |
| `declare_artifacts` | 声明入口（基座）：条目挂 `other_data["artifacts"]`，追加语义，不改入参 | other_data: dict = None, items: list | dict |
| `declare_artifact_file` | 声明入口（便捷）：由本地路径声明单个产物 | other_data: dict = None, file_path: str | dict |
| `read_declared_artifacts` | 读取口：从工具返回体取已声明产物并规范化（收集器专用） | result: Any | list[Dict] |

**工具侧用法**：`return build_success(data=..., llm_data=..., other_data=declare_artifact_file({}, str(path)))`；多条目用 `declare_artifacts`；URL 产物用 `declare_artifacts(other, [artifact_from_url(url, "image")])`。**不要**手搓条目 dict（`form`/`type` 判错就会让抽屉把远程资源与目录当本地文件判"已不存在"）。

### 1.24 进程宿主客户端（app/proc/client.py）

把"在主进程内 `CreateProcessW`"外置到独立宿主进程（[65] E1）。宿主进程见 `app/proc/host.py`（不属公用层：有生命周期、由 `-m` / `--proc-host` 拉起）。客户端为主进程侧薄代理，一命令一连接，连接/接收均有界；宿主异常抛 `HostError`（调用方按工具 error 返回，不静默），下一条命令自动重建宿主。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `ensure_host` | 启动期调用一次：拉起宿主并等就绪（请求路径不再创建宿主进程）；拉起失败抛 `HostError` | — | None |
| `run` | 发命令给宿主并收流式 out/err，语义与 `proc_io.drain_until_exit` 对齐（多一个真实 rc） | argv, cwd=None, env=None, timeout=None | (stdout_b, stderr_b, timed_out, truncated, rc) |
| `HostError` | 宿主不可用（启动失败/中途死亡/无响应） | — | RuntimeError |

### 1.25 Windows Job Object 句柄操作（app/proc/win_job_object.py）

底层 ctypes 封装（通用，非沙箱专属）。`assign_current_to_kill_on_close_job` 供打包版主进程顶层收编；其余四个供进程宿主按命令收编子进程树（超时/宿主退出整树杀净）。本模块导入零副作用（`logger` 已改惰性导入）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `create_kill_on_close_job` | 创建独立 Job 并仅设 `KILL_ON_JOB_CLOSE`；失败抛 `OSError`（fail-closed） | — | int（内核句柄） |
| `assign_to_job` | 把 Popen 子进程收编进 Job（用 `proc._handle`）；失败抛 `OSError` | job_handle: int, proc: Popen | None |
| `terminate_job` | 立即杀净 Job 内全部进程；失败抛 `OSError` | job_handle: int | None |
| `close_job` | 关闭 Job 句柄（触发 `KILL_ON_JOB_CLOSE` 杀树；空/已关闭容错不抛） | job_handle: int | None |
| `assign_current_to_kill_on_close_job` | 当前进程收编入 `KILL_ON_JOB_CLOSE` Job（打包版随主进程退出杀子树） | — | int（0=失败） |

### 1.26 控制台隔离（app/proc/console_mode.py）

frozen 态摘掉主进程与 conhost 的关联并重定向 stdio 到 boot 日志，从源头移除"子进程继承控制台→IOCTL 卡死"的触发源；仅打包态生效，源码态直接返回。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `detach_console_if_needed` | 打包态调 FreeConsole 并重定向 stdio，幂等 | — | None |
| `is_console_detached` | 查询是否已摘除（供 console_writer 避免把 boot 日志误判为真实控制台） | — | bool |

### 1.27 宿主进程（app/proc/host.py）

独立进程入口（`python -m app.proc.host` 或 `--proc-host`）：一命令一连接、每命令独立 Job 杀树、流式回传 out/err、ping/pong 健康探测、父进程存活看门狗；入口首行装 `install_spawn_gate()`，确保本进程内 `CreateProcessW` 与 `Thread.start` 互斥。

### 1.28 文本编码判定与解码（text_encoding.py）

全系统唯一编码判据：签名层（BOM）→ 候选评分层（utf-8/gb18030/big5/cp1252/latin-1，有 NUL 位置证据时加 UTF-16）→ 判定层（FLOOR/MARGIN）。`suspect`=判定不可靠（必须显性告警），`lossy`=按判定编码解码有替换符（内容有损），两者解耦。

| 函数/类型 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `resolve_text_encoding` | 按字节判定编码：BOM 签名定案（须可严格解码）；否则各候选实际解码评分（控制符/替换符/私用区/多语种混杂/CJK 孤立/西文重音符成对 + 编码先验）；最高分低于 FLOOR 或与次高分差小于 MARGIN → `suspect=True` | data: bytes | TextEncodingVerdict |
| `decode_bytes` | 解码单源入口：按判定结果解码一次，产生替换符时置 `lossy/suspect` 并附原因；空输入返回 ("", 判定) | raw: bytes | Tuple[str, TextEncodingVerdict] |
| `decode_with_encoding` | 按指定编码严格解码（仅回退采样尾部不完整序列），供"用户显式指定编码"路径 | raw: bytes, encoding: str | Tuple[Optional[str], int（替换符数）] |
| `detect_file_encoding` | 文件入口：多读 8 字节避免采样切断多字节字符，再走 `resolve_text_encoding` | path: Path | TextEncodingVerdict |
| `TextEncodingVerdict` | 判定结果（NamedTuple）：encoding/confidence/suspect/reason/alternatives/bom/lossy | — | NamedTuple |
| `DEFAULT_SAMPLE_BYTES` | 判定采样上限 64KB（文件入口另加 8 字节尾部余量） | — | int |

### 1.29 配置与资源路径（app/config.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `get_promptassets_dir` | prompt 资产固定目录唯一解析点 = 代码库根下 `promptassets/`；只随 `get_code_root()` 变化，与 `OMNI_CONFIG_PATH` 无关 | 无 | str |
| `resolve_prompt_asset` | 把配置文件名解析为 `promptassets/` 下绝对路径：只取 basename，拒绝目录分隔符/盘符/`..`（非字符串先转字符串），解析后 `relative_to` 兜底确保落点在目录内，非法回落默认名 | filename: Optional[str], default_filename: str | str |

### 1.30 Responses 流归一（llm/responses_stream.py）

| 函数/类 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `_output_text_of` | message.content 的全部 output_text 段拼接（str 直返、多 part 全段、非字符串 text 转 str 不抛） | content: Any | Optional[str] |
| `_norm_responses_delta` | Responses SSE 事件归一为片段（content/reasoning/tool/refusal/sidecar，带 item_id 与 part_index 定位键） | data: Dict | Dict |
| `_fold_emit_delta` + `_DeltaFoldState` | 片段折叠为 chat delta（逐 item+part 分桶、整段对账只补未送达后缀、流式推理累积补 sidecar） | norm: Dict, st: _DeltaFoldState | Optional[Dict] |
| `_responses_completed_eval` | completed/incomplete 终帧单遍扫描：末条 message 文本 + finish_reason + usage 归一 + reasoning sidecar 兜底 + failed 错误三要素提取 | ev: Dict | (Optional[str], Dict) |
| `_responses_error_info` | failed/error 事件 → (message, code, type) 三要素，code/type 供分类器判可重试 | data: Any | tuple |
| `_part_index` | 事件 output_index/content_index/summary_index 拼为 part 定位键（全缺返回空串回落 item 桶） | data: Dict | str |
| `_unsent_suffix` | 整段快照相对已送达累积的未送达后缀（前缀补差/已含返回空/否则整段） | full: str, candidates | str |

---

## 二、工具返回层（app/tools/）

### 2.1 工具返回构建（app/tools/tool_response.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `build_success` | 构建成功响应 | data, llm_data, other_data, **extra | dict |
| `build_error` | 构建错误响应 | data, llm_data, other_data, **extra | dict |
| `build_warning` | 构建警告响应 | data, llm_data, other_data, **extra | dict |
| `build_synthetic_llm_data` | 编排层体外合成llm_data统一出口（权限拒绝/并行超限/安全拦截/输出截断/工具未找到/被禁用收口于此）：status.message 由 exec_code 查表纯三态词，调用方拼不进真因，真因恒走 detail；status 五字段恒齐全；`msg_suffix` 由各场景调用方传短句在三态短语后追加（工具未找到/被禁用/权限被拒绝/并行超限/已被安全拦截/输出被截断/缺少依赖库/重试错误按错误头提取），缺省分支无场景信息恒空 | exec_code, summary, tool, tool_zh, params, code, detail, hint, duration_ms, metrics, msg_suffix | dict（llm_data） |
| `build_missing_dep_error` | 缺库统一错误体（`ERR_MISSING_DEPENDENCY`）。文案分三级：系统自动装失败 → LLM 用 `bash` 自装 → 转管理员；锁定依赖（httpx/httpcore）不给自装指示，直指按锁定版本由管理员装；收尾统一给"改用其他工具继续任务"的出路，**不终止 ReAct loop**。错误码落 `llm_data.status.code`，随全项目错误体约定 | tool_name: str, missing: list = None, agent_can_install: bool = None | dict |

---

## 二·五、工具注册层（app/tools/registry.py）

### 2.2 工具注册与依赖可见性（app/tools/registry.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `preinstall_tool_dependencies` | 启动期批量装依赖（经 `install_missing` 一次 pip 装齐），返回仍未就位的规格串 | 无 | list[str] |
| `heal_missing_deps` | 运行期缺库自愈：**只装包、返回仍缺清单，不改元数据**（经 `to_thread` 在工作线程执行，改元数据会读到中间态） | name: str | list[str] |
| `apply_heal_result` | 把自愈结果写进元数据（须在主线程调用），返回是否恢复可用 | name: str, missing: list | bool |
| `ToolMetadata.visible_to_llm` | 属性。"该不该给 LLM 看"的**唯一判据** = `expose_to_llm and available`。原先各消费方各写双判断，加维度需同步改多处，漏一处即口径分裂 | — | bool |

**实现要点**

- 依赖检查结论必须落元数据（`available`/`missing_deps`）：原先 `_check_dependencies` 算完即弃，缺库工具照样进 LLM 工具列表，LLM 试调一次才知不可用、白耗一轮。
- 缺库工具在三个暴露点都要挡住：`to_openai_tools`、`generate_param_reminder`、`tool_search` 的 BM25 索引（后者漏了会出现"搜到 1 个却注入 0 类"的误导）。
- `heal_missing_deps` 与 `apply_heal_result` 必须拆开：前者经 `to_thread` 跑在工作线程，与事件循环并发读同一份 meta，跨线程写会读到 `available` 已翻而 `missing_deps` 未写的中间态。
- 运行期自愈需加冷却窗（如 `_HEAL_COOLDOWN_SEC`）：装不上时每次工具调用都重试 = 每次都起一个 pip。

### 2.3 后台命令执行（app/tools/fundamental/shell_background.py）

后台 Shell 命令的生命周期与查询单源。后台命令**默认无超时**，故等待必须与工具共享线程池隔离，否则卡死后台永久霸占 `tool-sync` 池致全站工具饿死（系统级卡死）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `run_shell_background` | 启动后台命令并立即返回；`popen_factory` 由调用方注入以复用四种 shell 装配；`success_codes` 与前台同语义 | command, shell_type, cwd, task_id, cmd_short, popen_factory, timeout=None, success_codes=None | dict（build_success 标准格式） |
| `bat_sidecar_path` | cmd 后台启动脚本路径**唯一真源**（生成与清理共用，消除两处推导漂移致 .bat 永不被删） | output_file: str | str |
| `kill_background_by_task` | 任务非正常终态时连带杀本 task 名下全部后台进程树 | task_id: str | int（终止数） |
| `kill_all_background` | 服务关闭时杀全部 running 后台进程树（防主循环关闭后子进程成孤儿跨重启） | reason: str = "shutdown" | int（终止数） |
| `cleanup_orphan_artifacts` | 启动期清理上一世残留产物（重启后注册表为空，惰性清理覆盖不到致磁盘泄漏）；只动 `bgsh_*` 命名空间且 mtime 早于启动时刻 | not_after: float | int（删除数） |

**实现要点**

- 等待走专用常驻池 `_BG_WAIT_POOL`（`WorkerPool`，容量=后台并发上限），与 `tool-sync` 池彻底隔离；共享池会让无超时后台永久占线程。
- 终态语义统一为 `outcome` 字段（`completed`/`failed`/`timeout`/`oversize`/`killed`），布尔 `timed_out` 信息量不足，查询方无法区分超时、超限与命令失败。
- 输出文件超 `tuning.shell_bg_max_output_mb` 即杀进程（默认 512MB，并发 5 条峰值约 2.5GB），防日志狂写把磁盘写满。
- 结果产物清理"先删产物、删净才 pop 注册表"，删除失败保留记录下轮重试，连续失败达上限才放弃（防注册表无限累积）。
- 等待 Future 被取消（主循环关闭）时须兜底杀进程 + 还槽，否则成孤儿进程且信号量永久泄漏。
- `run_shell_background` 与 `_bg_error` 的 `duration_ms` 是**启动动作**的实测墙钟耗时（`t0`/`_dur`），不等于命令运行时长；按规范 2.2 不设豁免，禁止硬编码 0。
- 注册表 `outcome` 初值 `"running"` 表示未结束，终态才写 `completed`/`failed`/`timeout`/`oversize`/`killed`；`status` 字段已废弃，状态判定只认 `outcome`。

---

## 三、Agent层（app/services/agent/ + app/services/chat/）

### 3.1 观察文本（observation_formatter.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `build_observation_text` | 构建观察文本 | execution_result, tool_name, tool_params | str |

### 3.2 步骤存储（storage.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `allocate_and_insert_message` | 预分配 assistant 消息ID + 插入空白行(幂等) | conn, session_id | int(message_id) |
| `append_execution_step` | 运行期逐步落库:一行=一步(task_id 缺失即抛, fail-loud; ON CONFLICT DO NOTHING 幂等) | conn, ai_message_id, session_id, step_index, step_dict, task_id, usage, user_message_id | None |
| `load_execution_steps` | 从 chat_task_steps 表组装步骤列表(v2.0 起不再回退读 chat_messages.execution_steps, 未命中返回[]; thought 经 `_strip_thought_content` 收口) | conn, ai_message_id, task_id | Optional[list] |
| `_strip_thought_content` | thought 步骤出参收口:剥 content, 只留 thought/reasoning(`load_execution_steps` 与 `load_steps_by_task` 共用, 两入口形状一致) | steps(list) | list |
| `finalize_message` | finally 轻量终态更新(content+status) | conn, message_id, content, status | None |
| `query_task_accumulation` | 读取任务级 token 累计(JSON, 缺行/缺键归一3键零值) | conn, task_id | dict |
| `query_session_accumulation` | 读取会话级 token 累计(JSON, 缺行/缺键归一) | conn, session_id | dict |
| `update_task_accumulation` | 任务级 token 实时累计(Db读-加-写, 影响0行显式告警) | conn, task_id, llm_call_count_token | None |
| `update_session_accumulation` | 会话级 token 实时累计(Db读-加-写, 影响0行显式告警) | conn, session_id, llm_call_count_token | None |
| `query_chain_accumulation` | 上下文链 token 累计(按context_root聚合, 排除当前任务, 计算派生不落库) | conn, context_root_task_id, current_task_id | dict |
| `fetch_session_user_message_pairs` | 重建"用户消息+其配对AI回答"有序列表(北京老陈 2026-08-22 铁律: chat_messages 只写严禁读; 从 chat_user_message LEFT JOIN chat_tasks 读取; 每项为一条用户消息及可选配对的AI回答, ai_message_id=None表示AI未生成; 供 get_session_messages/load_chain_messages_in_id_range/execution_stream 复用, DRY/复用优先; 不含 execution steps, 步骤经 load_execution_steps 另行读取; 2026-09-28 [76] 精确归属: JOIN 改 COALESCE(子查询 task_id=cum.task_id, 子查询 user_message_id=cum.id) 取 MAX(id), 注入行凭 cum.task_id 归任务、登记首条凭 cum.id 归任务, 删会话级模糊兜底防跨任务错配; 增返回 pair_task_id 供渲染层同任务判据) | conn, session_id, lower_id, upper_id | list |
| `load_chain_messages_in_id_range` | 按消息编号区间加载链内历史消息（`history_loader.py`，转公开 2026-12-14）：cum.id 落在 [lower_id, upper_id) 的用户消息与其配对步骤组装为 user/assistant/tool 序列；双边界缺一 fail-closed 返回空；供 start 增量/全量与 final 增量拼装共用同一加载口径 | session_id, context_root_task_id, upper_message_id, lower_message_id | List[Dict] |
| `load_anchor_delta` | 锚点增量共享加载（`history_loader.py`，2026-12-15 小欧按设计§10.2.1整改）：直连 DB 查锚点+按界加载与 start 现状同源，返回 `{"ok": bool, "anchor": Optional[dict], "messages": raw列表}`；下界为锚点后下一任务首条 uid（闭下界）；上界同为转载时刻 DB 尾排他哨兵（区间内 pair 加载其已落库 steps 至尾 pair 最后一个 step），final 传 `upper=None,include_current=True` 查行取哨兵（下一链任务首条 uid，未启动取本任务追加最大 id+1），start 经 db_ops 闭包传当前 uid 为哨兵（尾在当前 pair 之前）不查行 | session_id, context_root_task_id, current_task_id, *, include_current, upper_message_id | Dict[str, Any] |
| `build_history_context` | 构建 start 装配用的历史上下文（`history_loader.py`，2026-12-20 自 `agent_runner._build_history_context` 迁入）：命中同链摘要锚点返回增量 `{chain_summary_anchor, chain_delta_messages}`，无锚返回 `{previous_messages}` 全量；锚点查询/增量加载异常告警后退回全量（零退化）；空参守卫（session/db_ops/load_previous 任缺返 `{}`） | db_ops, session_id | dict |
| `reconcile_orphaned_tasks` | 启动期僵尸任务收尾(2026-09-29 L0 新增, 零 DDL 零新状态值; 启动时把崩溃遗留的 status='executing' 残行改 failed + error_type=task_interrupted; 按 start_time<boot_iso 判归属以降低多 worker 误伤; 幂等, duration 不补算) | conn, boot_iso | int(受影响行数) |
| `get_chain_summary_anchor` | linked 增量摘要锚点(2026-10-14 小欧新增): 取同链根内早于当前任务、task_summary 非空的最近前序任务行(带摘要锚点任务, 排除当前行与任意带摘要行; task_id/summary/uid+增量下界=锚点后下一任务首条 uid, 排除锚点任务追加行), 无则 None 走老路 | conn, context_root_task_id, current_task_id | dict 或 None |
| `save_chain_cover_summary` | linked 增量摘要写回单一出口(2026-10-14 小欧新增): 摘要写链内上一个任务行(下次锚点); 空摘要/无覆盖行/影响行≠1 返 None 仅告警 | conn, context_root_task_id, current_task_id, summary | task_id 或 None |
| `save_final_cover_summary` | final 压缩新摘要写口（2026-12-15 小欧按设计§10.3整改，`storage.py`）：条件直写本任务行 `task_summary`（下次 link 锚点；仅当本行摘要为空才写，已有非空锚点让位返 False）；空/纯空白、空 task_id 返 False，只改一列 | conn, *, current_task_id, summary | bool |
| `set_final_summary_status` | 终步摘要状态落库（`storage.py`，2026-12-15 小欧新增）：写 `chat_tasks.final_summary_status/error` 真源，状态词表只认 `task_constant.FINAL_SUMMARY_STATUSES`，行不存在返 False | conn, *, task_id, status, error="" | bool |
| `reconcile_pending_final_summary` | 启动收尾清扫（`storage.py`，2026-12-15 小欧新增）：残留 `pending` 统一置 `skipped`（不渲染徽标），幂等返行数 | conn | int |
| `get_task_detail` | C1 任务详情读口: `SELECT *` 后统一把内部快照列解析为契约字段(artifacts/process_events/`ref_ledger`/`tool_paths`), 内部 `*_json` 列不对外漏出; sessionModel 经 `parse_session_model` 派生 model/provider | conn, task_id | Optional[dict] |

### 3.2.1 事件 Journal（stream_event_journal.py，P3 新增 — [63] 3.6.3）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `append` | 单事件落库 chat_stream_events（基线形态；合批挂载点见 [63] 3.5.2，帧 1:1、seq 逐帧） | task_id, session_id, seq, event_type, payload | None |
| `read_after` | 回放读取 seq >= after_seq，同事务附终态存在性与归属 session_id；**列 seq 为 DB 权威序号**，payload 原样返回由调用方做类型闸门 | task_id, after_seq, limit=PAGE_SIZE(500) | (list[tuple[列seq, payload]], bool has_terminal, Optional[str] owner_session_id) |
| `is_producer_alive` | producer 存活判定：最近事件在 window 内写入即视为活着(3.7 第5步"后端已重启"前提校正, 零 DDL 判据)；**未来时间戳不判活**(时钟回拨/脏数据，容差 5s)，否则死任务永不收敛 | task_id, window_seconds=60 | bool |
| `get_persisted_task_status` | 终态权威 chat_tasks.status 唯一读取口（读 DB 持久行；与 task_state 的 get_running_task_status 读内存活跃表语义正交，严禁同名） | task_id | Optional[str] |
| `retention_cleanup` | 清理已终态且超保留期的事件；活跃/非终态永不删，end_time 缺失的终态按 created_at 双倍保留期兜底 | retention_days | int(清理 task 数) |

### 3.3 沙箱执行闸门（handlers/sandbox_gate.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `sandbox_precheck` | destructive级沙箱预检; 返回None=无需预检(safe级直通)/异常兜底(M4)也返回None直通 | safety_result, tool_name, params | Optional[PreCheckResult] |
| `sandbox_resolve` | 预检结果处置: 危险型失败→denied登记+error步骤; 未完成有效验证→复用HITL原语请用户裁决; 杜绝LLM原样重发死循环 | agent, step, call, tool_name, params, pre, safety_result, denied_list | Tuple[bool, list] |

> 落点说明(2026-08-25 小欧 合规重构): 原逻辑在 action_handler 内以嵌套闭包实现, 违反 1.3 公用函数规范(分层/先查后建/登记) 与 KISS-DIRECT(隐式捕获约10个外层变量); 现拆为 Agent 编排层模块级函数(依赖方向 handler→sandbox 单向, 无环), 逻辑零改动(复制不重写)。

### 3.4 服务模型配置解析（app/services/lifecycle/service.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `parse_model_params` | 解析 provider 配置的 model_params → (extra_body_params, context_length)；DRY 唯一权威(create_service_instance 与 stream_orchestrator L2 快照同用)；取值顺序 model_params.context_length > model_meta.context_length > llm.context_length_default > DEFAULT_CONTEXT_LENGTH，余量作 extra_body_params(无则 None)；**摘除契约**：model_params.<model>.<键> 显式 null/false = 从请求体移除该默认键（严格校验上游 400 适配，走配置不动代码） | provider_config: dict, model: str | Tuple[Optional[dict], int] |

> 落点说明(2026-09-01 小欧 复用优先/DRY 归一): 原逻辑双份嵌在 create_service_instance(service.py) 与 stream_orchestrator(L2 跨 provider 快照), 归一为本函数唯一权威, 消除双份漂移; 行为与历史一致(仅去重, 不改逻辑)。
> 摘除契约(2026-11-10 小欧): 方法名"配置级默认参数摘除"——base_service 合并层认显式 null/false 哨兵并移除该键; 未来任何严格校验上游拒收某默认参数 = 一行配置(model_params.<model>.<键>: null), 不动代码。

### 3.5 上下文压缩（services/agent/compaction/）

摘要生成与剪枝的公用原语（2026-10-08 摘要前降本接线时新增/修正）。降本原则：工具输出原文只对最近几轮有价值，故保尾区保留、更早的清零。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `prune_tool_output_keeping_tail` | 摘要降本策略（已接入 `start_step._compact_injected_history`）：保尾区 tool 结果原样保留，只清零更早的。边界由调用方给（`split_turn.find_tail_start` 按保尾预算算），故本模块不 import split_turn（零新依赖、职责不混）；不改入参，越界下标由切片语义兜住 | messages: List[Dict], tail_start: int | (新列表, 释放 token 估算) |
| `fc_atomic_units` | 把 assistant(tool_calls) 与其 tool 结果编成 FC 原子单元（整组取舍，永不拆散）。**唯一真源**：`fc_message_types.fc_atomic_units`（2026-10-20 小欧 由 compaction/prune 私有实现迁至协议层——prune 顶层 import message_builder，反向导入必成环；迁中立层后 message_builder 裁剪与 prune 价值保留共用一份）。调用方须按组整体取舍、组内升序展开，保证 assistant 恒在 tool 之前 | messages: List[Dict] | List[List[int]] |
| `validate_summary_or_return_empty` | 摘要结构校验（单函数，两摘要函数共用）：空响应/长度下限/模板段清单齐全/拒绝开头/压缩比，任一不过返空串走零退化；阈值优先读 `tuning.compaction.summary_min_chars`（缺省 200） | text: str, source_char_count: int = 0, *, template_spec | str（有效原文/空串） |
| `estimate_tokens` | **chars→token 估算唯一实现**（`services/agent/agent_utils.py`，与系数真源 `agent_utils.CHARS_PER_TOKEN` 同文件）：`int(len(str(content))/CHARS_PER_TOKEN)`。2026-10-30 收口 `prune._released_tokens` 与 `refs.budget._tokens_of` 两份同款单行（DRY）；2026-10-31 文件由 `token_estimate.py` 改名并入 `agent_utils.py`。口径只算文本，不算消息列表的 tool_calls 结构开销（那属 `MessageBuilder._estimate_tokens`） | content: Any（None/空 → 0） | int |
| `compress_summary_threshold` | **压缩摘要 limit 唯一真源**：`int(context_window_tokens × tuning.compaction.start_limit_ratio)`（缺省 0.5）。消费方 `start_step._maybe_compact_injected_history`（超窗判定）与 `_assemble_anchor_delta`（增量阈值）。术语：「限制系数」只服务压缩摘要，勿与 loop 裁剪「调节系数」混用 | context_window_tokens: int | int |
| `trim_budget_base` | **loop 裁剪预算基准唯一真源**：`context_window_tokens - tuning.trim.compaction_buffer - tuning.trim.tools_token_reserve`。消费方 `MessageBuilder._trim_signal`（信号三元组）、`get_loop_trim_trigger_threshold`、`trim_queue_budget`、`refs.limits.budget_base_of`（引用域同口径） | context_window_tokens: int | int |
| `get_loop_trim_trigger_threshold` | **loop 裁剪触发阈值唯一真源**：`int(trim_budget_base(context_window_tokens) × tuning.trim.trigger_ratio)`。消费方 `trim_trigger_line`（封顶后供 `_trim_signal` abs_trigger 与 `trim_history` 出口取小）、`start_step`（start 阶段收缩目标线） | context_window_tokens: int | int |
| `trim_trigger_line` | **loop 有效触发线唯一真源**（2026-12-12 小欧 登记）：`min(get_loop_trim_trigger_threshold(context_window_tokens), tuning.trim.trigger_max_tokens)`（缺省 100000）。大窗口模型(1M/4M)防触发线随窗口等比放大；消费方 `_trim_signal`（abs_trigger）与 final 压缩判定（`final_summary.should_final_compact` 经 `_line` 传参） | context_window_tokens: int | int |
| `trim_exit_budget` | **loop 裁剪出口唯一真源**（2026-12-12 小欧 登记）：`min(trim_queue_budget(context_window_tokens), trigger_max_tokens × 调节系数²)`。保持"出口低于触发线"不变式，防大窗口下裁完仍触发、每轮空转；消费方 `trim_history` | context_window_tokens: int | int |
| `trim_queue_budget` | **loop 裁剪队列预算唯一真源**：`int(trim_budget_base(context_window_tokens) × trigger_ratio²)`（触发线之上再乘一次系数，保证裁完必低于触发线，否则裁了仍触发即死循环）。消费方 `trim_history`（再扣保护区占用） | context_window_tokens: int | int |
| `trim_history`（纯函数，文件 `compaction/trim_conv_history.py`，2026-12-12 小欧 登记） | **loop 裁剪纯列表手术唯一真源**：循环删队列里最旧的工具轮（一次 loop=assistant(tool_calls)+其 tool 结果）直到粗估≤出口预算；保护区（最近 N 个工具轮）在循环外算一次定死；头+保护>出口且未溢窗时不裁；真溢窗时例外继续裁；被删轮是其任务轮最后一个轮时连 user 一起删。编排（信号/冷却/标志位/日志）仍在 `MessageBuilder.trim_history` | messages, exit_budget, keep_recent_rounds, trim_base_limit | (新列表, did_trim) |
| `keep_valuable_messages`（`compaction/prune.py`，2026-12-14 小欧 改造判法登记，仍为未接线备用件） | **按价值保关键轮的 FC 整组装箱**：基线分（role 六档，`_value_weight`）+ 四路修正（tool 报错标记/正文裁定词/写类工具名、显著 token 后文引用、相对位置时序、token 成本惩罚，修正值归 `compaction_constants.VALUE_SIGNAL_*`）→ `_value_score`；结构锚（history_mem/system/摘要锚前缀）无条件保留；组分取组内最高、整组不拆、原序还原。纯文本扫描零 LLM；装箱与评分成本均走传入 estimator 同尺，返回浅拷贝不改入参 | messages, budget_tokens, estimator | List[Dict] |
| `distill_fc_rounds`（`compaction/prune.py`，2026-12-14 小欧 新建，未接线） | **FC 轮级蒸馏**：按 conv 列表的 FC 轮区间（1 基、自最前面数、两端可反、越界夹取）把每一整轮（assistant 决策 + 其全部 tool 结果）整组折叠成一条索引 assistant 消息（`[FCn] 意图、工具(关键参数)→成败、体积、首行、错误行`，多调用最多 3 行），插入原位置、不带 `tool_calls` → 两端同时移除，不产生 dangling FC 对；组内总字符 < `DISTILL_ROUND_MIN_CHARS` 或蒸后不省 token 的轮跳过；`keep_raw=True` 时整组原文存 `_round_raw`（接入时须把 `_distilled`/`_round_raw` 一并加入 `_COMPACTION_TEMP_KEYS` 剥离）；常量归 `compaction_constants.DISTILL_*` | messages: List[Dict], from_round: int, to_round: int = 1, *, keep_raw: bool = False | (新列表, 释放 token 估算, 蒸馏轮数) |
| `use_tool_observation`（`compaction/prune.py`，2026-12-14 小欧 新建、2026-12-14 整改末标记截断/不改入参后定回本名，未接线） | **观察段截断**：tool 结果只保留 llm_data 渲染段（观察行、状态、参数、metrics），丢弃末尾 data 详情段（取最后一个 `详情:`/`错误详情:` 标记截断，正文前段同字样不误切）；assistant 与 FC 配对不动；被截消息浅拷贝存 `_raw`、标 `_compressed`，入参元素不改；无标记/非 str/不省 token 则原样保留（天然幂等） | messages: List[Dict] | (新列表, 释放 token 估算) |
| `load_summary_template_spec` / `SummaryTemplateSpec` | 摘要模板加载单源（`summary_prompt.py`，2026-12-12 小欧补登；2026-12-15 小欧修订）：读 promptassets txt→剥头注→%%TAIL%%切分→一级段校验构建→原子快照缓存（锁内 stat+读，mtime 热更，校验失败回退同场景内建常量；段数可变≥1；一级段名首字符须英文字母、后续仅英文字母/数字/空格/下划线/连字符（中文/数字开头/方括号等不识别）；二级子项仅填写指引不解析不校验，缓存键含场景）；template_spec 必填贯穿 `validate_summary_or_return_empty`，禁默认重载双快照；2026-12-15 小欧 双键已接线：`summary_template_filename_start`（start 场景）与 `summary_template_filename_loop`（loop 场景）由 `loop` 必填关键字参分派，缺失/校验失败回退同场景常量（start=`SUMMARY_TEMPLATE`，loop=`SUMMARY_TEMPLATE_LOOP`），禁串场景 | `*, loop: bool` | SummaryTemplateSpec |
| `build_db_ops` | db_ops 命名空间唯一构造点（`chat/stream_orchestrator.py`，2026-12-15 小欧新增）：首发/resume 共用，绑定 task_id/session_id/user_message_id/history_root 并注入 load_previous/load_anchor_delta 闭包与任务级读写回调；两入口原手写构造收口于此，消重复与死登记 | `*, agent, task_id, session_id, user_message_id, history_root, user_input, context_link_mode, context_root_task_id, creation_source` | SimpleNamespace |
| `finalize_task`（db_ops 能力） | 终态写单一事务（2026-12-20 自 `agent_runner._finalize_task_db` 迁入）：`update_task`（含 end_time/duration/权威累计/tool_paths 派生/artifacts）+ 回填 `chat_user_message` final（锚守卫、ModelRef 归一、accumulated_usage），返回回填是否成功 | conn, *, status, response, total_steps, error_type, error_message, saved_content, saved_thought, llm_call_count, retry_count, duration, steps, artifacts | bool |
| `generate_summary_from_entire_history` | 整段历史一次压缩成摘要（唯一接入主链路，`compaction/summary.py`）：全量消息截断后喂 LLM，段落校验不过返空走零退化；2026-12-15 小欧 `template_spec` 改必填关键字参（删内部加载，场景由调用方注入） | llm_agent, messages: List[Dict], *, template_spec | str |
| `generate_merged_incremental_summary` | 增量消息并进旧摘要生成新摘要（降本变体，`compaction/summary.py`；final 压缩同函数换 loop 模板复用）：只喂增量消息＋旧摘要作底，合并为一份摘要文本；2026-12-15 小欧 `template_spec` 改必填关键字参（删内部加载，场景由调用方注入） | llm_agent, delta_messages: List[Dict], previous_summary: Optional[str] = None, *, template_spec | str |
| `estimate_summary_fed_messages_tokens` | 按喂入截断口径估算摘要请求喂入消息部分的 token 数（单条 tool 内容截到 `SUMMARY_TOOL_CONTENT_MAX_CHARS` 后估；不含模板固定开销），与摘要构造同一截断口径 | messages: List[Dict], tool_content_max_chars: Optional[int] = None | int |
| `normalize_persisted_messages` | 持久化原始消息归一（`compaction/assembler.py`，与 start 共用单源）：tool_calls 逐元素校验、畸形剥离、末尾剪孤儿；`drop_last_user=False` 保留末条 user（增量段防断链） | persisted_messages: List[Dict], drop_last_user: bool = True | List[Dict] |
| `remove_leading_summary_source_labels` | 删摘要正文开头的来源标签（可多层，`compaction/summary.py`）：落库带 `[本次摘要]: `、读回再标 `[往次摘要]: ` 的双层标签统一剥净 | text: str | str |
| `get_summary_overwindow_threshold` | start 摘要前超窗判定线唯一真源（`agent_utils.py`）：`int(context_window_tokens × tuning.trim.trigger_ratio)`，与 `get_loop_trim_trigger_threshold` 分工（判定 vs 目标） | context_window_tokens: int | int |
| `get_protected_rounds_from_config` | 保护轮数配置取值唯一真源（`agent_utils.py`）：读 `tuning.trim.keep_recent_rounds` 并夹取 [5,20]，start 尾部轮与 loop 保护区同源 | 无 | int |
| `get_trim_trigger_max_tokens` | 触发线上限配置取值唯一真源（`agent_utils.py`，2026-12-15 小欧新增）：读 `tuning.trim.trigger_max_tokens`（缺省 `TRIM_TRIGGER_MAX_TOKENS`），非法值（非数值/bool/≤0）兜底常量；`trim_trigger_line`/`trim_exit_budget` 经本函数取上限，final 判定经 `trim_trigger_line` 间接共用 | 无 | int |
| `should_final_compact` | final 触发纯判定（`compaction/final_summary.py`，2026-12-15 小欧新增；2026-12-19 小欧改收调用方以 `trim_trigger_line` 单点求值的 `trigger_line` 必填回归纯判定；FinalStep 三态已在 prepare 同步前置早门校验）：linked 且整段 delta FC 轮数 > 保活轮 且拼装增量全量估算 > 传入有效触发线（均严格大于） | *, linked, fc_rounds, delta_tokens, keep_rounds, trigger_line | bool |
| `assemble_final_delta` | final 输入拼装（`compaction/final_summary.py`，2026-12-15 小欧新增）：`load_anchor_delta(include_current=True)` 取锚点后至本任务 final 增量，旧摘要剥标签 + `normalize_persisted_messages(drop_last_user=False)` 归一，返回 (旧摘要纯正文, 增量) | agent | Tuple[str, List[Dict]] |
| `prepare_final_compaction_outcome` | final 调用 LLM 前同步前置（`compaction/final_summary.py`，2026-12-15 小欧新增；子模块路径调用）：落库完成后、后台启用前由收尾段同步执行三态门→拼装→双阈值全量判定→超窗三步 feed（判定线=裸窗口 ctx、不乘系数不用 100K，逐级复算打 log），不通过返 (None, "") 不建后台任务，异常返 (None, 归因)，通过返 ((旧摘要, 处理后消息, 处理后 token), "") | agent | Tuple[Optional[Tuple[str, List[Dict], int]], str] |
| `register_final_compaction` | final 压缩登记入口（`compaction/final_summary.py`，2026-12-15 小欧新增；包级统一导出）：收同步前置结果登记后台协程并强引用防 GC、task_id 防重，无运行事件循环返 None；全仓唯一调用点 `agent_runner` 终态落库成功后单点（先同步前置再登记：react_loop 收尾时末步与最终答复未落库，异步拼装查 DB 必缺尾） | agent, prepared | Optional[asyncio.Task] |
| `execute_final_compaction` | final 后台执行（`compaction/final_summary.py`，2026-12-15 小欧新增；包级统一导出）：仅独立活客户端→loop 模板增量生成（内部校验）→加往次标签写回本任务行；失败 False 不重试、全程留痕 | agent, prepared | bool |
| `mark_final_summary_status` | 终步摘要状态落库并播报（`compaction/final_summary.py`，2026-12-15 小欧新增；子模块路径调用）：先写 `chat_tasks` 状态真源再播报 `task_final_summary` 唤醒事件（事件不落库），落库失败只告警返 False 不抛 | agent, status, error="" | bool |
| `fmt_tok` | **token 体积紧凑文案唯一真源**（`services/agent/agent_utils.py`）：`<1000` 原值、`≥1000` 折K一位、`≥1_000_000` 折M一位，带 `tok` 单位（如 `500tok`/`38.0Ktok`/`1.5Mtok`）。2026-11-07 小欧 新建收口：消费方 `start_step` 摘要提示（全量/增量两路 log_print+SSE notice）、`react_step` 裁剪 notice、`refs.notice._tokens_text`（引用回执文案）——原各处原始 int 内联或 `_tokens_text` 私有只到k档，DRY 收口为公有 K/M 两档 | n: int | str |

> 落点说明(2026-10-08 小欧): 真实 205 条实测，未降本 feed 135362 tok；本策略降至 86472 tok（省 36%）且摘要保住可核对的具体数字/签名/时间戳（纯全清零版 83673 tok 但摘要仅 1521 字符且失掉证据）。开关见 `compaction_constants.SUMMARY_PRUNE_TOOL_OUTPUT`，置 False 即刻回退全量喂。
> 2026-10-20 小欧: `fc_atomic_units` 唯一真源已迁至 `services/agent/fc_message_types.py`（协议层，零依赖），本模块 `keep_valuable_messages` 与 `message_builder` 裁剪复用；本表保留于 3.5 节以示与降本链路的关系。

### 3.6 会话使用目录（`services/chat/workspace_service.py`）

**会话使用的目录**（本次任务产物落在这里）的存储与落值（2026-10-10 新增，2026-10-10 概念订正重写）。⚠ **授权目录不在本模块** —— 授权目录归全局配置管（`workspace.allowed_dirs` / `project_root`）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `ws_prop_value` | **属性归一化唯一源（入库值）**：None/空→read_write；中文标签→机器值；自定义原样保留。纯文字标签不做权限判定 | raw | str |
| `ws_prop_label` | **属性展示/注入唯一源**：机器值→中文标签；自定义原样；缺失→读写工作区 | raw | str |
| `_normalize_ws_meta` | **属性/备注归一化唯一源**：trim→空归默认→超长截断→memo换行转空格。非法值放行不拒单 | prop, memo | tuple[str, Optional[str]] |
| `get_session_workspaces` | 读该会话使用的目录行（含属性/备注/默认标志，`ORDER BY rowid`） | conn, session_id | list[Row] |
| `_normalize_ws_path` | **归一化唯一源**：空串/非绝对/超长硬拒 → resolve + 去尾分隔符，**保大小写入库**。⚠ 空串必须硬拒；仍可能抛 OSError/ValueError，调用方必须捕获 | p: str | str |
| `_ws_deny_reason` | 会话目录**合法性判据**：`_is_forbidden_path` **串联** `validate_path(mode="write")` 的 `category=="system"` + 宽根规则 | p: str | Optional[str] |
| `_is_broad_root` | 宽根判据：家目录本身及其上级禁；家目录**之内**不拦。**fail-closed**：解析异常按宽根拒绝 + 告警 | p: str | bool |
| `_ws_precheck` | 逐条走合法性判据，返回被拒清单（不抛异常，调用方整单 422） | paths: list[str] | list[dict] |
| `set_session_workspaces` | **PATCH 唯一写入口**：数量先拦 → 归一化 → 去重(casefold 键) → 预检 → 写库。入参固定 list[dict]（path/workspace_property/memo），不收 list[str]。⚠ **只改数据库行，绝不删除磁盘目录** | conn, session_id, items: list[dict] | list[dict] |
| `_ws_apply` | 覆盖写（PATCH 唯一写库实现）：DELETE 全删 → executemany INSERT(path, prop, memo, is_default)。is_default 按 path 继承旧默认行 | conn, session_id, entries: list[tuple] | None |
| `classify_workspace_rows` | **过滤唯一真源**：行→(有效条目集 `list[tuple]`, 不可用清单)。属性/备注/默认标志只透传不参与裁决；禁区判定先于存在判定；`is_dir()`；unusable 带机器可读 `kind` | rows | Tuple[list, list] |
| `reconcile_session_workspaces` | **创建新Task唯一落盘入口**：默认工作区始终存在（项目根感知+旧默认降级）→ classify 裁决 → 禁区行清库 / 缺目录建目录 → 返回四元组 | conn, session_id | list[tuple[str, str, Optional[str], bool]] |
| `_load_workspaces_conn` | 任务快照源：读行→过滤（复用 classify），不可用行告警；返回四元组供 _load_ws_snapshot 构造 | conn, session_id | list[tuple[str, str, Optional[str], bool]] |
| `_build_default_workspace_dir` | 默认目录名 = `{项目根}\{时间}-{会话标识前4位}`（编排器下沉至此；BUG-13 撤回：完整 session_id 属过度工程，已恢复 [:4]） | session_id: str | Optional[str] |
| `session_exists` | 会话存在且未删才放行（`COALESCE(is_deleted,FALSE)`，NULL 按未删）；否则端点返 404 | conn, session_id | bool |

> 落点说明(2026-10-10 小欧): ①判据接全局 `validate_path` 是会审关键修正。②**10轮会审20bug已修**(v5.5)：过滤收敛到 classify 单一真源（删 `load_effective_workspaces` 死函数、删 `(path,恒0)` 裸 tuple）；`is_dir()` 拒文件；上限前置；NULL 用 COALESCE；宽根 fail-closed；存值保大小写 + 库级 NOCASE；快照 build 去嵌套。（BUG-13"目录名前4位重名"系误报已撤回：验证场景系人为构造，真实概率可忽略，恢复 [:4] 原设计。）常量 `MAX_WORKSPACES=64` / `MAX_PATH_CHARS=240` 同文件定义。
> 2026-10-28 小欧 - [54]全链路重构: 新增 `ws_prop_value`/`ws_prop_label`/`_normalize_ws_meta`（属性归一化唯一源）；全链路四元组化(prop/memo/is_default)；reconcile 重写为始终创建默认工作区(项目根感知+旧默认降级)。标注字段不参与安全判定。
> 2026-10-30 小欧 - [54]三堂会审整改: ①`_ws_apply` 默认标志按 path 继承, 不做"首条顶上"兜底(定案A/B: 兜底会把用户目录误标为默认区, 破坏"删除后重建"); ②`_backfill_ws_default_legacy` 存量库一次性识别老默认目录并置 is_default=1(门控: 仅 is_default 列本次新加才跑, 防复活已删默认行); ③`_verify_ws_columns` 启动期 fail-loud 校验三标注列; ④新增常量 `MAX_WS_INJECT_CHARS=4096`(prompt注入块体积上限)。

### 3.7 LLM 调用层（`services/agent/llm_call.py`）(2026-10-20 新增 §, 小欧)

全系统「发起 LLM 调用」唯一入口层（原 `llm_stream.py`, 8.5 拆分改名）。`call_llm_text_task` 原为压缩摘要私有 `_extract_response_content`, 按 北京老陈令(2026-10-20) 升格公用并**宿主迁至本模块**(SRP 归位: 通用纯文本调用不属压缩摘要引擎; 逻辑逐行复制零变化, `compaction/summary.py` 改薄引用, 两摘要函数调用点零变化)。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `call_llm_text_task` | 通用「纯文本任务」LLM 调用: 先问 provider 适配器 `callTextForTask` 接管(zen 免费层经此补 `GATE_STUBS` 门禁), 未接管回落 `call_llm_with_fallback`(openai_tools 恒 None 纯文本）。摘要主链与工具层共享(fetchpage prompt 提取经 `tool_executor` 注入 `app.tools.context._current_text_task` ContextVar 回调消费——工具层禁 import app.services 的守护合规管道), 任何 provider/model 通用。不抛异常, 失败/错误响应返回空串由调用方自定降级 | llm_agent: Agent 对象(须含 .llm_client / _task_llm_model), feed: List[Dict](任意 role) | str（最终正文/空串） |

### 3.8 引用处置观测（`services/refs/notice.py`）(2026-10-30 新增 §, 小欧)

引用在 `services.refs.pipeline.prepare_refs` 裁决完成后、进入 loop 之前的一段可观测链路。核心纪律：**`summarize_refs` 是日志与 SSE notice 的唯一数字源**（两通道逐项可对账）；**引用正文永不落日志**（正文只留在 `agent._start_meta["refs"]`，日志只有条数/路径/行区间/字符/token/reason）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `summarize_refs` | 处置汇总（唯一数字源）：`files` 去重路径数（整份与区间同 path 只算 1）、`fragments` 带 lineRange 条目数、`items` 实际进入 prompt 条目数、`tokens` 进入正文的 `estimate_tokens` 合计、`rejected` 回执条目数 | final_refs: List[Dict], notices: List[Dict] | Dict[str, int] |
| `refs_counts_text` | 计数文案：无片段→`N 个文件`；有片段→`N 个文件、M 个行片段（共 K 项）`（片段与文件不可相加，故显式给总项数） | summary: Dict[str, int] | str |
| `report_refs` | 落日志：1 行汇总（`log_and_print`，行首 `OK`/`BLOCKED`，`paths=` ≤5 条、**路径与行区间完整不截断**，超条数以"另N条"计数）进控制台+文件；明细 ≤5 行（进入项给 span/chars/tokens/path，未进入项给 reason/detail/label）仅进文件，超出写"明细另 N 条已省略"。调用方只在 `refs` 非空时调 | scope: str, summary, final_refs, notices | None |
| `build_refs_ready_notice` | 组 `refs_ready` 通知载荷（走既有 `notice` 信封，无结构化 refs 字段）：`items>0` → `phase=done`（`引用进入本轮：…` / 插话前缀 `插话引用进入：`）；否则 `phase=failed`（`引用全部不可用：N 项未能进入本轮，请求已阻断`）。token 文案 <1000 显原值、≥1000 折 k 一位 | scope: str, summary | Dict（type/kind/phase/content/step） |
| `create_refs_ready_event` | 组 `refs_ready` 的 SSE 帧（首发 `yield`；插话取 `build_refs_ready_notice` 载荷经 `_emit_to_target` → 目标任务 buffer publish 下发，新 POST 流前端只 `readToEnd` 收不到 `yield`） | scope: str, summary | str（SSE 帧） |

> 载体纪律（与 `refs_notice` 同）：首发路径是新建任务流，前端 pump 直接消费，`yield` 即可见；插话路径帧发在新 POST 流上，必须经目标任务 buffer 下发才能到前端。`refs_ready` 只发 `done`/`failed`、不发 `start`（`start` 会占住位置2 抢主任务提示）；对应前端位置2 的 `notice done` 已收紧为"只清自己 kind"（`useTaskInfo.ts`），避免插话的 `refs_ready_done` 抹掉主任务"生成摘要中"。登记点：`NOTICE_KINDS`（`services/agent/steps/__init__.py`）与 `execution.ts` 通名同步。

---

### 3.9 附件服务（`app/attachments/`）(2026-11-10 新增 §, 小欧)

附件从上传落盘到注入 prompt 的唯一链路：`attachment_service`（落盘/查/删/抽取状态）、`extract`（五分类与注入文本）、`collect`（产物收编）、`local_import`（同机导入）。纪律：**注入文本只在 `build_inject_text` 产生**；**读盘复用 `browse_service`，不另写解析器**；失败由 resolver 折算 `attachment_failed`，本层不吞。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `save_bytes` | 附件落盘唯一实现：sha256 去重（同会话同内容复用行）、写 `attachments/`、分类、落 DB | session_id: str, name: str, data: bytes | Dict（附件行） |
| `save_generated_bytes` | 生成产物（系统产出）落盘口：不校验会话存在/不计配额/不限单文件，落 `get_tool_dir("attachments")`，登记失败仍返回同构磁盘行 | session_id: str, name: str, data: bytes, mime: str = None | Dict（附件行） |
| `rel_to_root` | 绝对落盘路径 → 相对 posix 路径（对外展示/引用口径） | stored_path: str | str |
| `ensure_session_attachment_dir` | 确保默认工作区存在并返回其 `attachments/` 目录 | session_id: str | Path |
| `classify` | 五分类唯一真源：image/video/richdoc/text/binary；扩展名优先，mime 仅无扩展名时辅助 | stored_path: Path, mime: str, size: int | str |
| `build_inject_text` | 按 kind 生成注入文本（正文/档案卡），失败抛异常交 resolver 折算 | att: Dict | str |
| `collect_artifact` | 产物收编：工作区内 `referenced`，区外复制为 `copied`，缺失报 `NOT_FOUND` | session_id: str, source_path: str | Dict |
| `is_local_request` | 同机判定：直连对端回环/本机网卡地址（受信代理后才采信 XFF 最右一跳） | request: Request | bool |
| `import_local` | 同机本地导入：仅同机可用，复用 `save_bytes`，路径限定可读根集合 | session_id: str, path: str, request: Request | Dict |
| `mark_extract_result` | 抽取结果回写：`extract_status`/`extract_chars`（成功/失败各记一次） | attachment_id: str, chars: int, ok: bool | None |

### 3.10 素材包（`app/material_packs/material_pack_service.py`）(2026-11-10 新增 §, 小欧)

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `list_packs` | 列出全部素材包（含条目），按更新时间倒序 | 无 | List[Dict] |
| `create_pack` | 新建素材包；同名（忽略大小写）→ `PACK_NAME_CONFLICT` | name, note, group_name, items | Dict |
| `update_pack` | 更新包信息/条目：传 `items` 整包覆盖，传 `[]` 清空，不传不动 | pack_id, name, note, group_name, items | Dict |
| `delete_pack` | 删包及其条目行；磁盘文件保留 | pack_id: str | None |

### 3.11 视觉通道（`app/services/agent/vision.py` + `media_payload.py`）(2026-11-10 新增 §, 小欧)

`vision` 只做识别/判定/占位，`media_payload` 只造 part；**能力判定单一真源**（实测 > 声明），**wire 展开只在 `react_step` 落盘/日志之后**。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `supports_image_input` | 模型是否接受 image 入参：有实测按实测，无实测回落 `input_modalities` | llm_model | bool |
| `accepts_inline_image` | 能否发内联图：实测 `none` 为 False，未测照发（不改变既有行为） | llm_model | bool |
| `accepts_remote_url` | 能否发外链图：仅实测 `accept.image ∈ {url,both}` 为 True，未测一律 False | llm_model | bool |
| `split_vision_refs` | 按 `kind=attachment 且 mime=image/*` 拆分 refs 为（文本, 图片） | refs: List | Tuple[List, List] |
| `image_slot` | 生成图片占位 `[[IMAGE_ATTACHMENT:<id>]]`；无 id 退化为空串 | ref: Dict | str |
| `expand_image_slots` | wire 展开：占位/显式外链 → OpenAI parts；都无则原样返回 str | text: str, allow_inline: bool, allow_url: bool | str \\| List |
| `inline_limit_bytes` | 内联上限字节（`media.inline_limit_mb`，默认 2MB） | 无 | int |
| `url_reject_reason` | 外链准入：本机/内网/保留/CGNAT/组播/非图片后缀 → 非空原因 | url: str | str |
| `build_url_part` | 外链 part 构造（只放 URL，不下载不转码） | url: str | Tuple[Optional[Dict], str] |
| `build_media_part` | 媒体 part 唯一构造：外链直传/压缩/内联/文字降级 | kind: str, attachment: Dict | Tuple[Optional[Dict], str] |

### 3.12 会话清理与工具路径派生（`services/chat/session_service.py` + `storage.py`）(2026-11-18 新增 §, 小欧)

历史页批量清理与「工具触达路径」快照的公用函数。派生口径与前端 `toRelativePath` 对齐（根内得相对 posix、根外/URL/越界段丢弃），在线收尾落库与存量回填脚本共用同一实现。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `_tool_path_relative` | 工具入参路径 → 项目根相对 posix 路径**唯一归一口径**：绝对路径走 `browse.root_relative`（根外 None），相对路径归一不按进程 CWD 解析；URL/scheme/控制字符/`..` 越界段一律 None | raw: str | Optional[str] |
| `derive_tool_paths_from_steps` | 从 execution_steps 派生工具触达相对路径（去重保序）：只取 `type=action` 步的 `tools[].params.path`，经 `_tool_path_relative` 归一；agent_runner 收尾落库与 `backfill_tool_paths` 共用（DRY） | steps: list | list[str] |
| `_active_session_ids` | 在跑任务所属会话集合：内存 `running_tasks`(running/paused) ∪ `list_running_tasks(conn)`（含重启遗留任务），`None` 剔除。清理时"宁少删不误删"的唯一判据 | conn | set[str] |
| `cleanup_sessions` | 历史页批量软删：`invalid`=空壳会话（无用户消息且无任务；`is_valid` 只是创建入参+存消息后自愈置真，不作判据，否则会连有消息但标记未翻真的会话一起删）、`older`=updated_at 早于 N 天；命中集先扣活跃会话，执行前二次取活跃集；`preview=True` 只统计且 `session_ids` 返回空（未删的 id 不得给前端清 Store）；`deleted` 按 UPDATE rowcount 累计 | mode: str, days: int, preview: bool | dict |

### 3.12.1 跨会话终态对账读口（`services/chat/storage.py` + `api/v1/sessions.py`）(2026-12-22 新增 §, 小欧)

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `list_recent_ended_tasks` | 顶栏完成角标差量对账真源：只读 chat_tasks 终态行（`COALESCE(end_time, updated_at) AS finished_at` 本地 ISO），JOIN 排除软删会话且过滤缺 task_id 行，`since_ms` 非空时毫秒精度取 `>=`，按 finished_at ASC 限 `limit` 最早终态（前端分批拉尽），逐行补 `finished_at_ms`（解析失败为 null）；路由 `GET /sessions/tasks/recent-ended` 定义在 `/sessions/tasks/{task_id}` 之前，仅收 `since_ms` — 小欧 2026-12-22 | conn: Connection, limit: int, since_ms: Optional[int] = None | List[Dict[str, Any]] |

### 3.13 生成回调与厂商字段落地（`services/agent/media_generate.py` + `utils/vendor_spec.py` + `tools/media/`）(2026-11-21 新增 §, 小欧; 2026-11-27 vendor_spec 迁 utils, 小欧)

会话生图/生视频工具取产物的唯一回调口，以及「厂商响应 → 落点」的口径：**规格拼进 summary（一句通顺中文）**、**模型与规格及有价值标量进 metrics**、**other_data 只装厂商返回的 token 用量数字**。成功 summary 不复述产物指针（URL/路径在 data，重复即噪音）；厂商响应的过程量（created/completed_at/progress/status/input_* 原文）不落库，用完即弃。

标准规格：图像=尺寸/格式/用时；视频=时长+清晰度/质量档/用时；用时取厂商任务时间戳，映射不到即不显示。

失败语义：**没交付产物就不算成功**——b64 落盘失败（模型已生成、本地产物丢失）报 `error` + `ERR_GENERATE_PERSIST_FAILED`，厂商什么都没回报 `error` + `ERR_GENERATE_REJECTED`，只有队列满/网络/超时这类未定才报 `warning` + `ERR_GENERATE_INCOMPLETE`。b64 内容只走内存交接，绝不进 data / llm_data / other_data。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `invoke_generate` | 生成回调主入口（kind=image/video），工具经 `get_current_generate_callback` 注入后调用；产物 url 直回，只有 b64（如 SenseNova）时经 session_id 落盘为 attachment 回 file_path；异常一律回 `ok=False` 不抛，由工具收口 | kind, model, prompt, session_id, ... | Dict: {ok, settled, url, b64, file_path, attachment_id, reason, meta, vendor_duration_ms} |
| `_save_b64_attachment` | 生成产物 b64 → 会话附件（系统产出专用写盘口，后缀按字节真实格式定）：解码失败属确定性失败不重试，写盘/登记失败线性退避重试 3 次（杀软占锁等瞬时故障），全败返 None 由工具报 error | b64, session_id, kind, stem | Optional[Dict]: {attachment_id, file_path, name} |
| `vendor_duration_ms` | 厂商侧任务用时（毫秒）：时间戳别名表取 start→end（created_at/created/started_at → completed_at/completed/finished_at），缺任一端或倒挂返回 0，13 位毫秒时间戳不重复乘 1000；与工具墙钟 `duration_ms` 互补（墙钟含排队提交与轮询粒度，实测 525.6s vs 厂商 461s） | meta: Dict | int |
| `build_vendor_spec` | 厂商 meta → `(metrics 规格项, summary 规格尾段)`，**标准键映射唯一真源**：图像 size/format，视频 seconds/size/quality，按候选键名优先级取首个非空标量（顶层优先、`data[0]` 兜底，mime 取子类型）；未命中即不出现，不猜不编造；值统一 `{value,text}` 形（前端工具行标签只认 text/value，裸标量渲染成空）；用时统一拼「用时 N 秒」 | kind, meta, duration_ms | Tuple[Dict, str] |
| `build_vendor_fields` | 生成回调出参 → `(metrics, 规格尾段, other_data, 实际模型)`：metrics = 模型（厂商回显优先）+ 规格 + usage 摘要（total/output_tokens）+ 有价值标量（`revised_prompt` / `error_code` / `request_id`，失败态另加 `task_id`）；other_data 只装 usage 数字原样键名，无 usage 则为 None；`vendor_duration_ms` 缺失时从 meta 自算；模型直回第 4 项，调用方不再从 metrics 反查 | kind, result, effective_model | Tuple[Dict, str, Optional[Dict], str] |

### 3.14 数据目录与库文件路径（`app/db/database.py`）(2026-11-21 新增 §, 小欧)

库文件从数据根平铺改为 `db/` 子目录后的三个路径口。解析口径与 `resolve_db_dir()` 同源（`OMNIAGENT_DATA_DIR` 优先，否则 `~/.omniagent`）；`get_conn` 在首次连接前调用 `ensure_db_layout()` 完成一次性迁移（copy-校验-删旧，幂等）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `resolve_db_dir` | 数据目录唯一解析点：`OMNIAGENT_DATA_DIR` 优先，否则 `~/.omniagent`；惰性解析（不在导入期冻结） | 无 | Path |
| `db_dir` | 库目录 `{数据根}/db` | 无 | Path |
| `db_file_path` | 库文件绝对路径唯一拼装点 `{数据根}/db/{库文件名}`（文件名真源 `_DB_FILES`）；纯路径不建目录 | db_name: str | Path |
| `ensure_db_layout` | 历史平铺库一次性归入 `db/` 子目录：主库与 `-wal` 先落 `.migrating` 中间名、校验大小后转正、再清原位副本；失败不留半套库，幂等，每数据目录只跑一次 | 无 | None |

### 3.15 媒体转码缓存（`app/services/agent/video_transcode.py`）(2026-11-21 新增 §, 小欧)

非 H264 视频转码投递，产物按「源文件名 + 大小 + 纳秒 mtime」缓存复用；缓存目录与清理同源，保留期与日志同一口径（`logging.retention_days`）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `ensure_h264` | 确保视频是 H264：已是原样返回，否则转码到缓存并返回新路径；任何失败（空路径/文件缺失/转码异常/超时）都返回原路径不抛，交上游降级 | path: str, cache_dir: Optional[str] | Tuple[str, bool]（最终路径, 是否转码） |
| `default_cache_dir` | 缓存目录单源 `%TEMP%/omniagent_video_h264`（转码与清理共用，禁止别处重拼） | 无 | str |
| `sweep_cache` | 启动清理超期转码缓存：目录专用，按整目录删 mtime 超期文件；天数缺省读 `logging.retention_days`(10)，<=0 不清理 | days: int = 0 | int（删除个数） |

### 3.16 chat 任务并发闸门（`services/task/task_gate.py` + `agent_runner.run_agent_gated` 接线）(2026-11-24 新增 §, 商量; 2026-12-20 小欧归位)

进程内同时执行的 chat 任务上限闸门，超限排队。此前无任何并发上限（`running_tasks` 按 `task_id` 多键并存、asyncio 同进程并发），多会话同跑重任务会撞 LLM API 限流 / 文件锁冲突 / CPU 打满且无背压无提示。2026-12-20 小欧把闸门单例与热更策略归位 task 层（`task_gate.chat_task_gate`），agent 运行壳只保留接线。

采用**外层包装**而非在 `run_agent_in_background` 内加 acquire：内加需缩进整个函数体（数百行），违背"复制不重写逻辑"且回归风险高；外层包装零侵入，终态链路（finally 落库 / done 置位）完全不动。

不新增 `queued` 状态：DB 已是 `executing`，语义为"已受理未完成"，前端词表无需改动。排队期取消由 `start_step` 首查 `check_cancelled` 兜底（拿到许可即干净退出并产出 cancelled 终态，不留僵尸）。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `run_agent_gated` | 并发闸门包装（`agent_runner.py`）：超限在此排队等许可，取得后执行 `run_agent_in_background`；编排层唯一任务启动出口（`stream_orchestrator._create_and_launch_task`） | 同 `run_agent_in_background`（*args/**kwargs 透传） | None |
| `chat_task_gate` | 取并发闸门单例（`task_gate.py`，惰性，不在导入期绑定事件循环）；阀值读 `hub.capacity(chat)` 即 `tuning.concurrency.task_hub_kind_max.chat`（默认 3，非法值回落默认，热更生效；仅全空闲点重建，不丢等待队列） | 无 | asyncio.Semaphore |
| `check_config_registry`（`backend/scripts/check_config_registry.py`） | 配置键对账脚本：registry/模板/.get 读取三方对齐 + 已删旧键门禁 + tool_lists 常量漂移校验；真实配置缺键仅告警。2026-12-11 小欧 三堂会审整改定案 | real_config_path? | (failures, warnings) |

### 3.16b 任务域常量单一真源（`app/services/task/task_constant.py`）— 小欧 2026-12-13

纯数据零导入模块：事件名、kind、事实键白名单、采样子形状键集、状态词表、保活间隔、分页大小与 task 域私有实现常量（Hub 配额/心跳、总线队列标记、HITL 节拍、孤儿上限、采样上限、取消终态文案）只在此定义，各消费方一律导入，禁模块外再定义同名同形常量。`api` 层子模型字段集与键集由 `models.py` 导入期断言守恒。

| 函数/常量 | 功能 | 参数 | 返回值 |
|---|---|---|---|
| `KIND_CHAT/SHELL/DELEGATE` + `KINDS` | 任务 kind 字面量（与前端 kind、task_key 前缀同源） | — | str / tuple |
| `EVENT_TASK_STARTED/ENDED/STATUS_CHANGED/HEARTBEAT`、`EVENT_HITL_PENDING/SETTLED` | 生命周期事件名（与前端事件 switch 一一对应） | — | str |
| `EVENT_FACT_KEYS` | 各业务事件 data 事实键精确白名单（总线校验与回放归一共用单源） | — | Dict[str, FrozenSet[str]] |
| `PERSISTED_EVENT_TYPES` | 必落库事件集（由键集派生：全集减心跳） | — | frozenset |
| `RUNTIME_PAYLOAD_KEYS` | 采样子形状按 kind 键白名单（与 GET 子模型断言守恒） | — | Dict[str, FrozenSet[str]] |
| `RESULT_PAYLOAD_KEYS` / `RESULT_DEFAULT_KEYS` | 终态 result 槽按 kind 白名单 / 缺省条目键（缺省须为白名单子集，导入期 assert 守恒；delegate 缺省仅 summary 无 ref） | — | Dict[str, FrozenSet[str]] / Dict[str, Tuple[str, ...]] |
| `RUNTIME_DISPLAY_KEYS` / `EVENT_CONTROL_KEYS` | 运行期允许带 name 的键（须为 runtime 白名单子集，assert 守恒）/ 控制面键（心跳节拍水位，总线校验放行、回放直通丢弃） | — | Dict[str, FrozenSet[str]] |
| `TERMINAL` / `REASONS` | 任务终态/原因词表 | — | tuple |
| `EVENT_STREAM_HEARTBEAT_S` | 事件流保活 ping 间隔（秒） | — | int |
| `TASK_HEARTBEAT_INTERVAL_SEC` / `TASK_HEARTBEAT_STALE_SEC` | 运行中心跳间隔/失联阈值（秒，2026-12-20 自 `chat.storage` 迁入） | — | int |
| `JOURNAL_PAGE_SIZE` | 双 Journal 回放分页大小 | — | int |
| 私有实现组（`_KIND_DEFAULTS` 等） | Hub 配额/心跳、总线队列、HITL 节拍、孤儿上限、采样上限、取消文案（原各模块私有定义一并迁入） | — | — |

### 3.16c 任务载荷条目单一口（`app/services/task/task_payload.py`）— 小欧-2026-12-16

条目 `{name?: 非空 str, value}` 的唯一构造/校验口：后端组装中文名与顺序，前端按序渲染零映射。

| 函数 | 功能 | 参数 | 返回值 |
|---|---|---|---|
| `field(name, value)` | 带显示名条目 | name: str, value: Any | Entry |
| `plain(value)` | 无显示名条目（仅逻辑消费） | value: Any | Entry |
| `validate_entry(entry)` | 单条目校验（Hub 逐项剔除执法共用） | entry: Any | bool |
| `validate_entries(slot)` | 条目表校验（总线校验用） | slot: Any | bool |
| `build_shell_outcome`（`shell_background.py`） | shell 终态单口：一次判定产出 {state, reason, result 条目表, notice_text}，退出码含义段内一次判定复用 | info, rc, outcome | Dict[str, Any] |

### 3.16d 运行期逐步落库子系统（`app/services/agent/step_persister.py`）— 小欧-2026-12-20

`StreamBuffer.publish` 收口事件的落库管线从 `agent_runner` 内嵌闭包归位为独立类：单消费者 FIFO 顺序写 `chat_task_steps` / `token_usage` / `chat_user_message` 正文；落库路由同时维护 runner 共享的"业务步"列表（`total_steps` / `error` / 末条 final 取数同源）。逻辑与日志文案搬迁自原实现，零行为变化。

| 函数/方法 | 功能 | 参数 | 返回值 |
|---|---|---|---|
| `StepPersister(...)` | 构造运行期落库器（agent / db_ops / task_id / session_id / ai_message_id / 共享 steps / can_persist） | 关键字参数 | 实例 |
| `attach(buffer)` | 注入 `persist_sink`/`flush_sink` 并启动单消费者；落库能力缺失时一次性 ERROR 留痕 | buffer: StreamBuffer | None |
| `persist_sink(ed)` | publish 回调：Prompt 日志记账（非 preview）+ 通道路由（O(1) 投递，不 await 事务） | ed: dict | None |
| `flush()` | 等待队列排空（超时/消费者死亡兜底告警，不挂死 finally） | 无 | None |
| `shutdown()` | 收尾：先排空再投哨兵并等消费者退出（顺序不可颠倒） | 无 | None |
| 私有实现组 | `_route` 业务步权威集合/预览过滤/final 长短分流；`_step_usage_json` usage 同轮副本；`_write_step`/`_write_token`/`_write_user_message_final` 有限重试且失败只记不抛；`_drain` 异常不退出 | — | — |

### 3.16e 终态词表与 final_stats 帧单源（`status_table.py` / `agent_telemetry.py`）— 小欧-2026-12-20

- `status_table.terminal_status_from_end_type`：`end_type → chat_tasks 终态词`，未命中一律 `failed`（fail-safe），与 `ui_terminal_status`/`tracker_terminal_status` 并列不合并（词表客观不同）。
- `agent_telemetry.build_final_stats_fallback` + `FINAL_STATS_REQUIRED_KEYS`：telemetry 缺失/构建失败时的 7 键兜底帧与发布门禁键集，接线方（agent_runner）不再复制 schema。

| 函数/常量 | 功能 | 参数 | 返回值 |
|---|---|---|---|
| `terminal_status_from_end_type` | end_type→终态词（final→completed/failed→failed/cancelled→cancelled/paused→paused，其余 failed） | end_type: str | str |
| `build_final_stats_fallback` | 7 键默认合法帧（折叠必达且每键有值） | step: int, outcome: str | Dict[str, Any] |
| `FINAL_STATS_REQUIRED_KEYS` | final_stats 发布门禁键集（与 FinalStatsStep 构造门禁同集） | —（常量） | tuple |

### 3.16f Hub 二级/三级终态窄口（`app/services/task/task_hub.py`）

单条终态结果条目表副本口（对称窄口）：`/result` 端点并入 payload 时只经此口取数，不直接读台账记录内部字段；无台账返回空表。

|| 函数 | 功能 | 参数 | 返回值 |
||---|---|---|---|
|| `secondary_result_of` | 二级终态结果条目表副本（供 `/result` 并入 `payload.secondary.result`） | task_key: str | Dict[str, Any] |
|| `tertiary_result_of` | 三级终态结果条目表副本（供 `/result` 并入 `payload.tertiary.result`；无三级为空表） | task_key: str | Dict[str, Any] |

### 3.17 记忆系统（`app/services/memory/`）(2026-11-29 新增 §一期, 小欧 [63]; 2026-11-30 二期扩充; 2026-12-01 小欧 签名核对订正)

一期只读派生，零新表。程序记忆（同类历史任务的可复跑步骤）+ 情景记忆（断点续跑/失败教训/决策溯源/唤醒续跑）经 `db.atxn("chat")` 子线程取数，按 scope 分档预算裁剪后产出 `role=system` 消息，由 `start_step` 的 `_build_injected_msgs` 唯一装配出口追加；开关关闭/任何异常一律返回空结果零退化。二期落库（`memory_items`/`memory_audit`/`memory_injection_log` + 双 FTS + 六触发器）：候选制门控写入、混合检索、语义/画像读取与观测反馈。三期巩固五步（去重/冲突/提炼/衰减/归档）与可选向量/两跳增强，默认关。记忆工具为两件套（`search_memory`/`create_memory`），统一返回 `{data,llm_data}` 契约。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| ★核心读写口速览 | **写口** `write_gate.propose_candidate`（三写场景唯一落库口）、**读口①注入** `build_memory_context`（唯一装配出口）、**读口②检索** `retrieve.search`（混合检索入口）；详见下方各行 | — | — |
| `build_memory_context` ★核心读口(注入) | 记忆注入唯一入口（async）：开关/异常/无命中返回空；内部 `db.atxn("chat")` 子线程取数并分档裁剪；有注入时在 `memory_injection_log` 落一行 | *, signature="", session_id="", task_id=None | InjectionResult |
| `task_signature` | 任务输入归一为签名：去路径/日期/季度与标点、**保留数值**以区分不同对象（金额/版本），引号只去符号保留对象，末尾去全部空白；纯函数不读库（详见本节变更行） | user_input: str | str（空输入/纯标点为 ""） |
| `find_similar_tasks` | 锚定检索同签名历史任务：动态拼 WHERE 走索引，只取用户来源的已完成任务并排除当前任务，签名严格相等；candidates 硬上限 50，禁 LIKE 全表扫 | conn, signature, *, session_id="", since="", exclude_task_id="", top_k=None, candidates=None | list[SignatureMatch] |
| `extract_tool_steps` | 从步骤数组提取「工具名(关键参数)」有序列表，最多 max_steps 条；注入与巩固提炼复用同一渲染口径（DRY，不另造第二套） | steps: list[dict], max_steps: int | list[str] |
| `recall_episodes` | 情景四场景只读取数；状态词表取 `ChatTaskStatus`，排除当前任务；至少需 session_id 或 task_id 锚定 | conn, *, session_id=None, task_id=None, top_k=None | list[Episode] |
| `render.render_item_block` | 公用渲染：条目列表→带前缀与来源行的 MemoryBlock；语义/画像块共用同一渲染口径（DRY） | items, *, prefix, kind, scope=None | Optional[MemoryBlock] |
| `runtime_view.build_runtime_view` | 运行时只读快照：按会话/任务派生情景四场景 + 程序同类任务工具步骤；校验任务归属，越界返回空视图与 notice；不落库、不改状态 | conn, *, session_id, task_id=None, user_input=None | dict |
| `since_iso` | 按 `episode.lookback_days` 计算回看时间窗下界（本地 ISO，与 `chat_tasks.created_at` 同构），注入与运行时视图共用 | — | str |
| `config_keys.*` | 记忆配置键常量与读取（默认值单点，显式传默认值规避 Config.get 缺键返回 None；含二期 ttl/语义/画像开关/打分权重） | — | bool/int/float/dict |
| **二期 store** | | | |
| `store.upsert_item` | 写入条目；同 `(scope,scope_ref,kind,content_hash)` 冲突续期（use_count+1、last_used_at 前进），不重复插入；状态/来源按权威性合并（生效不被降级，用户再次明说可复活 rejected/superseded 并恢复正文） | conn, item: MemoryItem | str（落库 id） |
| `store.get_item` | 按 id 读完整条目 | conn, item_id: str | Optional[MemoryItem] |
| `store.delete_item` | 丢弃条目（软删、可恢复：置 rejected 并写审计，保留行与审计链；管理页称"丢弃"；彻底删除走 `store.purge_item`） | conn, item_id, *, actor, task_id=None, action="delete" | bool |
| `store.purge_item` | 彻底删除（物理、不可恢复）：依次物理移除 memory_items 主行 + memory_audit 审计链 + memory_embeddings 向量行（增强关闭态库可能无此表，PRAGMA 探测幂等兜底），FTS 由 `_ad` 触发器自动清理；与 delete_item 软删语义相反 | conn, item_id | bool |
| `store.touch_usage` | 使用命中回写：use_count+1、last_used_at 前进，不改正文 | conn, item_ids: list[str] | None |
| `store.compute_content_hash` | 正文归一化（去全部空白小写）sha256，供 UNIQUE 去重 | content: str | str |
| `store.list_items` | 多条件分页列条目（状态/类型/范围/来源/关键字/记录时间窗/置信下探/临期窗口/使用上限 + 排序白名单 + limit/offset 有界） | conn, *, status=None, kind=None, scope=None, source_type=None, q=None, recorded_from=None, recorded_to=None, confidence_below=None, expiring_days=None, max_use_count=None, sort="recorded_desc", limit=200, offset=0 | list[MemoryItem] |
| `store.list_candidates` | 候选队列（管理页批量确认/拒绝的数据源），复用 `list_items(status="candidate")` | conn, *, limit=200 | list[MemoryItem] |
| `store.count_items` | 与 `list_items` 同口径总数，供分页显示真实总量，不受单页上限影响 | conn, 同 list_items 筛选参数 | int |
| `store.stats` | 记忆健康度聚合：状态/类型/范围计数 + 过期/临期/低置信（三项均限 active，口径一致） | conn, *, low_confidence=0.5, expiring_days=7 | dict |
| `store.restore_item` | 删除恢复：rejected→candidate（仍需确认）；以最近一次 propose 审计判定安全壳不可恢复（中间删除/拒绝不绕过）；保留原有效期，仅已过期才重置为长期 | conn, item_id, *, actor="admin", task_id=None | bool |
| `store.list_item_audit` | 单条目审计链（最新在前），limit 有界，供管理页还原治理过程 | conn, item_id, *, limit=50 | list[dict] |
| `store.base_filter` | 构造「当前有效且命中范围」的 WHERE 子句与参数：active + valid_to/valid_from 双时态有效 + scope/scope_ref/kind，**不含时效 TTL**；检索端在此基座叠加 TTL，画像端直接复用取稳定存量 | scope, scope_ref, kind=None | tuple[str, list] |
| `store.supersede_item` | 统一 supersede 写口：置 status=superseded + superseded_by + valid_to + 审计；仅 active/candidate 生效，避免覆盖已治理状态 | conn, old_id, new_id, *, actor="system", task_id=None | bool |
| `store.archive_item` | 归档写口：active→archived + 审计，不物理删除；检索基座按 status='active' 过滤即生效 | conn, item_id, *, actor="consolidate", task_id=None | bool |
| `store.revive_item` | 同身份终结态墓碑复活为候选并覆盖为本次内容（修正路径复用，受 UNIQUE 约束无法新建时走此口），写审计 | conn, item_id, item: MemoryItem, *, actor="system", task_id=None | bool |
| `store.source_authority` | 来源权威性分值唯一真源（冲突续期/去冗余共用），未知来源按最低处理 | source_type: str | int |
| **二期门控/候选** | | | |
| `candidate.build_candidate` | 候选归一化单口（写读共用）：按 kind 策略补齐 scope/scope_ref/title/subject/importance 并可选脱敏，三种写入场景（create_memory/ingest/consolidate）统一由此组装，消除各场景各自拼 dict 导致字段跑偏 | kind, *, content, source_type, scope=None, scope_ref="", title=None, subject=None, importance=None, source_ref="", structured=None, redact=False | dict |
| `write_gate.propose_candidate` ★核心写口 | 候选唯一写入路径：过门控落库 + 审计(action='propose')；拒绝条目落库前脱敏（原文不入库/不进 FTS）；隐含偏好达 `min_hits` 经 confirm 提升 | conn, candidate, *, actor, task_id=None | str |
| `write_gate.confirm_items` | 显式确认唯一提升路径：候选→active/1.0 + 审计 | conn, item_ids, *, actor, task_id=None | int |
| `write_gate.reject_items` | 批量拒绝（管理页/超时共用）：置 rejected + 审计 | conn, item_ids, *, actor, task_id=None | int |
| `write_gate.expire_stale_candidates` | 30 天超时未确认且未再触发→rejected（不无限堆积，走 reject_items 同一入口） | conn, *, now=None | int |
| `write_gate.proposal_hint` | 本任务产生且未确认候选的收尾提示文案；仅提示需人工确认的候选（排除 `user_implicit`），无则 None | conn, task_id, *, limit=5 | Optional[str] |
| `write_gate.review_plan` | 候选确认范围与风险分类：`agent_inferred`/未知来源→`model_inference`、`structured.revises`→`overwrite_active`、`doc_imported`→`low_authority`，每条附 label/risk/reason/risk_if_wrong；`user_implicit` 返回 None 交频次与超时自动处理；仅 status=candidate 判定 | item: MemoryItem/ dict / Row | Optional[dict] |
| `write_gate.confirm_phrase_in_session` | 对话内轻确认唯一编排入口（async）：纯「记住」短语 + 开关 + 本会话候选经 confirm_items 提升；非确认/无会话/开关关不触库，失败降级为空 | user_input, session_id, task_id | list[dict] |
| **二期检索/读取** | | | |
| `retrieve.search` ★核心读口(检索) | 混合检索：先范围过滤（active/valid_to/valid_from/长期 TTL/kind）后词法检索；≥3 字 trigram、=2 字 unicode61，未命中且候选已收敛走候选内 LIKE 兜底（绝不全表）；scope_ref 未限 scope 时保留 global 常驻条目；权重走 `memory.score.*`（可由 weights 传参覆盖，供校准复用同一管道）；同 subject 按来源权威性+记录时间去冗余 | conn, query, *, scope=None, scope_ref=None, kind=None, top_k=None, weights=None | list[MemoryItem] |
| **二期观测/反馈** | | | |
| `feedback.log_injection` | 每次注入落一行 `memory_injection_log`（含块级 `sources` JSON：kind/scope/source_ref/source_refs）；观测失败捕获降级不影响注入 | conn, *, task_id, result: InjectionResult | None |
| `feedback.apply` | 采纳/纠正回写唯一入口（同步 conn）：accepted=True importance+0.05 并累加 use_count；False -0.10，连续纠正≥2 次置 candidate 待复核；写审计并回填所有含该条目的 `memory_injection_log.accepted` | conn, *, item_ids, accepted, actor="user", task_id=None | int |
| **三期巩固/增强/评测**（默认关，开关开启才生效；均为 services/memory 内公开函数） | | | |
| `consolidate.run` | 巩固五步（去重/冲突/提炼/衰减/归档）+ 可选建边，每步独立 try/except 单步失败继续，返回含 elapsed_ms | conn, *, mode="incremental" | dict |
| `consolidate.run_once` | 单轮巩固（async）：开关关闭或进程内重入跳过，异常只告警不阻塞主链路 | mode="scheduled" | Optional[dict] |
| `consolidate.schedule_after_task` | 任务收尾异步触发一轮巩固（开关关闭直接跳过），强引用防 GC 提前回收 | 无 | Optional[asyncio.Task] |
| `eval.repeat_error_rate` / `resume_success_rate` / `second_run_cost_ratio` / `precision_at_k` | 四项离线指标：重复犯错率 / 跨会话续做成功率 / 同类任务二次成本 / 检索采纳率（precision 依赖 feedback 回填的 accepted） | conn, 各自 since/limit/k 可选 | dict |
| `eval.replay_cases` / `calibrate` / `evaluate` | 从真实库派生回放用例、按用例校准检索权重（weights 传参复用 retrieve.search）、四项汇总 | conn, limit=30 / conn, cases, candidates=None, *, k=5 / conn | list[dict] / dict / dict |
| **二期记忆工具**（`app/tools/agent/memory.py`，经 `agent_register` 注册为两件套 `search_memory`/`create_memory`，返回统一 `{data,llm_data}` 契约；描述含"历史参考，与当前状态冲突时以当前为准"） | | | |
| `search_memory` | 检索记忆（走 `retrieve.search` 同一入口，DRY）；session 范围未给引用时自动绑定当前会话，避免跨会话召回 | query, scope=None, scope_ref=None, top_k=None | dict |
| `create_memory` | 写记忆候选（经 `build_candidate` 归一后走 `write_gate.propose_candidate` 门控，不绕过确认直写 active；来源固定 `agent_inferred`、不接受模型自证；涉路径/凭据/破坏一律拒绝并只留脱敏审计壳，返回 warning 契约而非成功） | content, title=None, entity_type="fact", tags=None, scope="global", scope_ref="", importance=0.5 | dict |
| **2026-12-01 [71] MEM 整改新增/变更** | | | |
| `write_gate.redact_dangerous` | 系统提炼/摄取产物入库前脱敏路径/凭据（保留结构），脱敏后仍走 classify 全来源拦截（MEM-44/05/06） | text: str | str |
| `ingest.extract_from_task` | 任务收尾摄取**唯一入口**（async）：规则化必跑 + LLM 抽取按开关追加，经 `propose_candidate` 唯一门控落库；开关关闭/异常静默降级，返回入库条目 id 列表；供 `agent_runner` 收尾调用（已删除零调用方的 ingest_task_by_id 与纯透传 ingest_after_task） | task_id, *, llm_agent=None, status_override=None | list[str] |
| `store.row_to_item` | 行→MemoryItem 的公开入口（跨模块统一用此函数，禁止直接引用 `_row_to_item`） | row | MemoryItem |
| `procedural.task_signature`（变更） | 保留数值区分不同对象，仅归一日期/季度/路径（MEM-43） | user_input: str | str |
| **二期管理入口**（`app/api/v1/memory_routes.py`，走 `main._mount` 统一 token 鉴权；路由只解包与 `db.atxn` 离载） | | | |
| `GET /memory/candidates` / `GET /memory/items` | 待确认队列（**仅需人工确认**：模型推断/外部导入/替换记忆，每条附 `review` 风险说明，另返回 `auto_handled` 系统自动处理数）/ 条目列表（状态、类型、范围、条数有界） | query 参数 | `{items:[...]}` / `{items:[...], auto_handled}` |
| `POST /memory/candidates/confirm` / `reject` | 批量通过 / 拒绝，走 `write_gate` 同一入口 | `{item_ids, task_id?}` | `{ok, changed}` |
| `DELETE /memory/items/{item_id}` | 丢弃条目（软删、可恢复：置 rejected 保留审计；彻底删除走 `POST .../purge`） | `task_id?` | `{ok}` |
| `POST /memory/items/{item_id}/purge` | 彻底删除（物理、不可恢复）：`store.purge_item` 物理移除条目+审计链+向量行，FTS 触发器自清；管理端强操作 | `task_id?` | `{ok}` |
| `POST /memory/feedback` | 采纳/纠正回写，走 `feedback.apply` 同一入口 | `{item_ids, accepted, task_id?}` | `{ok, changed}` |
| `GET /memory/stats` | 健康度聚合概览（状态/类型/范围计数 + 过期/临期/低置信），承接管理页概览与下钻 | low_confidence=0.5, expiring_days=7 | dict |
| `GET /memory/runtime` | 运行时记忆只读视图（情景四场景 + 程序同类任务步骤，不落库；任务需属于该会话） | session_id, task_id?, user_input? | `{session_id, task_id, notice, episodes:[...], procedures:[...]}` |
| `POST /memory/items/{item_id}/restore` | 恢复删除条目（rejected→candidate，仍需确认；安全拦截脱敏壳不可恢复） | task_id? | `{ok}` |
| `GET /memory/items/{item_id}/audit` | 单条目审计链（最新在前），供管理页还原治理过程 | item_id, limit=50 | `{items:[...]}` |

---

## 四、工具辅助层（app/tools/）

### 4.1 工具函数公共辅助（tool_fc_helper.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `_check_module` | 检查Python模块是否已安装 | module_name | bool |
| `_check_module_available` | 检查模块可用性(带错误信息) | module_name | Tuple[bool, str] |
| `_check_python_available` | 检查Python可用 | 无 | bool |
| `_check_node_available` | 检查Node可用 | 无 | bool |
| `_decode_bytes_safe` | 安全解码bytes为str：显式 encodings 按序严格解码，否则走 `text_encoding.decode_bytes` 单源（取消 locale→gbk→latin-1 兜底，latin-1 永远成功会静默乱码） | data, encodings | str |
| `_serialize_rows` | DataFrame转list[list] | df | List[List[Any]] |
| `_load_dataframe` | 加载数据为DataFrame | source, **kwargs | DataFrame |
| `parse_datetime_any` | 智能解析任意日期时间值 | value | Optional[datetime] |
| `parse_datetime_string` | 解析日期时间字符串 | date_str | Optional[datetime] |
| `is_holiday` | 判断是否节假日(阳历+农历) | date_obj | Tuple[bool, Optional[str]] |
| `calc_next_n_workday` | 计算后N个工作日 | start_date, n | list |
| `get_holiday_date_by_name` | 按名称查节假日日期 | name, year | Optional[Dict] |
| `resolve_timezone` | 解析时区字符串 | tz_str | tzinfo |
| `_check_shell_injection` | 检测shell注入风险 | command | Optional[str] |
| `_read_stream_nonblocking` | 非阻塞读取流 | stream, encoding | str |
| `check_db_exists` | 检查数据库是否存在 | db_path | Dict |
| `validate_csv_content` | 校验CSV内容 | content, max_check_lines | Optional[str] |
| `validate_xml_content` | 校验XML内容 | content | Optional[str] |
| `validate_html_content` | 校验HTML内容(HTMLParser) | content | Optional[str] |
| `_write_json` | 写JSON文件 | file_path, data, encoding, indent, ensure_ascii, create_parents | Dict |
| `_read_csv_basic` | 基础读CSV | file_path, encoding, delimiter, has_header, max_rows, skip_blank_lines | Dict |
| `_parse_yaml` | 解析YAML文件 | file_path, encoding | Any |
| `_write_yaml` | 写YAML文件 | file_path, data, encoding, indent | Dict |
| `write_yaml_ordered` | 保序写YAML(OrderedDict递归) | file_path, data, encoding, indent | Dict |
| `_parse_toml` | 解析TOML文件 | file_path, encoding | Any |
| `_write_toml` | 写TOML文件 | file_path, data, encoding | Dict |
| `_parse_ini` | 解析INI文件 | file_path, encoding | Dict |
| `_parse_xml` | 解析XML为dict | file_path, encoding | Dict |
| `_parse_properties` | 解析properties文件 | file_path, encoding | Dict |
| `_get_connection` | 获取数据库连接 | connection_type, connection_string, db_path, timeout | conn/engine |
| `_close_connection` | 关闭数据库连接 | conn, engine | None |
| `_strip_sql_comments_and_strings` | 去除SQL注释与字符串干扰 | sql | str |

### 4.2 工具辅助文件（app/tools/toolhelper/）

| 文件 | 功能 |
|------|------|
| `line_pager.py` | 行分页/截断工具 `select_lines`(按 offset/limit/tail 选取行, 供 read_text_file/read_docx 复用, Tool 层零限制, 字符截断收口于 observation_formatter) |
| `syntax_validator.py` | 语法护栏(多语言语法校验, 详见 七、语法护栏章节) |
| `error_hints.py` | 工具结果解释层错误提示: `permission_error_hint`(写入权限不足) / `hint_for_write_error`(写入异常按 errno/类型精准提示) / `hint_for_read_error`(读取异常) / `sql_error_hint`(SQL异常, 覆盖 no column/table/UNIQUE/多语句/语法等) / `hint_for_data_error`(数据处理异常, 含 pandas/sqlite3 分支) |
| `tool_utils.py` | 工具通用辅助: `save_text_to_file`(调 write 工具落盘, 基准 project_root, 完整安全链路) |

### 4.2.1 工具名/参数别名（app/tools/tools_alias_mapper.py）

LLM 工具名与参数名的别名归一层，schema 校验前执行（调用点：`action_input_parser`/`tool_retry_engine:385`/`tool_facade:164`）。登记标准沿用 task007：仅登记日志实证的 LLM 参数混淆，YAGNI 不臆造。

| 函数/常量 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `normalize_params` | 应用 `PARAM_ALIASES`（键名归一，规范名已存在时别名键被忽略）与 `PARAM_VALUE_ALIASES`（枚举值归一） | tool_name: str, params: Dict | (normalized_params, has_mapping) |
| `PARAM_ALIASES["edit"]` | `file_path/filepath/file/filename/file_name→path`、`oldString→old_string`、`newString→new_string`、`$text→new_string`（LLM 幻觉键，嵌套 dict 内 `$text`=替换后文本）、`model→mode`（键名混淆实证：session 12b317fe 一次 6 条 edit 全废，`model:"once"` 即 `mode` 枚举值，语义唯一指向） | — | Dict |
| `expand_misplaced_params`（2026-11-13） | 展开 LLM 幻觉的错位参数：嵌套 dict（`{'new_string': {'old_string':..., '$text':...}}`）和 XML 标签串（`'val</newString><old_string>...</old_string><path>...</path>'`）→ 顶层平铺。**判据（防误伤合法内容）**：①承载错位的字段名本身须是已知参数名（否则 `write_xlsx.data` 等合法 dict 参数被误展开）；②XML 串须提取出 ≥2 个参数且含自身规范名（否则编辑含 `"</path>"` 的代码时 `new_string` 被吞）；③`_EXTRA_KNOWN_KEYS` 补 `edit.replaceAll`（不在别名表，丢则静默只替换首处）。通用设计：从 `PARAM_ALIASES` 推导参数名集合，其他 tool 有条目即自动获得能力。`normalize_params` 开头调用（键名映射之前） | tool_name: str, params: Dict | (expanded_params, has_expansion) |
| `TOOL_NAME_ALIASES`（官方13件套收编，2026-11-10） | 网关强塞的官方工具名收编：`websearch→searchweb`（真联网搜索，必填 `{query}` 逐字兼容）/`glob→find`（`{pattern,path}` 必填参数对齐）/`webfetch→fetchpage`（`url` 必填同名）；配套 `PARAM_ALIASES["fetchpage"]` 增 `format→extract_format`（枚举值 markdown/html/text 一致）。实证 beam-free 连调未注册 `websearch`×13 全被拒致 19 轮死循环，收编后假动作→真执行；`execute`(JS运行时)/`patch`(diff)/`question`/`skill`/`subagent` 无诚实对应，不收 | — | Dict |
| `add_param_alias` | 运行期登记别名（幂等覆盖） | tool_name, alias, canonical | None |
| `normalize_name_set`（2026-11-28） | 工具名集合归一到注册名集合 + str fail-fast：传 str 直接 TypeError（`set("write")` 会拆单字符致名单静默失效）；名字逐个过 `normalize_tool_name`（写别名与写注册名等价）。工具装载/动态注入/可见性三处名单判据共用此单一实现（DRY），`param_name` 定制报错文案 | names, param_name: str | Set[str] |

### 4.3 基础工具（app/tools/fundamental/）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `safe_read_file` | 安全读取文件内容(utf-8, errors=replace), OSError 返回空串 | path: str | str |

---

### 4.4 信任机制辅助（app/safety/trust_db.py + app/safety/trust.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `norm_trust_path` | 信任路径规范化: 文件域 Path.resolve() 绝对化; 非文件信任域(registry/sql)原样 strip(信任落库/查询/撤销双侧一致的单一来源) | path: Optional[str], tool_name: Optional[str]=None | Optional[str] |
| `trust_scope_path` | 信任登记范围归一(文件类收敛到【所在目录】, 目录/非文件信任域原样) —— 写入端产出读取端能匹配的东西, 否则「信任此操作」退化为只信任单个文件名 | path: Optional[str], tool_name: Optional[str]=None | Optional[str] |
| `insert_session_trust` | HITL「信任本次会话」落库(UNIQUE(session_id,tool_name,path) 幂等), 同步写 expires_at=now+TTL | conn, session_id, tool_name, path=None | None |
| `check_session_trust` | 信任豁免判定(SA2 实体): path=None 命中本工具通配行; path 给定则命中「本工具通配行」或「任意工具登记路径为该目标祖先/等于」(目录信任跨工具前缀豁免); **过期行不豁免** | conn, session_id, tool_name, path=None | bool |
| `cleanup_expired_trust` | 回收已过期信任行(删 expires_at<=now, 判据与 check 同源单源) —— 由 main.py 周期调用, 独立 try | conn | int(删除条数) |
| `get_session_id_by_task` | 按 task_id 反查 session_id(HITL trust 落库/豁免用, 禁止伪 agent.session_id) | conn, task_id | Optional[str] |
| `extract_trust_path` | 从工具调用提取信任落库/查询的目标路径(文件域经 _parse_paths, 非文件信任域定向别名仅认规范 path) | name: str, params: Dict | Optional[str] |

> **会话信任 TTL**（文档[33] 5.17，2026-10-15 小欧）：`insert` 写 `expires_at = now + security.trust_ttl_days`（默认 90 天）；
> `check` 只查未过期行（`expires_at IS NULL` 视为**不过期**，存量行不被误杀）；`cleanup` 删过期行回收存储。
> **即使 cleanup 没跑，check 的过滤已使过期行不豁免** —— 清理只负责回收存储，不承担正确性。
> 边界：UNIQUE + `INSERT OR IGNORE` 下**重复信任不续期**（续期等于「点一次就永久有效」，与 TTL 初衷相悖）。


### 4.5 Agent步骤辅助（observation_content.py）
| `build_content_items`+`render_line` | tool_result[]→7字段数组→一句人话（详见设计文档3.7.3） | tool_result/item | List[Dict]/str |


### 4.6 网络检索后端调度底座（app/tools/network/net_backend.py）(2026-11-23 新增 §, 小欧)

只做共性编排，不含任何 provider 业务逻辑；供 search_web 搜索链 / fetch 链共用。

| 函数/常量 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `classify` | 任意后端异常归一为 `NetError`（429→`ERR_NET_RATE_LIMITED` 带 Retry-After / 401·403→`ERR_NET_NEED_SETUP` / 其余 HTTP→`ERR_NET_UPSTREAM_BROKEN` / ConnectError·ConnectTimeout→`ERR_NET_NETWORK` / 超时→`ERR_NET_TIMEOUT` / 其余 httpx→`ERR_NET_UPSTREAM_BROKEN` / httpx 未包装的底层传输异常(`httpcore`·`anyio` 等, 如 `EndOfStream` 服务端中途断开)→`ERR_NET_UPSTREAM_BROKEN` / 非 httpx→`ERR_NET_INTERNAL`） | exc: BaseException | NetError |
| `run_chain` | 按序尝试后端：跳过冷却→按剩余预算调用→分类→记冷却→记 attempts（成功也记 `OK`）；`budget_sec` 为链级共享预算，逐家下传剩余秒数，耗尽即停并报 `ERR_NET_TIMEOUT`；命中 `FINAL_CODES` 即停、取消类异常穿透；0 结果且存在失败/冷却时报真实错误而非 success 0 | kind: str, chain: Tuple[Backend,...], args: Tuple, budget_sec: Optional[float] | Dict(items/backend/attempts/failures/error/budget_exhausted) |
| `mark_failure` | 按错误码记冷却；Retry-After 优先于分级缺省；**分级表外错误码（NETWORK/INTERNAL）不冷却**——本地断网与本侧缺陷不该让用户干等 | kind, backend_id, error: NetError | None |
| `cooldown_info` | 返回（剩余冷却秒数, 致冷却的错误码），未冷却/已过期返回 (0.0, "")；带原因码才能在"全部冷却"时如实归因 | kind, backend_id | Tuple[float, str] |
| `Backend` | 后端描述（id + call 可调用对象），frozen dataclass；call 签名固定末参 `remaining`（链级预算剩余秒数，None=不限） | id: str, call: Callable | dataclass |
| `NetError` | 带统一错误码与 retry_after 的后端异常 | code, message, retry_after=None | Exception |
| `ERR_NET_*` 八码 | 错误码常量（`BAD_INPUT`/`NOT_FOUND`/`RATE_LIMITED`/`NEED_SETUP`/`UPSTREAM_BROKEN`/`TIMEOUT`/`NETWORK`/`INTERNAL`），**单一真源在 `app/tools/tool_constants.py`** | — | str |
| `FINAL_CODES` | 命中即停的终止码集合（BAD_INPUT/NOT_FOUND） | — | frozenset |
| `DEFAULT_COOLDOWN_SECONDS` | 分级冷却缺省（RATE_LIMITED 3600 / UPSTREAM_BROKEN 120 / TIMEOUT 60 / NEED_SETUP 60） | — | Dict |

---

### 4.7 文件编码与读取（app/tools/file/file_encoding.py）

文件层唯一读取入口：判定一次（`text_encoding.detect_file_encoding`）→ 按判定结果解码一次。旧"按候选编码逐个试探 + 替换符阈值 + mojibake 检查"三重补丁已删（同一文件在 read/edit/grep 各入口结果不一致；判定正确但个别字节坏会被整文件判失败）。

| 函数/类型 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `read_file_with_encodings` | 整文件读取：preferred 指定时严格按用户编码解码；未指定走判定单源；可疑/有损如实上报 | path, preferred, max_bytes | ReadOutcome |
| `safe_read_lines` | 流式逐行读取（内存 O(行)）：立即 open 暴露权限/占用错误；中途个别非法字节用替换符兜底 | file_path: Path | LinesOutcome |
| `get_file_encoding` | 编码判定字典包装（含 reason/alternatives/bom/lossy） | file_path: str | Dict |
| `ReadOutcome` | 读取结果（NamedTuple）：content/encoding/error/suspect/lossy/reason；`lossy` 时 edit 拒绝写入防替换符回写 | — | NamedTuple |
| `LinesOutcome` | 流式读取结果（NamedTuple）：lines/verdict/error；error 非空时调用方必须显性列出（grep 的 unreadable_files） | — | NamedTuple |

---

### 4.8 批量编辑公用函数（app/tools/file/edit_text_file.py + multi_edit_text_file.py）— 小欧 2026-12-08

edit 与 MultiEdit(工具注册名; 实现函数 multi_edit)共用同一份纯函数（去下划线公开化，逻辑零变化）；multi_edit 只做策略编排（入口/出口/逐项隔离部分成功），不另写匹配/护栏逻辑。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `apply_replacement` | edit_text_file.py 公开化的 4 种 mode 替换核心（公用） | content, old_string, new_string, ignore_case, mode | Tuple[str,int,int] |
| `insert_line_after` / `insert_line_before` | before/after 独立行插入(仅规范行终止符,不补空行;空行由 new_string 自带;空串原样返回;EOF 原样追加不补尾换行;锚点自带首尾换行不跳行) | content, match_end/match_start, new_string | str |
| `check_anchor_overlap` | before/after 锚点重复拒绝 | mode, old_string, new_string | str |
| `anchor_signature_hint` | def/class 签名行锚点提示 | old_string | str |
| `safety_structure_loss` | 函数/类定义丢失告警 | original, new_content | str |
| `safety_short_old` / `safety_wide_replace` / `is_dangerous_anchor` | all 模式三道护栏 | old_string, mode, total_matches / old_string | str / bool |
| `count_anchor_matches` | before/after 唯一匹配计数（自内联段提升，公用） | content, old_string, ignore_case | int |
| `count_skip_matches` | old==new 跳过条计数（自内联段提升，公用） | content, old_string, mode | int |
| `extract_multi_edit_paths` | 安全层共用提取: multi_edit `files[]` → (项序, path), 畸形跳过不抛错 | params | List[Tuple[int,str]] |
| `has_path_traversal_segment` | `..` 穿越段判定(单线初查与 multi_edit 门前初查共用) | path | bool |
| `multi_edit` | 工具入口(工具注册名 MultiEdit): 一次编辑多个文件的多处内容, 逐项隔离部分成功 | files | Dict[str, Any] |
| `_build_multi_edit_llm_data` | multi_edit 私有 llm_data 三态组装(显式三分支, category 显式传参) | exec_code, duration_ms, ... | Dict[str, Any] |
| `_normalize_files` | multi_edit 工具层归一化(逐项隔离+normcase 去重); 嵌套参数别名递归归一见 tools_alias_mapper.normalize_params | files | Tuple |
| `_project_failures` | 非 passed 记录投影为 failures 表(哨兵计入上限) | records | List[Dict] |
| `_build_one_plan_sync` | 单文件阶段1同步段(线程池执行, 编码/编辑/语法/diff) | fe, outcome | Tuple |
| `_commit_plans` | 阶段2写盘(排序加锁+CAS+逐文件隔离+原子写) | plans, records, task_id | Tuple |

### 4.9 遍历跳过目录判定（app/tools/tool_constants.py）— 小欧 2026-12-09

| 函数/常量 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `SKIP_DIRS` | 精确跳过目录名集合（含 `.ruff_cache/.pytest_cache/.mypy_cache` 缓存目录） | — | frozenset |
| `SKIP_DIR_PREFIXES` | 改名前缀名单（`.venv-`，覆盖 `.venv-kb` 等改名虚拟环境） | — | tuple[str, ...] |
| `is_skip_dir` | 目录名是否跳过（精确名单或前缀命中）：grep/listdir/find 遍历剪枝唯一判定口 | name: str | bool |

---

## 五、LLM核心层（app/llm/）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `create_payload_chunk` | 元事件载荷工厂: meta事件(retrying/error/usage/停顿)统一经 payload 随 chunk 直送, 废弃二元tuple协议(文档[6]2.5.1/5.9); 与取消/错误族工厂同列单行构造 | chunk_model: ModelRef, payload: Dict | StreamChunk |
| `create_cancelled_chunk` | 取消响应工厂(取消语义, payload恒None) | chunk_model: ModelRef | StreamChunk |
| `create_error_chunk` | 错误响应工厂(流异常/出错, payload恒None) | chunk_model, error, error_type="http_error" | StreamChunk |
| `SharedClientLease` | [70] 共享连接池的一次引用(引用计数核心): 构造即持一份, `acquire()` 加计数, `release()` 减计数且归零者负责 aclose(幂等, 二次 release 无害); 配套 `_SharedClientPool` 管计数与池级锁 | client: Any, close_on_zero: bool = True | lease 实例; 属性 client/ref_count/is_released |
| `LLMClient.relinquish_ownership` | [70] 所有权移交(幂等): 移交后本实例 `close()` 对共享池变 no-op, 池生命周期交 ConnectionScope 引用计数管理 | — | None |
| `LLMClient.client` | [70] 公开底层 httpx 客户端 property(替代跨层摸 `_client` 私有字段) | — | httpx.AsyncClient |
| `BaseAIService.ensure_client_pool` | [70] 建池 + 所有权移交(幂等) 并返回底层共享客户端; **ConnectionScope.ensure_pool 唯一调用点**, 重复调用复用已建池 | — | httpx.AsyncClient |
| `ConnectionScope` | [70] 共享连接池唯一所有者(一代配置 = 一个 scope): 建池(ensure_pool)/发计数(acquire_lease)/换代退休(release_owner)/停机等待(drain); 不做业务查询、不做归还中介 | ai_service: BaseAIService | scope 实例; 属性 ai_service/ref_count/is_released |
| `get_scope` | [70] 取当前代 ConnectionScope(无则经 get_service 惰性建代); **orchestrator 唯一所有者入口** | — | ConnectionScope |
| `get_retired_scopes` | [70] 已退休代快照(list 拷贝), 供 `shutdown` 逐个 drain | — | List[ConnectionScope] |
| `shutdown` | [70] 停机收口 = `reset()` 换代归还 + 逐退休代 `drain`(timeout 为**全停机总预算**, 各代按剩余预算等, 耗尽即 warning 放行不阻塞退出) | timeout: float = 30.0 | None |
| `get_provider_adapter` | provider 适配层唯一查询口(注册表分派, 未注册回落默认单例)；**消费点 2 处**: client_sdk 组头/门禁/body 转换, model_service 组 Authorization。新 provider 接入 = `_ADAPTERS` 加一行 + adapters/ 加文件, 其余代码零改动 | provider: str | ProviderAdapter |
| `ProviderAdapter` | 适配基类(普通 class + 全 staticmethod, 非 Protocol/ABC 故无强制实现约束), 7 钩子默认行为==现状: `static_headers`(仅 Authorization) / `per_request_headers`(空) / `ensure_gate_body`(原样) / `endpoint_for`("/chat/completions") / `force_stream`(False) / `to_responses_body`(原样) / `error_message_map`(空)。**边界**: 只承载 HTTP 接缝差异与门禁 body/端点路由; schema/reasoning/工具别名属全局层绝不 provider 化 | — | Dict / bool / body |
| `OpenCliAdapter` | opencli 网关适配器(Responses 原生模型 muse-*/subq-savant-* 前缀通配全量走 /responses: 文本/图片/文件/音频/视频块、工具定义与调用/结果完整转换, 文件只发 input_file.file_data 绝不带 file_id; 其余保持 Chat) | — | Dict(Chat body → Responses body) |
| `needs_own_llm_client` | 客户端所有权判定单一真源(llm/child_client.py): 生命周期可长于父的后台消费者恒独占(不与父跨生命周期借池, 父收尾关池不影响子), 前台跨端点/换模型亦独占, 否则共享父客户端; 未来后台模式传 background=True 即复用 | background: bool, cross_endpoint: bool, model_differs: bool | bool |
| `derive_child_llm_client` | 派生独立 LLM 客户端(llm/child_client.py): 优先父 BaseAIService.snapshot()(保 StreamChunk 语义与 close 三分支), 裸 LLMClient 退回 create_llm_client; share_parent_pool=True 复用父连接池(生命周期同父), False 独占新池(生命周期自持, 调用方 finally close) | parent_llm, model_ref: ModelRef, env: dict, *, share_parent_pool: bool | BaseAIService 快照 / LLMClient |


---

## 六、使用示例

### 6.1 正确做法

```python
# 有公用函数，直接使用
from app.utils.json_utils import parse_json
from app.utils.time_utils import ensure_timestamp_milliseconds

result = parse_json(json_str)
timestamp = ensure_timestamp_milliseconds(ts_value)
```

### 6.2 错误做法

```python
# 错误：重复实现已有函数
def my_parse_json(json_str):
    try:
        return json.loads(json_str)
    except:
        return None  # 禁止！已有parse_json函数
```

---

## 七、语法护栏（app/tools/toolhelper/syntax_validator.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `validate_syntax` | 多语言(py/pyw/pyi/json/yaml/yml)语法校验；BOM去扰；OCP注册表+unknown fail-open；异常不500(降级invalid) | content: str, language: str, file_path: Optional[str]=None | SyntaxCheckResult(valid/language/error/line/suggestion)；error_text() 组装对外字串 |
| `detect_language` | 探测语言(扩展名+_CODE_EXT, shebang回退, unknown fail-open) | file_path: str="", content: Optional[str]=None | str |
| `SyntaxCheckResult` | 校验结果dataclass | — | .valid/.language/.error/.line/.suggestion + error_text() |
| `VALIDATORS` | 语言→校验器 OCP 注册表 | — | dict |
| `_strip_bom` | 去除行首UTF-8 BOM(efbbbf) | content | str |

---

## 八、Safety层（app/safety/）

### 8.1 路径属性判定（path_guard.py）— 是什么路径

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `is_system_protected_path` | 系统保护目录判定（检测+策略单源：展开后取盘符后第一段比对 SYSTEM_PROTECTED_DIR_NAMES；mode 决定禁否，`read` 放行 / `write`·`delete` 拦；异常不静默放行） | file_path: str, mode: str | bool |
| `is_disk_root` | 是否磁盘根（`C:\` / `D:\`），三处判定收敛到此 | file_path: str | bool |
| `is_code_root_path` | 是否落在代码库根及其子/父级（tool 禁区，开关无关硬拦截） | file_path: str | bool |
| `is_protected_root_itself` | 是否受保护根自身或其上级祖先（B 族，可授权）；fail-closed：根集读取失败按禁处理 | file_path: str, extra_roots: Optional[Iterable[str]] | Optional[str] |
| `SYSTEM_PROTECTED_DIR_NAMES` | 系统保护目录名单（windows / program files / programdata / winnt / system32 / system 等，大小写不敏感） | — | frozenset[str] |

> 2026-10-15 小欧 文档[35] 阶段五：由 `app/utils/path_utils.py` 迁回安全域（原为绕 tools→safety 越层而寄居 utils，属职责错位）。本模块零配置零 I/O、不读 `security.enabled`，是全套路径安全中**唯一允许工具层直接依赖**的部分（守护白名单 `TOOLS_SAFETY_ALLOWED`）。

### 8.2 路径可用范围（path_scope.py）— 哪里能用

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `get_existing_drives` | 动态获取当前存在的磁盘符号列表（不写死，遍历A-Z探测，应对U盘插拔/盘符重映射） | 无 | List[Path] |
| `get_system_drive` | 动态获取真实系统盘符（SystemRoot/WINDIR环境变量→SystemDrive→探测存在\Windows的盘符→兜底C:） | 无 | str |
| `get_default_allowed_paths` | 默认白名单（主目录+`/tmp`+`/var/tmp`+项目根+授权目录+会话工作区；废除「所有现存盘符」全盘放开，lazy动态计算） | 无 | List[Path] |
| `_get_project_root_safety` | 获取项目根供Safety层判定（统一走 config.get_project_root()，未配置→用户主目录） | 无 | Path |

> 2026-10-15 小欧 文档[35] 阶段四：自 `path_safe_check.py` 拆出（环境事实查询，与"路径是否属禁区"是两种关注点）。本模块不含安全判定。

### 8.3 三线共用判定步骤（path_check_common.py）— 怎么查

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `check_preconditions` | 路径穿越硬拦前置：路径含 `..` 或 realpath 解析出穿越 → 命中返回原因文案，通过返回 None（空值先由 `reject_reason_empty_path` 判；归属由 safety 层定） | file_path: str | Optional[str] |
| `has_path_traversal` | 路径穿越轻量判定（工具层专用）：按 `\` 和 `/` 切分后任一段 == `..` 即 True；纯内存/无 realpath，适合工具入口快速拦截 | path: str | bool |
| `check_whitelist` | 白名单前缀匹配（含盘根特例） | file_path: str, allowed_paths: List[Path] | bool |
| `resolve_allowed_paths` | 白名单取值：显式传入优先，否则取 `path_scope.get_default_allowed_paths()` | allowed_paths: Optional[List[Path]] | List[Path] |

> 2026-10-15 小欧 文档[35] 阶段一新建。**禁区分类不在本模块**：`_is_forbidden_path` 按 mode 决定读放行/写删拦，三线传入的 mode 不同，故由三线各自直调。

### 8.4 读/写/删三线（read/write/delete_path_check.py）— 各线策略

三线签名相同：`validate(file_path: str, allowed_paths: Optional[List] = None) -> Tuple[bool, Optional[str], Optional[str]]`

| 模块 | 常量 | 独有策略 | 禁区判定档位 |
|---|---|---|---|
| `read_path_check` | `READ_MODE="read"` | 禁区放行 + 白名单外放行（读不写盘，内容敏感性交 contentFilter） | 传 `READ_MODE` |
| `write_path_check` | `WRITE_MODE="write"` | system 硬拦；non_system 与白名单外可申请任务级授权 | 传 `WRITE_MODE` |
| `delete_path_check` | `DELETE_MODE="delete"` | **所有禁区一律硬拦、无授权分支**（删不可逆）；白名单外可申请授权 | 传 `DELETE_MODE` |

**三线权限封装口（返回 `SafetyResult`，供确认段统一消费）— 2026-10-17 小欧 文档[38] 基础归一化：**

| 封装口 | 返回 | 语义 |
|---|---|---|
| `read_path_check.check_read_permission(path, params=None)` | `SafetyResult` | 读线放行；仅空/穿越/异常 `blocked` |
| `write_path_check.check_write_permission(path, params=None)` | `SafetyResult` | system→`blocked`；non_system/白名单外→`requires_confirmation`+`auth_path`；合法→放行 |
| `delete_path_check.check_delete_permission(path, params=None)` | `SafetyResult` | `guard`(删根底线)→`check_delete_risk`(非法输入 fail-closed + 权限矩阵出 拒绝/确认/放行) |

> 2026-10-17 小欧 文档[38] 基础归一化：read/write 新增 `check_*_permission`，与既有 `check_delete_permission` 同签名同返回；read/write 两封装口照搬 `path_tool_safety_checker._check_known_risks` 单路径分流口径。

> 2026-10-15 小欧 文档[35] 阶段一新建。**九格契约表（读/写/删 × 各类区域）单一真源在 `path_safe_check.py` 模块头**，三线只负责本线实现，不重复维护表格。

### 8.5 路径检查总入口（path_check_entry.py）— 三通道分发

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `validate_tool_path` | SA5 唯一入口：按 `ToolMetadata.action_kind` 分派（`none` 直接放行 / `multi` 走多动作通道 / 其余走对应线）；**返回值四元组**，`failed_path` 由本层填真实解析后路径（BUG-D 修复要点） | tool_name: str, params: Dict | Tuple[bool, Optional[str], Optional[str], Optional[str]] |

> 2026-10-15 小欧 文档[35] 阶段一新建。已删除原 `validate_path` 及其 `mode` 参数（用参数模拟分支者当消灭），**不设转发壳、不留兼容入口**。

### 8.6 多动作通道（multi_path_check.py）— 一次调用多个动作

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `MULTI_ACTION_PARAMS` | 6 个复合工具的参数档位声明（copy/move/compress/extract/rename/edit 的 path 与 dest **一律 write** —— 源虽只读但意图是把数据搬离原地，判读线会导致系统文件可被压缩复制 = 数据外泄） | — | Dict[str, Dict[str, str]] |
| `resolve_path_param` | 工具逻辑路径参数→真实文件系统路径（download.dest 相对下载目录 / rename.dest 仅文件名需解析） | tool_name, key, value, params | str |
| `validate_multi_path` | 复合工具按声明表逐参数选线校验 | tool_name, params | 四元组 |
| `validate_bash_targets` | bash 命令内写/删目标抽取（不解析 shell 语法；命删动词走删线，命写动词/重定向走写线） | command: str | 四元组 |

> 2026-10-15 小欧 文档[35] 阶段一新建。删除动词正则 `_DELETE_CMD_RE` 仍留在 `app/tools/fundamental/shell_command_guard.py`（属工具层 shell 静态检查职责，迁移会新增 tools→safety 依赖）。

### 8.7 禁区分类内核（path_safe_check.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `_is_forbidden_path` | 判断路径属哪类禁区（磁盘根/系统敏感文件目录/系统保护目录→`"system"`；代码库根与受保护根→`"non_system"`；非禁区→`None`）；异常一律判 `"system"`（fail-closed） | file_path: str, mode: str | Tuple[Optional[str], Optional[str]] |

> 2026-10-15 小欧 文档[35]：由 577 行瘦身至 215 行，只保留禁区分类内核（读/写/删三线共同调用并传本线 mode）与九格契约表。原 `validate_path` / `validate_tool_path` / `_resolve_path_param` / `_validate_shell_write_targets` 及磁盘枚举、白名单构建均已迁出。

### 8.8 delete 专属差异判定（delete_safety.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `_as_bool` | ~~布尔强转（防LLM原始参数 'false'/'true' 字符串陷阱: bool('false')==True）~~ **已于 2026-10-15 删除**（内联进 check_delete_risk，isinstance 前置为冗余分支；全仓唯一布尔解析实现见 app/config.py `env_flag`） | ~~v: Any~~ | ~~bool~~ |
| `check_delete_risk` | delete 差异判定，恒返回 SafetyResult；非法输入(空/`..`穿越) fail-closed blocked；归属查 `path_dir_lists` 名单 + `PERMISSION` 矩阵出 拒绝/确认/放行；fail-closed：格式化异常或名单读取失败一律 blocked | params: dict | SafetyResult |
| `_get_allowed_roots` | ~~删除判定允许根列表~~ **已于 2026-10-15 删除**（根集合收为 `app/utils/path_utils.py` 的 `get_allowed_roots()` 公开单源） | — | — |
| `_is_inside_any` | ~~目标是否位于任一允许根内~~ **已于 2026-10-15 删除**（零外部调用，内联为 `any(p == root or root in p.parents for root in roots)`） | — | — |

> 消费链：path_tool_safety_checker.check_before_execute 对 delete 一次性计算 delete_risk，危险项入 _check_known_risks 无条件拦截，其余入 _get_needs_confirmation 确认分流

### 8.9 路径格式化与归属判定内核（path_dir_lists.py）— 全系统单一真源

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `format_path` | 路径格式化唯一真源：把同一目标的多种写法(剥 `\\?\`/`\\?\UNC\` 前缀、expanduser、realpath 解 symlink/8.3 短名/正斜杠、折叠重复分隔符、去尾部分隔符保盘根、盘符大写)统一到一种格式；名单构建 `_complete`、查询判定 `classify_path`、安全入口工具参数三处共用 | file_path: str | str |
| `classify_path` | 路径格式化 + 五档归属判定(禁区系统/禁区非系统/白名单自身/白名单下级/白名单外)唯一入口；读/写/删/dual/shell 各线共用 | file_path: str | Tuple[str, Optional[DirRule]] |
| `absolutize_path` | 相对路径绝对化唯一真源：绝对原样；相对 = `abspath(join(base, path))`，`base` 由调用方按语义传入(工具工作区/下载目录/源父目录等)，不内置工具专属基准、不用进程 cwd；不做穿越处理。安全入口 `_format_tool_paths` 与 download 工具共用 | path: str, base: str | str |
| `get_download_dir` | 下载目录唯一真源 = `get_config().get_project_root()/download`(未配回落用户主目录)；download 工具与安全入口 `_format_tool_paths` 共用(在安全层调用不反向依赖工具) | 无 | str |

### 8.3 白名单外临时授权（temp_auth.py，位于 app/safety/）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `grant_temp_auth` | 临时授权某路径（一次一申请、支持递归、per-request ContextVar隔离） | root: str, recursive: bool | None |
| `clear_temp_auth` | 清空当前作用域临时授权 | 无 | None |
| `is_temp_authorized` | 检查路径是否在临时授权范围内（含子目录树） | file_path: str | bool |
| `get_authorized` | 获取当前作用域授权映射 | 无 | Dict[Path, bool] |

> 消费链：path_tool_safety_checker._check_known_risks 检测到白名单外路径(非禁区) → SafetyResult(requires_confirmation+auth_path，auth_path=failed_path 真正越权参数, 非固定path-or-dest) → action_handler 确认后 grant_temp_auth → validate_path 放行本次；**react_cycle.run_react_cycle task结束 finally 调 clear_temp_auth() 清除(task级清零点)**；禁区(代码库根/系统目录)不受临时授权影响永久封锁

### 8.4 受保护进程集合（path_tool_safety_checker.py，位于 app/safety/）

宿主关键进程 PID 的唯一组装点（2026-10-08 事故驱动新增）。供给 1.15 的 `is_process_kill_protected` 判定"命令是否要杀宿主自己"。此前 `check_shell_command_risk` 的 `protected_pids` 参数全项目无第二处传值，保护盾恒不生效。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `_protected_pids` | 组装宿主关键进程集合：后端自身 `getpid()` + 父进程 `getppid()`（uvicorn `--reload` 为父子双进程，只护自己漏一半）+ shell 池 `get_all_pids()`（池未初始化时降级为只护自身，不拖垮安全判定）。**已知不完美**：`getppid()` 覆盖不到 `--reload` 派生的 worker 子进程，待办 | 无 | set[int] |

> 消费链：`_get_needs_confirmation` 的 shell 分支前置 `is_process_kill_protected(cmd, _protected_pids())`，命中即 `blocked=True` 直返（不进弹窗、不进沙箱预检）。

### 8.10 Shell 命令词法层（shell_parse/lexer.py）— 小欧 2026-12-14 登记

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `brace_block_inners` | 顶层大括号块内层文本清单（引号、注释与 `${}` 内花括号不计数；只认 `_brace_events` 块外事件，与 `_split_respect_quotes` 共用同一扫描口） | text: str | List[str] |
| `executable_block_inners` | 顶层块中块前上下文确定执行的内层文本清单（控制头收尾/块续接符/`try-catch-finally-else-do` 词尾才出，赋值/参数位/定义头等执行不定不出；北京老陈确定性原则：拿不准不下钻） | text: str | List[str] |
| `split_statements` / `split_pipeline` | 语句/管道切分（块感知：大括号块内不切 `;`/`&&`/`||`/换行/`|`；`split_statements(text, shell)` 必填三型分派，cmd/bash 单 `&` 亦作分隔且重定向内 `&` 除外，ps 不切保调用符 — 小欧 2026-12-20） | text: str, shell: str | List[str] |
| `_brace_events` | 块外花括号事件唯一扫描口（内部，供深度计数与块内层提取共用；引号/注释/`${}` 内不产事件，注释跳过走 `_is_comment_start` 同一判据） | text: str | Iterator[tuple] |

> 2026-12-14 小欧 登记：`brace_block_inners` 随花括号块扫描收口首次入清单；深度计数与块提取此前为两份同口径扫描器，已收口为 `_brace_events` 单源。`normalize_persisted_messages` 已迁入 `compaction.assembler` 并公开（见 §3.5），本清单不再记其私有旧名。

---

## 九、E2E测试层（backend/e2etests/e2emodel/）

### 9.1 E2E公共辅助（e2e_helpers.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `verify_db_tool_usage` | DB侧工具步骤统一校验（case脚本唯一入口）: 工具步骤数≥min_tool_steps、expect_any_tools至少命中一个、每个工具步骤按step号配对observation步骤tool_result[]非空; 内部复用_is_action_step/_action_entries新旧协议自适应, §10.3模型变更仅改此一处 | db: Dict[str,Any](check_db返回值), expect_any_tools: Optional[List[str]]=None, min_tool_steps: int=1 | List[str] 问题列表(空=通过) |
| `READ_TOOLS` | 读类工具名唯一源常量(DRY): {"read","read","readmedia"}; SSE has_read断言与verify_db_tool_usage(expect_any_tools=READ_TOOLS)共用, case侧禁再散落本地read_tools字面量 | 无（set常量） | Set[str] |

---

## 十、模型/配置域（app/services/settings/ + app/services/model/）（v4.19 登记 — 小沈 2026-09-20）

### 10.1 设置页服务（settings_service.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `get_all_groups` | 设置页 6 组全量读（data+sources+版本+mtime），env 标注 + secret 掩码 | 无 | Dict: {groups, version, mtime} |
| `load_security_docs` | 安全 Tab 三段只读说明文案：读 `app/datafile/*.md` 插值 5 个 `{{占位符}}`（含 `FORBIDDEN_PATHS_WINDOWS_REL_*` 相对段清单）；单文件缺失降级为一行提示并落 warning，不抛异常 | 无 | Dict: {policy, flow, classification}（值为已插值 md） |
| `get_group` | 单组刷新（未知组名 ValueError 拒） | group: str | Dict: {data, sources, mtime} |
| `get_schema` | 6 分组 schema（前端初始化/核对） | 无 | Dict: {groups} |
| `get_setting` | 后端任意处一行读取有效值（env 覆盖自动生效） | key: str, default: Any | Any |
| `update_settings` | PUT /settings：全部 key 一次 merge_region_patch 单次落盘；ai.model_ref 内联结构+扁平双写 | patch: Dict[str, Any] | Dict: {ok, updated, need_restart, warnings, mtime}（失败时含 errors） |

### 10.2 通用 region 合并 / secret 掩码（service/model/config_helpers.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `merge_region_patch` | 通用 region 合并写（settings_service/model_service 共用，DRY 单点；v4.11 核查 B2 上提）：filelock 并发锁→备份→内存合并→_validate_config_integrity 校验→_order_for_dump 保序→atomic_write 原子写→重读逐键验证→reload→异常回滚，返回 backup_path | region_updates: Dict[str, Any], scope: str | str（backup_path） |
| `mask_secret_value` | secret 掩码唯一权威（全项目共用，永不返明文）。2026-09-27 起返 {configured, masked} 两键，masked 为后端一次生成的最终可显示串：len>8 → 前4+`****`+后4；4<len<=8 → `****`+后4；len<=4 → `****`；空 → {configured:False, masked:""}。前端只回显 | value: Any | Dict: {configured: bool, masked: str} |

### 10.3 模型编排器（model_service.py）

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `get_models` | GET /models：providers/models 层级 + current_model_ref | 无 | Dict: {providers, current_model_ref} |
| `get_providers` | GET /providers：provider 列表（含掩码 key） | 无 | List[Dict] |
| `add_model` | POST /models：校验存在+唯一 → 单次 region 合并落盘 | provider, model, label, model_params, range_, capabilities | Dict: {ok, mtime, ...} |
| `update_model` | PUT /models/{p}/{m}：label/range/capabilities 写 model_meta；model_params 逐键 merge；remove_params 键级删除（先从 model_params/range/param_options 删键再 merge model_params，空 mp=整块清空与 P8 叠加） | provider, model, fields | Dict: {ok, model, mtime} |
| `delete_model` | DELETE：models[] 移除 + 清 model_params/model_meta 块；删当前 → 自动切换（switched_to）；无模型跨 provider 回退 | provider, model | Dict: {ok, switched_to, mtime} |
| `add_provider` | POST /providers：name 唯一 → 写入 ai.{name} 块 | name, label, api_base, api_key, model, timeout | Dict: {ok, provider, mtime} |
| `update_provider_config` | PUT /providers/{name}：改 api_key/api_base/timeout 立即生效；clear=true 清空 api_key | name, fields | Dict: {ok, provider, mtime} |
| `delete_provider` | DELETE /providers：级联删 ai.{name} 全块 + 删当前自动切换（switched_to）；禁删最后一个 | name | Dict: {ok, switched_to, mtime} |
| `_require_provider_for_fetch` | [68] 拉取前置校验层：provider 存在性 + api_base 非空，返回 (p, api_base) | name, ai | Tuple[Dict[str, Any], str] |
| `_http_get_remote_models` | [68] HTTP 拉取层 GET {api_base}/models → (resp, err)；网络异常统一 err 文案；timeout 30s | api_base, headers | Tuple[Any, Optional[str]] |
| `_KEY_ALIASES` + `_canon_item` | [68] 中央别名表 + 入口归一：同义键（name/display_name/title、pricing/pricings/cost、context_length/context_window、max_output_length/max_output_tokens/max_output、supported_parameters/supported_sampling_parameters）在此收敛，新厂商只加表行不碰逻辑；`_first_alias` 已退役删除；2026-11-09 增 metadata 子对象降嵌套（OpenCode 网关方言，顶层优先空位回填） | 表 + item | Dict |
| `_str_list` | [68] 远端值收敛为 List[str]：非数组退空列表、非字符串成员丢弃（防错型打挂挂 response_model 的 DTO） | value | List[str] |
| `_flatten_pricings` | [68] zenmux 式 pricings（复数嵌套）拍平 → {prompt/completion: str}；只取 perMTokens（perCount 跳过，不污染免费判据） | pricings | Dict[str, str] |
| `_numeric_cost_to_pricing` | OpenCode 网关 cost{input,output:每百万token数值} → {prompt,completion}字符串（喂免费判据）；非数值形状退空 dict，调用方保留原值 | pricing | Dict[str, str] |
| `_merge_capabilities` | [68] capabilities:{reasoning:bool} 对象并入 supported_features（去重）；其它键不猜语义 | feats, capabilities | List[str] |
| `_parse_remote_models_body` | [68] 响应解析层 → (models, err)；HTTP>=400 提取 error.message / 非JSON / data 非数组 → err；id 缺失丢弃；**键名先经 `_canon_item` 中央别名表归一**（`{**architecture, **item}` 合成查找视图管层级，顶层优先嵌套兜底 → input/output_modalities）；下发 15 字段含 max_output_length/input_modalities/output_modalities/supported_features/publish_time | resp | Tuple[Optional[List[Dict]], Optional[str]] |
| `fetch_remote_models` | [68] GET /providers/{name}/remote-models：后端代理绕 CORS；本地校验 400/404，远端失败统一 200+ok:false；key 取值三级优先（probe_key → env `{NAME}_API_KEY` → config）；**key 空白时 pop 掉 Authorization 头**（基类无条件造空 Bearer，无鉴权端点会 400），不动 adapter 基类以免波及 LLM 主链 | name, probe_key=None | Dict: {ok, provider, models, count, configured, current_model, status_code, category, message?} |
| `replace_provider_models` | [68] PUT /providers/{name}/models：替换式写 ai.{name}.models + 差集孤儿清理（removed 键写 None 叶，禁空 dict）；env 接管/空列表/移除当前全局模型 → 400 | name, models | Dict: {ok, mtime, added, removed} |
| `REASONING_EFFORTS`（app/constants.py） | 推理档位四值表单一真源（default/low/medium/high）：`DEFAULT_PARAM_OPTIONS` 与 settings_registry 全局下拉共同引用，禁再手写字面量 — 小欧 2026-12-12 | 无（常量） | List[str] |

### 10.4 生成端点单点（generation/generation_client.py）[15] 2026-11-09

生图/生视频端点唯一 HTTP 出口：设置页「生成验证」探测腿（probe-output）与 Phase B 真业务（会话生图工具 + 产物回传）共用同一函数，**生成端点禁直连 httpx**。视频腿是异步任务：提交拿 task_id → 轮询任务详情 → 取产物直链。

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `generate_image` | 生图唯一 HTTP 出口（t2i/i2i 同端点同函数）；settled 三态与 `_probe_once` 同口径（200 有产物=ok / 400·415·422 或无产物=none / 401·429·5xx·网络错=未定）；`out` 可选出参：成功写未截断产物 url/b64，各出口写 `meta`（厂商响应剔产物本体后的其余字段），探测腿不传则三元组不变(OCP) — 小欧 2026-11-21 | api_base, headers, model, prompt, image=None, timeout=120, out=None | Tuple[bool, str, bool] |
| `generate_video` | 生视频唯一 HTTP 出口（t2v/i2v 同端点；提交+轮询，`mode` 必填；i2v 素材字段为 `images` 数组）；settled 口径同 `generate_image`，另将队列已满/轮询超时/轮询非 200/任务 failed（厂商侧失败无原因）/无 task_id 判为未定（不可归因模型）；`out` 可选出参：成功写未截断 mp4 url（原大小写，签名参数敏感），no_task_id/done/no_output_field/failed 四类出口写 `meta`（失败态的 code/message 原文保留）— 小欧 2026-11-21 | api_base, headers, model, prompt, mode, images=None, timeout=120, poll_timeout=600, out=None | Tuple[bool, str, bool] |
| `_prune_meta` / `_put_meta` / `_resp_meta` | 厂商响应 → `meta` 的收敛口：`_prune_meta` 递归剔除产物本体（键名命中 `b64_json`/`url`/`image_url`/`video_url`/`image`/`mask`，或键名含 `b64`/`base64` 的字符串——与 out 里的 url/b64 重复且是 MB 级）、超 8192 字符的单值、空容器（返回 `_META_EMPTY` 哨兵），结构化 `image`/`mask` 元数据照常保留；`_put_meta` 累积合并落 `out["meta"]`（后者覆盖同名键，提交阶段拿到的 task_id 不被后续缺项抹掉），`out=None`（探测腿）零影响；`_resp_meta` 把非 200 响应体（JSON 原文，解析不出则 status_code + 截断 body）转 meta，失败态的 code/message/request id 因此可落档。字段存留由调用方决定（summary/metrics/other_data 三处分工） | out, data / resp | None / Dict |
| `_video_status` / `_video_url` / `_video_reason` / `_source_unreachable` | 视频响应解析私有辅助：状态串兼容平铺与 `data.status` 包裹；产物地址按键名含 video 优先、再退 `.mp4` 直链（响应常同时带封面/尾帧图，只取 `url` 会拿错）；失败原因取 `error/message/fail_reason` 首个非空文本，原样进 evidence；素材抓取失败判定图/视频两腿共用（中英两种报错） | data / text | str / bool |
| `REJECT_STATUS` | 确定拒绝状态集 {400, 415, 422}；输入腿 `_probe_once` 与视频腿同取此常量（**单源，勿再复制**） | 无 | frozenset |
| `IMAGE_PATH` / `VIDEO_PATH` | 生成端点协议常量（images 同步产物 / videos 异步 task）；生图实际端点由 `adapter.image_endpoint(has_refs)` 按厂商+有无参考图选定（默认=IMAGE_PATH；sensenova 有参考图走 `/images/edits`）— 小欧 2026-11-22 | 无 | str |
| `PROBE_PROMPT` / `PROBE_I2I_PROMPT` | 生成验证探测 prompt 常量（t2i 确定性图形；i2i 只改主色调，对任意图源通用） | 无 | str |
| `PROBE_VIDEO_PROMPT` / `PROBE_VIDEO_I2V_PROMPT` | 视频腿探测 prompt（t2v 确定性短时长运动；i2v 只做轻微推近，不假设图内容） | 无 | str |
| `VIDEO_MODE_T2V` / `VIDEO_MODE_I2V` | 视频 `mode` 枚举单源（真机实证：`text`=文生视频、`reference`=图生视频；缺省或取值非法一律 400 `mode 无效`） | 无 | str |
| `VIDEO_POLL_INTERVAL` / `VIDEO_POLL_TIMEOUT` | 轮询节奏(5s)与单腿轮询上限(600s)：真机实测排队约 250s + 生成，上限须覆盖排队，超时只记未完成不下能力结论；注意 3×30s 队列重试在轮询窗之外，两腿串行总窗最坏≈23 分钟（前端 axios 显式 1_800_000 对齐，反向代理部署须放行同级 read_timeout） | 无 | float |
| `VIDEO_DONE` / `VIDEO_FAILED` | 任务终态集合（completed/succeeded/success 取产物；failed/error 判确定拒绝） | 无 | frozenset |
| `PROBE_IMAGE_URL` | 生成腿探测图源（i2i 图片输入 / i2v 首帧）：公网位图直链，**禁 ico/短链/鉴权地址**；与输入腿内联素材解耦，失效时只换这一行 | 无 | str |

---

## 版本历史

行序说明：顶部为当前升序块（v5.63 起，新条目追加在块末；v5.63/v5.64 已归位），其后为遗留倒序块（v5.62 及更早，保留原序不重排）；表内存在历史重复行，检索请按版本号搜索，勿依赖位置。

| version | 时间 | 更新内容 | 作者 |
|------|------|---------|------|
| v5.63 | 2026-12-12 08:53:41 | **联合审查整改补登**: §1.1b 新增 `app/utils/coerce.py` 的 `coerce_nonneg_int`（配额归一单源，含 .inf/bool 防御）；§3.5 补登 `get_summary_spec`/`SummaryPromptSpec` 摘要模板加载单源 | 小欧 |
| v5.64 | 2026-12-12 10:04:00 | **推理档位四值表单源补登**: §10.3 增 `app/constants.REASONING_EFFORTS`（model_service 兑底表与 settings_registry 全局下拉共用，常量归 constants.py 单源） | 小欧 |
| v5.65 | 2026-12-14 | **Shell 词法登记补登**: §8.10 新增 `lexer.brace_block_inners`/`_brace_events`，花括号扫描收口单源（深度计数与块提取共用事件口）；strip_history_msgs 迁入 assembler 表述订正 | 小欧 |
| v5.66 | 2026-12-14 | **公开化改名补登**: §3.5 摘要/阈值函数改名转公开（`generate_summary_from_entire_history`/`generate_merged_incremental_summary`/`validate_summary_or_return_empty`/`estimate_summary_fed_messages_tokens`/`load_summary_template_spec`/`get_loop_trim_trigger_threshold`/`get_summary_overwindow_threshold`/`get_protected_rounds_from_config`/`normalize_persisted_messages`/`remove_leading_summary_source_labels`），§3.2 历史加载函数改名 `load_chain_messages_in_id_range`，逻辑不变 | 小欧 |
| v5.67 | 2026-12-14 21:59:02 | **登记文字纠正**: §3.5 validate/generate 两行「六段」改「模板段清单/段落」，trim_trigger_line 行 `(ctx)` 改 `context_window_tokens`，与七段模板及参数改名对齐（仅文字，逻辑不变） | 小欧 |
| v5.68 | 2026-12-14 | **函数迁域补登**: `remove_leading_summary_source_labels` 自 assembler 迁入 summary（摘要文本归一归摘要引擎域）、`get_protected_rounds_from_config` 自 split_turn 迁入 agent_utils（配置取值归阈值域），调用方同步改导入，逻辑不变 | 小欧 |
| v5.69 | 2026-12-14 | **剪枝函数整改补登**: `truncate_tool_results_to_observation_segment` 改名并改末标记截断/不改入参，`keep_valuable_messages` 增 estimator 必填同尺并返回浅拷贝，删 `_msg_cost` 登记行（私有内部改名 `_message_token_cost` 保留供蒸馏），配对/结构锚/时序逻辑不变 | 小欧 |
| v5.70 | 2026-12-14 | **函数改回原名补登**: `truncate_tool_results_to_observation_segment` 改回 `use_tool_observation`（北京老陈定，末标记截断/不改入参行为不变），§3.5 登记行同步 | 小欧 |
| v5.71 | 2026-12-15 | **final 九项整改补登**: _salient_tokens 线性化、参数截断级、段落行首校验、content 空值归一、normalize 保留 reasoning、source_char_count 含参数长度、save_final 条件写、should 删 has_final 形参，逻辑不变项见各条 | 小欧 |
| v5.70 | 2026-12-14 22:41:14 | **登记订正**: §3.5 `estimate_tokens` 系数真源改 `agent_utils.CHARS_PER_TOKEN`（原误记 `compaction_constants`，定义在 `agent_utils.py:63`）；`validate_summary_or_return_empty` 的 `template_spec` 改必填关键字参，登记参数列同步补 `*` | 小欧 |
| v5.71 | 2026-12-14 22:50:57 | **删形态扫描留五式与确定性收口**: 删除解析废止全语句形态扫描主路径，只留 M1 PS 平铺/M2 CMD 平铺/M3 bash 平铺（`_flat_operands` 全 token 可归类才出操作数）与 M4 robocopy 规范形/M5 find 的 GNU 规范形及确定执行块下钻（M4/M5 后于 v5.75 删除），其余整条放过；`lexer.prepare` 同文本 `$env:` 赋值在先时跳过展开防错径；`_brace_events` 口径补注释态（`_is_comment_start` 同一判据）；§8.10 新增 `executable_block_inners`（只出块前上下文确定执行的块，执行不定不下钻）；`is_path_command` 认子表达式开括号前缀 | 小欧 |
| v5.72 | 2026-12-14 23:10:17 | **删非确定函数**: 删除解析链谓词正则表与 `shell_has_*` 三函数、`_has_delete_special` 正则路由、高危观测日志分支、删除管道继承与继承 flags 谓词绑定（北京老陈令：不能 100% 正确的函数全删，flags 只由严格式开关原文绑定）；`shell_path_check` 放行铁律不变（无控制流改动），`parse_delete` 只留五式直取与确定执行块下钻 | 小欧 |
| v5.73 | 2026-12-14 23:12:41 | **留 verb 表删正则门**: `DELETE_VERBS_*` 三型表保留为 verb 作用域单一真源（北京老陈定案，就解析这些），严格式 verb 集由表派生（`_PS_FLAT_VERBS` 等），删除 `SHELL_DELETE_RE` 正则与 `parse_shell_action` 意图正则早退门，各段解析器自判、判不出即空清单；头部五式条目压缩 | 小欧 |
| v5.74 | 2026-12-14 23:19:10 | **自审收口**: PS 目标参数重复指定或值位为开关时整条放过（防双收/错收）；含 `$(){ }@` 的表达式段在段分派层整条放过，不落入其它解析器形态扫描产错动作 | 小欧 |
| v5.75 | 2026-12-14 23:20:06 | **减少功能**: 删除 robocopy/find 特例解析（`_special_delete_paths` 整函数与直调），删除解析只剩三型 verb 平铺（M1–M3）与确定执行块下钻，robocopy/find 语句整条放过 | 小欧 |
| v5.76 | 2026-12-14 23:29:55 | **三审错误解析收口**: 平铺尾注剥离防伪路径、注册表动词（`Remove-ItemProperty/rp`）不入平铺文件集、bash 动词大小写敏感校验、根相对/Unix 操作数整条放过、token 守卫加 `%`；`lexer.prepare` 展开跳过条件扩至大小写任意的 `$env:`/`${env:}`/`Set-Item Env:` 赋值与 CMD `set` 前置（防进程 env 错径，kill 解析同受其益） | 小欧 |
| v5.77 | 2026-12-14 23:30:51 | **三审复验收口**: matches str 分支超宽行（列截断）不再打完整标记；`remove_dangling` 直调接受 dict 形单调用与 normalize 同口径；`prune._ANCHOR_PREFIXES` 摘要前缀改走常量真源；`assembler` 导入行 ruff I001 订正 | 小欧 |
| v5.78 | 2026-12-14 | **三审P3收口**: `parse_delete` seen 死初始化改空集、头部五式条目补 M4/M5 废止注（现行三式+块下钻）；`parse_shell_action`/`lexer` 现行注释旧域订正（find/robocopy 特例已删）；本表 v5.71 重复两行合并为一行 | 小欧 |
| v5.79 | 2026-12-15 | **Final 压缩摘要登记**: 新增 `get_trim_trigger_max_tokens`/`load_anchor_delta`/`save_final_cover_summary`/`should_final_compact`/`build_final_summary_delta_messages`/`register_final_compaction`；`load_summary_template_spec` 增 scene 分流（start 行为不变、loop 新接入），两生成函数 `template_spec` 改必填关键字参 | 小欧 |
| v5.80 | 2026-12-15 | **Final 压缩按设计整改**: `load_anchor_delta` 改 §10.2.1 直连签名(start 闭包/final 直调)、`save_final_cover_summary` 直写本任务行返 bool、`load_summary_template_spec` 改 `loop` 必填关键字参、get_trim 非法值兜底；新增 `assemble_final_delta`/`execute_final_compaction` 登记，删 `build_final_summary_delta_messages`（禁 backward） | 小欧 |
| v5.81 | 2026-12-15 | **Final 二次核查整改**: `load_anchor_delta` 返回改 §10.2.1 dict 口径 `{ok,anchor,messages}`（start/final 两调用方同步读键）；`register_final_compaction` 唯一调用点改回 `agent_runner` 终态落库成功后（react_loop 收尾登记异步拼装查 DB 缺末步与最终答复）；`execute_final_compaction` delta 空/生成空/写回失败三处补留痕 | 小欧 |
| v5.82 | 2026-12-15 | **final 超窗线改裸窗口**: `execute_final_compaction` 判定线由窗口×调节系数改窗口本身（北京老陈定：ctx 就是窗口，不乘系数），删本模块对 `get_summary_overwindow_threshold` 的导入（本体仍供 start），三步 feed 逐级复算对窗口打 log，第三级预算不变恒低于窗口 | 小欧 |
| v5.83 | 2026-12-15 | **摘要标签独占一行+final写回加往次标签**: `SUMMARY_PREFIX_PREVIOUS/CURRENT` 改冒号空格加换行收尾、`_prefix_summary` 不再额外加换行（渲染不变）、`remove_leading_summary_source_labels` 只认新形态（禁 backward），存量旧形态 644 条已数据处理归一；`execute_final_compaction` 生成非空后前置往次标签再存库 | 小欧 |
| v5.84 | 2026-12-15 | **final 调用前工作同步前置**: 新增 `prepare_final_compaction`（落库后、后台启用前同步组装/判定/超窗三级，不通过不建任务），`register_final_compaction`/`execute_final_compaction` 签名收 prepared 结果，后台只剩独立客户端/生成校验/加标签/写回 | 小欧 |
| v5.85 | 2026-12-15 | **前置异常自兜底**: `prepare_final_compaction` 内部 try/except 归因“前置失败”返 None 并留痕（与 `execute_final_compaction` 对称，终态不受影响），收尾段外层不再把前置异常误称“登记失败”；`should_final_compact` 注释订正为三态门在同步前置校验（前置拆分后旧述失效） | 小欧 |
| v5.86 | 2026-12-15 | **终步摘要状态三审清理**: 新增 `mark_final_summary_status`/`set_final_summary_status`/`reconcile_pending_final_summary` 登记；删零生产调用的 `prepare_final_compaction` 包装只留 outcome 版；登记返 None 改回 skipped、清扫 pending 改 skipped、状态列默认空串、唤醒事件不落库防回放误弹、写回让位标 done；前端失败提示收口本会话+可见判定 | 小欧 |
| v5.87 | 2026-12-16 | **终步摘要状态空值单源+loop 模板段名同步**: 前端状态空值 `null`→`''` 与后端默认单源（Badge prop 同步）；loop 模板段名 `Task Goals`→`Expired Task Goals`（txt 可按需修改）同步模板内交叉引用与本地测试夹具；兜底常量冻结不许改（与 txt 脱钩、定义处注释注明），金样守卫改只守兜底自身完整性 | 小欧 |
| v5.88 | 2026-12-16 | **清理五个零生产调用备用函数**: 删 `should_compact_now`（现役 `message_builder._trim_signal`）、`use_tool_summary`（现役 `compress_long_tool_output`）、`split_history_window`（现役 `shrink_to_budget`）、`get_new_messages_since`（现役 `history_loader.load_anchor_delta`）、`inject_compressed_summary`（现役 `start_step._build_summary_injection`）；同步删 `TRIGGER_MAX_MSGS`/`USE_SUMMARY_MIN_CHARS` 常量与现行注释；`distill_fc_rounds` 为 final 选型否决但留用的轮级蒸馏能力，保留 | 小欧 |
| v5.89 | 2026-12-16 | **超长 tool 输出摘要保尾**: `compress_long_tool_output` 由只保首段改保首段+保尾段（`TOOL_SUMMARY_TAIL_CHARS` 与保首同源 500、中略字数明示），治尾部报错堆栈/结论被丢；短文本头尾重叠跳过防反向膨胀；仅影响 start 摘要前清洗链路（`shrink_to_budget` 第 2 级） | 小欧 |
| v5.90 | 2026-12-16 | **loop 裁剪三级渐进 + compress 出入口扩展**: `compress_long_tool_output` 增 `in_place`/`ignore_compressed` 两可选参（默认保持 start 原地改行为）；`trim_conv_history.trim_history` 增 `progressive` 开关，守卫后先走①切详情+截参数组→②压content（`min_release=0`/保首同尺protect）→③价值丢轮，达标用头部+队列判定（保护区不计入）、①②达标即停不进④，④保留纯最旧删除兜底；start/final 流程与默认行为零改动 | 小欧 |
| v5.91 | 2026-12-16 | **成对保护入函数 + ④兜底性能收口**: `keep_valuable_messages` 增可选参 `protect_user_final_pairs`/`boundary_final_present`（默认关保 final 行为不变；开启时有最终答复段 user+最终答复无条件保留防悬空答复、跨保护区对子末段 user 一并保护，loop ③开启）；`trim_conv_history` ④逐轮重扫 O(n²) 改一次预计算删除集合（逐条成本/段静态判定含段内任一答复即保 user/收尾一次孤儿清理，语义不变） | 小欧 |
| v5.92 | 2026-12-16 | **丢轮方法开关 + prune 缺省读配置**: `trim_conv_history.trim_history` 增 `use_valuable` 参数（设置页 `tuning.trim.valuable_discard_enabled` 驱动：开=③价值丢轮、关=跳过③走④最旧删除，①②不受影响）；`compress_long_tool_output` 缺省门槛改读 `tuning.trim.prune_protect_tokens`/`prune_minimum_tokens`（进设置页裁剪组紧邻开关，非法值回落常量，start/loop 显式口径不变） | 小欧 |
| v5.93 | 2026-12-16 | **开关改函数内读**: `valuable_discard_enabled` 改由 `trim_history` 函数内读（`use_valuable=None` 时读配置），`message_builder` 调用恢复原样零改动（订正 v5.92 读取点表述） | 小欧 |
| v5.94 | 2026-12-20 08:47:53 | **函数归位（纯搬移，逻辑零变化）**: `_persist_final`→`app/utils/background_tasks.await_shielded`；`_build_history_context`→`chat/history_loader.build_history_context`；并发闸门 `_task_gate`→`task/task_gate.chat_task_gate`（§3.16 落点与标题同步；`run_agent_gated` 留 `agent_runner` 仅接线） | 小欧 |
| v5.95 | 2026-12-20 09:14:16 | **收尾与落库管线归位**: §3.16d 新增 `StepPersister`（attach/flush/shutdown；队列、单消费者、通道路由、三类写自 `agent_runner` 迁入）；`agent_runner` finally 拆为具名步骤（`_finalize_task_row` 返回 footer 主写标志，保持"未达主链时兜底写 failed"的旧语义） | 小欧 |
| v5.96 | 2026-12-20 09:18:41 | **终态词表/统计帧单源**: §3.16e 新增 `status_table.terminal_status_from_end_type` 与 `agent_telemetry.build_final_stats_fallback`/`FINAL_STATS_REQUIRED_KEYS`（自 `agent_runner._derive_terminal_state`/`_publish_final_stats` 迁入），接线方不再复制映射与帧 schema | 小欧 |
| v5.97 | 2026-12-20 09:24:16 | **终态写归位**: §3.2 新增 db_ops 能力 `finalize_task`（`stream_orchestrator.build_db_ops` 构造；终态 UPDATE + 回填 chat_user_message final 同一事务，锚守卫/ModelRef/tool_paths 回归 chat 层），`agent_runner._finalize_task_db` 主体迁入；同步删除 runner 侧失效导入 | 小欧 |
| v5.98 | 2026-12-20 13:09:53 | **三堂会审稳定性整改**: `finalize_task` 缺失补 ERROR 留痕（杜绝静默跳过终态落库）；心跳间隔/失联阈值常量归位 `task_constant`（storage 函数内惰性导入断环）；`StepPersister` 正文回填改经 `db_ops.update_user_message_final` 注入（agent→chat 单向收敛）；`BUILTIN_AGENT_NAMES` 与 `BUILTIN_AGENT_IDS` 导入期守恒断言；新增依赖方向门禁脚本 `scripts/check_import_direction.py`（白名单只减不增） | 小欧 |
| v5.99 | 2026-12-20 15:33:14 | **8500 日志核查两项源码修复**: `RUNTIME_DISPLAY_KEYS[shell]` 补 `output_bytes/sampled_lines`（与采样器显示名对齐，消除每拍剔名 ERROR 与前端英文键名回落）；`get_loop_trim_trigger_threshold` 返回值钳制 ≥0（小窗口负阈值流入裁剪目标线，行为不变仅消除负数日志） | 小欧 |
| v6.00 | 2026-12-20 16:00:00 | **队列预算同步钳制**: `trim_queue_budget` 返回值钳制 ≥0，与触发阈值钳制同口径（基准/队列/触发三口径负值收口一致；出口经既有守卫早退，行为不变） | 小欧 |
| v6.01 | 2026-12-20 16:07:13 | **cmd/bash 单 & 语句分隔全覆盖**: `lexer.split_statements` 改 shell 必填三型分派（cmd/bash 单 `&` 作分隔、重定向内 `&` 除外、ps 不切）并补头历史；`parse_shell_action`/`parse_kill`/`parse_delete` 三调用方全传 shell（此前仅主解析路径生效，杀/删两链 & 后第二段漏检） | 小欧 |
| v5.98 | 2026-12-20 | **遗留问题整改**: `history_loader`/`step_persister` 迁移后日志前缀 `[Runner]` 归位本模块名；本表 v5.64/v5.63 两行归位正确时序 | 小欧 |
| v5.99 | 2026-12-20 | **版本表行序说明**: 明确顶部升序块/遗留倒序块与历史重复行的检索约定，避免再按位置误判版本时序 | 小欧 |
| v5.62 | 2026-12-11 22:56:37 | **三堂会审整改**: §1.30 分桶键升级 item+part 索引并增整段对账后缀补发（多 part/缺 id 混合不丢不重）、删无消费 phase 透传、非字符串文本守卫、失败错误三要素经 details 交分类器判可重试；移除死助手 `_responses_error_message`/`text_seen` | 小欧 |
| v5.61 | 2026-12-11 21:59:07 | **§1.30 新登记 Responses 流归一助手**: `llm/responses_stream.py` 的 `_output_text_of`/`_norm_responses_delta`/`_fold_emit_delta`+`_DeltaFoldState`/`_responses_completed_eval`/`_responses_error_message`（逐 item 去重、refusal 与失败终态、sidecar 保真） | 小欧 |
| v5.60 | 2026-12-11 20:08:44 | **三堂会审整改**: §1.28 表格两行归位；promptassets 解析点口径不变（子Agent边界删根目录回退、只认 promptassets/） | 小欧 |
| v5.59 | 2026-12-11 18:55:00 | **§1.29 新登记配置资源路径解析**: `app/config.py` 的 `get_promptassets_dir`/`resolve_prompt_asset`（promptassets 固定目录 + 文件名 basename 防穿越解析，摘要模板与子Agent边界两加载器共用单源） | 小欧 |
| v5.58 | 2026-12-09 23:42:12 | **§4.9 新登记遍历跳过目录判定**: `tool_constants.is_skip_dir`（`SKIP_DIRS` 补 `.ruff_cache/.pytest_cache/.mypy_cache` + `SKIP_DIR_PREFIXES` 的 `.venv-` 前缀），grep/listdir/find 遍历剪枝统一走该助手；grep 同批修无后缀二进制内容探测、正文替换符分桶与 UTF-16 豁免收紧（见 `test_grep_suspect_realworld.py` r01–r07） | 小欧 |
| v5.57 | 2026-12-06 12:13:48 | **文本编码判定/解码单源整改**: 新增 §1.28 `text_encoding.py`(`resolve_text_encoding` 评分制判定 / `decode_bytes` / `decode_with_encoding` / `detect_file_encoding` / `TextEncodingVerdict`, BOM 签名优先、suspect 与 lossy 解耦)与 §4.7 `file_encoding.py`(`ReadOutcome`/`LinesOutcome`/单次判定单次解码, safe_read_lines 增 error 通道)；§4.1 移除误挂的 4 个 file_encoding 条目并同步 `_decode_bytes_safe` 单源口径 | 小欧 |
| v5.56 | 2026-12-02 10:52:32 | **记忆系统整改与术语统一**: 四类记忆、删除/恢复/待确认/移除口语化, 工具错误码 READ→GET/WRITE→CREATE/FORGET→DELETE, 函数说明同步; 签名与行为不变 | opencode |
| v5.55 | 2026-11-27 07:28:20 | **§3.13 分层整改**: `vendor_spec.py` 是纯映射逻辑(零 I/O 零配置), 从 `services/generation/` 迁中立层 `app/utils/`, 供 tools 与 services 共用; generate_image/generate_video/media_generate 三处 import 同步改 `app.utils.vendor_spec`, 消除 tools→services 越层(架构边界测试违规项), 业务逻辑逐字未改 | 小欧 |
| v5.54 | 2026-11-26 | **进程域常量集中与并发真 bug 修复**: client 13 个 + host 1 个超时/退避/流控常量迁入 `app/proc/constants.py`, 去下划线(域级不变量)并按相互制约关系分组标注(RECV_SLACK ≥ IDLE_JOIN / 判死 ≤ RECOVERY_BUDGET); 宿主排队后重算命令预算(修复客户端误杀宿主并连累在飞命令的真 bug); guardian 单次 ping 失败改同 tick 复检一次才判死(防慢 CreateProcess 误杀, 又不拖慢真僵死恢复); 37 项测试 + 150 命令并发压测通过 | 小欧 |
| v5.52 | 2026-11-26 | **进程域目录归位**: 宿主与全部配套进程设施收拢到 `app/proc/`(host/client + proc_io/proc_utils/spawn_gate/win_job_object/console_mode/workers), 原 `app/proc_host/` 与 `app/utils/` 同名模块删除; 常量单点改 `app/proc/constants.py`(PROTO/DEFAULT_TIMEOUT), 启动入口改 `-m app.proc.host`, `.spec` hiddenimports 与全仓 42 处 import 同步; 第一章标题改为"全局层与进程域", 新增 1.26 控制台隔离/1.27 宿主进程; 纯路径迁移, 逻辑零变化, 36 项测试 + 150 命令并发压测通过 | 小欧 |
| v5.51 | 2026-11-26 | **三堂会审整改（小欧）**: 按禁止backward铁规删除 `OMNI_PROC_HOST=0` 本地回退开关与 `Disabled` 降级分支，§1.24 移除 `Disabled` 登记，PS 分支收敛为宿主单路径（宿主不可用按 error 返回）；`_client_with_deadline` 加放弃标记，消除连接超时后辅助线程连上无人接管的悬挂窗口 | 小欧 |
| v5.50 | 2026-11-26 | **新增 §1.24 进程宿主客户端 / §1.25 Job 句柄操作**（[65] E1）: 新建独立包 `app/proc_host/`（`__init__.py` 只放 `PROTO`、`host.py` 宿主进程、`client.py` 主进程薄代理），把 shell 的 `CreateProcessW` 外置到可抛弃宿主进程（一命令一连接、独立 Job 杀整树、连接/接收有界、宿主异常自动重建）；`win_job_object.py` 增 `create_kill_on_close_job`/`assign_to_job`/`terminate_job`/`close_job` 并改 logger 惰性导入（导入零副作用）；`proc_io.py` 同改惰性导入；`execute_shell_command.py` PS7/PS5 分支接入 `client.run()`（`OMNI_PROC_HOST=0` 为验证期本地回退）；`run_server.py` 增 `--proc-host` 入口与启动期 `ensure_host()`；`.spec` 补 hiddenimports | 小欧 |
| v5.49 | 2026-11-25 | **§2.4 新登记持久调度器(3.5)**(商量): `app/tools/timer/timer_set.py` 新增 `rebuild_timers_from_db()`(启动扫 timers 表 status='active' 恢复内存 call_later: 未到期按剩余秒重建 / 过期立即补触发, timers 表为跨重启唯一真源)与 `set_timer_resume_callback(cb)`(app 层注入"触发→回会话建任务"回调, tools 层禁 import app.services 故用回调注入解越层); 抽出 `_schedule_handle`(call_later 注册+callbacks 登记)供 timer_set 与 rebuild 共用(DRY); timer_set 落 session_id(取自 `tools/context.get_current_session_id`), 触发时经注入回调 `resume_session_with_notice` 回发起会话创建任务("到点自己干"), 无会话/无回调时维持原 log/http。`tools/context.py` 新增 `_current_session_id` ContextVar(get/set/reset), `tool_executor.execute_tool` 从 `agent._start_meta` 注入并 finally 清理。timers 表加 `session_id` 列(`_ensure_column` 幂等迁移); `main.py` startup 注入回调 + 调 rebuild(失败降级不阻断启动) | 商量 |
| v5.48 | 2026-11-23 | **§4.6 调度底座健壮性整改**(小欧): ①`classify` 增 `ERR_NET_NETWORK`(ConnectError/ConnectTimeout, 本地不可达)与 `ERR_NET_INTERNAL`(非 httpx 异常=本侧缺陷), 不再把编程错误当上游故障冷却 120s; ②`mark_failure` 只冷却分级表内错误码, 冷却记录带原因码, `cooldown_left` 换 `cooldown_info`; ③`run_chain` 增链级共享预算 `budget_sec` 并逐家下传 `remaining`(各家硬超时之和 80s 曾超外层 60s 保险丝, 整链 attempts 与已得结果全丢), 成功也入 attempts, 0 结果且存在失败/冷却时报真实错误而非 success 0; ④错误码迁 `tool_constants.py` 统一 `ERR_NET_*`; ⑤`search_web` 同步: 空守卫下沉进 text 分支(只带 structuredContent 的合法 MCP 响应曾被吞成 success 0)、SSE 取 result 帧、JSON 文本容忍围栏与前置空白并归一 `UPSTREAM_BROKEN`、放行整个 httpx 家族、bing 全域名网络失败上抛、`timeout` 参数作链级预算(默认 `SEARCH_WEB_TIMEOUT_DEFAULT=90`), 并移出 `TOOL_TIMEOUTS`/`TOOL_TIMEOUT_HINTS`/`TOOL_RETRY_CONFIG`(max_retries=0 使保险丝 105s 恒覆盖预算 90s); ⑥真实外网实测补 `anyio.EndOfStream` 等 httpx 未包装传输异常归 `UPSTREAM_BROKEN`(原落 `INTERNAL` 把上游断连谎报成本侧缺陷且不冷却) | 小欧 |
| v5.47 | 2026-11-23 | **§4.6 新登记网络检索后端调度底座**(小欧): 新建 `app/tools/network/net_backend.py` 作搜索链/抓取链共性编排底座(错误分类/分级冷却/尝试轨迹, 不含 provider 业务逻辑), 供 search_web 接入; 同批 search_web 接入 `SEARCH_CHAIN`+`run_chain` 统一调度(S2)、Parallel 优先读 MCP `structuredContent` + excerpts 全拼(S1)、MCP 流式读取限响应体 + NetError 穿透通用 except + JSON-RPC error 信封检查(S4) | 小欧 |

| v5.46 | 2026-11-22 | **§10.4 生图端点按适配器选**: `generation_client.generate_image` 端点由固定 `IMAGE_PATH` 改 `adapter.image_endpoint(has_refs)`, 基类默认 generations(探测腿/文生图/其他厂商零影响); `SensenovaAdapter` 覆写有参考图→`/images/edits` 且请求体改 `images:[{image_url:...}]` 方言; `IMAGE_PATH` 保留为默认端点文档常量 | 小欧 |
| v5.45 | 2026-11-21 | **§1.23 新登记产物声明契约**(小欧): 新建 `app/utils/artifacts.py` 作产物条目唯一契约模块（九函数：`normalize_artifact`/`artifact_dedup_key`/`artifact_exists`/`artifact_from_file`/`artifact_from_url`/`merge_artifacts`/`declare_artifacts`/`declare_artifact_file`/`read_declared_artifacts`）。字段定五字段 `tool_name`/`name`/`path`/`form`/`type`——原四字段缺形态维度，URL 与解压目录被下游当本地文件判失效；`form`(file/dir/url) 成为唯一形态字段，前端只按它分派。落点由 `llm_data.action.artifacts` 改 `other_data["artifacts"]`（`action` 是动作描述，塞清单属职责混用 SRP）。收集条件收窄为 `exec_code ∈ {success, warning}`（失败态误声明不进清单）；去重键统一（URL 去 query/fragment——换签名仍是同一条；本地 `normcase(abspath)`）；上限 50 保留最新并告警（长任务末尾产物才是用户关心的）。§2.1 同步删除 `with_artifacts`/`with_artifact_file`/`artifact_from_url`/`extract_ext` 四函数与 `_ARTIFACT_SUFFIXES` 登记，不做兼容层（禁 backward） | 小欧 |
| v5.44 | 2026-11-21 | 删除后台查询工具(北京老陈定案): 后台命令完成已有系统通知(含退出码/耗时/输出尾部)覆盖, 该工具不可替代性仅剩"读进程内注册表", 判定画蛇添足; 同批删除仅它调用的读口 `get_bg_info`/`find_bg_by_output_file`(无调用方, 不留死代码)与对应 schema 类、注册项 8 处; `ShellInput.background` 描述同步去掉"或用查询工具查询"; 通知降级落盘时保留输出文件供直接读取 | 小欧 |

| v5.43 | 2026-11-21 | 后台查询工具语义整改(北京老陈定案): 查询是只读动作, **结论恒为 success**, 三分类 `state`=not_found(不存在/已过期) / running(仍在执行) / finished(已结束); finished 由 `outcome`(completed/failed/timeout/oversize/killed, 按文件查无注册表记录为 unknown) 细分, `source` 标 registry/file 可信度; 原实现把"查不到"当 error 且另造 `status=unknown` 与任务态混词表, 属分类错误; `_read_output_tail` 读失败不再吞成空串(改抛 OSError, 工具没读到即失败, 错误码 ERR_FILE_READ_FAILED); summary 按 state/outcome 分档(原恒写"成功", 命令失败也报成功); 同批 `run_shell_background`/`_bg_error` 的 `duration_ms` 原硬编码 0 改 `t0` 实测启动耗时(规范 2.2 不设豁免) | 小欧 |
| v5.42 | 2026-11-21 | 后台查询工具改名(北京老陈令: 名称不带下划线), 文件/函数/注册名/schema 类/私有 builder 同步; 同批按 [1] Tool 编写规范整改该工具——补 `t0` 计时(原 4 个出口硬编码 `duration_ms=0`)、llm_data 抽私有 builder 三态复用、`action.params` 只放非空入参; §2.3 标题与函数表同步新名 | 小欧 |
| v5.41 | 2026-11-21 | 厂商响应落点收窄(AGENTS §1.2 DRY/§1.3): 两个生图/生视频工具里各一份的 `_vendor_fields` 合并为 `vendor_spec.py` 的 `build_vendor_fields(kind, result, effective_model)`(同 4 元组出参, 唯一真源免两份拷贝各自漂移); `other_data` 从「厂商 meta 整包」收窄为**只装厂商返回的 token 用量数字**(`{"usage": {...numbers}}`, 无 usage 则 None), 其余有价值标量提到 metrics(`revised_prompt` / `error_code` / `request_id`, 失败态另加 `task_id`), 过程量(created/completed_at/progress/status/input_*)不再落库; §3.13 同步改写落点口径与函数表 | 小欧 |

| v5.40 | 2026-11-21 | 未交付语义校正(AGENTS §1.3): b64 落盘失败与厂商无产物不再报 warning 而报 error(新增 `ERR_GENERATE_PERSIST_FAILED`, 无产物沿用 `ERR_GENERATE_REJECTED`), warning 只留未定(队列/网络/超时); `_save_b64_attachment` 解码失败不重试、写盘登记失败线性退避重试 3 次; §3.13 补 `_save_b64_attachment` 与失败语义, `_vendor_fields` 返回值改 4 元组(第 4 项直回厂商回显 model) | 小欧 |
| v5.39 | 2026-11-21 | 生成工具规格口径定稿(AGENTS §1.3): 新增 `services/generation/vendor_spec.py` 作标准规格键映射唯一真源(`build_vendor_spec`: 图像 size/format、视频 seconds/size/quality, 别名表命中即显示未命中不显示; `vendor_duration_ms`: 时间戳别名 + 毫秒级时间戳不重复乘 1000); 工具侧 `_vendor_fields` 改调之并在 result 漏传时自算用时; 成功 summary 去掉产物段(URL/路径已在 data, 公网与本地形态话术一致), 用时标签统一「用时 N 秒」; §3.13 同步登记, §10.4 两条出口函数补 meta 出参 | 小欧 |
| v5.38 | 2026-11-21 | 厂商响应字段落点补登(AGENTS §1.3): 新增 §3.13 `invoke_generate`(生成回调唯一入口, 出参补 meta/vendor_duration_ms) / `_vendor_duration_ms`(厂商侧耗时, 与工具墙钟互补) / `_vendor_fields`(生图·生视频各一份, 厂商 meta → metrics + summary 规格尾段 + other_data); §10.4 补 `_prune_meta`/`_put_meta`(厂商响应剔产物本体与空壳后落 out["meta"], 六处出口统一) 并更新两条出口函数说明 | 小欧 |

| v5.37 | 2026-11-18 | [46/46b] 三堂会审整改补登(§1.3): 新增 §3.12 `_tool_path_relative`(工具路径归一口径唯一真源, 与前端 toRelativePath 同口径) / `derive_tool_paths_from_steps`(派生单一真源, 收尾落库与存量回填共用) / `_active_session_ids`(在跑会话=内存∪DB 在跑行) / `cleanup_sessions`(空壳会话判据去 is_valid 死分支, 预览不下发 ids, deleted 按 rowcount); §3.2 补 `get_task_detail`(内部 `*_json` 快照列解析为契约字段) | 小欧 |
| v5.36 | 2026-11-14 | 后台命令续跑补登(AGENTS §1.3): storage.py `delete_user_message`(未投递消息补偿删除唯一出口, 续跑失败/注入未命中/系统通知终态窗口共用); 同批登记本轮根因修正: `_create_and_launch_task` 落库字段单一真源归 db_ops 闭包(删 creation_source 重复入参, 消双真源漂移)、`resume_session_with_notice` 竞态注入补 bind + 失败补偿删消息、`agent_runner.run_agent_in_background` 首行 `set_agent_task` 自登记(编排层不再 create_task 后 await)、`bg_shell_notifier` 注入失败按"仍活跃/已终态"分流 | 商量 |
| v5.35 | 2026-11-13 | **§4.2.1 新增错位参数展开**(商量): `expand_misplaced_params` 展开 LLM 幻觉的错位参数——嵌套 dict（`{'new_string': {'old_string':..., '$text':...}}`）和 XML 标签串（`'val</newString><old_string>...</old_string><path>...</path>'`）→ 顶层平铺；`normalize_params` 开头调用（键名映射之前）；通用设计从 `PARAM_ALIASES` 推导参数名集合，其他 tool 有条目即自动获得能力；`PARAM_ALIASES["edit"]` 增 `$text→new_string`（LLM 幻觉键）；日志实证 59 次 edit 中 17 次失败（29% 轮次浪费），展开后可直接执行省一轮重试。**三堂会审判据收紧**（反例实证 3 类退化）：①承载错位的字段名须是已知参数名（否则 `write_xlsx.data` 等合法 dict 参数被误展开、数据损坏）；②XML 串须提取 ≥2 参数且含自身规范名（否则编辑含 `"</path>"`/`"</old_string>"` 的代码时 `new_string` 被吞、可成功的编辑变失败）；③`_EXTRA_KNOWN_KEYS` 补 `edit.replaceAll`（不在别名表，丢则静默只替换首处）。验证：反例 14 项 + 正例 23 项 + replaceAll 4 项，现有单测 141+51 项全绿 | 商量 |
| v5.34 | 2026-11-13 | **§1.22 新登记通配模式花括号展开**(商量): 新建 `app/utils/glob_pattern.py` 的 `expand_braces`——fnmatch 不认 `{a,b}`(shell 展开特性), LLM 写 `"*.{py,ts,tsx}"` 过滤多扩展名必然 0 命中且工具层无报错(表现为"明明有文件却搜不到"); 本模块只做展开不做匹配(保留各调用点原有大小写语义), 支持嵌套/无逗号字面量/未配对花括号不报错/展开上限 64 防组合爆炸; 消费点两处共用同一单源: grep 工具 `glob` 参数(`grep_file_content.py`)、find 工具 `pattern` 参数(`search_files.py`); 同步 schema 描述(LLM 可见)与 grep 示例, 补登记于 FUNCTIONS.md §1.22 | 商量 |
| v5.33 | 2026-11-13 | **§2.3 新登记后台命令执行**(商量): `run_shell_background`/`bat_sidecar_path`/`kill_background_by_task`/`kill_all_background`/`cleanup_orphan_artifacts`/`get_bg_info`/`bg_task_query` 入册; 实现要点记 5 条(专用等待池隔离 tool-sync 防无超时后台霸占工具线程池致全站饿死、终态语义统一 outcome 字段、输出超 `shell_bg_max_output_mb` 强杀防磁盘写满、产物先删后 pop 且失败重试有上限、Future 取消兜底杀进程还槽防孤儿与信号量泄漏); 同批三堂会审 10 轮增量: 启动中途异常补杀已启动进程、启动期清理上一世残留产物、启动失败不留空 .log、timed_out 改 outcome、补后台启停 info 日志、并发上限 notice 补"需重启生效"、输出上限默认 512MB(并发 5 条峰值 2.5GB, 原 2048MB 峰值 10GB 与防写满初衷相悖) | 商量 |
| v5.33 | 2026-11-20 | **§1.10 新登记 `get_tool_dir`**(三堂会审补漏): tool 落盘目录唯一分配口(会话默认目录优先, 兜底项目根, kind 限 attachments/output/temp), 收口 download_file/generate_chart/shell_background/screen_capture/registry_read/execute_shell_command 六处 tool 的落点; 关联修复 bg_task_query 读基准由 get_output_dir 改走同函数(消除与 shell_background 写入侧读写错位) | 小欧 |
| v5.32 | 2026-11-10 | **§4.2.1 禁用名单配置化**(小欧): `UNAVAILABLE_OFFICIAL_TOOLS` 五元组降为内置回落默认, 新增 `get_disabled_official_tools`/`is_disabled_tool` 读 config `tuning.agent.disabled_tools`(形状兼容 str/list——设置页 textarea 落盘为 YAML list; **键存在即配置为真值: 清空=不禁用任何工具不兜底(用户拍板), 仅缺键/形状异常回落内置**; get_config 热生效, 同 shell_readonly.get_readonly_prefixes 先例); 两消费点(handle_action 拒绝定性 / observation_builder 全组反馈动态点数)改经判定函数; settings_registry 登记 tuning.agent.disabled_tools(textarea, 默认展示内置五件套, notice 写明"只影响未注册工具措辞不拦已注册工具/清空=不禁用任何工具"), config.yaml.example 与 config/config.yaml 三同步, 前端零改动(tuning.agent.→「Agent 循环参数」节已有) | 小欧 |
| v5.31 | 2026-11-10 | **[25]会审核实后修复4项**(小欧): ①base_service 摘除契约通用化——单键if改遍历 merged_params 循环摘除(`is None or is False` 判别, 规避 `0==False` 误摘数值0), 任一默认键显式 null/false 均可摘(reasoning_effort: null 原样出网缺口闭合, 契约声明自此与实现一致); ②attachment_service.read_inject_text 抽取失败兜底——try/except 降级错误说明文本(S3 改抛异常后预览路径漏改, 富文档/空工作簿异常直穿 HTTP 500), 纯读契约不变不回填抽取态, 与 resolver 失败折算同口径; ③extract.py ffprobe 补 CREATE_NO_WINDOW(无控制台部署闪黑窗, 先例 send_notification); ④glob→find 勘误——语义映射正确维持收编, 撤"参数逐字兼容"表述: path 官方面可选本系统必填, 只传 pattern 走 schema 校验反馈一轮补路径(FindInput 实测 Field required) | 小欧 |
| v5.30 | 2026-11-10 | **§4.2.1 别名执行断裂修复**(小欧): 10-17 认领重构后归一名只存旁路键 `_normal_name`, 执行链(tool_runner→tool_executor→tool_retry_engine)按裸名查 `self._tools`——凡 LLM 调别名(writefile/write_text/websearch 等)过认领却在执行层 `工具 'X' 未找到`(tool_retry_engine:375), 别名机制执行面全断(实测真 beam-free 调 websearch 连环未找到, 12 步熔断); 修法: `_claim` 认领通过(registered)即归一名原地写回 `call['tool_name']`, 未注册不写回保持原样——单点修复(认领=归一唯一真源), 前端事件/DB 落库随之显真名; 实测 beam-free `websearch`→`searchweb` 真执行×4, 2 轮/33s completed | 小欧 |
| v5.29 | 2026-11-10 | **§4.2.1 官方5件套禁用反馈**(小欧): 新增 `tools_alias_mapper.UNAVAILABLE_OFFICIAL_TOOLS`(question/skill/subagent/patch/execute, 13件套=3收编+5天然命中+5禁用的补集知识); handle_action 认领拒绝定性分性——名单命中 reason="工具 X 禁止使用"(不说"未注册", 前端 rejected 事件与 LLM 反馈同源共用), 其余维持"未注册"; observation_builder `_add_denial_feedback` 命中名单时点明全组 5 个均禁用勿再尝试, 防弱模型被拒后逐个试错烧轮次 | 小欧 |
| v5.28 | 2026-11-10 | **§4.2.1 官方13件套收编 + 被拒≠进展语义修正**(小欧): ①别名表收编网关强塞的官方工具名 `websearch→searchweb`/`glob→find`/`webfetch→fetchpage`(+`PARAM_ALIASES.fetchpage.format→extract_format`), 参数逐字兼容, 假动作→真执行(实证 beam-free 连调未注册 websearch×13 全被拒致 19 轮/21万 token 死循环); ②handle_action 全拒/空名 action 轮计入无进展连击(超限终止), 真实执行才归零——原假动作经 note_progress 每轮清哨兵使 REASONING_ONLY_MAX_ROUNDS 永不可达; ③observation_builder 拒绝观察前缀去重("工具 X"不再双拼); ④根因: html2text 环境缺装致 network 分类注册三连败(searchweb 静默缺席, 依赖预装 scanner 同崩自掩盖), 装包即愈, 归 FUNDAMENTAL 首批注入由 TOOL_CATEGORY_OVERRIDE 自动达成 | 小欧 |
| v5.27 | 2026-11-10 | **§3.4 `parse_model_params` 摘除契约**(小欧): beam-free 经网关上游严格校验, 拒收后端默认注入的 `chat_template_kwargs`(HTTP 400 unsupported_parameter); 修法不走代码硬编码——base_service 合并层补"显式 null/false = 摘除该键"契约(RFC 7396 merge-patch 同语义), config.yaml opencli 块 `model_params.beam-free.chat_template_kwargs: null` 一行摘除; 未来同类"严格上游拒收默认参数" = 一行配置 | 小欧 |
| v5.26 | 2026-11-10 | **新增 §3.9 附件服务 / §3.10 素材包 / §3.11 视觉通道**: 按 [10] 收口登记 `save_bytes`/`rel_to_root`/`ensure_session_attachment_dir`/`classify`/`build_inject_text`/`collect_artifact`/`is_local_request`/`import_local`/`mark_extract_result`；`list_packs`/`create_pack`/`update_pack`/`delete_pack`；`supports_image_input`/`accepts_inline_image`/`accepts_remote_url`/`split_vision_refs`/`image_slot`/`expand_image_slots`/`inline_limit_bytes`/`url_reject_reason`/`build_url_part`/`build_media_part` | 小欧 |
| v5.25 | 2026-11-09 | **订正 §10.4 与代码对齐**: `VIDEO_MODE_I2V` 枚举值册写 `image` 误，代码真源恒为 `reference`；`VIDEO_POLL_TIMEOUT` 册写 500s 误，代码为 600s，并补记长请求部署约束（总窗≈23min，反向代理 read_timeout 须同级放行） | 小欧 |
| v5.24 | 2026-11-09 | **新增 §10.4 生成端点单点**: `generation_client.generate_image` 入册（生图唯一 HTTP 出口，t2i/i2i 同端点同函数；探测腿与 Phase B 业务共用，禁直连 httpx）；同册登记 `REJECT_STATUS`（输入腿 `_probe_once` 改引用，拒绝状态集单源）/`IMAGE_PATH`/`VIDEO_PATH`/`PROBE_PROMPT`/`PROBE_I2I_PROMPT` | 小欧 |

| v5.23 | 2026-11-08 23:45:00 | **§1.13 补登记 `log_and_print`**（小欧, 用户提示后补漏）: `logger/__init__.py` 公共函数（经 `__all__` 导出）——日志文件+控制台双通道单点输出, 收口"logger.info(msg)+print(msg)"为单点; 文件通道按"该行声明档位"落盘(>=阈值), 控制台通道=console_put 唯一一条, **上屏判定=精确匹配(==) logging.level**(非>=阈值); level 是"该行属于哪一档"的声明(默认 DEBUG), 业务/异常/取消/任务起止/冷却等观测行须显式传 level="WARNING" 才在 WARNING 档上屏; 同批在函数 docstring 写「level 上屏机制速查」+「公共函数说明」块。**同批三堂会审修复3处**: ①`error_classifier._subcategory_for_token` message 源统一(补 `error.response.text` 优先, 与 resource_exhausted 同源, 防测试桩/非 SDK str(error) 不含响应体); ②`model_cooldown.mark/clear` 删并存 `logger.info`(只用 log_and_print, 防 logger 与 _file_logger 共享文件 handler 致同一行写文件两次)+删死导入 logger; ③`llm_call` 冷却成功清零改无条件调用(clear 内部有守卫, 防"冷却已过期但条目残留"旧 hits 跳档) — 小欧-2026-11-08 |
| v5.22 | 2026-11-04 12:52:53 | **§新 4.2.1 工具名/参数别名登记**（补漏项）: `tools_alias_mapper.normalize_params`/`PARAM_ALIASES`/`add_param_alias` 首次入册；`PARAM_ALIASES["edit"]` 增 `model→mode` 键名别名（日志实证 session 12b317fe 12:47:25 一次 6 条 edit 全废，`model:"once"` 即 mode 枚举，语义唯一指向；`normalize_params` 在 schema 校验前执行，已验证救活该调用与双传边界安全） | 小欧 |
| v5.21 | 2026-11-04 12:19:56 | **新增 §1.18~§1.21（shell 卡死根治的四个公用层）**: ①`proc_io.py`（`drain_until_exit`/`drain_after_exit`/`run`/`TRUNCATED_NOTE`）零线程读管道取代 `communicate`；②`proc_utils.py`（`kill_process_tree`/`kill_pid_descendants`）零建进程树杀，ppid 映射 BFS 支持根已退出；③`workers.py`（`WorkerPool`/`ThreadLeasePool`）启动期建满、运行期零 `Thread.start`；④`spawn_gate.py`（`install_spawn_gate`/`mark_runtime_started`/`snapshot`/`SpawnGateBusy`）可回收租约 + 看门狗 | 小欧 |

| v5.20 | 2026-11-01 14:40:00 | **键名统一**(北京老陈令: 一个概念一个名字, 不排期一次改净): ①1.x `parse_model_params` 返回值由 `context_limit` 更名 `context_length`, 取值顺序补 `model_meta.context_length` 层(model_params 用户值 > 厂商声明 > 全局默认 > 常量兜底), 常量 `DEFAULT_CONTEXT_LIMIT` → `DEFAULT_CONTEXT_LENGTH`；②10.3 `add_model`/`update_model` 形参与请求体 `default_params` → `model_params`, `_models_of` 下发键同改并补下发 `context_length`(模型库保存的窗口此前无读取面)；③10.3 `update_provider_config` 删 `base_url`/`retry_times` 别名, 只认 `api_base`/`max_retries`；④全局设置键 `llm.context_limit_default` → `llm.context_length_default` | 小欧 |
| v5.17 | 2026-10-30 23:20:00 | **§3.6 `[54]` 三堂会审整改**(小欧): ①`_ws_apply` 不变量兜底——旧默认行被编辑/删除时默认标志继承给新列表首条(维持"默认工作区始终存在"系统不变量, 防 PATCH 后零默认行→下次建任务新建时间戳目录); ②`_backfill_ws_default` 存量库一次性回填——无 is_default=1 行的会话把最后一条置 1(防 342 个老会话下次建任务各建一个垃圾目录); ③`_verify_ws_columns` 启动期 fail-loud 复核三标注列(仿 `_verify_acc_columns` 先例, 防 `_ensure_column` 隐性失败致运行期 SELECT 隐性 OperationalError); ④新增常量 `MAX_WS_INJECT_CHARS=4096`——prompt 注入块总字符上限(防 64 目录×500 字符≈30KB 撑爆, 超限只保留前若干行+省略提示) | 小欧 |
| v5.19 | 2026-10-31 15:52:00 | **§3.5 / §1.8 公用函数收口**(小欧, 北京老陈令): ①§3.5 登记 `compress_summary_threshold`(窗口×限制系数)/`trim_budget_base`(窗口-输出缓冲-tools预留)/`trim_conv_threshold`(基准×调节系数)/`trim_queue_budget`(基准×调节系数²), 四者均落 `services/agent/agent_utils.py`, 消费方 `start_step` 两处 / `message_builder._trim_signal`+`trim_history` / `refs.limits.budget_base_of` 全部改调, 生产侧零手写算式; `estimate_tokens` 宿主路径由 `token_estimate.py` 更正为 `agent_utils.py`; 同批删死属性 `MessageBuilder._tools_token_reserve`(该口径由 `trim_budget_base` 单点持有)。②§1.8 新登记 `to_dict_or`/`safe_sub_dict`(嵌套取值防御公用化), `observation_formatter._safe_llm_sub` 与 `toolhelper.tool_utils.save_text_to_file` 改调同一真源, 消除 `.get(k,{}).get(...)` 在值为 None/str 时的 AttributeError | 小欧 |
| v5.18 | 2026-10-31 00:42:00 | **§3.6 `[54]` 三堂会审整改(修正)**(小欧): ①撤 `_ws_apply` "首条顶上"兜底(B定案A): 默认标志只按 path 继承, 默认行被删/改名时不继承, 交 reconcile 按规则2重建; ②`_backfill_ws_default` 改名 `_backfill_ws_default_legacy`, 改造为"存量库一次性识别老默认目录并置 is_default=1"(正则匹配路径中内嵌会话ID前4位, 门控: 仅 is_default 列本次新加才跑, 防复活已删默认行破坏规则2); ③`_append_ws_suffix` 注入块文案定稿: 删属性/memo/默认标注, 目录行纯路径, 首行"本次任务新增会话工作目录", 尾行统一"会话工作目录" | 小欧 |
| v5.16 | 2026-10-30 21:12:41 | **§3.8 `report_refs` 口径修正：`paths=` 不截断**(小欧, 北京老陈令): 删 `_paths_text` 的 60 字符右截断与常量 `REF_LOG_PATH_MAX_CHARS` —— 右截断会连 `:start-end` 与文件名一起切掉, 同一文件的"整份"与"行片段"在汇总行变成完全相同的字符串, 定位信息丢失; 现给完整路径, 行长度只由 5 条上限 + "另N条"计数控制 | 小欧 |
| v5.15 | 2026-10-30 20:21:41 | **§3.5 新登记 `estimate_tokens` + 新增 §3.8 引用处置观测**(小欧): ①`services/agent/token_estimate.py` 成为 chars→token 唯一实现, 收口 `compaction.prune._released_tokens` 与 `refs.budget._tokens_of` 两份同款单行(DRY, 5 处调用点改公共函数); ②§3.8 登记 `summarize_refs`/`refs_counts_text`/`report_refs`/`build_refs_ready_notice`/`create_refs_ready_event`——引用进 loop 前 1 行汇总日志(log_and_print)+≤5 行明细+SSE `notice(kind=refs_ready)` 三通道共用同一份数字, 引用正文永不落日志 | 小欧 |
| v5.14 | 2026-10-26 12:27:19 | **§1.10 新登记 `get_output_dir` + §4.2 新登记 `save_text_to_file`**(小沈): ①`get_output_dir()`(project_root/output) 从 generate_chart._get_output_dir 抽取至 path_utils.py 公用, download/generate_chart 默认输出统一 output/; ②`save_text_to_file` 从 fetch_webpage._save_to_file 抽取至 toolhelper/tool_utils.py, 调 write 工具走完整安全链路; ③DRY: download_file._stream_download 合并至 HTTPClient.download(SDK 增强版) | 小沈 |
| v5.13 | 2026-10-20 16:03:19 | **§3.5→§3.7 登记迁移**(小欧, 三堂会审账实不符修正): `call_llm_text_task` 函数体宿主按北京老陈裁定自 `compaction/summary.py` 原样迁至 `services/agent/llm_call.py`(全系统"发起LLM调用"唯一入口层, SRP 归位; summary 改薄引用, 逻辑零变化), 清单条目新立 **§3.7 LLM 调用层** 承接(§3.5 压缩清单条目移除); v5.12 条目描述的 §3.5 位置按本条目作废以 §3.7 为准 | 小欧 |
| v5.12 | 2026-10-20 15:45:50 | **§3.5 新登记 `call_llm_text_task`**(北京老陈令, 小欧): 压缩摘要私有 `_extract_response_content` 纯改名升格公用(逻辑零变化), fetchpage prompt 提取复用——工具层守护禁 tools→app.services, 故 tools/context 新增 `_current_text_task` ContextVar, 由 `tool_executor.execute_tool` 注入闭包, `fetch_webpage._extract_by_prompt` 经 `get_current_text_task` 消费(A1 hooks 同款管道); 同批修复 #1 searchweb 域名过滤(见 search_web.py 编辑历史) | 小欧 |
| v5.11 | 2026-10-19 21:02:35 | **路径格式化收口**(小欧): §8.9 新登记 `format_path`(全系统唯一真源: 名单构建/查询判定/安全入口三处共用) 与 `classify_path`; `normalize_path` 删除(同口径重复实现, DRY); 安全入口 `check_before_execute` 在 directory_lists_scope 内对非 shell 工具的 path/dest 值就地格式化(键名不变, 只格式化绝对值, 相对值交各工具 resolve_path_param); 术语由"归一化"改"格式化" | 小欧 |
| v5.10 | 2026-10-19 19:41:15 | **路径检查回归修复 + 死代码清理**(小欧): §8.3 `check_preconditions` 返回契约归一为 `Optional[str]`(原三元组第三元素恒为旧 category `"system"`, 目录数组化后无对应枚举); §8.4 `check_delete_permission` 链条订正(`guard`→`check_delete_risk`, `validate_delete` 死代码删除); §8.5 `check_delete_risk` 描述订正(非法输入 fail-closed + `path_dir_lists` 名单/矩阵)。修复写/删线 `..`穿越与空路径被降级为"确认"(fail-open)及 `security_docs` 设置页 500 | 小欧 |
| v5.9 | 2026-10-16 23:57:15 | **tool去检查化(北京老陈裁定: 系统层检查的事tool层不重复, tool只执行+业务警告)**: §1.10 补登记 `path_has_reserved_char`/`path_has_reserved_name`/`path_has_extra_drive`/`validate_str_param`(自 file_path_checker 迁入 utils); file_path_checker 终点为三纯警告函数(`for_write/delete/overwrite`); 合法性规则(`OpCategory`/`validate_path_layers12`)迁 safety `path_1st_legality_check`(SA1 唯一检查点) | 小欧 |
| v5.8 | 2026-10-15 | **路径订正 + TTL 登记**(小欧, 文档[33] 5.23 / P5步21-22): ①§4.4 与§八 标题/小节路径按终态订正 —— `app/tools/trust_db.py`+`app/tools/trust.py` → `app/safety/trust_db.py`+`app/safety/trust.py`; 第八章标题去掉已删的 `app/tools/security/`; §8.1/§8.3 标注位置由 `app/tools/security/` 改 `app/safety/`(该包 5.15 已整包删除) ②§4.4 补登记 `trust_scope_path`/`insert_session_trust`/`check_session_trust`/`cleanup_expired_trust`/`get_session_id_by_task` 五个原漏登函数, 并加**会话信任 TTL** 说明(写 expires_at / 查未过期 / 周期回收, NULL=不过期兼容存量, 重复信任不续期)。注: 本文件未记录 `SafetyResult` 的模块路径(仅作形参名出现), 故设计 5.23「SafetyResult 改 app/tools/tool_types.py」一节无对应条目可改 | 小欧 |
| v5.7 | 2026-10-14 10:47:03 | **linked 增量摘要**(小欧): §3.2 登记 `get_chain_summary_anchor`(取链内最近非空摘要锚点) + `save_chain_cover_summary`(摘要写覆盖上界任务行, 单一出口); 模块内私有装配辅助(`_build_history_context`/`_strip_history_msgs`/`_assemble_anchor_delta`, 单消费者)按惯例不入清单 | 小欧 |
| v5.6 | 2026-10-11 07:30:12 | **中央别名表收敛厂商键名漂移**(小欧): `_KEY_ALIASES` + `_canon_item` 入口归一（name/display_name/title、pricing/pricings、context_length/context_window、max_output_length/max_output_tokens、supported_parameters/supported_sampling_parameters），`_first_alias` 退役删除（唯一调用点改直读）；longcat 两变体首批入表；zenmux 映射（_flatten_pricings/_merge_capabilities/publish_time）保持。回归 94 passed + 真实 zenmux 201 条/DTO 零失败 + 老厂商口径零变化 | 小欧 |
| v5.5 | 2026-10-10 12:50 | **10轮会审21bug修复(小欧)**: §3.6 函数清单同步新契约 —— 新增 `reconcile_session_workspaces`(进入会话唯一真源)/`_build_default_workspace_dir`(下沉)/`_drop_nested`(context 快照去嵌套); 删 `load_effective_workspaces` 死函数; `MAX_PATH_CHARS` 240→200 | 小欧 |
| v5.4 | 2026-10-10 12:40 | **会话使用目录概念订正(小欧)**: 三、Agent层 §3.6 全面重写 —— "会话授权目录"改称**会话使用目录**(授权目录归全局 config 管, 不在本模块); 删 `resolve_ws_initialized()` 与 `is_default` 分档(表里无"授权目录"可区分); 补 `_ws_apply` 登记; 落点说明加"只改库行、绝不删磁盘目录"硬约束 | 小欧 |
| v5.3 | 2026-10-10 10:49:50 | **登记会话 Workspace 落地(10 轮会审后, 小欧)**: 三、Agent层 新增 §3.6 `workspace_service.py` 共 10 个函数(`classify_workspace_rows` 过滤唯一真源 / `_ws_deny_reason` 授权判据 / `_is_broad_root` 宽根判据 / `_normalize_ws_path` 归一化唯一源 等)。**判据全部复用全局真源**(`_is_forbidden_path` 串联 `validate_path`),不自造黑名单 —— 会审实证此前只用了较弱判据,导致 `C:\Program Files`/`ProgramData` 可被授权 | 小欧 |
| v5.2 | 2026-10-10 10:32:51 | **猎杀 10 bug 全修**(本地探针门级 verdict 逐条实证, 小欧): 1.14 四函数口径同步更新 — ①`normalize_for_intent` 增 `[char]N` 解码 + `()[]{}` 噪音剥离(顺序解码→剥噪音→折叠→去引号; 逗号/分号不动)；②`has_uncontainable_intent` 增 `.Terminate()`/`.Kill()` 方法调用(只认调用点, 不认裸词)、`Invoke-CimMethod`、`-EncodedCommand`/`-enc`(内容不可见, 转 HITL 为残留风险)；③`extract_kill_target_pids` 增 `taskkill /FI "PID eq N"`；④`is_process_kill_protected` 增引号名(同步扫归一文)、`/FI IMAGENAME`、WMI `where`/`Name=`、pkill 实参(含 `-f` 模式串) + **无目标兜底**(有杀意无目标直接 blocked；停服务动词、`/?`/`--help`/`-WhatIf`、wmic 裸查询、引号内纯提及不在此列)。回归 303 passed 零退化 | 小欧 |
| v5.1 | 2026-10-10 09:55:09 | **位置与命名更正**(北京老陈指出"代码名称确实要名副其实", 小欧): ①**落点** `app/utils/` → `app/tools/fundamental/shell_static_guard.py` — 原落 utils 的理由"架构边界要求 tools 禁 import safety"经 `tests/test_architecture_boundaries.py` 实证**不成立**(该守卫只禁 `"tools": {"app.services","app.safety"}`, `safety→tools` 合法, 先例= tool_safety_checker 一直 import execute_shell_command_safety), 无需中转 utils; shell 代码归 shell 代码同目录, 不散落。②**更名** `shell_readonly.py` → `shell_static_guard.py`(名副其实: 对 shell 命令做静态守卫判定, 原名仅覆盖约 1/3 内容)。③**并回一处** 曾短暂拆为 shell_readonly/shell_danger/shell_normalize 三文件, 复核判定属**过度拆分** — normalize_for_intent 只服务杀进程判定、非独立可复用能力, 单独成文件违反 YAGNI, 且制造 shell_danger→shell_normalize 跨文件依赖。④注册表 1.15/1.17 并入 **1.14 shell 命令静态守卫**(条目号保留作指引, 不重排后续编号)。生产调用点 4 处、测试 4 处、守卫 CHECKS 已同步。按 AGENTS.md 1.4 逐行合并未改业务逻辑 | 小欧 |
| v5.0 | 2026-10-10 09:46:42 | SRP 拆分同步(AGENTS.md §1.4「能复制就复制，不重写」, 小欧): `app/utils/shell_readonly.py` 原同时承载**只读白名单 / 杀进程防护 / 命令规范化**三类互不相干关注点，文件名与职责不符(仅约 1/3 内容与 readonly 有关)，故拆分为三文件并同步注册表 — ①**1.15 落点变更**: `shell_readonly.py` → `shell_danger.py`(含 `UNCONTAINABLE_VERBS`/`_UNCONTAINABLE_RE`/`_PID_TARGET_RES`/`_KILL_NAME_RES` 词表与 5 个函数)，业务逻辑逐行照搬未改；②**新增 1.17 shell 命令规范化**(`shell_normalize.py`: `normalize_for_intent`，审计 P1-1 产物，被 1.15 依赖)；③**1.14 不变**(`is_readonly_whitelisted`/`READONLY_PREFIXES`/`FAST_CHANNEL_FORBIDDEN` 留在 `shell_readonly.py`，既有调用方落点不变)。同步更新生产调用点 2 处(tool_safety_checker/executor)、测试导入 3 处、`test_functions_md_consistency.py` 注册表 4 条。回归 262 passed 零退化 | 小欧 |
| v4.9 | 2026-10-08 10:26:28 | 补登记漏项(AGENTS.md §1.3 违反修复, 小欧): ①**1.15 shell 杀进程/停服务防护**(shell_readonly.py: `has_uncontainable_intent`/`extract_kill_target_pids`/`is_process_kill_protected`) — 事故驱动, E2E P9-03 实录 agent 发 `Get-Process python \| Stop-Process -Force`、沙箱预检在宿主真跑一遍即杀死后端自身; 收录标准= 现有 SHELL_DANGEROUS_PATTERNS 只到 MEDIUM(弹窗后仍进预检)拦不住者, HIGH 级不重复收录(DRY); ②**1.16 异步流收尾**(astream.py: `aclose_stream`) — 2026-10-07 随 llm_call/base_service 流关闭修复同批, 当时漏登记; ③**3.5 上下文压缩**(compaction/: `prune_tool_output_keeping_tail` 摘要降本策略已接入 start_step + `_fc_atomic_units` FC 原子单元修 provider 400 + `_msg_cost` 统一 token 口径), 真实 205 条 feed 135362→86472 tok; ④**8.4 受保护进程集合**(`_protected_pids`) — 此前 protected_pids 全项目无第二处传值致保护盾恒不生效。已知不完美如实登记: getppid() 覆盖不到 --reload worker 子进程(待办) | 小欧 |
| v4.8 | 2026-10-06 20:15:00 | 10.1 新登记 `load_security_docs`（读 `app/datafile/*.md` 三段说明 + 5 个占位符插值 + 缺文件降级）；同批 `FORBIDDEN_PATHS_WINDOWS_*` 改存与盘符无关相对段并抽出 `FALLBACK_SYSTEM_DRIVE`，去掉 `.replace("C:", ...)` 字符串替换 | 小欧 |
| v4.7 | 2026-10-05 23:05:00 | ①**补登记漏项**(AGENTS.md §1.3 违反修复): 五章新增适配层 3 条 `get_provider_adapter`/`ProviderAdapter`(7 钩子与边界"schema 类绝不 provider 化")/`OpencodeZenAdapter`, 适配层 2026-09-23 落地至今零登记; ②10.3 `_parse_remote_models_body`/`fetch_remote_models` 描述订正漂移(补 probe_key 参数、status_code/category 字段, 前者 2026-09-26 起即缺) + 新登记 `_first_alias`/`_str_list`; ③记录 2026-10-05 模型库增强: 厂商字段别名归一(SenseNova 实抓 9 模型 16 字段, 此前静默丢弃 11 个)+ 4 字段下发 + key 空白时不发 Authorization。**本次未动解析层既有 10 字段口径**(裸数组兼容/id 回退 model/字母序排序/opencodeZen 的 supported_parameters 全部逐字回归验证通过) | 小欧 |
| v4.6 | 2026-10-01 | [1] 刷新显示其他任务结果 修复(全链根因+契约)。**A组 运行期逐步落库**: agent_runner 末尾扫描 event_log 机制退役, step 落库前移到 StreamBuffer.persist_sink(buffer.publish 唯一收口, 覆盖 _emit_publish/handle_action 直连/_events 批量三条发布路径), 单消费者 FIFO 队列零背压, finally flush; step_index 改独立计数器(itertools.count, 解耦内存列表); append_execution_step 增 ON CONFLICT DO NOTHING 幂等 + task_id fail-loud; token_usage 明细改实时。**E组**: MessageResponse 增 task_id(E4) + load_execution_steps 三调用点补传 pair_task_id(E3, 堵跨任务混读); chat_user_message 正文回填前移至 final 帧(E13); total_steps 剔除集统一复用 agent_telemetry.M_SKIP(E1/E2, 含补齐 chunk/thought-start/error/rejected 使两统计源恒等); 新增 _strip_thought_content 供两读入口共用(E11); get_task_tool_stats 改 json_each 支持并行多工具(E7); _warn_zero_row 增 level 参数, update_task 0 行升级 error(E9)。**YAGNI 清理**: save_execution_steps/其端点/sse_events 死函数/前端 saveExecutionSteps/ExecutionStepsUpdate/derive_status_from_steps 整删(E8) | 小欧 |
| v4.5 | 2026-09-29 20:49:50 | 3.3 数据库SDK(app/db/database.py) atxn 签名增关键字参数 retry_locked(默认0=既有 29 个调用点行为逐字不变, 禁止backward): 补 body 执行期 "database is locked" 有限重试(退避 0.5/1/2s 与 get_conn 同节奏, sleep 置 async 层不占 to_thread 子线程), 仅捕 sqlite3.OperationalError 且串含 "locked", 非锁错误/耗尽一律原样抛出; 根治 get_conn 只覆盖连接期+提交期、业务事务体撞写锁直抛的缺口(2026-09-29 19:49 PAR-05 实锤); 已在 5 处实证高危写路径启用 retry_locked=3(编排⑨ _setup_task_db + agent_runner 的 _persist/异常终态/守卫兜底终态/终态 UPDATE), 其余 24 处维持默认 0(YAGNI); 另 storage 新增模块私有 _warn_zero_row 作 UPDATE 影响0行告警统一出口(非公用函数不单列条目), update_task 补 0 行告警 | 小欧 |
| v4.4 | 2026-09-28 21:29:00 | 3.2 新增 bind_message_to_task（[76] 活跃任务注入 6.5① 执行期归属，零 DDL 复用 chat_user_message.task_id 列，WHERE task_id IS NULL 防覆盖，返回 bool 供调用方判别两成因）；同步 fetch_session_user_message_pairs 描述（精确归属 COALESCE 双子查询取 MAX(id) 取代会话级模糊兜底，增返回 pair_task_id）——补 [76] 首轮遗漏的公用函数登记(AGENTS.md §1.3) | 小欧 |
| v4.3 | 2026-09-24 23:20:00 | 10.3 新增 [68] 模型库 5 函数：_require_provider_for_fetch/_http_get_remote_models/_parse_remote_models_body/fetch_remote_models/replace_provider_models（设置页模型库 Tab 远程拉取+替换写入，HTTPException 防 500，孤儿清理 None 叶） | 小欧 |
| v4.2 | 2026-09-24 21:16:00 | 10.3 update_model 描述补 remove_params 键级删除通道（②设置页参数行 × 删除按钮，先删 model_params/range/param_options 键再 merge default_params；空 dp=整块清空与既有 P8 叠加） | 小欧 |
| v4.1 | 2026-09-24 19:34:00 | 9.1 新增常量 READ_TOOLS（北京老陈指示归一helper）: 读类工具名唯一源{"read","read","readmedia"}; ling-3.0实调read而非read致P9-04 has_read误Fail; case侧禁再散落本地read_tools字面量, 供SSE断言与verify_db_tool_usage共用(DRY) | 小欧 |
| v4.0 | 2026-09-21 07:45:00 | 新增 十、模型/配置域 章节（v4.19 9.3.8）: 登记 settings_service.get_all_groups/get_group/get_schema/get_setting/update_settings、config_helpers.merge_region_patch/mask_secret_value、model_service.get_models/get_providers/add_model/update_model/delete_model/add_provider/update_provider_config/delete_provider | 小欧 |
| v3.15 | 2026-09-16 07:04:06 | 新增 4.4 信任机制辅助(app/tools/trust_db.py+trust.py): norm_trust_path 函数化公开(文件域 resolve / 非文件信任域 strip, insert/check/delete 落库·查询·撤销统一单一来源, DRY 消除 storage 层双份逐字副本); extract_trust_path 补登记(hitl_gateway 直调 + resolve_skip 复用) | 小欧 |
| v3.14 | 2026-08-30 14:50:00 | 13.11 空行规约(北京老陈 2026-08-30 批准): 1.7 text_utils 新增 normalize_blank_lines(连续空行折叠为一个空行+段首尾trim, 幂等, 后端落库收口入口, 与前端 normalizeBlankLines 同一张规则表); format_tool_call_markup 末尾压缩收敛复用(行为逐字节等价, DRY); agent_runner._persist 与 storage.load_steps_by_task 的 C2/规约逻辑为模块内私有改动不单列条目 | 小欧 |
| v3.13 | 2026-08-30 08:05:00 | 新增 1.11 控制台镜像(app/logger/console_writer.py): console_put 非阻塞控制台写(全局queue+daemon写线程, 满则丢弃, 事件循环零同步stdout写); log_and_print 与 action_handler/main/config 裸print 收口点统一复用(根治 case09 挂起) | 小欧 |
| v3.12 | 2026-08-25 16:30:00 | 合规重构(北京老陈驱动): ①新增 3.3 Agent层 handlers/sandbox_gate.py(sandbox_precheck/sandbox_resolve, 从 action_handler 嵌套闭包拆出, 去隐式耦合/分层落点); ②1.2 display_utils.py 新增 format_llm_data_text(从 action_handler.build_observation 内嵌闭包拆出的纯展示格式化函数, 全局层复用优先); 两处均逻辑零改动(复制不重写)、登记本清单、action_handler 去内联与死 import | 小欧 |
| v3.11 | 2026-08-24 12:19:40 | 目录前导(北京老陈裁定): file_persist 新增常量 SESSION_DIR_PREFIX="Sion_" / TASK_DIR_PREFIX="Task_"(唯一源, DRY); 物理目录(TaskFileWriter._dir/purge_task/purge_session)与 chat_tasks.files_dir 落库锚(stream_orchestrator 编排⑨)全部经常量同源拼装, 排查定位链不断; 旧目录不迁移不兼容(禁止backward) | 小欧 |
| v3.10 | 2026-08-24 11:53:30 | 后端卡死修复收尾: ①action_handler check_safety_and_confirm 的 session 反查+信任预查(2处)、stream_orchestrator 编排③链根/⑤DB兜底user_msg_id/⑥sessionModel(3处) 同步 db.get_conn(_with_retry) 改经 atxn offload; ②hitl_confirmation resolve_confirmation(同步函数)信任落库旁路块改 daemon 线程投递(fire-and-forget 语义不变); ③agent_runner 新增模块内私有 _persist_final(shield薄壳, 包 finalize/update_task 两处终态写防二次cancel, 非公用函数不单列条目)。全部复用 v3.9 atxn 既有薄壳, 零新抽象 | 小欧 |
| v3.9 | 2026-08-24 10:30:00 | 新增 3.3 数据库SDK(app/db/database.py): atxn/_run_txn 异步事务壳(整段 get_conn 进 to_thread 子线程, 将同步 sqlite3 I/O + 锁重试 time.sleep offload 出事件循环, 根治后端卡死); 同步 3.2 已登记落库函数统一经 atxn 调用边界 offload | 小欧 |
| v3.8 | 2026-08-22 14:10:48 | 3.2 新增 fetch_session_user_message_pairs（北京老陈 2026-08-22 铁律: chat_messages 只写严禁读; 从 chat_user_message LEFT JOIN chat_tasks 重建"用户消息+其配对AI回答"有序列表, 供 get_session_messages/_load_previous_messages/execution_stream 复用, DRY/复用优先; 不含 execution steps）; 更正 load_execution_steps 描述(v2.0 起不再回退 chat_messages) | 小欧 |
| v3.7 | 2026-08-22 10:40:00 | 新增 九、E2E测试层 章节: 登记 e2e_helpers.verify_db_tool_usage（19个case曾复制粘贴旧action_tool取数块, §10.3模型变更即全量碎裂; 收敛单点校验入口, case瘦身为2行调用, 先查后建禁止重造） | 小欧 |
| v3.6 | 2026-08-20 20:17:29 | 补登记 3.2 步骤存储(storage.py) 11.1 token 四层同构累计公用函数 5 个: query_task_accumulation/query_session_accumulation/query_chain_accumulation/update_task_accumulation/update_session_accumulation（供 react_cycle 每轮即时落库、agent_runner S2、token_usage API 复用；先查后建, 禁止重造） | 小欧 |
| v3.5 | 2026-08-14 09:02:09 | 正文清除历史痕迹(小欧, 用户要求): 删除正文全部"迁/更正/误登记/来源/已迁"等历史过程说明、BUG编号(BOM-002/BUG-002/BUG-B/C/D)、设计编号(补A/R1/R2/R3-R6/⑦⑧⑨⑪⑫⑯)、署名时间戳(仅版本历史表保留历史信息)；正文只保留当前真实情况 | 小欧 |
| v3.4 | 2026-08-14 08:53:31 | 三遍全文核查修正(小欧): ①1.1 删除不存在的 get_timestamp_ms(全仓无定义) ②create_step_counter 从 1.1 移至 3.3 Agent 层(实际定义于 agent/steps/base.py:84) ③第八章标题 app/services/safety/→app/safety/(safety 为顶层目录) ④⑤8.1 path_safe_check/8.3 temp_auth 标注实际位置 app/tools/security/(A1 2026-08-12 迁入) ⑥4.1 backup_file 注明已迁 app/utils/file_utils.py(P5b re-export) | 小欧 |
| v2.9 | 2026-08-13 | A5职责拆分同步(小欧): 4.2 补登记 `error_hints.py`(5个错误提示函数自 file_path_checker 迁移: permission/error_hint_for_write/read/sql/data, 供 dataanalysis/document/file/network 复用) | 小欧 |
| v2.8 | 2026-08-11 | 三堂会审复核文档同步(小欧): 8.1 `_is_forbidden_path` 返回值更正为 `Tuple[Optional[str], Optional[str]]`(原误写Tuple[bool, Optional[str]]); 8.3 `clear_temp_auth` 清零点更新为 react_cycle task级 finally(R1, 原action_handler工具批finally已迁移H1) | 小欧 |
| v2.7 | 2026-08-10 | ⑦⑯ 2026-08-10 bug复核修复同步(小欧): `validate_tool_path` 返回扩展三元组+新增 `_resolve_path_param`(BUG-B/C: download/rename 逻辑路径参数解析); `_check_known_risks` auth_path 改 failed_path(BUG-D); action_handler 工具批后 finally clear_temp_auth(BUG-E, 补A落地) | 小欧 |
| v2.6 | 2026-08-10 00:55:00 | ①2026-08-10 项目根目录混乱修复同步(小欧): 七章更新 `_get_project_root_safety`(⑤收敛走config)/`_is_forbidden_path`(⑦代码库禁区)/`validate_tool_path`(⑧⑨补dest+多参数全量校验)/`get_default_allowed_paths`(⑪白名单收紧); 8.2 delete_safety ⑫多授权域(_get_allowed_roots/_is_inside_any); 新增8.3 temp_auth.py临时授权(⑮) ②config.py命名分离(_get_project_root→_get_code_root, get_default_project_root→get_code_root, ①兜底改Path.home, ⑩get_allowed_dirs新增) ③delete_file ⑥删复刻+多授权根保护 | 小欧 |
| v2.5 | 2026-08-06 13:36:57 | 补登记 4.3 基础工具(app/tools/fundamental/) safe_read_file（安全读取文件, utf-8 errors=replace, OSError→""；定义于 shell_engine.py，跨模块复用于 execute_shell_command.py，会话池设计 H5 复用读 stderr 残留） | 小欧 |
| v2.4 | 2026-08-05 12:13:13 | 全面修正登记错误：①删除僵尸条目(1.5工具函数/2.2工具结果 tool_result_utils.py 共7函数、message_utils 无定义的4函数) ②更正模块名(1.2 common.py→display_utils.py、3.1 build_observation_text→observation_formatter.py) ③更正路径(2.1 _response.py→app/tools/tool_response.py、3.2 storage→app/services/chat/storage.py) ④补登记 tool_fc_helper.py(4.1节,原toolhelper/14个helper文件纯逻辑函数2026-06-22迁移合并于此,共35函数)；toolhelper清单(4.2节)更正为当前实际2文件 ⑤修正章节编号(消除两个"三"、1.4表体归位、6.1/6.2子节号) ⑥版本历史顺序重排(倒序) | 小欧 |
| v2.3 | 2026-08-04 13:32:00 | 新增 七、Safety层章节：path_safe_check.py(get_existing_drives/get_system_drive/_get_project_root_safety/_is_forbidden_path动态盘符) + delete_safety.py(_as_bool/check_delete_risk R3-R6) | 小欧 |
| v2.2 | 2026-08-03 00:06:44 | 修正语法护栏落地路径为 app/tools/toolhelper/syntax_validator.py（fundamental 为误建）+API更名为 validate_syntax/detect_language/SyntaxCheckResult/VALIDATORS；从 git-blob-loss archive/_rewrite 实文件恢复 | 小沈 |
| v2.1 | 2026-07-21 | 新增 语法护栏 章节（app/tools/toolhelper/syntax_validator.py）: validate_syntax/detect_language/SyntaxCheckResult/VALIDATORS+_strip_bom（从edit_text_file抽出,BOM去扰+BUG-002+OCP+防500,复用write_text_file+tool_fc_helper） | 小欧 |
| v2.0 | 2026-07-16 | 新增1.7 text_utils.py章节：登记extract_tool_call_xml(XML提取,LLM旧格式恢复路径)与format_tool_call_markup；truncate_text/add_line_numbers归属修正至text_utils.py | 小欧 |
| v1.9 | 2026-07-14 | 新增storage.py步骤存储4函数(allocate_and_insert_message/append_execution_step/load_execution_steps/finalize_message) | 小欧 |
| v1.8 | 2026-07-10 | 删除test_marker.py（已废弃） | 小沈 |
| v1.7 | 2026-07-08 | table_helper新增dict_table_to_rows，增强normalize_table_data（支持dict/list[dict]/None） | 小欧 |
| v1.6 | 2026-07-05 | text_utils新增add_line_numbers公共函数 | 小欧 |
| v1.5 | 2026-07-02 | _try_fix_incomplete_json新增,_normalize_tool_params从llm_core迁入json_utils.py | 小沈 |
| v1.4 | 2026-06-17 | 新增read_json_file函数 | 小沈 |
| v1.3 | 2026-06-14 | 新增llm_core层_normalize_tool_params函数 | 小沈 |
| v1.2 | 2026-06-13 | 新增test_marker.py测试标记工具 | 小沈 |
| v1.1 | 2026-06-09 15:45:00 | 新增extract_data_summary函数 | 小沈 |
| v1.0 | 2026-05-29 07:50:00 | 初始版本 | 小沈 |
