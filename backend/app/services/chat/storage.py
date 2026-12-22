# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-07-14 - 小欧 - 新增allocate_and_insert_message/append_execution_step/load_execution_steps/finalize_message四函数,支撑运行期逐步落库+渐进耐久
# 2026-07-14 - 小欧 - 修复load_execution_steps: 无步骤且无legacy blob时返回[]而非None,避免API返回execution_steps=None
# 2026-07-18 - 小欧 - FinalStep多态自包含终态重构: derive_status_from_steps改为读最后一条final.outcome
#   【病根】原derive_status_from_steps基于type推断终态(cancelled→cancelled, error→failed),
#          与FinalStep多态设计不一致; 且type=final始终返回completed, 无法区分failed终态。
#   【改法】改为遍历找最后一条type=final, 读其outcome字段返回; 无final时兜底返回completed。
# 2026-07-18 - 小欧 - create_timestamp→get_utc_timestamp() (3处); append_execution_step 补 created_at 入库
# 2026-07-18 - 小欧 - 修复空步骤谎报完成: derive_status_from_steps 空/无final步默认"failed"(fail-safe, 对齐agent_runner兜底); 修复拼写错 ccancelled→cancelled
# 2026-07-18 - 小欧 - 修复: allocate_and_insert_message 首行补 ensure_session_exists, 消除孤儿消息风险
# 2026-07-18 - 小欧 - 修复: allocator锁范围扩大覆盖SELECT+dict写入,消除竞态
# 2026-07-21 - 小欧 - SQLite存储适配: MAX_TOOL_RESULT_STR_LEN=100(0a054a05e)→10000(4ee3ff070), _truncate_tool_result_strings方法, 写入前截断tool_result超长字符串防SQLite行溢出; _truncate_step_dict调用链; 不碰observation字段
# 2026-07-21 - 小欧 - 修复 _truncate_step_dict 漏掉 execution_result+parallel_results 截断;
# 2026-07-21 - 小欧 - 加 _truncate_tool_result_strings (带 tag 日志, 不碰 observation);
# 2026-07-21 - 小欧 - 移动 MAX_TOOL_RESULT_STR_LEN 等常量;
# 2026-07-23 - 小欧 - 驱动: 安全兜底 MAX_TOOL_RESULT_STR_LEN
#         10000→100000 (各tool自行截断输出后, storage仅兜底,
#         不再做激进取舍)
# 2026-08-08 - 小欧 - 全程统一本地时区: get_utc_timestamp→get_local_iso_timestamp (L147/189/232/329 4处写入), 本地ISO无Z入库
# 2026-08-11 - 小欧 - task006方案5落地: 截断字符串附加"原长N字符"标记, 让LLM感知base64/长文本被截断, 影像分析类任务不被截断误导
# 2026-08-13 - 小欧 - 修复:  allocate_and_insert_message 的 local_time 提前到 if is_new 外赋值,
#   消除 is_new=False(同session二次任务 agent_runner路径)时 UPDATE 引用未绑定变量 NameError;
#    _truncate_tool_result 递归返回值统一回写父节点, 修复 list 内嵌超长 list 截断失效(如 {"rows":[[…1001…]]})
# 2026-08-16 - 小欧 - 任务级读写落库扩展——
#   -1 insert_task/update_task(chat_tasks 建行+终态, update 幂等缺省不覆盖); -2 allocate_and_insert_message/
#   append_execution_step 增 task_id 列(任务级贯通), load_execution_steps 增 task_id 双条件(未传退化按 message_id);
#   -3 token_usage_insert; -4 get_session_model_override; -5 insert_session_trust/check_session_trust +
#   get_session_id_by_task(task_id→session_id 反查, HITL trust 落库/豁免用, 禁伪 agent.session_id);
#   -6 query_token_usage 四维聚合 + get_previous_task_chain(链根计算)
# 2026-08-17 - 小健 - ( 11 bug 复核3遍):
#   新增 get_last_user_message_id(DB兜底), 供 orchestrator 在 track 缺失时为 linked 续聊恢复 upper 上界。
#   AM2/STORAGE_1: AssistantMessageIdAllocator.allocate 增 always_new 参数(默认False保留legacy复用语义);
#       allocate_and_insert_message 设 always_new=True 每任务独立新行——绝 user 未track时 expected 命中已存在
#       assistant 行导致内容覆盖(同session多任务共用一行)。[2026-09-30 小欧: 原"is_new=False 仍 +1 虚高"半句随计数器退役删]
#   STORAGE_2: 每任务独立行后, load_execution_steps 按 task_id 双条件不再混任务步骤。
# 2026-08-17 - 小健 - 必备日志补齐(「昨天今天提交代码都必须加」): allocate 的 always_new 递增寻空位
#   打 logger.warning 留痕(异常回落/越界审计点, 仅落文件不刷 console)。
# 2026-08-18 - 小健 - 修复: _truncate_step_dict 补新 ActionStep 字段 tools[i].params 超长字符串截断(旧实现仅截断 execution_result/parallel_results, 漏 tools 致长SQL/content撑爆SQLite); 已核实 ActionStep.to_dict() 输出键为 tools, 非死代码
# 2026-08-19 - 小欧 - 核心数据模型重构: append_execution_step参数message_id→ai_message_id
#   +新增usage/user_message_id列、load_execution_steps去掉chat_messages.execution_steps回退、allocate_and_insert_message
#   加user_message_id参数、insert_task加ai_message_id参数、新增6函数(insert_user_message/update_user_message_final/
#   load_user_message_by_task/get_task_detail/get_task_tool_stats/load_steps_by_task)
# 2026-08-19 - 小欧 - insert_assistant_message INSERT列 reply_to_message_id→user_message_id
#   (改名后旧列名新库不存在, 执行即OperationalError; 模型字段名保留API层, DB列名对齐改名)
# 2026-08-20 - 小欧 - token 四层同构累计 import types; _EMPTY_TOKEN 改 types.MappingProxyType 冻结(防外部 mutate 污染全局); 新增 _normalize_acc() 显式判键归一(parse_json('{}') 返 truthy 空对象, 原 `or dict` 不兜底致下游 _old['prompt_tokens'] KeyError 致命bug, 现统一归一含3键零值); query_task/session_accumulation 加 row 缺失守卫+改调 _normalize_acc; update_task/session_accumulation 加 rowcount==0 告警(检测累计静默丢失)
# 2026-08-20 - 小欧 - 测试驱动修复(_normalize_acc, 小欧单测锁定): 原仅对非法/空对象归一, 对"含部分键"的 JSON(如 {'prompt_tokens':5})原样返回 → query 返回缺键 dict(违反设计含3键零值)、update 下游 _old[k] KeyError 崩溃、react_cycle 基线 [k] KeyError 被 except 吞致历史累计静默清零; 现改为缺键统一补零并 int 强转, 保留已存键。3 用例(部分键归一/update不崩/基线)已加。
# 2026-08-20 - 小欧 - 新增 list_session_tasks(会话任务列表+总数, 任务数=用户消息数, chat_tasks 行数新口径) + list_session_trust(信任清单) + delete_session_trust(撤销信任)。
# 2026-08-21 - 小欧 - update_task 新增 artifacts 参数+safe_json_dumps 写库; get_task_detail parse_json 反序列化 artifacts 为 list
# 2026-08-22 - 小欧 - 新增 load_user_messages_by_session (按 session_id 读 chat_user_message 列表，替代 chat_messages)
# 2026-08-22 - 小欧 - 2026-08-22 定: L2 会话级模型覆盖 sessionModel 结构化:  get_session_model_override 改名 get_session_model,
#     读 sessionModel 列(JSON)→dict(provider+model, 用 parse_json 容错); 关联调用点 stream_orchestrator 同步改名引用
# 2026-08-22 - 小欧 - (2026-08-22): 新增全系统唯一 parse_session_model(消除 message_service/session_service 重复实现, DRY), 返回 SessionModelOverride; get_session_model 返回值由 dict 改为 SessionModelOverride(类型统一, 杜绝调用方误用 .get 致 AttributeError); 关联 stream_orchestrator 消费点改属性访问(.model/.provider)
# 2026-08-22 - 小欧 - BUG修复( 2026-08-22 铁律"系统代码不得退化"): 铁律后占用检查改读 chat_user_message+chat_tasks(禁读 chat_messages), 若 chat_messages 已存在该 id(如 legacy 直写助手消息未镜像至 chat_tasks)落库时 UNIQUE 撞键→500; save_execution_steps 改为撞键时退化为复用该消息(UPDATE, is_new 置 False 不重复计数), 与铁律前 chat_messages 占用检查"复用而非新建"语义一致, 不读 chat_messages、不污染 chat_tasks
# 2026-08-22 - 小欧 - model结构化归一报告: 写侧三函数归一——insert_task(provider/model/display_name 三参→task_model: ModelRef 必填, 落 sessionModel JSON 单列)、token_usage_insert(model/provider→task_model: ModelRef 必填, NOT NULL)、update_user_message_final(model/provider→task_model: Optional[ModelRef], SET chat_model); 六读者派生——query_token_usage(model=→model_ref: json_extract 双键)、load_user_message_by_task/load_user_messages_by_session/fetch_session_user_message_pairs/get_task_detail/list_session_tasks (chat_model/sessionModel JSON→parse_session_model 派生 model/provider 键, 键名不变); import 补 ModelRef
# 2026-08-23 - 小欧 - insert_task 删 `if task_model else None` 死防御——参数已必填, Pydantic 实例恒真值, else 分支永不可达(SLAP); 直取 model_dump_json()
# 2026-08-23 - 小欧 - 锚A解除("chat_messages 写保留当空气"): insert_user_message id 分配锚迁移——user_message_id 显式入参退役(原=chat_messages.lastrowid 一对一贯通), 改 chat_user_message AUTOINCREMENT 原生自增并返回 lastrowid; INSERT OR REPLACE 随显式 id 退役(自增无撞键)改普通 INSERT; W2/W3/W4/W5 四个镜像写点加 TODO 删除注释(写保留, 系统零依赖 chat_messages)
# 2026-08-23 - 小欧 - 截断退役(文档落码, 定案"现役表不截断"): 删 _truncate_tool_result/_truncate_step_dict/_truncate_tool_result_strings 三函数+两 MAX_TOOL_RESULT_* 常量, 新增 _warn_oversize_step_dict 超限 error 告警扫描(安全网不砍数据); append_execution_step 改完整 step_json 落库保历史回放权威源(铁律), 签名/返回值 -> None 原样零感知; 原"实验性的功能:TODO"占位随删除块一并清理
# 2026-08-26 - 小欧 - list_session_tasks SELECT 补 context_link_mode 列, 前端左列"续聊/新任务"类型徽标数据源(契约已含该字段, 后端 SELECT 遗漏)
# 2026-08-27 - 小欧 - 阶段2(chat_messages表退役): 整体移除镜像写点W2(insert_assistant_message)/W3(allocate_and_insert_message内INSERT空白行)/W4(update_message_fields)/W5(finalize_message内UPDATE)及save_execution_steps中对W2/W4的调用; 删除后终态/步骤真实存储由chat_task_steps.step_json与chat_tasks承载; 同步清理孤儿import(IntegrityError/extract_metadata_from_steps)
# 2026-08-27 - 小欧 - SELECT 补 response 列: list_session_tasks 查询增加 response 字段返回，支撑左列任务列表显示任务结果全文（要求user_input+response双列显示）
# 2026-08-27 - 小欧 - 阶段2(chat_messages表退役): 整删finalize_message函数(原W5写chat_messages终态), 同步移除stream_orchestrator.db_ops.finalize=传参与agent_runner调用块(行446-461), 终态由append_execution_step(step_json)与_finalize_task_db(update_task+回填chat_user_message)承载
# 2026-08-29 - 小沈 - 修复: update_task 的 response 默认从 "" 改为 None; 循环内 `if _val is not None` 已存在, 故未显式传 response 时不再用空串覆盖已有列(幂等缺省不覆盖语义落地)。
# 2026-08-30 - 小欧 - 排序调整(设计文档v1.103): list_session_tasks 排序 DESC→ASC(左列时间线=会话全部任务时间线清单, 新任务在底部; 原 DESC 是顶栏锚点"首行=最新"的专用依赖, 一手排序喂两个反方向职责违反 SRP); 新增返回 latest_task_id(最新任务显式锚点, 顶栏/默认选中/结束沿 token 锚点统一消费, 排序一义+显式锚点解耦)。调用方 sessions.py 同步解包三元组(见 diff)。
# 2026-08-30 - 小欧 - 出参收口(设计文档,  2026-08-30 批准): load_steps_by_task 对 thought 步骤剥离 content 键出参(回放只取 thought/reasoning 两字段契约), 仅剥 content、其余键原样保全
# 2026-08-30 - 小欧 - get_task_tool_stats SQL修复: json_extract $.tools[0].name→$.tools[0].tool(根因: ActionStep写入key为"tool"非"name", 致工具汇总全归null×4)
# 2026-09-02 - 小欧 - 会话信任功能修复(定案"只有tool+path才是准确对象"):
#   chat_session_trust 四函数整体替换增 path 参数 + 前缀递归匹配——
#   insert_session_trust(conn, session_id, tool_name, path=None): path=None=工具级通配, 非空=resolve绝对化落库;
#   check_session_trust(conn, session_id, tool_name, path=None): path=None仅命中工具级通配行(path IS NULL), path给定命中通配行或信任根等于目标/为目标祖先目录(前缀递归, 与temp_auth语义对齐);
#   list_session_trust: 返回增 path 字段(D1 信任清单带 path 展示);
#   delete_session_trust(conn, session_id, tool_name, path=None): (tool,path)精确撤销, path=None仅删工具级通配行(D3);
#   新增 _norm_trust_path 路径规范化(resolve绝对化, 落库/查询双侧一致); 文件首增 from pathlib import Path
# 2026-09-05 - 小欧 - 架构边界修正(): insert_session_trust/check_session_trust/get_session_id_by_task
#   三函数迁往 app/safety/trust_db.py(逐字复制不改逻辑)——修复 trust.py(app/tools) 越层 import app.services.chat.storage
#   违反"app/tools 禁 app.services"依赖方向守护(test_architecture_boundaries.py)。唯一调用方 trust.py 已改引 trust_db;
#   _norm_trust_path 本层保留(delete/list 仍用)。该项与本仓库既有 2-5 层存储分离无关, 是 09-04 resolve_skip 重构残址。
# 2026-09-16 - 小欧 - 问题修复: _norm_trust_path 增 tool_name 参数, 与 trust_db.py:17 同位同步
#   非文件信任域(registry/sql)跳过 Path.resolve() —— 撤销侧一致性, 防 registry 原样键路径再被臆造 resolve 致撤消失配; — 小欧-2026-09-16
# 2026-09-16 - 小欧 - 函数化(DRY/KISS核查): 删除本层 _norm_trust_path 双份副本, 撤销侧改消费
#   trust_db.norm_trust_path 单一来源(services→tools 合法单向); 同步删仅被其使用的 from pathlib import Path — 小欧-2026-09-16
# 2026-09-20 - 小欧 - D-2修复(删会话内存ID泄漏): allocator 增 forget_session(session_id) 双侧清空
#   (_user_ids/_assistant_ids), 模块级 forget_session_message_ids 清 track 字典; delete_session 经 session_service 接入。
# 2026-09-20 - 小欧 - E-4修复(一条消息拉到多 task 配对的重复气泡): fetch_session_user_message_pairs 按
#   user_message_id 取 chat_tasks MAX(id) 行聚合, 陈旧 _user_msg_id 复用的一对多只剩最新终态一对。
# 2026-09-20 - 小欧 - D-1修复(注入消息DB幽灵): update_user_message_final 对"注入吸收的新 uid(非任务登记首条)"补
#   chat_tasks 配对行(同任务行同源复制 ai_message_id); fetch 侧 D-1兜底: 无配对(ct=NULL)时回退本会话最近任务行的
#   ai_message_id, 消除前端渲染双栖/linked 误判未回答。
# 2026-09-28 - 小欧 - 活跃任务注入缺陷修复: 新增 bind_message_to_task(注入即绑执行期归属,
#   修 task_id 仅终态写入的空窗); 删"复制源任务行补配对"整段与 session_id 参数(复制源任务行致列表重复/
#   React key 冲突/总数虚高, 且 fetch 精确 JOIN 已能配对, 禁 backward); fetch 删会话级 fb 兜底改单条精确
#   JOIN(注入凭 cum.task_id / 首条凭 cum.id 归任务, 消除跨任务错配); list_session_tasks 按 task_id 折叠 +
#   补 merged_inputs(cum.task_id 单一路由, 存量 NULL 副本已按迁移一次性 DELETE 清理)。
#   compliance: SRP/KISS-DIRECT/DRY/禁止backward/YAGNI(零 DDL 零新表)
# 2026-09-28 19:32:44 小欧 - fetch 补 pair_task_id(行配对任务)作渲染合并同任务判据;
#   list_session_tasks merged_inputs 改会话级 1 次查询(原每任务 1 次子查询 N+1)。
#   compliance: 复用优先/KISS-DIRECT — 小欧-2026-09-28
# 2026-09-28 20:18:31 小欧  F16: fetch JOIN 改 COALESCE 优先 task_id 匹配(防跨任务错配) 小欧-2026-09-28
# 2026-09-29 小欧 - L0 僵尸任务收尾: 新增 reconcile_orphaned_tasks, 启动期把崩溃残留的 executing 残行改 failed+task_interrupted(病根: status 只由 agent_runner finally 改, 进程被 kill 时 finally 不执行致残行永久"执行中"); 零 DDL 零新状态值 小欧-2026-09-29
# 2026-09-29 20:42:06 小欧 - update_task 补 UPDATE 影响 0 行告警(故障中任务行压根没建成, 终态
#   UPDATE 静默影响0行且日志无痕, 只能事后比对 DB 定位); 三处同款 0 行判据(本函数/update_task_accumulation/
#   update_session_accumulation)统一收敛到 _warn_zero_row 单一出口(DRY/复用优先, 既有两条日志文案逐字不变) — 小欧-2026-09-29
# 2026-09-30 20:05:00 小欧 - 计数器退役: message_count 只增不减致列表虚高(实测清理前 1879/3195 会话"有计数无回答"),
#   读取侧改走新增的 count_session_messages() 真值(列表/详情共用); update_session_message_count 去计数改名
#   touch_session_updated_at(只留刷时间戳), allocate_and_insert_message 的 +1 同步删除; is_valid 语义不动 — 小欧-2026-09-30
# 2026-10-01 小欧 - 解 E5~E9/E11: append_execution_step 补 task_id 缺失即抛 fail-loud(实测 SQLite 唯一索引中 NULL 互不相等, 缺 task_id 落库恒幂等失败) + ON CONFLICT DO NOTHING 幂等化配唯一索引; load_steps_by_task 工具名提取 json_extract 路径 $.tools[0].name 改 $.tools[0].tool(ActionStep 写入键为 tool 非 name, 原致工具汇总全归 null); thought 收口抽为公用 _strip_thought_content 供 load_execution_steps 复用, 两入口形状一致(原仅 load_steps_by_task 做); _warn_zero_row 增 level 参数, "字段永久丢失且不可事后补算"场景(如 ai_message_id)提级 error; 删 save_execution_steps 与 ExecutionStepsUpdate(随 E8 空壳退役, save_execution_steps 自 2026-08-27 起已不写任何步骤) 及 derive_status_from_steps(唯一调用方随删)
#   compliance: DRY(单一真源)/fail-loud/YAGNI(零调用方即删)/复用优先 — 小欧-2026-10-01
# 2026-10-02 - 小欧 - get_previous_task_chain 口径改「最近一条任务任意状态」
#   (原仅认 completed, 致上一任务 failed 时链根错误回溯), 返回值由 dict 收窄为链根字符串(删死键 task_id)。
#   list_session_tasks 的 SELECT 补 context_root_task_id —— 前端徽标按它归链的唯一分组键。
# 2026-10-03 - 小欧 - 新增 conn 级读函数 get_session_link(会话级 link 真源),
#   与 get_previous_task_chain 同族同出口, 供编排器经 db.atxn offload 调用。
#   不复用 session_service.get_session_info: 它含 2 条 COUNT(*) GROUP BY 且同步取连接, 放进
#   async 生成器等于每条消息在 loop 上同步跑 3 条 SQL, 违反编排器「loop 零同步 DB I/O」纪律。
# 2026-10-03 - 小欧 - 新增 conn 级写函数 set_session_link_conn(与 get_session_link 对称),
#   返回 rowcount 供调用方直接判定(不用 conn.total_changes 差值反推), 供编排器经 db.atxn offload 落
#   随消息携带的 link 值; session_service.set_session_link 改为委托之, UPDATE SQL 单一来源(DRY)。
# 2026-10-03 - 小欧 -  副作用修复: set_session_link_conn 删 updated_at 写入(改开关非内容变更, 顺带刷新会把会话顶到列表首位; set_session_info/PATCH 路径是真内容修改, 其 updated_at 保留)。
# 2026-10-08 - 小欧 - 新增 resolve_session_interject(取值+落值单一真源, 编排器与 save_message 共用)
# 2026-10-09 - 小欧 -  新增 count_chain_siblings(同链任务计数, link 序号 N 数据源)
# 2026-10-10 - 小欧 -  get_task_detail 附带 history_context_first
#   (历史任务回显首帧, 整帧原封不动返回不重塑); count_chain_siblings 补 'linked' 限定 —— 链根自身在表内
#   (root=自身/independent)致每个 link 任务序号全体 +1, 已按真库 16 任务逐一验证修正; 首帧查询过滤
#   下推 SQL(原 Python 侧过滤全量拉 step_json), 缺表降级返 None 不拖垮详情接口。
# 2026-10-11 10:13:16 - 小欧 - 令「final 的时候回填事件列表」: 新增 save_process_events(仅 UPDATE 不 INSERT, 幂等覆盖; 不校验 kind/不设条数上限, 与 append_execution_step 同族写法); get_task_detail 补 process_events 解析(与 artifacts 同款, SELECT * 自动含列, 存量空列表前端兜底) 小欧-2026-10-11
# 2026-10-14 小欧 - linked 增量摘要: 新增 get_chain_summary_anchor(链内最近非空摘要锚点) + save_chain_cover_summary(摘要写覆盖上界任务行, 单一出口) — 小欧-2026-10-14
# 2026-10-14 小欧 - trust_db 改从 app.safety.trust_db 导入
# 2026-10-19 - 小欧 - append_execution_step 落库前经 redact_step_params 脱敏 step 参数敏感键(取副本不改原对象);
#   落盘出口遮蔽, SSE/HITL 展示仍原文 —— 小欧-2026-10-19
# 2026-10-20 - 小欧 - _warn_oversize_step_dict 列表超大告警 error→warning(与同函数字符串支对称;
#   listdir 自 2026-07-20 起有意全量返回(Tool层不截断, Format层缩展示), >1000 项必触发 error 污染 E2E 日志判定) —— 小欧-2026-10-20
# 2026-10-27 - 小欧 - P1-① 消除 N+1: 新增 load_execution_steps_batch(批量加载步骤, 一次查询替代 N 次
#   load_execution_steps; 按 ai_message_id 聚合 task 集合动态 OR 分批 _BULK_CHUNK=500 防 SQLite
#   "Expression tree too large"; 返回结构与单查一致 _strip_thought_content) — 小欧-2026-10-27
# 2026-11-03 - 小欧 - 新增 list_running_tasks/get_task_status(跨会话在跑任务 + 单任务轻量读, 带 24h 僵尸年龄窗);
#   update_task 增 status 词表校验(非法值打 ERROR 并 fail-safe 落 failed); 三处状态字面量改引 constants.ChatTaskStatus — 小欧-2026-11-03
# 2026-11-13 商量 - 后台续跑两维标记: insert_task 增 creation_source 入参落
#   chat_tasks.creation_source(默认 user); insert_user_message 增 msg_kind(默认 user);
#   list_session_tasks SELECT 补 creation_source 供前端续跑徽标; 存量行 DEFAULT 兜底 — 商量-2026-11-13
# 2026-11-14 商量 - 新增 delete_user_message: 未投递消息补偿删除唯一出口(续跑失败/注入未命中),
#   与 task_registry.inject_system_notice 共用, 不留用户可见但 agent 未读的 system_notice — 商量-2026-11-14
# 2026-11-14 商量 - list_session_tasks merged_inputs 升级 {content,msg_kind}[], 同槽异标, SELECT 补 msg_kind 显式列
# 2026-11-17 小欧 - [46b] P2b 任务列表数据契约对齐: update_task 白名单/JSON 序列化集合补
#   ref_ledger/tool_paths 两字段(沿用 artifacts 模式, 缺省不覆盖); 新增 derive_tool_paths_from_steps
#   派生单一真源(收尾落库与存量回填共用); list_session_tasks SELECT 带出两快照列并解析透出
#   (前端零拼凑, 冷启动台账/推荐行数据源就绪)
# 2026-11-18 小欧 - [46b] 会审整改: ①derive_tool_paths_from_steps 补相对路径归一(_tool_path_relative,
#   与前端 toRelativePath 同口径) + params 非 dict 防御, 原地注释"与 root_relative 一致"的失真声明作废;
#   ②get_task_detail 的 ref_ledger_json/tool_paths_json 改 pop+parse 为契约字段, 不再以裸串下发 — 小欧-2026-11-18
# 2026-11-18 小欧 - _tool_path_relative 补 POSIX 绝对路径丢弃: Windows 下 Path.is_absolute() 判 "/opt/x" 为 False,
#   原会被当相对链归一成 "opt/x" 假链接(项目根本机为 Windows, 此类路径不属于根) — 小欧-2026-11-18
# 2026-11-21 20:27 小欧 - list_session_task_artifacts 按产物五字段契约重写: 条目走 normalize_artifact
#   规范化, 去重键走 artifact_dedup_key(替换 seen_paths), 存在性走 artifact_exists; form(file/dir/url)
#   决定 rel_path 与 exists 口径, 修 URL 与解压目录被当本地文件判"已不存在", rel_path 现仅本地文件有值。
# 2026-12-08 小欧 - 多实例共享库防误收尾: insert_task 落 owner_boot_id/owner_pid/heartbeat_at;
#   新增 heartbeat_task 只刷 executing 行心跳; reconcile_orphaned_tasks 增条件
#   "非本进程 owner + 心跳过期", 旧行(两列均空)退回 start_time<boot_iso 原口径。
# 2026-12-13 小欧 - 在跑任务轻量行补目标对象: list_running_tasks/get_task_status 改带 user_input
#   并在服务端截断为首个非空行前80字 user_input_preview(不下发全文); updated_at 保留供前端后续优化
# 2026-12-14 小欧 - docstring 调用方旧名同步 load_chain_messages_in_id_range (前次改名漏登本文件历史, 仅注释修正逻辑不变)
# 2026-12-15 小欧 - save_final_cover_summary 改条件写(仅当本行摘要为空才写, 已有非空锚点让位返False, 防覆盖后起start已写锚点)
# 2026-12-15 小欧 - 锚点下界改锚点后下一任务首条 uid 并订正锚点任务定义: 同链带摘要最近前序任务行, 下界排除锚点任务本身及其追加行 — 小欧-2026-12-15
# 2026-12-15 小欧 - 新增终步摘要状态真源读写: set_final_summary_status(状态落库) / reconcile_pending_final_summary(启动收尾残 pending)
# 2026-12-15 小欧 - 终步摘要状态词表导入改函数内惰性导入, 断开 storage→task包__init__→task_registry→storage 循环导入 — 小欧-2026-12-15
# 2026-12-15 小欧 - 终步摘要清扫口径对齐定案: reconcile pending 改置 skipped(重启中断不渲染徽标, 非 failed)
# 2026-12-20 小欧 - 心跳常量归位: TASK_HEARTBEAT_INTERVAL_SEC/STALE_SEC 迁 task_constant 单源, 本文件改导入复用(值不变)
"""
storage — 会话存储业务逻辑
从 conversation_storage.py 移入
小欧 2026-07-10
"""

import json
import os
import sqlite3
import threading
import types  # 11.1 冻结 token 零值常量, 防外部 mutate 污染全局 — 小欧 2026-08-20
import uuid
from datetime import (  # 2026-11-03 小欧 - 在跑任务僵尸年龄窗(见 list_running_tasks)
    datetime,
    timedelta,
)
from pathlib import Path
from sqlite3 import Connection
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException

from app.constants import (  # 2026-11-03 小欧 - 任务状态词表单一真源
    CHAT_TASK_NON_RUNNING_STATUSES,
    CHAT_TASK_STATUSES,
    CHAT_TASK_TERMINAL_STATUSES,
    ChatTaskStatus,
)
from app.db.models.chat_models import (  # 归一: ModelRef=SessionModelOverride 别名 — 小欧 2026-08-22
    ModelRef,
    SessionModelOverride,
)
from app.file_browse import browse_service as browse
from app.logger import logger
from app.safety.trust_db import (
    trust_scope_path,  # 小欧 2026-10-06 撤销侧与落库侧同走登记范围归一(同一口径, DRY) — 小欧 2026-10-06
)
from app.utils.artifacts import (  # 产物契约唯一实现 — 小欧 2026-11-21
    artifact_dedup_key,
    artifact_exists,
    normalize_artifact,
)
from app.utils.json_utils import parse_json, safe_json_dumps
from app.utils.secret_utils import (
    redact_step_params,  # 落库出口脱敏(step 参数敏感键) — 小欧 2026-10-19
)
from app.utils.time_utils import (
    get_local_iso_timestamp,  # 小欧 2026-08-08 全程统一本地时区: 本地ISO无Z入库
)

# 2026-12-08 小欧 - 执行归属: 进程启动唯一标识 + pid, 写入任务行供启动收尾区分"本进程/他进程"
_PROCESS_BOOT_ID = uuid.uuid4().hex
_PROCESS_PID = os.getpid()
# 心跳间隔与失联阈值已归 task_constant 单源(TASK_HEARTBEAT_INTERVAL_SEC/STALE_SEC) — 小欧 2026-12-20

# 存储每个session的消息ID
# key: session_id, value: user_message_id 或 assistant_message_id
_user_message_ids: Dict[str, int] = {}
_message_ids_lock = threading.Lock()


def next_message_id(conn: Connection) -> int:
    """从 id_sequence 取下一个消息 id(b: user/assistant 单一序列, AUTOINCREMENT 跨进程原子)

    原 app 侧线性探测(上限10次/耗尽退化全局MAX+1)依赖 threading.Lock, 仅单进程有效;
    序列由 SQLite 写锁串行化, 撞号在构造上不可能。播种见 db_initializer 12.2-C4 — 小欧 2026-10-05
    """
    return conn.execute("INSERT INTO id_sequence DEFAULT VALUES").lastrowid


def track_user_message(session_id: str, message_id: int):
    """记录用户消息ID"""
    with _message_ids_lock:
        _user_message_ids[session_id] = message_id


def get_user_message_id(session_id: str) -> Optional[int]:
    """获取用户消息ID"""
    return _user_message_ids.get(session_id)


def get_last_user_message_id(conn: Connection, session_id: str) -> Optional[int]:
    """取本会话最后一条 user 消息 id(DB兜底) 小健 2026-08-17 -E2修复:
    track(_user_message_ids) 为内存 dict, 服务重启即丢; 该函数从 DB 恢复,
    供 orchestrator 在 track 缺失时为 linked 续聊提供 upper 上界(防链外/全部消息进上下文)"""
    row = conn.execute(
        "SELECT id FROM chat_user_message WHERE session_id=? ORDER BY id DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    return row["id"] if row else None


def forget_session_message_ids(session_id: str) -> None:
    """删除会话时清理内存消息ID缓存(track 字典) — 小欧 2026-09-20 D-2修复:
    delete_session 原从不清内存, 会话删除后 dict 无限驻留(长驻内存泄漏)且陈旧 id 可能复活。
    b 起 allocator 无内存缓存, 故此处只清 track 字典 小欧 2026-10-05"""
    with _message_ids_lock:
        _user_message_ids.pop(session_id, None)


# 2026-10-01 小欧 解 E8 连带 YAGNI 清理: ExecutionStepsUpdate(Pydantic 请求体) 与
#   derive_status_from_steps 整删 —— 二者唯一使用方是已下线的 POST /sessions/{id}/execution_steps
#   (其实现 save_execution_steps 自 2026-08-27 起不写任何步骤) 与同链的 sse_events 死函数。
#   全仓零调用方。终态不再由步骤派生(权威是 chat_tasks.status, 由 agent_runner finally 写),
#   故 derive_status_from_steps 的兜底语义亦无残留消费者。


# 【id 枢纽架构( 2026-08-23 定调: chat_tasks 是任务中心表)】— 小欧 2026-08-23
#   user id 登记于 chat_tasks.user_message_id, 助手 id 登记于 chat_tasks.ai_message_id,
#   全部回放/统计以 chat_tasks 为枢纽——中心地位不动。两 id 共用 id_sequence 一个序列,
#   因前端同一消息列表渲染 user/assistant 两种气泡, id 不可重号(见 next_message_id)。
# 2026-10-05 小欧 b: AssistantMessageIdAllocator 整类退役(连同 _assistant_ids 缓存、
#   threading.Lock、10次线性探测、always_new 分支、模块级 _allocator 单例)。
#   发号改由 next_message_id 走 id_sequence, 撞号在构造上不可能, 故 c 补的耗尽告警随之消失。
#   _user_message_ids 保留: 仍服务 get_user_message_id / stream_orchestrator 兜底, 与分配机制无关。
def allocate_assistant_message_id(conn: Connection) -> int:
    """分配助手消息 id(单一序列, 恒为新号, 天然满足"每任务独立成行")"""
    return next_message_id(conn)


def ensure_session_exists(session_id: str, conn: Connection) -> None:
    """拷贝自 conversation.py 第104-112行"""
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM chat_sessions WHERE id=? AND is_deleted=FALSE", (session_id,))
    if cursor.fetchone() is None:
        raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")


# 镜像写点 W2(insert_assistant_message 写 chat_messages) 已随 chat_messages 表退役整体移除 — 小欧 2026-08-27


# 镜像写点 W4(update_message_fields 写 chat_messages) 已随 chat_messages 表退役整体移除 — 小欧 2026-08-27


def touch_session_updated_at(conn: Connection, session_id: str) -> None:
    """刷会话 updated_at(列表按其排序)。原 update_session_message_count 的计数职责已退役 — 小欧 2026-09-30"""
    conn.execute(
        "UPDATE chat_sessions SET updated_at=? WHERE id=?",
        (get_local_iso_timestamp(), session_id),
    )


# ====================================================================
# 独立步骤表操作 — 小欧 2026-07-14
# ====================================================================

def allocate_and_insert_message(conn: Connection, session_id: str, task_id: Optional[str] = None,
                                user_message_id: Optional[int] = None) -> int:
    """预分配 assistant 消息ID + 插入空白行 — 小欧 2026-07-14
    b: 改调 allocate_assistant_message_id(单一序列), is_new 恒真故该返回位随之退役 小欧 2026-10-05
    2026-08-13 - 小欧 - 修复: local_time 提前到 if is_new 之外赋值,
      消除 is_new=False(同session二次任务, agent_runner路径)时 UPDATE 引用未绑定变量 NameError
    2026-08-16 - 小欧 - S2-2: chat_messages 补 task_id 列（任务级贯通，10.1.7-2）
    2026-08-17 - 小健 - -AM2/STORAGE_1修复: 任务级分配新行(always_new=True),
      杜绝同 session 多任务复用同一 assistant 行(内容互相覆盖); [2026-09-30 小欧: 原"+1 虚高"半句随计数器退役删]
      is_new 恒 True 后每次+1 正确, 且各任务独立行 -> load_execution_steps 不再混任务步骤(STORAGE_2)
    2026-08-19 - 小欧 - v2.0: 加 user_message_id 参数，INSERT 同步写入 assistant→user 互指"""
    ensure_session_exists(session_id, conn)  # 修复: 写入前确保会话存在, 消除孤儿消息 — 小欧 2026-07-18
    ai_message_id = allocate_assistant_message_id(conn)
    # 镜像写点 W3(INSERT chat_messages 空白 assistant 行) 已随 chat_messages 表退役整体移除 — 小欧 2026-08-27
    touch_session_updated_at(conn, session_id)
    return ai_message_id


# 告警线(原截断阈值转告警线) 定案(2026-08-23): 现役表不截断 小欧 2026-08-23
# (原"实验性的功能:TODO做正式的持久化设计后进行更新"占位随截断退役一并清理, 正式定案=文档落码)
_ALARM_STEP_ITEMS: int = 1000
_ALARM_STEP_STR_LEN: int = 100000

# 定案(2026-08-23): 截断整体退役 → 仅超限 error 告警扫描(安全网不砍数据)
# 2026-08-23 - 小欧 - 截断退役(文档落码): 删 _truncate_tool_result/_truncate_step_dict/
#   _truncate_tool_result_strings 三函数, 换 _warn_oversize_step_dict 告警扫描 —
#   step_json.tool_result 数组是历史回放唯一权威数据源(铁律), storage 二次截断=砍坏回放源;
#   工具层自截断为唯一合法截断层, 文件A 全量落盘不截断
# 2026-10-05 - 小欧 - c: allocator 探测10次耗尽退化全局MAX(m)+1 的 for-else 分支补 ERROR 日志(此前无任何日志, 无法确证是否发生)
# 2026-10-05 - 小欧 - b: 新增 next_message_id(发号自 id_sequence); user/assistant 两侧 id 收口同一序列;
#   AssistantMessageIdAllocator 整类退役(连同 _assistant_ids 缓存/threading.Lock/10次探测/always_new/_allocator 单例)
def _warn_oversize_step_dict(step_dict, tag: str = "") -> None:
    """递归统计超限(列表>1000项/字符串>10万字符)仅告警 — 安全网不砍数据 — 小欧 2026-08-23
    2026-10-20 小欧 - 扫描是软信号告警(不砍数据), 原 error 级会被 E2E 日志断言误判为故障,
      列表档与字符串档统一降为 warning。"""
    if isinstance(step_dict, dict):
        for k, v in step_dict.items():
            _warn_oversize_step_dict(v, f"{tag}{k}.")
    elif isinstance(step_dict, list):
        if len(step_dict) > _ALARM_STEP_ITEMS:
            logger.warning(f"[storage]{tag}列表超大({len(step_dict)}项>告警线{_ALARM_STEP_ITEMS}), 请核查工具层自截断")
        for i, item in enumerate(step_dict):
            _warn_oversize_step_dict(item, f"{tag}[{i}].")
    elif isinstance(step_dict, str):
        if len(step_dict) > _ALARM_STEP_STR_LEN:
            logger.warning(f"[storage]{tag}字符串超长({len(step_dict)}字符>告警线{_ALARM_STEP_STR_LEN}), 请核查工具层自截断")


def append_execution_step(conn: Connection, ai_message_id: int, session_id: str,
                          step_index: int, step_dict: dict, task_id: Optional[str] = None,
                          usage: Optional[str] = None,
                          user_message_id: Optional[int] = None) -> None:
    """运行期逐步落库 — 小欧 2026-07-14
    小欧 2026-07-21: 落库前截断超大 tool_result(列表+字符串)防 SQLite 撑爆; 不碰 observation
    2026-08-16 - 小欧 - S2-2: chat_task_steps 补 task_id 列（任务级贯通，10.1.7-2）
    2026-08-19 - 小欧 - v2.0: 表改名 chat_task_steps + 参数 message_id→ai_message_id + 新增 usage/user_message_id 列
    2026-08-23 - 小欧 - 截断退役(文档落码): 截断退役→超限 error 告警(现役表不截断);
      完整 step_json 落库保回放源(5.1); 签名/返回值保持原样(-> None)——文件A 定位键已改
      step/tool_no/retry_no 三键组(实时落盘), 不再需要本函数返回主键
    2026-10-01 - 小欧 - 幂等化: ON CONFLICT DO NOTHING 配 idx_steps_unique,
      实时落库后重试/并发不再撞 IntegrityError(解 [1] A3)
    2026-10-01 - 小欧 - task_id 缺失即抛(解 [1] E5/E6): 实测 SQLite 唯一索引中 NULL 互不相等,
      task_id 为 NULL 时 idx_steps_unique 完全失效(重复行可无限插入, 已构造实证);
      表达式索引 COALESCE(task_id,'') 虽可归一, 但无法作 ON CONFLICT 的冲突目标(实测报
      "does not match any PRIMARY KEY or UNIQUE constraint"), 会连带废掉 A3 的幂等。
      故不改索引结构, 改为在写入口 fail-loud: task_id 缺失直接抛, 杜绝 NULL 行产生。"""
    if not task_id:
        raise ValueError(
            f"append_execution_step 缺 task_id(唯一索引对 NULL 失效, 须 fail-loud): "
            f"ai_message_id={ai_message_id}, step_index={step_index}"
        )
    _warn_oversize_step_dict(step_dict)
    conn.execute(
        "INSERT INTO chat_task_steps(ai_message_id, task_id, session_id, step_index, step_json, created_at, usage, user_message_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(ai_message_id, task_id, step_index) DO NOTHING",
        (ai_message_id, task_id, session_id, step_index, safe_json_dumps(redact_step_params(step_dict)),
         get_local_iso_timestamp(), usage, user_message_id),
    )


def _strip_thought_content(steps: list) -> list:
    """thought 步骤两字段契约收口：回显只取 thought/reasoning，剥掉 content,
    仅保留 type/step/timestamp/thought/reasoning — 小欧 2026-08-30
    2026-10-01 小欧: 提为公用函数(解 [1] E11)——原只有 load_steps_by_task 做此收口,
    load_execution_steps 不做, 同一份数据经两条读入口出参形状不同(前端拿到 content 会双渲
    thought 与 response, 见 final步骤历史回放重复显示)。"""
    return [
        s if s.get("type") != "thought" else {k: v for k, v in s.items() if k != "content"}
        for s in steps
    ]


# [46b] P2b 小欧 2026-11-17: 工具触达路径派生单一真源 — agent_runner 收尾落库与
#   存量回填脚本共用(复用优先), 归一口径与 browse.root_relative 一致(根内得相对 posix, 根外跳过)
# 2026-11-18 - 小欧 - [46b] 会审整改: 原只走 browse.root_relative(仅吃绝对路径), 工具常传相对路径
#   (backend/app/x.py) → 按后端进程 CWD 解析成 backend/backend/app/x.py 或 None, 与前端 toRelativePath
#   (接受相对路径) 并非同口径; 现补相对路径归一 + params 非 dict 防御 — 小欧-2026-11-18
def _tool_path_relative(raw: str) -> Optional[str]:
    """工具入参路径 → 项目根相对 posix 路径(与前端 toRelativePath 同口径) — 小欧 2026-11-18

    绝对路径交 browse.root_relative(根外返 None); 相对路径归一后直接返回, 不按后端进程 CWD 解析;
    URL/自定义 scheme/控制字符/含 .. 越界段一律丢弃(不造假链接)。
    """
    p = raw.strip()
    if not p or any(ord(c) < 32 for c in p):
        return None
    if p.startswith("/"):
        # POSIX 绝对路径在本机不属于项目根, 必须丢弃: Windows 下 Path.is_absolute() 对 "/a/b" 为 False,
        #   漏判会被当相对链归一成 "a/b" 假链接 — 小欧-2026-11-18
        return None
    if Path(p).is_absolute():
        return browse.root_relative(p)
    if "://" in p or (len(p) > 1 and p[1] == ":" and p[0].isalpha()):
        return None
    segs = [s for s in p.replace("\\", "/").split("/") if s not in ("", ".")]
    return "/".join(segs) if segs and ".." not in segs else None


def derive_tool_paths_from_steps(steps: list) -> list:
    """[46b] P2b 小欧 2026-11-17: 从 execution_steps 派生工具触达的相对 posix 路径(去重保序)。
    与前端 roundHits 同口径: 只取 type=action 步的 tools[].params.path, 经 _tool_path_relative
    归一为项目根相对路径(与 recentFiles.path 同键), 绝对根外路径跳过; 项目根由 browse.root_relative
    内部读 get_config().get_project_root()(`browse_service.py:217`), 无需外部传参。
    收尾时调用一次, 替代前端 store 实时计算, 使推荐行冷启动不缺失。"""
    out: list = []
    seen: set = set()
    for s in steps or []:
        if not isinstance(s, dict) or s.get("type") != "action":
            continue
        for tool in s.get("tools") or []:
            params = tool.get("params") if isinstance(tool, dict) else None
            raw = params.get("path") if isinstance(params, dict) else None
            if not raw or not isinstance(raw, str):
                continue
            rel = _tool_path_relative(raw)
            if rel and rel not in seen:
                seen.add(rel)
                out.append(rel)
    return out


def load_execution_steps(conn: Connection, ai_message_id: int, task_id: Optional[str] = None) -> Optional[list]:
    """从 chat_task_steps 表组装步骤列表（v2.0: 不再回退读 chat_messages.execution_steps）
    返回结构与原签名完全一致：命中返回 list[step_dict]（按 step_index 升序），未命中返回 []，
    调用方（load_chain_messages_in_id_range / stream_reader 回放）行为不变 — 小欧 2026-08-19
    2026-10-01 小欧: thought 收口与 load_steps_by_task 统一(解 [1] E11, 见 _strip_thought_content)"""
    if task_id is not None:
        rows = conn.execute(
            "SELECT step_json FROM chat_task_steps WHERE ai_message_id=? AND task_id=? ORDER BY step_index ASC",
            (ai_message_id, task_id),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT step_json FROM chat_task_steps WHERE ai_message_id=? ORDER BY step_index ASC",
            (ai_message_id,),
        ).fetchall()
    if rows:
        return _strip_thought_content([parse_json(r["step_json"], label="step_json") for r in rows])
    return []


def load_execution_steps_batch(conn: Connection, keys: list) -> dict:
    """批量加载步骤（P1-① 消除 N+1）— 小欧 2026-10-27

    一次查询替代 N 次 load_execution_steps：对会话消息加载场景，避免对每个
    (ai_message_id, task_id) 单独发 SQL。实测 86 次 → 1 次（目标会话）。

    keys: list[tuple[int, Optional[str]]]，每项 (ai_message_id, task_id)，
          task_id 可为 None（退化按 ai_message_id 跨任务混读，与单查语义一致）。
    返回: dict[(ai_message_id, task_id), list[step_dict]]，每个请求键独立正确取值：
          - 精确键 (ai, task) → 该 ai 下 task_id=task 的步骤
          - None 键 (ai, None) → 该 ai 全部 task 步骤（对齐单查 task_id=None 跨任务全读）
          混合键（同 ai 同时传 None 与精确键）两键各自独立正确，互不吞没。
    未命中（无步骤）的键补 []。

    与 load_execution_steps 的返回结构/thought 收口完全一致（_strip_thought_content）。
    健壮性：按 ai_message_id 聚合 task 集合，动态 OR 分批（_BULK_CHUNK），
    防大 keys 触发 SQLite "Expression tree too large"（>~1000 个 OR 条件）。
    """
    if not keys:
        return {}
    seen = list(dict.fromkeys(keys))

    # 按 ai_message_id 聚合需要的 task 集合；None 表示该 ai 全读(覆盖其精确键)
    need: dict = {}
    for _ai, _tid in seen:
        need.setdefault(_ai, set()).add(_tid)

    _BULK_CHUNK = 500   # 每批 ai 数; 防动态 OR 表达式树超深(实测 ~1000 条件 SQLite 报 "Expression tree too large")
    result: dict = {}
    _ai_all = list(need)
    for _i in range(0, len(_ai_all), _BULK_CHUNK):
        _chunk = _ai_all[_i:_i + _BULK_CHUNK]
        conds, params = [], []
        for _ai in _chunk:
            _tids = need[_ai]
            if None in _tids:
                conds.append("(ai_message_id=?)")          # 全读已覆盖该 ai 的精确键行
                params.append(_ai)
            else:
                _ph = ",".join("?" * len(_tids))
                conds.append(f"(ai_message_id=? AND task_id IN ({_ph}))")
                params.extend([_ai] + list(_tids))
        sql = ("SELECT ai_message_id, task_id, step_json FROM chat_task_steps "
               "WHERE " + " OR ".join(conds) + " ORDER BY ai_message_id, step_index ASC")
        rows = conn.execute(sql, params).fetchall()

        # 按实际 (ai, task) 分组; None 键取该 ai 全部 task 行再按 step_index 归并(对齐单查跨任务全局序)
        by_actual: dict = {}
        for r in rows:
            by_actual.setdefault((r["ai_message_id"], r["task_id"]), []).append(
                parse_json(r["step_json"], label="step_json"))
        for _ai in _chunk:
            for _tid in need[_ai]:
                if _tid is None:
                    _vals = [s for (_a, _t), _lst in by_actual.items() if _a == _ai for s in _lst]
                    _vals.sort(key=lambda s: s.get("step_index", 0))
                else:
                    _vals = by_actual.get((_ai, _tid), [])
                result[(_ai, _tid)] = _strip_thought_content(_vals)
    return result




# ====================================================================
# 任务级读写落库（2026-08-16 定案）— 小欧 2026-08-16
# ====================================================================

# ---- -1 chat_tasks 任务行落库 ----

def insert_task(
    conn: Connection, *,
    task_id: str, session_id: str, user_message_id: Optional[int], ai_message_id: Optional[int] = None,
    user_input: str, context_link_mode: str, context_root_task_id: str,
    task_model: ModelRef,
    creation_source: str = "user",
) -> None:
    """chat_tasks 任务行创建 INSERT（随任务启动，stream_orchestrator 建 task_id 后调用）— 小欧 2026-08-16
    2026-08-22 小欧 归一报告v1.25 6.3: provider/model/display_name 三分离入参 → task_model: ModelRef 单结构,
    落 sessionModel JSON 单列(display_name 列废弃不写, 设计要求2)"""
    now = get_local_iso_timestamp()
    conn.execute(
        """INSERT INTO chat_tasks
           (task_id, session_id, user_message_id, ai_message_id, user_input, context_link_mode,
            context_root_task_id, sessionModel, creation_source, start_time, status, created_at, updated_at,
            owner_boot_id, owner_pid, heartbeat_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (task_id, session_id, user_message_id, ai_message_id, user_input,
         context_link_mode, context_root_task_id,
         task_model.model_dump_json(),   # 必填参数直取( 删永不可达的 else None 死防御) 小欧 2026-08-22
         creation_source,
         now, ChatTaskStatus.EXECUTING.value, now, now,
         _PROCESS_BOOT_ID, _PROCESS_PID, now),
    )


def _warn_zero_row(op: str, key_label: str, key_value: str, reason: str,
                    level: str = "warning") -> None:
    """UPDATE 影响 0 行的统一告警出口 — 小欧 2026-09-29

    病根: UPDATE ... WHERE task_id=? 命中 0 行不报错, 终态/累计静默丢失, 事后无从追溯。
    为何做成单一出口(DRY/复用优先): 本模块 update_task/update_task_accumulation/update_session_accumulation
    三处同款判据(log 文案仅 op/主键标签/成因不同), 集中一处后改格式/加字段只动一个点。
    只告警不改控制流: 保持"缺行不阻断主链路"既有设计(禁止backward), 供日志侧对账定位。
    2026-10-01 小欧: 增 level 参数(解 [1] E9)——"字段永久丢失且不可事后补算"的场景提级 error,
      仅"可由后续流程覆盖"的场景留 warning。
    """
    _msg = f"[storage] {op} 影响0行({key_label}={key_value}): {reason}"
    (logger.error if level == "error" else logger.warning)(_msg)


def update_task(
    conn: Connection, *,
    task_id: str, response: Optional[str] = None, status: str = None,
    end_time: Optional[str] = None, duration: Optional[float] = None,
    accumulated_usage: Optional[Dict] = None, llm_call_count: Optional[int] = None,
    total_steps: Optional[int] = None, retry_count: Optional[int] = None,
    error_type: Optional[str] = None, error_message: Optional[str] = None,
    artifacts: Optional[list] = None,
    ref_ledger: Optional[list] = None, tool_paths: Optional[list] = None,
) -> None:
    """chat_tasks 任务终态 UPDATE（随任务结束，agent_runner finally 落库）— 幂等、缺省字段不覆盖 — 小欧 2026-08-16
    2026-11-03 小欧 - 补 status 词表校验: 非法值打 ERROR 并 fail-safe 落 failed(同 _STATUS_MAP 原则), 不阻断主链路。"""
    if status is not None and status not in CHAT_TASK_STATUSES:
        logger.error(
            f"[storage] update_task 收到非法 status={status!r}(task={task_id}), "
            f"合法值={sorted(CHAT_TASK_STATUSES)}, 已按 fail-safe 落 failed"
        )
        status = ChatTaskStatus.FAILED.value
    _f, _v = [], []
    for _k, _val in (("response", response), ("status", status), ("end_time", end_time),
                     ("duration", duration), ("accumulated_usage", accumulated_usage),
                     ("llm_call_count", llm_call_count), ("total_steps", total_steps),
                     ("retry_count", retry_count), ("error_type", error_type),
                     ("error_message", error_message), ("artifacts", artifacts),
                     # [46b] P2b 小欧 2026-11-17: 补两渲染要素快照字段
                     ("ref_ledger", ref_ledger), ("tool_paths", tool_paths)):
        if _val is not None:
            # [46b] P2b 小欧 2026-11-17: 快照字段与列异名映射(ref_ledger→ref_ledger_json 等),
            #   其余字段同名直写
            _col = {"ref_ledger": "ref_ledger_json", "tool_paths": "tool_paths_json"}.get(_k, _k)
            _f.append(f"{_col} = ?")
            _v.append(safe_json_dumps(_val) if _k in ("accumulated_usage", "artifacts", "ref_ledger", "tool_paths") else _val)
    if not _f:
        return
    _f.append("updated_at = ?"); _v.append(get_local_iso_timestamp())
    _v.append(task_id)
    _rc = conn.execute(f"UPDATE chat_tasks SET {', '.join(_f)} WHERE task_id = ?", _v).rowcount
    if _rc == 0:  # 小欧 2026-09-29: 补 0 行告警 —— 2026-09-29 19:49 PAR-05 故障中任务行压根没建成,
        #   终态 UPDATE 静默影响0行, 当时日志无任何痕迹, 只能靠事后比对 DB 才定位; 现即时留痕。
        # 2026-10-01 小欧 解 E9: 升级为 ERROR 且补齐"本可救回"的判据 ——
        #   update_task 命中 0 行意味着终态/耗时/统计永久丢失(不可事后补算), 且后续
        #   reconcile_orphaned_tasks 只改 status 不会修这些字段, 故属不可恢复丢失。
        #   仍是 warning+不阻断控制流(禁止 backward, 缺行不阻断主链路), 但提级确保对账能发现。
        _warn_zero_row("update_task", "task", task_id,
                       "任务行缺失(未建立或已清理), 终态/耗时/统计永久丢失且无法事后补算",
                       level="error")


def heartbeat_task(conn: Connection, task_id: str) -> int:
    """刷新运行中任务的心跳, 供启动收尾判断 owner 是否仍活着 — 小欧 2026-12-08
    只刷 executing 行; 返回影响行数(0=任务已终态或不存在, 属正常竞态)。"""
    now = get_local_iso_timestamp()
    return conn.execute(
        "UPDATE chat_tasks SET heartbeat_at = ? WHERE task_id = ? AND status = ?",
        (now, task_id, ChatTaskStatus.EXECUTING.value),
    ).rowcount


def reconcile_orphaned_tasks(conn: Connection, boot_iso: str) -> int:
    """启动期僵尸任务收尾：把【owner 已死】的 status='executing' 残行改终态 — 小欧 2026-09-29
    病根：status 只由 agent_runner finally 改（agent_runner.py:624），进程被 kill 时
    finally 不执行 → 残行永久 'executing'，前端徽标永远显示"执行中"。
    2026-12-08 小欧 - 多实例共享库修复(实测 8500 SPA 后端在跑的任务被开发后端误标 failed):
      归属判据 = start_time < boot_iso(旧行) + 非本进程 owner + 无新鲜心跳;
      - owner_boot_id 相同: 本进程自己的行, 绝不收尾;
      - heartbeat_at 新鲜(<= TASK_HEARTBEAT_STALE_SEC): 另一活实例仍在执行, 不收尾;
      - 旧行(owner/heartbeat 均空): 退回原 start_time < boot_iso 口径。
    前提：各值同为本地 naive ISO，同机同时区可比；时钟回拨则不成立。
    终态复用 failed + error_type=task_interrupted；不新增状态值
    （'interrupted' 已被前端 ToolCallLine 占用为"工具被拒"语义）。
    duration 不补算：被打断无真实耗时，补算即编造。幂等，返回受影响行数。"""
    # 函数内惰性导入断环(storage→task包__init__→task_registry→storage), 与终步摘要词表同型 — 小欧 2026-12-20
    from app.services.task.task_constant import TASK_HEARTBEAT_STALE_SEC

    now = get_local_iso_timestamp()
    stale_cutoff = (datetime.now() - timedelta(seconds=TASK_HEARTBEAT_STALE_SEC)).isoformat()
    cur = conn.execute(
        """UPDATE chat_tasks
           SET status = ?,
               error_type = 'task_interrupted',
               error_message = '服务重启导致任务中断，后端不支持续算，请重新发起',
               end_time = ?, updated_at = ?
         WHERE status = ?
           AND (start_time IS NULL OR start_time < ?)
           AND COALESCE(owner_boot_id, '') <> ?
           AND (heartbeat_at IS NULL OR heartbeat_at < ?)""",
        (ChatTaskStatus.FAILED.value, now, now,
         ChatTaskStatus.EXECUTING.value, boot_iso,
         _PROCESS_BOOT_ID, stale_cutoff),
    )
    return cur.rowcount


def set_final_summary_status(
    conn: Connection, *, task_id: str, status: str, error: str = ""
) -> bool:
    """写 chat_tasks 终步摘要状态(前端徽标与失败提示的数据真源) — 小欧 2026-12-15
    状态词表只认 task_constant.FINAL_SUMMARY_STATUSES; task_id 不存在返回 False。"""
    from app.services.task.task_constant import FINAL_SUMMARY_STATUSES
    if status not in FINAL_SUMMARY_STATUSES:
        logger.error(f"[final_summary] 非法状态拒写: task={task_id} status={status!r}")
        return False
    cur = conn.execute(
        "UPDATE chat_tasks SET final_summary_status = ?, final_summary_error = ? WHERE task_id = ?",
        (status, error, task_id),
    )
    return cur.rowcount > 0


def reconcile_pending_final_summary(conn: Connection) -> int:
    """启动期收尾: 上次进程退出遗留的 pending 摘要任务不可能再被本进程完成, 统一置 skipped(定案口径, 不渲染徽标) — 小欧 2026-12-15
    仅改 pending 行, 不碰 done/skipped/failed; 幂等, 返回受影响行数。"""
    from app.services.task.task_constant import (
        FINAL_SUMMARY_STATUS_PENDING,
        FINAL_SUMMARY_STATUS_SKIPPED,
    )
    cur = conn.execute(
        "UPDATE chat_tasks SET final_summary_status = ?, final_summary_error = '' WHERE final_summary_status = ?",
        (FINAL_SUMMARY_STATUS_SKIPPED, FINAL_SUMMARY_STATUS_PENDING),
    )
    return cur.rowcount


# ---- -3 token_usage 落库 ----

def token_usage_insert(
    conn: Connection, *,
    session_id: str, task_id: str, llm_call_count: int,
    task_model: ModelRef,
    prompt_tokens: int, completion_tokens: int, total_tokens: int,
) -> None:
    """token_usage 每轮 LLM 调用一行 INSERT — 小欧 2026-08-16
    2026-08-22 小欧 归一报告v1.25 6.3: model/provider 两分离入参 → task_model: ModelRef 单结构落 JSON 单列"""
    conn.execute(
        """INSERT INTO token_usage
           (session_id, task_id, llm_call_count, task_model,
            prompt_tokens, completion_tokens, total_tokens, created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        (session_id, task_id, llm_call_count,
         task_model.model_dump_json(),
         prompt_tokens or 0, completion_tokens or 0, total_tokens or 0,
         get_local_iso_timestamp()),
    )


# ---- token 四层同构：任务级/会话级实时累计 + 链级计算派生 — 小欧 2026-08-20 ----

_EMPTY_TOKEN = types.MappingProxyType({"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})  # 11.1 冻结常量: 防外部 mutate 污染全局 — 小欧 2026-08-20


def _normalize_acc(raw, label):
    """解析 token 累计 JSON, 空对象/缺键/非法统一归一为含3键零值 — 小欧 2026-08-20
    注: parse_json('{}') 返回 {} 为 truthy, 不能用 `or` 兜底(会漏 KeyError), 故显式判键
    11.1 增强(2026-08-20 小欧): 已存 dict 若只含部分键(如 {'prompt_tokens':5}), 缺键统一补零并强转 int,
        保留已存键, 杜绝下游 update 的 _old[k] KeyError 与 react_cycle 基线 [k] KeyError(历史累计被静默清零)"""
    _p = parse_json(raw, label=label) if raw else None
    if not isinstance(_p, dict) or "prompt_tokens" not in _p:
        return dict(_EMPTY_TOKEN)
    return {
        "prompt_tokens": int(_p.get("prompt_tokens") or 0),
        "completion_tokens": int(_p.get("completion_tokens") or 0),
        "total_tokens": int(_p.get("total_tokens") or 0),
    }


def query_task_accumulation(conn: Connection, *, task_id: str) -> dict:
    """读取任务级 token 当前累计值（JSON）— 11.1"""
    row = conn.execute(
        "SELECT task_accumulated_tokens FROM chat_tasks WHERE task_id = ?",
        (task_id,)).fetchone()
    if not row:  # 11.1 增强: 任务行缺失时返回零值, 避免 None 下标 TypeError 崩溃 — 小欧 2026-08-20
        return dict(_EMPTY_TOKEN)
    return _normalize_acc(row["task_accumulated_tokens"], label="task_acc")


def query_session_accumulation(conn: Connection, *, session_id: str) -> dict:
    """读取会话级 token 当前累计值（JSON）— 11.1"""
    row = conn.execute(
        "SELECT session_accumulated_tokens FROM chat_sessions WHERE id = ?",
        (session_id,)).fetchone()
    if not row:  # 11.1 增强: 会话行缺失时返回零值, 避免 None 下标 TypeError 崩溃 — 小欧 2026-08-20
        return dict(_EMPTY_TOKEN)
    return _normalize_acc(row["session_accumulated_tokens"], label="session_acc")


def update_task_accumulation(conn: Connection, *, task_id: str, llm_call_count_token: dict) -> None:
    """任务级 token 实时累计 — 11.1"""
    _old = query_task_accumulation(conn, task_id=task_id)
    _new = {k: _old[k] + int(llm_call_count_token.get(k) or 0)
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
    _rc = conn.execute("UPDATE chat_tasks SET task_accumulated_tokens = ? WHERE task_id = ?",
                       (safe_json_dumps(_new), task_id)).rowcount
    if _rc == 0:  # 11.1 增强: 任务行缺失时 UPDATE 影响0行致累计静默丢失, 显式告警 — 小欧 2026-08-20
        _warn_zero_row("update_task_accumulation", "task", task_id, "任务行可能缺失或列未落库")


def update_session_accumulation(conn: Connection, *, session_id: str, llm_call_count_token: dict) -> None:
    """会话级 token 实时累计 — 11.1"""
    _old = query_session_accumulation(conn, session_id=session_id)
    _new = {k: _old[k] + int(llm_call_count_token.get(k) or 0)
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
    _rc = conn.execute("UPDATE chat_sessions SET session_accumulated_tokens = ? WHERE id = ?",
                       (safe_json_dumps(_new), session_id)).rowcount
    if _rc == 0:  # 11.1 增强: 会话行缺失时 UPDATE 影响0行致累计静默丢失, 显式告警 — 小欧 2026-08-20
        _warn_zero_row("update_session_accumulation", "session", session_id, "会话行可能缺失或列未落库")


def count_chain_siblings(conn: Connection, *, context_root_task_id: str, current_task_id: str) -> int:
    """统计同链内**已存在的 link 任务**数(不含当前任务) — link 序号 N 的数据源()

    2026-10-09 小欧: 新增。history_context 首帧 compressed 需要"第N个link任务"前缀,
      而全仓无 link 序号字段(代码缺口)。N = 本函数返回值 + 1。
    2026-10-10 小欧 修正: 必须限定 context_link_mode='linked'。
      病根: 链根自身就在 chat_tasks 里(实测 root=自身/mode=independent, 且是链内最早一行),
      原 SQL 只排除 task_id != 当前, 链根被计入兄弟 → 第1个 link 任务显示"第16个link任务"。
      限定 linked 后 N 恰为 link 任务序; 独立任务(root=自身)恒 0 → N=1。
    """
    return conn.execute(
        "SELECT COUNT(*) FROM chat_tasks "
        "WHERE context_root_task_id = ? AND task_id != ? AND context_link_mode = 'linked'",
        (context_root_task_id, current_task_id),
    ).fetchone()[0]


def get_chain_summary_anchor(conn: Connection, *, context_root_task_id: str, current_task_id: str) -> Optional[dict]:
    """取同链内最近的**非空摘要锚点**(摘要实际覆盖上界所在的任务行) — 小欧 2026-10-14

    linked 增量摘要(锚点复用): 每次 link 启动不再全量重压, 而是找到上次压出来的那份摘要,
    只把"锚点之后新长出来的对话"再压一次。故锚点任务 = 同一 context_root_task_id 链内、
    task_id != 当前任务、task_summary 非空、user_message_id 有效且早于当前任务的任务行中,
    按 user_message_id 倒序第一行(带摘要的最近前序任务行, 非任意带摘要行); 其摘要覆盖锚点
    任务本身至其最后一个已落库 step, 故转载下界从锚点之后下一任务首条起。

    返回 None 表示无锚点(首次 link / 旧库无摘要 / 锚点行已被删) —— 调用方按"无锚点老路"处理,
    即全量判定压缩, 行为与改造前完全一致(零退化, 不新增任何失败分支)。

    返回 delta_lower_message_id = 锚点之后下一任务的首条 uid(无下一任务行时防御回落锚点 uid+1) = 转载段加载下界
    (cum.id>=该值, 闭下界; 同时排除锚点任务首条及其运行中追加行), 调用方直传 history_loader 即可,
    无需自己算偏移(下界语义权威归本函数, 不外泄)。 — 小欧 2026-10-14; 2026-12-15 小欧 改转载起点口径
    """
    row = conn.execute(
        "SELECT task_id, task_summary, user_message_id FROM chat_tasks "
        "WHERE context_root_task_id = ? AND task_id != ? "
        "  AND task_summary IS NOT NULL AND task_summary != '' AND user_message_id IS NOT NULL "
        "  AND user_message_id < (SELECT user_message_id FROM chat_tasks WHERE task_id = ?) "
        "ORDER BY user_message_id DESC LIMIT 1",
        (context_root_task_id, current_task_id, current_task_id),
    ).fetchone()
    if not row:
        return None
    _anchor_uid = row["user_message_id"]
    _next = conn.execute(
        "SELECT MIN(user_message_id) FROM chat_tasks "
        "WHERE context_root_task_id = ? AND user_message_id IS NOT NULL AND user_message_id > ?",
        (context_root_task_id, _anchor_uid),
    ).fetchone()
    # 2026-12-15 小欧 - 转载起点为锚点之后下一任务首条 uid: 锚点任务运行中追加行 id 亦大于锚点 uid,
    #   只用 uid+1 会把追加行及其逐行终答复重复装入 delta, 故下界抬至下一任务首条 — 小欧-2026-12-15
    _lower = int(_next[0]) if (_next and _next[0] is not None) else _anchor_uid + 1
    return {
        "task_id": row["task_id"],
        "summary": row["task_summary"],
        "user_message_id": _anchor_uid,
        "delta_lower_message_id": _lower,
    }


def save_chain_cover_summary(conn: Connection, *, context_root_task_id: str,
                             current_task_id: str, summary: str) -> Optional[str]:
    """把本次摘要写到"链内紧邻本任务之前的任务行"(=下次 link 的锚点) —— 小欧 2026-10-14

    写回链单一出口: 定位覆盖上界 + 写入一气完成, 调用方只调本函数。 — 小欧 2026-10-14
    返回落库的 task_id; 返回 None = 未落库(空摘要 / 链内无覆盖上界任务行 / 写入影响行数≠1),
      调用方仅告警 —— 摘要本次已注入上下文, 写回失败只损失下次增量收益, 下次无锚点走老路, 不退化。
    幂等: 同一覆盖行重复写覆盖为最新摘要(再压场景天然如此)。
    """
    if not summary:
        return None   # 空摘要不写, 防把有效锚点洗成无效锚点
    row = conn.execute(
        "SELECT task_id FROM chat_tasks "
        "WHERE context_root_task_id = ? AND task_id != ? AND user_message_id IS NOT NULL "
        "  AND user_message_id < (SELECT user_message_id FROM chat_tasks WHERE task_id = ?) "
        "ORDER BY user_message_id DESC LIMIT 1",
        (context_root_task_id, current_task_id, current_task_id),
    ).fetchone()
    if not row:
        return None
    _n = conn.execute(
        "UPDATE chat_tasks SET task_summary=? WHERE task_id=?",
        (summary, row["task_id"]),
    ).rowcount
    return row["task_id"] if _n == 1 else None


def save_final_cover_summary(conn: Connection, *, current_task_id: str, summary: str) -> bool:
    """final 摘要直写本任务行(同事务): 恒真返回(True 已落库 / False 条件不满足未写) — 小欧 2026-12-15

    语义与 save_chain_cover_summary 的 Optional[task_id] 不同: 本函数写任务自身行,
    不存在覆盖行定位, 故不存在"无上界行"分支; 只 UPDATE task_summary 一列,
    不触碰定位键(user_message_id/context_root_task_id/total_steps)。
    幂等: 仅当本行摘要为空才写; 已有非空摘要(后起 start 先写)时让位返 False 不覆盖。
    """
    if not current_task_id:
        logger.warning("[save_final_cover_summary] 未写: current_task_id 为空")
        return False
    if not (summary or "").strip():
        logger.warning(f"[save_final_cover_summary] 未写(task={current_task_id}): summary 空/纯空白, 防把有效锚点洗成无效锚点")
        return False   # 空/纯空白不写, 防把有效锚点洗成无效锚点
    _n = conn.execute(
        "UPDATE chat_tasks SET task_summary=? WHERE task_id=? AND (task_summary IS NULL OR task_summary='')",
        (summary, current_task_id),
    ).rowcount
    if _n != 1:
        _exist = conn.execute(
            "SELECT task_summary FROM chat_tasks WHERE task_id=?", (current_task_id,)).fetchone()
        if _exist is None:
            logger.warning(f"[save_final_cover_summary] 未写(task={current_task_id}): 本任务行不存在, 锚点不动")
        else:
            logger.info(f"[save_final_cover_summary] 未写(task={current_task_id}): 已有非空锚点(后起start先写), final让位不覆盖")
    return _n == 1


def query_chain_accumulation(conn: Connection, *, context_root_task_id: str, current_task_id: str) -> dict:
    """上下文链 token 累计（计算派生，不落库）— 满足链根聚合语义
    对同 context_root_task_id 的所有「已完成」任务聚合 token_usage（排除当前运行中任务），
    independent 任务 context_root_task_id=自身 → 仅自身（清零重算）；linked 任务链根共享 → 全链 SUM。
    """
    _row = conn.execute(
        "SELECT COALESCE(SUM(prompt_tokens),0) AS p, COALESCE(SUM(completion_tokens),0) AS c, COALESCE(SUM(total_tokens),0) AS t "
        "FROM token_usage WHERE task_id IN (SELECT task_id FROM chat_tasks WHERE context_root_task_id = ?) "
        "AND task_id <> ?",
        (context_root_task_id, current_task_id)).fetchone()
    return {"prompt_tokens": int(_row["p"] or 0), "completion_tokens": int(_row["c"] or 0), "total_tokens": int(_row["t"] or 0)}


# ---- -4 chat_sessions sessionModel 生效 ----  2026-08-22 L2 会话级模型覆盖(结构化 provider+model)

def parse_session_model(raw) -> Optional[SessionModelOverride]:
    """chat_sessions.sessionModel 列(JSON 文本)反序列化为结构化模型; 空/非法→None 2026-08-22
    全系统唯一解析点(消除 message_service/session_service 重复实现, DRY), 返回 SessionModelOverride"""
    if not raw:
        return None
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        if not data:
            return None
        return SessionModelOverride(**data)
    except Exception:
        logger.warning(f"[session] sessionModel 解析失败, 视为未设置: {raw}")
        return None


def get_session_model(conn: Connection, session_id: str) -> Optional[SessionModelOverride]:
    """读 chat_sessions.sessionModel（L2 会话级模型覆盖, 结构化）—  2026-08-22 改结构化 JSON:
    返回 SessionModelOverride(provider+model) 或 None（未设置）"""
    row = conn.execute(
        "SELECT sessionModel FROM chat_sessions WHERE id=? AND is_deleted=FALSE",
        (session_id,),
    ).fetchone()
    raw = row["sessionModel"] if row and row["sessionModel"] else None
    if not raw:
        return None
    return parse_session_model(raw)


# ---- -5 chat_session_trust 落库 ----

def list_session_trust(conn: Connection, session_id: str) -> list:
    """D1(10.5 问题4): 会话已信任对象清单（tool+path, path 可为 NULL=工具级通配）— 小欧 2026-08-20; v1.5 增 path 返回"""
    rows = conn.execute(
        "SELECT id, tool_name, path, created_at FROM chat_session_trust WHERE session_id=? ORDER BY id DESC",
        (session_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def delete_session_trust(conn: Connection, session_id: str, tool_name: str, path: Optional[str] = None) -> bool:
    """D3(10.5 问题4): 撤销会话对指定信任对象的信任——(tool, path) 精确撤销, path=None 仅删工具级通配行 — 小欧 2026-08-20; v1.5 增 path 匹配
    2026-10-05 小欧 提示(B语义下): check_session_trust 已改为按 path 跨工具放行 —— 只删某一工具的那行,
      同路径下其它工具的登记仍使该目录豁免。
    2026-10-06 小欧 撤销侧对齐落库侧与放行侧("信任反复弹窗"修复配套): 落库已改为登记【所在目录】,
      故撤销一律经 trust_scope_path 归一(传文件或传目录都能命中同一行), 且**跨工具一并删** ——
      放行是跨工具的, 撤销若只删本工具行则该目录实际仍被信任, 撤销形同虚设(安全缺口)。
      path=None 仍只删本工具的通配行(无路径工具之间不互相牵连)。"""
    if path is None:
        cur = conn.execute(
            "DELETE FROM chat_session_trust WHERE session_id=? AND tool_name=? AND path IS NULL",
            (session_id, tool_name),
        )
    else:
        # 跨工具删除: WHERE 不带 tool_name, 与 check_session_trust 的跨工具放行口径对称
        cur = conn.execute(
            "DELETE FROM chat_session_trust WHERE session_id=? AND path=?",
            (session_id, trust_scope_path(path, tool_name)),
        )
    return cur.rowcount > 0


# ---- -6 token_usage 四维度查询 API ----

def query_token_usage(
    conn: Connection, *, session_id: Optional[str] = None,
    task_id: Optional[str] = None, model_ref: Optional[ModelRef] = None,
) -> Dict:
    """token 四维度聚合查询（按 session/task/model 过滤 + 三个 token 求和）— 口径同 9.7 — 小欧 2026-08-16
    2026-08-22 小欧 归一报告v1.25 6.3: model 裸列过滤 → task_model JSON 列 json_extract 双键过滤"""
    _w, _v = [], []
    for _k in ("session_id", "task_id"):
        _x = {"session_id": session_id, "task_id": task_id}[_k]
        if _x:
            _w.append(f"{_k} = ?"); _v.append(_x)
    if model_ref:
        _w.append("json_extract(task_model,'$.provider')=? AND json_extract(task_model,'$.model')=?")
        _v.extend([model_ref.provider, model_ref.model])
    _where = ("WHERE " + " AND ".join(_w)) if _w else ""
    row = conn.execute(
        f"SELECT COUNT(*) AS calls, "
        f"COALESCE(SUM(prompt_tokens),0) AS prompt_tokens, "
        f"COALESCE(SUM(completion_tokens),0) AS completion_tokens, "
        f"COALESCE(SUM(total_tokens),0) AS total_tokens "
        f"FROM token_usage {_where}", _v,
    ).fetchone()
    return dict(row)


def get_previous_task_chain(conn: Connection, session_id: str) -> Optional[str]:
    """取本会话最近一条任务的链根 文档[4] 5.7 项2（2026-10-02 定案）
    口径：最近一条任务任意状态均参与（原仅认 completed，致上一任务 failed/interrupted 时链根错误回溯）。
    并发：同会话存在 running/paused 活跃任务时新消息走注入不新建任务（task_registry.has_active_task_in_session），
    故此处取到的任务必为非活跃态，不存在同组并发。
    返回 context_root_task_id（为空回退其自身 task_id）；无任务返回 None（调用方使自身为链根）"""
    row = conn.execute(
        "SELECT task_id, context_root_task_id FROM chat_tasks "
        "WHERE session_id=? ORDER BY id DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    if row:
        return row["context_root_task_id"] or row["task_id"]
    return None


def get_session_link(conn: Connection, session_id: str) -> bool:
    """取会话级 link 粘性开关（chat_sessions.link_enabled 唯一真源）— 文档[4] 5.7 项8 / 5.10.1。
    conn 级读，供编排器经 db.atxn offload 调用（与 get_previous_task_chain 同族同出口, 判定只在 storage 层）。
    COALESCE 兜 ALTER ADD COLUMN 前存量 NULL 行（=关闭）；会话不存在亦返回 False（fail-closed, 不抛
    HTTPException——避免 HTTP 层异常类型漏进 service 层编排代码）— 小欧 2026-10-03"""
    row = conn.execute(
        "SELECT COALESCE(link_enabled, 0) FROM chat_sessions "
        "WHERE id = ? AND is_deleted = FALSE",
        (session_id,),
    ).fetchone()
    return bool(row[0]) if row else False


def get_task_session_id(conn: Connection, task_id: str) -> Optional[str]:
    """task_id → session_id 反查(chat_tasks 唯一真源, 后台命令完成唤醒用) — 商量-2026-11-13
    不走内存注册表: 任务可能已清理, DB 行仍在(会话归属是落库事实)。"""
    row = conn.execute(
        "SELECT session_id FROM chat_tasks WHERE task_id=?", (task_id,)).fetchone()
    return row["session_id"] if row else None


def get_task_chain_root(conn: Connection, task_id: str) -> Optional[str]:
    """读任务自身登记的链根(context_root_task_id), 供续跑继承链不断代 — 商量-2026-11-13"""
    row = conn.execute(
        "SELECT context_root_task_id FROM chat_tasks WHERE task_id=?", (task_id,)).fetchone()
    return row["context_root_task_id"] if row else None


def set_session_link_conn(conn: Connection, session_id: str, enabled: bool) -> int:
    """写会话 link 开关，返回命中行数(0=会话不存在) — 文档[4] 5.7.14。
    conn 级写，与同族 get_session_link 对称，供编排器经 db.atxn offload 调用。
    返回 rowcount 供调用方直接判定，不需total_changes 差值反推 — 小欧 2026-10-03

    2026-10-03 小欧 - 删掉 updated_at 写入(文档[4] 5.12.3 第1条副作用修复):
      updated_at 语义是"内容变更时间", 而 list_sessions 按它 ORDER BY DESC 排序、顶栏"更新时间"
      悬浮也读它。改开关不是内容变更, 顺带刷新会把会话顶到列表首位, 属不可预期行为。
      与 set_session_info 的 PATCH 路径不同(那是真内容修改, 刷 updated_at 正确)。"""
    cursor = conn.execute(
        "UPDATE chat_sessions SET link_enabled = ? "
        "WHERE id = ? AND is_deleted = FALSE",
        (1 if enabled else 0, session_id),
    )
    return cursor.rowcount


def get_session_interject(conn: Connection, session_id: str) -> bool:
    """取会话级插话开关（chat_sessions.allow_interject 唯一真源）— 文档[11] 3.2。
    供编排器经 db.atxn offload 调用（与 get_session_link 同族同出口）。
    COALESCE → ALTER 前存量 NULL 行（=关闭）；会话不存在返回 False（fail-closed）。"""
    row = conn.execute(
        "SELECT COALESCE(allow_interject, 0) FROM chat_sessions "
        "WHERE id = ? AND is_deleted = FALSE",
        (session_id,),
    ).fetchone()
    return bool(row[0]) if row else False


def resolve_session_interject(
    conn: Connection, session_id: str, carry: Optional[bool]
) -> bool:
    """插话开关生效值(携带值优先; None=沿用会话当前值) + 携带值落库 — 文档[11] 3.4.5.2 单一真源。
    编排器(开流期)与 save_message(落库期门禁)共用; 落值失败 fail-open, 仍按携带值返回。"""
    if carry is None:
        return get_session_interject(conn, session_id)
    try:
        set_session_interject_conn(conn, session_id, carry)
    except Exception as e:  # noqa: BLE001 - 落值失败不阻断调用方(fail-open, 同 set_session_link_conn)
        logger.warning(f"[interject] 落开关失败, 按携带值继续: {e}")
    return carry


def set_session_interject_conn(conn: Connection, session_id: str, enabled: bool) -> int:
    """写会话插话开关，返回命中行数 — 文档[11] 3.4。
    **不写 updated_at**（与 set_session_link_conn 同理，见 storage.py:118 副作用修复：
    改开关非内容变更，顺带刷新会把会话顶到列表首位）。"""
    cursor = conn.execute(
        "UPDATE chat_sessions SET allow_interject = ? "
        "WHERE id = ? AND is_deleted = FALSE",
        (1 if enabled else 0, session_id),
    )
    return cursor.rowcount


# ====================================================================
# chat_user_message 读写（2026-08-19）
# ====================================================================

def insert_user_message(
    conn: Connection, *,
    session_id: str, content: str,
    client_os: str = None, browser: str = None,
    device: str = None, network: str = None,
    msg_kind: str = "user",
) -> int:
    """新建 chat_user_message 行（用户发消息时落库），返回本表 id。
    b: id 改由 id_sequence 显式指定(与 assistant 侧同一序列, 前端 user/assistant 气泡 id 不可重号);
    原依赖本表 AUTOINCREMENT 独立计数, 与 assistant 侧只能靠探测防撞 — 小欧 2026-10-05
    锚迁移("chat_messages 写保留当空气"): id 分配锚由
    chat_messages.lastrowid 显式指定 → 本表 AUTOINCREMENT 原生自增, user_message_id 入参退役;
    原 INSERT OR REPLACE 随显式 id 一并退役——自增 id 无撞键场景, 退化为普通 INSERT — 小欧 2026-08-23"""
    now = get_local_iso_timestamp()
    cursor = conn.execute(
        """INSERT INTO chat_user_message
           (id, session_id, content, client_os, browser, device, network, msg_kind, created_at)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (next_message_id(conn), session_id, content, client_os, browser, device, network,
         msg_kind, now),
    )
    return cursor.lastrowid


def delete_user_message(conn: Connection, user_message_id: int) -> int:
    """删除指定 chat_user_message 行, 返回删除行数 — 商量 2026-11-14

    用于"消息已落库但未投递任何任务"的补偿(续跑起跑失败/注入未命中),
    避免会话里残留用户可见、agent 从未读取的 system_notice。
    """
    cur = conn.execute("DELETE FROM chat_user_message WHERE id=?", (user_message_id,))
    return cur.rowcount


def bind_message_to_task(conn: Connection, user_message_id: int, task_id: str) -> bool:
    """把注入消息绑定到目标任务(执行期归属, 零 DDL, 复用已有 task_id 列) 小欧 2026-09-28 设计文档[76] 6.5
    原本 task_id 仅由 update_user_message_final 在终态回填, 任务执行期注入消息的 task_id 恒 NULL →
    左侧列表/历史 fetch 执行期均查不到。注入成功即刻回填补该空窗; 终态回填照旧(幂等重写)。
    返回 True=已绑定; False=影响0行(uid 不存在 或 task_id 已有值/任务已结束, 调用方记 warning)。"""
    cur = conn.execute(
        "UPDATE chat_user_message SET task_id=? WHERE id=? AND task_id IS NULL",
        (task_id, user_message_id))
    return cur.rowcount > 0


def update_user_message_final(
    conn: Connection, *,
    user_message_id: int, task_id: str,
    response: str, reasoning: str = None,
    outcome: str = None, task_model: Optional[ModelRef] = None,
    accumulated_usage: str = None,
) -> None:
    """任务完成后回填 final 字段到 chat_user_message
    2026-08-22 小欧 归一报告v1.25 6.3: model/provider 两分离入参 → task_model: ModelRef 落 chat_model JSON 单列
    2026-09-20 小欧 D-1修复: 注入消息补配对 INSERT(见编辑历史)
    2026-09-28 小欧 删 D-1(设计文档[76] 6.5): 复制源任务行会致列表重复条目/React key 冲突/总数虚高,
      且其 INSERT 多余(fetch 精确 JOIN 已能配对) → 删除整段与 session_id 参数(唯一用途即 D-1, 禁 backward);
      注入消息归属改由 bind_message_to_task 执行期绑定 + fetch 按 cum.task_id 精确关联。"""
    conn.execute(
        """UPDATE chat_user_message
           SET task_id=?, response=?, reasoning=?, outcome=?,
               chat_model=?, accumulated_usage=?
           WHERE id=?""",
        (task_id, response, reasoning, outcome,
         task_model.model_dump_json() if task_model else None,
         accumulated_usage, user_message_id),
    )


def load_user_message_by_task(conn: Connection, task_id: str) -> Optional[dict]:
    """按 task_id 读 chat_user_message（C1 详情用）
    2026-08-22 小欧 归一报告v1.25 6.3: chat_model JSON 派生 model/provider 键(键名不变)"""
    row = conn.execute(
        "SELECT * FROM chat_user_message WHERE task_id=?", (task_id,),
    ).fetchone()
    if not row:
        return None
    d = dict(row)
    _cm = parse_session_model(d.pop("chat_model", None))
    d["model"] = _cm.model if _cm else None        # 键名保留供消费方渐进迁移 — 小欧 2026-08-22
    d["provider"] = _cm.provider if _cm else None
    return d


def load_user_messages_by_session(conn: Connection, session_id: str) -> list:
    """按 session_id 读 chat_user_message 列表（替代 chat_messages 读取）— 小欧 2026-08-21
    2026-08-22 小欧 归一报告v1.25 6.3: model/provider 键改由 chat_model JSON 列派生(旧列不再读取),
    复用 parse_session_model 唯一解析点(DRY)"""
    rows = conn.execute(
        "SELECT * FROM chat_user_message WHERE session_id=? ORDER BY created_at ASC",
        (session_id,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        _cm = parse_session_model(d.pop("chat_model", None))
        d["model"] = _cm.model if _cm else None       # 键名保留, 值源自新 JSON 列 — 小欧 2026-08-22
        d["provider"] = _cm.provider if _cm else None
        out.append(d)
    return out


def count_session_messages(conn: Connection, session_ids: List[str]) -> Dict[str, int]:
    """消息数唯一口径: COUNT(chat_user_message)+COUNT(chat_tasks), 列表/详情共用 — 小欧 2026-09-30"""
    if not session_ids:
        return {}
    counts: Dict[str, int] = {sid: 0 for sid in session_ids}
    placeholders = ",".join("?" * len(session_ids))
    for table in ("chat_user_message", "chat_tasks"):   # 表名为硬编码常量
        for row in conn.execute(
                f"SELECT session_id, COUNT(*) FROM {table} "
                f"WHERE session_id IN ({placeholders}) GROUP BY session_id", session_ids
        ).fetchall():
            counts[row["session_id"]] += row["COUNT(*)"]
    return counts


def fetch_session_user_message_pairs(conn: Connection, session_id: str,
                           lower_id: Optional[int] = None,
                           upper_id: Optional[int] = None) -> list:
    """ 2026-08-22 铁律: chat_messages 只写严禁读; 本函数从 chat_user_message
    LEFT JOIN chat_tasks 重建"用户+AI"有序消息对(彻底去 chat_messages 读)。
    供 get_session_messages / load_chain_messages_in_id_range / execution_stream 复用(10规范 DRY/复用优先)。
    返回 list[dict]: 每行一条 user 消息及其配对 assistant(ai_message_id 为 None 表示暂无 AI 回答),
    字段: user_id, user_content, ai_reasoning, model, provider, task_id, created_at, ai_message_id,
    pair_task_id(行配对到的 chat_tasks.task_id — 渲染合并同任务判据; 注入行凭 cum.task_id、登记首条凭
      cum.id=ct.user_message_id 归任务, 二者归一故同任务行 pair_task_id 一致; 配合 ORDER BY cum.id ASC,
      同 pair_task_id 分组的首行即登记首条, 供 message_service 合并注入行时排除自身 — 2026-09-28 小欧)
    2026-08-22 小欧 归一报告v1.25 6.3: cum.model/cum.provider 两列 → cum.chat_model JSON 单列,
    返回 dict 的 model/provider 键由 chat_model 派生(键名不变, 旧列不再读取)
    2026-09-20 小欧 E-4修复: 一条 user 消息仅取最新 task 的配对(chat_tasks 按 user_message_id 取 MAX(id) 行),
    杜绝陈旧 _user_msg_id 复用导致的一对多(前端重复气泡 + 旧终态被覆写)
    2026-09-20 小欧 D-1兜底: 会话级模糊兜底(fb)
    2026-09-28 小欧 精确归属(设计文档[76] 6.5): 删会话级 fb 兜底, 改单条精确 JOIN
      注入消息凭 cum.task_id(bind_message_to_task 执行期绑)归任务, 起始消息凭 cum.id=ct.user_message_id 归任务,
      二者归一; MAX(id) 兼容同 task 多行(取最新)。删 COALESCE 后无跨任务错配(原兜底可能把消息配到会话最后任务)。
      注: 存量 task_id=NULL 注入副本已按 5.3 一次性 DELETE 清理, 查询走单一路由。"""
    sql = """SELECT cum.id AS user_id, cum.content AS user_content, cum.response AS ai_content,
                    cum.reasoning AS ai_reasoning,
                    cum.chat_model AS chat_model, cum.task_id AS task_id,
                    cum.created_at AS created_at, cum.msg_kind AS msg_kind,
                    ct.ai_message_id AS ai_message_id, ct.task_id AS pair_task_id
             FROM chat_user_message cum
             LEFT JOIN chat_tasks ct ON ct.id = COALESCE(
                 (SELECT MAX(id) FROM chat_tasks WHERE task_id = cum.task_id),
                 (SELECT MAX(id) FROM chat_tasks WHERE user_message_id = cum.id)
             )
             WHERE cum.session_id = ?"""
    params: list = [session_id]
    if lower_id is not None:
        sql += " AND cum.id >= ?"
        params.append(lower_id)
    if upper_id is not None:
        sql += " AND cum.id < ?"
        params.append(upper_id)
    sql += " ORDER BY cum.id ASC"
    rows = conn.execute(sql, params).fetchall()
    out = []
    for r in rows:
        _cm = parse_session_model(r["chat_model"])
        out.append({
            "user_id": r["user_id"],
            "user_content": r["user_content"],
            "ai_content": r["ai_content"],
            "ai_reasoning": r["ai_reasoning"],
            "model": _cm.model if _cm else None,      # 由 chat_model 派生 — 小欧 2026-08-22
            "provider": _cm.provider if _cm else None,
            "task_id": r["task_id"],
            "created_at": r["created_at"],
            "msg_kind": r["msg_kind"],   # 2026-11-13 商量: 消息种类外露(system_notice 与用户发言区分)
            "ai_message_id": r["ai_message_id"],
            "pair_task_id": r["pair_task_id"],   # 2026-09-28 小欧: 渲染合并同任务判据()
        })
    return out


# ====================================================================
# 任务级回放与统计存储（2026-08-19）
# ====================================================================

def get_task_detail(conn: Connection, task_id: str) -> Optional[dict]:
    """C1: 按 task_id 读 chat_tasks 单行详情
    2026-08-22 小欧 归一报告v1.25 6.3: 与 list_session_tasks 同模式——sessionModel JSON 派生
    model/provider 键(键名不变), 复用 parse_session_model 唯一解析点(DRY)"""
    row = conn.execute(
        "SELECT * FROM chat_tasks WHERE task_id=?", (task_id,),
    ).fetchone()
    if not row:
        return None
    _r = dict(row)
    _r["artifacts"] = parse_json(_r.get("artifacts")) if _r.get("artifacts") else []
    # 2026-11-18 - 小欧 - [46b] 会审整改: ref_ledger_json/tool_paths_json 是内部快照列, 原先随 SELECT *
    #   以裸 JSON 字符串下发(与 /sessions/{id}/tasks 的解析后 ref_ledger/tool_paths 同概念两形状);
    #   现与 list_session_tasks 同款 pop+parse, 只暴露契约字段, 不再漏内部列 — 小欧-2026-11-18
    _r["ref_ledger"] = parse_json(_r.pop("ref_ledger_json", None), label="ref_ledger") or []
    _r["tool_paths"] = parse_json(_r.pop("tool_paths_json", None), label="tool_paths") or []
    # 2026-10-11 小欧 - 事件列表快照回放(令): 与 artifacts 同款解析, 原样透传不加工。
    #   前端收到 final 帧时回填的 processEvents(条目本体{kind,text,time}, 已排除 heartbeat),
    #   历史任务由前端 useTaskInfo 第三参 detail 读回直接渲染, 不重跑派生逻辑。
    #   存量行为空列表, 前端兜底后与改动前一致。 — 小欧-2026-10-11
    _r["process_events"] = parse_json(_r.get("process_events")) if _r.get("process_events") else []
    _sm = parse_session_model(_r.pop("sessionModel", None))
    _r["model"] = _sm.model if _sm else None       # 键名保留供消费方渐进迁移 — 小欧 2026-08-22
    _r["provider"] = _sm.provider if _sm else None
    # 2026-10-10 - 小欧 - 附带首帧(历史任务回显历史上下文用)
    _r["history_context_first"] = get_history_context_first(conn, task_id)
    return _r


def get_history_context_first(conn: Connection, task_id: str) -> Optional[dict]:
    """取首帧 history_context 整帧(历史任务回显用) — 小欧 2026-10-10

    2026-10-10 小欧[20]: inject 首帧定稿后不变, 故只取最早一条, 不扫全表。
    2026-10-10 小欧[20]  首帧整帧原封不动返回(d 本身), 不重塑不补键不置空
      定稿结构由前端按实到字段显示, 后端不做任何形状归一(禁 backward)。
    2026-10-10 小欧: 取最早一条不用 step==0 —— 首帧前移是 10/07 才做的。
    """
    # 2026-10-10 小欧 KISS-DIRECT: 过滤下推 SQL(复用同文件 json_extract 模式, 见 query_*),
    #   原 Python 侧过滤要把长任务全部 step_json 拉进内存逐条解析(长任务单步可达数百 KB)
    # 缺表降级: chat_task_steps 是历史回显的增强项, 不存在时不得拖垮整个详情接口
    #   (原会抛 sqlite3.OperationalError, 实测打挂 test_artifacts_11_6 三个既有用例)。降级返 None。
    try:
        row = conn.execute(
            "SELECT step_json FROM chat_task_steps "
            "WHERE task_id=? AND json_extract(step_json,'$.type')='history_context' "
            "ORDER BY rowid LIMIT 1",
            (task_id,)).fetchone()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    d = parse_json(row["step_json"], label="step_json")
    return d if isinstance(d, dict) else None


def list_session_tasks(conn: Connection, session_id: str) -> Tuple[list, int, Optional[str]]:
    """B1/问题6(10.5): 会话任务列表 + 总数 + 最新任务id（任务数=用户消息数, 一条用户消息=一个任务;
    失败/取消亦计入, 与设计文档 3.5.3 口径一致）。chat_tasks 行数即新统计口径 — 小欧 2026-08-20
    2026-08-22 小欧 归一报告v1.25 6.3: model/provider 两列 → sessionModel JSON 列派生(键名不变)
    2026-08-30 小欧 设计文档v1.103: 排序 DESC→ASC(左列时间线, 新任务在底部) +
    新增 latest_task_id(显式最新锚点, 顶栏/默认选中/结束沿token锚点统一消费, 解耦 8.C- DESC 一手双用)
    2026-09-28 小欧 注入可见性(设计文档[76] 6.5): 按 task_id 折叠同 task 多行(防 D-1 假行致重复条目/
    React key 冲突, 保留 ASC 首行); 每行补 merged_inputs(本任务吸收的追加注入消息, 供前端折叠块显示)
    2026-09-28 19:32:44 小欧  merged_inputs 改会话级 1 次查询+Python 分组(原 N+1 且
    task_id 无索引); 首条排除改用行自带 user_message_id(免子查询)。"""
    total = conn.execute(
        "SELECT COUNT(*) FROM chat_tasks WHERE session_id=?",
        (session_id,),
    ).fetchone()[0]
    rows = conn.execute(
        """SELECT task_id, user_input, response, status, duration, sessionModel,
                  total_steps, llm_call_count, context_link_mode, context_root_task_id, user_message_id,
                  creation_source, created_at, updated_at,
                  final_summary_status, final_summary_error,
                  -- [46b] P2b 小欧 2026-11-17: 带出渲染要素快照两列(任务接口一次携带, 前端零拼凑)
                  ref_ledger_json, tool_paths_json
           FROM chat_tasks WHERE session_id=? ORDER BY id ASC""",
        (session_id,),
    ).fetchall()
    # 会话内注入行一次取回按任务分组 2026-09-28 小欧 (原 N+1)
    _inj_by_task: Dict[str, list] = {}
    # 2026-11-14 商量: SELECT 补 msg_kind 显式列 — 「系统通知」小标数据源(禁 SELECT *)
    for _m in conn.execute(
            """SELECT id, task_id, content, msg_kind FROM chat_user_message
               WHERE session_id=? AND task_id IS NOT NULL ORDER BY id ASC""",
            (session_id,)).fetchall():
        _inj_by_task.setdefault(_m["task_id"], []).append(_m)
    out = []
    _seen_task_ids = set()
    for r in rows:
        d = dict(r)
        # 2026-09-28 小欧: 同 task 多行折叠(防御假行), 保留首行
        if d["task_id"] in _seen_task_ids:
            continue
        _seen_task_ids.add(d["task_id"])
        _sm = parse_session_model(d.pop("sessionModel", None))
        d["model"] = _sm.model if _sm else None       # 键名保留供消费方渐进迁移 — 小欧 2026-08-22
        d["provider"] = _sm.provider if _sm else None
        _reg_uid = d.pop("user_message_id", None)     # 首条 uid 仅用于排除, 不进返回契约 — 小欧 2026-09-28
        # 2026-11-14 商量: merged_inputs 由 string[] 升级为 {content,msg_kind}[]
        #   — 同槽异标; 禁 backward 双读, 消费方同步升级; cum.task_id 单一路由不变
        d["merged_inputs"] = [
            {"content": _m["content"], "msg_kind": _m["msg_kind"]}
            for _m in _inj_by_task.get(d["task_id"], [])
            if _m["id"] != _reg_uid
        ]
        # [46b] P2b 小欧 2026-11-17: 快照列解析为契约字段(与 artifacts 同款解析模式;
        #   解析失败降级空数组, 不阻断列表)
        d["ref_ledger"] = parse_json(d.pop("ref_ledger_json"), label="ref_ledger") or []
        d["tool_paths"] = parse_json(d.pop("tool_paths_json"), label="tool_paths") or []
        out.append(d)
    latest_task_id = out[-1]["task_id"] if out else None   # ASC 后最末行为最新任务, 显式锚点 — 小欧 2026-08-30
    return out, total, latest_task_id


# 2026-11-03 小欧 - 非终态行的僵尸年龄上限: reconcile_orphaned_tasks 只在启动期收尾, 进程内漏走
#   finally 的行会永久停在默认 'executing'(db_initializer), 角标虚高; 超过即按残行排除。
RUNNING_TASK_MAX_AGE_HOURS = 24


def _user_input_preview(value: Optional[str]) -> str:
    """在跑行目标对象预览: 首个非空行去空白后截前80字, 超长加省略号; 空输入返空串。 — 小欧-2026-12-13"""
    for line in (value or "").splitlines():
        text = line.strip()
        if text:
            return text[:80] + "…" if len(text) > 80 else text
    return ""


def _running_task_row(row: Any) -> Dict[str, Any]:
    """chat_tasks 在跑行收口: user_input 只在服务端转预览, 轻量行永不下发正文。 — 小欧-2026-12-13"""
    d = dict(row)
    d["user_input_preview"] = _user_input_preview(d.pop("user_input", None))
    return d


def list_running_tasks(conn: Connection) -> List[Dict[str, Any]]:
    """跨会话在跑任务(历史页角标/顶栏浮层的权威来源): 非终态且非 idle, 只读无副作用。 — 小欧-2026-11-03
    2026-11-03 小欧 - 补僵尸兜底: start_time 早于 RUNNING_TASK_MAX_AGE_HOURS 不算在跑(NULL 视为刚建立, 按在跑)。
    2026-12-13 小欧 - 带 user_input 在服务端截断为 user_input_preview(目标对象标识), 不下发全文。"""
    cutoff = (
        datetime.now() - timedelta(hours=RUNNING_TASK_MAX_AGE_HOURS)
    ).isoformat()
    # 2026-11-03 小欧 - 排除集取自 constants.CHAT_TASK_NON_RUNNING_STATUSES(单一真源):
    #   原为内联字面量, 与 INSERT/reconcile 各写一份, 加状态值必漏改其一。
    _excluded = sorted(CHAT_TASK_NON_RUNNING_STATUSES)
    _ph = ",".join("?" * len(_excluded))
    rows = conn.execute(
        f"""SELECT task_id, session_id, status, created_at, updated_at, user_input
            FROM chat_tasks
            WHERE status NOT IN ({_ph})
              AND (start_time IS NULL OR start_time > ?)
            ORDER BY created_at DESC""",
        (*_excluded, cutoff),
    ).fetchall()
    return [_running_task_row(r) for r in rows]


def _iso_to_epoch_ms(raw: Any) -> Optional[int]:
    """本地 ISO(含/不含微秒、含/不含时区) -> epoch ms; 失败返回 None。"""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.astimezone()
        return int(dt.timestamp() * 1000)
    except Exception:
        return None


def list_recent_ended_tasks(
    conn: Connection,
    since: Optional[str],
    limit: int,
    since_ms: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """跨会话最近终态任务(顶栏完成角标断线/整页关闭对账真源): 只读、排除软删会话。

    finished_at=COALESCE(end_time, updated_at) 本地 ISO; since/since_ms 非空时取该时刻之后(含边界)。
    2026-12-22 小欧 - 新增: 供前端差量对账补记离开期间结束的会话。
    2026-12-22 小欧 - M3可靠性: 增加 finished_at_ms 数值真源与 since_ms 过滤, 避免 ISO 字符串格式/秒截断边界误判。
    """
    terminal = sorted(CHAT_TASK_TERMINAL_STATUSES)
    placeholders = ",".join("?" * len(terminal))
    time_expr = "COALESCE(t.end_time, t.updated_at)"
    sql = (
        "SELECT t.task_id, t.session_id, t.status AS state, "
        f"{time_expr} AS finished_at "
        "FROM chat_tasks t JOIN chat_sessions s ON s.id = t.session_id "
        f"WHERE s.is_deleted = FALSE AND t.status IN ({placeholders}) "
        f"AND {time_expr} IS NOT NULL"
    )
    params: List[Any] = list(terminal)
    since_iso = since
    if since_ms is not None and not since_iso:
        # 粗粒度 SQL 预过滤(秒级) + 下方 ms 精过滤, 避免同秒/微秒边界漏判
        since_iso = datetime.fromtimestamp(since_ms / 1000).isoformat(timespec="seconds")
    if since_iso:
        sql += f" AND {time_expr} >= ?"
        params.append(since_iso)
    sql += f" ORDER BY {time_expr} DESC, t.id DESC LIMIT ?"
    params.append(limit)
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    out: List[Dict[str, Any]] = []
    for r in rows:
        ms = _iso_to_epoch_ms(r.get("finished_at"))
        r["finished_at_ms"] = ms
        if since_ms is not None and ms is not None and ms < since_ms:
            continue
        out.append(r)
    return out


# 2026-11-13 小欧 - 任务产出物清单读口: list_session_task_artifacts 读 chat_tasks.artifacts 真源,
#   附 rel_path(项目根相对路径, 根内有值)/exists(文件是否还在) 供前端渲染与加入本轮判定 — 小欧-2026-11-13
# 2026-11-21 小欧 - 按五字段契约重写: form(file/dir/url) 决定 exists 与 rel_path 口径,
#   条目规范化/去重键统一走 app/utils/artifacts; 修 URL 与解压目录被当本地文件判"已不存在"。 — 小欧-2026-11-21
def list_session_task_artifacts(conn: Connection, session_id: str) -> List[Dict[str, Any]]:
    """会话内全部任务的产出物清单（chat_tasks.artifacts 真源，跨任务倒序）。

    「AI 产出的」唯一真源：产出物是**任务产物**，不是附件台账行 —— 工作区内产物走引用
    模式从不落 attachments 表，用 attachments 判据取该清单恒为空。
    倒序口径：任务时间新→旧（同任务内保持声明顺序）；同一资源被多任务反复产出只列一次（保留最新任务）。
    rel_path：仅本地文件(file)且位于项目根内才有值，可直接作文件引用上行；
    目录(dir)与远程 URL(url)的 rel_path 恒为 None —— 前者走目录跳转，后者走外链。
    exists：url 恒可达（不做网络探测）；dir 用 isdir；file 用 isfile。
    """
    rows = conn.execute(
        "SELECT task_id, artifacts, created_at FROM chat_tasks "
        "WHERE session_id = ? ORDER BY id DESC",
        (session_id,),
    ).fetchall()
    out: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for r in rows:
        items = parse_json(r["artifacts"], label="artifacts") if r["artifacts"] else []
        if not isinstance(items, list):
            continue
        for it in items:
            # 契约唯一实现: 老条目(四字段)按地址推断 form/type, 新条目原样信任 — 小欧 2026-11-21
            item = normalize_artifact(it)
            if item is None:
                continue
            # 同一资源被多任务反复产出(write→edit)只列一次, 保留最新任务(倒序首个)
            _key = artifact_dedup_key(item)
            if _key in seen:
                continue
            seen.add(_key)
            # 只有本地文件可作文件引用上行; 目录与远程 URL 无 rel_path, 各自走目录跳转/外链
            rel: Optional[str] = browse.root_relative(item["path"]) if item["form"] == "file" else None
            out.append({
                "task_id": r["task_id"],
                "task_created_at": r["created_at"],
                "name": item["name"],
                "path": item["path"],
                "form": item["form"],
                "rel_path": rel,
                "type": item["type"],
                "tool_name": item["tool_name"],
                # 形态化存在性: url 恒可达, dir 用 isdir, file 用 isfile
                "exists": artifact_exists(item),
            })
    return out


def get_task_status(conn: Connection, task_id: str) -> Optional[Dict[str, Any]]:
    """单任务状态轻量读口(退订后的后台复核专用): task_id 为 UNIQUE, 单行读, 不拉整会话正文。 — 小欧-2026-11-03
    不存在返回 None(调用方据此落 idle, 不当异常)。
    2026-12-13 小欧 - 同口径补 user_input_preview(服务端截断), 只下发预览不下发正文。"""
    row = conn.execute(
        """SELECT task_id, session_id, status, created_at, updated_at, user_input
           FROM chat_tasks WHERE task_id=?""",
        (task_id,),
    ).fetchone()
    return _running_task_row(row) if row is not None else None


def get_task_tool_stats(conn: Connection, task_id: str) -> list:
    """C1: 从 chat_task_steps 统计该任务的工具调用次数
    2026-10-01 小欧 解 [1] E7: 原用 json_extract(step_json,'$.tools[0].tool') 只取首个工具,
      一步内并行多工具调用时其余工具既不进分组也不进计数, 统计偏低。
      改用 json_each 逐元素展开, 一步 N 个工具计 N 次(与 getTaskToolStats 语义"工具调用次数"一致)。
      json_each 遇非数组/非对象返回一行 NULL, 故 WHERE 内再判 json_type='array'。"""
    rows = conn.execute(
        """SELECT
             json_extract(value, '$.tool') as tool_name,
             COUNT(*) as call_count
           FROM chat_task_steps, json_each(chat_task_steps.step_json, '$.tools')
           WHERE task_id=? AND json_extract(step_json, '$.type')='action'
             AND json_type(step_json, '$.tools')='array'
             AND json_extract(value, '$.tool') IS NOT NULL
           GROUP BY tool_name""",
        (task_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def load_step_rows(conn: Connection, task_id: str, since_index: int = -1) -> list:
    """按 task_id 增量读步骤行(step_index 升序, 严格大于 since_index): 返回[(step_index, step_dict)] — 小欧-2026-12-21。

    供三级弹窗增量拉取(缺省 -1=全量含首行, 运行期按已加载最大 step_index 续拉尾部);
    thought 收口与 load_steps_by_task 同源(解 E11)。
    """
    rows = conn.execute(
        "SELECT step_index, step_json FROM chat_task_steps "
        "WHERE task_id=? AND step_index>? ORDER BY step_index ASC",
        (task_id, int(since_index)),
    ).fetchall()
    stripped = _strip_thought_content(
        [parse_json(r["step_json"], label="step_json") for r in rows])
    return [(int(r["step_index"]), d) for r, d in zip(rows, stripped)]


def load_steps_by_task(conn: Connection, task_id: str) -> list:
    """C2: 按 task_id 读全部步骤（升序）"""
    return [d for _idx, d in load_step_rows(conn, task_id)]


def save_process_events(conn: Connection, task_id: str, events: list) -> None:
    """事件列表快照落库(令「final 的时候回填事件列表」) 小欧 2026-10-11

    写入端点 POST /chat/execution/task/{task_id}/process-events 的唯一实现
    (调用方在 app/api/v1/chat/task_execution.py, 与本文件 get_task_detail 同域)。
    与 append_execution_step 同族写法, 但**仅 UPDATE 不 INSERT**: 本列是 chat_tasks
    既有任务行上的补充快照, 任务行必已存在(final 帧到达即任务已落库), 故不新建行。

    幂等: 同 task_id 重复回填覆盖为最新快照(前端 ref 保证只发一次, 此处为双保险)。

    **不校验 kind 合法性**(定案「送什么存什么」): 本层零事件类型知识,
    也不维护任何类型清单, 后端新增/删除事件类型与本函数无关。
    不做条数限制(令「不能限制」), 原样存调用方送来的列表。

    不碰 chat_task_steps: 那是业务步存储, 与本列(过程事件快照)是两条独立存储, 互不覆盖。
    """
    conn.execute(
        "UPDATE chat_tasks SET process_events=? WHERE task_id=?",
        (safe_json_dumps(events), task_id),
    )
