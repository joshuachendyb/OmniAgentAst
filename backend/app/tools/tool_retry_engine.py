
# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
# 编辑历史:
# 2026-05-27 - 小沈 - 创建文件
# 2026-06-08 - 小沈 - 参数校验与实例化: 参数非法改报错, 删全局单例改Agent实例变量, 合并tool_executor重复查找
# 2026-06-30 - 小欧 - 明确分层归属(工具的外部重试 → 工具层)，常量全部引自 tool_constants
# 2026-07-15 - 小沈 - 外层超时恒>内层timeout+缓冲, 防状态工具进程孤儿化
# 2026-07-17 - 小沈 - max_retries=0日志显示超时值; [Retry][L2]→[Retry][L3]重命名
# 2026-07-18 - 小欧 - 修复: _validate_params增加参数类型校验
# 2026-07-21 - 小欧 - 参数验证提示改进
# 2026-07-23 - 小欧 - 修复: _validate_params扩展number/object类型+值范围clamp
# 2026-07-23 - 小欧 - 修复: 智能类型容错(string参数传dict/list自动修复)
# 2026-07-26 - 小沈 - 欧阳报告: 非必填None值自动丢弃
# 2026-07-26 - 小沈 - 修复: None丢弃日志增强
# 2026-07-29 - 小沈 - 超时hint注入: 导入TOOL_TIMEOUT_HINTS,try_once/_execute_with_retry的TIMEOUT路径查表传hint给LLM
# 2026-07-30 - 小沈 - 保险丝常量重构: INSURANCE_CEILING=600(天花板), INSURANCE_BUFFER=30(缓冲), PROGRESSIVE_MAX=CEILING//2(无inner渐进上限); 两路径逻辑统一为: 有inner=max(inner,CEILING)+BUFFER, 无inner=min(base_timeout*(attempt+1),PROGRESSIVE_MAX)
# 2026-07-30 - 小沈 - 备用工具命名统一: design注释+error hint中"搜索"→"搜索备用工具的类型(可选:文档/数据分析/数据库/网络/系统/桌面/时间定时)"; docstring渐进超时标注(无inner路径)并补(有inner路径)保险丝公式
# 2026-08-04 - 小欧 - DRY收敛: 手写json.dumps → 复用公共safe_json_dumps(复用先查库), 类型容错行为不变(ensure_ascii=False) — 北京老陈驱动
# 2026-08-05 - 小欧 - 修复: _validate_params 值范围clamp 补 number 类型
#   【病根】原仅钳 integer, 漏 number(float字段如 timer_schema.delay ge=1/le=86400), 超范围float仍抛Pydantic ValidationError, 与编辑历史"扩展number"不符
# 2026-08-05 - 小欧 - 修正: 保险丝三路取值统一(北京老陈 2026-08-05 原则第3条)
#   【病根】LLM未传timeout时, 有timeout参数的工具掉入"无inner"分支用 TOOL_TIMEOUTS default=60,
#   而工具内部真实超时是schema默认值(如compress=300), 保险丝60<内部300 → 抢先截杀,
#   compress内部的timed_out进度/hint永远回不来, 击穿7-30"保险丝恒晚于内部超时"修复
#   【解决】新增 _get_schema_timeout_default(读schema timeout默认值) + _compute_fuse(三路统一):
#     有inner分支: LLM传timeout用之(取max超600随它去); LLM未传直接用 schema默认值(tool值优先)
#   try_once 与 _execute_with_retry 两处重复保险丝逻辑收敛至 _compute_fuse (DRY)
#   【影响】compress: LLM未传时 60→630 修复; httpget/download/fetchpage/ping_port 同型一致性纠正,
#     内部超时即schema默认(30/60/30/5), 保险丝恒覆盖不截杀; 无timeout参数工具(listdir/delete等)不变
# 2026-08-05 - 小欧 - 修正(老陈审核): 原则3 inner 由 max(schema默认,base) 改为直接用 schema默认值
#   【理由】tool 的 timeout 值要优先; 与 base 取 min/max 都会在 schema默认>base 时丢失 tool 真实值
#   (如 schema默认=1800,base=60, 取min得60→保险丝630反小于内部1800截杀); 直接用 schema默认最贴近 tool 值优先
# 2026-08-05 - 小欧 - 注释与文档对齐: 设计注释块"有inner参数工具"补上 shell(漏网), 与设计文档 13.4.2"6个工具"一致
# 2026-08-05 - 小欧 - 注释按4条原则重构(老陈审阅): 明确本保险丝是toolretry引擎外部超时(非工具自身超时);
#   注释统一拆分为 inner取值来源(原则2 LLM值/原则3 schema默认) 与 保险丝公式(原则4 max(inner,CEILING)+BUFFER);
#   "直接用LLM值+取max"旧表述有歧义, 实为 inner取LLM值后保险丝再max托底, 消除"未超CEILING是否托底"误解
# 2026-08-06 10:05:21 - 小欧 - 注释补齐"两条超时线"(老陈梳理): ①传给tool的超时(tool内部用,LLM给→直接用值/未给→schema默认值)
#   与②保险丝超时(wait_for掐整个调用)是独立两值; 注明①随params原样传tool(**params), ②由_compute_fuse算传wait_for
# 2026-08-07 - 小欧 - import同步: param_alias_mapper.py→tools_alias_mapper.py 重命名(名实相符), normalize_params引用处同步更新
# 2026-08-09 - 小欧 - task007: _validate_params 非法参数分支补智能hint(日志实证"hint":""全库参数验证失败1285次)
#   病根: 非法参数分支调用_build_retry_error未传hint(默认""), LLM只能看到干列表"合法参数: k:type"反复试错
#   方案: 新增_INVALID_PARAM_HINTS混淆表(仅日志实证grep.type→glob/find、find.top_n→offset, YAGNI) + 通用兜底
#   直线设计: dict直查+兜底, 不改detail/返回结构/缺失参数路径, 增强不退化(验证PASS=10/10)
# 2026-08-11 - 小欧 - task006方案4落地: _validate_params反向类型容错(期望array/object收到JSON字符串时解析,
#   如write_docx的table_data LLM常传JSON字符串, 原报"期望类型为array,实际类型为str"; 解析失败保留原str走类型校验报错,
#   与现有"对象→字符串"容错形成双向闭环, 不静默删除非法字段)
# 2026-08-12 - 小欧 - 三堂会审修正: 反向容错由parse_json手写分支改为复用公共coerce_json(DRY铁规,
#   与write_xlsx/analyze_data/filter_data共用同一参数归一化层; 非法JSON原样返回不误改, 二维List[List]不误伤, 行为等价更优)
# 2026-08-12 - 小欧 - 三堂会审修复: 值范围clamp兼容Pydantic v2 anyOf嵌套(日志实证2026-08-11 read limit=1200漏过引擎层)
#   【病根】Pydantic v2对Optional[int]生成{"anyOf":[{...min/max},{"type":"null"}], "type":"integer"},
#      maximum/minimum在anyOf[0]子结构, 顶层spec.get("minimum"/"maximum")取None→clamp全程失效,
#      越界值(limit=1200等)直抵工具运行时靠read_text_file.py:166兜底报错
#   【影响面】全部Optional数字+ge/le字段: read(offset/limit/tail)、analyze_data(top_n/limit)、
#      read_docx/read_pdf(limit)、network port(1-65535)、timer year(1900-2100), 一并修复
#   【解决】新增_extract_numeric_bounds(spec)范围提取helper(顶层优先, 无则取anyOf[0]),
#      clamp逻辑与既有钳制语义完全一致(v<min→min, v>max→max), 仅提取路径修正, 增强无退化
# 2026-08-13 - 小欧 - 三堂会审修复: _extract_numeric_bounds 的 anyOf 分支改全量扫描
#   anyOf[0] 若含 min/max 则取, 否则取首个含 min/max 的成员,
#   消除"anyOf[0] 恰为 null 分支则取不到边界"的顺序依赖;
#   clamp 门控废除顶层 type 判定(数组形式如 ["integer","null"] 时 if _t=="integer" 整段跳过,
#   clamp 全程失效), 改为"能取到数值边界即钳制", 并补 isinstance(v,(int,float)) 防类型不可比较异常
# 2026-08-18 - 小健 - 三堂会审 修复(同源): params.llm_data.status 可能为 str, 防御 isinstance, 防 AttributeError
# 2026-08-23 - 小欧 - 落盘文件A/B 实施(文档落码, 闭环 北京老陈 裁定②):
#   try_once/_execute_with_retry 加 on_attempt_recorded 回调——每次实际执行(成功/失败)各回调一次,
#   供文件A 排查副本 format 前直落盘(前端不可见铁律不变); execute_tool_with_retry 签名接收+:371 透传最后一跳(#21);
#   实施修正: 失败回调置于 _should_retry 判定之前——中间可重试失败尝试也必须成块(「每次尝试各写一块」),
#   设计 diff 原只记末次失败与需求不符, 按需求权威执行
# 2026-09-20 - 小欧 - E-3修复(结构化工具错误识别): 新增 StructuredToolError(携带 category 的标记异常) +
#   _struct_error_category 提取; 错 dict 无 error_type 时回退读 other_data.category(字符串/枚举值均可);
#   _should_retry 双通道判定: 分类器类别(category.value)或异常类型名命中 retryable 列表即重试,
#   非字符串 error_type 不再被误拒。compliance: SRP/DIRECT
# 2026-09-20 - 小欧 - E-3直线化(北京老陈 10大规范三堂会审, 修订上一条): 判定恢复唯一通道 category.value 匹配
#   (TOOL_RETRY_CONFIG 的 retryable 全为 value, 类型名通道对真实配置是死通道→YAGNI); error dict 统一承载
#   StructuredToolError(自带 category, 分类器 getattr 通道直判), 删 raise TimeoutError 绕回分支(KISS-DIRECT/DRY,
#   分类器对 TimeoutError→TIMEOUT 映射本已存在, 重造无增量)。行为不变: error dict 可重试类别重试、耗尽返回失败。
# 2026-10-09 - 小欧 - 保险丝公式重写(北京老陈裁定 BUFFER=15+timeout不重试): max(inner,CEILING=600)+30 恒630与max_retries脱钩, 退化为固定定时器丧失兜底意义(YAGNI), 且inner调大时兜底预算被正常执行吃掉; 改 inner×(max_retries+1)+BUFFER="整条重试链总闸", 恒>内层最坏总耗时不变式保持。实测bash75/compress315/httpget105/download195(原均630); 删INSURANCE_CEILING, 保留_get_schema_timeout_default(算inner的必要输入)。
# 2026-10-09 - 小欧 - 修复bool timeout潜在缺陷(本次重写暴露非引入): isinstance(True,int)为真使timeout=True被当inner=1, 旧公式被CEILING=600掩盖, 新公式下暴露为compress保险丝16(应315)反小于内层超时会抢先截杀; 新增_is_positive_number显式排除bool, 走schema默认兜底, 正常int/float行为零变化。compliance: YAGNI/DRY/KISS-DIRECT
# 2026-11-03 小欧 - [参数验证] 非法字段 WARNING→DEBUG(LLM 编参数属调用方错误) — 小欧-2026-11-03
# 2026-11-04 小欧 - shell 卡死根治(执行器层): 删私有 _ShellWorkerPool 改 app.proc.workers.WorkerPool(同一实现,
#   构造期建满 N 线程, 运行期 submit 只入队); 容量 _SHELL_EXECUTOR_MAX 按 tuning 配置在池构造处计算(不塞进
#   tool_constants 纯常量表); 排队与执行共用单一 deadline(原各等 timeout, 最坏 2×timeout 撑破保险丝) — 小欧-2026-11-04
# 2026-11-14 小欧 - 同步工具有界执行器泛化(8100 grep 假死事故根治): 非shell同步工具原走 asyncio.to_thread
#   → 事件循环默认 executor, wait_for 超时后卡死线程永久占位(8100事故: grep 单行灾难回溯 20+分钟,
#   默认 worker 被占死, HTTP 全部无响应)。修法: _execute_in_shell_executor 泛化为
#   _execute_in_bounded_executor(executor/slots 参数化), 新增 _TOOL_EXECUTOR(16,tool-exec)/
#   _TOOL_SLOTS, 全部同步工具统一走有界执行器; "同步工具返回协程"语义保留(结果后置 await 同预算)。

# 2026-11-15 小欧 - 参数提示补齐: 新增 _MISSING_PARAM_HINTS(edit/write/read/grep/find/copy 缺失参数的可行动
#   指引), 缺失分支按 tool+参数 查表拼接取代统一套话; _INVALID_PARAM_HINTS 补 copy.pattern 误用纠正。
# 2026-11-15 小欧 - L1-1 槽位对账: _SHELL_SLOTS/_TOOL_SLOTS 由 BoundedSemaphore 换 WorkerSlots,
#   超时未归还的 worker 记永久损耗(available=size-in_use-lost), 迟到回调经 SlotLease 幂等释放;
#   BoundedSemaphore 在不可中断原生调用卡死时永久占用且无法区分持有者, 导致容量与实际可用线程静默错位。
#   顺带删除因换实现而失效的 threading 死导入。
# 2026-11-18 商量 - _compute_fuse 增 question 特判: 无 timeout 参数的阻塞问答若按常规无inner路径=60s,
#   会早于 security.hitl.timeout(默认120s)截杀; 改取 HITL 超时 + INSURANCE_BUFFER, 与工具内等待同源。
# 2026-11-27 小欧 - 参数校验提示补齐: 类型错误分支补可行动 hint(原分支空 hint, LLM 不知如何转换);
#   取消静默数值 clamp(原越界值被改写且无反馈, LLM 基于错误前提推理), 改为越界点名报错+可执行改法。
# 2026-11-27 小欧 - 越界 hint 去工具特判: 原对 limit 硬编码"offset+limit 分段读取"把 read 的分页语义泄漏进通用引擎,
#   且对 analyze_data 等同名参数给出错误建议; 工具特定出路由各工具 schema description 承载, 引擎只给通用改法。
# 2026-11-27 小欧 - 越界处理最终归位: 引擎层彻底移除数值范围 clamp/报错及配套 helper,
#   越界容错下沉各工具自行 clamp+warning; 上两条中间方案被本条覆盖, 引擎只保留非法字段/必需参数/类型校验。
# 2026-12-03 01:05 小欧 - 自管超时工具(subagent/question)父层保险丝作废: _compute_fuse 返回 None, _execute_tool_once 不套 wait_for;
#   超时完全由工具自己控制(subagent 墙钟 / question 等待窗), 原 question 取 HITL_TIMEOUT+缓冲 的特判收口至此
# 2026-12-03 07:03 小欧 - 收尾: 自管超时拒绝同步函数(线程不可取消, 做不到自管超时), fail-fast 取代 asyncio.to_thread
#   (避免绕开有界执行器 8100 僵死事故); 顶部设计块补第三类工具说明
# 2026-12-03 08:10 小欧 - 文档/代码一致性整改: docstring 两处过期保险丝公式 max(inner,CEILING)+BUFFER 更新为现行
#   inner×(max_retries+1)+BUFFER; _validate_params 类型校验支持数组型 type(如 ["integer","null"])并显式排除 bool 冒充 integer/number。
# 2026-12-11 小欧 - 工具未找到分语义: 别名归一后全局存在但当前代理不可用(如子代理禁 bash、模型幻觉 shell)回显"已被禁用+可用工具清单", 与全局不存在分开(防同名重试空转) — 小欧-2026-12-11
# 2026-12-12 小欧 - _build_retry_error 的 status.message 恢复纯三态词"失败": 原拼真因全文属detail职责, 与summary/detail三份同文叠字; 真因仍在detail全量+summary前200字, 信息零丢失
# 2026-12-12 小欧 - _build_retry_error/工具未找到/被禁用三处体外合成改走build_synthetic_llm_data统一出口(message纯"失败", 原两处message尾部要点已在detail/summary承载, 字段内容不变)
# 2026-12-12 小欧 - 工具未找到/被禁用两处message经msg_suffix特殊追加固定短语(失败：工具未找到/失败：工具被禁用), 要点在message、真因细节仍在detail
# 2026-12-12 小欧 - _build_retry_error的msg_suffix按message错误头自动提取短句(冒号前≤20字, 如参数验证失败/缺少必需参数), 无合格错误头时纯三态词

"""
统一工具重试引擎 — 工具的外部重试机制

物理位置: Agent编排层(被 UniversalAgent.run_react_cycle 调用)
 归属分层: 【工具层】— 虽在编排层目录，但本质是工具的外部重试机制，引用工具层常量

【分层规范 - 小健 2026-05-27】
本文件是工具的【外部重试】，使用 tool_result_utils.py 的 create_xxx 函数
禁止使用 _response.py 的 build_xxx 函数(那是工具层内部响应用的)

负责统一处理工具执行的重试逻辑,消除双重实现
Author: 小沈 - 2026-05-27
2026-11-15 小欧 - 同步工具有界执行器泛化: 非 shell 同步工具原走 asyncio.to_thread, 卡死线程永久占位
  (grep 单行灾难回溯 20+分钟致 HTTP 全无响应); 改走独立有界执行器(16 槽位), 不侵蚀默认 executor
"""

# 2026-12-12 小欧 - status.message 纯三态词"失败"(真因全文在detail, 前200字在summary); 工具未找到/被禁用及重试错误经msg_suffix追加短句, 不拼真因全文
import asyncio
import inspect
from typing import Any, Callable, Dict, Optional

from app.logger import logger
from app.proc.workers import (  # 2026-11-15 小欧: 槽位与损耗线程对账(常驻线程池统一实现)
    WorkerPool,
    WorkerSlots,
)
from app.tools.registry import tool_registry
from app.tools.tool_constants import (
    ERR_INVALID_PARAMS,
    ERR_MISSING_PARAM,
    ERR_TOOL_NOT_FOUND,
    ERR_UNKNOWN,
    SELF_TIMED_TOOLS,
    TOOL_RETRY_BACKOFF,
    TOOL_RETRY_CONFIG,
    TOOL_TIMEOUT_HINTS,
    TOOL_TIMEOUTS,
)
from app.tools.tool_error_classifier import ToolErrorCategory, ToolErrorClassifier
from app.tools.tool_response import build_error, build_synthetic_llm_data  # 2026-12-12 小欧 - 体外合成llm_data统一出口
from app.tools.tools_alias_mapper import TOOL_NAME_ALIASES, normalize_params
from app.utils.json_utils import (  # coerce_json: 反向类型容错复用(DRY, 与write_xlsx/analyze_data共用) — 小欧 2026-08-12
    coerce_json,
    safe_json_dumps,
)

# ============================================================
# 保险丝超时策略 — 设计逻辑（北京老陈 2026-07-30）
#
# 说明：本保险丝是【toolretry 引擎的外部超时】(asyncio.wait_for 掐整个工具调用)，
#       不是工具自身的内部超时。保险丝必须恒 ≥ 工具内部超时，否则保险丝抢先截杀，
#       工具内部的 timed_out hint/metrics 来不及返回。
#
# 工具分两类，两类不同策略：
#
# 【有 inner timeout 参数的工具】（compress/bash/httpget/download/fetchpage/ping_port/searchweb 7个）
#   保险丝 = inner × (max_retries + 1) + INSURANCE_BUFFER
#   inner = 工具的超时参数值，其取值按北京老陈 4 条原则：
#     [原则2] LLM 显式传 timeout    → inner = LLM 给的值
#     [原则3] LLM 未传 timeout      → inner = schema 默认值（tool 的 timeout 值优先；
#              工具有 timeout 参数时其内部真实超时即 schema 默认值，如 compress=300，
#              不能掉入 TOOL_TIMEOUTS default=60 被截杀）
#   乘法项 (max_retries+1) = 重试链总预算：一次执行耗 inner，最多再试 max_retries 次。
#   BUFFER=15：内层超时到点后的退场窗口，必须 ≥ 内层最长的清理尾巴
#              （bash 超时后 _await_cleanup_guard join 上限 _CLEANUP_GUARD_TIMEOUT=10s，
#                保险丝 15 > 10 ⇒ 恒晚于清理链返回，绝不截断补清理）
#
# 【无 inner timeout 参数的工具】（listdir/find/grep/delete 等）
#   [原则1] inner 必然没有 → 用 TOOL_TIMEOUTS 表里参数 或 default，渐进递增：
#   保险丝 = min(base_timeout * (attempt+1), PROGRESSIVE_MAX)
#   原因：工具没有内部超时概念，首次短快失败立即报错，后续逐步放宽，上限 PROGRESSIVE_MAX。
#
# 【两条超时】梳理（北京老陈 2026-08-06 10:05:21）—— 本引擎存在两条独立的超时线：
#   ① 传给 tool 的超时（tool 内部执行用）→ 随 params 原样传给 tool(**params)
#      有 timeout 参数工具：LLM 显式传 → 直接用 LLM 给的值(经 _validate_params clamp ge/le)；
#                            LLM 未传   → tool 用自己函数(schema)的默认值
#      无 timeout 参数工具    ：tool 无内部超时概念，靠外部 wait_for 截断
#   ② 保险丝超时（asyncio.wait_for 掐整个 tool 调用）→ 由 _compute_fuse 计算，见上文两处
#   ★ 两值是独立的：例：LLM 传 timeout=60，tool 内部实际收 60，
#     保险丝 = 60×(0+1)+15 = 75（恒大于内层最坏总耗时，正常执行永不被误杀）。
#
# 【第三类：自管超时工具】(subagent/question, 名单 SELF_TIMED_TOOLS) — 小欧 2026-12-03
#   父层保险丝【作废】：_compute_fuse 返回 None, _execute_tool_once 不套 wait_for,
#   超时完全由工具自己控制(subagent 墙钟 agent.subagent_timeout_s / question 等待窗 security.hitl.timeout)。
#   只允许 async 工具：同步函数所在线程无法被取消, 做不到自管超时, 且 asyncio.to_thread 会绕开有界执行器,
#   故运行时 fail-fast 拒绝(见 _execute_tool_once)。
# ============================================================
INSURANCE_BUFFER = 15
PROGRESSIVE_MAX = 300

# ============================================================
# shell 专用有界执行器 — 2026-11-04 小欧 根治(shell 卡死全局放大)
#
# 【病根】shell() 是同步函数, 原经 asyncio.to_thread 落到事件循环的【默认】executor。
#   ① asyncio.wait_for 无法取消线程 → 每次超时永久占死一个默认 worker;
#   ② 更致命: ThreadPoolExecutor.submit 在"需要新建 worker"时, 会在【调用线程】里执行
#      Thread.start()(concurrent/futures/thread.py _adjust_thread_count), 而 shell 正是
#      从事件循环线程提交的 → 线程创建一旦停顿(2026-11-04 事故: 新线程 CPU=0、
#      _started 从未置位), 事件循环当场僵死, 连 getaddrinfo 的 run_in_executor 也陪葬。
# 【方案】
#   ① 隔离: shell 走专用执行器, 默认 executor 只留给 DNS/文件等短任务;
#   ② 预热: worker 在导入期一次性建满, 运行期 submit 只入队 —— "在 loop 线程里创建线程"
#      这个动作在运行期彻底不存在; 建不起来=启动即失败, 早暴露;
#   ③ 有界: 提交前占位, 占不到就明确失败。卡死的 worker 不会被无界任务继续堆叠,
#      也不会把后续正常请求无限期拖住。这是单次请求级退避, 不是跨请求熔断 ——
#      偶发故障不应污染后续正常请求(熔断器方案已否决: 一次偶发即长期禁用 shell, 得不偿失)。
# ============================================================
_SHELL_TOOL_NAMES = frozenset({"bash", "shell", "execute_shell_command", "execute_command"})
# 执行器容量: 2026-11-06 小欧 - 去池化后 shell 每命令独立子进程, 执行器线程数固定 32(不再从已删的 shell_pool_max_per_type 派生)
_SHELL_EXECUTOR_MAX = 32
_SHELL_EXECUTOR = WorkerPool(_SHELL_EXECUTOR_MAX, "shell-exec")
_SHELL_SLOTS = WorkerSlots(_SHELL_EXECUTOR_MAX)   # 执行器线程级并发闸门(与 execute_shell_command 的进程级 _SHELL_PROC_SEM 分层)

# 非shell同步工具有界执行器 — 2026-11-14 小欧 (8100 grep 假死事故根治)
# 病根: 非shell同步工具仍走 asyncio.to_thread → 事件循环默认 executor, wait_for 超时后
#   卡死线程永久占位(8100事故: grep 单行灾难回溯 20+分钟, 默认 worker 被占死)。
# 方案: 与 shell 同构 — 专用常驻 WorkerPool + 有界闸门, 卡死最多占满本池,
#   不侵蚀默认 executor(DNS/getaddrinfo 等短任务不受牵连); 排队占不到位明确失败。
_TOOL_EXECUTOR_MAX = 16
_TOOL_EXECUTOR = WorkerPool(_TOOL_EXECUTOR_MAX, "tool-exec")
_TOOL_SLOTS = WorkerSlots(_TOOL_EXECUTOR_MAX)

# ============================================================
# 非法参数智能提示表 — 小欧 2026-08-09 (task007)
# 仅登记日志实证的 LLM 参数混淆(全库 参数验证失败 1285次/17文件), YAGNI 不臆造:
#   002948 grep 收到 type=file(grep无type, 应改用glob或find工具)
#   002938 find 收到 top_n=5(find无top_n, 应改用offset分页)
# 其余非法参数走 _build_invalid_param_hint 通用兜底; hint专注纠正指引,
# 合法参数列表 detail 已有, 不在 hint 重复(DRY/简洁)
# ============================================================
_INVALID_PARAM_HINTS = {
    ("grep", "type"): "grep 无 type 参数；文件名过滤请用 glob，按文件/目录类型搜索请改用 find 工具(type=file/directory)",
    ("find", "top_n"): "find 无 top_n 参数；如需限制结果数量请用 offset 分页",
    ("copy", "pattern"): "copy 无 pattern 参数；按文件名查找请改用 find，复制文件请提供 path(源)与 dest(目标)",
}

# 缺失必需参数的可行动提示 — 小欧 2026-11-15
# 日志实证 edit 缺 path+old_string 达 210 次、write 缺 content 21 次；统一套话 LLM 难自纠，按 tool+参数点名补全方式。
# 未登记的 (tool, 参数) 回落通用类型提示(不臆造业务语义)。
_MISSING_PARAM_HINTS = {
    ("edit", "path"): "edit 须提供 path(目标文件绝对路径)",
    ("edit", "old_string"): "edit 须提供 old_string(待替换/锚点旧文本，须与文件原文精确匹配含缩进)",
    ("write", "path"): "write 须提供 path(目标文件绝对路径)",
    ("write", "content"): "write 须提供 content(要写入的正文；写空文件也要传空串 '')",
    ("read", "path"): "read 须提供 path(要读取的文件绝对路径)",
    ("grep", "path"): "grep 须提供 path(搜索的文件或目录绝对路径)",
    ("grep", "pattern"): "grep 须提供 pattern(正则搜索模式)",
    ("find", "path"): "find 须提供 path(搜索起始目录绝对路径)",
    ("find", "pattern"): "find 须提供 pattern(文件名匹配模式，如 *.py)",
    ("copy", "path"): "copy 须提供 path(源文件绝对路径)",
    ("copy", "dest"): "copy 须提供 dest(目标绝对路径)",
    ("fetchpage", "url"): "fetchpage 须提供 url(要抓取的网页地址，含 http/https 协议头)",
    ("MultiEdit", "files"): "MultiEdit 须提供 files(文件数组, 每项含 path 与 edits)",
}


def _build_invalid_param_hint(action: str, invalid_keys: list) -> str:
    """构建非法参数智能hint: 先查混淆表给专项替代建议, 未命中给通用纠正指引 — 小欧 2026-08-09
    task007 病根: 非法参数分支hint为空(日志实证"hint":""), LLM拿不到纠正指引反复试错;
    本函数只新增hint字段, 不改detail/缺失参数路径; hint只给纠正指令, 合法参数列表由detail承载, 不重复
    2026-08-09 - 小欧 - 三堂会审复审: 删除未使用的 props_desc 形参(死参数, 函数体从不消费), 调用处同步删实参"""
    _parts = []
    for _k in invalid_keys:
        _spec = _INVALID_PARAM_HINTS.get((action, _k))
        _parts.append(_spec if _spec else f"参数 '{_k}' 不是 {action} 的合法参数，请删除该参数或改用正确参数名(合法参数见详情)")
    return "；".join(_parts)


def _schema_type_set(spec: Dict[str, Any]) -> set:
    """取 schema 声明的类型集合(兼容单值 type 与数组型 ["integer","null"]) — 小欧 2026-12-03"""
    _t = spec.get("type")
    if isinstance(_t, list):
        return {x for x in _t if isinstance(x, str)}
    return {_t} if isinstance(_t, str) else set()


def _value_matches_type(value: Any, _t: str) -> bool:
    """单类型匹配; bool 与 integer/number 显式互斥(True 不是 1) — 小欧 2026-12-03"""
    if _t == "string":
        return isinstance(value, str)
    if _t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if _t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if _t == "boolean":
        return isinstance(value, bool)
    if _t == "array":
        return isinstance(value, list)
    if _t == "object":
        return isinstance(value, dict)
    if _t == "null":
        return value is None
    return True


def _matches_any_type(value: Any, types: set) -> bool:
    """类型集合任一命中即通过; 空集合(未声明类型)视为通过 — 小欧 2026-12-03"""
    return not types or any(_value_matches_type(value, _t) for _t in types)


class StructuredToolError(Exception):
    """结构化工具错误 — 小欧 2026-09-20 E-3 修复
    工具以 error dict(code/exec_code="error") 返回失败时构造, 自带分类 category(ToolErrorCategory),
    分类器据此直接判定, 不依赖异常类型名/消息关键词猜测(见 tool_error_classifier.py)。"""
    def __init__(self, message: str, category: ToolErrorCategory):
        super().__init__(message)
        self.category = category


class ToolRetryEngine:
    """统一工具重试引擎 — 绑定Agent的工具字典"""

    def __init__(self, tools: Dict[str, Callable], denied_tools=None):
        # denied_tools: 本代理被禁用的工具名集合(构造期 excluded); 内部按别名规范名存储,
        # 供 _prepare_execution 区分"被禁用"与"不存在" — 小欧 2026-12-11
        self._tools = tools
        self._denied = {TOOL_NAME_ALIASES.get(str(_n), str(_n)) for _n in (denied_tools or ())}

    async def _execute_tool_once(self, tool: Callable, normalized_input: Dict[str, Any],
                                timeout: Optional[float], action: str = "") -> Any:
        """
        统一单次工具调用 — 小沈 2026-06-08 重构
        小健 2026-06-18 内联_is_async_tool/_execute_async_tool/_execute_sync_tool
        
        修复:纯同步工具通过 to_thread 移出事件循环,wait_for 超时保护生效。
        参数说明(两条超时线交汇点, 北京老陈 2026-08-06 10:05:21):
          normalized_input 是校验后参数, 内含 timeout 则随 tool(**normalized_input) 原样传给 tool(①线);
          timeout 参数是保险丝(②线), 仅用于 asyncio.wait_for 掐整个调用, 不传给 tool 本身。
        2026-11-04 小欧: shell 类工具改走专用有界执行器, 不再占用默认 executor
          (默认 executor 被 shell 卡死占满后, getaddrinfo 等短任务同样排不上 → 全站僵死)。
        """
        # 2026-12-03 小欧 - timeout=None = 自管超时工具: 父层保险丝作废, 直接 await 不套 wait_for
        if timeout is None:
            # 自管超时只对 async 工具有意义: 同步函数所在线程无法被取消, 做不到工具内部超时;
            # 且 asyncio.to_thread 会落到默认 executor, 绕开有界执行器(8100 僵死事故), 故 fail-fast。
            if not inspect.iscoroutinefunction(tool):
                raise TypeError(
                    f"自管超时工具必须由 async 函数实现: {action!r} 是同步函数，无法自管超时"
                )
            return await tool(**normalized_input)
        # 治理第0步(2026-10-04 小欧): 同步工具经下方to_thread卸载出事件循环;
        #   禁止把shell()改成async def — 改协程会走本分支直调, 卸载被取消, 阻塞回到事件循环(功能退化)。
        if inspect.iscoroutinefunction(tool):
            return await asyncio.wait_for(tool(**normalized_input), timeout=timeout)
        # 2026-11-14 小欧 - 全部同步工具统一走有界执行器(泛化自shell方案, DRY):
        #   卡死线程只占本池槽位, 不侵蚀默认 executor; 超时明确失败
        if action in _SHELL_TOOL_NAMES:
            return await self._execute_in_bounded_executor(
                tool, normalized_input, timeout, _SHELL_EXECUTOR, _SHELL_SLOTS)
        return await self._execute_in_bounded_executor(
            tool, normalized_input, timeout, _TOOL_EXECUTOR, _TOOL_SLOTS)

    async def _execute_in_bounded_executor(self, tool: Callable, params: Dict[str, Any],
                                           timeout: float,
                                           executor: WorkerPool, slots: WorkerSlots) -> Any:
        """同步工具有界执行器提交：有界排队 + 有界执行, 绝不触碰默认 executor — 2026-11-04 小欧
        2026-11-14 小欧 - 由 shell 专用泛化为通用(非shell同步工具同样隔离, 8100 grep 假死事故根治):
          卡死线程只占本池槽位, 默认 executor 只留给 DNS/文件等短任务。
        2026-11-15 小欧 - 信号量换 WorkerSlots: 超时未归还暂记损耗、真正卡死则永久扣减, 迟到归还
          由凭证回收(容量随真实可用线程收缩), 不会误减他人槽位。

        单一 deadline: 排队与执行共享同一个 timeout 预算。原实现排队等 timeout、执行再等
        timeout, 实际最坏 2×timeout, 把"保险丝"这个外部上限撑破一倍 — 现排队只消耗剩余额度。"""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        lease = slots.acquire()
        while lease is None:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise TimeoutError(
                    f"工具专用执行器无空闲 worker(前序同步工具调用卡死未归还), "
                    f"可用{slots.available}/损耗{slots.lost}/{slots.size}, 等待{timeout:.0f}s → 明确失败")
            await asyncio.sleep(min(0.05, remaining))
            lease = slots.acquire()
        try:
            fut = executor.submit(lambda: tool(**params))
        except BaseException:
            lease.release()
            raise
        fut.add_done_callback(lambda _f, _l=lease: _l.release())   # 迟到完成也幂等
        try:
            result = await asyncio.wait_for(
                asyncio.wrap_future(fut), timeout=max(0.0, deadline - loop.time()))
        except asyncio.TimeoutError:
            if not fut.done():          # 线程未归还: 记损耗(真正卡死则永久扣减, 迟到归还由 release 回收)
                lease.mark_lost()
                logger.error(
                    f"[工具执行器] worker 超时未归还 → 暂记损耗(线程迟到归还则回收) (lost={slots.lost}/{slots.size}): "
                    f"action={getattr(tool, '__name__', '?')}")
            raise
        if inspect.iscoroutine(result):
            return await asyncio.wait_for(result, timeout=max(0.0, deadline - loop.time()))
        return result

    def _build_retry_error(
        self, code: str, message: str, retry_count: int,
        *, error_type: Optional[str] = None,
        action_name: str = "", action_params: Optional[dict] = None,
        hint: str = "",  # task007-欧阳: 可选hint参数,默认空 — 小欧 2026-07-23
    ) -> Dict[str, Any]:
        """统一构建重试相关错误响应 — 小欧 2026-06-21 适配新3字段result
        小欧 2026-07-05: 新增 action_name/action_params 参数，LLM 能看到哪个工具/参数失败
        小欧 2026-07-23: 新增 hint 参数"""
        _head = message.replace("：", ":", 1).split(":", 1)[0].strip() if (":" in message or "：" in message) else ""
        # 2026-12-12 小欧 - 短句只取中文场景短语: 英文异常/键名(KeyError、ValueError、url 等)进 message 即技术噪声, 真因已在 detail — 小欧-2026-12-12
        _suffix = _head if 0 < len(_head) <= 20 and any("\u4e00" <= ch <= "\u9fff" for ch in _head) else ""
        return build_error(
            data={},
            llm_data=build_synthetic_llm_data(
                "error", summary=message[:200], tool=action_name, params=action_params or {},
                code=code, detail=message, hint=hint or "", msg_suffix=_suffix),
            other_data={"retry_count": retry_count},
            error_type=error_type or "unknown",
        )

    def _get_retry_config(self, action: str):
        """获取重试配置 — 按 tool 名直配 — 小欧 2026-06-29"""
        config = TOOL_RETRY_CONFIG.get(action, {})
        return (
            config.get("max_retries", 0),
            TOOL_RETRY_BACKOFF["default"],  # 直接使用默认退避因子
            config.get("retryable", []),  # 修正：使用 retryable 而不是 retryable_errors
            TOOL_TIMEOUTS.get(action, TOOL_TIMEOUTS["default"]),
        )

    def _get_schema_timeout_default(self, action: str) -> Optional[int]:
        """读工具schema的timeout参数默认值；无timeout参数或无有效默认值返回None — 小欧 2026-08-05
        与 _validate_params 同一途径取 schema(遵守DRY复用 tool_registry.get_tool),
        供 LLM 未传 timeout 时兜底: 工具有 timeout 参数则其内部真实超时即 schema 默认值"""
        try:
            metadata = tool_registry.get_tool(action)
            if not metadata or not metadata.input_schema:
                return None
            spec = metadata.input_schema.get("properties", {}).get("timeout")
            if not spec:
                return None
            default = spec.get("default")
            return int(default) if isinstance(default, (int, float)) and default > 0 else None
        except Exception:
            return None

    def _compute_fuse(self, action: str, params: Dict[str, Any],
                      base_timeout: int, attempt: int, max_retries: int = 0) -> Optional[int]:
        """计算单次执行保险丝超时（toolretry 引擎外部超时②线）— 按北京老陈 4 条原则：
        本方法只计算②保险丝超时(wait_for掐整个调用); ①传给 tool 的超时随 params 原样传 tool,
        两条超时线见顶部设计注释块【两条超时】。— 小欧 2026-08-06 10:05:21
        inner = 工具 timeout 参数值，取值来源：
          [原则2] LLM 显式传 timeout → inner = LLM 给的值
          [原则3] LLM 未传但工具有 timeout 参数 → inner = schema 默认值(tool 值优先)
                 【修复】LLM省略timeout时若掉入无inner用default=60, 可能<内部超时被截杀
                 (如 compress schema默认300>60); 现用schema默认兜底, 保险丝恒覆盖内部超时
        [原则4] 有 inner → 保险丝 = inner × (max_retries+1) + BUFFER(重试链总预算, 见顶部注释)
        [原则1] 无 timeout 参数工具 → 渐进 base*(attempt+1) cap PROGRESSIVE_MAX (无inner)
        try_once 与 _execute_with_retry 共用, 消除两处重复逻辑(DRY)
        max_retries: 由 _get_retry_config 取得的 per-tool 重试上限, 供计算重试链总预算 — 小欧 2026-10-09

        2026-12-03 小欧 - 自管超时工具(subagent/question): 父层保险丝作废, 返回 None 由 _execute_tool_once 直接 await,
        超时完全由工具自己控制(subagent 墙钟 / question 等待窗); 原 question 取 HITL_TIMEOUT+缓冲 的特判收口至此。"""
        if action in SELF_TIMED_TOOLS:
            return None   # 父层超时作废: 这类工具自己控制超时
        inner = params.get("timeout")
        if not self._is_positive_number(inner):
            schema_default = self._get_schema_timeout_default(action)
            if schema_default is not None:
                inner = schema_default
        if self._is_positive_number(inner):
            return int(inner) * (max_retries + 1) + INSURANCE_BUFFER
        return min(base_timeout * (attempt + 1), PROGRESSIVE_MAX)

    @staticmethod
    def _is_positive_number(v: Any) -> bool:
        """是否为一个正整数/浮点数 — bool 显式排除。

        2026-10-09 - 小欧 - 修复被旧公式掩盖的潜在缺陷:
          Python 中 isinstance(True, int) 为 True, 故原 isinstance(inner,(int,float)) 判定
          会把 LLM 误传的 timeout=True 当作 inner=1。
          旧公式 max(1, CEILING=600)+30 恒为 630, 该缺陷被托底掩盖看不出问题;
          公式改为 inner×(retries+1)+BUFFER 后暴露为 compress 保险丝 1×1+15=16
          (应为 300×1+15=315), 保险丝反而远小于内层超时, 会抢先截杀正常执行。
          故此处显式排除 bool, 让 timeout=True 走 schema 默认值兜底(与 None/0/负数 同路径)。"""
        return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0

    def _prepare_execution(self, action: str, action_input: Dict[str, Any]):
        """查找工具+参数规范化+参数验证 — 统一入口，try_once与execute_tool_with_retry共享
         
        遵守DRY原则：两个执行方法共用此函数，消除查找/规范化/验证的代码重复。
        遵守SRP原则：只负责「准备工作」，不涉执行/重试。
         
        Args:
            action: 工具名
            action_input: 原始参数字典
         
        Returns:
            (tool, validated_params) — 验证通过
            (None, error_dict) — 工具不存在或参数验证失败，error_dict包含给LLM的错误描述
         
        设计决策:
        - 工具不存在时返回含hint的error_dict，提示LLM使用searchtool搜索备用工具的类型(如'网络 搜索')，系统会自动注入整个工具分类
        - 参数验证失败时返回含具体缺失/非法字段的错误，让LLM修正后重试
         
        小欧 2026-07-09
        """
        # 别名归一单点: 幻觉名(shell 等)先收敛规范名再查可用集/禁用集 — 小欧 2026-12-11
        action = TOOL_NAME_ALIASES.get(action, action)
        tool = self._tools.get(action)
        if tool is None:
            _avail = sorted(self._tools.keys())
            if action in self._denied:
                # 全局存在但本代理被禁用: 明示禁用语义+可用替代(禁搜索注入绕过拒绝面的提示), 防同名重试空转 — 小欧 2026-12-11
                return None, build_error(
                    data={},
                    llm_data=build_synthetic_llm_data(
                        "error",
                        summary=f"工具 '{action}' 在当前代理中被禁用不可用, 重复调用不会成功; 可用工具: {', '.join(_avail[:30])}",
                        tool=action, params={"action": action}, code=ERR_TOOL_NOT_FOUND, msg_suffix="工具被禁用",
                        detail=f"工具 '{action}' 被当前代理禁用(不是不存在)。可用工具: {_avail}。请直接改用上面列出的可用工具(如 read/grep/find/listdir)完成任务, 不要再调用该工具。",
                        hint="该工具已被禁用, 搜索注入也拿不到。请改用可用工具(读文件/搜索用 read/grep/find/listdir)直接完成任务。"),
                    other_data={"retry_count": 0},
                    error_type="tool_not_found",
                )
            return None, build_error(
                data={},
                llm_data=build_synthetic_llm_data(
                    "error",
                    summary=f"工具 '{action}' 未找到",
                    tool=action, params={"action": action}, code=ERR_TOOL_NOT_FOUND, msg_suffix="工具未找到",
                    detail=f"工具 '{action}' 未找到。可用工具: {list(self._tools.keys())}",
                    hint="该工具未注入。请先调用 searchtool 搜索备用工具的类型(可选:文档/数据分析/数据库/网络/系统/桌面/时间定时)，如'网络 搜索'，系统会自动注入整个工具分类。"),
                other_data={"retry_count": 0},
                error_type="tool_not_found",
            )
        # 参数别名映射：解决LLM返回参数名与schema不匹配的问题（如"path"→"file_path"）
        normalized_input, _ = normalize_params(action, action_input)
        params = self._validate_params(action, normalized_input, tool)
        # 验证失败（非法参数/缺失必需参数）→ 返回error_dict，不继续执行
        # 2026-08-18 小健 三堂会审 修复(同源): llm_data.status 可能为 str, 防御 isinstance
        _ec = ""
        if isinstance(params, dict):
            _ld = params.get("llm_data")
            if isinstance(_ld, dict):
                _st = _ld.get("status")
                if isinstance(_st, dict):
                    _ec = _st.get("exec_code", "")
        if _ec == "error":
            return None, params
        return tool, params

    async def try_once(self, action: str, action_input: Dict[str, Any],
                       on_attempt_recorded: Optional[Callable] = None) -> Dict[str, Any]:
        """单次执行，不重试 — 专供action_handler并行分支使用

         与execute_tool_with_retry的区别：
         - 无重试循环：只调一次_execute_tool_once，失败直接返回错误
         - 无等待退避：不调用asyncio.sleep
         - 无on_retry_started回调：一次执行不需要通知

         设计理由（action_handler并行分支场景）：
         并行工具失败的瞬态概率低，让LLM从observation看到失败后可自行决定是否重试，
         不需要引擎层自动重试。这避免了asyncio.gather内部的重试复杂性。

         小欧 2026-07-09
         2026-08-23 小欧: 新增 on_attempt_recorded 回调(落盘闭环 北京老陈 裁定②):
           每次实际执行(成功/失败)回调一次, 供文件A 排查副本落盘(format 前原始现场), 前端不可见不变
        """
        tool, params_or_error = self._prepare_execution(action, action_input)
        if tool is None:
            return params_or_error
        # 复用_get_retry_config的超时查询，消除与_execute_with_retry的DRY违规 — 小欧 2026-07-09
        max_retries, _, _, base_timeout = self._get_retry_config(action)   # 2026-10-09 小欧: 取 max_retries 供保险丝算重试链总预算
        timeout = self._compute_fuse(action, params_or_error, base_timeout, 0, max_retries)
        try:
            result = await self._execute_tool_once(tool, params_or_error, timeout, action=action)
            if isinstance(result, dict):
                result.setdefault("other_data", {})["retry_count"] = 0
            if on_attempt_recorded:
                on_attempt_recorded(action, 0, params_or_error, result, True)  # #B 无重试首试成功 — 小欧 2026-08-23
            return result
        except Exception as e:
            if on_attempt_recorded:
                on_attempt_recorded(action, 0, params_or_error, e, False)  # #B 无重试首试失败 — 小欧 2026-08-23
            error_category = ToolErrorClassifier.classify_tool_error(e)
            _hint = TOOL_TIMEOUT_HINTS.get(action, "") if error_category == ToolErrorCategory.TIMEOUT else ""
            return self._build_retry_error(
                f"ERR_{error_category.name}", f"{error_category.description}: {str(e)[:200]}",
                0, error_type=error_category.name.lower(),
                action_name=action, action_params=params_or_error,
                hint=_hint,
            )

    async def execute_tool_with_retry(
        self,
        action: str,
        action_input: Dict[str, Any],
        on_retry_started: Optional[Callable] = None,
        on_attempt_recorded: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """统一工具执行方法（带重试）— action_handler单工具/顺序分支使用
         
        与try_once的区别：
        - 有重试循环：按TOOL_RETRY_CONFIG配置的重试次数自动重试
        - 有指数退避：重试间隔backoff_factor^attempt
        - 有on_retry_started回调：每次重试前通知调用方（→前端显示重试状态）
        - 有渐进超时(无inner路径): 每次重试的超时递增base_timeout*(attempt+1), 上限 PROGRESSIVE_MAX=300
        - 有inner超时参数工具: 保险丝 = inner×(max_retries+1) + BUFFER, 恒大于内部超时(外部超时兜底); inner取值: LLM显式传→LLM值(原则2); LLM未传→schema默认值(tool值优先,原则3) — 小欧 2026-08-05(公式 2026-10-09 更新)
        超时说明: 本方法负责②保险丝超时(由_compute_fuse计算); ①传给 tool 的超时随 params 原样传 tool,
        两条超时线见顶部设计注释块【两条超时】。— 小欧 2026-08-06 10:05:21
          
        Args:
            action: 工具名
            action_input: 原始参数字典
            on_retry_started: 可选回调，重试触发前调用。
               签名: (tool_name, attempt_1indexed, max_retries, error_msg)
               attempt从1开始（第1次重试=1）。同步调用，不阻塞重试流程。
         
        小欧 2026-06-27: 增加参数名别名映射，解决LLM返回参数名不匹配问题
        小欧 2026-07-09: 新增on_retry_started回调参数
        """
        tool, params_or_error = self._prepare_execution(action, action_input)
        if tool is None:
            return params_or_error
        # #21 修正(2026-08-23): on_attempt_recorded 透传最后一跳(缺此跳回调失效) — 小欧 2026-08-23
        return await self._execute_with_retry(action, params_or_error, tool, on_retry_started=on_retry_started,
                                              on_attempt_recorded=on_attempt_recorded)

    # 2026-11-27 小欧 - 删 _extract_numeric_bounds: 数值范围处理下沉到工具层后本 helper 无调用方, 按 YAGNI 移除
    def _validate_params(self, action: str, action_input: Dict[str, Any], tool: Callable):
        """验证参数（非法参数+必需参数）— 修复: 返回错误字典而非None
        小健 2026-06-18 合并_are_params_valid和_check_missing_params为一次查询
        2026-12-09 小欧 - .copy() 纳入 try 且非 dict 守卫: 原在 try 外, action_input 非 dict 时 AttributeError 上抛非 fail-open。"""
        if not isinstance(action_input, dict):
            return action_input
        try:
            params = action_input.copy()
            metadata = tool_registry.get_tool(action)
            if metadata and metadata.input_schema:
                input_schema = metadata.input_schema
                valid_params = set(input_schema.get("properties", {}).keys())
                invalid_keys = [k for k in params if k not in valid_params]
                if invalid_keys:
                    _props_desc = ", ".join(
                        f"{k}: {v.get('type', '?')}" for k, v in input_schema.get("properties", {}).items()
                    )
                    logger.debug(f"[参数验证] action={action} 含非法字段: {invalid_keys}")  # 2026-11-03 小欧: LLM 编参数属调用方错误, 降 DEBUG
                    return self._build_retry_error(
                        ERR_INVALID_PARAMS,
                        f"参数验证失败: {action} 含非法参数, keys={list(params.keys())}；合法参数: {_props_desc}",
                        0, error_type="invalid_params",
                        action_name=action, action_params=params,
                        hint=_build_invalid_param_hint(action, invalid_keys),  # task007 补智能hint, 三审删死参数props_desc — 小欧 2026-08-09
                    )

                required = input_schema.get("required", [])
                missing = [p for p in required if p not in params]
                if missing:
                    props = input_schema.get("properties", {})
                    _hints = []
                    for p in missing:
                        _h = _MISSING_PARAM_HINTS.get((action, p))
                        if _h:
                            _hints.append(_h)
                        else:
                            _hints.append(f"{p}(期望类型={props.get(p, {}).get('type', '?')})")
                    return self._build_retry_error(
                        ERR_MISSING_PARAM,
                        f"缺少必需参数: {action}, 缺失: {missing}",
                        0, error_type="missing_param",
                        action_name=action, action_params=params,
                        hint=f"缺少参数：{'；'.join(_hints)}。工具必需参数不可缺，请提供完整的参数后再试",  # task007-欧阳: 提示缺失参数的类型 — 小欧 2026-07-23
                    )
                # 非必填参数的None值自动丢弃(欧阳报告), 类型校验前做 — 小沈 2026-07-26
                _none_discarded = []
                for k in list(params.keys()):
                    if k not in required and params[k] is None:
                        _none_discarded.append(k)
                        del params[k]
                # 修复: 参数类型校验 — 小欧 2026-07-18
                # 修复: +number/object类型 + 值范围clamp — 三堂会审 小欧 2026-07-23
                props = input_schema.get("properties", {})
                # 修复: 智能类型容错(LLM常为string参数传dict/list,自动json.dumps/str修复减少重试) — 小欧 2026-07-23
                for k, v in params.items():
                    spec = props.get(k)
                    if not spec:
                        continue
                    _types = _schema_type_set(spec)
                    if "string" in _types and not isinstance(v, str):
                        try:
                            params[k] = safe_json_dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
                        except Exception:
                            pass
                    elif _types & {"array", "object"} and isinstance(v, str):
                        # 反向容错: 期望array/object收到JSON字符串时尝试解析(如write_docx table_data),
                        # 复用公共coerce_json(DRY), 非法JSON原样返回不误改 — 小欧 2026-08-12
                        _coerced = coerce_json(v)
                        if isinstance(_coerced, (list, dict)) and _coerced is not v:
                            params[k] = _coerced
                type_errors = []
                for k, v in params.items():
                    spec = props.get(k)
                    if not spec:
                        continue
                    _types = _schema_type_set(spec)
                    if _matches_any_type(v, _types):
                        continue
                    _t = spec.get("type")
                    type_errors.append(f"{k}期望类型为{_t},实际类型为{type(v).__name__}")
                if type_errors:
                    _extra = f", 已丢弃的None参数={_none_discarded}" if _none_discarded else ""
                    logger.warning(f"[参数验证] action={action} 类型错误: {type_errors}{_extra}")
                    return self._build_retry_error(
                        ERR_INVALID_PARAMS,
                        f"参数验证失败: {action} 参数类型错误: {'; '.join(type_errors)}",
                        0, error_type="invalid_params",
                        action_name=action, action_params=params,
                        # 2026-11-27 小欧 - 类型错误分支补可行动 hint: 原分支未传 hint,
                        #   LLM 只看到"期望array实际str"不知如何转换, 反复试错。
                        hint="；".join(
                            f"参数 '{k.split('期望')[0]}' 须传 JSON 原生类型："
                            f"array→[...], object→{{...}}, integer→整数, boolean→true/false, "
                            f"不要把整个值写成带引号的字符串"
                            for k in type_errors
                        ),
                    )
                # 2026-11-27 小欧 - 数值范围容错下沉到各工具: 引擎只做通用校验(非法字段/必需参数/类型),
                #   越界值的 clamp + warning 由工具自己决定(只有工具知道边界外的出路, 如 read 的 offset+limit 分页);
                #   原引擎层静默 clamp(改写值无反馈)与点名报错(终止执行)两种做法均已废除。
        except (ImportError, AttributeError) as e:
            logger.warning(f"[参数验证] action={action}, 获取schema失败: {e}", exc_info=True)

        return params

    @staticmethod
    def _struct_error_category(result: Dict[str, Any]) -> ToolErrorCategory:
        """从 error dict 提取自我声明的错误类别(E-3, 2026-09-20 小欧) — 优先 other_data.category,
        其次字典 message 关键词(timeout/timed out), 兜底 UNKNOWN(不重试, 保守不回退于无限循环)"""
        _other = result.get("other_data")
        if isinstance(_other, dict):
            _cat = _other.get("category")
            if isinstance(_cat, str):
                try:
                    return ToolErrorCategory(_cat)
                except ValueError:
                    pass
        _msg = str(result.get("message", "")).lower()
        for _kw in ("timeout", "timed out", "time out"):
            if _kw in _msg:
                return ToolErrorCategory.TIMEOUT
        return ToolErrorCategory.UNKNOWN

    def _should_retry(self, e: Exception, retryable_errors: list, attempt: int, max_retries: int,
                       error_category: Optional[ToolErrorCategory] = None) -> bool:
        """判断是否应该重试 — 只查 per-tool 配置，不查 is_retryable — 小欧 2026-06-29
        2026-09-20 小欧 E-3直线化(北京老陈 10大规范三堂会审): 判定唯一通道 category.value 匹配——
        TOOL_RETRY_CONFIG 的 retryable 全部为 ToolErrorCategory.value(如 "timeout"/"network"),
        结构化错误经 StructuredToolError 自带 category 由分类器 getattr 通道直判, 不再需要异常类型名通道"""
        if error_category is None:
            error_category = ToolErrorClassifier.classify_tool_error(e)
        is_retryable = error_category.value in retryable_errors
        return is_retryable and attempt < max_retries

    async def _execute_with_retry(self, action: str, params: Dict[str, Any], tool: Callable,
                                   on_retry_started: Optional[Callable] = None,
                                   on_attempt_recorded: Optional[Callable] = None) -> Dict[str, Any]:
        """带重试执行工具 — 核心循环：渐进超时+重试前回调通知
         
        重试策略（遵守KISS-DIRECT原则，简单直线）：
        1. 超时策略统一走 _compute_fuse (北京老陈 4条原则)（②保险丝超时; ①传给tool超时随params走,见顶部【两条超时】）— 小欧 2026-08-06 10:05:21:
           - [原则2] LLM显式传timeout → inner=LLM值 → inner×(max_retries+1)+BUFFER (有inner)
           - [原则3] 有timeout参数且LLM未传 → inner=schema默认值(tool值优先) → inner×(max_retries+1)+BUFFER 【修复】
           - [原则1] 无timeout参数 → 渐进 base*(attempt+1) cap PROGRESSIVE_MAX (无inner)
           → 有inner: compress(300默认)=315, compress(600)=615, compress(1800)=1815; 无inner: base*(attempt+1) 递增 cap 300
        2. 指数退避等待: 重试间隔 = backoff_factor^attempt（1s, 2s, 4s...）
           → 给小故障足够恢复时间，同时避免立即重试又失败
        3. 分类重试: 只有TOOL_RETRY_CONFIG中retryable列表里的错误类别才会重试
           → 永久性错误（如参数无效）不重试，直接返回错误让LLM修正
        4. 回调通知: 每次重试前调on_retry_started回调
           → action_handler可消费回调→yield ChunkStep→前端显示重试进度
         
        日志约定（[Retry][Lx]层级）：
        - [Retry][L1]: LLM流式调用重试（base_service.py）
        - [Retry][L2]: LLM响应错误重试（llm_stream.py）
        - [Retry][L3]: 工具执行重试（本方法）
         
         小沈 2026-07-17
        """
        max_retries, backoff_factor, retryable_errors, base_timeout = self._get_retry_config(action)

        last_error: Optional[Exception] = None

        for attempt in range(max_retries + 1):
            timeout = self._compute_fuse(action, params, base_timeout, attempt, max_retries)  # 2026-10-09 小欧: 传 max_retries, 保险丝覆盖整条重试链总预算
            if attempt > 0 and on_retry_started:
                try:
                    on_retry_started(action, attempt, max_retries, str(last_error)[:100])
                except Exception as cb_err:
                    logger.warning(f"[Retry][L3] on_retry_started回调异常: {cb_err}")
            try:
                result = await self._execute_tool_once(tool, params, timeout, action=action)
                if isinstance(result, dict):
                    other = result.get("other_data", {})
                    if not isinstance(other, dict):
                        other = {}
                    other["retry_count"] = attempt
                    result["other_data"] = other
                    # 2026-09-20 小欧 E-3修复+直线化(北京老陈 10大规范三堂会审): 结构化错误签名
                    #   (code/exec_code=error)识别为失败并触发重试——原"dict 一律当成功"吞掉工具返回的 error
                    #   dict(联网超时等一次即过, 无重试机会); 统一承载 StructuredToolError(category 自声明,
                    #   分类器 getattr 通道直判, 单一通道 category.value), 不再另 raise TimeoutError 绕回
                    #   (KISS-DIRECT/DRY); 无 error 信号的正常 dict 语义保持不变(零退化)
                    if result.get("code") == "error" or result.get("exec_code") == "error":
                        raise StructuredToolError(
                            f"tool {action} 返回结构化错误: {str(result)[:200]}",
                            self._struct_error_category(result))
                if on_attempt_recorded:
                    on_attempt_recorded(action, attempt, params, result, True)  # #B 本次尝试成功 — 小欧 2026-08-23
                return result
            except Exception as e:
                last_error = e
                _timeout_desc = "自管超时" if timeout is None else f"{timeout}秒"
                error_category = ToolErrorClassifier.classify_tool_error(e)

                if on_attempt_recorded:
                    # 修复: 每次失败尝试均回调(置于 _should_retry 之前)——「重试=多次执行=多个独立记录块,
                    #   中间失败尝试也保留」; 实施修正: 设计 diff 原只记末次失败, 与需求不符, 按需求权威执行 — 小欧 2026-08-23
                    on_attempt_recorded(action, attempt, params, e, False)

                # 超时/网络错误不打印堆栈，只有未知错误才打印 — 小沈 2026-06-28
                should_print_traceback = error_category.name in ("UNKNOWN", "INTERNAL")
                if max_retries == 0:
                    logger.warning(
                        f"[Retry][L3] action={action} {error_category.description}:{_timeout_desc}(无重试) - {str(e)[:100]}",
                        exc_info=should_print_traceback
                    )
                else:
                    logger.warning(
                        f"[Retry][L3] action={action} 尝试{attempt + 1}/{max_retries + 1} "
                        f"失败：{error_category.description} - {str(e)[:100]}",
                        exc_info=should_print_traceback
                    )

                if not self._should_retry(e, retryable_errors, attempt, max_retries, error_category):
                    _hint = TOOL_TIMEOUT_HINTS.get(action, "") if error_category == ToolErrorCategory.TIMEOUT else ""
                    return self._build_retry_error(
                        f"ERR_{error_category.name}",
                        f"{error_category.description}: {str(e)[:200]}",
                        attempt, error_type=error_category.name.lower(),
                        action_name=action, action_params=params,
                        hint=_hint,
                    )

                delay = backoff_factor ** attempt
                await asyncio.sleep(delay)

        return self._build_retry_error(
            ERR_UNKNOWN, str(last_error)[:200] if last_error else "Unknown error",
            max_retries,
            action_name=action, action_params=params,
        )


