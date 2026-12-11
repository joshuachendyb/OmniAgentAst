
"""
LLM 客户端 SDK
Author: 小沈 - 2026-05-29

基础模块,被 BaseAIService 调用。
只支持 OpenAI 兼容格式的 API(/chat/completions 端点)。
SDK 只管发 HTTP 请求,不处理错误,异常原样抛出。
2026-09-26 - 小欧 - 三堂会审后修正（如实更正上述第 8 行契约）:
  自本次修正起，本模块在 __init__ 对"base_url 空/纯空白"直接抛 fastapi.HTTPException(400)。
  这与第 8 行"不处理错误"已有出入 —— SDK 依赖了 Web 框架并承担了 HTTP 状态语义。
  现状行为正确（FastAPI 原样透传该 400，前端能收到准确文案），故本次不动结构；
  根治（SDK 只抛 ValueError、由 API 边界统一译为 400）需清查全部构造点，面大单列，不在此顺手改。
  此注为防后人误信第 8 行而做出错误假设。

FC-only重构: 删除mode参数, tools不为None时始终注入 — 小沈 2026-06-11
编辑历史: 2026-07-16 小欧 request_stream 响应错误路径: >=400时记录响应体后raise_for_status(所有4xx/5xx可见错误原因)
编辑历史: 2026-07-16 小欧 解决400错误根因不可见问题: 此前>=400仅把响应体写进服务器日志, 前端/用户只看到泛化文案"客户端错误:请求参数异常", 排障须翻数MB日志; 新增_extract_server_error_message解析OpenAI兼容错误信封{"error":{"message":...}}, >=400时抛HTTPStatusError并携带服务商真实错误文本(server_msg)。能力提升: 前端用户与错误记录可直接看到sensenova等真实错误原因(如参数被拒), 无需查日志即可定位根因
编辑历史: 2026-07-17 小欧 修复429/5xx限流日志污染: 可重试状态(429/5xx)由base_service L1重试处理, 降为WARNING; 仅不可重试客户端错误(400/401/403)记ERROR, 避免check_logs/测试误判FAIL
编辑历史: 2026-07-18 小欧 修复: 兼容data:无空格格式
编辑历史: 2026-07-18 小欧 修复: request新增request_timeout形参并传httpx.Timeout
编辑历史: 2026-07-28 小欧 修复: 非流式请求必崩(AttributeError: _default_timeout undefined)。__init__ 漏存 self._default_timeout = read_timeout, request() 引用时崩溃。新增存储。
编辑历史: 2026-08-22 小欧 model结构化归一报告v1.25: LLMClient 构造 (provider, model) 分离入参 → llm_model: ModelRef
  单结构; base_url 取 llm_model.api_base(缺省回退 _default_base_url(llm_model.provider)); 请求体拼
  self.llm_model.model 属裸单值调API场景(设计要求4允许并注释)
编辑历史: 2026-08-23 小欧 三堂会审复核加固: _base_url 回退链补 provider or "openai" 兜底——
  防空 provider 时 _DEFAULT_URLS.get("","") 返回空串致 httpx base_url 为空(防御性语义与归一前对齐, 不弱化)
编辑历史: 2026-09-20 小欧 软配额与在飞响应追踪: ①LLM软配额信号量(_soft_pool_semaphore, asyncio.Semaphore 惰性初始化,
  排队超时保底放行, request_stream 入口自动获取/finally释放); ②新增 _current_response 追踪
  在飞流式HTTP响应(request_stream 进入置位/finally清空) + cancel() 方法 aclose 强关在飞流
  ——BaseAIService.cancel 优先委托此处直达HTTP层(原来 cancel 关闭的 _current_response 恒 None 假日志)
编辑历史: 2026-09-20 小欧 三堂会审修复: cancel()中aclose后立即清_current_response引用, 防finally/__aexit__二次关闭(double-close)
编辑历史: 2026-09-22 小欧 - constants.py 配置化迁移：import 改别名 + soft_pool_wait_timeout/max_connections/max_keepalive 改读 tuning 配置
编辑历史: 2026-09-23 小欧 - LLM补充采样参数: _build_request_body/request/request_stream 签名加 top_p/frequency_penalty/presence_penalty 三参(仿 seed None透传写法)
编辑历史: 2026-09-23 小欧 - wiring假保存修复: __init__/request_stream 两处 httpx.Timeout 的 connect/write/pool 改读 tuning.llm_net.* 配置兜底常量（此前设置页可改实际不生效）
编辑历史: 2026-09-24 小欧 - 流式主路径漏改修复+整段快照保底: ①request_stream 循环逐帧把 muse /responses 事件归一为 chat 形 choices[0].delta 行（增量优先、整段快照仅"全程无对应增量"时作保底唯一来源, 双布尔去重）, 供 BaseAIService 既有 chat 解析链一字不改读通——agent 全链(react_step→BaseAIService.request_stream)对 muse 不再空响应; ②collect 删 is_responses 分支回归纯 chat 消费(单通道单归一心智); ③_norm_responses_delta 新增 content_full 文本整段快照保底识别(output_text.done/content_part.done/output_item.done message/completed); ④删 _responses_stream_frame 薄壳(KISS-DIRECT, 决策内联循环)
编辑历史: 2026-09-23 小欧 - 适配层接入: ①import get_provider_adapter + __init__ 注入 self._adapter/self._static_headers(shared_client 分支复用全局池头); ②headers= 改用 static_headers(默认仅 Authorization, 行为==现状); ③request/request_stream 发送点接 per_request_headers + force_stream 流式收集分支 + _request_via_stream_collect(非流式入口经 request_stream 收集返回, 覆盖 zen 门禁 stream:true); ④>=400 分支消费 adapter.error_message_map(zen 403/426 友好文案); ⑤gate body/端点路由/协议位经 _adapt_request 单点(muse- 前缀→/responses)
编辑历史: 2026-09-24 小欧 - 模块化搬迁: ①八个 /responses 归一成员(_norm_responses_delta/_fold_emit_delta/_chat_frame/_DeltaFoldState/_responses_completed_eval 等)整体迁出至 responses_stream.py(零行为变更, 与 chat 直通通道物理隔离); ②request/request_stream 重复块函数化收敛: _acquire_soft_pool(软配额排队)/_adapt_request(gate+端点+动态头+协议判定单点)/_raise_http_error(4xx/5xx 日志分级+错误提取+error map); ③协议位 _is_responses 收敛 _adapt_request 唯一判定(消除 2 处 endswith 重复嗅探)
编辑历史: 2026-09-25 小欧 - ConnectionScope连接池统一所有者: ①新增 inspect/threading 导入(池 close 判定可等待对象 + 池级线程锁); ②新增 _SharedClientPool/SharedClientLease 两类(引用计数 lease 核心: 归零关闭 close_on_zero/释放幂等/池级锁); ③acquire 增 client.is_closed 检查(底层被池外 aclose 后禁借) + close 失败 warning 带池标识(多代并存可定位); ④LLMClient 新增 relinquish_ownership() 与 client property, close() 改三态收口(移交后 no-op/独占池 aclose/已关闭不抛), _owns_client 判据全部收敛回本类
编辑历史: 2026-09-25 小欧 - 代码审查修正(YAGNI): _SharedClientPool.closing property 全仓零消费点(含测试)按 YAGNI 删除; _closing 实例标志保留(acquire/release 内部判据仍在用) — 小欧 2026-09-25
编辑历史: 2026-09-25 小欧 - 补可观测性: ①SharedClientLease.release 走到 ref 归零且 close_on_zero 时记 INFO
  "共享池 ref 归零, 关闭 httpx 客户端"(带 pool/client 标识)——此前"归零→关池"这一关键事件完全静默, 池被谁关掉无从追溯,
  而它正是「观测 ref_count 日志」要回答的问题; ②acquire() 两处关闸(_closing 已归零 / 底层被池外 aclose)补 WARNING
  现场(带 pool/client 标识)——二者都是"有人在本该关死后仍来借出"的异常形态, 必须留痕;
  沿用 v1.4 已确立的池标识口径, 不新增日志风格 — 小欧 2026-09-25
编辑历史: 2026-09-26 小欧 - api_key strip 与 base_url 空值硬校验落地: ①__init__ 组 header 前对 api_key 再 strip 一次
  (api_key.strip() if isinstance(api_key,str) else api_key), 使 YAML 里已落盘的历史脏 key(带首尾空格/换行)也能工作,
  无需用户手工重录, 与写入侧 model_service.update_provider_config 的 strip 两侧对齐消除双通道不一致;
  ②删 _default_base_url() 与 _DEFAULT_URLS 整段(:298-312 原址): 北京老陈裁定「URL 不能空→空是错误状态要红色提示
  →保存就是保存」, 静默兜底会把远程 ollama 打到本机、绕过中转直连官方计费, 属有害的假便利;
  ③self._base_url 改纯取 llm_model.api_base, 空/纯空白即抛 HTTPException(400) 文案指向"到设置页填写完整地址",
  空就是空不瞎兜底(配置缺失直接报错原则); ④新增 fastapi.HTTPException 导入;
  ⑤原 :267-268 兜底注释保留在 __init__ 内作为历史记录(注明撤销理由), 文件头 docstring :18/:21 的旧描述按
  "编辑历史不删"铁律保留不动 — 小欧 2026-09-26
编辑历史: 2026-10-28 小欧 - _extract_server_error_message 扩展返回 (message, error_type, error_code) 三要素,
  供 429 限流细分(rate_limit_error/insufficient_quota 等 error.type 判据)与诊断留痕; _raise_http_error 调用点同步解包 —
  小欧-2026-10-28
编辑历史: 2026-10-31 小欧 - 上线前消息契约归一(真机实测驱动, 非推断): 新增 _normalize_wire_messages/_wire_arguments,
  由 _build_request_body 单点调用(主链/摘要 feed/纯文本任务全部经此出网, 杜绝各组装处各修一遍)。实测 agnes-2.5-flash
  与 deepseek-chat 对以下历史消息必 400/422: tool_calls 为对象非数组、tool_calls 元素缺 function/缺 name/缺 type、
  arguments 为对象或空串或非 JSON 文本、assistant.content=None 且无 tool_calls。归一后请求得以发出去, 而非整轮 400。
  零改动时原样返回入参对象(不复制不改入参), 常态路径零行为变化 — 小欧-2026-10-31
 编辑历史: 2026-11-03 小欧 - 可重试状态(429/5xx)响应体记录 WARNING→INFO(交 L1 重试, 非终态故障) — 小欧-2026-11-03
 编辑历史: 2026-11-20 小欧 - 连接池耗尽根治: 软配额闸门上限改 max(1, max_connections - 余量), 通常小于 httpx 池上限使池结构上难被占满; 排队超时不再保底放行(会挤占池), 改熔断失败并置 pool_full 标记交错误分类器短路, 避免重试放大; 保留配置项 soft_pool_wait_timeout 控制排队时长 — 小欧-2026-11-20
 编辑历史: 2026-11-20 小欧 - 三堂会审整改: 闸门余量提常量 _SOFT_POOL_HEADROOM, 去掉封顶8(改大 max_connections 时闸门不再被卡住, 配置意图生效); 同步排队超时注释与配置文案为熔断语义; 熔断标记提共享常量 ERR_TYPE_POOL_FULL 消跨模块裸字符串; _acquire_soft_pool 返回值简化为 None 消死分支 — 小欧-2026-11-20
 编辑历史: 2026-11-27 小欧 - 新增只读 api_key 属性(与 client 属性对称): 委托子智能体按 SubagentConfig 解析真实凭据时需读取当前生效 key,
   原先 _api_key 为私有字段全仓零读取, 子智能体只能另取配置易与主Agent实际使用不一致 — 小欧-2026-11-27
编辑历史: 2026-12-10 小欧 - 非流式 request() 探针(adapter.endpoint_for 选中 Responses)时同样走
   _request_via_stream_collect 归一(opencli Responses 原生模型用), 未选中保持原非流式直通 — 小欧-2026-12-10
编辑历史: 2026-12-10 小欧 - 推理状态闭环：completed 帧透传 reasoning_items sidecar（done 未捕获时的回放兜底）; _adapt_request 非 Responses 路径剥除 _reasoning_items（chat 通道不带内部凭据，Responses 转换在同函数消费在先）
编辑历史: 2026-12-11 小欧 - completed 文本保底改逐 item 判定(_state.text_seen(content_item_id)): 原全局 saw_text_delta 会误丢多 message 中仅发整段的后段文本 — 小欧-2026-12-11
编辑历史: 2026-12-11 小欧 - Responses 失败终态显式抛错: response.failed/error 事件与 completed status=failed 不再静默丢弃伪装完成(截断轮次按 LLMResponseError 走既有重试分类); response.incomplete 事件按 length 终帧收尾 — 小欧-2026-12-11

编辑历史: 2026-12-11 小欧 - 三堂会审整改: 失败终态抛错携带上游 error.code/type 至 details 供分类器判确定性失败不重试; completed 文本保底改逐 part 对账后缀补发(多 part 只发首段不再丢后段) — 小欧 2026-12-11

"""

import asyncio  # 2026-09-20 小欧 软配额信号量 — 小欧-2026-09-20
import inspect  # SharedClientPool.close 判定可等待对象 — 小欧-2026-09-25
import json
import threading  # SharedClientPool 池级线程锁(多线程 acquire/release) — 小欧-2026-09-25
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx
from fastapi import HTTPException  # 小欧 2026-09-26: base_url 空即错误状态, 构造即报错

from app.config import get_config
from app.constants import (
    DEFAULT_CONNECT_TIMEOUT as _D_CONNECT_TIMEOUT,
)
from app.constants import (
    DEFAULT_POOL_TIMEOUT as _D_POOL_TIMEOUT,
)
from app.constants import (
    DEFAULT_READ_TIMEOUT as _D_READ_TIMEOUT,
)
from app.constants import (
    DEFAULT_WRITE_TIMEOUT as _D_WRITE_TIMEOUT,
)
from app.constants import (
    ERR_TYPE_POOL_FULL,  # 熔断标记(三堂会审归位) — 小欧-2026-11-20
    SOFT_POOL_HEADROOM,  # 软配额闸门留量(三堂会审归位) — 小欧-2026-11-20
)
from app.constants import (
    LLM_MAX_CONNECTIONS as _D_MAX_CONNECTIONS,
)
from app.constants import (
    LLM_MAX_KEEPALIVE as _D_MAX_KEEPALIVE,
)
from app.db.models.chat_models import ModelRef  # 归一: 模型身份唯一结构 — 小欧 2026-08-22
from app.llm.adapters import get_provider_adapter  # 适配层查询 — 小欧 2026-09-23
from app.llm.core import LLMResponseError  # 软配额排队超时熔断 — 小欧-2026-11-20
from app.llm.reasoning import (
    extract_reasoning_from_chunk,  # diff五 流式收集复用三字段链 — 小欧 2026-09-23
)
from app.llm.responses_stream import (  # v3.7.1 模块化: /responses 协议归一独立模块, 与 chat 直通通道隔离 — 小欧 2026-09-24
    _chat_frame,
    _DeltaFoldState,
    _fold_emit_delta,
    _norm_responses_delta,
    _responses_completed_eval,
    _responses_error_info,
)
from app.logger import logger

# 可重试 HTTP 状态: 429限流 / 5xx服务端瞬时错误, 由 base_service L1 重试处理 — 小欧 2026-07-17
_RETRYABLE_STATUS = (429, 500, 502, 503, 504)

# ============================================================
# 共享连接池 lease 核心(引用计数) — 小欧 2026-09-25 落地
# 归零关闭(close_on_zero)/释放幂等(lease._released)/池级线程锁 — 小欧 2026-09-25
# ============================================================

class _SharedClientPool:
    def __init__(self, client: Any, close_on_zero: bool = True) -> None:
        self.client = client
        self.close_on_zero = close_on_zero
        self._ref_count = 1
        self._closing = False
        self._lock = threading.Lock()

    def acquire(self) -> "SharedClientLease":
        with self._lock:
            if self._closing:
                # 小欧-2026-09-25: 补关闸 warning(借出已归零池 = 有人在关池后仍借, 必须留现场)
                logger.warning(
                    f"[LLM] 借出被拒(池已归零关闭): pool={id(self):#x}, client={id(self.client):#x}"
                )
                raise RuntimeError("共享 httpx 客户端已关闭，不能继续获取 lease")
            if getattr(self.client, "is_closed", False):
                # v1.4 审核新增: 底层被池外 aclose 后禁借, 防借出即炸(池约束) — 小欧-2026-09-25
                # 小欧-2026-09-25: 同步补 warning 现场(池外误关是事故型故障, 禁借必须可追溯)
                logger.warning(
                    f"[LLM] 借出被拒(底层被池外关闭): pool={id(self):#x}, client={id(self.client):#x}"
                )
                raise RuntimeError("共享 httpx 客户端已被外部关闭，不能继续获取 lease")
            self._ref_count += 1
        return SharedClientLease._from_pool(self)

    def release(self) -> bool:
        with self._lock:
            if self._closing or self._ref_count <= 0:
                return False
            self._ref_count -= 1
            if self._ref_count != 0 or not self.close_on_zero:
                return False
            self._closing = True
            return True

    @property
    def ref_count(self) -> int:
        with self._lock:
            return self._ref_count

    async def close(self) -> None:
        if getattr(self.client, "is_closed", False) is True:
            return
        try:
            result = self.client.aclose()
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            logger.warning(f"[LLM] 共享 httpx 客户端关闭失败(pool={id(self):#x}): {exc}")  # v1.4 审核新增: warning 带池标识, 多代并存时可定位 — 小欧-2026-09-25


class SharedClientLease:
    """共享连接池的一次引用；释放幂等，最后一个引用负责关闭。"""

    def __init__(self, client: Any, close_on_zero: bool = True) -> None:
        self._pool = _SharedClientPool(client, close_on_zero=close_on_zero)
        self._released = False

    @classmethod
    def _from_pool(cls, pool: _SharedClientPool) -> "SharedClientLease":
        lease = cls.__new__(cls)
        lease._pool = pool
        lease._released = False
        return lease

    @property
    def client(self) -> Any:
        return self._pool.client

    @property
    def ref_count(self) -> int:
        return self._pool.ref_count

    @property
    def is_released(self) -> bool:
        return self._released

    def acquire(self) -> "SharedClientLease":
        if self._released:
            raise RuntimeError("已释放的 lease 不能继续获取引用")
        return self._pool.acquire()

    async def release(self) -> None:
        if self._released:
            return
        self._released = True
        if self._pool.release():
            # 小欧-2026-09-25: 补归零关池日志(池 id 与归属代一并留证, 泄漏/误关复盘的第一现场)
            logger.info(
                f"[LLM] 共享池 ref 归零, 关闭 httpx 客户端: pool={id(self._pool):#x}, "
                f"client={id(self._pool.client):#x}"
            )
            await self._pool.close()


def _wire_arguments(fn_args) -> str:
    """把 tool_calls.function.arguments 归一成 provider 要求的「非空 + 合法 JSON」字符串 — 小欧-2026-10-31

    存在理由(真机实测, 非推断): agnes-2.5-flash 对 arguments 是对象/空串/纯文本非 JSON 一律 400
    ("Assistant tool call arguments must be valid JSON"), DeepSeek 对非字符串 422("expected a string")。
    历史消息里的 arguments 只供模型回看自己当时调了什么, 不会被重新执行, 故此处只归形状不改语义:
      - 结构体(dict/list)/数字/布尔 → JSON 文本
      - None / 空串 / 纯空白 → "{}"(模型无参调用的常态形态)
      - 文本但不是合法 JSON → 包成 {"_raw_args": <原文>}, 原文不丢且请求能发出去
    输入: fn_args 原始值(任意类型); 输出: 合法 JSON 文本(字符串)。
    """
    if isinstance(fn_args, str):
        if not fn_args.strip():
            return "{}"
        try:
            json.loads(fn_args)
            return fn_args
        except (ValueError, TypeError):
            return json.dumps({"_raw_args": fn_args}, ensure_ascii=False)
    if fn_args is None:
        return "{}"
    try:
        return json.dumps(fn_args, ensure_ascii=False)
    except (TypeError, ValueError):
        return "{}"


def _normalize_wire_messages(messages: List[Dict]) -> List[Dict]:
    """上线前把 assistant.tool_calls 归一成 provider 硬契约形状(不改工具语义) — 小欧-2026-10-31

    适用场景: 请求体构建唯一出口(_build_request_body 调用), 覆盖 FC 主链、压缩摘要 feed、纯文本任务等全部出网请求;
      单点收口, 不在 message_builder/summary 等各组装处重复实现(DRY)。
    真机实测(agnes-2.5-flash / deepseek-chat, 逐形态取证)以下历史消息**必被拒**, 故必须在上线前归一:
      - tool_calls 为对象而非数组            → DeepSeek 422(actual type: map), agnes 容忍
      - tool_calls 元素缺 function / 缺 name / 缺 type → 两者全部报错
      - function.arguments 为对象/空串/非 JSON 文本   → 见 _wire_arguments
      - assistant.content=None 且无 tool_calls       → DeepSeek 400(content or tool_calls must be set)
    规则(能补则补, 补不了摘除, 绝不留孤儿):
      ① tool_calls 对象→单元素数组; 非 dict 元素剔除(它没有 id, 不可能有 tool 结果指向它);
      ② type 缺失→"function"; function 缺失/非 dict→{}; name 缺失→按同 id 的 tool 消息 name 补,
         补不到(无法判定是哪个工具)→该调用连同其 tool 结果一并摘除;
      ③ arguments 交 _wire_arguments; ④ content=None 且无 tool_calls→""(两 provider 实测均 200)。
    输入: messages 待发消息列表。输出: 无需改动时返回**原对象**(零拷贝、常态路径零行为变化);
      有改动时返回新列表, 入参不被修改(上游可能复用同一列表)。
    """
    if not isinstance(messages, list):
        return messages
    # tool 消息的 tool_call_id → name: 唯一可用于补 tool_call 缺失 name 的现场证据
    _name_by_id: Dict[str, str] = {}
    for _m in messages:
        if isinstance(_m, dict) and _m.get("role") == "tool":
            _id, _nm = _m.get("tool_call_id"), _m.get("name")
            if _id and _nm:
                _name_by_id[str(_id)] = str(_nm)
    out: List[Dict] = []
    _dropped = set()
    changed = False
    for _m in messages:
        if not isinstance(_m, dict) or _m.get("role") != "assistant":
            out.append(_m)
            continue
        _calls = _m.get("tool_calls")
        if _calls is None:
            if _m.get("content") is None:
                out.append({**_m, "content": ""})
                changed = True
            else:
                out.append(_m)
            continue
        _src = [_calls] if isinstance(_calls, dict) else (_calls if isinstance(_calls, list) else [])
        _fixed: List[Dict] = []
        for _tc in _src:
            if not isinstance(_tc, dict):
                changed = True
                continue
            _fn_raw = _tc.get("function")
            _fn = dict(_fn_raw) if isinstance(_fn_raw, dict) else {}
            _name = _fn.get("name")
            if not (isinstance(_name, str) and _name.strip()):
                _name = _name_by_id.get(str(_tc.get("id") or ""), "")
                if not _name:
                    _dropped.add(str(_tc.get("id") or ""))
                    changed = True
                    continue
            _new = {**_tc, "type": _tc.get("type") or "function",
                    "function": {**_fn, "name": _name, "arguments": _wire_arguments(_fn.get("arguments"))}}
            if _new != _tc:
                changed = True
            _fixed.append(_new)
        if _fixed:
            _msg = {**_m, "tool_calls": _fixed}
            if _msg != _m:
                changed = True
            out.append(_msg)
        else:
            # 调用全被摘(或原本就是空/畸形容器): 该条退化为普通 assistant, content 不能留 None
            changed = True
            _msg = {k: v for k, v in _m.items() if k != "tool_calls"}
            if _msg.get("content") is None:
                _msg["content"] = ""
            out.append(_msg)
    if _dropped:
        _kept = [m for m in out if not (isinstance(m, dict) and m.get("role") == "tool"
                                        and str(m.get("tool_call_id") or "") in _dropped)]
        if len(_kept) != len(out):
            changed = True
        out = _kept
    return out if changed else messages


def _build_request_body(
    messages: List[Dict],
    model: str,
    max_tokens: Optional[int] = None,
    temperature: Optional[float] = None,
    top_p: Optional[float] = None,  # 新增 — 小欧 2026-09-23
    frequency_penalty: Optional[float] = None,  # 新增 — 小欧 2026-09-23
    presence_penalty: Optional[float] = None,  # 新增 — 小欧 2026-09-23
    seed: Optional[int] = None,
    tools: Optional[List[Dict]] = None,
    tool_choice: Optional[str] = None,
    stream: bool = False,
    parallel_tool_calls: Optional[bool] = None,
    stream_options: Optional[Dict] = None,
    extra_body: Optional[Dict] = None,
) -> Dict:
    """统一构建 LLM 请求体 — FC-only: 无mode参数 — 小沈 2026-06-11; 小沈 2026-06-17 新增parallel_tool_calls; 小健 2026-06-17 新增stream_options; 小欧 2026-07-09 新增extra_body
    2026-10-31 小欧: messages 出网前经 _normalize_wire_messages 归一(失真历史数据不再整请求 400) — 小欧-2026-10-31"""
    body = {"model": model, "messages": _normalize_wire_messages(messages)}
    if max_tokens is not None:
        body["max_tokens"] = max_tokens
    if temperature is not None:
        body["temperature"] = temperature
    if seed is not None:
        body["seed"] = seed
    # ✅ 仿 seed 现写法：None 即不拼（旁路），有值才拼 — 小欧 2026-09-23
    if top_p is not None:
        body["top_p"] = top_p
    if frequency_penalty is not None:
        body["frequency_penalty"] = frequency_penalty
    if presence_penalty is not None:
        body["presence_penalty"] = presence_penalty
    if stream:
        body["stream"] = True
        if stream_options is not None:
            body["stream_options"] = stream_options
    if tools:
        body["tools"] = tools
        if tool_choice:
            body["tool_choice"] = tool_choice

        if parallel_tool_calls is None:
            parallel_tool_calls = True  # 执行层(action_handler)的_has_conflict控制并发安全 — 北京老陈 2026-07-04

        body["parallel_tool_calls"] = parallel_tool_calls

    if extra_body:
        body.update(extra_body)

    return body


def _extract_server_error_message(body_text: str) -> tuple:
    """从LLM服务商错误响应体提取真实错误(OpenAI兼容信封 {"error":{...}}) — 小欧 2026-07-16
    2026-10-28 小欧: 扩展返回 (message, error_type, error_code) 三要素——
      message: 服务商真实错误文案; error_type: 信封 error.type; error_code: 信封 error.code。
    供 429 限流细分(rate_limit_error/insufficient_quota/credit_balance_exhausted 等 error.type 判据)与诊断留痕。
    空信封返回 ("", "", "") — 小欧-2026-10-28"""
    if not body_text:
        return ("", "", "")
    try:
        data = json.loads(body_text)
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):
            msg = err.get("message")
            _et = err.get("type")
            _ec = err.get("code")
            _msg = str(msg)[:500] if msg else ""
            return (_msg, str(_et or ""), str(_ec or ""))
        if isinstance(err, str):
            return (err[:500], "", "")
    except (ValueError, TypeError):
        pass
    return (body_text[:500], "", "")


_soft_pool_semaphore = None  # 2026-09-20 小欧 软配额: 延迟初始化, 绑定首次使用时的 event loop — 小欧-2026-09-20
_SOFT_POOL_WAIT_TIMEOUT = float(get_config().get("tuning.concurrency.soft_pool_wait_timeout", 30.0))  # 软配额排队等待上限(秒): 超时熔断, 不硬塞进池 — 小欧-2026-11-20
# 软配额闸门余量(SOFT_POOL_HEADROOM)已归位 app.constants(系统层单一真源) — 小欧-2026-11-20 三堂会审


def _get_soft_pool_semaphore():
    """惰性获取软配额信号量(避免模块级创建绑定错误 loop) — 小欧 2026-09-20
    软配额上限 = max_connections - HEADROOM, 通常小于池上限使池结构上填不满;
    极小 max_connections(<=HEADROOM)时退化为 1, 与池同宽, 靠排队熔断兜底 — 小欧-2026-11-20 三堂会审"""
    global _soft_pool_semaphore
    if _soft_pool_semaphore is None:
        _max = int(get_config().get("tuning.llm_net.max_connections", _D_MAX_CONNECTIONS))
        _soft_pool_semaphore = asyncio.Semaphore(max(1, _max - SOFT_POOL_HEADROOM))
    return _soft_pool_semaphore


class LLMClient:
    """LLM 客户端实例 - 小沈 2026-06-09
    2026-08-22 小欧 归一报告v1.25: (provider, model) 分离入参 → llm_model: ModelRef 单结构
    (不留 self.model/self.provider 兼容别名); 请求体拼 model 单值属裸单值场景(设计要求4允许)"""

    def __init__(
        self,
        llm_model: ModelRef,
        api_key: str,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        shared_client: Optional[httpx.AsyncClient] = None,  # 2026-09-20 小欧 共享连接池注入, 快照复用不 new — 小欧-2026-09-20
    ):
        self.llm_model = llm_model   # 前导+model 命名铁律 — 小欧 2026-08-22
        # 2026-09-26 - 小欧 - 三堂会审后修正(DRY): strip 只做一次。
        #   原写法第 277 行存一份未清洗的 `self._api_key`、第 301 行组 header 时又 strip 一次 ——
        #   同一清洗做两遍，且存的那份是脏的（虽然当前全仓零读取，属死状态）。
        #   现清洗一次得 cleaned_key，两处共用：内存态与发出的 header 同一口径。
        #   消费端兜底本意不变：YAML 里已落盘的历史脏 key（首尾空格/换行）照常工作。
        cleaned_key = api_key.strip() if isinstance(api_key, str) else api_key
        self._api_key = cleaned_key
        # 小欧 - 2026-09-26：删 _default_base_url/_DEFAULT_URLS 兜底，空 URL 构造即报错。
        # 原注释保留在下方（历史编辑记录不删）：原为
        #   "三堂会审复核加固(小欧 2026-08-23): 保留原 provider or "openai" 兜底语义(防空 provider 时
        #   _default_base_url 返回空串致 httpx base_url 为空; 当前可达路径虽恒非空, 防御不弱化)"
        # 撤销理由：北京老陈裁定「URL 不能空→空是错误状态要红色提示→保存就是保存」；静默兜底会把
        # 远程 ollama 打到本机、绕过中转直连官方计费。空就是空，明确报错，不瞎兜底（配置缺失直接报错原则）。
        self._base_url = llm_model.api_base
        if not (self._base_url or "").strip():
            raise HTTPException(
                status_code=400,
                detail=f"provider {llm_model.provider or '未指定'} 的 URL 为空，请到设置页填写完整地址")

        read_timeout = float(timeout) if timeout else _D_READ_TIMEOUT
        self._default_timeout = read_timeout
        self._owns_client = shared_client is None   # 真连接池仅全局单例持有, 快照共享不重复建 — 小欧-2026-09-20
        self._current_response: Optional[httpx.Response] = None  # 小欧 2026-09-20: 在飞流式HTTP响应, 供 cancel() 直达HTTP层强关 — 小欧-2026-09-20
        # 适配层消费: 按 provider 取适配实例(未注册=默认基类, 行为==现状); 静态头全生命周期算一次
        # shared_client 分支(同provider快照复用全局池)不重算头——全局池建池时已带 static_headers;
        # 跨provider 时 resolver 置 shared_client=None 走 else 新建, 头由 static_headers 注入 — 小欧 2026-09-23
        self._adapter = get_provider_adapter(llm_model.provider or "")
        # 消费端兜底 - 小欧 - 2026-09-26：用已清洗的 cleaned_key 组 header
        # （与后端写入侧 model_service.update_provider_config 的 strip 对齐，两侧一致）。
        self._static_headers = self._adapter.static_headers(cleaned_key)
        if shared_client is not None:
            self._client = shared_client
        else:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(
                    connect=float(get_config().get("tuning.llm_net.connect_timeout", _D_CONNECT_TIMEOUT)),  # 小欧 2026-09-23 wiring假保存修复
                    read=read_timeout,
                    write=float(get_config().get("tuning.llm_net.write_timeout", _D_WRITE_TIMEOUT)),  # 小欧 2026-09-23 wiring假保存修复
                    pool=float(get_config().get("tuning.llm_net.pool_timeout", _D_POOL_TIMEOUT)),  # 小欧 2026-09-23 wiring假保存修复
                ),
                limits=httpx.Limits(
                    max_connections=get_config().get("tuning.llm_net.max_connections", _D_MAX_CONNECTIONS),
                    max_keepalive_connections=get_config().get("tuning.llm_net.max_keepalive", _D_MAX_KEEPALIVE),
                ),
                headers=self._static_headers,   # zen: UA/session 等静态头; 默认: 仅 Authorization — 小欧 2026-09-23
                base_url=self._base_url,
            )

    async def _acquire_soft_pool(self, _sem: Optional[asyncio.Semaphore] = None) -> None:
        """排队获取软配额信号量 — 小欧 2026-09-24 v3.7.1
        闸门上限恒 < httpx 池上限(见 _get_soft_pool_semaphore), 池结构上不会满; 这里满则
        排队等待配置项 soft_pool_wait_timeout 秒, 超时熔断失败(不放行也不无限挂) — 小欧-2026-11-20
        函数化(DRY: request/request_stream 两处完全相同的排队块收敛为单点)。
        成功即持有(返回 None), 超时抛熔断异常; 调用方 finally 直接 release, 无 False 分支 — 小欧-2026-11-20 三堂会审。"""
        sem = _sem or _get_soft_pool_semaphore()
        try:
            await asyncio.wait_for(sem.acquire(), timeout=_SOFT_POOL_WAIT_TIMEOUT)
        except asyncio.TimeoutError:
            logger.warning(f"[LLM] 软配额排队超{_SOFT_POOL_WAIT_TIMEOUT}s, 熔断本次调用(不硬塞连接池)")
            raise LLMResponseError(message="LLM软配额排队超时", details={"error_type": ERR_TYPE_POOL_FULL})

    def _adapt_request(self, body: Dict) -> tuple:
        """gate 允许 + 端点分派 + 动态头 + 协议判定(非流式/流式共用) — 小欧 2026-09-24 v3.7.1; 模块化收敛协议判定单点 2026-09-24
        函数化(DRY: request/request_stream 两处 gate/端点/头组装重复); 返回含 _is_responses——
        v3.7.1 模块化后曾 2 处 endswith("/responses") 嗅探(请求侧转换 + 主循环分派), 收敛为本函数唯一判定点。"""
        body = self._adapter.ensure_gate_body(body)   # zen: 补 bash/read stub + stream:true; 默认原样 — 小欧 2026-09-23
        _endpoint = self._adapter.endpoint_for(self.llm_model.model)   # zen: muse- 前缀→/responses(+base=zen/v1→/zen/v1/responses); opencli: Responses 原生模型→/responses; 默认/chat/completions — 小欧-2026-12-10
        _is_responses = _endpoint.endswith("/responses")   # 协议判定唯一来源 — 小欧 2026-09-24
        if _is_responses:
            body = self._adapter.to_responses_body(body, self.llm_model.model)   # messages→input, 双层tools→flat
        else:
            # 2026-12-10 小欧 推理闭环：chat 通道剥除内部推理 sidecar（Responses 转换已在上分支消费；常态无此键零拷贝）
            _msgs = body.get("messages") or []
            if any(isinstance(_m, dict) and "_reasoning_items" in _m for _m in _msgs):
                body = {**body, "messages": [{k: v for k, v in _m.items() if k != "_reasoning_items"} if isinstance(_m, dict) else _m for _m in _msgs]}
        return _endpoint, body, self._adapter.per_request_headers(), _is_responses

    def _raise_http_error(self, response: httpx.Response, body_text: str) -> None:
        """>=400 错误响应体记录 + 服务商真实错误提取 + 抛错(request/request_stream 共用) — 小欧 2026-09-24 v3.7.1
        函数化(DRY: 两处 4xx/5xx 处理重复): 可重试状态(429限流/5xx服务端瞬时)记 WARNING 交 base_service L1 重试,
        仅不可重试客户端错误(400/401/403等)记 ERROR, 避免 check_logs/测试误判 FAIL。
        2026-10-28 小欧: 解包三要素, error_type/error_code 附加到异常对象(供错误分类器读 error.type 细分 429 限流/配额)。"""
        if response.status_code >= 400:
            if response.status_code in _RETRYABLE_STATUS:
                logger.info(f"[LLM] HTTP {response.status_code} 响应体(可重试, 交 base_service L1 重试): {body_text}")  # 2026-11-03 小欧: 可重试限流/瞬时, 降 INFO
            else:
                logger.error(f"[LLM] HTTP {response.status_code} 响应体: {body_text}")
            server_msg, _et, _ec = _extract_server_error_message(body_text)  # 2026-10-28 解包三要素
            # 适配层错误消息映射消费(zen 403/426 友好文案; 默认空 dict=不干预, 走全局分类) — 小欧 2026-09-17
            _adapter_msg = self._adapter.error_message_map().get(response.status_code)
            if _adapter_msg:
                server_msg = f"{_adapter_msg}（服务端: {server_msg}）" if server_msg else _adapter_msg
            _exc = httpx.HTTPStatusError(
                f"HTTP {response.status_code} 错误: {server_msg or '（服务商未返回错误详情）'}",
                request=response.request, response=response)
            # 2026-10-28 附加 error.type/code 到异常对象, 供 error_classifier._extract_429_subcategory 直接读取细分 — 小欧-2026-10-28
            _exc.error_type = _et
            _exc.error_code = _ec
            raise _exc

    async def request(
        self,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        tool_choice: str = "auto",
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,  # 新增 — 小欧 2026-09-23
        frequency_penalty: Optional[float] = None,  # 新增 — 小欧 2026-09-23
        presence_penalty: Optional[float] = None,  # 新增 — 小欧 2026-09-23
        seed: Optional[int] = None,
        extra_body: Optional[Dict] = None,
        request_timeout: Optional[int] = None,  # per-request timeout — 小欧 2026-07-18
    ) -> Dict[str, Any]:
        """非流式请求 — FC-only: 无mode参数 — 小沈 2026-06-11; 小欧 2026-07-09 新增extra_body; #37 新增request_timeout"""
        if self._adapter.force_stream():
            # zen True: 门禁强制 stream:true, 非流式语义改走流式收集(返回形态与 request 同构) — 小欧 2026-09-23
            # 默认 False: 直通现有非流式逻辑, 行为==现状
            return await self._request_via_stream_collect(
                messages=messages, tools=tools, tool_choice=tool_choice,
                max_tokens=max_tokens, temperature=temperature, top_p=top_p,
                frequency_penalty=frequency_penalty, presence_penalty=presence_penalty,
                seed=seed, extra_body=extra_body, request_timeout=request_timeout,
            )
        body = _build_request_body(
            messages=messages, model=self.llm_model.model,   # 裸单值调API(设计要求4允许) — 小欧 2026-08-22
            max_tokens=max_tokens, temperature=temperature, top_p=top_p,  # 新增 — 小欧 2026-09-23
            frequency_penalty=frequency_penalty, presence_penalty=presence_penalty,  # 新增 — 小欧 2026-09-23
            seed=seed,
            tools=tools, tool_choice=tool_choice, stream=False,
            extra_body=extra_body,
        )
        # 2026-12-10 小欧 - adapter 选中 Responses 端点时非流式同样走流式收集归一:
        #   Responses 非流式响应形与本方法 chat 消费契约不合, 经 stream 归一回 chat 形;
        #   探针与 _adapt_request 同用 adapter.endpoint_for 单点判定, 未选中保持原直通 — 小欧-2026-12-10
        if self._adapter.endpoint_for(self.llm_model.model).endswith("/responses"):
            return await self._request_via_stream_collect(
                messages=messages, tools=tools, tool_choice=tool_choice,
                max_tokens=max_tokens, temperature=temperature, top_p=top_p,
                frequency_penalty=frequency_penalty, presence_penalty=presence_penalty,
                seed=seed, extra_body=extra_body, request_timeout=request_timeout,
            )
        _to = httpx.Timeout(request_timeout) if request_timeout else self._default_timeout
        # 软配额: 排队等待, 超时熔断失败(不放行也不挤占连接池) — 小欧-2026-11-20
        _sem = _get_soft_pool_semaphore()
        await self._acquire_soft_pool(_sem)
        try:
            _endpoint, body, _dyn_headers, _ = self._adapt_request(body)   # v3.7.1 函数化; 协议位非流式不消费 — 小欧 2026-09-24
            response = await self._client.post(_endpoint, json=body, timeout=_to,
                                               headers=_dyn_headers or None)
        finally:
            _sem.release()
        if response.status_code >= 400:
            self._raise_http_error(response, response.text)   # v3.7.1 函数化 — 小欧 2026-09-24
        return response.json()

    async def _request_via_stream_collect(
        self,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        tool_choice: str = "auto",
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,
        frequency_penalty: Optional[float] = None,
        presence_penalty: Optional[float] = None,
        seed: Optional[int] = None,
        extra_body: Optional[Dict] = None,
        request_timeout: Optional[int] = None,
    ) -> Dict[str, Any]:
        """force_stream 收集: 复用 request_stream 的 SSE, 累积为 request() 同构非流式响应 — 小欧 2026-09-23
        返回形态镜像 base_service.request 消费点: choices[0].message.{content,tool_calls,reasoning*}。
        端点分派(v3.3): muse 走 /responses(+base=zen/v1→/zen/v1/responses, SSE 事件形), 经 _norm_responses_delta 归一为 delta。"""
        content = ""
        reasoning = ""
        tool_acc: Dict[int, Dict[str, Any]] = {}   # 按 index 合并 — 镜像 base_service._extract_tool_calls 累加器
        finish_reason: Optional[str] = None
        async for raw in self.request_stream(
            messages=messages, tools=tools, tool_choice=tool_choice,
            max_tokens=max_tokens, temperature=temperature, top_p=top_p,
            frequency_penalty=frequency_penalty, presence_penalty=presence_penalty,
            seed=seed, stream_options=None, request_timeout=request_timeout, extra_body=extra_body,
        ):
            try:
                data = json.loads(raw)
            except (ValueError, TypeError):
                continue
            # v3.6 小欧 2026-09-24: muse 事件已由 request_stream 循环内逐帧归一为 chat 形行,
            # 原 is_responses 分支删除, 此处纯 chat 消费(单通道单归一心智)
            choices = data.get("choices") or [{}]
            delta = choices[0].get("delta") or {}
            if delta.get("content"):
                content += delta["content"]
            rc = extract_reasoning_from_chunk(delta)   # 三字段链: reasoning_content/reasoning/thinking — 复用全局
            if rc:
                reasoning += rc
            for tc in delta.get("tool_calls") or []:
                idx = tc.get("index", 0)
                entry = tool_acc.setdefault(idx, {"id": None, "name": "", "arguments": ""})
                if tc.get("id"):
                    entry["id"] = tc["id"]
                fn = tc.get("function") or {}
                if fn.get("name"):
                    entry["name"] = fn["name"]
                if fn.get("arguments"):
                    entry["arguments"] += fn["arguments"]
            fr = choices[0].get("finish_reason")
            if fr:
                finish_reason = fr
        # 幽灵过滤: 仅有 id 无 name 的残余 delta 丢弃 — 镜像 base_service._extract_tool_calls
        tool_calls_list = [
            {"id": acc.get("id"), "type": "function",
             "function": {"name": acc["name"], "arguments": acc["arguments"]}}
            for _, acc in sorted(tool_acc.items()) if acc.get("name")
        ]
        message: Dict[str, Any] = {"content": content}
        if reasoning:
            message["reasoning_content"] = reasoning
        if tool_calls_list:
            message["tool_calls"] = tool_calls_list
        if finish_reason is None:
            finish_reason = "tool_calls" if tool_calls_list else "stop"
        return {"choices": [{"index": 0, "message": message, "finish_reason": finish_reason}]}

    async def request_stream(
        self,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        tool_choice: str = "auto",
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,  # 新增 — 小欧 2026-09-23
        frequency_penalty: Optional[float] = None,  # 新增 — 小欧 2026-09-23
        presence_penalty: Optional[float] = None,  # 新增 — 小欧 2026-09-23
        seed: Optional[int] = None,
        stream_options: Optional[Dict] = None,
        request_timeout: Optional[int] = None,
        extra_body: Optional[Dict] = None,
    ) -> AsyncGenerator[str, None]:
        """流式请求 — FC-only: 无mode参数 — 小沈 2026-06-11; 小健 2026-06-17 新增stream_options; 小欧 2026-07-09 新增extra_body"""
        body = _build_request_body(
            messages=messages, model=self.llm_model.model,   # 裸单值调API(设计要求4允许) — 小欧 2026-08-22
            max_tokens=max_tokens, temperature=temperature, top_p=top_p,  # 新增 — 小欧 2026-09-23
            frequency_penalty=frequency_penalty, presence_penalty=presence_penalty,  # 新增 — 小欧 2026-09-23
            seed=seed,
            tools=tools, tool_choice=tool_choice, stream=True,
            stream_options=stream_options,
            extra_body=extra_body,
        )
        # 结构化超时: request_timeout 仅作用于 read 阶段, connect/write/pool 读 tuning.llm_net.* 配置。
        # 避免浮点标量将四者全部拉长 (浮点标量 = 全阶段统一值, 会误将 connect 也拉长至 90+秒)。
        # request_timeout 由 base_service 传入 (provider.timeout + 重试递增),
        # 未显式传入时用 _D_READ_TIMEOUT 兜底 — 小欧 2026-07-13; connect/write/pool 改读配置 — 小欧 2026-09-23
        _timeout = httpx.Timeout(
            connect=float(get_config().get("tuning.llm_net.connect_timeout", _D_CONNECT_TIMEOUT)),
            read=float(request_timeout) if request_timeout is not None else _D_READ_TIMEOUT,
            write=float(get_config().get("tuning.llm_net.write_timeout", _D_WRITE_TIMEOUT)),
            pool=float(get_config().get("tuning.llm_net.pool_timeout", _D_POOL_TIMEOUT)),
        )
        _sem = _get_soft_pool_semaphore()
        await self._acquire_soft_pool(_sem)   # v3.7.1 函数化(DRY) — 小欧 2026-09-24
        try:
            _endpoint, body, _dyn_headers, _is_responses = self._adapt_request(body)   # 协议判定单点(见 _adapt_request) — 小欧 2026-09-24
            async with self._client.stream("POST", _endpoint, json=body, timeout=_timeout,
                                           headers=_dyn_headers or None) as response:
                # 小欧 2026-09-20: 记录在飞流式响应, BaseAIService 镜像后供 cancel() 直达HTTP层强关 — 小欧-2026-09-20
                self._current_response = response
                # 记录所有 4xx/5xx 错误响应体(>=400), 定位错误原因 — 小欧 2026-07-16
                if response.status_code >= 400:
                    response_body = await response.aread()   # 仅错误路径读 body(随后抛错终止, 不进流式读取) — 小欧 2026-07-16
                    self._raise_http_error(response, response_body.decode("utf-8", errors="replace"))   # v3.7.1 函数化 — 小欧 2026-09-24
                _state = _DeltaFoldState() if _is_responses else None   # 折叠状态仅 responses 协议需要(chat 通道不实例化) — 小欧 2026-09-24
                async for line in response.aiter_lines():
                    if line.startswith("data:"):  # 兼容无空格 data: — 小欧 2026-07-18
                        _body = line[len("data:"):].lstrip()
                        if _body.strip() == "[DONE]":
                            break
                        if not _is_responses:
                            yield _body
                            continue
                        # v3.6 responses 事件逐帧归一(小欧 2026-09-24): 产物为 chat 形 choices[0].delta 行,
                        # 供 base_service/_request_via_stream_collect 既有 chat 解析链一字不改读通;
                        # v3.7.1(小欧 2026-09-24) 循环只做解析+落底(_chat_frame): 普通事件决策全在
                        # _fold_emit_delta(文本/快照/推理/工具去重状态机), completed 走单遍分支(文本快照+信令同遍)。
                        try:
                            _ev = json.loads(_body)
                        except (ValueError, TypeError):
                            _ev = None
                        if not isinstance(_ev, dict):
                            yield _body   # 非 JSON 行原样透传(防内容丢失)
                            continue
                        if _ev.get("type") in ("response.failed", "error", "response.error"):
                            # 失败终态显式抛错走既有重试分类, 禁静默截断伪装完成; code/type 入 details 供分类器判确定性失败 — 小欧 2026-12-11
                            _emsg, _ecode, _etype = _responses_error_info(_ev)
                            raise LLMResponseError(message=_emsg, details={"error_code": _ecode, "error_type": _etype})
                        if _ev.get("type") in ("response.completed", "response.incomplete"):
                            # v3.7.1 终帧: 单遍扫描 output 得文本快照+finish_reason/usage, 与 chat 流末帧同构 — 小欧 2026-09-24
                            _cfull, _meta = _responses_completed_eval(_ev)
                            if _meta.get("error_message"):
                                raise LLMResponseError(message=_meta["error_message"], details={"error_code": _meta.get("error_code", ""), "error_type": _meta.get("error_type", "")})
                            if _ev.get("type") == "response.incomplete":
                                _meta["finish_reason"] = "length"
                            _suffix = _state.completed_text_suffix(_meta.get("content_item_id"), _cfull) if _cfull else ""
                            if _suffix:
                                yield _chat_frame({"content": _suffix})
                            if _meta.get("reasoning_items"):
                                yield _chat_frame({"reasoning_items": _meta["reasoning_items"]})  # 2026-12-10 小欧 completed 回放兜底 sidecar（done 事件未捕获时补来源）
                            yield _chat_frame({}, finish_reason=_meta["finish_reason"], usage=_meta.get("usage"))
                            continue
                        _emit = _fold_emit_delta(_norm_responses_delta(_ev), _state)
                        if _emit:
                            yield _chat_frame(_emit)
        finally:
            # 小欧 2026-09-20: 流结束/异常清在飞响应(镜像随流清), 防悬挂旧HTTP响应 — 小欧-2026-09-20
            self._current_response = None
            _sem.release()

    async def cancel(self):
        """强制取消在飞流式请求 — 小欧 2026-09-20: 直达HTTP层关闭流式响应, 供 BaseAIService.cancel 委托。
        根因: 此前 cancel() 关闭的 _current_response 恒 None(从未赋值), 取消只能等 chunk 级轮询, 假日志。
        修复(小欧 2026-09-20): aclose后立即清引用, 防finally/__aexit__二次关闭(double-close)。"""
        resp = self._current_response
        if resp is not None:
            self._current_response = None  # 立即清空, 阻止finally块重复关闭
            try:
                await resp.aclose()
                logger.info("[LLMClient.cancel] 流式HTTP响应已强制关闭")
            except Exception as e:
                logger.warning(f"[LLMClient.cancel] 关闭流式响应失败: {e}")

    def relinquish_ownership(self) -> None:
        """移交底层 httpx 客户端所有权(本实例不再关闭) — ConnectionScope.ensure_pool 调用 — 小欧 2026-09-25
        幂等: 重复移交无害; 移交后 close() 对共享池变 no-op, 实例仍保留使用引用(不丢连接)。"""
        self._owns_client = False

    @property
    def client(self) -> httpx.AsyncClient:
        """公开底层 httpx 客户端 — 替代跨层摸 _client 私有字段 — 小欧 2026-09-25"""
        return self._client

    @property
    def api_key(self) -> str:
        """当前生效的 API Key(只读) — 小欧 2026-11-27

        委托子智能体按 SubagentConfig 解析凭据时读此值, 与主Agent实际发出的凭据同源;
        只读不写: 换凭据须重建客户端(连接池与静态头已按旧 key 建好)。
        2026-11-28 小欧 - 类型契约: _api_key 可能为 None(配置缺 key / env 未设), 原样返回 None 会让
          调用方拿 None 去建子 client、请求期才炸; 按空串返回, 由调用方判空给出可读错误。
        """
        return self._api_key or ""

    async def close(self):
        """关闭客户端,释放连接池 - 小沈 2026-06-09
        三态收口(小欧 2026-09-25): _owns_client=False(共享池/已移交) → no-op(池归 ConnectionScope
        引用计数管理); 独占池 → aclose(带 is_closed 双保险)。_owns_client 判据全部收敛回本类。"""
        if not self._owns_client:
            return
        if getattr(self._client, "is_closed", False):
            return
        await self._client.aclose()

    # 添加异步上下文管理器,防止AsyncClient连接池泄漏 — chendyg 2026-06-26
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()


def create_llm_client(
    llm_model: ModelRef,
    api_key: str,
    base_url: Optional[str] = None,
    timeout: Optional[int] = None,
    shared_client: Optional[httpx.AsyncClient] = None,  # 2026-09-20 小欧 共享池透传 — 小欧-2026-09-20
) -> LLMClient:
    """创建 LLM 客户端 — 唯一入口 - 小沈 2026-06-09; 2026-08-22 小欧 归一: 入参 llm_model: ModelRef"""
    return LLMClient(llm_model=llm_model, api_key=api_key, base_url=base_url, timeout=timeout, shared_client=shared_client)

