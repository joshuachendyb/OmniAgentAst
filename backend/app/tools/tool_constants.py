
# -*- coding: utf-8 -*-
# 2026-10-19 - 小欧 - 敏感键集合单一真相源移至全局层 secret_utils.SENSITIVE_PARAM_KEYS,
#   本文件不再另持派生集合; 落盘出口(日志/落库)经 redact_* 遮蔽, SSE/HITL 展示原文。
# 2026-10-27 - 小欧 - SHELL_OUTLIMIT_STDOUT_MAX_CHARS 50000→10000, SHELL_OUTLIMIT_STDERR_MAX_CHARS 20000→2000(成功10K/失败2K不对称设计: 成功输出可能长需大空间, 失败信息本来就短); 同步订正 execute_shell_command.py 注释
# 2026-11-14 - 小欧 - 新增 GREP_INPUT_MATCH_TIMEOUT_SECONDS=5(单次正则匹配超时秒): grep 匹配引擎换 regex 库后
#   每次 finditer 传 timeout, 防灾难回溯正则烧死事件循环(8100假死事故根因, 单行回溯50.9s+); 值取5s, 正常行匹配毫秒级 — 小欧-2026-11-14
# 2026-11-18 - 商量 - 新增 ERR_QUESTION/ERR_SCHEDULE 错误码(智能体交互工具), 与工具层错误体 llm_data.status.code 对齐;
#   CATEGORY_MODULES 增 agent→_register_agent_tools 映射(启动注册该分类)
# 2026-11-19 - 小欧 - 新增 SCHEDULE_INPUT_MAX_ITEMS(20)/SCHEDULE_INPUT_MAX_CONTENT_CHARS(100) 入参闸门常量,
#   从 schedule.py 迁入(数值常量归位本文件, 遵循常量单一真源规范); 同步迁入 items 参数描述文案
#   SCHEDULE_ITEMS_PARAM_DESC(原名 ITEMS_SPEC 含糊, 改现名精准表达"哪个工具的什么参数描述")
# 2026-11-19 - 小欧 - 新增 SCHEDULE_STATUSES/SCHEDULE_ITEM_SCHEMA: item 内联 JSON Schema(enum/additionalProperties
#   /maxLength/maxItems), 约束前置参数层; 实测无 $ref/$defs, 严格 provider 兼容 — 小欧-2026-11-19
# 2026-11-19 - 商量 - 新增 plan_stage 三阶段(init/update/finish)与描述/引导常量: 必填, LLM 主动语义决策, 宽松核对非精密绑定;
#   中文标签 SCHEDULE_PLAN_STAGE_LABELS 供 summary 前缀拼接
# 2026-11-19 - 小欧 - question 约束按 schedule 模式前置: 入参闸门常量从 question.py 迁入本文件(单一真源),
#   新增 QUESTION_ITEMS_PARAM_DESC(描述引用常量, 不再手写重复)与 QUESTION_ITEM_SCHEMA(内联 item/options 子结构,
#   required/additionalProperties/maxLength/maxItems, 纯 dict 无 $ref/$defs) — 小欧-2026-11-19
# 2026-11-19 - 小欧 - question 参数描述补"同题 label 不可重复"(与校验层对齐) — 小欧-2026-11-19
# 2026-11-19 - 小欧 - question 约束阈值收紧: 问题≤10/选项≤5/题干≤100/标题≤20/选项文本≤100(描述/schema/校验同源自动跟随) — 小欧-2026-11-19
# 2026-11-19 - 小欧 - 常量改名 HEADER_CHARS→TITLE_CHARS: header 实为问题标题/概述, 原名表意不准 — 小欧-2026-11-19
# 2026-11-19 - 小欧 - 字段顺序统一 header→question→options(与界面一致), header 改可选其余必填 — 小欧-2026-11-19
# 2026-11-19 - 小欧 - multiple→single 语义反转: single 默认true=单选(正向语义), 前端同步 — 小欧-2026-11-19
# 2026-11-19 - 小欧 - 一致性整改: 加字段白名单(schema派生, 拒未知字段)/single 结构化 default:true — 小欧-2026-11-19
# 2026-11-23 - 小欧 - 新增 SEARCH_WEB_MCP_MAX_BYTES(256KiB): MCP 搜索响应体流式读取上限, 防超大响应撑爆内存 — 小欧-2026-11-23
# 2026-11-24 商量 - SEARCH_WEB_MCP_MAX_BYTES 扩为 MCP 传输层共用(抓取链与搜索链同一个 mcp_client 执行),
#   名称保持不变; 同步修正 SEARCH_WEB_TIMEOUT_DEFAULT 注释里的链长算式(原写 25+25+15×2=80 与实现不符) — 商量-2026-11-24

# 2026-11-24 商量 - SEARCH_PARALLEL_MERGE 默认关→开(False→True): 用户确认默认行为为并行合并(前3家并发+串行尾兜底), 同步 network_schema.py docstring 如实描述默认并行 — 商量-2026-11-24
# 2026-11-24 商量 - SEARCH_PARALLEL_MERGE 常量删除(改设置项 tool_websearch_parallel_merge, bool 默认开):
#   开关改由设置页可配(热读 get_config), 代码常量不再承担开关职责; SEARCH_PARALLEL_WIDTH 保留(纯代码常量) — 商量-2026-11-24
# 2026-12-02 小欧 - 删除随记忆工具收敛已无引用 ERR_MEMORY_GET/NOT_FOUND/UPDATE/DELETE 四常量(YAGNI); 订正 OBS_MEMORY_SEARCH_ROW_LINES 注释对已删除 get_memory 的失实引用。
# 2026-12-09 小欧 - multi_edit 闸门复核: 删 MULTI_EDIT_INPUT_MAX_FILES/EDITS_PER_FILE/TOTAL_BYTES 三道入参硬闸(入参已被 LLM 输出长度天然封顶, 裁剪/拒执行白费一次调用, 超限不拒只执行); 失败表两常量改名 MULTI_EDIT_OUTLIMIT_FAILURES_MAX/REASON_MAX_CHARS 归输出截断类(与 GREP_OUTLIMIT 同族, 非入参闸门); EDIT_INPUT_MAX_BYTES 语义改超限警告照常执行(单 edit/multi_edit 同步, 不再拒绝)。
# 2026-12-09 小欧 - 注册名 multi_edit→MultiEdit(Claude Code 原名): 超时表/保险丝/FILE_OPERATION_TOOLS/WRITE_PATH_TOOLS 键同步改; 旧名经 TOOL_NAME_ALIASES 归一, 常量前缀 MULTI_EDIT_* 不动(内部命名)
# 2026-12-09 23:42 小欧 - SKIP_DIRS 补缓存目录(.ruff_cache/.pytest_cache/.mypy_cache), 新增 SKIP_DIR_PREFIXES=(.venv-,) 与 is_skip_dir() 单源助手: 全仓 grep 曾被改名 venv 三万七千文件与 ruff 缓存淹没致超时漏报; grep/listdir/find 遍历剪枝统一走 is_skip_dir — 小欧-2026-12-09
# 2026-12-22 小欧 - MultiEdit 参数文案补插入契约: before/after 只填纯新内容, 中间位置行终止符工具补齐, 空行须文本内自带(与单 edit schema 同口径)
# 2026-12-22 小欧 - schema 描述精简: 插入契约归位 new_string 子句(两处描述同句), mode 子句删重复契约, 重叠警告改首尾方位口径; EDIT_MODES 注释订正(与 EditInput Literal 四字面逐字一致, 非变量引用)
# 2026-12-22 17:42 小欧 - 整改: EditInput.mode 已改 Literal[*EDIT_MODES] 引用本常量, EDIT_MODES 成为真单源(上方注释同步订正)

# 编辑历史:
# 2026-10-21 - 小欧 - 新增两个读入内存闸门常量：READ_INPUT_MAX_BYTES(5MiB, read 工具读前截断)、
#   WRITE_INPUT_MAX_BYTES(10MiB, write 工具预读旧文件做 diff 的上限) — 小欧-2026-10-21
# 2026-07-14 - 小沈 - OBS_MAX_DISPLAY_ITEMS/MAX_SEARCH_RESULTS 注释更新(grep上限与条目数统一)
# 2026-07-15 - 小欧 - 常量归一化治理: 新增 B组【系统级】(OBS_SNIPPET/HTML/SYSINFO)与 C组【tool级】(SHELL_OUTPUT/WEB_FETCH/SEARCH_SNIPPET/XLSX/HTTP/DOWNLOAD/WRITE_TEXT), 各常量统一标注【使用对象】便于识别废弃
# 2026-07-15 - 小欧 - HTTP常量归并: HTTPX_TIMEOUT_DEFAULT+TOOL_BROWSER_UA+TOOL_RETRYABLE_HTTP_CODES 移至网络工具HTTP常量段, 消除散落
# 2026-07-15 - 小欧 - TOOL_RETRY_CONFIG 从 tool_retry_engine.py 迁入, 与 TOOL_RETRYABLE_HTTP_CODES 相邻
# 2026-10-06 - 小欧 - FORBIDDEN_PATHS_WINDOWS_EXACT/PREFIX 改名 _REL_ 变体改存**与盘符无关的相对段**(去 .replace("C:", sys_drive) 字符串替换); path_safe_check 函数体内 _SYSTEM_PROTECTED 提为模块级 SYSTEM_PROTECTED_DIR_NAMES(判定与展示共用一份)
# 注: 本文件数值型长度/上限/阈值常量均标注【使用对象】, 搜全仓无引用的即为候选废弃常量(待清理)
# 2026-07-18 - 小欧 - TOOL_TIMEOUTS清理死键(合并的window_maximize/minimize/clipboard_read/write等),补真实注册名(set_window_state/clipboard)
# 2026-07-20 - 小欧 - grep 门限治理: 删 MAX_SEARCH_FILE_SIZE(无引用), 新增 OBS_GREP_MAX_ROWS=200/OBS_GREP_MAX_ROW_CHARS=150
# 2026-07-20 - 小欧 - shell 门限治理: 新增 OBS_SHELL_MAX_ROWS=200/OBS_SHELL_MAX_ROW_CHARS=1000, SHELL_OUTPUT_MAX_CHARS 标记已作废
# 2026-07-20 - 小欧 - find 门限治理: 新增 OBS_FIND_MAX_ROWS=200/OBS_FIND_MAX_ROW_CHARS=300, 删 FIND_PAGE_SIZE/MAX_SEARCH_RESULTS
# 2026-07-20 - 小欧 - searchweb 门限治理: 新增 OBS_SEARCHWEB_MAX_ROWS=100/OBS_SEARCHWEB_MAX_ROW_CHARS=500, 删 SEARCH/OBS_SNIPPET_MAX_CHARS
# 2026-07-20 - 小欧 - httpget 门限治理: 新增 OBS_HTTPGET_MAX_ROWS=200/OBS_HTTPGET_MAX_ROW_CHARS=1000, HTTP_JSON_PREVIEW_MAX_BYTES 改名 INER_HTTPGET_JSON_PREVIEW_MAX_BYTES
# 2026-07-20 - 小欧 - fetchpage 门限治理: 新增 OBS_FETCHPAGE_MAX_ROWS=200/OBS_FETCHPAGE_MAX_ROW_CHARS=500, 删 WEB_FETCH_MAX_CHARS, MAX_READ_BYTES/MAX_CONTENT_LENGTH 改名
# 2026-07-20 - 小欧 - read 门限治理: 新增 OBS_READ_MAX_ROWS=200/OBS_READ_MAX_ROW_CHARS=1000, 去 _select_lines max_line_length 截断, MAX_READ_SIZE 改名 INER_READ_READ_SIZE
# 2026-07-20 - 小欧 - 门限复查: 删僵尸常量 FIND_PAGE_SIZE、删无引用 READ_FILE_DEFAULT_LIMIT, 直接删定义不保留占位
# 2026-07-20 - 小欧 - httpget ②修复: 新增 INER_HTTPGET_DATA_PREVIEW_MAX_CHARS=200KB(data内联预览上限), INER_HTTPGET_JSON_PREVIEW_MAX_BYTES 下调5MB
# 2026-07-20 - 小欧 - 自然单位治理: 新增 OBS_PDF_MAX_ROWS/CHARS、OBS_PPTX_MAX_ROWS/CHARS(单页)、OBS_TREE_MAX_ROWS/CHILDREN、INER_READ_PDF_MAX_PAGES=200
# 2026-07-21 - 小欧 - 第二阶段门限治理: TOOL_TIMEOUTS default 120→30(未注册tool缺省超时), 新增 OBS_ANALYZE_MAX_ROWS=100/OBS_ANALYZE_MAX_COLS=100(analyze_data行×列收口)
# 2026-07-21 - 小欧 - 字节安全治理: 新增 INER_READ_DOCX_MAX_BYTES/PPTX_MAX_BYTES/XLSX_MAX_BYTES/PDF_MAX_BYTES 常量; 移除 INER_READ_XLSX_MAX_ROWS/INER_READ_PDF_MAX_PAGES(改为参考值,非截断门限)
# 2026-07-22 - 小欧 - OBS_READ_MAX_ROW_CHARS 1000→2000 对齐 opencode-old MaxLineLength
# 2026-07-22 - 小欧 - OBS_LISTDIR_MAX_ROWS 200→500 对齐 opencode-old ls 输出量级
# 2026-07-22 - 小欧 - OBS_READ_MAX_ROWS 200→1000 对标 opencode-old DefaultReadLimit=2000
# 2026-07-23 - 小欧 - 北京老陈驱动: 新增 SHELL_OUTLIMIT_STDOUT_MAX_CHARS=50000/SHELL_OUTLIMIT_STDERR_MAX_CHARS=20000(shell输出截断); 注意 OBS_SHELL_MAX_ROWS×OBS_SHELL_MAX_ROW_CHARS=200K 展示上限, tool截断50K目前保守对齐, 试用后调
# 2026-07-23 - 小欧 - 北京老陈驱动: 新增 XLSX_OUTLIMIT_ROWS_MAX=1000/XLSX_OUTLIMIT_CELL_CHARS=500(xlsx输出截断); 注: 多 sheet 结构走 #21 fallback, 不受影响
# 2026-07-23 - 小欧 - 北京老陈驱动: 新增 GREP_OUTLIMIT_MATCHES_MAX=2000/GREP_OUTLIMIT_MATCH_CONTENT_CHARS=2000(grep输出截断)
# 2026-07-23 - 小欧 - 北京老陈驱动: 硬安全网降配 INER_FETCHPAGE_READ_BYTES 5MB→2MB(流式截断)、INER_FETCHPAGE_MAX_CONTENT_LENGTH 100MB→10MB(Content-Length拒绝)、INER_HTTPGET_JSON_PREVIEW_MAX_BYTES 5MB→2MB(JSON预览截断)
# 2026-07-23 - 小欧 - 北京老陈驱动: INER_前缀两分法重构 — 输入闸门 {TOOL}_INPUT_*(READ/EDIT/READMEDIA/READ_PDF/READ_DOCX/READ_PPTX/READ_XLSX/FETCHPAGE_INPUT_MAX_CONTENT_LENGTH/DOWNLOAD/CLIPBOARD), 输出截断 {TOOL}_OUTLIMIT_*(SHELL_OUTLIMIT_RAW_BYTES/FETCHPAGE_OUTLIMIT_BODY_BYTES/HTTPGET_OUTLIMIT_JSON_PREVIEW_BYTES/HTTPGET_OUTLIMIT_DATA_PREVIEW_CHARS/READ_PDF_OUTLIMIT_DEFAULT_PAGES)
# 2026-07-23 - 小欧 - 北京老陈驱动: 删 READ/READ_DOCX/READ_PPTX/READ_PDF_INPUT_MAX_BYTES(字节门→全量读+outlimit截断), 新增 READ_OUTLIMIT_CHARS/READ_DOCX_OUTLIMIT_CHARS/READ_PPTX_OUTLIMIT_CHARS=500K
# 2026-07-23 - 小欧 - 北京老陈驱动: 删 SHELL_OUTLIMIT_RAW_BYTES(10MB 读/解码层硬安全网, 50K/20K 存储截断足够, 去掉叠床架屋)
# 2026-07-23 - 小欧 - 修复: read_text_file/read_docx outlimit len截断后求值 + read_pptx total_slides/notes_data截断同步 + 删_os_mod死import
# 2026-07-24 - 小欧 - 新增: EXECUTE_SQL_OUTPARM_LIMIT_SQL / QUERY_SQL_OUTPARM_LIMIT_SQL(SQL预览截断) + OBS_QUERY_SQL_PREVIEW_COLUMNS(列名预览)
# 2026-07-24 - 小欧 - 新增: SEARCH_WEB_OUTPARM_LIMIT_RAW / FETCH_WEBPAGE_OUTPARM_LIMIT_DESC / GENERATE_CHART_OUTPARM_LIMIT_DATA / FILTER_DATA_OUTPARM_LIMIT_CONDITIONS / GET_DB_SCHEMA_OUTPARM_LIMIT_TABLES / TIMER_LIST_OUTPARM_LIMIT_TIMER_IDS(魔数→命名常量)
# 2026-07-25 - 小欧 - 新增第2批 outparam/iner 常量: SEND_NOTIFICATION_OUTPARM_LIMIT_MSG / EXECUTE_SHELL_OUTPARM_LIMIT_CMD / WRITE_INER_PREVIEW_CHARS / READ_INER_CJK_SAMPLE / TOOL_SEARCH_INER_RESULTS_TOP / SEARCH_WEB_INER_HTML_PARSE / QUERY_SQL_INER_LOG_SQL
# 2026-07-25 - 小欧 - 修复×2: ①EXECUTE_SHELL_OUTPARM_LIMIT_CMD误归#fundamental→改#shell ②TOOL_SEARCH_INER_RESULTS_TOP误归#file/internal→改#fundamental/internal
# 2026-07-26 - 小欧 - hint_for_data_error: 前移pandas errors(EmptyDataError/ParserError/OutOfBoundsDatetime)至ValueError前修复截胡缺陷; 新增MemoryError分类提示
# 2026-07-26 - 小欧 - OOD: 删 READMEDIA_INPUT_MAX_BYTES、READ_XLSX_INPUT_MAX_BYTES 两行
# 2026-07-26 - 小欧 - 迁移: sql_error_hint/hint_for_data_error迁至file_path_checker(同属检查类), 与常量文件解耦
# 2026-07-26 - 小欧 - 注: 上数第2条(hint_for_data_error pandas errors前移)对应函数已迁至file_path_checker, 本文件不再持有
# 2026-07-26 - 小沈 - 超时统一: SUBPROCESS_TIMEOUT_SHORT/DEFAULT 注释修正(涵义准确定位taskkill/命令查找); DEFAULT_TIMEOUT_SEC 注释从"网络工具"扩为"通用工具"
# 2026-07-26 - 小欧 - 常量区块重组: 全文件连续编号, 消除空节, 消除跳跃, 消除重复(HTTP常量), 归并可重试码与per-tool配置至重试段, 移动SENSITIVE_FIELDS至内容质量段, 恢复FILE_OPERATION_TOOLS(此前编辑误删)
# 2026-07-29 - 小沈 - TOOL_TIMEOUTS["delete"]=120; 新增TOOL_TIMEOUT_HINTS超时hint字典(仅含无timeout参数tool); TOOL_TIMEOUTS去除有timeout参数tool(shell/httpget/fetchpage/download/compress); listdir注册名对齐(list_directory→listdir),值30→60
# 2026-07-30 - 小沈 - TOOL_TIMEOUT_HINTS加compress: 有timeout参数的tool也可能被保险丝截杀,内部timed_out路径来不及时返回,引擎TIMEOUT路径直接给hint避免LLM收到空串
# 2026-07-30 - 小沈 - 新增 SHELL_POOL_IDLE_TIMEOUT=300: Shell池空闲超时兜底(防孤魂野鬼), 实例release回池后超过此值无人acquire则close
# 2026-08-05 - 小欧 - 设计约定补齐: 移除 TOOL_TIMEOUTS 里的 ping_port(60) — 病根=ping_port schema 用 NetworkDiagnoseInput 含 timeout 参数属"有timeout参数"工具, 按约定应移出(与 compress/shell/httpget/fetchpage/download 一致), 漏网遗留在表内; 影响=未传timeout时 base 由显式60变为default 60值不变, 内部默认timeout仅5s保险丝恒远大于内部, 无功能变化, 纯设计一致性清理
# 2026-08-12 - 小欧 - 僵尸常量清理: 删除137个全仓无引用的ERR_*僵尸常量(原239个顶层常量→剩102个), 逐条按分类小节(文件/Shell/参数/Meta/网络/系统/注册表/桌面/文档/数据/迁移补充)删除, 保留全部活常量; 删除后py_compile通过, 全部工具ensure_tools_registered()注册成功, 活常量均有工具真实引用(REF>=1), 唯一含已删常量名的backend/scripts/fix_error_codes.py为一次性迁移脚本(FIXES字符串对照表,纯文本替换,不依赖本文件常量)
# 2026-08-13 - 小沈 - 迁移: SUPPORTED_ALGORITHMS 迁入 constants.py(系统级常量), 本文件 re-export 保持下游兼容
# 2026-09-16 - 小欧 - 问题修复: 新增 NON_FILE_TRUST_TOOLS(registry_write/registry_delete/execute_sql) 非文件信任域 — 信任路径不能做文件系统 resolve; 单一来源 trust.extract_trust_path / trust_db.norm_trust_path(落库·查询·撤销单一入口, storage 撤销侧消费) 共用(DRY) — 小欧-2026-09-16
# 2026-10-02 - 小欧 - 归类调整: 新增 TOOL_CATEGORY_OVERRIDE(归类单一真相源) — 小欧-2026-10-02
# 2026-10-02 - 小欧 - 注册名收敛: TOOL_TIMEOUT_HINTS/TOOL_TIMEOUTS/FILE_OPERATION_TOOLS 键 write→write, edit→edit
# 2026-10-05 - 小欧 - 常量门限调整: ①EXECUTE_SHELL_OUTPARM_LIMIT_CMD 50→150(cmd_short掐中保尾=头130+尾20) ②新增OBS_METRICS_MAX_ITEMS=10/OBS_METRICS_VALUE_MAX_CHARS=100 ③新增OBS_ERROR_SUPPLEMENT_MAX_CHARS=600
# 2026-10-05 - 小欧 - 总预算150→130(北京老陈): EXECUTE_SHELL_OUTPARM_LIMIT_CMD 150→130, 头变为110(尾20不变)
# 2026-10-06 - 小欧 - 新增 RESPONSE_PREVIEW_LIMIT_CHARS=2000: llm_response_builder 的 log_llm_response「解析结果」预览截断上限(与既有 *_OUTPARM_LIMIT_* 同族, 复用优先)
# 2026-10-09 - 小欧 - timeout不再重试(北京老陈): 5工具(httpget/download/fetchpage/searchweb/ping_port)retryable移除"timeout", 理由=超时已耗尽30~600s再重试只是多等一轮同样失败; 保留connect/network/protocol(瞬时故障重试廉价且高收益)。代价(已确认): ping_port/searchweb遇抖动直接失败, 以鲁棒性换响应速度。
# 2026-10-09 - 小欧 - compress hint改写(同上): 原「①增大timeout」列首位属反向引导(与bash hint同源, 实测LLM因此300→600而真正解决问题的是重写算法), 改为问题侧解法优先(排除大文件/分批)、调大timeout降末位加前置条件, 与本表既有delete/write/edit/readmedia四条已正确写法对齐。防误判: 删本表"timeout"≠删干净, _struct_error_category仍有message关键词兜底。compliance: DRY/禁止backward
# 2026-10-14 - 小欧 - 分类表收编: 收编 4 张工具分类表(_PATH_CATEGORIES/_PATH_PARAM_KEYS/_READ_ONLY_TOOLS 自 path_safe_check, WINDOW_TARGET_TOOLS 自 trust), 名单与判定解耦
# 2026-10-15 - 小欧 - 核查订正: 三张表去私前缀改名 PATH_CATEGORIES/PATH_PARAM_KEYS/READ_ONLY_TOOLS。理由: 前次收编漏了「全部去下划线前缀」明文; 本模块是分类表对外提供方, 消费方 app/safety/path_safe_check 属系统层(跨层 import), 私前缀与实际契约身份不符。同步改 path_safe_check 导入与调用点; 表内容零改动。— 小欧-2026-10-15
# 2026-10-16 - 小欧 - tool去检查化覆盖审计: PATH_PARAM_KEYS 补 search_dir/data(实测原合法性初查/安全总闸 全漏)。
# 2026-10-17 - 小欧 - DUAL_ACTION_PARAMS 自 safety/dual_path_check 上移, 与 DUAL_PATH_TOOLS 同层(同属"工具×参数×动作"声明, 消除跨层分居与 tool_constants 注释里的散文重复); dual_path_check/path_precheck 改从此导入。
# 2026-10-18 - 小欧 - 北京老陈(归类错误修复): generate_chart 自 WRITE_PATH_TOOLS 移入 DUAL_PATH_TOOLS, DUAL_ACTION_PARAMS 补 {"data":"read","dest":"write"}。理由: generate_chart 一调用带 data(数据源)+dest(出图)两路径, 属双动作, 误归 write 致 data(内联JSON串)被写线当路径送审误弹授权; 单线只应承载单路径。WRITE_PATH_TOOLS 10→9, DUAL_PATH_TOOLS 5→6。
# 2026-10-19 - 小欧 - 新增 ERR_MISSING_DEPENDENCY: 与"工具未注册/参数非法"区分, LLM 据此判断该装库还是换工具。
#   本文件只放常量, 构造函数 build_missing_dep_error 住 tool_response.py 与 build_error/build_warning 同居。
# 2026-11-04 小欧 - SUBPROCESS_TIMEOUT_SHORT 注释去掉 taskkill 字样(树杀已改 psutil+proc.kill, 不建进程);
#   配置派生值(如 shell 并发上限)不进本文件: 常量模块保持纯数据, 由 tool_retry_engine/shell_engine 各自按配置计算 — 小欧-2026-11-04
# 2026-11-15 小欧 - 新增 GREP_INPUT_MATCH_TIMEOUT_SECONDS=5(单次正则匹配超时上限, 引擎换 regex 后每次
#   finditer 传 timeout, 防御灾难回溯卡死; 见 grep_file_content.py) — 小欧-2026-11-15
# 2026-11-20 小欧 - CATEGORY_MODULES 增 media→_register_media_tools 映射(启动注册生图/生视频工具);
#   TOOL_RETRY_CONFIG 增 generate_image/generate_video max_retries=0(生成端点计费, 禁重试重复提交)
# 2026-11-20 小欧 常量归位: 新增第16节媒体生成工具常量 —— generate_image/generate_video 默认模型
#   与 media_schema 的 model 提示串原散于业务文件, 迁至本文件单一真源, 原文件改 import — 小欧-2026-11-20
# 2026-11-20 小欧 话术审查整改: MEDIA_MODEL_HINT(两工具共用, 同时列出 image/video 模型诱导传错)拆为
#   MEDIA_IMAGE_MODEL_HINT / MEDIA_VIDEO_MODEL_HINT, 各自只列本模态模型并明确"不要传另一模态模型" — 小欧-2026-11-20
# 2026-11-21 小欧 - 新增 EXIT_CODE_MEANING(退出码→含义单源): 同步 shell 失败 detail 与后台完成通知共用,
#   原为 execute_shell_command 内局部字典, 两处各持一份易漂移 — 小欧-2026-11-21
# 2026-11-23 小欧 整改: ERR_NET_* 八码迁入本文件做单一真源(net_backend.py 原为裸常量, 与全仓
#   ERR_* 风格及 status.code 口径不一致); searchweb 三处配置清理 —— TOOL_TIMEOUTS/TOOL_TIMEOUT_HINTS 移出
#   (schema 新增 timeout 参数, 按"有 timeout 参数工具不进本表"约定), TOOL_RETRY_CONFIG 移出(链内自带降级,
#   外层重试永远等不到 connect/timeout 异常, 该条已死) — 小欧-2026-11-23
# 2026-11-27 小欧 - stderr 截断改头尾双向: 新增 HEAD=400/TAIL=1100 两个常量,
#   MAX 由两者相加派生(=1500), 不再独立写数字; 修 head-only 丢尾部异常类型的已知缺陷 — 小欧-2026-11-27
# 2026-11-28 小欧 - 新增单轮并行委托上限常量, 常量单点定义, tool_runner 唯一消费方
# 2026-11-30 小欧 - 记忆工具扩为五件套: 新增 ERR_MEMORY_UPDATE/ERR_MEMORY_DELETE 错误码
# 2026-12-01 opencode - 记忆工具改名同步: OBS_MEMORY_SEARCH_ROW_LINES 注释已统一为 get_memory。
# 2026-12-02 opencode - 记忆错误码随工具动词改名: READ→GET、WRITE→CREATE、FORGET→DELETE, 与工具名同口径。
# 2026-12-03 01:05 小欧 - 新增 SELF_TIMED_TOOLS(subagent/question): 自管超时工具的父层通用保险丝作废, 超时由工具自己控制; 根治 subagent 被 default=60s 抢先掐断
# 2026-12-03 08:10 小欧 - 订正 EXIT_CODE_MEANING: 3221225786 = 0xC000013A 实为 STATUS_CONTROL_C_EXIT(Ctrl+C 终止), 原误标 STATUS_DATATYPE_MISALIGNMENT
# 2026-12-12 小欧 - 新增 ERR_SAFETY_INTERCEPTED/ERR_OUTPUT_TRUNCATED: 编排层体外合成llm_data的错误码单源, 供安全拦截与输出截断合成结果落status.code, 不在消费文件自造字符串
# 2026-12-14 小欧 - 删除 OBS_ERROR_SUPPLEMENT_MAX_CHARS: error 详情段统一走错误详情文本通道后该上限无消费方(北京老陈令) — 小欧-2026-12-14
# 2026-12-14 小欧 - 复核恢复 OBS_ERROR_SUPPLEMENT_MAX_CHARS=600: 文本通道统一后补段入口无总量帽, error 详情可远超旧帽(实测单值5000字符→补段1019字符); 常量仍归本文件单源, 超限截断并标注省略字符数 — 小欧-2026-12-14
"""
【工具层常量】— 工具函数运行时常量集中管理 — 北京老陈 2026-05-30

定义：执行具体工具的执行层。
文件：app/tools/network/http_request.py、app/tools/tool_error_classifier.py、
      app/services/agent/tool_retry_engine.py、app/utils/sys_error_classifier.py
职责：执行工具、捕获工具异常、判断工具能否重试
错误分类器：ToolErrorClassifier（不看 HTTP 状态码数字，只看异常类型名。
  HTTPStatusError → 不管 400/429/500 → 统一归为 ToolErrorCategory.NETWORK）

所有工具函数本身运行时需要的常量统一定义在此。
与系统层常量文件 constants.py 严格分开，两层互不引用。

分层原则：
  - 本文件（tool_constants.py）：工具层。TOOL_HTTP_* 是工具自己判断重试用的拷贝，
    TOOL_TIMEOUTS 等是工具运行参数。不引用 constants.py 的系统层 SYS_HTTP_*。
  - constants.py：系统层。SYS_HTTP_* 是 HTTP 协议事实定义，
    供 SystemErrorClassifier 和 LLM 客户端使用。

禁止：
  ❌ 本文件 import constants.py 的任何内容（SUPPORTED_ALGORITHMS re-export 除外 — 小沈 2026-08-13 迁移过渡）
  ❌ 本文件的常量被系统层代码引用（系统层应引用 constants.py 的 SYS_* 常量）
"""

from typing import Dict

from app.tools.tool_types import ToolCategory  # 2026-10-02 小欧 - TOOL_CATEGORY_OVERRIDE 用(无循环)

# ============================================================
# 🕐 1. 工具级保险丝超时（TOOL_TIMEOUTS）— 【工具层】
#     每个工具的"最大允许执行时间"。
#     作用：ToolRetryEngine 用 asyncio.wait_for(timeout=此值) 做保险丝，
#           超时则强制掐断（asyncio.TimeoutError → 重试/报错）。
#     与系统层 SYS_DEFAULT_LLM_TIMEOUT（LLM 客户端超时）完全无关。
#     警告：修改此值会影响重试引擎的超时行为。
# ============================================================

TOOL_TIMEOUT_HINTS = {  # tool 超时时的 LLM hint，指引 LLM 缩小范围重试 — 小沈 2026-07-29 — 小沈 2026-07-30 compress例外加入
    # 原则上只收录「无 timeout 参数」的 tool。compress例外: zf.write()内部I/O卡住时保险丝先于内部timed_out返回,
    # 引擎TIMEOUT路径必须直接给hint,否则LLM收到空串无操作指引。
    "delete": "删除操作超时（120秒），部分文件可能已被删除。建议缩小删除范围：分批删除或指定文件路径后重试。可以先 list_directory 查看剩余文件。",
    "write": "文件写入超时，可能内容过大或磁盘繁忙。建议分批写入或检查磁盘状态后重试。",
    "edit": "文件编辑超时，可能文件过大。建议直接重写整个文件或减小修改范围。",
    "readmedia": "媒体读取超时，可能文件损坏或过大。建议检查文件完整性后重试。",
    # 2026-11-23 小欧 - searchweb 已移出: schema 新增 timeout 参数后, hint 由工具错误 detail 自带, 本表只收无 timeout 参数工具
    # 2026-10-09 - 小欧 - compress hint改写: 原「①增大timeout参数」列首位属反向引导(与bash hint同源),
    #   改为问题侧解法优先(排除大文件/分批), 调大timeout降末位并加前置条件; 详见文件头编辑历史
    "compress": "压缩超时,目标目录可能过大或包含超大文件。建议: 1. 添加 exclude_patterns 排除无关/大文件 2. 将大目录分批压缩,缩小单次范围 3. 确认文件规模合理、非IO瓶颈后, 再考虑增大 timeout 参数",
    "MultiEdit": "批量编辑超时，部分文件可能已写入。建议缩小 files 范围分批重试；重试前先 read 核对已写文件内容，避免重复替换。",  # 2026-12-08 小欧 / 2026-12-09 订正: data.results 已删除, 改核对指引
}

# 自管超时工具(subagent/question) — 父层通用工具保险丝对这些工具作废 — 小欧 2026-12-03
#   subagent 自己有墙钟 agent.subagent_timeout_s(缺省3600s), question 自己有 security.hitl.timeout 等待窗;
#   父层再套 TOOL_TIMEOUTS default=60s 会抢先掐断, 使工具自己的超时配置形同虚设(实测 subagent 60s 被截杀)。
#   ToolRetryEngine._compute_fuse 见此名单返回 None, _execute_tool_once 对 None 不套 wait_for。
SELF_TIMED_TOOLS = frozenset({"subagent", "question"})

TOOL_TIMEOUTS = {  # 【tool 级】使用对象: 保险丝超时（ToolRetryEngine 用 asyncio.wait_for 杀整个工具调用）
    # 每个 key=工具注册名, value=最大秒数, 超时整个工具调用被强制终止并走重试/报错。
    # 仅保留真实注册工具名; 已合并的 window_maximize/minimize、clipboard_read/write 等死键删除 — 小欧 2026-07-18
    "listdir": 60,
    "find": 120,
    "grep": 120,
    "readmedia": 60,
    "edit": 60,
    "tree": 120,
    "session": 60,
    "event_log": 60,
    # 2026-11-23 小欧 - searchweb 移出: schema 已有 timeout 参数(默认90), 保险丝按 inner×次数+BUFFER 计算
    "window_info": 20,
    "window_focus": 20,
    "window_resize": 20,
    "set_window_state": 20,
    "window_restore": 20,
    "window_topmost": 20,
    "window_unpin": 20,
    "mouse_click": 20,
    "mouse_move": 20,
    "mouse_scroll": 20,
    "mouse_position": 10,
    "clipboard": 10,
    "timenow": 10,
    "timeadd": 10,
    "timediff": 10,
    "calendar": 30,
    "timer": 60,
    "timer_set": 10,
    "timer_clear": 10,
    "timer_list": 10,
    "delete": 120,
    "MultiEdit": 120,   # 2026-12-08 小欧 - 批量读写+逐文件语法校验, 默认 60 偏紧
    "default": 60,
}

# ============================================================
# 🕐 2. 子进程内部操作超时（SUBPROCESS_TIMEOUT_*）— 【工具层】
#     与区块1的区别：区块1杀的是"整个工具调用"（保险丝），这里是杀"工具内部
#     某个具体的 subprocess.run/proc.wait 原子操作"。
#     值必须很小（3~60秒），因为只是等一个原子操作完成，不是等整个工具。
# ============================================================

SUBPROCESS_TIMEOUT_DEFAULT: int = 10    # 【tool 级】使用对象: 通用 subprocess 执行超时, 如 where/which 命令查找
SUBPROCESS_TIMEOUT_SHORT: int = 5       # 【tool 级】使用对象: 短时 subprocess(kill 后等待退出确认)
SUBPROCESS_TIMEOUT_VERY_SHORT: int = 3  # 【tool 级】使用对象: 极短 subprocess(process wait)
SUBPROCESS_TIMEOUT_LONG: int = 60       # 【tool 级】使用对象: 长时 subprocess(文档转换等耗时操作)

# 持久Shell池空闲超时(秒): 实例放回池后超过此值无人acquire则close, 防孤魂野鬼 — 小沈 2026-07-30
SHELL_POOL_IDLE_TIMEOUT: int = 300

# ============================================================
# 🕐 3. HTTP/网络请求超时+默认值（HTTPX/DEFAULT_TIMEOUT）— 【工具层】
#     与区块1/2的区别：
#       区块1：杀整个工具调用（保险丝）
#       区块2：杀 subprocess 内部原子操作（进程等待）
#       区块3：杀 HTTP(S) 网络请求（httpx 超时），以及
#              DEFAULT_TIMEOUT_SEC 作为工具函数 timeout 参数默认值（当用户没传时用）
# ============================================================

# httpx 单次 HTTP 请求超时(秒)
HTTPX_TIMEOUT_DEFAULT: float = 5.0        # 【tool 级】使用对象: 工具内部 httpx.get/post 等请求超时(秒)

# 工具函数参数默认值(秒)，当工具没有收到用户传入的 timeout 参数时使用此值
DEFAULT_TIMEOUT_SEC: float = 30.0             # 【tool 级】使用对象: 工具函数 timeout 参数的默认值(秒), 如 shell/network/数据库等
NETWORK_MAX_CONNECTIONS: int = 100             # 【tool 级】使用对象: network 工具 httpx 连接池最大连接
NETWORK_MAX_KEEPALIVE: int = 20                # 【tool 级】使用对象: network 工具 httpx 连接池 keepalive 连接数

# ============================================================
# 🕐 4. 系统级观察截断（OBS_*）— 【系统级】
#     observation_formatter.py 统一使用的显示域截断常量。
#     与 tool 层面的输入闸门/输出截断相互独立。
#     老陈 2026-07-15: 因与 tool 输出耦合紧历史置于本文件, 标注【系统级】以区分。
# ============================================================

OBS_MAX_DISPLAY_ITEMS: int = 200       # 【系统级】使用对象: observation_formatter.py(所有 list 类 handler 最大条目数; grep 搜索总开关) — 小沈 2026-07-14
# —— listdir 专属观察截断常量（显示域行×列；Tool 层 LISTDIR_PAGE_SIZE 已作废, listdir 有 offset 可翻页, 显示域截断可恢复） ——
OBS_LISTDIR_MAX_ROWS: int = 500         # 【系统级】使用对象: observation_formatter.py(_format_entries listdir 条目数上限, 匹配型短状态行)
OBS_LISTDIR_MAX_ROW_CHARS: int = 300    # 【系统级】使用对象: observation_formatter.py(_format_entries listdir 单行上限, 深路径保文件名)
OBS_MAX_STRING_LENGTH: int = 1000     # 【系统级】使用对象: observation_formatter.py(单个字符串值最大显示长度)
OBS_DICT_MAX_KEYS: int = 100           # 【系统级】使用对象: observation_formatter.py(_format_key_value 最大键数)
OBS_ERROR_SUPPLEMENT_MAX_CHARS: int = 600  # 【系统级】使用对象: observation_formatter.py(error 详情补段总量上限, 超限截断并标注省略字符数)
OBS_METRICS_MAX_ITEMS: int = 10           # 【系统级】使用对象: observation_formatter.py(metrics 渲染最大项数, 防撑爆 observation)
OBS_METRICS_VALUE_MAX_CHARS: int = 100    # 【系统级】使用对象: observation_formatter.py(metrics 单个值最大显示长度)
# —— 以下 B 组: 原 observation_formatter.py 内硬编码, 迁入统一(【系统级】) ——
OBS_HTML_SUMMARY_MAX_CHARS: int = 500  # 【系统级】使用对象: observation_formatter.py(HTML→纯文本摘要上限; 原 _extract_html_summary max_len)
OBS_SYSINFO_FIELD_MAX_CHARS: int = 120 # 【系统级】使用对象: observation_formatter.py(sysinfo 每节字段值截断)

# —— grep 专属观察截断常量（显示域行×列；工具输出不做条数/大小限制，唯一收口于此） ——
OBS_GREP_MAX_ROWS: int = 200            # 【系统级】使用对象: observation_formatter.py(_format_matches grep 行数上限)
OBS_GREP_MAX_ROW_CHARS: int = 150       # 【系统级】使用对象: observation_formatter.py(_format_matches grep 单行上限)

# —— shell 专属观察截断常量（显示域行×列；Tool 输出不截断, 仅显示域按行×列收口） ——
OBS_SHELL_MAX_ROWS: int = 200           # 【系统级】使用对象: observation_formatter.py(_format_shell_result shell 行数上限, 自由文本档)
OBS_SHELL_MAX_ROW_CHARS: int = 1000     # 【系统级】使用对象: observation_formatter.py(_format_shell_result shell 单行上限, 长日志/JSON 自由文本, 禁止150盲截尾部)



# —— find 专属观察截断常量（显示域行×列；Tool 输出不截断, 仅显示域按行×列收口） ——
OBS_FIND_MAX_ROWS: int = 200            # 【系统级】使用对象: observation_formatter.py(_format_find_results find 行数上限)
OBS_FIND_MAX_ROW_CHARS: int = 300       # 【系统级】使用对象: observation_formatter.py(_format_find_results find 单行上限)

# —— searchweb 专属观察截断常量（显示域行×列；Tool 输出不截断, 仅显示域按行×列收口） ——
OBS_SEARCHWEB_MAX_ROWS: int = 100       # 【系统级】使用对象: observation_formatter.py(_format_items searchweb 行数上限)
OBS_SEARCHWEB_MAX_ROW_CHARS: int = 500  # 【系统级】使用对象: observation_formatter.py(_format_items searchweb snippet/单行上限)

# —— httpget 专属观察截断常量（显示域行×列；Tool 输出不截断, 仅显示域按行×列收口） ——
OBS_HTTPGET_MAX_ROWS: int = 200          # 【系统级】使用对象: observation_formatter.py(_format_httpget_result httpget 行数上限, 结构化型保JSON不盲截)
OBS_HTTPGET_MAX_ROW_CHARS: int = 1000    # 【系统级】使用对象: observation_formatter.py(_format_httpget_result httpget 单行上限, 保JSON不盲截)

# —— fetchpage 专属观察截断常量（显示域行×列；Tool 输出不截断, 仅显示域按行×列收口） ——
OBS_FETCHPAGE_MAX_ROWS: int = 200         # 【系统级】使用对象: observation_formatter.py(_format_fetchpage_result fetchpage 行数上限)
OBS_FETCHPAGE_MAX_ROW_CHARS: int = 500    # 【系统级】使用对象: observation_formatter.py(_format_fetchpage_result fetchpage 单行上限)

# —— read 专属观察截断常量（显示域行×列；Tool 输出不截断, 仅显示域按行×列收口） ——
OBS_READ_MAX_ROWS: int = 1000        # 【系统级】使用对象: observation_formatter.py(_format_read_result read 行数上限, 对标 opencode-old DefaultReadLimit=2000)
OBS_READ_MAX_ROW_CHARS: int = 2000  # 【系统级】使用对象: observation_formatter.py(_format_read_result read 单行上限, 对标 opencode-old MaxLineLength=2000)

# —— memory 专属观察截断常量（显示域行×列；记忆正文是结果主体, 不走 fallback 单值 1000 盲截） —— 小欧 2026-11-30
OBS_MEMORY_MAX_ROWS: int = 100          # 【系统级】使用对象: observation_formatter.py(_format_memory_results 检索命中条目数上限)
OBS_MEMORY_MAX_ROW_CHARS: int = 2000    # 【系统级】使用对象: observation_formatter.py(memory 单条/单行正文上限, 对齐 OBS_READ_MAX_ROW_CHARS)
OBS_MEMORY_SEARCH_ROW_LINES: int = 20   # 【系统级】使用对象: observation_formatter.py(_format_memory_results 单条正文行数上限, 摘要场景, 超限按行数上限收口)

# —— edit 专属观察截断常量（显示域行×列；diff 为大文本, Tool 输出不截断, 仅显示域按行×列收口） ——
OBS_EDIT_MAX_ROWS: int = 200        # 【系统级】使用对象: observation_formatter.py(_format_edit_result edit 行数上限)
OBS_EDIT_MAX_ROW_CHARS: int = 1000  # 【系统级】使用对象: observation_formatter.py(_format_edit_result edit 单行上限, 长行放宽至1000减少截断)

# —— 读取类工具「按被读物自然单位」观察截断常量（2026-07-20 小欧 自然单位治理: PDF=页 / DOCX=段落 / PPTX=幻灯片 / tree=层级 / clipboard=文本行）
#     设计原则: 显示域窗口以介质自然单位为粒度(如 PDF 前几页、PPTX 整本提纲), 非盲目按行数一刀切; 截断均可由原单位取回(page=N/slide=N/进子目录/offset段落)
OBS_PDF_MAX_ROWS: int = 150            # 【系统级】使用对象: observation_formatter.py(_format_pdf_result PDF 显示行数上限, ≈前3页起头, 保留 "--- 第 N 页 ---" 页标记)
OBS_PDF_MAX_ROW_CHARS: int = 1000      # 【系统级】使用对象: observation_formatter.py(_format_pdf_result PDF 单行上限)
#   注: DOCX/clipboard 无页码, 复用 OBS_READ_MAX_ROWS/CHARS(段落/文本行窗口, 与人类读 Word/文本方式一致), 不另增 OBS_DOCTEXT_*(避免死代码)
OBS_PPTX_MAX_ROWS: int = 60            # 【系统级】使用对象: observation_formatter.py(_format_slides PPTX 单张幻灯片正文行数上限, 幻灯片本短, 仅超长单页收口)
OBS_PPTX_MAX_ROW_CHARS: int = 1000     # 【系统级】使用对象: observation_formatter.py(_format_slides PPTX 单行上限)
OBS_TREE_MAX_ROWS: int = 100           # 【系统级】使用对象: observation_formatter.py(_format_tree tree 显示总行数上限, 层级感知: 与 max_depth + 每节点子项封顶配合, 非盲目行数)
OBS_TREE_MAX_CHILDREN: int = 50        # 【系统级】使用对象: observation_formatter.py(_format_tree 每个目录节点最多展示的子项数, 超出标 "…还有 N 个", 类资源管理器)
# —— analyze_data 专属观察截断常量（显示域行×列；转置表格，分组统计结果可能很大） —— 2026-07-21 小欧
OBS_ANALYZE_MAX_ROWS: int = 100        # 【系统级】使用对象: observation_formatter.py(_format_analyze_data 分组显示行数上限)
OBS_ANALYZE_MAX_COLS: int = 100        # 【系统级】使用对象: observation_formatter.py(_format_analyze_data 分组显示列数上限)

# —— query_sql 专属列名预览常量（show columns/top N preview）
OBS_QUERY_SQL_PREVIEW_COLUMNS: int = 5   # 【系统级】使用对象: query_sql.py(列名预览上限, summary + metrics)

# 注: readmedia 的 base64 为二进制编码, 非可读文本, 不按文本行×列处理(回退为仅元数据+base64字符数摘要),
#     故不新增 OBS_READMEDIA_* 常量(避免死代码); 若后续 readmedia 改返回转写文本, 再补 OBS_READMEDIA_* + 行×列 handler

# ============================================================
# 🕐 5. 工具 输入闸门 / 输出截断 — 小欧 2026-07-23 两分法重构
#     输入闸门 {TOOL}_INPUT_*     — 进门前拒绝(文件太大不读/请求太大不下)
#     输出截断 {TOOL}_OUTLIMIT_*  — tool 返回前截断(format前)
#     内阻常量 {TOOL}_INER_*      — tool 内部使用(预览/采样/日志)
#     (原 INER_ 前缀废弃, 改名后 2026-07-23 再按两分法改名)
# ============================================================
# —— 输入闸门 {TOOL}_INPUT_* ——
EDIT_INPUT_MAX_BYTES: int = 10 * 1024 * 1024     # 使用对象: edit_text_file.py/multi_edit_text_file.py(编辑前文件字节参考上限, 超则警告照常执行, 不再拒绝) — 小欧 2026-12-09
FETCHPAGE_INPUT_MAX_CONTENT_LENGTH: int = 10 * 1024 * 1024  # 使用对象: fetch_webpage.py(Content-Length 超阈值拒绝下载)
DOWNLOAD_INPUT_MAX_BYTES: int = 1 * 1024 * 1024 * 1024     # 使用对象: download_file.py(下载文件大小上限, 超则拒绝)
CLIPBOARD_INPUT_MAX_CHARS: int = 200 * 1024          # 使用对象: clipboard_control.py(剪贴板读取最大字符数, 超则截断)
# 2026-11-19 小欧 - schedule 入参闸门(描述/schema/校验/失败hint 单一真源)
SCHEDULE_INPUT_MAX_ITEMS: int = 20                   # 使用对象: schedule.py/tool_constants.SCHEDULE_ITEM_SCHEMA(清单上限, 超则裁剪+warning)
SCHEDULE_INPUT_MAX_CONTENT_CHARS: int = 100          # 使用对象: schedule.py/SCHEDULE_ITEM_SCHEMA(单条 content 上限, 超则裁剪+warning)
# items 参数描述文案(转述给 LLM): schema/注册描述/失败 hint 单一真源, 约束前置首屏, 不让模型靠试错猜上限
SCHEDULE_ITEMS_PARAM_DESC: str = (
    "整体替换: 首次传即创建, 之后每次传完整清单覆盖旧清单即更新, 传[]即结束并清空; "
    f"最多{SCHEDULE_INPUT_MAX_ITEMS}项; "
    "每项为一个对象, 仅含两个字段: "
    f"content(一句话动作短语, 非空且≤{SCHEDULE_INPUT_MAX_CONTENT_CHARS}字) 与 "
    "status(四选一, 必填: pending=待开始 / in_progress=进行中 / "
    "completed=已完成 / cancelled=已取消)。"
)
# status 四态与 item 内联 JSON Schema(约束前置到参数层, enum/additionalProperties/maxLength/maxItems):
#   json_schema_extra 内联注入, 不产生 $ref/$defs, 严格 provider(opencode/deepseek)兼容已实测。
#   校验层 schedule._normalize_items 与 schema 共用这四个常量, 杜绝两处口径漂移。
SCHEDULE_STATUSES = ("pending", "in_progress", "completed", "cancelled")
SCHEDULE_ITEM_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "content": {"type": "string", "maxLength": SCHEDULE_INPUT_MAX_CONTENT_CHARS, "description": "任务简述"},
        "status": {"type": "string", "enum": list(SCHEDULE_STATUSES), "description": "四选一"},
    },
    "required": ["content", "status"],
    "additionalProperties": False,
}
# 允许的 item 字段: 从 schema properties 派生(校验层拒未知字段用), 与 schema 天然同源不硬编码
SCHEDULE_ITEM_KEYS = frozenset(SCHEDULE_ITEM_SCHEMA["properties"].keys())
# plan_stage: LLM 主动声明的计划阶段(init 初建/update 更新/finish 结束), 语义提示非精密状态机;
#   后端宽松核对并反馈, 不硬拒绝; 单一真源 — 小欧 2026-11-19
SCHEDULE_PLAN_STAGES = ("init", "update", "finish")
# plan_stage 中文含义(summary 前缀用), 与阶段枚举一一对应, 单一真源
SCHEDULE_PLAN_STAGE_LABELS = {"init": "初建", "update": "更新", "finish": "结束"}
SCHEDULE_PLAN_STAGE_DESC: str = (
    "计划阶段(必填, LLM 结合任务进展自主判断): init=初建清单 / update=更新进展 / finish=结束清空。"
    "该项为语义提示, 与 items 宽松核对后会在返回中反馈是否合理。"
)
# update 阶段的持续引导: 进度变化后提醒 LLM 后续继续维护 — 小欧 2026-11-19
SCHEDULE_UPDATE_GUIDANCE: str = "进度已更新, 请在后续步骤任务推进时持续更新本清单(status 与 items 保持同步)"

# —— question 入参闸门(描述/schema/校验 单一真源, 同 schedule 模式) — 小欧 2026-11-19 ——
QUESTION_INPUT_MAX_QUESTIONS: int = 10                 # 问题数上限
QUESTION_INPUT_MAX_OPTIONS: int = 5                    # 单题选项数上限
QUESTION_INPUT_MAX_QUESTION_CHARS: int = 100           # 题干长度上限
QUESTION_INPUT_MAX_TITLE_CHARS: int = 20              # 问题标题(概述)长度上限
QUESTION_INPUT_MAX_LABEL_CHARS: int = 100              # 选项文本长度上限
QUESTION_INPUT_MAX_DESCRIPTION_CHARS: int = 500        # 选项说明长度上限
# items 参数描述文案(转述给 LLM): f-string 引用常量, 描述与校验天然同源不漂移
QUESTION_ITEMS_PARAM_DESC: str = (
    f"问题数组(1~{QUESTION_INPUT_MAX_QUESTIONS}项)。每项为一个对象, 含四个字段: "
    f"header(问题标题/概述, 可选, ≤{QUESTION_INPUT_MAX_TITLE_CHARS}字)、"
    f"question(完整问题, 必填, 非空且≤{QUESTION_INPUT_MAX_QUESTION_CHARS}字)、"
    f"options(选项数组, 必填, 1~{QUESTION_INPUT_MAX_OPTIONS}项, 每项含 "
    f"label(选项文本, 非空且≤{QUESTION_INPUT_MAX_LABEL_CHARS}字, 同题不可重复) 与 "
    f"description(选项说明, 可选, ≤{QUESTION_INPUT_MAX_DESCRIPTION_CHARS}字))、"
    "single(是否单选, 布尔值, 默认true)。"
)
# item 内联 JSON Schema(约束前置参数层): required/additionalProperties/maxLength/maxItems,
#   options 为嵌套数组, 内层选项 schema 同样内联; 纯 dict 无 BaseModel 嵌套故无 $ref/$defs (同 schedule 实测)
QUESTION_ITEM_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "header": {"type": "string", "maxLength": QUESTION_INPUT_MAX_TITLE_CHARS, "description": "问题标题/概述(可选)"},
        "question": {"type": "string", "maxLength": QUESTION_INPUT_MAX_QUESTION_CHARS, "description": "完整问题"},
        "options": {
            "type": "array",
            "minItems": 1,
            "maxItems": QUESTION_INPUT_MAX_OPTIONS,
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string", "maxLength": QUESTION_INPUT_MAX_LABEL_CHARS, "description": "选项文本"},
                    "description": {"type": "string", "maxLength": QUESTION_INPUT_MAX_DESCRIPTION_CHARS, "description": "选项说明(可选)"},
                },
                "required": ["label"],
                "additionalProperties": False,
            },
        },
        "single": {"type": "boolean", "default": True, "description": "是否单选, 默认true"},
    },
    "required": ["question", "options"],
    "additionalProperties": False,
}
# 允许的字段: 从 schema 派生(校验层拒未知字段用), 与 schema 天然同源不硬编码 (同 SCHEDULE_ITEM_KEYS)
QUESTION_ITEM_SCHEMA_KEYS = frozenset(QUESTION_ITEM_SCHEMA["properties"].keys())
QUESTION_OPTION_SCHEMA_KEYS = frozenset(
    QUESTION_ITEM_SCHEMA["properties"]["options"]["items"]["properties"].keys()
)

# —— subagent 参数约束 — 小欧 2026-11-29 ——
SUBAGENT_SUMMARY_MAX_CHARS: int = 120           # llm_data.summary 回传父LLM的摘要上限(上下文隔离), data 的 final.response 不截断
SUBAGENT_CONTEXT_MAX_KEYS: int = 20             # 附加上下文键数阈值, 超长全量透传+warning 告知
SUBAGENT_MODEL_KEYS = frozenset({"provider", "model"})  # model 允许字段白名单, 与 schema properties 同源

# —— 输出截断 {TOOL}_OUTLIMIT_* ——
# shell
SHELL_OUTLIMIT_STDOUT_MAX_CHARS: int = 10000          # 使用对象: execute_shell_command.py(shell 成功输出字符上限, 超则截断; 原50000→20000→10000) — 小欧-2026-10-27
SHELL_OUTLIMIT_STDERR_HEAD_CHARS: int = 400           # 使用对象: execute_shell_command.py(stderr 头尾截断的头部预算(行边界收口)) — 小欧-2026-11-27
SHELL_OUTLIMIT_STDERR_TAIL_CHARS: int = 1100          # 使用对象: execute_shell_command.py(stderr 头尾截断的尾部预算(异常类型/最终摘要在尾)) — 小欧-2026-11-27
SHELL_OUTLIMIT_STDERR_MAX_CHARS: int = SHELL_OUTLIMIT_STDERR_HEAD_CHARS + SHELL_OUTLIMIT_STDERR_TAIL_CHARS  # stderr 上限由头+尾预算派生(原2000), 改一处自动同步 — 小欧-2026-11-27
# shell 退出码含义单源(同步/后台共用): 失败时给 LLM 解释, 只认确定的常见码, 未收录的不猜 — 小欧-2026-11-21
EXIT_CODE_MEANING: dict = {
    1: "通用错误", 2: "命令语法错误", 3: "配置错误",
    5: "拒绝访问", 127: "命令未找到", 9009: "命令未找到(cmd)",
    3221225786: "程序被Ctrl+C中断(STATUS_CONTROL_C_EXIT)",
}
# xlsx
XLSX_OUTLIMIT_ROWS_MAX: int = 1000                    # 使用对象: read_xlsx.py(读取 Excel 行数上限, 超此截断)
XLSX_OUTLIMIT_CELL_CHARS: int = 500                   # 使用对象: read_xlsx.py(单格字符串字符上限, 超此截断)
# grep
GREP_OUTLIMIT_MATCHES_MAX: int = 2000                 # 使用对象: grep_file_content.py(匹配条目数上限, 超此截断)
GREP_OUTLIMIT_MATCH_CONTENT_CHARS: int = 1000         # 使用对象: grep_file_content.py(单条匹配 content/before/after 字符串字符上限, 超此截断)
GREP_OUTLIMIT_MATCHED_CHARS: int = 500                # 使用对象: grep_file_content.py(单条匹配 matched 字符串字符上限, 超此截断; matched 只是关键词, 500 足够)
# 2026-11-14 小欧 - 单次正则匹配超时(秒): re 引擎对灾难回溯正则无保护(8100假死事故实证: 单行回溯50.9s+),
#   grep 匹配引擎换 regex 库(已装)后每次 finditer 传 timeout, 超时置截断; 值取5s, 正常行匹配毫秒级
GREP_INPUT_MATCH_TIMEOUT_SECONDS: int = 5             # 使用对象: grep_file_content.py(regex.finditer 每次调用超时)
# network
FETCHPAGE_OUTLIMIT_BODY_BYTES: int = 2 * 1024 * 1024 # 使用对象: fetch_webpage.py(流式读取正文上限, 超则截断)
HTTPGET_OUTLIMIT_JSON_PREVIEW_BYTES: int = 500 * 1024   # 使用对象: http_request.py(JSON body 预览截断; 原2MB, 500KB够看结构)
HTTPGET_OUTLIMIT_DATA_PREVIEW_CHARS: int = 50 * 1024        # 使用对象: http_request.py(data内联预览字符上限; 原200KB, 50KB够看)
# document/text
READ_OUTLIMIT_CHARS: int = 200 * 1024             # 使用对象: read_text_file.py(文本内容字符上限, 超则截断; 原500KB, 200KB够读)
READ_INPUT_MAX_BYTES: int = 5 * 1024 * 1024      # 使用对象: read_text_file.py(读进内存的字节上限, 超则按字节截断)
# 2026-10-21 小欧 - write 工具的**旧内容预读**上限：原实现为算 diff 整读旧文件
#   （几百 MB 文件直接 OOM）。旧内容只用于生成 diff（is_unchanged 走哈希缓存，不需要它），
#   故超过此上限就不读旧内容 → 不出 diff（写入本身是流式的，不受影响）。
WRITE_INPUT_MAX_BYTES: int = 10 * 1024 * 1024    # 使用对象: write_text_file.py(预读旧内容做 diff 的字节上限, 超则跳过 diff)
READ_DOCX_OUTLIMIT_CHARS: int = 200 * 1024            # 使用对象: read_docx.py(DOCX文本字符上限, 超则截断; 原500KB, 200KB够读)
READ_PPTX_OUTLIMIT_CHARS: int = 200 * 1024            # 使用对象: read_pptx.py(PPTX全部幻灯片文本字符上限, 超则截断; 原500KB, 200KB够读)
# document
READ_PDF_OUTLIMIT_DEFAULT_PAGES: int = 200            # 使用对象: read_pdf.py(未传page时的默认读取页数, 超则截断)
# sql
EXECUTE_SQL_OUTPARM_LIMIT_SQL: int = 100              # 使用对象: execute_sql.py(SQL params/target 预览截断, 主函数入口统一截断)
QUERY_SQL_OUTPARM_LIMIT_SQL: int = 100                # 使用对象: query_sql.py(SQL params/target 预览截断, 主函数入口统一截断)
# network
SEARCH_WEB_OUTPARM_LIMIT_RAW: int = 200               # 使用对象: search_web.py(raw_text/str(e)日志/error截断)
SEARCH_WEB_MCP_MAX_BYTES: int = 256 * 1024            # 使用对象: mcp_client.py(search_web/fetch_webpage 的 MCP 响应体字节上限, 超则记上游响应坏并降级)
SEARCH_WEB_TIMEOUT_DEFAULT: int = 90                  # 使用对象: search_web.py/network_schema.py(链级共享预算默认秒: exa20+tavily15+parallel20+tinyfish10+firecrawl10+bing15=90s 最坏链)
SEARCH_PARALLEL_WIDTH: int = 3                         # 使用对象: search_web.py(并行宽度=取链头前N家, 代码常量不进LLM schema — [58]§3.3)
FETCH_WEBPAGE_OUTPARM_LIMIT_DESC: int = 300            # 使用对象: fetch_webpage.py(metadata描述字段截断)
# chart/data
GENERATE_CHART_OUTPARM_LIMIT_DATA: int = 200           # 使用对象: generate_chart.py(chart data params/detail 预览截断)
FILTER_DATA_OUTPARM_LIMIT_CONDITIONS: int = 200        # 使用对象: filter_data.py(conditions params 预览截断)
# db schema / timer (preview count)
GET_DB_SCHEMA_OUTPARM_LIMIT_TABLES: int = 5            # 使用对象: get_db_schema.py(metrics表名预览数量)
TIMER_LIST_OUTPARM_LIMIT_TIMER_IDS: int = 5            # 使用对象: timer_list.py(params timer_id 预览数量)
# fundamental
SEND_NOTIFICATION_OUTPARM_LIMIT_MSG: int = 50          # 使用对象: send_notification.py(message params预览截断)
# llm 日志(2026-10-06 小欧 新增)
RESPONSE_PREVIEW_LIMIT_CHARS: int = 2000               # 使用对象: llm_response_builder.py(log_llm_response 的 response_content 预览截断; raw_response 全量不截)
# shell
EXECUTE_SHELL_OUTPARM_LIMIT_CMD: int = 130             # 使用对象: execute_shell_command.py(cmd_short掐中保尾截断总预算=头110+尾20)
# file/internal
WRITE_INER_PREVIEW_CHARS: int = 50                 # 使用对象: write_text_file.py(文首文末预览字符数)
# 2026-12-06 小欧 - 删除 READ_INER_CJK_SAMPLE: CJK 采样随本地乱码检测一并删除(判定已收敛到 text_encoding 单源), 全仓零引用
# fundamental/internal
TOOL_SEARCH_INER_RESULTS_TOP: int = 10                 # 使用对象: tool_search.py(搜索结果top N)
# network/internal
SEARCH_WEB_INER_HTML_PARSE: int = 3000                 # 使用对象: search_web.py(Bing HTML解析片段限制)
# sql/internal
QUERY_SQL_INER_LOG_SQL: int = 50                       # 使用对象: query_sql.py(logger SQL截断)
# file/edit
EDIT_OUTPARM_LIMIT_OLD: int = 80                   # 使用对象: edit_text_file.py(old_string params/detail统一截断)
EDIT_OUTPARM_LIMIT_NEW: int = 50                   # 使用对象: edit_text_file.py(new_string params统一截断)
EDIT_OUTPARM_LIMIT_SAFETY: int = 200               # 使用对象: edit_text_file.py(safety_hint hint统一截断)

# ============================================================
# 🕐 6. 文件工具配置（FILE_OPERATION_TOOLS / BINARY / SKIP_DIRS）— 【工具层】
#     从 file_tools.py / BINARY_EXTENSIONS / SKIP_DIRS 迁移。
#     文件工具运行时的参数，仅工具代码使用。
# ============================================================

FILE_OPERATION_TOOLS: set[str] = {  # 【tool 级】使用对象: 文件操作类工具集合(安全/分批判定)
    "read", "write", "edit",
    "move", "copy", "delete", "rename",
    "compress", "extract",
    "MultiEdit",  # 2026-12-08 小欧 - 同批冲突检测: files[].path 须参与 _has_conflict 并组
    # office 8工具(读写) — 小欧 2026-08-13: 与文本文件工具同机制参与路径冲突检测, 消除并行读写竞态
    "read_xlsx", "read_docx", "read_pdf", "read_pptx",
    "write_xlsx", "write_docx", "write_pdf", "write_pptx",
}

# 2026-09-16 小欧 问题A修复: 非文件信任域工具 — 共同特征 = schema参数名path + needs_confirmation=True +
#   不在 FILE_OPERATION_TOOLS, 信任路径不能做文件系统 resolve。registry_read 只读不确认不入(与其他
#   确认工具同源, YAGNI)。单一来源: trust.extract_trust_path / trust_db.norm_trust_path
#   (落库·查询·撤销三方单一入口, storage 撤销侧复用) — 小欧-2026-09-16
NON_FILE_TRUST_TOOLS: set[str] = {
    "registry_write", "registry_delete",
    "execute_sql",
}
# 2026-08-13 - 小欧 - 扩展纳入8个office读写工具(北京老陈驱动):
#   原集合仅文本文件工具, 致 action_handler 冲突检测对同路径 write_xlsx+read_xlsx 误判无冲突→并行→read 先跑报"路径不存在"
#   (实测 LLM 并行调用=7: write 67ms后 read 2ms失败, 重试成功);
#   并入后与文本工具同机制: 同路径写+读/写×2 并组串行, 读×2/不同路径仍并行, 无性能退化

# 注: LISTDIR_PAGE_SIZE(原 listdir 分页每页条目数) 已作废删除: Tool 层条数截断违规, 改由 Format 层 OBS_LISTDIR_* 行×列收口; listdir 有 offset 可翻页, 显示域截断可恢复(区别于 read_xlsx 无offset)
# 注: FIND_PAGE_SIZE/READ_FILE_DEFAULT_LIMIT 依门限复查(2026-07-20)删除: 全代码检索仅定义处存在, 无任何工具引用(僵尸常量);
#      find 分页已由 OBS_FIND_MAX_ROWS 取代、file 读取默认行数已由 INER_READ_READ_SIZE/INER_EDIT_READ_SIZE 取代, 二者均不再使用

# 二进制文件扩展名 — 小健 2026-06-24 更新：补充媒体扩展名
BINARY_EXTENSIONS: set[str] = {
    '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.ico', '.tiff', '.tif', '.svg',
    '.heic', '.heif',
    '.mp3', '.mp4', '.wav', '.avi', '.mkv', '.mov', '.wmv', '.flv', '.m4a', '.ogg',
    '.flac', '.aac', '.wma', '.mid', '.midi', '.webm',
    '.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz', '.tar.gz', '.tar.bz2',
    '.exe', '.msi', '.dll', '.so', '.dylib',
    '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.pdf',
    '.odt', '.ods', '.odp', '.rtf',
}  # 【tool 级】使用对象: 文本工具(read/write/edit)拒绝二进制文件扩展名集合

SKIP_DIRS: frozenset[str] = frozenset({
    'node_modules', 'bower_components',
    '.git', '.svn', '.hg', '__pycache__',
    '.next', '.nuxt', 'dist', 'build', 'target', 'out',
    'vendor', '.venv', 'venv', '.env', 'env',
    '.idea', '.vscode', '.yarn', '.pnp', 'coverage',
    '.terraform', '.serverless',
    '.ruff_cache', '.pytest_cache', '.mypy_cache',
})  # 【tool 级】使用对象: grep/list_directory/find 遍历时跳过目录集合 — 小欧 2026-07-19

# 改名虚拟环境目录前缀(.venv-kb/.venv39 等, 精确名单覆盖不到): 按前缀剪枝 — 小欧 2026-12-09
SKIP_DIR_PREFIXES: tuple[str, ...] = (".venv-",)


def is_skip_dir(name: str) -> bool:
    """目录名是否在遍历跳过名单内(精确名单 + 改名 venv 前缀) — 小欧 2026-12-09"""
    return name in SKIP_DIRS or name.startswith(SKIP_DIR_PREFIXES)

# ============================================================
# 🕐 7. 工具注册模块映射(从 lazy_loader.py 迁移) — 【工具层】
# ============================================================

# 2026-10-02 小欧 - 工具归类覆盖单一真相源: 各 register 模块从本表取 category, 不另写覆盖字典
#   sysinfo/which 已整体迁入 system/ 不在本表; 删工具或改归属只改这一处。 — 小欧-2026-10-02
TOOL_CATEGORY_OVERRIDE: dict[str, ToolCategory] = {
    # FILE → DOCUMENT: 解压/压缩/媒体读取归文档处理
    "extract": ToolCategory.DOCUMENT,
    "compress": ToolCategory.DOCUMENT,
    "readmedia": ToolCategory.DOCUMENT,
    # NETWORK → FUNDAMENTAL: 属基础信息获取
    "searchweb": ToolCategory.FUNDAMENTAL,
    "fetchpage": ToolCategory.FUNDAMENTAL,
}

CATEGORY_MODULES: dict[str, tuple[str, str]] = {  # 【tool 级】使用对象: ToolRegistry 各分类→注册函数模块映射
    "file": ("app.tools.file", "_register_file_tools"),
    "network": ("app.tools.network", "_register_network_tools"),
    "system": ("app.tools.system", "_register_system_tools"),
    "desktop": ("app.tools.desktop", "_register_desktop_tools"),
    "document": ("app.tools.document", "_register_document_tools"),
    "dataanalysis": ("app.tools.dataanalysis", "_register_dataanalysis_tools"),
    "fundamental": ("app.tools.fundamental", "_register_fundamental_tools"),
    "win_registry": ("app.tools.win_registry", "_register_registry_tools"),
    "timer": ("app.tools.timer", "_register_timer_tools"),
    "agent": ("app.tools.agent", "_register_agent_tools"),
    # 2026-11-20 小欧 - 媒体生成工具分类(生成图像/生成视频): 走 generation 端点产出多媒体
    "media": ("app.tools.media", "_register_media_tools"),
}

# ============================================================
# 🕐 8. 注册表工具映射(从 reg_tools.py 迁移) — 【工具层】
# ============================================================

# 【tool 级】使用对象: win_registry 注册表 hive 名称映射
HIVE_MAP: dict[str, str] = {
    "HKCU": "HKEY_CURRENT_USER",
    "HKLM": "HKEY_LOCAL_MACHINE",
    "HKCR": "HKEY_CLASSES_ROOT",
    "HKU": "HKEY_USERS",
    "HKCC": "HKEY_CURRENT_CONFIG",
}

# ============================================================
# 🕐 9. 工具内容质量(从 content_quality.py 迁移) — 【工具层】
# ============================================================

SELF_REF_KEYWORDS: list[str] = [  # 【tool 级】使用对象: content_quality 自检词关键词集合
    '已成功', '需要继续', '现在需要', '接下来将', '按照要求',
    '继续创建', '已完成', '已创建', '写入成功', '已经写入',
    '已成功创建', '内容已写入', '成功写入', '已成功写入',
    '现在应该', '接下来需要', '需要先', '然后需要',
]

CODE_EXTENSIONS: set[str] = {'.py', '.js', '.ts', '.java', '.go', '.c', '.cpp', '.rs', '.rb', '.swift', '.kt', '.scala'}  # 【tool 级】使用对象: content_quality/代码类工具判定代码文件扩展名
DOC_EXTENSIONS: set[str] = {'.txt', '.md', '.doc', '.docx', '.csv', '.log', '.ini', '.cfg', '.yml', '.yaml', '.json', '.xml', '.html', '.htm', '.css', '.scss', '.less'}  # 【tool 级】使用对象: 文档类工具判定文档扩展名

SELF_REF_THRESHOLD_NORMAL: float = 0.6       # 【tool 级】使用对象: content_quality 自检词比例阈值(正常文本)
SELF_REF_THRESHOLD_SHORT: float = 0.4         # 【tool 级】使用对象: content_quality 自检词比例阈值(短文本)
SHORT_CONTENT_LENGTH: int = 50                 # 【tool 级】使用对象: content_quality 短文本判定长度

# ============================================================
# 🕐 10. 工具日期/哈希辅助(从 date_helper/hash_helper 迁移) — 【工具层】
# ============================================================

QINGMING_DATES: dict[int, tuple[int, int]] = {  # 【tool 级】使用对象: 节日/日期相关工具判定清明日期
    2024: (4, 4), 2025: (4, 4), 2026: (4, 5),
    2027: (4, 5), 2028: (4, 4), 2029: (4, 5), 2030: (4, 5),
    2031: (4, 5), 2032: (4, 4), 2033: (4, 4), 2034: (4, 5), 2035: (4, 5),
}

from app.constants import SUPPORTED_ALGORITHMS  # noqa: F401  迁入 constants.py, 此处 re-export — 小沈 2026-08-13

# ============================================================
# 🕐 11. 工具重试配置(从 tool_config.py 迁移 + HTTP 可重试状态码归并) — 【工具层】
#    工具重试引擎（ToolRetryEngine）运行时参数。
#     与系统层的 LLM 熔断/重试策略完全分开。
#     含 TOOL_RETRYABLE_HTTP_CODES（原网络常量段）和 TOOL_RETRY_CONFIG（原per-tool配置段）
# ============================================================

TOOL_RETRY_BACKOFF: dict[str, float] = {  # 【tool 级】使用对象: ToolRetryEngine 重试退避系数(秒)
    "default": 2.0,
}

# 工具层 HTTP 可重试状态码 — 从网络常量段归并至此
TOOL_RETRYABLE_HTTP_CODES: set[int] = {429, 500, 502, 503, 504}  # 【tool 级】使用对象: httpget 等 network 工具判断是否抛异常给 ToolRetryEngine 重试

# 工具层 per-tool 重试配置 — 从网络常量段+tool_retry_engine.py 迁入
# 不在字典中的 tool → max_retries=0（不重试）
# 格式: {tool名: {"max_retries": int, "retryable": list[str]}}
# retryable 列表中的字符串必须与 ToolErrorCategory.value 完全匹配
# 2026-10-09 - 小欧 - 北京老陈「timeout 不能重试」: 5个工具的 retryable 全部移除 "timeout"。
#   理由: 超时意味着资源已耗尽 30~600 秒，再重试一次只是让用户多等一轮同样的失败。
#   保留 connect/network/protocol —— 瞬时网络故障重试廉价且高收益(与超时性质不同)。
#   接受的代价(北京老陈已确认): ping_port 遇瞬时网络抖动将直接失败，以鲁棒性换响应速度。
#   2026-11-23 小欧 - searchweb 移出本表: 搜索链在工具内部已完成三级降级(parallel→exa→bing),
#     外部重试意味着再跑一整条链(最坏 +80s)且重复消耗上游配额; 移出后 max_retries=0, 保险丝=inner+BUFFER。
#   ★ 注意: 删本表不等于删干净 —— tool_retry_engine._struct_error_category 有 message 关键词兜底，
#     错误串含 "timeout"/"timed out"/"time out" 即判 ToolErrorCategory.TIMEOUT(不受本表控制)。
#     该通道保留符合原意图(TIMEOUT 即不重试), 但需留痕免得后人误以为删表即全清。
TOOL_RETRY_CONFIG: dict[str, dict] = {
    "httpget": {"max_retries": 2, "retryable": ["connect", "network", "protocol"]},
    "download": {"max_retries": 2, "retryable": ["connect", "network", "protocol"]},
    "fetchpage": {"max_retries": 2, "retryable": ["connect", "network", "protocol"]},
    "ping_port": {"max_retries": 2, "retryable": ["connect"]},
    # 2026-11-20 小欧 - 生成图像/生成视频不重试: 生成端点每次调用都产生费用, 重试会重复提交重复扣费
    "generate_image": {"max_retries": 0, "retryable": []},
    "generate_video": {"max_retries": 0, "retryable": []},
}  # 【tool 级】使用对象: ToolRetryEngine per-tool 重试参数

# 工具层错误码(从 constants.py 迁入) — 小欧 2026-06-30
# 使用对象: 各工具 build_error/build_warning 返回码(用途明确, 本组 ERR_* 不再逐条标注使用对象)
# 用途：ToolRetryEngine 构建重试耗尽错误返回。
ERR_TOOL_NOT_FOUND = "ERR_TOOL_NOT_FOUND"
ERR_MISSING_PARAM = "ERR_MISSING_PARAM"
ERR_INVALID_PARAMS = "ERR_INVALID_PARAMS"
ERR_UNKNOWN = "ERR_UNKNOWN"

# 2026-10-19 - 小欧 - 缺库错误码 ERR_MISSING_DEPENDENCY: 与"工具未注册/参数非法"区分开,
#   LLM 据此判断该装库还是换工具。只留错误码(常量归本文件), 构造函数 build_missing_dep_error
#   住 tool_response.py 与 build_error/build_warning 同居 —— 本文件只放常量, 不放逻辑函数。
ERR_MISSING_DEPENDENCY = "ERR_MISSING_DEPENDENCY"

# ============================================================
# 🕐 12. 系统敏感路径黑名单常量 — Safety层(path_classify_category.classify_forbidden_path)消费
# ============================================================

FORBIDDEN_PATHS_EXACT: set[str] = {  # 【tool 级】使用对象: 文件安全禁用路径(精确匹配)
    "/etc/shadow",
    "/etc/sudoers",
}

FORBIDDEN_PATHS_PREFIX: set[str] = {  # 【tool 级】使用对象: 文件安全禁用路径(前缀匹配)
    "/proc",
    "/sys",
}

FORBIDDEN_PATHS_WINDOWS_REL_EXACT: set[str] = {  # 【tool 级】使用对象: Windows 禁用路径(精确匹配)(相对段, 无盘符)
    # 2026-10-06 小欧 - 相对段改为与盘符无关, 运行时由 path_safe_check 前置真实盘符
    r"\Windows",
    r"\Program Files",
    r"\Program Files (x86)",
    r"\Windows\System32\config\SAM",
    r"\Windows\System32\config\SYSTEM",
    r"\Windows\System32\config\SECURITY",
    r"\Windows\System32\config\SOFTWARE",
    r"\Windows\System32\config\DEFAULT",
}

FORBIDDEN_PATHS_WINDOWS_REL_PREFIX: set[str] = {  # 【tool 级】使用对象: Windows 禁用路径(前缀匹配)(相对段)
    # 2026-10-06 小欧 - 同上
    r"\Windows\System32\config",
    r"\Windows\WinSxS",
}

# 2026-10-14 小欧 - SYSTEM_PROTECTED_DIR_NAMES 已迁 app/utils/path_utils.py
#   (纯路径工具函数, 独立到 utils); 本模块不再持有, 消费方一律从 utils import。


# ============================================================
# 🕐 13. 工具错误码(从 constants.py 整节迁入) — 小欧 2026-06-30
#     命名规范: ERR_{MODULE}_{PROBLEM}
#     MODULE: DOC/FILE/SHELL/META/SYSTEM/DESKTOP/NETWORK/DB/REG/TIMER/TASK/WIN/SYS_ENV/SYS_REG
#     所有工具返回的错误码统一定义在此,消除散落和命名不一致
# ============================================================

# --- 文件操作类 ---
ERR_FILE_READ_FAILED = "ERR_FILE_READ_FAILED"
ERR_FILE_WRITE_FAILED = "ERR_FILE_WRITE_FAILED"
ERR_FILE_REPLACE_FAILED = "ERR_FILE_REPLACE_FAILED"
ERR_FILE_SEARCH_FAILED = "ERR_FILE_SEARCH_FAILED"
ERR_FILE_RENAME_FAILED = "ERR_FILE_RENAME_FAILED"

# --- Shell/命令执行类 ---
ERR_SHELL_TIMEOUT = "ERR_SHELL_TIMEOUT"
ERR_SHELL_COMMAND_NOT_FOUND = "ERR_SHELL_COMMAND_NOT_FOUND"
ERR_SHELL_EXEC = "ERR_SHELL_EXEC"
ERR_SHELL_FIND_COMMAND = "ERR_SHELL_FIND_COMMAND"
ERR_SHELL_INJECTION = "ERR_SHELL_INJECTION"
ERR_SHELL_EXCEPTION = "ERR_SHELL_EXCEPTION"

# --- 参数/输入校验类 ---
ERR_PARAM_INVALID = "ERR_PARAM_INVALID"
ERR_PARAMETER_INVALID = "ERR_PARAMETER_INVALID"
ERR_PARAMETER_EMPTY = "ERR_PARAMETER_EMPTY"

# --- Meta/任务/时间类 ---
ERR_TASK_CREATE = "ERR_TASK_CREATE"
ERR_TASK_DELETE = "ERR_TASK_DELETE"
ERR_TASK_EMPTY = "ERR_TASK_EMPTY"
ERR_TASK_LIST = "ERR_TASK_LIST"
ERR_TASK_NOT_FOUND = "ERR_TASK_NOT_FOUND"
ERR_TIMER_SET = "ERR_TIMER_SET"
ERR_TIMER_CLEAR = "ERR_TIMER_CLEAR"
ERR_TIMER_LIST = "ERR_TIMER_LIST"
ERR_TIME_ADD = "ERR_TIME_ADD"
ERR_TIME_DATE = "ERR_TIME_DATE"
ERR_TIME_DIFF = "ERR_TIME_DIFF"
ERR_TIME_NOW = "ERR_TIME_NOW"
ERR_QUESTION = "ERR_QUESTION"
ERR_SCHEDULE = "ERR_SCHEDULE"
# 2026-11-28 小欧 - 委托工具错误码，与 question/schedule 同属 AGENT 注册域，三态出口 status.code 复用
ERR_DELEGATE = "ERR_DELEGATE"
ERR_PERMISSION_DENIED = "ERR_PERMISSION_DENIED"  # 2026-11-29 小欧 - 子智能体权限ruleset拒绝，与委托工具同域
ERR_SAFETY_INTERCEPTED = "ERR_SAFETY_INTERCEPTED"  # 2026-12-12 小欧 - 安全门拦截合成结果(编排层体外构建llm_data), 与权限拒绝分开供程序分类
ERR_OUTPUT_TRUNCATED = "ERR_OUTPUT_TRUNCATED"  # 2026-12-12 小欧 - LLM输出截断合成结果(编排层体外构建llm_data), 真因在status.detail
# 2026-11-30 小欧 - 记忆工具错误码，与 question/schedule/delegate 同属 AGENT 注册域
ERR_MEMORY_SEARCH = "ERR_MEMORY_SEARCH"
ERR_MEMORY_CREATE = "ERR_MEMORY_CREATE"

# --- 网络/URL类 ---
ERR_INVALID_URL = "ERR_INVALID_URL"
ERR_NETWORK_TIMEOUT = "ERR_NETWORK_TIMEOUT"

# --- 系统/进程/服务类 ---
ERR_SYSTEM_TIMEOUT = "ERR_SYSTEM_TIMEOUT"
ERR_SYSTEM_INFO = "ERR_SYSTEM_INFO"
ERR_SYSTEM_EVENT_LOG = "ERR_SYSTEM_EVENT_LOG"

# --- 系统环境变量/注册表类 ---
ERR_REG_READ_FAILED = "ERR_REG_READ_FAILED"
ERR_REG_WRITE_FAILED = "ERR_REG_WRITE_FAILED"
ERR_REG_DELETE_FAILED = "ERR_REG_DELETE_FAILED"

# --- 桌面/GUI类 ---
ERR_FOCUS_WINDOW = "ERR_FOCUS_WINDOW"
ERR_WINDOW_LIST = "ERR_WINDOW_LIST"
ERR_WINDOW_NOT_FOUND = "ERR_WINDOW_NOT_FOUND"
ERR_WINDOW_RESIZE = "ERR_WINDOW_RESIZE"
ERR_WINDOW_SET_STATE = "ERR_WINDOW_SET_STATE"
ERR_SCREENSHOT = "ERR_SCREENSHOT"
ERR_SCREEN_SNAPSHOT = "ERR_SCREEN_SNAPSHOT"

# --- 数据库/SQL类 ---
ERR_SQL_EXEC = "ERR_SQL_EXEC"
ERR_DB_CONNECTION = "ERR_DB_CONNECTION"

# --- 数据格式解析类 ---
ERR_WRITE_DOCX = "ERR_WRITE_DOCX"
ERR_WRITE_XLSX = "ERR_WRITE_XLSX"
ERR_WRITE_PDF = "ERR_WRITE_PDF"

# --- 数据分析类 ---
ERR_SCHEMA_FAILED = "ERR_SCHEMA_FAILED"
ERR_FILTER_INVALID = "ERR_FILTER_INVALID"

# --- 其他 ---
ERR_INVALID_ACTION = "ERR_INVALID_ACTION"
ERR_INVALID_MODE = "ERR_INVALID_MODE"

# --- 迁移自动补充 ---
ERR_DESKTOP_CLIPBOARD = "ERR_DESKTOP_CLIPBOARD"
ERR_DESKTOP_GET_MOUSE_POSITION = "ERR_DESKTOP_GET_MOUSE_POSITION"
ERR_DESKTOP_GET_WINDOW_INFO = "ERR_DESKTOP_GET_WINDOW_INFO"
ERR_DESKTOP_MOUSE_CLICK = "ERR_DESKTOP_MOUSE_CLICK"
ERR_DESKTOP_MOUSE_MOVE = "ERR_DESKTOP_MOUSE_MOVE"
ERR_DESKTOP_MOUSE_SCROLL = "ERR_DESKTOP_MOUSE_SCROLL"
ERR_DESKTOP_NOTIFICATION = "ERR_DESKTOP_NOTIFICATION"
ERR_DESKTOP_PLATFORM_NOT_SUPPORTED = "ERR_DESKTOP_PLATFORM_NOT_SUPPORTED"
ERR_DOC_ANALYZE_DATA = "ERR_DOC_ANALYZE_DATA"
ERR_DOC_CHART_GENERATE = "ERR_DOC_CHART_GENERATE"
ERR_DOC_DB_TABLE_NOT_FOUND = "ERR_DOC_DB_TABLE_NOT_FOUND"
ERR_DOC_NO_OPENPYXL = "ERR_DOC_NO_OPENPYXL"
ERR_DOC_NO_PPTX = "ERR_DOC_NO_PPTX"
ERR_DOC_QUERY_EMPTY = "ERR_DOC_QUERY_EMPTY"
ERR_DOC_READ_DOCX = "ERR_DOC_READ_DOCX"
ERR_DOC_READ_PDF = "ERR_DOC_READ_PDF"
ERR_DOC_READ_PPTX = "ERR_DOC_READ_PPTX"
ERR_DOC_READ_XLSX = "ERR_DOC_READ_XLSX"
ERR_DOC_WRITE_PPTX = "ERR_DOC_WRITE_PPTX"
ERR_FILE_COMPRESS_FAILED = "ERR_FILE_COMPRESS_FAILED"
ERR_FILE_CONTENT_SEARCH_FAILED = "ERR_FILE_CONTENT_SEARCH_FAILED"
ERR_FILE_COPY_FAILED = "ERR_FILE_COPY_FAILED"
ERR_FILE_DELETE_FAILED = "ERR_FILE_DELETE_FAILED"
ERR_FILE_EDIT_FAILED = "ERR_FILE_EDIT_FAILED"
ERR_FILE_EXTRACT = "ERR_FILE_EXTRACT"
ERR_FILE_LIST_DIR_FAILED = "ERR_FILE_LIST_DIR_FAILED"
ERR_FILE_MOVE_FAILED = "ERR_FILE_MOVE_FAILED"
ERR_KEYBOARD_SHORTCUT = "ERR_KEYBOARD_SHORTCUT"
ERR_KEYBOARD_TYPE = "ERR_KEYBOARD_TYPE"
ERR_KEY_COMBO = "ERR_KEY_COMBO"
ERR_NETWORK_CONNECTION_ERROR = "ERR_NETWORK_CONNECTION_ERROR"
ERR_NETWORK_CREATE_DIR = "ERR_NETWORK_CREATE_DIR"
ERR_NETWORK_DNS_ERROR = "ERR_NETWORK_DNS_ERROR"
ERR_NETWORK_DOWN = "ERR_NETWORK_DOWN"
ERR_NETWORK_HTTP_ERROR = "ERR_NETWORK_HTTP_ERROR"
ERR_NETWORK_INVALID_HOST = "ERR_NETWORK_INVALID_HOST"
ERR_NETWORK_INVALID_PARAM = "ERR_NETWORK_INVALID_PARAM"
ERR_NETWORK_INVALID_PATH = "ERR_NETWORK_INVALID_PATH"
ERR_NETWORK_INVALID_PORT = "ERR_NETWORK_INVALID_PORT"
ERR_NETWORK_JS_RENDER = "ERR_NETWORK_JS_RENDER"
ERR_NETWORK_REQUEST_ERROR = "ERR_NETWORK_REQUEST_ERROR"
ERR_NETWORK_WRITE_FILE = "ERR_NETWORK_WRITE_FILE"
ERR_NET_UNKNOWN = "ERR_NET_UNKNOWN"
# 2026-11-23 小欧 - 网络检索调度底座分类码单一真源(app/tools/network/net_backend.py 消费):
#   六类=上游对请求的意见(BAD_INPUT/NOT_FOUND 命中即停, 其余冷却后换家);
#   NETWORK=本地网络不可达(不冷却, 直接换家, 与"上游坏了"区分); INTERNAL=本侧代码缺陷(不冷却, 不掩盖)
ERR_NET_BAD_INPUT = "ERR_NET_BAD_INPUT"
ERR_NET_NOT_FOUND = "ERR_NET_NOT_FOUND"
ERR_NET_RATE_LIMITED = "ERR_NET_RATE_LIMITED"
ERR_NET_NEED_SETUP = "ERR_NET_NEED_SETUP"
ERR_NET_UPSTREAM_BROKEN = "ERR_NET_UPSTREAM_BROKEN"
ERR_NET_TIMEOUT = "ERR_NET_TIMEOUT"
ERR_NET_NETWORK = "ERR_NET_NETWORK"
ERR_NET_INTERNAL = "ERR_NET_INTERNAL"
ERR_NO_PYAUTOGUI = "ERR_NO_PYAUTOGUI"

# --- 迁移自动补充 ---
ERR_NO_WIN10TOAST = "ERR_NO_WIN10TOAST"
ERR_NO_WIN32GUI = "ERR_NO_WIN32GUI"

# ============================================================
# 🕐 14. 工具层浏览器 User-Agent — 【工具层】
# ============================================================

TOOL_BROWSER_UA: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"  # 【tool 级】使用对象: network 工具(fetch_webpage 等) HTTP 请求 User-Agent


# ============================================================
# 🕐 15. 路径与工具分类表 — 【工具层】（自 path_safe_check / trust 收编）
# ============================================================
# 落点判据: 四表全是「工具分类知识」, 与本文件既有 FILE_OPERATION_TOOLS 同域。
# 否决放 shell 词表: 命令词表归 shell_static_guard, 混住会让两种判据互相污染。
# 迁移说明: 原散在 path_safe_check(3 表) 与 trust(1 表), 名单与判定解耦, 判定方只 import 名单。

# 2026-10-15 小欧 - PATH_CATEGORIES 已删除。
#   原因: 通道分发改用 ToolMetadata.action_kind 单判据后全仓零消费(实测), 属 YAGNI。


# 只读工具集合 已于 2026-10-15 删除 — 小欧
#   原因: 与 PATH_ACTION_KINDS 的 "read" 项**完全相同**(实测差集为空), 且生产零消费
#        (通道分发改用 action_kind 单判据后无任何引用方)。两表并存 = 改一处漏一处(DRY)。


# ====================================================================
# 工具动作类型声明 —— 读 / 写 / 删 / 多动作 / 不涉及路径
# ====================================================================
# 2026-10-15 小欧 - 阶段三: 读写删三线静态化。
#
# 病根: path_check_entry 原先在运行时用 if 链猜动作类型
#   (READ_ONLY_TOOLS → read, name=="delete" → delete, 其余 → write),
#   猜测失败即退化成 write, 而 write 是最严档 —— 新工具漏声明会被按写处理(方向对,
#   但纯属侥幸); 更糟的是猜出来的值无法静态审计, 看代码看不出某个工具走哪条线。
#
# 改法: 动作类型改为**声明式单源**, 注册时由 registry 按工具名赋值到
#   ToolMetadata.action_kind, path_check_entry 直接读该字段, 不再推断。
#
# 取值:
#   "read"    只读          → read_path_check(禁区放行, 不弹授权)
#   "write"   写入或改写    → write_path_check
#   "delete"  删除          → delete_path_check(禁区硬拦, 永不授权)
#   "dual"   一调用含多动作 → dual_path_check 按参数分别归线
#
# 未在此表出现的工具取 ToolMetadata 默认值 "write"(fail-closed, 最严档)。
# 名单依据: 按各工具 input_schema.properties 是否含路径参数(path/dest 等)实测得出
#   (名单依据条款), 非按名称猜。2026-10-18 小欧 - PATH_PARAM_KEYS 常量已删除, 分类表本身不变。
# 2026-10-15 北京老陈改名: 原名 TOOL_ACTION_KINDS 谎称"所有工具分类",
#   实为路径检查分发档位(读/写/删/多路), 正名为 PATH_ACTION_KINDS(旧名不留壳)。
#   表中只收文件操作工具: 无路径参数的(如 calendar/timenow)不需声明(通道 A 零命中即放行);
#   registry_* 的 path 是注册表键, 豁免放 path_check_entry(与 bash 特判并列)。
# 2026-10-15 - 小欧 - 同批: query_sql/get_db_schema/analyze_data/filter_data 由 write 改 read(四者均无输出路径参数); edit 移出 dual 改走写线。
# 2026-10-16 - 小欧 - 老陈四表分立: 原单张 PATH_ACTION_KINDS 把读/写/删/双路径混在一个 dict,
#   审计时混作一坨且改一档易漏看另一档。现四档各自独立成表, 一档一表, 不混放。

# ── 只读(14 个): 只读文件/库, 走读线(读线契约=读无害处处放行, 敏感内容交 contentFilter) ──
READ_PATH_TOOLS = frozenset({
    "find", "grep", "listdir", "read",
    "read_docx", "read_pdf", "read_pptx",
    "read_xlsx", "readmedia", "tree",
    "query_sql", "get_db_schema",
    "analyze_data", "filter_data",
})

# ── 写入(10 个, 2026-10-18 小欧订正: generate_chart 移入双路径; 2026-12-08 小欧增 multi_edit 与 edit 同走写线): download 有 dest(下载落盘路径)属写入目标必须走写线 ──
WRITE_PATH_TOOLS = frozenset({
    "write", "edit", "write_docx", "write_pdf",
    "write_pptx", "write_xlsx",
    "execute_sql", "screen_capture",
    "download", "MultiEdit",
})

# ── 删除(1 个) ──
DELETE_PATH_TOOLS = frozenset({
    "delete",
})

# ── 双路径(6 个, 一调用内含多个路径动作, 源与目标各归其线) ──
#   copy/compress/extract: 源=读线+系统源外泄拦截, 目标=写线;
#   move: 源=删线, 目标=写线; rename: 源与目标=写线 — 2026-10-15 北京老陈(真分开)。
#   generate_chart: data(数据源, 可为文件路径)=读线, dest(出图路径)=写线 — 2026-10-18 北京老陈:
#     单线只承载单路径, 一调用含"数据源+出图"两路径者属双动作, 原误归 write 是归类错误。
#   (读线放行系统目录, 故纯数据源按读线判须另加系统源外泄拦截; 详见 DUAL_ACTION_PARAMS。)
DUAL_PATH_TOOLS = frozenset({
    "copy", "move", "compress", "extract", "rename",
    "generate_chart",
})

# 复合工具【参数 → 动作档位】声明(单一真源, 与 DUAL_PATH_TOOLS 同层):
#   一条调用内每个路径参数走哪条线(读/写/删), 供 dual_path_check 判定与 path_precheck 合法性初查共用。
#   2026-10-17 小欧 - 自 dual_path_check 上移(与 DUAL_PATH_TOOLS 同属"工具描述事实", 不再跨层分居)。
DUAL_ACTION_PARAMS: Dict[str, Dict[str, str]] = {
    "copy":     {"path": "read", "dest": "write"},
    "move":     {"path": "delete", "dest": "write"},
    "compress": {"path": "read", "dest": "write"},
    "extract":  {"path": "read", "dest": "write"},
    "rename":   {"path": "write", "dest": "write"},
    "generate_chart": {"data": "read", "dest": "write"},
}

# 路径工具白名单(单一真源): 仅此范围内工具进路径判定链 — 小欧 2026-10-17
# = 读/写/删/双路径四档并集 + bash; 非路径工具(registry_* 等)不在此, 天然不判路径。
PATH_TOOLS = READ_PATH_TOOLS | WRITE_PATH_TOOLS | DELETE_PATH_TOOLS | DUAL_PATH_TOOLS | {"bash"}

# 窗口类目标工具集合（冲突检测用）— 小欧 2026-08-11 修复A
# 窗口状态变更(restore/resize/focus)作用于同一窗口时非幂等, 同批并行会产生竞态
# 不含 window_info(只读枚举, 不改变窗口状态, 无竞态)。
# 迁自 trust.py — 小欧 2026-10-14
WINDOW_TARGET_TOOLS = {"window_focus", "window_resize", "set_window_state"}


# ====================================================================
# 16. 媒体生成工具常量 — 【工具层】（生成图像/生成视频默认模型与描述）— 小欧 2026-11-20
# ====================================================================
# 原散于 generate_image.py / generate_video.py / media_schema.py 的默认模型与提示串归位至此, 取值零变更。
MEDIA_DEFAULT_IMAGE_MODEL = "agnes-image-2.1-flash"  # 【tool 级】使用对象: generate_image 默认生成图像模型
MEDIA_DEFAULT_VIDEO_MODEL = "agnes-video-2.5-flash"  # 【tool 级】使用对象: generate_video 默认生成视频模型
# model 字段话术按工具拆开: 各自只列本模态模型, 避免生成图像工具里出现生成视频模型名诱导 LLM 传错 — 小欧-2026-11-20
MEDIA_IMAGE_MODEL_HINT = (  # 【tool 级】使用对象: GenerateImageInput.model 字段描述
    "生成图像模型名, 如 agnes-image-2.1-flash(须为已配置且声明图像输出的模型); 不填用默认 agnes-image-2.1-flash。不要传生成视频模型"
)
MEDIA_VIDEO_MODEL_HINT = (  # 【tool 级】使用对象: GenerateVideoInput.model 字段描述
    "生成视频模型名, 如 agnes-video-2.5-flash(须为已配置且声明视频输出的模型); 不填用默认 agnes-video-2.5-flash。不要传生成图像模型"
)
# 媒体工具错误码(单一真源, 供 generate_image/generate_video 的 llm_data.status.code 引用) — 小欧-2026-11-20
ERR_GENERATE_NO_CHANNEL = "ERR_GENERATE_NO_CHANNEL"  # 生成回调未注入
ERR_GENERATE_INCOMPLETE = "ERR_GENERATE_INCOMPLETE"  # 生成未完成(未定/队列/环境, settled=False → warning)
ERR_GENERATE_REJECTED = "ERR_GENERATE_REJECTED"  # 厂商确定拒绝(模型不存在/参数非法/鉴权/no_output, settled=True → error) — 小欧-2026-11-20
ERR_GENERATE_PERSIST_FAILED = "ERR_GENERATE_PERSIST_FAILED"  # 厂商已生成但 b64 落盘失败(本地产物丢失, → error) — 小欧-2026-11-21


# ====================================================================
# 17. 并行调度上限 — 【工具层】（单轮工具调用中的委托子智能体 数硬顶）— 小欧 2026-11-28
# ====================================================================
# 使用对象: tool_runner.execute_tools 计数并拒绝超出部分; 其它模块不得另定义同名常量。
MAX_PARALLEL_SUB_AGENTS: int = 6


# ====================================================================
# 18. multi_edit 入参闸门 — 【工具层】（schema/归一化/失败hint 单一真源）— 小欧 2026-12-08
# ====================================================================
# 使用对象: file_schema.MultiEditInput / multi_edit_text_file; 文件大小参考上限复用 EDIT_INPUT_MAX_BYTES(10MB, 本文件单一定义, 超则警告照常执行)。
# 入参不再设文件数/编辑数/总量硬闸: 入参已被 LLM 输出长度天然封顶, 超限裁剪或拒执行只会白费一次调用 — 小欧 2026-12-09
MULTI_EDIT_OUTLIMIT_FAILURES_MAX: int = 50            # failures 表输出截断条数(超出追加省略项, 哨兵计入上限内)
MULTI_EDIT_OUTLIMIT_REASON_MAX_CHARS: int = 500       # 单条 failure 原因输出截断上限
EDIT_MODES = ("once", "all", "before", "after")       # mode 枚举单一真源: EditInput.mode 以 Literal[*EDIT_MODES] 引用, multi_edit 运行时校验引用本常量
MULTI_EDIT_FILES_PARAM_DESC: str = (
    "文件数组(非空), 顶层唯一参数 files。每项为一个对象, 含三个字段: "
    "path(目标文件绝对路径, 必填, 仅文本文件)、"
    "encoding(该文件项内所有编辑共用的编码, 可选, 默认自动检测)、"
    "edits(编辑数组, 必填, 非空)。"
    "每条编辑为一个对象, 含四个字段: "
    "old_string(待替换/定位的旧文本, 必填且非空, 精确匹配含缩进和空格)、"
    "new_string(替换/插入的新文本, 可选默认空串; 空串表示删除匹配内容, before/after 时不可空; 只填纯新内容, 需要空行请在文本内自带, 行末换行由工具补齐(文件末尾除外))、"
    "mode(操作模式, 可选默认 once: once=只替换第一处匹配(多处时提示剩余未替换) / all=替换全部匹配 / "
    "before=在唯一锚点行前插入 / after=在唯一锚点行后插入; before/after 时 new_string 开头(after)/结尾(before)不要重复锚点整块)、"
    "ignore_case(是否忽略大小写, 可选默认 false)。"
)
MULTI_EDIT_EDIT_ITEM_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "old_string": {"type": "string", "minLength": 1, "description": "待替换/定位的旧文本, 精确匹配含缩进和空格"},
        "new_string": {"type": "string", "description": "替换/插入的新文本; 空串表示删除匹配内容(before/after不可空); 只填纯新内容, 需要空行请在文本内自带, 行末换行由工具补齐(文件末尾除外)"},
        "mode": {"type": "string", "enum": list(EDIT_MODES), "default": "once",
                 "description": "once=只替换第一处匹配(多处时提示剩余未替换) / all=替换全部匹配 / before=在唯一锚点行前插入 / after=在唯一锚点行后插入; before/after 时 new_string 开头(after)/结尾(before)不要重复锚点整块"},
        "ignore_case": {"type": "boolean", "default": False, "description": "是否忽略大小写"},
    },
    "required": ["old_string"],
    "additionalProperties": False,
}
MULTI_EDIT_FILE_ITEM_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "path": {"type": "string", "minLength": 1, "description": "目标文件绝对路径(仅文本文件)"},
        "encoding": {"type": "string", "description": "该文件项内所有编辑共用的编码, 默认自动检测"},
        "edits": {"type": "array", "items": MULTI_EDIT_EDIT_ITEM_SCHEMA,
                  "minItems": 1,
                  "description": "该文件的编辑列表"},
    },
    "required": ["path", "edits"],
    "additionalProperties": False,
}
# 允许的字段: 从 schema properties 派生(归一化拒未知字段用), 与 schema 同源不硬编码
MULTI_EDIT_FILE_KEYS = frozenset(MULTI_EDIT_FILE_ITEM_SCHEMA["properties"].keys())
MULTI_EDIT_EDIT_KEYS = frozenset(MULTI_EDIT_EDIT_ITEM_SCHEMA["properties"].keys())


