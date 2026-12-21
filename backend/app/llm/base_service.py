# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-07-14 - 小欧 - 删除死代码_is_rate_limit_status，集中LLM_*/FC_*/TOOL_CACHE_TTL至app.constants
# 2026-07-16 - 小欧 - 新增三层防线：LLM_MAX_TOKENS/STREAM_TOTAL_TIMEOUT/tool_call流式超时
# 2026-07-17 - 小沈 - FC重命名: FCFormatError→LLMResponseError
# 2026-07-17 - 小欧 - 流式截断落库修复: tool_call.arguments改用已解析规范化后的params
# 2026-07-17 - 小欧 - 429配额耗尽增强: 明确"配额/限流耗尽"提示
# 2026-07-18 - 小欧 - 修复: 并行tool_calls累加器遇重复idx自增去重
# 2026-07-18 - 小欧 - 修复: 空name tool_call delta加warning日志
# 2026-07-18 - 小欧 - 修复: StreamChunk.truncated字段;超时截断时标记
# 2026-07-18 - 小欧 - 修复: _parse_sse_data改为generator，同chunk各yield一帧
# 2026-07-18 - 小欧 - 修复: 并行tool_calls累加器遇重复idx时自增去重
# 2026-07-18 - 小欧 - 修复: 流结束后过滤空name幽灵tool_call delta
# 2026-07-18 - 小欧 - 回归修正: 改while自增为if not in直接合并
# 2026-07-19 - 小欧 - finish_reason字段提取/透传
# 2026-07-23 - 小欧 - 三堂会审修复: 变量名/死代码/日志级别/非JSON行yield
# 2026-07-26 - 小欧 - 默认开启thinking模式
# 2026-08-06 - 小欧 - 核查7/31未实现项修复: 重试退避基数2→3(2/4/8→3/9/27秒), 与7/31声称功能对齐
# 2026-08-06 - 小欧 - 三堂会审修复: DEFAULT_EXTRA_BODY_PARAMS嵌套dict深拷贝防共享引用污染
# 2026-08-06 - 小欧 - thinking配置增强(老陈审核后修复): ①默认extra_body提常量DEFAULT_EXTRA_BODY_PARAMS; ②config的model_params由整体替换改为合并(深合并chat_template_kwargs层), 保证enable_thinking:True兜底, 配thinking_budget等不再静默关闭思考
# 2026-08-11 - 小欧 - task006方案1落地: 429限流重试优先尊重服务端Retry-After头(秒), 未提供才用指数退避3^n; 避免LLM限流后仍按固定退避撞限流窗口, 增强限流场景恢复效率(不新增重试次数, 不触碰配额耗尽提示)
# 2026-08-13 - 小欧 - 三堂会审修复: Retry-After仅支持整数秒, "1.5"/HTTP-date静默回落指数退避
#   【病根】原 `if _ra and _ra.strip().isdigit():` 仅解析整数秒, RFC 7231允许整数/浮点秒与HTTP-date, 违背"尊重服务端Retry-After提示"意图
#   【改法】整数/浮点秒取max(int(float(_ra)),1); 否则尝试email.utils.parsedate_to_datetime解析HTTP-date(距当前秒数), 解析失败静默回落指数退避; time模块已有顶层导入
# 2026-08-13 - 小欧 - 三堂会审复核修复方法(老陈要求): HTTP-date分支time.mktime(_dt.timetuple())丢弃时区,
#   按本地时区解释UTC字段→东八区偏移8小时, 实测Retry-After正确3600秒被clamp成1秒(限流后狂重试);
#   改_dt.timestamp()(aware datetime直接给UTC epoch)与time.time()相减, 时区无关
# 2026-08-14 - 小欧 - llm 独立为 app 顶层能力层目录(services/llm→app/llm), 本文件 import 路径同步
# 2026-08-22 - 小欧 - model结构化归一报告v1.25: __init__ (model/api_base/provider 三参)→ llm_model: ModelRef
#   单结构承载(不留 self.model/self.provider/self.api_base 兼容别名); 内部16处自用点随改读 self.llm_model.*;
#   ChatResponse/StreamChunk 构造传参同步归一(chat_model/chunk_model)
# 2026-08-23 - 小欧 - 三轮三堂会审修复: 新增 reset_sdk()——L2 会话级整体换模后 _ensure_client 的 SDK 缓存
#   仍绑旧 api_base/model, 不重置则"记录身份与实际 HTTP 连接不一致"(编排层换模/还原两处已随调)
# 2026-08-23 - 小欧 - 修复回归bug: _ensure_client 调 create_llm_client 仍传 provider/model 旧签名,
#   致 create_llm_client() got an unexpected keyword argument 'provider' TypeError(93dc95bc4 提交漏改此调用点);
#   改为传 llm_model=self.llm_model(ModelRef), base_url 由 LLMClient.__init__ 从 llm_model.api_base 派生
# 2026-08-23 - 小欧 - 落盘文件A/B 实施: request_stream 工具调用聚合处
#   tool_calls_list 条目加 params_raw_str=args_str(:309 原始 arguments 串)——文件A「LLM 原始参数」权威源,
#   无论是否走截断修复分支 raw 都以它为准; 下游经 llm_stream/_build_call_list 两跳透传至落盘闭包
# 2026-09-01 - 小欧 - L2 会话级切跨 provider 模型修复: snapshot 增可选 api_key/extra_body_params/context_limit
#   三参注入——L2 覆盖 provider(如 sensenova) 时, 快照必须携带"目标 provider"的 api_base/api_key/model_params,
#   否则沿用全局默认 provider(agnes) 会走错端点、用错 key、丢 reasoning_effort/context_limit(503/AgnesAI_error
#   病根)。三参缺省 None 时回退 self, 快照不重复合并(个性参数权威合并仍由 __init__ 兜底 enable_thinking:True)
# 2026-09-02 - 小欧 - 设计文档v1.21落码(工具结果显示与taskinfo显示分析与设计-小欧-2026-09-01.md):
#   L1 重试分支(:414 logger后、sleep前) yield StreamChunk(retry_notice/retry_attempt/retry_total)——实时重试事件透出,
#   llm_stream 消费转 ("meta",retrying) → react_cycle 转 MetaStep → 前端第一行位置2🔁; 不设 stream_error 不触发读方 break
# 2026-09-08 - 小欧 - 修复: L1 retry_notice 空串被真值判定静默丢弃(前端永不收重试通知)。
#   根因: asyncio 读超时抛无参 TimeoutError() → httpcore/httpx map_exceptions 逐层包装 → httpx.ReadTimeout(""),
#   str(e)==""→llm_call.py:93 真值判定丢弃。修复: retry_notice=str(e) or type(e).__name__ 兜底为类型名;
#   日志行同改 {str(e) or type(e).__name__}。回归单测: tests/test_llm_retry_visibility.py。
# 2026-09-17 - 小欧 - 修改1/修改3用户可见文案通顺化: 429配额专支改"模型接口调用配额已用尽（HTTP 429），请稍后重试或升级配额";
#   tool_calls全失败改"模型返回的所有工具调用（tool_calls）参数均解析失败"; 重试/路由语义零改动 — 小欧-2026-09-17
# 2026-09-20 - 小欧 - 快照共享连接池与取消/停止检查组修复(无条件快照共享连接池 + 在飞响应/终态取消/OR停止检查,
#   test_tdd_41_46_bug_c_red.py 6红全转绿):
#   ①snapshot 构造期注入 shared_client(httpx 连接池引用), 快照复用全局连接池不 new;
#   ②request_stream 循环体顶部镜像 SDK 在飞响应到 _current_response, 供 cancel 直达HTTP层强关;
#   ③cancel() 优先委托 SDK.cancel(), SDK 无 cancel(如FakeSDK)回落关闭镜像响应;
#   ④reset_cancel() 只清 _current_response、绝不清 _cancelled(取消=终态语义, 根治降级前清取消吞取消);
#   ⑤set_stop_check 累积去重入 _stop_checks + 同步 _stop_check 兼容既有直接赋值,
#     _check_stop OR 迭代全部 stop_check —— 多任务共享单例/同快照多次注入时不再被后注册覆盖串号。
#     compliance: SRP/KISS-DIRECT/禁止backward
# 2026-09-20 小欧 三堂会审修复: ①request_stream循环体_current_response fallback赋SDK对象致cancel对错误对象调aclose; ②reset_cancel后cancelled检查跳过无效HTTP请求(防竞态取消丢失)
# 2026-09-22 小欧 别名漏改修复: line86 import已更名DEFAULT_READ_TIMEOUT as _D_READ_TIMEOUT, __init__默认值仍用旧名致import期NameError(worker秒崩8000无响应); 改用_D_READ_TIMEOUT, 语义零改动
# 2026-09-22 小欧 - constants.py 配置化迁移：import 改别名 + temperature/max_tokens/timeout 改读 tuning 配置
# 2026-09-22 小欧 - max_retries/timeout 配置化：
#   ① __init__ 加 max_retries:Optional[int]=None + 三层回落（Provider>tuning.llm.stream_max_retries>常量3）→ self.max_retries；
#   ② timeout 判断 truthiness 改 is not None——0 是合法值（极短超时）不再被当 falsy 跳过跳 tuning；
#   ③ snapshot() 透传 max_retries=self.max_retries（快照跨 provider 不丢定制值）；
#   ④ request_stream 用 self.max_retries（删除 _D_STREAM_MAX_RETRIES 直读，运行时真正消费配置值）。
# 2026-09-23 小欧 - LLM补充采样参数: ①__init__签名加 top_p/frequency_penalty/presence_penalty 三参; ②兜底读键由 tuning.llm.* 改 llm.sampling.*; ③request/request_stream 两处调用点透传三参; ④snapshot 必须同步加三参透传
# 2026-09-23 小欧 - stream_options 开关化: 删 _D_STREAM_OPTIONS 常量直读, 改读 tuning.llm.stream_options.include_usage 布尔组 {"include_usage": bool}（textarea 改 bool 开关）
# 2026-09-23 小欧 - wiring假保存修复: request_stream 流总硬超时 3 处改读 tuning.llm_net.stream_total_timeout 兜底常量（此前设置页可改实际不生效）
# 2026-09-25 小欧 - ConnectionScope连接池统一所有者: ①新增 ensure_client_pool()(建池+relinquish移交+返回client); ②__init__/snapshot 增 client_lease 参数(与 shared_client 成对), close() 改三分支(共享归还lease/独占aclose/单例no-op), 删 _owns_client 跨层判据; ③删 snap._is_snapshot 死判据(runner 无条件 close); ④删除零调用的 reset_sdk(裸置None泄漏独占池, YAGNI)
# 2026-10-05 小欧 - 修复5fe9ecc76引入的取消倒退(用户实测: 取消后非流式/流式L1退避睡眠不可中断, agent空转3+9+27+81≈120s致SSE断流104, 取消final推不出去)。改动: ①新增_cancel_event + _cancel_signal()(绕过__init__的测试兜底); ②cancel()置位该事件; ③两处L1退避 sleep(非流式:342/流式:532)改为 wait_for(_cancel_signal().wait(), timeout) 可中断式等待, 超时继续重试, 被唤醒立即返取消; ④两处retry循环顶部+except块入口均先查self._cancelled再决定退避, 取消引发的连接错误不再当"可重试"退避; ⑤request/request_stream入口复位_cancel_event。验证: tests/test_llm_retry_visibility.py 10项+tests/test_7_02_pause_stops_llm.py+test_rate_limit_llm_stream_fix.py 15项全过; 取消在退避窗口内可终止生成器(实测即返取消chunk) — 小欧-2026-10-05
# 2026-10-10 小欧 - thinking 全局可配接线: 删 DEFAULT_EXTRA_BODY_PARAMS 常量(enable_thinking 改读全局键
#   llm.sampling.enable_thinking，通用 Tab 可配，默认 True 由 __init__ 内联兜底，全仓已无该常量引用);
#   __init__ 合并改三层=全局键作底 → extra_body_params(模型级)覆盖 → chat_template_kwargs 深合并;
#   缺省值与改前一致(开关True/深度medium)，模型级配置不受影响 — 小欧-2026-10-10
# 2026-10-28 小欧 429限流重试精细化(缓刑vs打死二级判据落地):
#   ①request_stream 429重试耗尽出口按细分给准确文案——QUOTA_EXCEEDED(配额/余额耗尽,打死)给"配额已用尽";
#     RATE_LIMIT(瞬态限流,缓刑可重试)给"模型限流请稍后再试", 不再一刀切误报"配额用尽";
#   ②_retry_wait_seconds 缺省 Retry-After 时 429 退避改 3^n 封顶 RETRY_BACKOFF_CAP(120,用户裁定统一)+±20%抖动(防并发撞限流窗口);
#     非429保持原3^n; 新增 random 导入; RATE_LIMIT_* 参数自 app.constants — 小欧-2026-10-28
# 2026-10-28 小欧 三堂会审复核: _retry_wait_seconds 首行裸魔法数3→_D_RATE_BASE 常量引用(DRY消魔数, 与429分支同基数);
#   常量改通用名 RETRY_BACKOFF_BASE/CAP(L2 llm_call:283 裸30 合并共用) — 小欧-2026-10-28
# 2026-10-29 小欧 重试事件文案统一: ①L1重试事件透传retry_wait/retry_error_type(等N秒+异常类名);
#   ②429重试耗尽出口文案去HTTP前缀("模型限流（429）"/"模型配额/余额已用尽（429）"); 重试判定/退避逻辑零改动 — 小欧-2026-10-29
# 2026-10-29 小欧 修"快照丢 provider 定制值"遗留(场景齐全, 老陈三堂会审): snapshot 增 max_retries/timeout/max_tokens/
#   temperature/top_p/frequency_penalty/presence_penalty/seed + inherit_missing 参数——跨 provider(inherit_missing=False)
#   未配项回落默认, 同 provider/无覆盖(True)沿用 self(兼容); resolver 跨 provider 传目标 provider 全量参数
#   (sensenova=4/200, max_tokens 经 _resolve_max_tokens); 原快照固定沿用全局 agnes=3/120 致会话切 sensenova 后
#   重试次数仍显 3、超时误用 120(老陈实测 max_retries=4 不生效)。 小欧-2026-10-29
# 2026-10-29 小欧 KISS 审查(老陈裁定全部修复): ①snapshot 提取 _inherit 静态方法收敛 10 处同模式三元(DRY);
#   ②extra_body_params/context_limit 统一走 inherit_missing(原"if is not None else self"未走 inherit,
#   跨 provider 未配时仍沿用全局 agnes 的 extra_body_params, 违反"没设置的没有"——已修)。 小欧-2026-10-29
# 2026-10-30 小欧 - request_stream 调用前取消裸 return 修复(北京老陈实测: 重试中取消等约2分钟、无 cancel 终态):
#   原 `if self._cancelled: return` 不产 chunk, 上层 call_llm_stream 把零 chunk 当空 answer, agent 层按空响应
#   重试后才收尾, 期间前端无任何取消反馈。改为 yield create_cancelled_chunk(stream_error_type="cancelled"),
#   经 llm_call stream_error 分支转 error_type=cancelled → handle_answer 产 final(cancelled)。 小欧-2026-10-30
# 2026-10-31 小欧 - 注释订正(北京老陈指正): 第一行动态状态位是位置2, 原注释序号写错(2026-09-17 重排前是第4位), 全文统一为"位置2" — 小欧-2026-10-31
# 2026-11-01 小欧 - 键名统一: 构造参数/实例属性/snapshot 参数 context_limit → context_length
#   (与厂商通用键 model_meta.context_length 同名同义, 消我方自造名) — 小欧-2026-11-01
# 2026-11-03 小欧 - [Retry][L1] 重试日志 WARNING→INFO(重试属自愈流程, 非故障) — 小欧-2026-11-03
# 2026-11-04 小欧 - 删未使用的 typing.Any(死导入) — 小欧-2026-11-04
# 2026-11-08 小欧 429两态设计落码: ①L1重试分支 429+Retry-After 时 yield pause 帧(前端倒计时,可中断); ②429耗尽出口标记冷却注册表(D态,key=provider+model) + 文案限额/限速中文后缀
# 2026-11-08 小欧: L1重试事件增 retry_kind 标签(429·延时=有Retry-After契约等待/429·限速=自适应退避, 限额不可重试走终态文案) — 小欧-2026-11-08
# 2026-11-08 小欧: 回滚非流式 request() 429 冷却标记——该路径当前无消费方(agent 主链全走 request_stream), YAGNI — 小欧-2026-11-08
# 2026-11-10 小欧 配置级默认参数摘除契约(RFC 7396 null-delete同语义): opencli经网关上游严格校验拒收chat_template_kwargs(beam-free 400 unsupported_parameter),
#   撤provider硬编码if改合并层认model_params.<model>.<键>显式null/false=移除该默认键, 摘除声明随config走, 代码零模型名 — 小欧-2026-11-10
# 2026-11-10 小欧 - 摘除契约通用化: 单键if改遍历merged_params循环摘除(is None or is False判别, 规避0==False误摘数值0),
#   reasoning_effort等任一默认键显式null/false均可摘(原只摘chat_template_kwargs一个键, 声明通用实现半成品)
# 2026-12-10 小欧 - _parse_sse_data透传 reasoning_item(s) 独立帧(StreamChunk.reasoning_items, 空正文不进显示通道; 供llm_call累积落历史回放) — 小欧-2026-12-10
# 2026-12-11 小欧 - 全局缺省与模型个性分层停发: Responses 端点模型在无个性覆盖时不再注入全局 reasoning_effort/temperature/top_p(停发发生在合并层、来源在此可辨), 有个性值照常进入请求体; 个性值="default"(含 reasoning.effort="default")按缺省哨兵摘除该键(不选变体不覆盖, 对齐 opencode variant="default"→undefined) — 小欧 2026-12-11
# 2026-12-11 小欧 - 推理档位字符串大小写归一: 合并层对全局与个性 reasoning_effort(含 reasoning.effort)做 strip+lower 后再比哨兵/出网(上游枚举严格小写, 手改配置大小写写错自动纠正; temperature/top_p 的 default 哨兵判定同口径大小写不敏感) — 小欧 2026-12-11
# 2026-12-12 小欧 - 哨兵谓词改调适配基类单源 is_default_sentinel(空串并入, 本地内联删除); snapshot docstring 明示跨端点须传 inherit_missing=False(默认值不变, 同模型调用方依赖默认沿用) — 小欧-2026-12-12
# 2026-12-21 小欧 - context_length 构造兜底: 入参 None 时回落 llm.context_length_default/DEFAULT_CONTEXT_LENGTH, 保证主链与子智能体裁剪窗口恒有值(此前直构实例可为 None 致消费方守卫跳过赋值恒用构造默认) — 小欧 2026-12-21
# 2026-12-21 19:51:02 小欧 - ruff I001 修复: is_default_sentinel 导入归位到 app.llm.adapters 之后, 零逻辑变化
"""
LLM 核心模块 — BaseAIService

重构: 删除mixin继承, 统一为request/request_stream/chat + mode参数 - 小沈 2026-06-09
FC-only: tool_calls原生yield,不走JSON roundtrip - 小沈 2026-06-12
清理: 删除死代码_is_rate_limit_status(无调用方,限流由SystemErrorClassifier覆盖) - 小欧 2026-07-14
"""

import asyncio
import json as _json
import random  # 2026-10-28 小欧: 429 退避抖动(±jitter)防并发撞限流窗口
import time
from typing import (  # 2026-11-04 小欧: 删未使用的 Any(死导入) — 小欧-2026-11-04
    AsyncGenerator,
    Callable,
    Dict,
    List,
    Optional,
)

import httpx

from app.config import get_config
from app.constants import DEFAULT_CONTEXT_LENGTH as _D_CONTEXT_LENGTH
from app.constants import DEFAULT_READ_TIMEOUT as _D_READ_TIMEOUT  # 重试退避参数 — 小欧 2026-10-28
from app.constants import LLM_MAX_TOKENS as _D_MAX_TOKENS
from app.constants import LLM_STREAM_MAX_RETRIES as _D_STREAM_MAX_RETRIES
from app.constants import LLM_TEMPERATURE as _D_TEMPERATURE
from app.constants import RATE_LIMIT_BACKOFF_JITTER as _D_RATE_JITTER
from app.constants import RETRY_BACKOFF_BASE as _D_RATE_BASE
from app.constants import RETRY_BACKOFF_CAP as _D_RATE_CAP
from app.constants import STREAM_TOTAL_TIMEOUT as _D_STREAM_TOTAL_TIMEOUT
from app.db.models.chat_models import ModelRef  # 归一: 模型身份唯一结构 — 小欧 2026-08-22
from app.llm.adapters import (
    get_provider_adapter,  # 端点判定唯一来源(Responses 原生模型识别) — 小欧 2026-12-11
)
from app.llm.adapters.base import (
    is_default_sentinel,  # 2026-12-12 小欧 - 哨兵判定单源(空串并入), 本模块不再自写谓词
)
from app.llm.client_sdk import (  # client_lease 注解 — 小欧-2026-09-25
    SharedClientLease,
    create_llm_client,
)

# 注: LLM_*/FC_*/TOOL_CACHE_TTL 已集中迁移至 app.constants(2026-07-14 小欧)
from app.llm.core import (
    ChatResponse,
    LLMResponseError,
    StreamChunk,
    _resolve_exception,
    create_cancelled_chunk,
)
from app.llm.error_classifier import (  # SystemErrorCategory — 小欧 2026-10-28
    SystemErrorCategory,
    SystemErrorClassifier,
)
from app.llm.reasoning import extract_reasoning_from_chunk, extract_reasoning_from_message
from app.logger import logger
from app.utils.astream import (
    aclose_stream,  # 2026-10-08 小欧 - 提前退出时关上游 SDK 异步流(防连接池泄漏) — 小欧-2026-10-08
)
from app.utils.json_utils import _normalize_tool_params, _try_fix_incomplete_json, parse_json


class BaseAIService:
    """通用AI服务 — request/request_stream/chat — FC-only重构 2026-06-11 小沈"""

    def __init__(
        self,
        api_key: str,
        llm_model: ModelRef,
        timeout: int = _D_READ_TIMEOUT,
        max_retries: Optional[int] = None,  # None=未设，回落到tuning>常量 — 小欧
        max_tokens: Optional[int] = None,
        temperature: float = None,
        top_p: Optional[float] = None,  # 新增 — 小欧 2026-09-23
        frequency_penalty: Optional[float] = None,  # 新增 — 小欧 2026-09-23
        presence_penalty: Optional[float] = None,  # 新增 — 小欧 2026-09-23
        seed: Optional[int] = None,
        extra_body_params: Optional[Dict] = None,
        context_length: Optional[int] = None,
        shared_client: Optional["httpx.AsyncClient"] = None,  # C1: 共享连接池, 快照复用不 new(仅在 snapshot 构造时传)
        client_lease: Optional[SharedClientLease] = None,  # 与 shared_client 成对的池 lease, close() 归还 — 小欧-2026-09-25
    ):
        _extra = extra_body_params or {}  # 个性参数(模型级 model_params): 来源判定唯一入参 — 小欧 2026-12-11
        _is_resp = get_provider_adapter(getattr(llm_model, "provider", "") or "").endpoint_for(
            getattr(llm_model, "model", "") or "").endswith("/responses")  # 端点协议位唯一来源(适配器 endpoint_for) — 小欧 2026-12-11

        def _is_sentinel(v):
            return is_default_sentinel(v)  # 2026-12-12 小欧 - 单源谓词(空串合并): 空串档位不再漏网直达上游

        if _is_sentinel(temperature):
            temperature = None  # 缺省哨兵=不覆盖(opencode variant="default"→undefined), 数字参数不发送字符串值 — 小欧 2026-12-11
        if temperature is None and not (_is_resp and "temperature" not in _extra):
            # 无个性覆盖的 Responses 模型全局温度停发(合并层停发, 不再到适配器才一律丢弃); Chat 模型与有个性值模型保持原全局回落 — 小欧 2026-12-11
            temperature = get_config().get("llm.sampling.temperature", _D_TEMPERATURE)  # tuning.llm.temperature → llm.sampling.temperature — 小欧 2026-09-23
        if "temperature" in _extra and (_extra["temperature"] is None or _extra["temperature"] is False
                                        or _is_sentinel(_extra["temperature"])):
            temperature = None  # 个性摘除值(null/false/default)压过全局回落: 构造器值清零(请求体同名键已在合并层摘除, 防全局值经构造器参数残留发出) — 小欧 2026-12-11
        if _is_sentinel(temperature):
            temperature = None  # 全局回落值同过哨兵门(手改 llm.sampling.temperature="default" 时不把字符串发上网) — 小欧 2026-12-11
        self.api_key = api_key
        self.llm_model = llm_model   # 归一唯一模型身份结构(provider+model+api_base) — 小欧 2026-08-22
        self.max_tokens = max_tokens if max_tokens is not None else get_config().get("llm.sampling.max_tokens", _D_MAX_TOKENS)  # 同上迁移 — 小欧 2026-09-23
        self.temperature = temperature
        # ✅ 仿 max_tokens 分支（L120）— 小欧 2026-09-23
        if _is_sentinel(top_p):
            top_p = None  # 缺省哨兵=不覆盖, 同 temperature 口径 — 小欧 2026-12-11
        if top_p is None and not (_is_resp and "top_p" not in _extra):
            top_p = get_config().get("llm.sampling.top_p", 1.0)  # 全局回落仅 Chat 模型与有个性值模型(Responses 无个性停发) — 小欧 2026-12-11
        if "top_p" in _extra and (_extra["top_p"] is None or _extra["top_p"] is False
                                  or _is_sentinel(_extra["top_p"])):
            top_p = None  # 个性摘除值(null/false/default)压过全局回落, 同 temperature 口径 — 小欧 2026-12-11
        if _is_sentinel(top_p):
            top_p = None  # 全局回落值同过哨兵门, 同 temperature 口径 — 小欧 2026-12-11
        if frequency_penalty is None:
            frequency_penalty = get_config().get("llm.sampling.frequency_penalty", 0)
        if presence_penalty is None:
            presence_penalty = get_config().get("llm.sampling.presence_penalty", 0)
        self.top_p = top_p  # 已兜底全局后的定值
        self.frequency_penalty = frequency_penalty
        self.presence_penalty = presence_penalty
        self.seed = seed
# 默认开启 thinking 模式；配置文件传参可覆盖（如 chat_template_kwargs.enable_thinking: false 可关）— 小欧 2026-07-26
        # 2026-08-06 小欧 合并而非替换: 顶层键用户覆盖优先, chat_template_kwargs 层深合并保 enable_thinking:True 兜底
        # 2026-08-06 小欧 修复: 嵌套dict深拷贝, 避免与全局常量共享引用污染后续实例
        _think_default = get_config().get("llm.sampling.enable_thinking", True)
        _effort_default = get_config().get("llm.sampling.reasoning_effort", "medium")
        if isinstance(_effort_default, str):
            _effort_default = _effort_default.strip().lower()  # 全局档位大小写归一(上游枚举严格小写, 大写手改自动纠正) — 小欧 2026-12-11
        merged_params = {"chat_template_kwargs": {"enable_thinking": _think_default}}
        # 全局推理深度仅 Chat 模型注入; Responses 模型一律不注入(有个性值由下方 update 覆盖进入、无个性走上游缺省档); 全局值="default" 同为缺省哨兵不注入 — 小欧 2026-12-11
        if _effort_default and _effort_default != "default" and not _is_resp:
            merged_params["reasoning_effort"] = _effort_default
        if extra_body_params:
            merged_params.update(extra_body_params)
            default_ctk = {"enable_thinking": _think_default}
            user_ctk = extra_body_params.get("chat_template_kwargs")
            if isinstance(user_ctk, dict) and default_ctk:
                merged_params["chat_template_kwargs"] = {**default_ctk, **user_ctk}
            # 配置级默认参数摘除契约(RFC 7396 null-delete同语义): 任一默认键显式null/false=从请求体移除该键, 详见公用函数清单FUNCTIONS.md — 小欧 2026-11-10
            # 判别用 is None or is False(非 in (None, False)): 0==False 会把数值0误摘 — 小欧-2026-11-10
            _drop = [k for k, v in merged_params.items() if v is None or v is False]
            for _k in _drop:
                merged_params.pop(_k, None)
            # 个性档位大小写归一先行(哨兵判定受益): reasoning_effort 与 reasoning.effort 做 strip+lower, 嵌套字典复制后改不污染调用方 — 小欧 2026-12-11
            _raw_eff = merged_params.get("reasoning_effort")
            if isinstance(_raw_eff, str):
                merged_params["reasoning_effort"] = _raw_eff.strip().lower()
            _rsn = merged_params.get("reasoning")
            if isinstance(_rsn, dict) and isinstance(_rsn.get("effort"), str):
                merged_params["reasoning"] = {**_rsn, "effort": _rsn["effort"].strip().lower()}
                _rsn = merged_params["reasoning"]
            # 个性缺省哨兵摘除(对齐 opencode variant="default"→undefined): 个性 reasoning_effort/temperature/top_p="default" 或 reasoning.effort="default" 时整键移除, 不向任何端点发送字面量 — 小欧 2026-12-11
            for _dk in ("reasoning_effort", "temperature", "top_p"):
                if _is_sentinel(merged_params.get(_dk)):
                    merged_params.pop(_dk, None)
            if isinstance(_rsn, dict) and _is_sentinel(_rsn.get("effort")):
                merged_params.pop("reasoning", None)
        self.extra_body_params = merged_params
        self.context_length = context_length if context_length is not None else (get_config().get("llm.context_length_default", _D_CONTEXT_LENGTH) or _D_CONTEXT_LENGTH)  # 2026-12-21 小欧 - None 兜底全局默认, 与 parse_model_params 窗口尾部同源 — 小欧 2026-12-21
        self._llm_sdk = None
        self._shared_client = shared_client  # 2026-09-20 小欧 C1: 构造期定论, 杜绝"先建独占池再注入"竞态 — 小欧-2026-09-20
        self._client_lease = client_lease   # 共享池 lease(close 时归还, 归零由 ConnectionScope 关) — 小欧-2026-09-25
        try:
            timeout_value = float(timeout) if timeout is not None else float(get_config().get("tuning.llm_net.read_timeout", _D_READ_TIMEOUT))  # is not None，0合法不被truthiness跳过
        except (ValueError, TypeError):
            timeout_value = float(get_config().get("tuning.llm_net.read_timeout", _D_READ_TIMEOUT))
        self.timeout = int(timeout_value)
        # max_retries三层回落：Provider值 > tuning配置 > 常量（小欧）
        if max_retries is not None:
            self.max_retries = max_retries
        else:
            self.max_retries = int(get_config().get("tuning.llm.stream_max_retries", _D_STREAM_MAX_RETRIES))
        self._cancelled = False
        self._cancel_event = asyncio.Event()  # 2026-10-05 小欧: 取消唤醒信号。退避用 _cancel_event 中断式等待而非裸 sleep(见 5fe9ecc76 倒退修复)
        self._current_response: Optional[httpx.Response] = None
        self._stop_check: Optional[Callable] = None
        self._stop_checks: list = []  # 小欧 2026-09-20: stop_check 累积去重列表, 防多任务共享单例时后注册任务覆盖前者(串号) — 小欧-2026-09-20

    def _ensure_client(self):
        if self._llm_sdk is None:
            # 归一(小欧 2026-08-23): create_llm_client 入参已改 llm_model: ModelRef,
            # 不再接受 provider/model 拆包; base_url 由 LLMClient.__init__ 从 llm_model.api_base 派生
            self._llm_sdk = create_llm_client(
                llm_model=self.llm_model,
                api_key=self.api_key,
                timeout=self.timeout,
                shared_client=self._shared_client,  # 2026-09-20 小欧 C1: 快照构造期已定共享地址 — 小欧-2026-09-20
            )

    def ensure_client_pool(self) -> "httpx.AsyncClient":
        """建池 + 所有权移交(幂等), 返回底层共享 httpx 客户端 — 小欧 2026-09-25
        ConnectionScope.ensure_pool 唯一调用点: 首次 create_llm_client(独占池) → relinquish_ownership
        (保留使用引用不关池) → 池生命周期交 ConnectionScope 引用计数; 重复调用直接复用已建池。"""
        self._ensure_client()
        self._llm_sdk.relinquish_ownership()   # 幂等: 已移交再调无害
        self._shared_client = self._llm_sdk.client
        return self._shared_client

    @staticmethod
    def _inherit(cur, new, flag):
        """snapshot 参数继承(DRY 收敛 10 处同模式三元) — 小欧 2026-10-29
        flag=True(同 provider/无覆盖): new 为 None 则沿用 cur(兼容, 零退化);
        flag=False(跨 provider): 一律用 new, 未配(None)回落默认, 绝不沿用 cur(老陈"没设置的没有")。
        """
        return cur if (new is None and flag) else new

    def snapshot(self, model_ref: Optional[ModelRef] = None,
                 api_key: Optional[str] = None,
                 extra_body_params: Optional[Dict] = None,
                 context_length: Optional[int] = None,
                 shared_client: Optional["httpx.AsyncClient"] = None,
                 client_lease: Optional[SharedClientLease] = None,
                 max_retries: Optional[int] = None,
                 timeout: Optional[int] = None,
                 max_tokens: Optional[int] = None,
                 temperature: Optional[float] = None,
                 top_p: Optional[float] = None,
                 frequency_penalty: Optional[float] = None,
                 presence_penalty: Optional[float] = None,
                 seed: Optional[int] = None,
                 inherit_missing: bool = True) -> "BaseAIService":  # 2026-10-29 小欧: 加 max_retries/timeout 及全量参数覆盖; inherit_missing=False(跨 provider)未配项回落默认, True(同 provider/无覆盖)沿用 self
        """构造本实例的独立副本(携带 model_ref 或当前模型), 与进程级共享单例解耦 — 小沈 2026-08-29
        病根修复: sessionModel 覆盖此前直接改进程单例 llm_model + reset_sdk(全局副作用), 单例还原时序竞态
        导致"断连时后台任务误用旧模型"与"后续无覆盖会话串用错误模型"两类退化。改为后台任务/会话持有自身
        模型快照, 共享单例恒定全局默认不再被污染, 彻底根除该竞态。小欧 2026-09-25: _is_snapshot
        标记消亡(runner 无条件 close, 判据在 close 三分支内); 共享快照经 client_lease 归还池引用。
        L2 切跨 provider 模型(2026-09-01 小欧): 快照必须携带"目标 provider"的 api_key 与
        个性参数(model_params/context_length), 否则沿用全局默认 provider(agnes) 会走错端点、
        用错 key、丢 reasoning_effort/context_length(api_base/api_key/model_params 缺一不可)。
        extra_body_params 由 __init__ 权威合并(顶层键用户优先, chat_template_kwargs 深合并,
        保 enable_thinking:True 兜底), 此处仅直传不重复合并(DRY+KISS-DIRECT)。
        跨端点换模型必须传 inherit_missing=False(小欧 2026-12-12): 默认 True 会把源实例已合并的
        全局值重解释为目标模型个性值; 现行跨端点调用方(resolver/子代理)均已显式传 False。"""
        snap = BaseAIService(
            # 2026-10-31 - 小欧 - 原为 `api_key or self.api_key`: 空串被 or 成 self 的 key, 于是
            #   "目标 provider 没填 key"会静默拿全局默认 provider 的 key 去打别人的端点(凭据泄漏)。
            #   改为仅 None 表示"沿用本代 key", "" 表示"明确不带鉴权头"(交由适配层不发 Authorization)。
            api_key=api_key if api_key is not None else self.api_key,
            llm_model=model_ref if model_ref is not None else self.llm_model,
            timeout=self._inherit(self.timeout, timeout, inherit_missing),
            max_retries=self._inherit(self.max_retries, max_retries, inherit_missing),
            max_tokens=self._inherit(self.max_tokens, max_tokens, inherit_missing),
            temperature=self._inherit(self.temperature, temperature, inherit_missing),
            top_p=self._inherit(self.top_p, top_p, inherit_missing),
            frequency_penalty=self._inherit(self.frequency_penalty, frequency_penalty, inherit_missing),
            presence_penalty=self._inherit(self.presence_penalty, presence_penalty, inherit_missing),
            seed=self._inherit(self.seed, seed, inherit_missing),
            extra_body_params=self._inherit(self.extra_body_params, extra_body_params, inherit_missing),
            context_length=self._inherit(self.context_length, context_length, inherit_missing),
            shared_client=shared_client,  # C1: 共享与否由调用方(resolver)按 provider 判据定, 构造期定论
            client_lease=client_lease,  # 与 shared_client 成对: 同 provider 快照接管池 lease — 小欧-2026-09-25
        )
        logger.info(f"[BaseAIService.snapshot] 构造独立客户端快照: model={snap.llm_model.model}, provider={snap.llm_model.provider}")
        return snap

    async def cancel(self):
        logger.info(f"[BaseAIService.cancel] 正在强制取消请求, model={self.llm_model.model}")
        self._cancelled = True
        self._cancel_signal().set()  # 2026-10-05 小欧: 唤醒正在退避中的 retry 睡眠, 让 cancel 立即生效(防粗暴先关连接后才空转5次退避)
        # 小欧 2026-09-20: 优先委托 SDK 直达HTTP层强关(LLMClient.cancel), SDK 无 cancel 时回落关闭镜像响应
        _sdk_cancel = getattr(self._llm_sdk, "cancel", None)
        if _sdk_cancel is not None and callable(_sdk_cancel):
            try:
                await _sdk_cancel()
                logger.info("[BaseAIService.cancel] 已委托 SDK 强制取消在飞流")
                return
            except Exception as e:
                logger.error(f"[BaseAIService.cancel] SDK cancel 失败, 回落关闭镜像响应: {e}")
        if self._current_response:
            try:
                if hasattr(self._current_response, 'aclose'):
                    await self._current_response.aclose()
                else:
                    _cl = self._current_response.close()
                    if asyncio.iscoroutine(_cl):
                        await _cl
                logger.info("[BaseAIService.cancel] HTTP响应已强制关闭")
            except Exception as e:
                logger.error(f"[BaseAIService.cancel] 关闭响应失败: {e}")

    def reset_cancel(self):
        # 小欧 2026-09-20: 只清 _current_response 镜像, 绝不清 _cancelled ——
        # 取消是终态语义, reset_cancel 不得吃掉取消标志(病根: fallback 前清取消致已取消任务继续降级请求)
        self._current_response = None

    def _cancel_signal(self) -> asyncio.Event:
        """2026-10-05 小欧: 取消唤醒信号。__init__ 时创建, 但测试中 BaseAIService 可用
        __new__ 绕过 __init__(见 tests/test_llm_retry_visibility.py::_make_service),
        故这里容错兜底创建, 避免 AttributeError。"""
        ev = getattr(self, "_cancel_event", None)
        if ev is None:
            ev = asyncio.Event()
            self._cancel_event = ev
        return ev

    def set_stop_check(self, check_fn: Callable):
        """设置停止检查回调 — 由调用方注入，消除llm→task反向依赖 — 小沈 2026-06-17
        小欧 2026-09-20: 累积去重入 _stop_checks, 并同步最新到 _stop_check 兼容既有直接赋值调用 — 小欧-2026-09-20"""
        self._stop_check = check_fn
        if check_fn not in self._stop_checks:
            self._stop_checks.append(check_fn)

    async def _check_stop(self) -> bool:
        """检查是否应该停止 — 优先调用注入的回调，否则检查本地_cancelled — 小沈 2026-06-17
        小欧 2026-09-20: OR 迭代全部累积 stop_check, 任一返回 True 即停 ——
        多任务共享单例(或同快照多次注入)时不再被后注册覆盖串号; 双保险: _stop_check / _stop_checks 任一命中即停 — 小欧-2026-09-20"""
        _checks = list(self._stop_checks or [])
        if self._stop_check is not None and self._stop_check not in _checks:
            _checks.append(self._stop_check)
        for _fn in _checks:
            try:
                if _fn and await _fn():
                    return True
            except Exception as _e:
                logger.warning(f"[_check_stop] stop_check 执行异常: {_e}")
        return self._cancelled


    def _create_stream_error_chunk(self, e: Exception) -> StreamChunk:
        msg, err_type = _resolve_exception(e)
        if err_type == "unknown":
            logger.warning(f"[{type(e).__name__}] 未分类异常: {e}")
        return StreamChunk(content="", chunk_model=self.llm_model, is_done=True, stream_error=msg, stream_error_type=err_type)

    async def request(
        self,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        tool_choice: str = "auto",
    ) -> ChatResponse:
        """非流式请求 — FC-only: 无mode参数 — 小沈 2026-06-11

        2026-09-30 小欧 补 L1 重试(修真 bug): 原实现单次 try, 任何异常一次即 return error= ——
        而 429/5xx 属瞬时故障, 一次失败就把整个 Agent 判死。实测 PAR-05 五会话并发顶穿免费额度
        速率限制(供应商:"您已达到免费用户的 API 速率限制"), 5 个会话各自"调用#3 → 429 → FAILED",
        零重试, 整片失败; 且 client_sdk 那句"可重试, base_service将重试"对非流式是**假承诺**。
        现与 request_stream 共用 _should_retry + _retry_wait_seconds(Retry-After/指数退避), 两路径同口径(DRY)。
        对外契约不变: 仍返回 ChatResponse(重试用尽后 error=str(e)), 不改为抛异常。
        """
        self._ensure_client()
        if self._cancelled:  # 2026-10-05 小欧: 取消是终态, 新请求前已置取消则直接终止(与流式同口径)
            logger.info("[request] 已标记cancelled, 跳过非流式请求")
            return ChatResponse(content="", chat_model=self.llm_model, error="cancelled")
        self._cancel_signal().clear()  # 2026-10-05 小欧: 新非流式调用开始, 复位唤醒信号
        retry_count = 0
        while True:
            if self._cancelled:  # 2026-10-05 小欧: 顶部短路(与流式同口径)
                logger.info("[request] 取消检查: 已标记cancelled, 终止重试循环")
                return ChatResponse(content="", chat_model=self.llm_model, error="cancelled")
            try:
                response = await self._llm_sdk.request(
                    messages=messages,
                    tools=tools,
                    tool_choice=tool_choice,
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                    top_p=self.top_p,  # 新增 — 小欧 2026-09-23
                    frequency_penalty=self.frequency_penalty,  # 新增 — 小欧 2026-09-23
                    presence_penalty=self.presence_penalty,  # 新增 — 小欧 2026-09-23
                    seed=self.seed,
                    extra_body=self.extra_body_params,
                )
                choices = response.get("choices", [])
                if not choices:
                    return ChatResponse(content="", chat_model=self.llm_model, error="无响应")

                msg = choices[0].get("message", {})
                content = msg.get("content", "") or ""
                tool_calls = msg.get("tool_calls", [])

                reasoning = extract_reasoning_from_message(msg) or ""

                return ChatResponse(
                    content=content,
                    chat_model=self.llm_model,
                    tool_calls=tool_calls,
                    reasoning=reasoning,
                )
            except Exception as e:
                if self._cancelled:  # 2026-10-05 小欧: cancel引发的错误直接返取消, 不当可重试退避(5fe9ecc76倒退修复)
                    logger.info("[request] 取消触发的错误即返取消, 不退避重试")
                    return ChatResponse(content="", chat_model=self.llm_model, error="cancelled")
                if self._should_retry(e) and retry_count < self.max_retries:
                    retry_count += 1
                    wait_time = self._retry_wait_seconds(e, retry_count)
                    logger.warning(
                        f"[Retry][L1] 非流式重试 {retry_count}/{self.max_retries}, "
                        f"等待{wait_time}秒, 错误: [{type(e).__name__}] {str(e) or type(e).__name__}"
                    )
                    # 2026-10-05 小欧: 退避改为可被 cancel 唤醒的等待(与流式同口径, 5fe9ecc76倒退修复)
                    try:
                        await asyncio.wait_for(self._cancel_signal().wait(), timeout=wait_time)
                    except asyncio.TimeoutError:
                        pass  # 退避时长到了, 继续重试
                    if self._cancelled:
                        logger.info("[request] 退避期间收到取消, 终止重试")
                        return ChatResponse(content="", chat_model=self.llm_model, error="cancelled")
                    continue
                # 2026-11-08 小欧: 非流式 request() 当前无消费方(agent 主链全走 request_stream), 429 终态不做冷却标记(YAGNI)
                return ChatResponse(content="", chat_model=self.llm_model, error=str(e))

    async def request_stream(
        self,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        tool_choice: str = "auto",
    ) -> AsyncGenerator[StreamChunk, None]:
        """流式请求 — FC-only: tool_calls原生yield,不走JSON roundtrip — 小沈 2026-06-12; 小健 2026-06-17 新增usage"""
        self.reset_cancel()
        # 修复(小欧 2026-09-20): reset_cancel不清_cancelled, 若已取消则直接返回, 跳过无效HTTP请求
        # 2026-10-30 小欧 缺陷修复: 原为裸 return(不产 chunk) — 上层 call_llm_stream 会把"零 chunk"
        #   当空 answer 返回, agent 层按空响应重试(用户实测等约2分钟后仍无 cancel 终态)。调用前检测到
        #   取消必须立即终止并产出取消帧: yield create_cancelled_chunk(stream_error_type="cancelled"),
        #   经 llm_call 的 stream_error 分支转 error_type=cancelled → handle_answer 产 final(cancelled)。
        if self._cancelled:
            logger.info("[request_stream] 已标记cancelled, 跳过流式请求")
            yield create_cancelled_chunk(self.llm_model)
            return
        self._cancel_signal().clear()  # 2026-10-05 小欧: 新流式调用开始, 复位唤醒信号(上次的cancel是给旧任务的)
        self._ensure_client()

        retry_count = 0
        max_retries = self.max_retries  # 消费 __init__ 三层回落后的值，删 _D_STREAM_MAX_RETRIES 硬编码读取 — 小欧 2026-09-22
        include_usage = get_config().get("tuning.llm.stream_options.include_usage", True)
        stream_options = {"include_usage": bool(include_usage)}
        _stream_total_timeout = int(get_config().get("tuning.llm_net.stream_total_timeout", _D_STREAM_TOTAL_TIMEOUT))  # 小欧 2026-09-23 wiring假保存修复

        # ======== 系统层HTTP请求重试（真正的重试逻辑）========
        # 同一个 LLM 调用（llm_call_count 不变），HTTP请求超时/断连时自动重新发送。
        # 与 Agent 层（react_cycle.py）的 RETRYING 机制无关，是两套独立机制。
        # Agent 层感知不到这里重试了几次。
        # retry_count=0,1,2,3 共4次机会，每次超时递增20s。
        while retry_count <= max_retries:
            if self._cancelled:  # 2026-10-05 小欧: 重试循环顶部短路, 取消不再继续发下一次请求(5fe9ecc76倒退修复)
                logger.info("[request_stream] 取消检查: 已标记cancelled, 终止重试循环")
                yield create_cancelled_chunk(self.llm_model)
                return
            effective_timeout = self.timeout + (retry_count + 1) * 20
            try:
                tool_call_accumulator = {}
                raw_data_buf: list = []
                usage_data = None
                _truncated = False  # 超时截断标记 — 小欧 2026-07-18
                tool_call_streaming_start = None
                deadline = time.monotonic() + _stream_total_timeout
                finish_reason = None  # 2026-07-19 小欧 新增: SSE最后chunk的finish_reason
                # 2026-10-08 小欧 - 先取引用再进 try: 本层 async for 有三处提前退出
                #   (取消 return / 总时长超时 break / tool_call参数流式超时 break), 每次都悬挂
                #   LLMClient.request_stream 生成器 → httpx 连接不归还池; 收尾见下方 finally — 小欧-2026-10-08
                _sdk_stream = self._llm_sdk.request_stream(
                    messages=messages,
                    tools=tools,
                    tool_choice=tool_choice,
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                    top_p=self.top_p,  # 新增 — 小欧 2026-09-23
                    frequency_penalty=self.frequency_penalty,  # 新增 — 小欧 2026-09-23
                    presence_penalty=self.presence_penalty,  # 新增 — 小欧 2026-09-23
                    seed=self.seed,
                    stream_options=stream_options,
                    request_timeout=effective_timeout,
                    extra_body=self.extra_body_params,
                )
                async for data_str in _sdk_stream:
                    # 小欧 2026-09-20: 循环体顶部镜像 SDK 在飞HTTP响应到 _current_response,
                    #   供 cancel() 强关(真实 LLMClient 流期间持有 httpx.Response) — 修复: None时直接None, 不回落SDK对象(防cancel对错误对象调aclose)
                    _sdk_resp = getattr(self._llm_sdk, "_current_response", None)
                    self._current_response = _sdk_resp
                    if await self._check_stop():
                        yield create_cancelled_chunk(self.llm_model)
                        return

                    # ② 总时长硬超时 — 2026-07-16 小欧
                    # httpx read timeout 是空闲超时(两字节间隙), 非总时长。
                    # LLM 持续流式返回 tool_call delta 时字节不断到达, read timeout 永不触发。
                    # 此处用 wall-clock deadline 做总时长保护, 超时 break→accumulator→截断修复。
                    if time.monotonic() > deadline:
                        logger.warning(f"[request_stream] 流调用总时长超时({_stream_total_timeout}s), 截断已累积数据")
                        _truncated = True  # 超时截断 — 小欧 2026-07-18
                        break

                    raw_data_buf.append(data_str)

                    usage_from_chunk = self._extract_usage(data_str)
                    if usage_from_chunk:
                        usage_data = usage_from_chunk

                    fr_from_chunk = self._extract_finish_reason(data_str)  # 2026-07-19 小欧
                    if fr_from_chunk:
                        finish_reason = fr_from_chunk

                    # 跨chunk聚合tool_calls — FC-only: 含id — 小沈 2026-06-11
                    # 回归修正(小欧 2026-07-18): OpenAI 流式协议里单个 tool_call 以「稳定 index」跨多个 delta 续传,
                    #   首 delta 带 name, 后续 delta 仅带 arguments(无 name)。须按 index【合并】进同一槽位,
                    #   原修复误把"arguments-only 续传"当"并行碰撞"而自增新槽位, 致 name 与 arguments 撕裂→解析失败→FC降级。
                    #   并行碰撞本意已由 _extract_tool_calls 的 index 字典去重, 此处直接合并即可, 不再自增。
                    tc_data = self._extract_tool_calls(data_str)
                    for idx, entry in tc_data.items():
                        if idx not in tool_call_accumulator:
                            tool_call_accumulator[idx] = {"id": None, "name": "", "arguments": ""}
                        _tc_id = entry.get("id")
                        _tc_name = entry.get("name")
                        _tc_args = entry.get("arguments")
                        if _tc_id:
                            tool_call_accumulator[idx]["id"] = _tc_id
                        if _tc_name:
                            tool_call_accumulator[idx]["name"] = _tc_name
                        if _tc_args:
                            tool_call_accumulator[idx]["arguments"] += _tc_args
                        # 修正(小欧 2026-07-18): 仅当整个 delta 完全为空(协议残余)才告警;
                        #   正常的参数续传(arguments-only, 无 name)属预期行为, 不再刷屏 warning。
                        if not (_tc_id or _tc_name or _tc_args):
                            logger.info(f"[BaseAIService] 收到完全为空的 tool_call delta, 跳过: idx={idx}, entry={entry}")  # 2026-11-03 小欧: 跳过即可, 降 INFO

                    # ③ tool_call流式超时（总时长的3/5）— 2026-07-16 小欧
                    # 工具参数(如 write content)可能极长(>10万字符), LLM 生成期间
                    # _parse_sse_data 对 tool_call delta 返回 None(静默跳过), Console 无输出。
                    # 此超时专卡 tool_call 参数流式阶段, 不误伤普通文本回答。
                    # 首次检测到 tool_call delta 时开始计时, 超时 break→accumulator→截断修复。
                    if tc_data and tool_call_streaming_start is None:
                        tool_call_streaming_start = time.monotonic()
                    if tool_call_streaming_start and (time.monotonic() - tool_call_streaming_start) > _stream_total_timeout * 3 // 5:
                        logger.warning(f"[request_stream] tool_call参数流式已持续{time.monotonic()-tool_call_streaming_start:.0f}s, 强制截断")
                        break

                    for chunk in self._parse_sse_data(data_str):  # generator — 小欧 2026-07-18
                        if chunk:
                            yield chunk

                # 流结束后，如有聚合的tool_calls，原生结构一次性yield — 小沈 2026-06-12
                complete_raw = "\n".join(raw_data_buf)
                # 过滤掉只有id无name的幽灵tool_call delta（LLM流式协议残余，非真实工具调用）— 小欧 2026-07-18
                tool_call_accumulator = {k: v for k, v in tool_call_accumulator.items() if v.get("name")}
                if tool_call_accumulator:
                    tool_calls_list = []
                    failed_parses = []  # 小欧 2026-06-25 收集解析失败的tool_call
                    for idx in sorted(tool_call_accumulator):
                        tc = tool_call_accumulator[idx]
                        if tc["name"]:
                            try:
                                args_str = tc["arguments"].strip() if tc["arguments"] else ""
                                if not args_str:
                                    failed_parses.append(tc["name"])
                                    continue
                                else:
                                    params = _normalize_tool_params(_json.loads(args_str))
                            except _json.JSONDecodeError as e:
                                logger.warning(f"[request_stream] tool_call '{tc['name']}' 参数JSON解析失败: {str(e)[:100]}, arguments前100字符: {args_str[:100]}")
                                fixed_params = _try_fix_incomplete_json(args_str)
                                if fixed_params is not None:
                                    logger.warning(f"[request_stream] 参数截断修复: tool_call '{tc['name']}' 参数JSON不完整, 已自动修复为 {_json.dumps(fixed_params, ensure_ascii=False)}")
                                    params = _normalize_tool_params(fixed_params)
                                    tc["_repair_warning"] = f"[Warning: LLM返回的'{tc['name']}' tool_call参数不完整(截断位置: {args_str[:20]}...),已自动修复为 {_json.dumps(params, ensure_ascii=False)}]"
                                else:
                                    failed_parses.append(tc["name"])
                                    continue
                            tool_calls_list.append({
                                "tool_name": tc["name"],
                                "tool_params": params,
                                "params_raw_str": args_str,      # LLM 原始 arguments 串(文件A) — 小欧 2026-08-23
                                "tool_call_id": tc.get("id"),
                                "_repair_warning": tc.get("_repair_warning", ""),
                                "tool_calls": [{
                                    "id": tc.get("id"),
                                    "type": "function",
                                    "function": {
                                        "name": tc["name"],
                                        # 落库 arguments 统一用已解析规范化后的 params(json.dumps), 而非原始流式串 —
                                        # 流式超时截断时原始串为非完整JSON, 落库后下一轮回传会触发LLM API参数校验失败; 以已解析/已修补的合法dict为准, 保证历史合法且工具结果保留 — 小欧 2026-07-17
                                        "arguments": _json.dumps(params, ensure_ascii=False)
                                    }
                                }]
                            })
                    # 小欧 2026-06-25: 所有tool_calls都解析失败 → LLMResponseError
                    if tool_call_accumulator and not tool_calls_list:
                        raise LLMResponseError(
                            message="模型返回的所有工具调用（tool_calls）参数均解析失败",
                            details={"failed_parses": failed_parses}
                        )
                    yield StreamChunk(content="", chunk_model=self.llm_model, is_done=False,
                                      tool_calls=tool_calls_list, raw_data=complete_raw)

                yield StreamChunk(content="", chunk_model=self.llm_model, is_done=True, raw_data=complete_raw, usage=usage_data, truncated=_truncated, finish_reason=finish_reason)  # 超时截断 — 小欧 2026-07-18; finish_reason — 2026-07-19 小欧
                return

            except LLMResponseError:
                raise  # 穿透给call_llm_with_fallback重试/降级 — 2026-06-26
            except Exception as e:
                if self._cancelled:  # 2026-10-05 小欧: cancel引发的连接错误不得当"可重试"退避(5fe9ecc76倒退修复)
                    logger.info("[request_stream] 取消触发的错误即返取消, 不退避重试")
                    yield create_cancelled_chunk(self.llm_model)
                    return
                if self._should_retry(e) and retry_count < max_retries:
                    retry_count += 1
                    wait_time = self._retry_wait_seconds(e, retry_count)   # 2026-09-30 小欧: 抽为共用静态方法(DRY)
                    logger.info(f"[Retry][L1] 重试 {retry_count}/{max_retries}, 等待{wait_time}秒, 错误: [{type(e).__name__}] {str(e) or type(e).__name__}")  # 2026-11-03 小欧: 重试属自愈流程, 降 INFO
                    # 2026-11-08 小欧(429两态设计): A 态——429+Retry-After 时 yield pause 帧(前端倒计时,可中断)
                    #   Retry-After 值已由 _retry_wait_seconds 解析进 wait_time; pause 帧只负责通知前端, 退避仍走下方可取消等待
                    _retry_kind = None
                    if isinstance(e, httpx.HTTPStatusError) and e.response.status_code == 429:
                        # 2026-11-08 小欧: 429重试事件分类标签——有Retry-After=429·延时(契约等待), 无=429·限速(自适应退避);
                        #   限额(quota)不可重试走不到本分支, 其标签在下方终态出口文案承载 — 小欧-2026-11-08
                        _retry_kind = "429·延时" if e.response.headers.get("Retry-After") else "429·限速"
                    if _retry_kind == "429·延时":
                        from app.llm.core import create_pause_chunk
                        yield create_pause_chunk(self.llm_model, wait_time)
                    # 小欧 2026-09-02: 实时重试透出 —— L1 重试前发通知, 经 llm_call 消费转 MetaStep(retrying) 发前端;
                    #   不设 stream_error 故不触发读方 break; retry_notice 带原始错误文本。
                    #   小欧 2026-09-08 修复: 实测生产日志 httpx.ReadTimeout 的 str(e) 恒为空串
                    #   (asyncio 超时抛无参 TimeoutError() → httpcore/httpx 逐层 map_exceptions 包装, 见 httpcore._exceptions._map/httpx._transports.default),
                    #   空串真值=假被 llm_call.py:93 丢弃 → 前端永不收 retrying。修复: str(e) or type(e).__name__ 兜底。
                    yield StreamChunk(
                        content="", chunk_model=self.llm_model, is_done=False,
                        retry_notice=str(e) or type(e).__name__, retry_attempt=retry_count, retry_total=max_retries,
                        retry_wait=wait_time, retry_error_type=type(e).__name__,  # 小欧 2026-10-29: 事件透传退避秒数+异常类名(统一文案)
                        retry_kind=_retry_kind,  # 小欧 2026-11-08: 429分类标签透传(429·延时/429·限速), 非429为None
                    )
                    # 2026-10-05 小欧: 退避改为可被 cancel 唤醒的等待 —— 取消立即唤醒, 不再空转满退避时长(5fe9ecc76倒退修复)
                    try:
                        await asyncio.wait_for(self._cancel_signal().wait(), timeout=wait_time)
                    except asyncio.TimeoutError:
                        pass  # 退避时长到了, 继续重试
                    if self._cancelled:
                        logger.info("[request_stream] 退避期间收到取消, 终止重试")
                        yield create_cancelled_chunk(self.llm_model)
                        return
                    continue
                else:
                    # 429 重试耗尽后出口: 按细分给准确文案(限流缓刑 vs 配额打死), 非一刀切"配额用尽" — 小欧 2026-07-17 / 2026-10-28
                    if isinstance(e, httpx.HTTPStatusError) and e.response.status_code == 429:
                        _cat = SystemErrorClassifier.classify_error(e)
                        # 2026-11-08 小欧(429两态设计): 429 耗尽标记冷却注册表(D 态)— key 用 provider+model(粒度防聚集)
                        from app.llm.model_cooldown import ModelCooldownRegistry
                        _mid = f"{self.llm_model.provider}/{self.llm_model.model}"
                        ModelCooldownRegistry.get().mark(_mid, is_quota=(_cat == SystemErrorCategory.QUOTA_EXCEEDED))
                        if _cat == SystemErrorCategory.QUOTA_EXCEEDED:
                            yield StreamChunk(
                                content="", chunk_model=self.llm_model, is_done=True,
                                stream_error="模型限额/余额已用尽（429·限额），请升级限额后重试",
                                stream_error_type="quota_exceeded",
                            )
                        else:
                            yield StreamChunk(
                                content="", chunk_model=self.llm_model, is_done=True,
                                stream_error="模型限流（429·限速），请稍后再试",
                                stream_error_type="rate_limit",
                            )
                        return
                    yield self._create_stream_error_chunk(e)
                    return
            finally:
                # 2026-10-08 小欧 - 每次尝试(成功耗尽/取消/超时break/异常/退避continue)都收尾上游 SDK 流,
                #   防 httpx 连接池泄漏; 无 aclose 能力的流实现(测试 mock 等)自动跳过 — 小欧-2026-10-08
                await aclose_stream(_sdk_stream)


    def _extract_tool_calls(self, data_str: str) -> Dict[int, Dict]:
        """从SSE delta中提取tool_calls增量 — FC-only: 含id捕获 — 小沈 2026-06-11"""
        try:
            data = parse_json(data_str)
            if not data:
                return {}
            choices = data.get("choices", [])
            if not choices:
                return {}
            delta = choices[0].get("delta", {})
            raw_tool_calls = delta.get("tool_calls", [])
            if not raw_tool_calls:
                return {}
            result = {}
            for tc in raw_tool_calls:
                idx = tc.get("index", 0)
                entry = {}
                if tc.get("id"):
                    entry["id"] = tc["id"]
                func = tc.get("function", {})
                if func.get("name"):
                    entry["name"] = func["name"]
                if func.get("arguments"):
                    entry["arguments"] = func["arguments"]
                if entry:
                    result[idx] = entry
            return result
        except Exception as e:
            # 降级为DEBUG(异常时返回{},外层逻辑跳过tool_calls) — 三堂会审 小欧 2026-07-23
            logger.debug(f"[BaseAIService] _extract_tool_calls异常: {e}")
            return {}

    def _extract_usage(self, data_str: str) -> Optional[Dict]:
        """从SSE data中提取usage(token用量) — 小健 2026-06-17"""
        try:
            data = parse_json(data_str)
            if not data:
                return None
            usage = data.get("usage")
            if usage and isinstance(usage, dict):
                return usage
            return None
        except Exception as e:
            # 降级为DEBUG(异常时返回None,不影响主流程) — 三堂会审 小欧 2026-07-23
            logger.debug(f"[BaseAIService] _extract_usage异常: {e}")
            return None

    def _extract_finish_reason(self, data_str: str) -> Optional[str]:
        """从SSE data中提取finish_reason(stop/length/tool_calls/content_filter) — 小欧 2026-07-19"""
        try:
            data = parse_json(data_str)
            if not data:
                return None
            choices = data.get("choices", [])
            if not choices or not isinstance(choices, list):
                return None
            fr = choices[0].get("finish_reason")
            if fr and isinstance(fr, str) and fr.strip():
                return fr.strip()
            return None
        except Exception as e:
            logger.debug(f"[BaseAIService] _extract_finish_reason异常: {e}")
            return None

    def _parse_sse_data(self, data_str: str):  # → Generator[StreamChunk, None, None] — 小欧 2026-07-18
        """解析 SSE data 行, yield StreamChunk — 2026-06-12 小沈 FC-only: tool_calls原生传递
        小沈 2026-06-14 新增tool_calls_delta逻辑
        小欧 2026-07-10: usage兼容纯字符串
        2026-07-14 小欧 补充捕获IndexError(空choices安全异常)
        修复: reasoning+content 同 chunk 各 yield 一帧, 不再因 reasoning 存在而丢弃 content — 小欧 2026-07-18"""
        try:
            data = parse_json(data_str)
            if data is None:
                # 非JSON行(LLM非标准回复)尝试作为纯文本yield,防内容静默丢失 — 三堂会审 小欧 2026-07-23
                if data_str and data_str.strip():
                    yield StreamChunk(content=data_str.strip(), chunk_model=self.llm_model, is_done=False, raw_data=data_str)
                return

            choices = data.get("choices", [])
            if not choices:
                return

            delta = choices[0].get("delta", {})
            content = delta.get("content", "") or ""
            reasoning_text = extract_reasoning_from_chunk(delta) or ""

            if reasoning_text:
                yield StreamChunk(content=reasoning_text, chunk_model=self.llm_model, is_done=False, is_reasoning=True, raw_data=data_str)
            if content:
                yield StreamChunk(content=content, chunk_model=self.llm_model, is_done=False, is_reasoning=False, raw_data=data_str)
            _ri = delta.get("reasoning_item")  # 2026-12-10 小欧 推理闭环捕获：单项 sidecar 独立成帧（空正文不进显示通道，llm_call 累积落历史）
            if _ri:
                yield StreamChunk(content="", chunk_model=self.llm_model, is_done=False, reasoning_items=[_ri], raw_data=data_str)
            _ris = delta.get("reasoning_items")  # completed 兜底批量 sidecar
            if _ris:
                yield StreamChunk(content="", chunk_model=self.llm_model, is_done=False, reasoning_items=list(_ris), raw_data=data_str)
            if not reasoning_text and not content:
                tool_calls_delta = delta.get("tool_calls", [])
                if not tool_calls_delta:
                    return
                # tool_calls delta 处理顺延至外层
                yield None
        except (_json.JSONDecodeError, AttributeError, IndexError) as e:
            # 降级为DEBUG(parse_json已内部消化JSONDecodeError,异常路径有 None/{} fallback) — 三堂会审 小欧 2026-07-23
            logger.debug(f"[_parse_sse_data] 解析异常: {e}")
            return

    def _should_retry(self, e: Exception) -> bool:
        """判断是否应该重试 — 委托给SystemErrorClassifier - 小沈 2026-06-17"""
        return SystemErrorClassifier.classify_error(e).is_retryable

    @staticmethod
    def _retry_wait_seconds(e: Exception, retry_count: int) -> int:
        """重试等待秒数: 429 优先尊重服务端 Retry-After, 否则 3^n 指数退避+抖动+上限; 非 429 保持 3^n — 小欧 2026-08-11
        2026-09-30 小欧: 从 request_stream 内联块抽为共用静态方法(DRY 单一出口), 供非流式 request 复用
        2026-10-28 小欧: 429 退避精细化——缺省 Retry-After 时用 RETRY_BACKOFF_BASE^n 封顶于
        RETRY_BACKOFF_CAP, 并叠加 ±RATE_LIMIT_BACKOFF_JITTER 抖动(防并发撞同一限流窗口)。"""
        wait_time = _D_RATE_BASE ** retry_count  # 2026-10-28 小欧: 裸魔法数3→常量引用(DRY, 与429分支同基数)
        if isinstance(e, httpx.HTTPStatusError) and e.response.status_code == 429:
            _ra = e.response.headers.get("Retry-After")
            if _ra:
                _ra = _ra.strip()
                # 2026-08-13 小欧 三堂会审修复: RFC 7231允许整数/浮点秒与HTTP-date, 原仅isdigit整数秒("1.5"/日期静默回落指数退避)
                if _ra.replace(".", "", 1).isdigit():
                    wait_time = max(int(float(_ra)), 1)
                else:
                    try:
                        import email.utils as _eu
                        _dt = _eu.parsedate_to_datetime(_ra)
                        # 2026-08-13 小欧 三堂会审复核修复方法: mktime(timetuple())丢弃时区→东八区偏移8h(实测3600→1秒);
                        #   改 _dt.timestamp()(aware→UTC epoch)与 time.time() 直接相减, 时区无关
                        wait_time = max(int(_dt.timestamp() - time.time()), 1)
                    except Exception:
                        pass
            else:
                # 2026-10-28 小欧: 缺省 Retry-After → 指数退避+上限+抖动(防并发撞限流窗口) — 小欧-2026-10-28
                _base = _D_RATE_BASE
                _cap = _D_RATE_CAP
                _jit = _D_RATE_JITTER
                wait_time = min(int(_base ** retry_count), _cap)
                wait_time = max(int(wait_time * (1 + random.uniform(-_jit, _jit))), 1)
        return wait_time

    async def close(self):
        # 三分支(小欧 2026-09-25): ①共享池快照 → 归还 _client_lease(ref-1, 归零由 ConnectionScope 关);
        #   ②独占池快照 → LLMClient.close 真关; ③全局单例(relinquish 后 owns=False) → no-op。
        #   _owns_client 判据收敛回 LLMClient.close 类内, 本层跨层摸私有清零
        if self._client_lease is not None:
            _lease = self._client_lease
            self._client_lease = None   # 先摘引用防重复归还(lease.release 自身幂等, 双保险)
            await _lease.release()
            logger.info(f"[BaseAIService.close] 共享池 lease 已归还(model={self.llm_model.model})")
        if self._llm_sdk:
            await self._llm_sdk.close()


__all__ = ["BaseAIService", "ChatResponse", "StreamChunk"]
