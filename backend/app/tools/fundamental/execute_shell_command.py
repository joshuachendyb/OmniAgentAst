# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - 删action.target(params承载目标)+document params file_path→path
# 编辑历史:
# 2026-07-15 - 小欧 - 常量归一化治理: shell 输出超长截断改引用 tool_constants.SHELL_OUTPUT_MAX_CHARS(30000→20000), 功能零退化
# 2026-07-20 - 小欧 - 门限治理: 删除 SHELL_OUTPUT_MAX_CHARS 头尾截断, stdout/stderr 原样全量返回(Tool输出零限制); 显示限量收口 observation_formatter 行×列(OBS_SHELL_MAX_ROWS/CHARS)
# 2026-07-20 - 小欧 - 门限复查: data 仅 {stdout,stderr}(returncode/shell_type/duration_ms 归 llm_data); observation_formatter 不再重复渲染 meta(shell_type/duration_ms/rc), 改由 _format_llm_data 在 llm_data 段统一呈现(退出码/耗时/shell类型), 严禁 data 详情与 llm_data 段重复显示; 仅渲染 stdout/stderr 原始输出 + 两态截断说明
# 2026-07-20 - 小欧 - 门限复查: cmd 分支补硬安全网(与 powershell 分支 safe_read_file 对称): 新增 _safe_truncate_output 对 proc.communicate() 内存输出超 SHELL_OUTLIMIT_RAW_BYTES 仅保留头尾各半, 防下游 OOM/序列化膨胀
# 2026-07-21 - 小欧 - PS版本检测: _translate_powershell_operators 改为无条件执行（删 not _PWSH_CACHE[0] 条件）
# 2026-07-23 - 小欧 - 新增 _truncate_shell_field
#         head-only+行边界截断(stdout=50000/stderr=20000);
#         tool_constants 新增 SHELL_OUTLIMIT_STDOUT_MAX_CHARS
#         /SHELL_OUTLIMIT_STDERR_MAX_CHARS;
#         formatter 读 _truncated 标记;
#         storage MAX_TOOL_RESULT_STR_LEN 提至100000;
# 2026-07-23 - 小欧 - BugFix: output_len 传原始截断前长度而非截断后长度, 避免 LLM 被误导
# 2026-07-23 - 小欧 - 删 _safe_truncate_output(10MB 字节截断多余), 改直接 _decode_text_only; 删 SHELL_OUTLIMIT_RAW_BYTES import; tool 层仅保留 _truncate_shell_field 50K/20K 唯一输出截断
# 2026-07-23 - 小欧 - ERR_SHELL_EXEC 退出码释义映射: stderr/stdout全空时返回"退出码127(命令未找到)"等释义, 非纯数字
# 2026-07-24 - 小欧 - BugFix:
#         _build_execute_shell_command_llm_data 重构:
#         问题: error分支summary直接嵌入完整_detail(可达20K stderr全文)
#             → LLM观察中"观察:"行与"错误:"行重复大段内容
#             warning分支hint硬编码为""，timeout的详细hint被静默丢失
#             三分支(提前返回)每次各自拼接param+调_build，代码冗余
#         修复:
#             删stdout_preview/stderr_preview两个参数(YAGNI，截断不在函数内做)
#             error分支summary改为从_detail取第一行截断60字符(不再嵌入完整detail)
#             error分支status.detail从stderr_preview[:200]改为_detail(完整detail)
#             warning分支status.hint从""改为透传hint参数(timeout hint不再丢失)
#             shell() phase5三分支合并为统一_exec_code+_detail+_hint变量+单次_build调用
#             timeout用ERR_SHELL_TIMEOUT错误码+full detail(含超时秒数)
#             stderr warning用_stderr_orig_len(截断前长度)替代stderr_str[:200]预览
#             error用完整stderr_str/stdout_str(截断后全文)替代stderr_str[:200]预览


# 2026-07-25 - 小欧 - 截断治理: cmd_short签名移至末尾(不破坏positional传参, 保持向后兼容); main函数入口构造cmd_short + 8处传参cmd_short=cmd_short;  45行cmd_short内部fallback保留
# 2026-07-25 - 小欧 - 修复bug×5:
#         fallback硬编码command[:35]/[-15:]/[:50]→改用EXECUTE_SHELL_OUTPARM_LIMIT_CMD常量
#         main缩写条件len>50→>_cmd_limit（防常量改后阈值不同步）
#         tail=15硬编码→模块级_SHELL_CMD_TAIL常量
#         head从原50(=命令总预览)修复为35(=50-15), 恢复35+15=50原内容预算(原main错误改为50+15=65超预算)
#         build函数cmd_short删fallback+加assert强制传参(禁止backward: 保留默认值""因Python参数顺序约束, assert拦截不传参旧调用)
# 2026-07-25 - 小欧 - summary去stderr关联: error分支summary不再嵌_err_summary, summary纯摘要不拖detail; 删truncate_summary import
# 2026-07-25 - 小欧 - cmd_short改keyword-only强制传参: 删`=""`默认值+`*,`分隔, Python解释器级别强制传参(禁止backward彻底贯彻); 删assert因不再需要
# 2026-07-26 - 小沈 - 报告: 新增_auto_fix_powershell_syntax自动修复块内.Property→$_.Property
# 2026-07-27 - 小欧 - CMD增强: _resolve_safe_cwd安全回退+tempdir保底; CMD分支poll loop代替communicate阻塞; taskkill /T /F杀进程树; 阶段标注【PS专属|CMD专属|通用】; _auto_fix_cmd_syntax修复$env:VAR→%VAR%; _sanitize_env过滤API key泄露子进程
# 2026-07-27 - 小欧 - Bugfix×5: _close_if_blocks嵌套花括号深度计数; warning分支detail字段逻辑取反; bat_path加引号防空格; _PWSH_CACHE死代码删除; 重复执行消除
# 2026-07-27 - 小欧 - 重构: _sanitize_env常量提为模块级; cwd不存在改报错为自动回退; PS分支engine.exec传env=_sanitize_env()
# 2026-07-28 - 小欧 - 一轮修复4bug: 截断前存_stderr_for_diag; 删command死参数; 删_PWSH_CACHE死代码; 删cwd回退外层重复日志
# 2026-07-28 - 小欧 - 二轮修复4bug: CMD超时改立即杀进程; 深度计数简化为存在性检查; 良性stderr白名单扩展; safety检查传shell_type
# 2026-07-28 - 小欧 - 抽取 _kill_and_read_output 消除CMD超时两处重复代码
#         _close_if_blocks 改用深度计数+引号感知, 避免字符串内}误判
#         _cmd_powershell_mismatch_hint 补充英文匹配, 兼容非中文系统
# 2026-07-28 - 小欧 - shell_type名称改为ps7/ps5/cmd/bash; 默认ps7; 新增bash执行分支+_find_bash; 新增_auto_fix_bash_syntax;
#         _cmd_powershell_mismatch_hint→_shell_mismatch_hint全面覆盖4种shell; 路由4路分支; 语法修复4路; ps7不翻译&&
# 2026-07-28 - 小欧 - 重构shell()参数流:
#         shell_type早归一化(校验后即设ps7,消灭全文9处or""/or"ps7"冗余+2处is None冗余)
#         cmd变量改名stripped_command+processed_command消除与shell_type="cmd"的语义混淆
#         null字节检查_build调用补全缺失的shell_type/err_code/detail三参(修复)
#         语法修复/执行/安全检查/后处理统一使用processed_command
#         预处理错误路径保留command,处理后路径统一用processed_command
# 2026-07-29 - 小沈 - type加入CMD检测模式(\btype\b, CMD type=文件内容,bash type=命令类型); 修复遗留regex转义损坏(Format-Table行引号前多反斜杠)
# 2026-07-30 - 小欧 - 新增bash特征自动路由: _looks_like_bash检测Linux命令→自动切换到Git Bash
#        +路径分隔符\→/转换+python3→python; 修复: L649语法错误,
#        DRY合并bash_keywords/path_indicators进bash_patterns
# 2026-07-30 - 小欧 - 重排阶段编号: 旧1.5→1.1, 旧1.6→1.2, 旧1.7→1.3, 旧1.8→1.4, 补齐窟窿
# 2026-07-30 - 小欧 - 三路检测增强:
#        +新增_looks_like_ps: 9模式PowerShell检测(Verb-Noun/$env/$global/function/$_/[Type]::/Write-/Out-/Format-)
#        +新增_looks_like_cmd: 19模式CMD检测(%VAR%/for/where/wmic/reg/attrib/tasklist/taskkill等)
#        +三路路由逻辑: PS→CMD→Bash, CMD→Bash→PS, Bash→CMD→PS
#        +增强_auto_fix_cmd_syntax: &&→&/$PWD→%CD%/$HOME→%USERPROFILE%
#        +增强_auto_fix_bash_syntax: \\→/路径转换
#        +更新bash_patterns: python3→python+ls/wc
#        +通用预处理stage1.0a: python3→python(防止重复转换)
#        +三路检测切换时logger.warning日志输出(PS→CMD/PS→Bash/CMD→Bash/CMD→PS/Bash→CMD/Bash→PS)
# 2026-08-06 - 小欧 - 最优重构stage结构:
#        三路检测从ps7/ps5执行分支内(旧阶段1.5死代码, cmd/bash初始类型不生效)
#         提至stage 1.1全局统一(所有shell_type生效), 先路由后校正杜绝做错方向
#        删除旧bash-only路由(旧阶段1.4), 三路检测完整覆盖, 不再"追加elif"(禁止backward/OCP)
#        python3→python收敛至stage 1.0a一处(DRY), 移除_auto_fix_bash_syntax内重复
#        PS语法校正保留(优于文档: {.Property→$_.Property}精准+LLM高频错, 收益>风险)
#        三路检测日志logger.warning→logger.info(路由是正常操作非异常)
# 2026-08-06 - 小欧 - 注释清晰化: stage 总览改用清晰列表(1.0/1.0a/1.1/1.2/2/3/4); 清理重复的`#stage`草案残片; _auto_fix_bash_syntax docstring精简(拆出python3注), 无逻辑改动
# 2026-08-06 - 小欧 - 实证BugFix×4:
#        修复: _looks_like_cmd `\btype\b`过宽(bash/python type误判)→改`type`后带文件路径才判CMD
#        修复: _looks_like_ps Verb-Noun `\b[a-z]+-[a-z]+\b`过宽(foo-bar/project-x误判PS)
#             →收敛为已知cmdlet动词前缀+Test-*确切cmdlet
#        修复: stage 简单re.sub替换python3破坏引号内容+DRY违规→改用shell_engine._replace_python3_safe(引号感知)
#        修复: Verb-Noun/pip3/python引号内误判bash→`(?:^|[;&|])\s*(python|pip3)\b`仅命令token; `\bpython\b`同理
#       修复后实证复验: test-case/echo "pip3"/echo "python is cool"不再误判; Test-Path/get-process/正常bash命令保留
# 2026-08-06 - 小欧 - BugFix: PS分支 shell_pool.acquire() 补传 env=_sanitize_env()(原acquire启动走os.environ含API key泄漏给子进程, exec时传的env因进程存活被_ensure_alive忽略) — 与shell_engine.py acquire加env参数配套
# 2026-08-06 - 小欧 - 卡死场景日志补齐: 超时/管道阻塞事件加warning日志(CMD poll-loop超时/CMD communicate超时/Bash超时/taskkill异常/等退出超时), 与shell_engine.py标注联动
# 2026-08-06 - 小健 - 修复: _kill_and_read_output 的 proc.wait() 无try保护(taskkill失败且进程僵死时抛TimeoutExpired冒泡到shell()的except → 丢失超时语义, 且中断残存stdout/stderr读取), 补try+warning日志, 超时后仍读残存返回
# 2026-08-06 - 小健/小欧 - 修复: _kill_and_read_output taskkill失败后裸proc.kill()无保护, 进程已死/句柄失效时抛ProcessLookupError冒泡 → 中断残存stdout/stderr读取。修复: proc.kill()包try/except补warning日志, 失败后仍继续读残存返回(与引擎_kill_tree已有保护对称)。与shell_engine.py联动
# 2026-08-06 - 小欧 - 假超时根因修复: ps7原生&&虽合法, 但`&&/||后接赋值语句`(如
#        `cd X && $env:PYTHONIOENCODING='utf-8'`)是PS7语法错误(ParserError), LLM高频生成 → ps1解析失败
#        → 命令从未执行 → 假超时(杀进程) → stderr残留ParserError → 池中留死实例 → 下次复用
#        探活失败(pid=None)。修复: 新增_fix_ps7_assignment_operators(引号感知检测&&/||后接$变量=赋值,
#        命中才复用_translate_powershell_operators翻译, 普通&&/||保持ps7原生不动), ps7分支集成; ps5分支不变。
# 2026-08-06 - 小欧 - 三路检测Bash误判修复: `python "E:\test_dir\backup_integrity_check.py"`(ps7合法命令)
#        被_looks_like_bash判为bash(唯一命中`(?:^|[;&|])\s*python\b`) → 路由bash → _auto_fix_bash_syntax路径\→/转换(误)。
#        根因: 裸`python`是跨平台命令(Windows ps7/ps5/cmd同样合法), 绝非bash独有特征。修复: python判bash
#        收敛为仅当后跟Linux风格路径(/|./|~/), 即`python(?=\s+(?:\.?/|~/))`; python3(Linux独有解释器)保持判bash。
#        实证: 该命令不再判bash留ps7; `python /tmp/x.py`/`python ./x.py`/`python3 /tmp/x.py`(经stage 1.0a转python)仍判bash。
# 2026-08-07 - 小欧 - 卡死日志三问五处修复(与shell_engine.py联动):
#        CMD poll loop大输出死锁根治 — 仅poll不读管道, 200KB输出写满管道缓冲→子进程write阻塞→与poll互锁至超时杀树
#            且仅读回4096残存; 改非阻塞读管道(os.set_blocking(False))+自适应退避(有数据立即读/无数据指数退避上限50ms),
#            实验铁证200KB 0.1s完整读取vs原15s超时丢4096字节; communicate仅作有界收尾读清残余
#        Format-Table正则扩展覆盖Format-List/Format-Wide根治stderr残留(日志触发命令正是
#            `Get-Service | Format-List *`/`Get-ItemProperty | Format-List *`, 不受原Format-Table保护)
#        systeminfo移出CMD特征(第4类命令列表+_looks_like_cmd正则)改走PS7
# 2026-08-07 - 小欧 - 复核: 非阻塞read语义None/b''均安全无bug(熟读3遍+边界实测),
#        systeminfo三路入口均正常无退化(走PS7后无错误无卡死), 五处修改综合判定全部通过
# 2026-08-07 - 小欧 - 普遍性根治 管道层根治: Format-Table/List/Wide枚举式保护有别名盲区
#        (fl/ft/fw漏网), 已由shell_engine.py _exec_locked ps_cmd管道层根治取代(命令名盲区全覆盖),
#        此处移除枚举保护, 单一根治点(KISS/DRY), 管道末端统一Out-String等效解决80列截断 — 与shell_engine.py联动
# 2026-08-07 - 小欧 - 优化: 超时提示文案引导脚本化 — 复杂Python先写.py脚本文件执行(规避单行引号转义)+增大timeout(上限600); _detail已含实际超时值故hint不重复默认值 | py_compile | ok
# 2026-08-08 - 小欧 - 修正A落地(良性stderr误判为error, 实证150例→131/17/2):
#        根因: error分支(returncode≠0)未过滤良性stderr, 任务成功但stderr带DeprecationWarning/Using CPU/MERG/notice等
#        良性提示(且进程非零退出)被误报ERR_SHELL_EXEC, 实测ocr_recognition.py 1146字符detail 100%良性仍报error
#        修复: error分支改双字段三分支判别(实证回归error=131/warning=17/保守error=2):
#          stderr/stdout含真实错误信号(_REAL_ERROR_MARKERS词边界正则)→error(保留原detail+前缀识别)
#          无真实错误信号但stdout有产出(_has_output strip非空)→warning降级, detail保留产出前80字符
#          无产出(仅pip notice/无输出)→保守error防掩盖
#        新增纯函数: _REAL_ERROR_MARKERS(35项词边界正则, ERROR用(?<!no )防"no error"误伤)/_contains_real_error/_has_output
#        关联: 原「未找到/语法/权限」前缀识别保留复用, _hint/_shell_mismatch_hint不变, 成功/超时分支未动
#        验证: py_compile | ok 新增37用例全过(含真实命令三分支+markers覆盖) 既有shell测试106+103全过 150案例回归131/17/2
# 2026-08-09 - 小欧 - 修正A收尾三审(两处):
#        第一处: Add-Type 属cmdlet, 从"异常类型裸词组"移入"cmdlet名+冒号"组, 收紧为 \bAdd-Type\b[ \t]*:(原遗漏致正常输出含Add-Type字样误判error)
#        第二处: 全部cmdlet错误行首匹配 \s* 改 [ \t]*(\s含换行可跨行误命中, 仅同行内空白的真实PS错误行首格式)
#        验证: 5组用例实测全过(Add-Type:错→error / Add-Type裸词→不误判 / 跨行\n: →不命中), ast语法 | ok
# 2026-08-09 - 小欧 - 核查落地: _REAL_ERROR_MARKERS 0x[0-9a-fA-F]{8} 收紧为
#   \b0x(?:8[0-9a-fA-F]{3}|C[0-9a-fA-F]{3})[0-9a-fA-F]{4}\b (仅HRESULT失败段/NTSTATUS失败段)。
#   根因: 任意8位hex误匹配校验和/内存地址/颜色值, returncode≠0但stdout有真实成果时被误判error(非warning)。
#   白名单方案(8004/8007/C000列表)漏0x80004005(E_FAIL)等真实错误码, 故用段匹配; 实测用例全过 — 小欧 2026-08-09
# 2026-08-12 - 小欧 - task_id ContextVar 迁至 app.tools.context, get_current_task_id import 由 app.services.task.task_context 改 app.tools.context,
#   消除 tools 层对 app.services 越层依赖(守护测试 tools 禁 app.services 规则), 行为零变化(同一 ContextVar 对象)
# 2026-10-02 - 小欧 - 注册名归位: action.tool "shell"→"bash"(3处), validate_timeout(timeout,"shell")→"bash"; 实现函数名 shell 不动
# 2026-10-05 - 小欧 - params存完整command(原存cmd_short缩写致LLM无法核对命令); cmd_short掐头去尾改掐中保尾150=头130+尾20(原式拼出不连续文本致LLM误认相邻内容), 标注「已截N字符」
# 2026-10-05 - 小欧 - 报告: 更正"需用户确认"误导文案(本函数不发起确认); 明确 one-shot 仅性能路由非放行依据, 不调扫描是架构边界所致(禁 tools→safety), 残余面由白名单禁换行收窄。
# 2026-10-05 - 小欧 - 单通道去数字化/去冗余: success summary 去 `退出码/输出字符`, warning summary 去 `_warn_msg`,
#   统一 `执行Shell命令{cmd_short}，成功`; output_len/stderr_len 入 metrics 结构化承接(通用渲染)
# 2026-10-09 - 小欧 - bash 超时hint改写: 原「增大timeout参数」属反向引导 — 实测(卡死事故复盘)LLM写了逐字符扫描52MB文本的脚本, timeout=300超时后采纳本hint提到600, 而同轮真正解决问题的是"重写算法"(改完37.5s跑完), 即加预算对性能问题无效且徒增5分钟等待。
#   改为按「先诊断命令本身→再考虑调预算」排序: 查低效写法(逐字符循环/大文件全量扫描)优先优化算法; 写入.py脚本便于定位; 确认已排除性能问题后才考虑增大timeout(加前置条件); 与TOOL_TIMEOUT_HINTS中delete/write/edit/readmedia已正确写法(分批/减小范围)对齐。
# 2026-11-03 小欧 - cwd 不存在回退上级/临时目录两处 WARNING→INFO(有兜底) — 小欧-2026-11-03
# 2026-11-04 小欧 - 删未使用的 PersistentShell(死导入, 测试均直接从 shell_engine 导入) — 小欧-2026-11-04
# 2026-11-04 小欧 - _kill_and_read_output 树杀改 kill_process_tree(app.proc.proc_utils): 删 taskkill 子进程与其
#   proc.kill 兜底分支(psutil 枚举后代 + TerminateProcess 根进程, 零 CreateProcess); 后续 wait/读残存语义不变 — 小欧-2026-11-04
# 2026-11-04 小欧 - 四处 Popen.communicate 全部改 app.proc.proc_io.drain_until_exit/drain_after_exit(非阻塞读, 零建线程):
#   communicate 每次起 1~3 条 _readerthread, 新线程 bootstrap 抢 loader lock 与 CreateProcess 互锁 = 11:28 卡死真凶;
#   cmd 分支内联 poll+非阻塞读收编为同一 helper(DRY), 超时仍走 _kill_and_read_output 收残存 — 小欧-2026-11-04
# 2026-11-04 小欧 - 红队 P21 修复: drain_until_exit 增 truncated 回传(进程已退出但孙进程持管道), 工具层追加
#   可见提示并置 data._truncated —— 有界等待不得变成静默丢输出 — 小欧-2026-11-04
# 2026-11-06 小欧 - 匿名(空task_id)命令一律走一次性子进程, 不再进 (None,shell_type) 共享池(无任务生命周期即无会话语义,
#   且原"匿名池有实例→has_session恒真→白名单命令也被迫进池"形成自增强挤池循环); 解释器缺失时明确报错不回落进池;
#   acquire 传 wait_timeout=剩余预算, 排队时间并入工具自身 timeout — 小欧-2026-11-06
# 2026-11-06 小欧 - 去池化定案: 删 PersistentShell/ShellPoolManager 全套, 每命令独立子进程跑完即销毁; 并发上限配置默认10
# 2026-11-06 小欧 - 三堂会审修正: drain_until_exit 改用剩余时间 max(1,int(_remaining)) 非全 timeout(总时长≤timeout); docstring 改"去池化版"
# 2026-11-06 小欧 - 三路检测引号感知: 新增 _strip_quoted_content 剥离引号内内容, _looks_like_* 不再匹配字符串字面量命令名(如 echo "grep" 不误路由)
# 2026-11-06 小欧 - truncated路径杀孙进程: 根退出但孙持管道写端(Start-Process/Start-Job)时, kill_process_tree杀孙防僵尸
# 2026-11-13 商量 - 新增 background 参数: 后台运行命令并立即返回; 后台分支复用全部前置(校验/预处理/
#   三路检测/语法修复/安全检查), 仅执行段改走 shell_background.run_shell_background(popen_factory 注入
#   四种 shell 启动装配, DRY), 前台路径零改动; 中风险命令后台一律拒绝不弹窗; 后台默认无超时(显式 timeout 生效)
# 2026-11-13 商量 - 根治: (1)cmd 后台启动脚本路径改走 shell_background.bat_sidecar_path, 与清理侧
#   同一单源(原 outfile[:-4]+".bat" 与清理 output_file+".bat" 不一致致 .bat 永不被删); (2)Popen 后即关父进程
#   写句柄(子进程已继承, 父侧不关会拖住产物删除); (3)success_codes 传入后台, 成功判定与前台一致
# 2026-11-15 小欧 - L1-5: _auto_fix_bash_syntax 由整条 replace('\\','/') 改为引号感知的路径 token 转换
#   (引号段整体/嵌套一层/引号外命令位三规则, 见 _fix_paths_in), 原实现把引号内正则 \b/\d/\s、awk \t、
#   printf \n 一并摧毁且替换后仍合法致 rc=0 静默丢行; L1-6: bash 启动改非登录 shell(--noprofile --norc),
#   免 profile/rc 加载, PATH 由 bash.exe 内置默认保证
# 2026-11-15 小欧 - 删除 stage 1.2 全部文本级 auto_fix(猜测式纠错), 只保留确定性映射:
#   - 删 _auto_fix_bash_syntax/_fix_paths_in/_QUOTED_SPAN_RE/_BARE_PATH_RE/_QUOTED_PATH_HEAD_RE:
#     路径\\→/ 覆盖不全(相对路径/%VAR%/管道位全漏)且会误伤引用内容, 半吊子纠错比不纠更危险;
#   - 删 _auto_fix_cmd_syntax: &&→& 把条件链降级为无条件链, 且改坏引号内文本;
#   - 删 _auto_fix_powershell_syntax: 块内 .Property→$_.Property 无引号感知, 会改字符串字面量;
#   - 保留 stage 1.0a python3→python(名称映射) 与 stage 1.1 三路路由(只改 shell_type);
#   - 保留 _translate_powershell_operators/_fix_ps7_assignment_operators/_close_if_blocks:
#     属执行前装配(ps5 无 &&/||, ps7 运算符后接 $var= 为解析错误), 引号感知且语义实测正确, 非纠错
# 2026-11-15 小欧 - 三路路由结果回报: 路由改 shell_type 后向 LLM 留痕(此前仅 logger.info,
#   LLM 只看到回显的最终 shell_type, 无法区分"自己选对了"还是"被自动切换"), 否则同命令反复猜错且学不会对应关系;
#   params 增 shell_type_requested(LLM 原值), metrics 增 shell_type_switch(ps7 → bash + 触发原因, 单条 <100 字符);
#   前台各 build 调用与后台 llm_data 注入点同口径; 仅切换执行器, 命令文本零改动
# 2026-11-15 小欧 - 路由文案与留痕位置: _route_reason 改 `command 命令是 bash 特征` 口径;
#   _shell_type_switch 改 `...，shelltype 改为 bash（原 ps7；仅切换执行器，命令文本未改）` 口径;
#   附加切换说明追加到 summary 尾部(前台三态 + 后台 llm_data summary), metrics 仍结构化保留
# 2026-11-15 小欧 - 子进程控制台隔离(止血): 6 处 Popen(前台 ps/cmd/bash + 后台 _popen_factory 三路)统一注入
#   _isolation_kwargs(): CREATE_NO_WINDOW + stdin=DEVNULL + STARTF_USESTDHANDLES;
#   根因: 打包版 console=True 绑定 conhost, 子进程默认继承该控制台句柄, CreateProcessW 在
#   GetConsoleMode 的 IOCTL 内可无限阻塞且不释放 GIL(全解释器冻结, 看门狗/心跳一并停摆);
#   隔离后建立进程与 conhost 零交互, 命令文本与读取链路零改动
# 2026-11-15 小欧 - 加 [iso] 启动指纹 log(文件md5前8位), 验证运行进程加载的是否最新代码
# 2026-11-15 小欧 - P4 统一出口([42]): 隔离参数迁出到 app/utils/proc_spawn.py(全仓唯一出口, DRY),
#   _child_console_isolation_kwargs 删除, 3 处调用改用 isolation_kwargs(); 语义零改动;
#   实测 CREATE_NO_WINDOW 仍分配隐藏控制台, 真正的根因治理在父进程无控制台(P0/P1)
# 2026-11-16 小欧 - proc_spawn.py 并入 proc_io.py, import 改自 app.proc.proc_io(函数本体的迁移史见其 docstring)
# 2026-11-18 小欧 - 清遗留死导入 sys(模块内零引用, ruff F401 长期红), 不涉运行逻辑 — 小欧-2026-11-18
# 2026-11-21 小欧 - 退出码含义字典上移 tool_constants.EXIT_CODE_MEANING 单源(与后台完成通知共用),
#   删本地副本; 后台启动 action.params 的 shell_type/cwd 由 shell_background._start_params 统一补齐 — 小欧-2026-11-21

# 2026-11-22 小欧 - shell() 消费沙箱预检纯静态结果: 入口 get_current_precheck_info 读取(未注入返回 None 降级),
#   仅记录日志不拦截; 预检本体不再启动进程/不弹窗 HITL, 正常业务零误杀。
# 2026-11-27 小欧 - DRY: _stderr_for_diag 诊断窗口硬编码 2000 改引用 SHELL_OUTLIMIT_STDERR_MAX_CHARS,
#   切片天然覆盖短文本(去条件), 常量调整后窗口自动同步 — 小欧-2026-11-27
# 2026-11-27 小欧 - stderr 输出截断改头尾双向: _truncate_shell_field 增可选 tail_chars
#   (默认0保原 head-only, stdout 零退化), 头预算由总量减尾预算派生, 两端行边界收口, 中段说明写明保留量;
#   stderr 取头400+尾1100=1500(原2000), 修 head-only 丢尾部异常类型; 诊断窗口取头尾同形并补换行防接缝粘词 — 小欧-2026-11-27
# 2026-12-04 小欧 - shell_type 判定收口到调用层 normalize_params: 参数字典里没显式写 shell_type
#   则注入 None 走本函数自动校正, 写了则严格不改; schema 默认值保持 ps7 不动。删三路静默路由,
#   _looks_like_bash 的 ls/grep/head/tail 判据锚到语句起始, 排除 git 子命令与路径子串误判。 — 小欧-2026-12-04
# 2026-12-05 - 小欧 - 后台命令启动时从工具上下文取会话 ID 一并交给后台支撑层, 供治理台账继承归属,
#   会话级联取消据此覆盖后台命令
# 2026-12-05 小欧 - 失败提示增 _nested_powershell_hint: ps7/ps5 命令里嵌套 powershell -command "..."
#   时, 外层 PowerShell 展开双引号内 $_ 致 .Length 错误, LLM 误判"bash tool 剥离 $_"反复重试;
#   工具不改命令, 只在失败 hint 里提示直写原生命令或写 .ps1 — 小欧-2026-12-05
# 2026-12-06 00:00 小欧 - 重定向文件编码判定可疑时跳过自动转 UTF-8, 防止乱码被固化
# 2026-12-08 小欧 - 移除 action.params 的 shell_type_requested(值恒为 auto, 与 summary 尾部及
#   metrics.shell_type_switch 的切换说明冗余): 路由留痕唯一由 summary 尾部 + metrics.shell_type_switch 承担;
#   同步删 _build 与 _host_error_result 的 requested 形参及全部调用实参, _requested_shell_type 变量随之删除
# 2026-12-08 小欧 - error 分支 summary 补 _switch_suffix: 与 warning/success 对齐, 路由切换留痕三态一致
# 2026-12-09 小欧 - _looks_like_cmd 的 copy/del/rd 匹配排除连字符动词, 避免 Copy-Item 误路由 CMD
# 2026-12-10 小欧 - PS 分支命令前置 UTF-8 输出编码(管道按 cp936 解码原生命令 utf-8 输出致中文损坏, 实测坏字22→0);
#   编码告警加占比门槛: 坏字节个位数且占比≤1% 只记注记不降级(无损歧义仍降级) — 小欧-2026-12-10
# 2026-12-10 小欧 - 补回 Nov06 去池化误删的子进程环境注入: _sanitize_env 统一设 PYTHONIOENCODING=utf-8/PYTHONUTF8=1
#   (PS/cmd/bash 三分支共用, cmd 分支原单独 update 的同键删除免双写) — 小欧-2026-12-10
# 2026-12-09 小欧 - shell_type=sh 显式拒绝, 避免无法识别值走自动检测, 引导使用 bash
# 2026-12-10 小欧 - 删除 sh/linux 硬拒绝块回归容错语义: 非标准值统一走下方兜底归一为 None 自动检测(与 Dec09 容错归一语义一致), 不再为个别值报错 — 小欧-2026-12-10
# 2026-12-10 小欧 - shell_type=sh/linux 显式拒绝, 仅支持 ps7/ps5/cmd/bash
# 2026-12-10 小欧 - timeout 超上限容错: >600 秒钳制为 600 继续执行并报 warning(不再整单拒绝, 浪费一整轮调用) — 小欧-2026-12-10
# 2026-12-10 小欧 - 撤销 sh/linux 显式拒绝: 删除硬拒绝块, 恢复非标准值兜底归一 None 自动检测的容错语义, 与 Dec09 容错归一语义一致 — 小欧-2026-12-10

"""
S1: execute_shell_command — 执行Shell命令（引擎版）— 小欧 2026-07-05

╔══════════════════════════════════════════════════════════════════╗
║                Shell 工具编码链路与修复全景                         ║
║                   2026-07-07 小欧 检查                              ║
╚══════════════════════════════════════════════════════════════════╝

┌──────────────┐
│  shell() 入口 │──── command + shell_type
└──────┬───────┘
       │
       ├── shell_type in ("ps7","ps5") ────────────────────────────
       │   │
       │   ├── PersistentShell._exec()
       │   │   │
       │   │   ├── [入] stdin.write(cmd.encode("utf-8"))
       │   │   │   │   PS5.1 `-Command -` stdin
       │   │   │   │   实测: 不加BOM PS5.1自动识别UTF-8
       │   │   │   │   加BOM反而静默失败 (不修)
       │   │   │   │
       │   │   ├── [子进程] env={PYTHONIOENCODING=utf-8, PYTHONUTF8=1}
       │   │   │   │   2026-07-07 小欧 修复
       │   │   │   │   PYTHONIOENCODING: print()输出中文不抛异常
       │   │   │   │   PYTHONUTF8=1: open()默认用UTF-8避免gbk误读
       │   │   │   │
       │   │   ├── [出] > 替换为 Out-File -Encoding utf8
       │   │   │   │   2026-07-07 小欧 修复
       │   │   │   │   PS5.1用>写UTF-16LE导致中文乱码 → 统一UTF-8
       │   │   │   │
       │   │   └── [读] safe_read_file + .lstrip('\ufeff')
       │   │       2026-07-07 小欧 修复
       │   │       PS5.1 Out-File写BOM头 → 去掉ZWNBSP
       │   │       out/err/code/cwd 全部处理
       │   │
       │   └── PersistentShell 启动: -NoProfile -Command -
       │       (持久进程, 复用避免反复启动开销)
       │
       ├── shell_type="cmd" ─────────────────────────────────────
       │   │
       │   ├── [入] .bat文件写入 _bat_encoding()(GetOEMCP 真实代码页)
       │   │   2026-07-07 小欧 修复
       │   │   改为gbk匹配cmd.exe OEM代码页,避免中文乱码
       │   │   (原用utf-8写, cmd.exe按gbk读,中文全乱)
       │   │
       │   ├── [子进程] env={PYTHONIOENCODING=utf-8, PYTHONUTF8=1}
       │   │   2026-07-07 小欧 修复
       │   │   PYTHONIOENCODING: print()输出中文不崩
       │   │   PYTHONUTF8=1: open()默认用UTF-8避免gbk误读
       │   │
       │   └── [出] proc.communicate() → _decode_text_only()
       │       utf-8优先(gbk回退, latin-1回退)
       │       Python子进程(PYTHONIOENCODING)输出UTF-8直接命中
       │
       └── shell_type="bash" ────────────────────────────────────
           │
           ├── [入] subprocess.Popen 直接传递命令字符串
           │    使用 --noprofile --norc 非登录 shell, 不加载 profile/rc
           │
           ├── [子进程] env 同主进程(无需设置PYTHONIOENCODING)
           │    Git Bash: /usr/bin/bash.exe
           │    WSL: /bin/bash (通过 WindowsApps 代理)
           │
           └── [出] proc.communicate() → _decode_text_only()
               stdout/stderr 以 UTF-8 解码


┌────────────────────────────────────────────────────────────────┐
│  附: 系统级编码加固 (2026-07-07 小欧)                           │
├────────────────────────────────────────────────────────────────┤
│  main.py: sys.stdout.reconfigure(encoding='utf-8')             │
│    → 服务进程本身stdout设UTF-8, 日志/print中文不乱             │
└────────────────────────────────────────────────────────────────┘


【改造】
  - ps7/ps5 分支改用 PersistentShell 持久引擎
  - 删除 run_in_background / _background_shells / shell_session
  - 保留 build3 + llm_data 体系不变

约定1: helper 函数不碰 build3，只在 shell() 主函数包装
约定2: 工具返回原始 data，前端截断在前端 yield 层
约定3: 计时仅在 shell() 主函数
"""
# 小欧 - 2026-07-15: 新增success_codes参数+退出码判断改为`==0 or in`追加式,0永远成功
# 2026-11-26 - 小欧 - 进程宿主接入: PS7/PS5 分支改走 app.proc.client.run(),
#   CreateProcessW 移出主进程; 一命令一连接 + 独立 Job 杀整树。
# 2026-11-26 - 小欧 - 三堂会审整改: 删除 OMNI_PROC_HOST 回退分支与 Disabled 捕获, PS 分支收敛为
#   宿主单路径(宿主不可用按 error 返回), 消除新旧实现并存的兼容层。
# 2026-11-26 - 小欧 - 通用接入: CMD/bash 前台分支同步走宿主; .bat 写盘是纯文件 I/O 仍留主进程,
#   执行改 argv=["cmd.exe","/c",bat]; 删除三分支共用的本地杀树/读残存 helper 与 _iso,
#   三分支行为口径统一(见方案 7.2.5)。
# 2026-11-26 - 小欧 - 三堂会审整改二: ①三分支 client.run 调用与宿主错误/截断处理抽为 _run_in_host、
#   _host_error_result(消除三处逐字重复的 except/decode 块); ②timeout 由 max(1,int(_remaining)) 改为
#   max(1.0,_remaining), 修小 timeout 被截断误杀(实测 timeout=2 跑 1.5s 命令被砍成 1s 而误报超时);
#   ③宿主错误按 kind 区分 not_found(程序不存在)与宿主故障, 提示更准确。
# 2026-11-27 - 小欧 - 阶段七: 后台装配由 _popen_factory(Popen)改为 _argv_factory(只算 argv/env),
#   进程创建交给宿主 submit; 打开输出文件/句柄继承/脱离控制台由宿主完成, 主进程不再 CreateProcessW。
# 2026-12-07 小欧 - _run_in_host 上抛 stdout/stderr 编码判定, 可疑/有损转 warning 显性告知, 不再静默乱码;
#   import 排序 I001、E701 多语句、W293 空行空白全部清零。
# 2026-12-08 小欧 - status.message 收敛为三态词; warning 用完成但有警告
# 2026-12-08 小欧 - warning detail 复用 _warn_msg(与 summary 同源); summary 保持原文

# 2026-12-13 小欧 - bat 编码判定改 locale.getpreferredencoding(False): UTF8 模式下(True)恒返 utf-8
#   会把 GBK bat 写成 UTF-8 致 cmd 中文命令乱码失败, (False) 取系统 ANSI 与控制台代码页一致

# 2026-12-13 小欧 - 再订正: UTF8 模式下 (False) 同样返 utf-8(不取 ANSI), 上述判定有误;
#   bat 编码改 _bat_encoding() 取 GetOEMCP 真值(cmd 实际代码页), 前台/后台两写入点共用。
#   三堂会审同步: 顶部 cmd 分支流程图 [入] 行同步为 _bat_encoding(), 与代码一致。


import locale
import os
import re
import shutil
import tempfile
import threading
import time as _time_mod
from pathlib import Path
from typing import Any, Dict, Literal, Optional


def _bat_encoding() -> str:
    """cmd 读 .bat 的代码页 = OEMCP; UTF8 模式下 locale 首选恒 utf-8 不可信 — 小欧 2026-12-13"""
    try:
        import ctypes
        return f"cp{ctypes.windll.kernel32.GetOEMCP()}"
    except Exception:
        return locale.getpreferredencoding(False)



# 2026-11-06 小欧 - 去池化: 每条命令独立子进程, 跑完即销毁; 全局仅一个并发信号量管内存。
#   拿名额有界等待(用工具剩余 timeout), 拿不到明确失败; try/finally 必还, 卡死只毁自己这次调用。
#   旧按 key 分池/_inst_map/LRU/idle 回收/探活/cleanup_by_task 全部删除(见 shell_engine.py 瘦身)。
from app.config import get_config  # 2026-11-06 小欧: 全局 shell 进程并发上限读配置(默认10)
from app.logger import logger
from app.proc import client  # 2026-11-26 小欧: 进程宿主客户端(shell 三分支外置)
from app.proc.proc_io import TRUNCATED_NOTE
from app.safety.shell_command_risk import check_shell_risk_command  # 2026-10-16: 中风险层独立
from app.safety.shell_danger_command import check_shell_danger_command  # 2026-10-16: 危险层独立
from app.tools.context import (  # 2026-11-22 小欧: 预检纯静态结果消费
    get_current_precheck_info,
    get_current_session_id,  # 2026-12-05 小欧: 后台 shell 登记进 Hub 时携带发起会话
    get_current_task_id,
)
from app.tools.file.file_text_reader import get_file_encoding
from app.tools.fundamental import shell_background
from app.tools.fundamental.shell_engine import (
    _replace_python3_safe,  # 2026-11-06 小欧: 去池化, 仅留命令规范化, 不再 import shell_pool/PersistentShell
)
from app.tools.tool_constants import (
    ERR_PARAMETER_EMPTY,
    ERR_PARAMETER_INVALID,
    ERR_SHELL_EXCEPTION,
    ERR_SHELL_EXEC,
    ERR_SHELL_INJECTION,
    ERR_SHELL_TIMEOUT,
    EXECUTE_SHELL_OUTPARM_LIMIT_CMD,
    EXIT_CODE_MEANING,
    SHELL_OUTLIMIT_STDERR_HEAD_CHARS,
    SHELL_OUTLIMIT_STDERR_MAX_CHARS,
    SHELL_OUTLIMIT_STDERR_TAIL_CHARS,
    SHELL_OUTLIMIT_STDOUT_MAX_CHARS,
)
from app.tools.tool_fc_helper import _decode_text_with_verdict
from app.tools.tool_response import build_error, build_success, build_warning
from app.tools.validate.timeout_validator import TIMEOUT_RANGES_SECONDS, validate_timeout
from app.utils.path_utils import get_tool_dir  # 2026-11-20 小欧: .bat 中间脚本落会话 temp 目录
from app.utils.text_codec import decode_with_encoding  # 重定向转码严格解码单源 — 小欧 2026-12-06

_SHELL_MAX_PROCESSES = int(get_config().get("tuning.concurrency.shell_max_processes", 10))
_SHELL_PROC_SEM = threading.BoundedSemaphore(_SHELL_MAX_PROCESSES)


# ── 敏感环境变量过滤常量 — 小欧 2026-07-27 ──
_STATIC_BLOCK = frozenset({
    "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_TOKEN",
    "AZURE_OPENAI_API_KEY", "GOOGLE_API_KEY", "DEEPSEEK_API_KEY",
    "MISTRAL_API_KEY", "GROQ_API_KEY", "TOGETHER_API_KEY",
    "PERPLEXITY_API_KEY", "COHERE_API_KEY", "FIREWORKS_API_KEY",
    "XAI_API_KEY", "OPENROUTER_API_KEY",
    "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
    "GH_TOKEN", "GITHUB_TOKEN",
})
_DYNAMIC_SUFFIXES = ("_API_KEY", "_TOKEN", "_SECRET", "_PASSWORD")


def _sanitize_env(base_env: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """过滤子进程环境变量, 移除API key等敏感变量 — 小欧 2026-07-27

    - 静态块列表: 已知LLM/KB服务API key
    - 动态匹配: *_API_KEY / *_TOKEN / *_SECRET (以免遗漏自定义provider)
    - 统一注入 PYTHONIOENCODING=utf-8/PYTHONUTF8=1(2026-07-07 旧池版原有, Nov06 去池化误删, 今补回;
      覆盖父环境同键, 保证子 Python 的 print/open 默认 UTF-8, 与 PS 前缀编码对齐) — 小欧 2026-12-10
    返回过滤后拷贝, 不影响原dict。
    """
    src = base_env or dict(os.environ)
    result: Dict[str, str] = {}
    for k, v in src.items():
        if k.upper() in _STATIC_BLOCK:
            logger.debug(f"[Shell] 过滤敏感env: {k}")
            continue
        if any(k.upper().endswith(suf) for suf in _DYNAMIC_SUFFIXES):
            logger.debug(f"[Shell] 过滤敏感env(动态): {k}")
            continue
        result[k] = v
    result["PYTHONIOENCODING"] = "utf-8"  # 子 Python 输出默认 UTF-8 — 小欧 2026-12-10
    result["PYTHONUTF8"] = "1"  # 子 Python open() 默认 UTF-8 — 小欧 2026-12-10
    return result


# ── cmd_short 截断常量（总预算 = 头 + 尾；掐中保尾，防掐头去尾产生假连续文本） ──
# 2026-10-05 小欧: 尾15→20、预算50→150(头自动130) — 小欧 2026-10-05
# 2026-10-05 小欧 总预算150→130: 头变为110(尾20不变) — 小欧 2026-10-05
_SHELL_CMD_TAIL = 20
_SHELL_CMD_HEAD = EXECUTE_SHELL_OUTPARM_LIMIT_CMD - _SHELL_CMD_TAIL

# ═══════════════════════════════════════════════════════
#  CWD 安全回退（参考 Hermes _resolve_safe_cwd）
# ═══════════════════════════════════════════════════════


def _resolve_safe_cwd(cwd: str) -> str:
    """cwd不存在时沿路径上溯找第一个存在的目录, 全不可达则回退临时目录 — 小欧 2026-07-27

    保证始终返回非空字符串, 调用方无需判断None。"""
    if cwd and os.path.isdir(cwd):
        return cwd
    parent = os.path.dirname(cwd) if cwd else ""
    while parent:
        if os.path.isdir(parent):
            logger.info(f"[Shell] cwd不存在, 回退: {cwd} → {parent}")  # 2026-11-03 小欧: 有兜底, 降 INFO
            return parent
        next_parent = os.path.dirname(parent)
        if next_parent == parent:
            break
        parent = next_parent
    logger.info(f"[Shell] cwd不存在且无可用上级目录, 回退临时目录: {cwd} → {tempfile.gettempdir()}")  # 2026-11-03 小欧: 有兜底, 降 INFO
    return tempfile.gettempdir()


# ═══════════════════════════════════════════════════════
#  PowerShell 5.1 &&/|| 翻译（来自小沈 2026-07-05）
# ═══════════════════════════════════════════════════════


def _translate_powershell_operators(command: str) -> str:
    """将 && 和 || 翻译为 PowerShell 5.1 兼容语法"""
    if '&&' not in command and '||' not in command:
        return command
    result = []
    i = 0
    n = len(command)
    in_dq = False
    in_sq = False
    depth = 0
    in_lc = False
    in_bc = False
    skip_one = False
    stop = False
    while i < n:
        ch = command[i]
        if skip_one:
            result.append(ch); i += 1; skip_one = False; continue
        if in_lc:
            result.append(ch); i += 1
            if ch == '\n':
                in_lc = False
            continue
        if in_bc:
            result.append(ch); i += 1
            if ch == '#' and i < n and command[i] == '>':
                result.append('>'); i += 1; in_bc = False
            continue
        if stop:
            result.append(ch); i += 1
            if ch == '\n':
                stop = False
            continue
        if i + 3 <= n and command[i:i+3] == '--%':
            result.append('--%'); i += 3; stop = True; continue
        if ch == '<' and i + 1 < n and command[i+1] == '#':
            result.append('<#'); i += 2; in_bc = True; continue
        if ch == '$' and i + 1 < n and command[i+1] == '(':
            result.append('$('); i += 2; depth += 1; continue
        if ch == ')' and depth > 0:
            result.append(ch); i += 1; depth -= 1; continue
        if ch == '`':
            result.append(ch); i += 1; skip_one = True; continue
        if ch == "'" and depth == 0:
            result.append(ch); i += 1; in_sq = not in_sq; continue
        if ch == '"' and depth == 0:
            result.append(ch); i += 1; in_dq = not in_dq; continue
        if ch == '#' and not in_dq and not in_sq and depth == 0:
            result.append(ch); i += 1; in_lc = True; continue
        in_outer = not in_dq and not in_sq and depth == 0 and not in_lc and not in_bc and not stop
        if in_outer and command[i:i+2] == '&&':
            result.append('; $__ok=$?; if ($__ok) { ')
            i += 2; continue
        if in_outer and command[i:i+2] == '||':
            result.append('; $__ok=$?; if (-not $__ok) { ')
            i += 2; continue
        result.append(ch)
        i += 1
    translated = ''.join(result)
    if '; if ($__ok) { ' in translated or '; if (-not $__ok) { ' in translated:
        translated = '$__ok=$true; ' + translated
        translated = _close_if_blocks(translated)
    return translated


def _fix_ps7_assignment_operators(command: str) -> str:
    """ps7专用: 仅当 &&/|| 后接赋值语句时复用 _translate_powershell_operators 翻译, 其余保持 ps7 原生 &&。

    背景: ps7 原生支持 &&, 但 `cmd && $env:X='...'` 是 PS7 语法错误(ParserError) — LLM 高频生成
    `cd X && $env:PYTHONIOENCODING='utf-8'; python ...` → ps1 解析失败 → 命令从未执行 → 假超时
    (杀进程) → stderr 残留 ParserError → 池中留死实例 → 下次复用探活失败(pid=None)。
    修复: 引号感知检测 &&/|| 后紧跟 `$变量=`, 命中才调用翻译器(与 ps5 同路径), 不命中原样返回(ps7 原生 && 保留)。
    仅匹配赋值场景, 不匹配 `cmd && python x.py` 等合法 ps7 用法, 避免过度翻译。— 小欧 2026-08-06
    """
    if not _has_ps7_assignment_after_operator(command):
        return command
    return _translate_powershell_operators(command)


def _has_ps7_assignment_after_operator(command: str) -> bool:
    """引号感知检测: 是否存在 `&& $var=` / `|| $var=`(ps7 语法非法, LLM 高频赋值误用)。
    检测到才翻译; 普通 `&& cmd` 不命中, ps7 原生 && 保持不动。— 小欧 2026-08-06"""
    if '&&' not in command and '||' not in command:
        return False
    i = 0
    n = len(command)
    in_dq = False
    in_sq = False
    depth = 0
    in_lc = False
    in_bc = False
    skip_one = False
    stop = False
    while i < n:
        ch = command[i]
        if skip_one:
            i += 1; skip_one = False; continue
        if in_lc:
            if ch == '\n':
                in_lc = False
            i += 1; continue
        if in_bc:
            if ch == '#' and i < n and command[i] == '>':
                in_bc = False; i += 1; continue
            i += 1; continue
        if stop:
            if ch == '\n':
                stop = False
            i += 1; continue
        if i + 3 <= n and command[i:i+3] == '--%':
            i += 3; stop = True; continue
        if ch == '<' and i + 1 < n and command[i+1] == '#':
            i += 2; in_bc = True; continue
        if ch == '$' and i + 1 < n and command[i+1] == '(':
            i += 2; depth += 1; continue
        if ch == ')' and depth > 0:
            i += 1; depth -= 1; continue
        if ch == '`':
            i += 1; skip_one = True; continue
        if ch == "'" and depth == 0:
            i += 1; in_sq = not in_sq; continue
        if ch == '"' and depth == 0:
            i += 1; in_dq = not in_dq; continue
        if ch == '#' and not in_dq and not in_sq and depth == 0:
            i += 1; in_lc = True; continue
        in_outer = not in_dq and not in_sq and depth == 0 and not in_lc and not in_bc and not stop
        if in_outer and command[i:i+2] in ('&&', '||'):
            j = i + 2
            while j < n and command[j] in ' \t':
                j += 1
            if j < n and command[j] == '$':
                k = j + 1
                while k < n and (command[k].isalnum() or command[k] in '_.:'):
                    k += 1
                while k < n and command[k] in ' \t':
                    k += 1
                if k < n and command[k] == '=':
                    return True
            i += 2
            continue
        i += 1
    return False


def _close_if_blocks(s: str) -> str:
    """为翻译后的if块补上闭合} — 深度计数+引号感知(避免字符串字面量中的}误判) — 小欧 2026-07-28"""
    markers = ['; if ($__ok) { ', '; if (-not $__ok) { ']
    poses = []
    for marker in markers:
        pos = 0
        while True:
            pos = s.find(marker, pos)
            if pos == -1:
                break
            poses.append(pos)
            pos += len(marker)
    poses.sort(reverse=True)
    for pos in poses:
        marker = next(m for m in markers if s[pos:pos + len(m)] == m)
        after = s[pos + len(marker):]
        end = len(after)
        for m in markers:
            p = after.find(m)
            if p != -1 and p < end:
                end = p
        depth = 0
        has_closing = False
        in_str = None
        for ch in after[:end]:
            if in_str:
                if ch == in_str:
                    in_str = None
            else:
                if ch in ('"', "'"):
                    in_str = ch
                elif ch == '{':
                    depth += 1
                elif ch == '}':
                    if depth == 0:
                        has_closing = True
                        break
                    depth -= 1
        if not has_closing:
            s = s[:pos + len(marker) + end] + ' }' + s[pos + len(marker) + end:]
    return s


# ═══════════════════════════════════════════════════════
#  >重定向 UTF-8 转换（2026-06-30）
# ═══════════════════════════════════════════════════════

def _convert_redirect_to_utf8(command: str, cwd: Optional[str] = None) -> None:
    """>重定向输出文件自动转 UTF-8 — 小欧 2026-12-06

    判定可疑或有损时跳过(不猜测、不带着替换符改写); 写回用 newline='' 保持原换行符。
    """
    target = _parse_redirect_path(command, cwd)
    if not target or not target.exists() or not target.is_file():
        return
    if target.stat().st_size > 1048576:
        return
    result = get_file_encoding(str(target)).get("data", {})
    encoding = result.get("encoding", "")
    if result.get("suspect") or result.get("lossy"):
        logger.warning(f"[Shell] 重定向文件编码判定可疑, 跳过自动转UTF-8: {target} ({result.get('reason', '')})")
        return
    if encoding in ("", "utf-8", "utf-8-sig", "ascii"):
        return
    try:
        # 本函数承诺"写回保持原换行符", 必须关闭内部 LF 归一
        text, damaged = decode_with_encoding(target.read_bytes(), encoding, normalize=False)
        if text is None or damaged:
            logger.warning(f"[Shell] 重定向文件按 {encoding} 解码有损, 跳过自动转UTF-8: {target}")
            return
        with open(target, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        logger.info(f"[Shell] >重定向文件自动转UTF-8: {target} (原编码:{encoding})")
    except Exception as e:
        logger.warning(f"[Shell] >重定向文件转UTF-8失败: {target}: {e}")


def _parse_redirect_path(command: str, cwd: Optional[str] = None) -> Optional[Path]:
    """解析 Shell 命令中 >/>> 重定向的目标文件路径 — 小欧 2026-12-06 支持带引号路径

    旧实现先 `re.sub` 删掉所有带引号片段, 于是 `cmd > "D:\\a b\\out.txt"` 永远解析不到目标
    (带空格的路径全被当引号内容删掉), 重定向输出的 GBK 文件就不会被转成 UTF-8。
    现按字符扫描: 引号内的 > 不算重定向, 重定向目标允许引号包裹。
    """
    i, n = 0, len(command)
    while i < n:
        ch = command[i]
        if ch in ('"', "'"):
            j = i + 1
            while j < n and command[j] != ch:
                j += 1
            i = j + 1
            continue
        if ch == '>' and (i == 0 or command[i - 1] != '<'):
            j = i + 1
            if j < n and command[j] == '>':
                j += 1
            while j < n and command[j] in " \t":
                j += 1
            if j < n and command[j] in ('"', "'"):
                quote = command[j]
                k = j + 1
                while k < n and command[k] != quote:
                    k += 1
                path_str = command[j + 1:k]
            else:
                k = j
                while k < n and command[k] not in " \t|<>":
                    k += 1
                path_str = command[j:k]
            if not path_str or path_str.startswith('&'):
                return None  # 2>&1 之类的句柄重定向, 不是文件
            if '?' in path_str or '*' in path_str or '|' in path_str:
                return None
            p = Path(path_str)
            if not p.is_absolute():
                base = Path(cwd) if cwd else Path.cwd()
                p = base / p
            return p
        i += 1
    return None


# ═══════════════════════════════════════════════════════
#  llm_data 构建（来自小欧 2026-06-22）
# ═══════════════════════════════════════════════════════

def _build_execute_shell_command_llm_data(
    exec_code: str, duration_ms: int, command: str = "", returncode: int = 0,
    shell_type: str = "ps7",
    err_code: str = "", detail: str = "", timeout: int = 0, cwd: str = "",
    output_len: int = 0, stderr_len: int = 0, hint: str = "",
    *,
    cmd_short: str,
    shell_type_switch: str = "",
) -> Dict[str, Any]:
    """execute_shell_command 的 llm_data 构建函数
    cmd_short: 命令预览（由调用者构造传入）
    shell_type_switch: 三路路由改变了 shell_type 时的切换说明(空=未切换)"""
    logger.debug(f"[Shell] _build llm: cmd_len={len(command)}, exec_code={exec_code}, rc={returncode}")
    # 2026-10-05 小欧: params存完整command(原存cmd_short缩写致LLM无法核对命令) — 小欧 2026-10-05
    _act_params = {"command": command}
    if shell_type:
        _act_params["shell_type"] = shell_type
    if timeout:
        _act_params["timeout"] = timeout
    if cwd:
        _act_params["cwd"] = cwd
    _switch_metric = {"shell_type_switch": {"text": shell_type_switch}} if shell_type_switch else {}
    # 2026-11-15 小欧 - 切换说明追加到 summary 尾部(用户要求留痕附加信息放 summary 尾巴)
    _switch_suffix = f"；切换为{shell_type_switch}" if shell_type_switch else ""
    if exec_code == "error":
        _detail = detail or (f"退出码{returncode}" if returncode is not None else "执行异常")
        return {
            "summary": f"执行Shell命令{cmd_short}，失败{_switch_suffix}",
            "action": {"tool": "bash", "tool_zh": "执行", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": err_code or ERR_SHELL_EXEC, "detail": _detail, "hint": hint if hint else "请检查命令语法和参数"},
            "duration_ms": duration_ms,
            "metrics": {"exit_code": {"value": returncode, "text": f"退出码{returncode}"}, **_switch_metric},
        }
    if exec_code == "warning":
        _warn_msg = detail or f"退出码{returncode}，标准错误{stderr_len}字符"
        # 2026-12-08 小欧 - warning summary 保持原文(嵌 _warn_msg), detail 与 summary 同源;
        #   stderr 长度入 metrics 结构化承接
        return {
            "summary": f"执行Shell命令{cmd_short}，部分成功：{_warn_msg}{_switch_suffix}",
            "action": {"tool": "bash", "tool_zh": "执行", "params": _act_params},
            "status": {"exec_code": "warning", "message": "完成但有警告", "code": err_code or "", "detail": _warn_msg, "hint": hint},
            "duration_ms": duration_ms,
            "metrics": {"exit_code": {"value": returncode, "text": f"退出码{returncode}"}, "stderr_len": {"value": stderr_len, "text": f"stderr {stderr_len}字符"}, **_switch_metric},
        }
    # 2026-10-05 小欧 - 单通道去数字化: summary 去 `退出码{returncode}，输出{output_len}字符`,
    #   统一 `执行Shell命令{cmd_short}，成功`; 两数在 metrics 统计段呈现(通用渲染)
    return {
        "summary": f"执行Shell命令{cmd_short}，成功{_switch_suffix}",
        "action": {"tool": "bash", "tool_zh": "执行", "params": _act_params},
        "status": {"exec_code": "success", "message": "成功", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {"exit_code": {"value": returncode, "text": f"退出码{returncode}"}, "output_len": {"value": output_len, "text": f"输出{output_len}字符"}, **_switch_metric},
    }


def _fix_encoding(text: str) -> str:
    """编码修复：检测并修复中文乱码 — 小沈 2026-07-08 — 2026-07-09 修复:去掉CJK双通道检测(会产生误报)"""
    if not text:
        return text
    try:
        text.encode('utf-8')
        return text
    except UnicodeEncodeError:
        for enc in ('gbk', 'gb2312', 'latin-1'):
            try:
                return text.encode('latin-1').decode(enc)
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
        return text


# 注意: OBS_SHELL_MAX_ROWS×OBS_SHELL_MAX_ROW_CHARS=200K
#       展示上限, tool截断10K(stdout)/1.5K(stderr 头400+尾1100)保守对齐,
#       试用后再视需调整(2026-07-23; 2026-10-27 stdout 50K→10K; 2026-11-27 stderr 2K→1.5K 改头尾双向)
def _truncate_shell_field(text: str, max_chars: int, *, tail_chars: int = 0) -> tuple[str, bool]:
    """shell 工具输出截断(行边界收口): 超 max_chars 按头尾预算保留两端, 中间省略处追加说明 — 小欧 2026-07-23
    默认 tail_chars=0 走原 head-only 路径(stdout 零退化); tail_chars>0 启头尾双向(stderr),
    头预算由 max_chars-tail_chars 派生, 不另设参数(YAGNI)。
    头尾都对齐行边界, 避免 LLM 看到半截行; 说明放两端之间, 明写各端保留量与省略量。
    注意: OBS_SHELL_MAX_ROWS(200)×OBS_SHELL_MAX_ROW_CHARS(1000)=200K 是formatter展示上限;
          tool截断10K(stdout)/1.5K(stderr)为存储保护值, 低于展示上限 — 小欧-2026-11-27"""
    if len(text) <= max_chars:
        return text, False
    if tail_chars <= 0:
        cut = text[:max_chars].rfind('\n')
        if cut <= 0:
            cut = max_chars
        note = f"\n...[shell输出截断: 原文{len(text)}字符, 保留{cut}字符]...\n"
        return text[:cut] + note, True
    # 头尾双向: 头预算=总量-尾预算(派生), 两端均收口到行边界
    head = text[:max_chars - tail_chars]
    _cut = head.rfind('\n')
    if _cut > 0:
        head = head[:_cut]
    tail = text[-tail_chars:]
    _nl = tail.find('\n')
    if 0 <= _nl < len(tail) - 1:
        tail = tail[_nl + 1:]
    omitted = len(text) - len(head) - len(tail)
    note = (f"\n...[shell输出截断: 原文{len(text)}字符, "
            f"保留头{len(head)}+尾{len(tail)}字符, 中间省略{omitted}字符]...\n")
    return head + note + tail, True


# 已知良性stderr模式白名单（不触发warning）— 小欧 2026-07-08
_BENIGN_STDERR_PATTERNS = [
    "Non-authoritative answer",
    "DeprecationWarning",
    "UserWarning",
    "FutureWarning",
    "Info:",
    "Note:",
]

def _filter_benign_stderr(stderr: str) -> str:
    """过滤已知良性stderr行 — 小欧 2026-07-08"""
    if not stderr:
        return ""
    lines = stderr.splitlines()
    filtered = [l for l in lines if not any(p in l for p in _BENIGN_STDERR_PATTERNS)]
    return "\n".join(filtered)


# 真实错误信号白名单(词边界正则, 防 "no error"/"Error-free" 误伤) — 小欧 2026-08-08 实证版
# 用于 error 分支双字段判别: stderr/stdout 含真实错误才判 error, 无错误但 stdout 有产出降 warning
_REAL_ERROR_MARKERS = (
    # Python 异常
    r"\bTraceback\b", r"\bSyntaxError\b", r"\bImportError\b",
    r"\bModuleNotFoundError\b", r"\bFileNotFoundError\b", r"\bPermissionError\b",
    r"\bUnicodeEncodeError\b", r"\bAttributeError\b", r"\bKeyError\b",
    r"\bValueError\b", r"\bTypeError\b", r"\bIndexError\b", r"\bOSError\b",
    # shell / 命令级错误
    r"\bnot recognized\b", r"\bcommand not found\b", r"\bParserError\b",
    r"\bfatal\b", r"\bunexpected EOF\b", r"\bcould not find\b",
    r"\bArgument list too long\b", r"\bNo package found\b",
    # Windows / 注册表
    r"(?<!no )\bERROR\b", r"\bCannot find\b", r"\b无法找到\b",
    # 2026-08-09 - 小欧 - task005核查: 0x[0-9a-fA-F]{8} 过宽(任意8位hex误匹配哈希/内存地址/颜色值),
    #   收紧为仅HRESULT失败段 0x8XXXXXXX 与 NTSTATUS失败段 0xCXXXXXXX (实测 0x80070005/0xC0000022 命中,
    #   0x1a2b3c4d/0xFF0000FF/0x000002A1... 不命中); 前缀白名单(8004/8007/C000列表)会漏 0x80004005(E_FAIL)
    #   等真实错误码, 故用段匹配替代白名单 — 小欧 2026-08-09
    r"\b0x(?:8[0-9a-fA-F]{3}|C[0-9a-fA-F]{3})[0-9a-fA-F]{4}\b",
    # 中文命令未找到 / 可运行程序缺失
    r"不是内部或外部命令", r"不是可运行的程序", r"无法将.*项识别为",
    # PowerShell cmdlet 报错动词 — 小欧 2026-08-09 收紧: cmdlet 名后须紧跟冒号(真实错误消息行首格式)
    # 原为"纯词边界(bare cmdlet 名)", 正常输出仅含 cmdlet 名会被误判 error; 收紧为 "名 : " 后仅命中真实报错。
    # 2026-08-09 - 小欧 - 收尾三审: Add-Type 亦属 cmdlet 一并收紧(原遗漏于异常类型组);
    #   \s* 含换行可跨行误命中, 统一改 [ \t]* 仅匹配同行内空白(ASCII冒号为PS错误分隔符, 全角不适用)。
    r"\bInvalidOperation\b", r"\bMethodInvocationException\b",
    r"\bAdd-Type\b[ \t]*:", r"\bGet-ChildItem\b[ \t]*:", r"\bForEach-Object\b[ \t]*:",
    r"\bGet-CimInstance\b[ \t]*:", r"\bNew-Object\b[ \t]*:", r"\bSort-Object\b[ \t]*:",
    r"\bGet-WinEvent\b[ \t]*:", r"\bSet-ItemProperty\b[ \t]*:", r"\bGet-Process\b[ \t]*:",
    # 中文
    r"\b失败\b", r"\b读取失败\b",
)

def _contains_real_error(text: str) -> bool:
    """检测文本是否含真实错误信号(词边界) — 小欧 2026-08-08 实证版
    覆盖 stderr/stdout 双字段: 任一含真实错误信号即判 error, 防良性降级误伤真实失败"""
    if not text:
        return False
    return any(re.search(m, text, re.IGNORECASE) for m in _REAL_ERROR_MARKERS)

def _has_output(text: str) -> bool:
    """stdout 是否有实质产出(strip 后非空) — 小欧 2026-08-08
    用 strip 非空而非长度阈值, 规避 "PDF报告已生成" 等短产出被误判无产出"""
    return bool(text and text.strip())


def _shell_mismatch_hint(shell_type: str, stderr: str) -> str:
    """检测shell语法混用，返回针对性hint — 小欧 2026-07-28"""
    _not_found = r'(不是内部或外部命令|不是可运行的程序|not recognized|not an internal|is not recognized|not a valid command|command not found)'
    if not re.search(_not_found, stderr, re.IGNORECASE):
        return ""
    if shell_type == "cmd":
        return "命令可能包含PowerShell语法，建议设置shell_type='ps7'或shell_type='ps5'"
    elif shell_type in ("ps7", "ps5"):
        return "命令可能包含CMD语法，建议设置shell_type='cmd'"
    elif shell_type == "bash":
        return "命令可能包含Windows本地语法，建议设置shell_type='ps7'或shell_type='cmd'"
    return ""


def _nested_powershell_hint(command: str, shell_type: str) -> str:
    """ps7/ps5 命令里又嵌套 powershell -command \"...\" 时给提示。

    病根(2026-12-05 实测): 外层 pwsh -Command 已在 PowerShell 中, 命令里再写
      powershell -command "Get-ChildItem ... { $_.Length ... }"
    双引号内的 $_ 被外层 PowerShell 当变量展开为空 → 传给内层变成 .Length →
    "无法将 .Length 识别为 cmdlet" → LLM 误判成"bash tool 把 $_ 剥掉了"反复重试。
    这是 PowerShell 双引号语义, 工具层不改命令, 只提示正确写法。 — 小欧-2026-12-05
    """
    if shell_type not in ("ps7", "ps5"):
        return ""
    if not re.search(r'(?i)\b(?:powershell|pwsh)\s+-command\s*"', command):
        return ""
    return ("命令里嵌套了 powershell -command \"...\"：外层 PowerShell 会把双引号内的 $_ 展开为空，"
            "导致 .Length 之类错误。请直接写原生 PowerShell 命令或写入 .ps1 文件执行。")


def _strip_quoted_content(command: str) -> str:
    """剥离引号内内容(替换为空格), 供三路检测只看引号外命令结构 — 小欧 2026-11-06

    背景: _looks_like_* 原在整条命令上 re.search, 引号内命令名(如 echo "grep")误判路由。
    剥离后引号内不参与匹配, 消除字符串字面量误判; 引号外命令结构不变, 不影响真实检测。"""
    result = []
    in_dq = False
    in_sq = False
    for ch in command:
        if in_dq:
            if ch == '"':
                in_dq = False
                result.append(ch)
            else:
                result.append(' ')
            continue
        if in_sq:
            if ch == "'":
                in_sq = False
                result.append(ch)
            else:
                result.append(' ')
            continue
        if ch == '"':
            in_dq = True
            result.append(ch)
            continue
        if ch == "'":
            in_sq = True
            result.append(ch)
            continue
        result.append(ch)
    return ''.join(result)



def _find_bash() -> Optional[str]:
    """查找可用bash解释器（Git Bash->bin/bash.exe, 其次PATH中的bash, 最后SHELL环境变量中找bash）— 小欧 2026-07-28
    2026-12-17 小欧 - PATH 回落排除 WindowsApps WSL bash: WSL 实测 ping 等命令永久卡死(占死宿主后台槽),
    路径/命令语义与 Windows 完全不同, 静默降级 WSL 即事故 — 小欧-2026-12-17"""
    git = shutil.which("git")
    if git:
        git_bash = os.path.join(os.path.dirname(os.path.dirname(git)), "bin", "bash.exe")
        if os.path.isfile(git_bash):
            return git_bash
    path_bash = shutil.which("bash")
    # WindowsApps\bash.exe 是 WSL 启动器非 Windows bash; 无 Git 机器宁可回落 SHELL/None 也不进 WSL
    if path_bash and f"{os.sep}WindowsApps{os.sep}" not in path_bash:
        return path_bash
    shell_env = os.environ.get("SHELL")
    if shell_env and os.path.isfile(shell_env) and 'bash' in os.path.basename(shell_env).lower():
        return shell_env
    return None


# ═══════════════════════════════════════════════════════
#  _looks_like_bash — 检测命令是否像bash命令
# ═══════════════════════════════════════════════════════


def _looks_like_bash(command: str) -> bool:
    """检测命令是否包含bash特有模式（Linux风格语法）

    检测Linux风格语法特征，确定是否应该路由到bash:
    - 特定命令: mkdir -p, find . -name, grep, head -n, tail -n, chmod
    - 解释器: python3, pip3, apt, conda
    - 网络工具: wget, curl -o
    - 配置命令: ./configure, Makefile
    - 注意: cmd.exe的目标命令如dir, tasklist, systeminfo显示为非bash

    Args:
        command: 要检查的命令字符串

    Returns:
        bool: 如果检测到bash特征返回True，否则False
    """
    if not command:
        return False

    cmd_lower = _strip_quoted_content(command).lower()

    # bash特有命令（Linux风格语法）— 正则匹配灵活覆盖各种变体
    bash_patterns = [
        r'\bmkdir -p\b',           # mkdir -p 目录
        r'\bfind\b.*-name\b',      # find . -name
        # 2026-12-04 小欧 - 命令名锚到语句起始, 排除 git 子命令/路径子串误命中(git grep / ls-remote):
        r'(?:^|[;&|])\s*grep\b',  # grep(git grep 是 git 子命令, 非行首不命中)
        r'(?:^|[;&|])\s*head\b',  # head -n
        r'(?:^|[;&|])\s*tail\b',  # tail -n
        r'\bchmod\b',             # chmod
        r'(?:^|[;&|])\s*python(?=\s+(?:\.?/|~/))',  # python+Linux风格路径(/|./|~/): 裸python是跨平台命令(Windows ps7同样合法), 仅当带Linux风格路径才判bash — 小欧 2026-08-06 BugFix
        r'(?:^|[;&|])\s*python3\b',      # python3(Linux独有解释器, Windows无python3可执行) — 小欧 2026-08-06
        r'(?:^|[;&|])\s*python\s3\b',    # python 3 (space)
        r'(?:^|[;&|])\s*pip3\b',    # pip3(要求作为命令起始token, 避免echo "pip3"误判) — 小欧 2026-08-06 修复
        r'\bapt\b',               # apt
        r'\bapt-get\b',           # apt-get
        r'\bconda\b',             # conda
        r'\bdep\b',               # dep
        r'\bwget\b',              # wget
        r'\bcurl\b.*?-o\b',       # curl -o
        r'\b\./.*configure\b',    # ./configure
        r'\b\./Makefile\b',       # ./Makefile
        r'\b\./setup\.py\b',       # setup.py
        r'\bmake\b',              # make命令
        r'\bcmake\b',             # cmake命令
        r'\brm\s+-rf\b',          # rm -rf
        r'\bmv\s+.*\.\.\b',       # mv ./to/../
        # ── 新增: ls/wc（CMD用dir/find /c替代，bash独有） ── 小欧 2026-07-30
        r'(?:^|[;&|])\s*ls\b(?!-)',  # ls -la; (?!-) 排除 git ls-remote 等子命令 — 小欧-2026-12-04
        r'\bwc\b',                # wc -l（CMD用find /c）
    ]

    for pattern in bash_patterns:
        if re.search(pattern, cmd_lower, re.IGNORECASE):
            return True

    return False


def _looks_like_ps(command: str) -> bool:
    """检测命令是否像PowerShell命令

    检测Windows PowerShell特有语法特征，确定是否应该路由到PowerShell:
    - Verb-Noun cmdlet: Get-Process, Set-Content, Select-Object
    - PS环境变量: $env:PATH, $env:USERPROFILE
    - PS全局变量: $global:MyVar
    - PS函数定义: function MyFunc { ... }
    - PS自动变量: $_
    - .NET类型调用: [Math]::Round(), [Environment]::GetFolderPath()
    - Write-* cmdlets: Write-Host, Write-Output, Write-Error, Write-Warning
    - Out-* cmdlets: Out-String, Out-File, Out-Default
    - Format-* cmdlets: Format-Table, Format-List, Format-Wide

    Args:
        command: 要检查的命令字符串

    Returns:
        bool: 如果检测到PowerShell特征返回True，否则False
    """
    if not command:
        return False

    cmd_lower = _strip_quoted_content(command).lower()

    # PowerShell特有命令（Windows PowerShell语法）— 正则匹配灵活覆盖各种变体
    ps_patterns = [
        # Verb-Noun cmdlet: 只匹配PowerShell已知动词前缀, 避免误判普通连字符命名(如project-x/hello-world) — 小欧 2026-08-06 修复
        r'\b(?:get|set|new|add|remove|select|write|read|start|stop|restart|invoke|convert|copy|move|format|clear|output|enter|exit|wait|prompt|show|hide|ping|trace|assert|join|sort|group)-[a-z]{2,}\b',
        r'\btest-(?:path|connection|json|netconnection|service|webrequest|modulemanifest)\b',  # Test-*确切cmdlet(避免test-case误判) — 小欧 2026-08-06
        r'\$env:\w+',                   # PS环境变量: $env:PATH, $env:USERPROFILE
        r'\$global:\w+',                # PS全局变量: $global:MyVar
        r'\bfunction\s+\w+',           # PS函数定义
        r'\$_',                        # PS自动变量: $_
        r'\[.*?\]::',                  # .NET类型调用: [Math]::Round(), [Environment]::GetFolderPath()
        r'\bwrite-(host|output|error|warning)\b',   # Write-* cmdlets
        r'\bout-(string|file|default)\b',           # Out-* cmdlets
        r'\bformat-(table|list|wide)\b',            # Format-* cmdlets
    ]

    for pattern in ps_patterns:
        if re.search(pattern, cmd_lower, re.IGNORECASE):
            return True

    return False


def _looks_like_cmd(command: str) -> bool:
    """检测命令是否像CMD命令

    检测Windows CMD特有语法特征，确定是否应该路由到CMD:
    - Windows特有环境变量: %PATH%, %TEMP%等（CMD才有的变量引用语法）
    - CMD特有循环语法: for %i in, for /f %i in
    - CMD特有命令: where, wmic, reg query/add/delete/import/export, attrib, tasklist, taskkill, msieexec, diskpart, bcdedit, echo %var, set var=value, pushd/popd, assoc/ftype, findstr
      (注: systeminfo 已于 2026-08-07 移出CMD特征, 改走PS7引擎 — 小欧)
    - CMD特有入口点: cmd.exe /c
    - CMD特有文件操作: copy, del, rd
    已知局限(2026-12-10 记录, 出问题时凭此修改): 触发词为全串关键词搜索而非命令名解析,
    无引号参数恰为 copy/del/rd 时(echo copy/Write-Host copy)会误判 CMD, 仅 shell_type=None
    自动模式受影响, 显式指定不受影响(引号内容先剥离不参与判定); xcopy/robocopy 因 copy 前
    无词边界不在覆盖内, 回落默认 ps7(普通调用在 PS 下亦可执行, 混 %VAR% 等 CMD 语法时由
    其他模式纠正) — 小欧 2026-12-10

    Args:
        command: 要检查的命令字符串

    Returns:
        bool: 如果检测到CMD特征返回True，否则False
    """
    if not command:
        return False

    cmd_lower = _strip_quoted_content(command).lower()

    # CMD特有命令（Windows CMD语法）— 正则匹配灵活覆盖各种变体
    cmd_patterns = [
        r'%\w+%',                      # 环境变量: %PATH%, %TEMP%等
        r'\bfor\b(?:/\w+)*\s+%[a-z]\s+in\b',  # FOR循环: for %i in, for /f %i in
        r'\bwhere\s+\w+',             # 命令查找: where git, where python
        r'\bwmic\b',                   # Windows管理工具
        r'\breg\s+(query|add|delete|import|export)\b',  # 注册表操作
        r'\battrib\b',                 # 文件属性操作
        r'\btasklist\b',               # 进程列出
        r'\btaskkill\b',               # 进程终止
        r'\bmsiexec\b',                # MSI安装程序
        r'\bdiskpart\b',               # 磁盘分区
        r'\bbcdedit\b',                # 启动配置
        r'\becho\s+%',                 # 输出环境变量: echo %PATH%
        r'\bset\s+\w+=',              # 变量定义: set MYVAR=value
        r'\b(?:pushd|popd)\b',         # 目录栈操作
        r'\b(?:assoc|ftype)\b',        # 文件关联: assoc, ftype
        r'\btype\s+\S+[.\/\\]\S+',     # 文件内容显示(CMD type=cat; 仅当带文件路径时判CMD, 避免bash/python type误判) — 小沈 2026-07-29, 小欧 2026-08-06 修复
        r'\bfindstr\b',                # 字符串搜索
        r'\bcmd\.exe\b',               # CMD入口点
        r'\b(copy|del|rd)\b(?!-)',     # 文件操作(xcopy/robocopy 无词边界不覆盖, 局限见函数 docstring) — 小欧 2026-12-10
    ]

    for pattern in cmd_patterns:
        if re.search(pattern, cmd_lower, re.IGNORECASE):
            return True

    return False


# ═══════════════════════════════════════════════════════
#  shell() — 主函数（v2 引擎版）
# ═══════════════════════════════════════════════════════


def _host_error_result(e, t0, processed_command, shell_type, timeout, cwd,
                       cmd_short, switch):
    """宿主路径失败的统一 error 结构(PS/CMD/bash 三分支共用, 消除重复)。

    not_found: which 校验后程序/解释器消失等竞态, 不是"宿主故障", 单独提示;
    其余 HostError: 宿主启动/通信/接收超时, 系统自愈重建并给排查 hint。
    """
    d = int((_time_mod.perf_counter() - t0) * 1000)
    if getattr(e, "kind", "host") == "not_found":
        detail = f"命令程序不存在: {e}"
        hint = "请检查命令或解释器是否已安装且在 PATH 中"
    else:
        detail = f"进程宿主不可用: {e}"
        hint = "宿主进程异常, 系统会自动重建; 若反复出现请查看 logs/proc_host.log"
    llm = _build_execute_shell_command_llm_data(
        "error", d, processed_command, -1, shell_type, ERR_SHELL_EXCEPTION,
        detail, timeout=timeout, cwd=cwd or "", hint=hint,
        cmd_short=cmd_short,
        shell_type_switch=switch)
    return build_error(data={}, llm_data=llm)


_PS_UTF8_PREFIX = (
    "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); "
    "$OutputEncoding=[System.Text.UTF8Encoding]::new($false); "
)  # PS 输出编码前置(2026-12-10 实测: git 管道输出坏字22→0)


def _with_utf8_output_encoding(command: str) -> str:
    """PS 命令前置 UTF-8 设置: 管道默认按 cp936 解码原生命令 utf-8 输出, 中文在管道环节损坏 — 小欧 2026-12-10

    param()/using 语句必须居首, 这类命令跳过前缀原样执行。
    """
    if command.lstrip().lower().startswith(("param(", "using ")):
        return command
    return _PS_UTF8_PREFIX + command


def _is_minor_encoding_damage(verdict: Any, text: str) -> bool:
    """坏字节是否个位数且占比≤1%(只记注记不降级); 无损歧义(damaged=0)返回 False 仍降级 — 小欧 2026-12-10"""
    damaged = getattr(verdict, "damaged", 0) or 0
    return 0 < damaged < 10 and damaged * 100 <= max(len(text), 1)


def _run_in_host(argv, cwd, env, remaining):
    """前台经进程宿主执行一条命令, 返回解码后的
    (stdout_str, stderr_str, stdout_verdict, stderr_verdict, timed_out, truncated, returncode)。
    verdict 必须上抛, 否则控制台输出编码损坏静默 — 小欧 2026-12-07

    client.run 只回 truncated 标记(见其 run 文档), 留痕在此统一补齐; timeout 保留小数,
    不做 int 截断(否则 timeout=2 的预算被砍成 1s, 1.5s 命令被误杀)。
    """
    stdout_b, stderr_b, timed_out, truncated, returncode = client.run(
        argv, cwd=cwd, env=env, timeout=max(1.0, remaining))
    if truncated:
        stderr_b += TRUNCATED_NOTE
    stdout_s, stdout_v = _decode_text_with_verdict(stdout_b)
    stderr_s, stderr_v = _decode_text_with_verdict(stderr_b)
    return (_fix_encoding(stdout_s), _fix_encoding(stderr_s),
            stdout_v, stderr_v, timed_out, truncated, returncode)


def shell(
    command: str, shell_type: Literal["ps7", "ps5", "cmd", "bash", None] = None,
    timeout: Optional[int] = None, cwd: Optional[str] = None,
    success_codes: Optional[list[int]] = None,
    background: bool = False,
) -> Dict[str, Any]:
    """执行 Shell 命令（去池化版: 每命令独立子进程跑完即销毁）

    参数:
        command:     命令字符串
        shell_type:  "ps7"/"ps5"/"cmd"/"bash" 显式指定则严格使用; None(默认)=按命令特征自动校正
        timeout:     超时秒数, 范围 1-600(超上限钳制为600继续执行并报warning); None=未显式传(前台兜底60秒, 后台无超时) — 商量-2026-11-13, 小欧-2026-12-10
        cwd:         工作目录绝对路径
        background:  True=后台运行并立即返回(默认无超时, 显式 timeout 才生效)

    返回:
        build_success / build_error / build_warning 标准格式
        data: {stdout, stderr}（原始输出; returncode/shell_type/duration_ms 在 llm_data, 不在 data）
        background=true 时: data={shell_id, output_file}(定位指针; metrics 只放统计)
        llm_data: 完整 status/metrics/summary（含 returncode/exit_code、shell_type、duration_ms）
    """
    # 2026-11-22 小欧 - 消费沙箱预检纯静态结果(sandbox_resolve 经 ContextVar 注入): 预检只做静态检查
    #   不执行不弹窗不拦截, 结果经此渠道给本工具自行处理——记录日志供排查, 不阻断正常业务。
    _precheck_info = get_current_precheck_info()
    if _precheck_info:
        logger.info(f"[Shell] 沙箱预检纯静态结果: command_head={str(_precheck_info.get('command_head', ''))[:120]!r}, "
                    f"danger_intent={_precheck_info.get('danger_intent')}, "
                    f"timeout_over_limit={_precheck_info.get('timeout_over_limit')}, "
                    f"readonly_whitelisted={_precheck_info.get('readonly_whitelisted')}")
    # ── 阶段 1【通用】: 参数校验 ──
    # 2026-11-13 商量(复核修正): timeout 语义归一 — None=未显式传(前台兜底60秒, 后台无超时),
    #   不再用 "60 即默认" 的魔法值猜测; 显式传 60 的后台命令照常生效60秒超时。
    _timeout_explicit = timeout is not None
    if not _timeout_explicit:
        timeout = 60   # 前台默认(后台分支按 _timeout_explicit 判定无超时)
    # 2026-12-10 小欧 - 超上限容错: 钳制到上限继续执行, 结果报 warning(旧: 整单拒绝浪费一轮调用)
    _timeout_note = ""
    _max_timeout = TIMEOUT_RANGES_SECONDS["bash"][1]
    if isinstance(timeout, int) and timeout > _max_timeout:
        _timeout_note = f"timeout {timeout}秒超过上限{_max_timeout}秒, 已按{_max_timeout}秒执行"
        logger.warning(f"[Shell] {_timeout_note}")
        timeout = _max_timeout
    timeout_valid, timeout_err, _ = validate_timeout(timeout, "bash")
    t0 = _time_mod.perf_counter()
    _cmd_limit = EXECUTE_SHELL_OUTPARM_LIMIT_CMD
    # 2026-10-05 小欧: 掐中保尾替代掐头去尾(原式拼出不连续文本致LLM误认相邻内容) — 小欧 2026-10-05
    if command and len(command) > _cmd_limit:
        cmd_short = (
            command[:_SHELL_CMD_HEAD]
            + f"…(已截{len(command) - _cmd_limit}字符) "
            + command[-_SHELL_CMD_TAIL:]
        )
    else:
        cmd_short = command or "(空命令)"

    if not timeout_valid:
        llm = _build_execute_shell_command_llm_data("error", 0, command, -1,
            shell_type, ERR_PARAMETER_INVALID, timeout_err,
            timeout=timeout, cwd=cwd or "", hint="请检查timeout参数", cmd_short=cmd_short)
        return build_error(data={}, llm_data=llm)

    # shell_type 已由调用层 tools_alias_mapper.normalize_params 归一(执行前); 此处仅兜底:
    #   任何非标准值一律按 None 处理走阶段 1.1 三路自动检测, 绝不落入 else 分支被当成 bash 静默执行。
    if shell_type not in ("ps7", "ps5", "cmd", "bash"):
        shell_type = None

    stripped_command = command.strip() if command else ""
    processed_command = stripped_command

    # ── 阶段 1.0a【通用】: 通用预处理 — 小欧 2026-07-30; 2026-08-06 引号感知修复 ──
    #  python3 → python（引号感知，仅替换引号外的python3；复用shell_engine._replace_python3_safe，DRY）
    processed_command, _python3_cnt = _replace_python3_safe(processed_command)

    if not stripped_command:
        d = int((_time_mod.perf_counter() - t0) * 1000)
        llm = _build_execute_shell_command_llm_data("error", d, command or "", -1,
            shell_type, ERR_PARAMETER_EMPTY, "要执行的命令不能为空",
            timeout=timeout, cwd=cwd or "", hint="请提供要执行的命令", cmd_short=cmd_short)
        return build_error(data={}, llm_data=llm)

    if "\x00" in command:
        d = int((_time_mod.perf_counter() - t0) * 1000)
        llm = _build_execute_shell_command_llm_data("error", d, command, -1,
            shell_type, ERR_PARAMETER_INVALID, "命令包含空字符(null byte),拒绝执行",
            timeout=timeout, cwd=cwd or "", hint="命令不能包含空字符(null byte)", cmd_short=cmd_short)
        return build_error(data={}, llm_data=llm)

    if cwd and not os.path.isdir(cwd):
        cwd = _resolve_safe_cwd(cwd)

    # ── 阶段总览 ── 小欧 2026-08-06; 2026-11-15 删除 stage 1.2
    #   stage 1.0  参数校验
    #   stage 1.0a 通用预处理（python3→python 确定性名称映射，仅此一处）
    #   stage 1.1  shell_type 尊重调用方（不做自动改写；不匹配由失败 hint 引导）
    #   stage 2    安全检查
    #   stage 3    执行（ps7/ps5引擎 / cmd.bat / bash 非登录 shell，三路无嵌套检测）
    #   stage 4    后处理
    #
    # ── 阶段 1.1【通用】: 仅未指定(None)自动校正, 显式指定严格尊重 ── 小欧 2026-12-04
    #   三路检测原对显式类型也静默改写: 命令名跨平台(ls-remote 是 git 子命令、python 四种 shell
    #   都合法), 关键词判据必然误判, 且调用方看不到改写原因而反复绕圈(2026-12-04 实测)。
    #   现改为: 显式指定则原样执行; 未指定(None)才按收紧后的判据推断, 都不像回落 ps7。
    #   校正结果经 shell_type_switch 回报供调用方学习; 显式模式无留痕。
    _shell_type_switch = ""
    if shell_type is None:
        _route_reason = ""
        if _looks_like_bash(processed_command) and _find_bash():
            shell_type = "bash"
            _route_reason = "command 命令是 bash 特征"
        elif _looks_like_cmd(processed_command):
            shell_type = "cmd"
            _route_reason = "command 命令是 cmd 特征"
        elif _looks_like_ps(processed_command):
            shell_type = "ps7"
            _route_reason = "command 命令是 PowerShell 特征"
        else:
            shell_type = "ps7"
        _shell_type_switch = (
            f"{_route_reason}，自动选用 {shell_type}" if _route_reason
            else f"无明确特征，默认选用 {shell_type}"
        )
        logger.info(f"[Shell] 默认模式自动校正: {_shell_type_switch}, cmd={cmd_short}")

    # ── 阶段 2【通用】: 安全检查 ──
    # 2026-10-16: 危险层与中风险层已独立, 两层都查取最严(危险层优先)。
    #   protected_pids 形参已删 — 自杀检查归 app/safety/shell_process_guard.py.check_shell_self_kill,
    #   在 path_tool_safety_checker.check_before_execute 里先于本层执行, 故此处不再重复判定。
    safety = check_shell_danger_command(processed_command, shell_type) or \
        check_shell_risk_command(processed_command, shell_type)
    if safety:
        d = int((_time_mod.perf_counter() - t0) * 1000)
        if safety.blocked:
            llm = _build_execute_shell_command_llm_data("error", d, processed_command, -1,
                shell_type, ERR_SHELL_INJECTION, safety.message,
                timeout=timeout, cwd=cwd or "", hint="命令被安全规则拦截，可缩小操作范围后重试", cmd_short=cmd_short,
                shell_type_switch=_shell_type_switch)  # 2026-10-14 小欧 - hint 修事实复述: 原只说"被拦截"(detail 已讲规则), 补换策略 — 小欧-2026-10-14
            return build_error(data={}, llm_data=llm)
        if safety.needs_confirm:
            logger.warning(f"[Shell] 中风险命令本级放行(确认由上游安全门禁承担, 无弹窗非缺陷): {safety.message}")

    # ── 阶段 2.5【后台专属】: 安全收紧 — 商量 2026-11-13 ──
    #  后台命令天然长驻/高影响: 中风险(需确认)命令在无值守场景弹窗会挂死,
    #  故后台分支对 needs_confirm 一律拒绝(仅白名单级放行), 不弹窗。
    if background and safety and safety.needs_confirm:
        d = int((_time_mod.perf_counter() - t0) * 1000)
        llm = _build_execute_shell_command_llm_data("error", d, processed_command, -1,
            shell_type, ERR_SHELL_INJECTION, f"后台命令安全等级不足: {safety.message}",
            timeout=timeout, cwd=cwd or "",
            hint="该命令需人工确认, 不支持后台运行; 请去掉 background 参数前台执行",
            cmd_short=cmd_short,
            shell_type_switch=_shell_type_switch)
        return build_error(data={}, llm_data=llm)

    # ── 阶段 2.9【后台专属】: 转后台执行并立即返回 — 商量 2026-11-13 ──
    #  不占 _SHELL_PROC_SEM(前台并发槽), 不进 drain_until_exit(阻塞读);
    #  timeout 语义: 后台默认无超时, 显式传则生效(对齐 opencode)
    if background:
        _task_id = get_current_task_id() or ""

        def _argv_factory(cmd: str, workdir: Optional[str], outfile: str):
            """四种 shell 的后台装配(纯装配, 不启动): 返回 (argv, env), 由宿主 Popen。
            打开 outfile、句柄继承、脱离控制台都归宿主; .bat 落盘与编码仍须在主进程完成,
            因为 cmd.exe 读 .bat 用系统 OEM 编码, 宿主环境不保证 locale 一致 — 小欧-2026-11-27
            """
            try:
                if shell_type in ("ps7", "ps5"):
                    if shell_type == "ps5":
                        cmd = _translate_powershell_operators(cmd)
                    else:
                        cmd = _fix_ps7_assignment_operators(cmd)
                    exe = shutil.which("pwsh.exe" if shell_type == "ps7" else "powershell.exe") \
                          or shutil.which("powershell.exe" if shell_type == "ps7" else "pwsh.exe")
                    if not exe:
                        return None
                    return [exe, "-NoProfile", "-Command", cmd], _sanitize_env()
                if shell_type == "cmd":
                    # 启动脚本路径走 shell_background.bat_sidecar_path(与清理侧同一单源)
                    bat_path = shell_background.bat_sidecar_path(outfile)
                    with open(bat_path, "w", encoding=_bat_encoding(), errors="replace") as f:
                        f.write('@echo off\r\n' + cmd + '\r\n' + 'exit /b %errorlevel%\r\n')
                    # 原实现是 f'"{bat_path}"' + shell=True, 多一层 cmd 解析; 改 list 由宿主直接 CreateProcessW
                    return ["cmd.exe", "/c", bat_path], _sanitize_env()
                bash_exe = _find_bash()
                if not bash_exe:
                    logger.error("[bg_shell] bash 解释器未找到")
                    return None
                return [bash_exe, "--noprofile", "--norc", "-c", cmd], _sanitize_env()
            except Exception as e:
                logger.error(f"[bg_shell] 后台装配失败: {e}", exc_info=True)
                return None

        result = shell_background.run_shell_background(
            processed_command, shell_type, cwd, _task_id, cmd_short, _argv_factory,
            timeout=(timeout if _timeout_explicit else None),  # None=后台默认无超时, 显式传才生效 — 商量-2026-11-13
            success_codes=success_codes,
            session_id=get_current_session_id())  # 2026-12-05 小欧: 登记归属, 删会话按 session 级联
        if result is not None and result.get("llm_data"):
            # 只留痕"显式传入"的 timeout: 未显式传时局部 timeout 已被填成前台默认 60,
            # 后台实际无超时, 照抄会让历史核对与 LLM 误以为限时 60 秒 — 小欧-2026-11-21
            if _timeout_explicit:
                result["llm_data"]["action"]["params"]["timeout"] = timeout
            if _shell_type_switch:
                # 后台分支 llm_data 由 shell_background 构建, 在此补路由留痕(与前台同口径)
                result["llm_data"].setdefault("metrics", {})["shell_type_switch"] = {"text": _shell_type_switch}
                if result["llm_data"].get("summary"):
                    result["llm_data"]["summary"] += f"；{_shell_type_switch}"
        return result

    # ── 阶段 3【PS/CMD分支】: 执行 ──
    # 2026-11-06 小欧 - 去池化: 每条命令独立子进程跑完即销毁; 全局一个并发信号量管内存,
    #   拿名额有界等待(用工具剩余 timeout), 拿不到明确失败; try/finally 必还, 卡死只毁自己这次调用。
    _slot_acquired = False
    try:
        truncated = False      # 管道被孙进程持有导致的有界截断(必须回传为 _truncated) — 2026-11-04 小欧
        _remaining = timeout - (_time_mod.perf_counter() - t0)
        if not _SHELL_PROC_SEM.acquire(timeout=max(0.0, _remaining)):
            d = int((_time_mod.perf_counter() - t0) * 1000)
            llm = _build_execute_shell_command_llm_data("error", d, processed_command, -1,
                shell_type, ERR_SHELL_EXCEPTION,
                f"全局 shell 并发已达上限({_SHELL_MAX_PROCESSES}), 请稍后重试或减少并发",
                timeout=timeout, cwd=cwd or "", hint="宿主并发限流, 非命令本身错误", cmd_short=cmd_short,
                shell_type_switch=_shell_type_switch)
            return build_error(data={}, llm_data=llm)
        _slot_acquired = True
        _remaining = timeout - (_time_mod.perf_counter() - t0)  # 2026-11-06 小欧: 排队耗时后重算剩余, drain 用此值(总时长≤timeout)

        if shell_type in ("ps7", "ps5"):  # ── 【PS7/PS5】: 一次性子进程 — 2026-11-06 小欧 去池化
            if shell_type == "ps5":
                processed_command = _translate_powershell_operators(processed_command)
            else:
                processed_command = _fix_ps7_assignment_operators(processed_command)
            pwsh_exe = shutil.which("pwsh.exe" if shell_type == "ps7" else "powershell.exe")
            if not pwsh_exe:
                pwsh_exe = shutil.which("powershell.exe" if shell_type == "ps7" else "pwsh.exe")
            if not pwsh_exe:
                d = int((_time_mod.perf_counter() - t0) * 1000)
                llm = _build_execute_shell_command_llm_data("error", d, processed_command, -1,
                    shell_type, ERR_SHELL_EXCEPTION, "未找到 pwsh.exe/powershell.exe",
                    timeout=timeout, cwd=cwd or "", hint="请确认 PowerShell 已安装并在 PATH 中", cmd_short=cmd_short,
                    shell_type_switch=_shell_type_switch)
                return build_error(data={}, llm_data=llm)
            # 2026-11-26 小欧 - 进程宿主接入: PS 分支改走进程宿主, CreateProcessW 移出主进程;
            #   一命令一连接 + 独立 Job 杀整树; 宿主不可用按 error 返回, 不保留本地回退路径。
            try:
                stdout_str, stderr_str, stdout_v, stderr_v, timed_out, truncated, returncode = _run_in_host(
                    [pwsh_exe, "-NoProfile", "-Command", _with_utf8_output_encoding(processed_command)],
                    cwd, _sanitize_env(), _remaining)
            except client.HostError as e:
                return _host_error_result(
                    e, t0, processed_command, shell_type, timeout, cwd, cmd_short,
                    _shell_type_switch)

        elif shell_type == "cmd":  # ── 【CMD专属】: .bat 写盘 + 宿主执行 ──
            # 写入 .bat 执行，绕过 cmd.exe /c 的引号解析 bug — 小欧 2026-07-05
            # cmd.exe读.bat用的是系统OEM编码(中文Win=gbk)，utf-8写入会乱 — 小欧 2026-07-07
            # 2026-11-20 小欧: 落点改会话 temp 目录(用完即弃), 唯一文件名仍由 mkstemp 保证
            bat_encoding = _bat_encoding()
            bat_fd, bat_path = tempfile.mkstemp(suffix='.bat', text=True, dir=get_tool_dir("temp"))
            try:
                with os.fdopen(bat_fd, 'w', encoding=bat_encoding, errors='replace') as f:
                    f.write('@echo off\r\n')
                    f.write(processed_command + '\r\n')
                    f.write('exit /b %errorlevel%\r\n')
                child_env = _sanitize_env()  # PYTHONIOENCODING/PYTHONUTF8 已在 _sanitize_env 统一注入 — 小欧 2026-12-10
                # 2026-11-26 小欧 - .bat 写盘是纯文件 I/O, 留主进程; 执行交宿主, argv 不带 shell=True
                try:
                    stdout_str, stderr_str, stdout_v, stderr_v, timed_out, truncated, returncode = _run_in_host(
                        ["cmd.exe", "/c", bat_path], cwd, child_env, _remaining)
                except client.HostError as e:
                    return _host_error_result(
                        e, t0, processed_command, shell_type, timeout, cwd, cmd_short,
                        _shell_type_switch)
            finally:
                try:
                    os.unlink(bat_path)
                except OSError:
                    pass

        else:  # ── 【bash专属】: 进程宿主 + 非登录 shell(免 profile/rc 加载) ──
            bash_exe = _find_bash()
            if not bash_exe:
                d = int((_time_mod.perf_counter() - t0) * 1000)
                llm = _build_execute_shell_command_llm_data("error", d, processed_command, -1,
                    shell_type, ERR_SHELL_EXCEPTION, "bash解释器未找到(Git Bash/WSL)",
                    timeout=timeout, cwd=cwd or "", hint="请检查Git Bash或WSL是否安装", cmd_short=cmd_short,
                    shell_type_switch=_shell_type_switch)
                return build_error(data={}, llm_data=llm)
            # 2026-11-26 小欧 - bash 分支接入进程宿主, 与 PS 分支同构(见方案 7.2.5)
            try:
                stdout_str, stderr_str, stdout_v, stderr_v, timed_out, truncated, returncode = _run_in_host(
                    [bash_exe, "--noprofile", "--norc", "-c", processed_command],
                    cwd, _sanitize_env(), _remaining)
            except client.HostError as e:
                return _host_error_result(
                    e, t0, processed_command, shell_type, timeout, cwd, cmd_short,
                    _shell_type_switch)

        # ── 阶段 4【通用】: 后处理(UTF-8 编码修复) ──
        # 小欧 2026-07-20: 依规则删除 SHELL_OUTPUT_MAX_CHARS 头尾截断; 工具输出截断收口于阶段 4.5(stdout 10K / stderr 头400+尾1100=1.5K) — 2026-11-27 小欧更新
        if returncode == 0 and '>' in command:
            _convert_redirect_to_utf8(command, cwd)

        d = int((_time_mod.perf_counter() - t0) * 1000)
        # ── 阶段 4.5【通用】: Tool 输出截断 — 小欧 2026-07-23 ──
        _stdout_orig_len = len(stdout_str)
        _stderr_orig_len = len(stderr_str)
        # 诊断窗口与截断窗口同形(头+尾): 短文本全量, 长文本取头尾不含省略说明,
        #   保证 shell 混用提示能命中尾部错误信号(原仅取头部会漏) — 小欧 2026-11-27
        if len(stderr_str) > SHELL_OUTLIMIT_STDERR_MAX_CHARS:
            # 两段之间补换行: 防首尾字符粘成新 token 干扰正则判别 — 小欧-2026-11-27
            _stderr_for_diag = (stderr_str[:SHELL_OUTLIMIT_STDERR_HEAD_CHARS] + "\n"
                                + stderr_str[-SHELL_OUTLIMIT_STDERR_TAIL_CHARS:])
        else:
            _stderr_for_diag = stderr_str
        stdout_str, stdout_trunc = _truncate_shell_field(stdout_str, SHELL_OUTLIMIT_STDOUT_MAX_CHARS)
        stderr_str, stderr_trunc = _truncate_shell_field(
            stderr_str, SHELL_OUTLIMIT_STDERR_MAX_CHARS,
            tail_chars=SHELL_OUTLIMIT_STDERR_TAIL_CHARS,
        )
        data: Dict[str, Any] = {
            "stdout": stdout_str, "stderr": stderr_str,
        }
        if stdout_trunc or stderr_trunc or truncated:
            data["_truncated"] = True

        # ── 阶段 5【通用】: 构建 llm_data（截断已由阶段4.5统一处理，此处只判定状态+构建detail+调1次）
        # 退出码含义单源 tool_constants.EXIT_CODE_MEANING(后台完成通知共用同一份, 不再本地另存副本) — 小欧-2026-11-21
        _exec_code = "success"
        _err_code = ""
        _detail = ""
        _hint = ""

        if timed_out:
            _exec_code = "warning"
            _err_code = ERR_SHELL_TIMEOUT
            _detail = f"命令执行超时({timeout}秒)"
            # 2026-10-09 - 小欧 - hint改写: 把「优化命令」提到首位, 「调大timeout」降为末位且加前置条件
            #   (原「增大timeout」属反向引导, 实测LLM因此把timeout 300→600而算法问题未解; 详见文件头编辑历史)
            _hint = ("命令执行超时,通常说明命令本身执行过慢, 而非时间不够。建议: "
                     "1. 检查命令逻辑是否存在低效写法(如逐字符循环 / 大文件全量扫描), 优先优化算法 "
                     "2. 复杂逻辑请先写入 .py 脚本再执行, 便于定位与优化 "
                     "3. 确认已排除性能问题后, 再考虑增大 timeout 参数(上限600)")
        elif returncode == 0 or returncode in (success_codes or []):
            stderr_clean = stderr_str.strip()
            if stderr_clean:
                benign_filtered = _filter_benign_stderr(stderr_str)
                if not benign_filtered.strip():
                    data["stderr"] = ""
                else:
                    _exec_code = "warning"
                    _detail = f"退出码{returncode}，标准错误{_stderr_orig_len}字符"
        else:
            # v1.2 双字段判别法: stderr+stdout 同时查真实错误信号; 无错误但 stdout 有产出降 warning — 小欧 2026-08-08
            # 实证: 150 个 ERR_SHELL_EXEC 中 17 个任务成功却误报 error(ocr/统计/报告生成带良性warning), 均降 warning 纠正
            if _contains_real_error(stderr_str) or _contains_real_error(stdout_str):
                _exec_code = "error"
                _err_code = ERR_SHELL_EXEC
                _detail = (stderr_str if stderr_str.strip()
                           else (stdout_str if stdout_str.strip()
                                 else f"退出码{returncode}({EXIT_CODE_MEANING.get(returncode, '未知错误')})"))
                if stderr_str.strip():
                    if re.search(r"(command not found|not recognized|'[^']+' is not recognized|不是内部|不是可运行)", stderr_str, re.IGNORECASE):
                        _detail = f"[命令未找到] {_detail}"
                    elif re.search(r"(syntax error|语法错误|parse error|unexpected token)", stderr_str, re.IGNORECASE):
                        _detail = f"[语法错误] {_detail}"
                    elif re.search(r"(permission denied|access denied|拒绝访问|elevated)", stderr_str, re.IGNORECASE):
                        _detail = f"[权限错误] {_detail}"
            elif _has_output(stdout_str):
                _exec_code = "warning"          # stdout 有真实成果 + 无真实错误信号 → 降级, 不误判 error
                _err_code = ERR_SHELL_EXEC
                _detail = f"命令返回非零, 但stdout有产出({stdout_str.strip()[:80]})且无真实错误信号"
            else:
                _exec_code = "error"            # 无产出(如仅pip notice/命令失败无输出) → 保守保留 error 防掩盖
                _err_code = ERR_SHELL_EXEC
                _detail = (stderr_str if stderr_str.strip()
                           else f"退出码{returncode}({EXIT_CODE_MEANING.get(returncode, '未知错误')})")
            _hint = (_nested_powershell_hint(processed_command, shell_type)
                     or _shell_mismatch_hint(shell_type, _stderr_for_diag)
                     or "请检查命令语法和参数")

        # 控制台输出编码可疑/有损必须显性告知, 不得静默返回乱码 — 小欧 2026-12-07
        # 2026-12-10: 个位数坏字节且占比≤1% 只记注记不降级(整条成功不因3个坏字变黄灯), 歧义无损仍降级
        _enc_notes = []
        _enc_major = False
        for _label, _v, _text in (("stdout", stdout_v, stdout_str), ("stderr", stderr_v, stderr_str)):
            if _v is not None and (_v.suspect or _v.lossy):
                _enc_notes.append(f"{_label} 编码可疑/有损({_v.encoding}: {_v.reason or '解码损坏'})")
                if not _is_minor_encoding_damage(_v, _text):
                    _enc_major = True
        if _enc_notes:
            _note = "；".join(_enc_notes)
            data["_encoding_warning"] = _note
            if _exec_code == "success" and _enc_major:
                _exec_code = "warning"
                _detail = _note
            else:
                _detail = "; ".join(p for p in (_detail, _note) if p)

        # timeout 超上限钳制留痕: 显性报 warning(成功降级/已有详情追加), 不静默生效 — 小欧 2026-12-10
        if _timeout_note:
            _detail = "; ".join(p for p in (_detail, _timeout_note) if p)
            if _exec_code == "success":
                _exec_code = "warning"

        # 只调 1 次 _build_..._llm_data
        llm = _build_execute_shell_command_llm_data(
            _exec_code, d, processed_command, returncode,
            shell_type, _err_code, _detail,
            timeout=timeout, cwd=cwd or "",
            output_len=_stdout_orig_len, stderr_len=_stderr_orig_len, hint=_hint,
            cmd_short=cmd_short,
            shell_type_switch=_shell_type_switch,
        )
        if _exec_code == "error":
            return build_error(data=data, llm_data=llm)
        if _exec_code == "warning":
            return build_warning(data=data, llm_data=llm)
        return build_success(data=data, llm_data=llm)

    except Exception as e:
        d = int((_time_mod.perf_counter() - t0) * 1000)
        llm = _build_execute_shell_command_llm_data("error", d, processed_command, -1,
            shell_type, ERR_SHELL_EXCEPTION, str(e),
            timeout=timeout, cwd=cwd or "", hint="命令执行异常,请检查命令和系统环境", cmd_short=cmd_short,
            shell_type_switch=_shell_type_switch)
        return build_error(data={}, llm_data=llm)
    finally:
        if _slot_acquired:
            _SHELL_PROC_SEM.release()
