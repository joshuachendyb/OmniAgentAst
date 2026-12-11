
"""
【系统层】系统级错误分类器 — 小欧 2026-06-30；小沈 2026-07-05 黑名单重构

责任：专门处理系统层错误分类（LLM通信、HTTP状态码、系统内部错误）。
      与工具层的 ToolErrorClassifier（看异常类型名）完全独立。

设计原则：
  1. 黑名单策略 — 默认SERVER(retryable)，只列不应重试的例外
     （白名单策略必然遗漏 httpx→httpcore→anyio 多层异常类型）
  2. 单一职责、简单直接

文件：app/services/llm/error_classifier.py（系统层专用）
      app/tools/tool_error_classifier.py（工具层专用）

作者: 小欧 - 2026-06-29

 编辑历史:
 # 格式规范: {日期} {署名} {修改内容}
   2026-07-14 小欧 消除裸魔法数429: 引入HTTP_RATE_LIMIT常量供HTTP_STATUS_TO_ERROR_TYPE引用(代码变迁遗留,非功能退化)
   2026-07-15 小欧 老陈裁定: HTTP_RATE_LIMIT 常量多余且 HTTP_ 前缀不准, 删除; HTTP_STATUS_TO_ERROR_TYPE 中 429 改回裸数字(与其他 HTTP 状态码并列), 功能零退化
   2026-07-16 小欧 新增CLIENT枚举: 400/401/403归CLIENT不重试(4xx客户端错确定性失败,429限流仍归SERVER可重试)
   2026-07-16 小欧 M1 解决CLIENT(4xx)错误文案被覆盖问题: 此前classify_error_message对CLIENT类错误固定返回写死文案"客户端错误:请求参数异常", 丢弃服务商真实错误文本; 现CLIENT分支在error_message非空时直接透出。能力提升: 与client_sdk抛出的HTTPStatusError真因打通, 前端/用户获得可读的真实错误原因, 同时保持400不重试的既有重试策略不变
   2026-07-17 小沈 FC重命名: import/引用同步更新
   2026-07-18 小欧 修复: 模块级try/except改为函数内lazy import,消除循环导入
   2026-07-18 小欧 修复: _check_http_status_errors改用context-aware正则,防误匹配裸数字
   2026-07-18 小欧 修复: 消除循环导入——LLMResponseError 改模块级 try/except 导入为 _check_special_errors 内函数级延迟导入; core.py 模块级 import error_classifier 不再触发循环, LLMResponseError 不再恒为 None
   2026-07-21 小欧 LLMResponseError分类修正: UNKNOWN→SERVER(LLM响应格式错误可重试, LLM可能自行纠正)
    2026-08-14 小欧 llm 独立为 app 顶层能力层目录(services/llm→app/llm), 本文件 import 路径同步
     2026-08-29 小沈 修复#14: HTTP 状态分类改优先用异常对象真实响应状态码(httpx.HTTPStatusError.response.status_code)判定, 正则仅作文本补充; 消除 400/401/403 因 str(error) 无"status_code"语境致正则失配被误归 SERVER 可重试的缺陷, 4xx 正确归 CLIENT 不可重试
     2026-09-01 小欧 新增RATE_LIMIT枚举: 429限流单列为不可重试(RATE_LIMIT), 补to_status/description/SYSTEM_ERROR_TYPE_TO_MESSAGE四处映射, 429不再进L1重试直接走quota_exceeded快速失败 — 小欧 2026-09-01
     2026-09-02 小欧 严谨修复404重试放大(北京老陈:三思三省): _check_http_status_errors 未枚举4xx(404/405/422等)按HTTP语义一律CLIENT不重试, 未枚举5xx一律SERVER可重试,      杜绝404配错黑名单兜底误判SERVER导致L1×3→L2×2→FC降级×3=12次120秒放大 — 小欧 2026-09-02
     2026-09-17 小欧 修改2用户可见文案通顺化: SYSTEM_ERROR_TYPE_TO_MESSAGE 7条message改流畅中文+标准英文术语括号标注(配额/限流分开表述, idle_timeout去不准确数字); code/路由/重试语义一字不动 — 小欧-2026-09-17
     2026-10-28 小欧 429限流细分(缓刑vs打死): 新增QUOTA_EXCEEDED枚举(配额/余额耗尽→不可重试打死); RATE_LIMIT改可重试(429限流RPM/TPM瞬态→缓刑);
       429分类读服务商错误体error.type/code细分(rate_limit_error→RATE_LIMIT可重试, insufficient_quota/credit_balance_exhausted→QUOTA_EXCEEDED打死),
       修正"限流被误报配额用尽且一刀切不重试"的根因 — 小欧-2026-10-28
     2026-11-08 小欧 设计[15]落码: _subcategory_for_token 词表补强(新增 throttling_exception/slow_down→RATE_LIMIT, resource_exhausted 二级判据按 message 含 daily 分配额/限速, message 关键词兜底 quota/balance→QUOTA); 签名加 error 参数, 调用点同步 — 小欧-2026-11-08
     2026-11-08 小欧 用户裁定修复: 商汤 429 "token plan entitlement exhausted" 实为配额耗尽(报告[14]实测), 原 4/5 场景被误归 RATE_LIMIT 可重试→白打 L1 重试; 补 QUOTA 词表 token_plan_entitlement_exhausted + message 兜底 entitlement exhausted/token plan — 用户-2026-11-08
     2026-11-08 小欧 三堂会审修复: _subcategory_for_token message 源统一——顶部 _msg 原仅 str(error), 与 resource_exhausted 分支用 error.response.text 不一致; 测试桩/非 SDK 抛错 str(error) 可能不含响应体, 补 _resp.text 优先(与 resource_exhausted 同源), str(error) 兜底(主路径 client_sdk 已把 server_msg 嵌入异常文本, 两者一致) — 小欧-2026-11-08
     2026-11-09 小欧 ruff F541 修复: 裸429兜底 debug 日志去多余 f 前缀(无占位符) — 小欧-2026-11-09
     2026-11-09 小欧 文案订正: QUOTA_EXCEEDED 用户文案"限额"改"配额"(QUOTA=quota 配额, 非 limit 限额; 与枚举语义/测试断言一致, 两处: description+SYSTEM_ERROR_TYPE_TO_MESSAGE) — 小欧-2026-11-09
     2026-11-20 小欧 连接池耗尽兜底: 本地 httpx.PoolTimeout 与 client_sdk 软配额熔断(pool_full)两类均归 CIRCUIT_OPEN 不可重试; 此类为本地资源已满信号, 重试只会继续占池放大雪崩, 短路失败由上层处置
     2026-11-20 小欧 三堂会审整改: PoolTimeout 判类型由字符串匹配改 isinstance(httpx.PoolTimeout); 去 pool_full 分支的 try/except Exception 异常黑洞(纯 getattr/isinstance 不会抛)
     2026-11-20 小欧 再整改: pool_full 裸字符串提为模块级常量 ERR_TYPE_POOL_FULL(单一真源), client_sdk 写入与此处分类共用, 防两处字面漂移 — 小欧-2026-11-20

    2026-12-11 小欧 三堂会审整改: LLMResponseError 携带 details.error_code/error_type 时按码映射确定性失败(策略拒绝/无效模型→CLIENT、配额耗尽→QUOTA_EXCEEDED, 均不重试), 无码保持 SERVER 可重试(响应格式错误 LLM 可能自纠) — 小欧 2026-12-11
    2026-12-11 小欧 复审修正: code/type 改集合并行判定(任一命中即定性), 防 code 具体值未列名而 type 属确定性失败(invalid_request_error 等)时漏判误入可重试 — 小欧 2026-12-11

"""

import json
import re
from enum import Enum
from typing import Any, Dict, Optional, Tuple

import httpx  # PoolTimeout 精确类型判定 — 小欧-2026-11-20 三堂会审

# 熔断标记从系统层常量引入(三堂会审归位) — 小欧-2026-11-20
from app.constants import ERR_TYPE_POOL_FULL
from app.logger import logger

try:
    from app.utils.idle_timeout import IdleTimeoutError
except ImportError:
    IdleTimeoutError = None

# 软配额排队超时熔断标记的权威定义在 app.constants(ERR_TYPE_POOL_FULL), client_sdk 写入、
# 本模块分类读取均 import 该常量, 避免裸字符串各自硬编码漂移 — 小欧-2026-11-20 三堂会审


class SystemErrorCategory(Enum):
    """系统级错误分类枚举"""
    CIRCUIT_OPEN = "circuit_open"
    CLIENT = "client"
    SERVER = "server"
    UNKNOWN = "unknown"
    EMPTY_RESPONSE = "empty_response"
    IDLE_TIMEOUT = "idle_timeout"
    RATE_LIMIT = "rate_limit"
    QUOTA_EXCEEDED = "quota_exceeded"  # 配额/余额耗尽(账务性问题, 重试必再失败) — 小欧 2026-10-28

    @property
    def is_retryable(self) -> bool:
        """判断系统错误是否可重试
        2026-10-28 小欧: RATE_LIMIT(429限流RPM/TPM瞬态)改可重试; QUOTA_EXCEEDED(配额/余额耗尽)不可重试致死 —
        修正"限流被误当配额用尽一刀切不重试"根因(缓刑 vs 打死二级判据)"""
        retryable_categories = {
            SystemErrorCategory.IDLE_TIMEOUT,
            SystemErrorCategory.SERVER,
            SystemErrorCategory.RATE_LIMIT,   # 429限流瞬态可恢复 → 缓刑(可重试) — 小欧 2026-10-28
            # CLIENT(4xx客户端错) / QUOTA_EXCEEDED(配额余额耗尽) 不在可重试集合：
            #   确定性失败(400/401/403)或账务性问题(重发必再失败) → 打死(不可重试)
        }
        return self in retryable_categories

    @property
    def to_status(self) -> str:
        """转换为状态字符串"""
        mapping = {
            SystemErrorCategory.CIRCUIT_OPEN: "error",
            SystemErrorCategory.CLIENT: "client_error",
            SystemErrorCategory.SERVER: "server_error",
            SystemErrorCategory.UNKNOWN: "error",
            SystemErrorCategory.EMPTY_RESPONSE: "empty_response",
            SystemErrorCategory.IDLE_TIMEOUT: "idle_timeout",
            SystemErrorCategory.RATE_LIMIT: "rate_limit",
            SystemErrorCategory.QUOTA_EXCEEDED: "quota_exceeded",  # — 小欧 2026-10-28
        }
        return mapping.get(self, "error")

    @property
    def description(self) -> str:
        """错误描述"""
        mapping = {
            SystemErrorCategory.CIRCUIT_OPEN: "熔断器打开",
            SystemErrorCategory.CLIENT: "客户端错误",
            SystemErrorCategory.SERVER: "服务器错误",
            SystemErrorCategory.UNKNOWN: "未知错误",
            SystemErrorCategory.EMPTY_RESPONSE: "空响应",
            SystemErrorCategory.IDLE_TIMEOUT: "空闲超时",
            SystemErrorCategory.RATE_LIMIT: "接口限流(RPM/TPM瞬态)",   # 文案与配额分离 — 小欧 2026-10-28
            SystemErrorCategory.QUOTA_EXCEEDED: "接口配额/余额已用尽",  # 新增 — 小欧 2026-10-28; 2026-11-09 小欧 文案订正: 限额→配额(QUOTA=quota 配额, 非 limit 限额)
        }
        return mapping.get(self, "未知错误")


# 429 细分 token → 分类(缓刑 vs 打死 二级判据) — 小欧 2026-10-28
def _subcategory_for_token(token: str, error: Exception = None) -> Optional[SystemErrorCategory]:
    """按服务商 error.type/error.code 判定 429 细分: 配额/余额耗尽→QUOTA_EXCEEDED(打死),
    限流/过载→RATE_LIMIT(缓刑); 无法识别返回 None(由调用方走裸429保守可重试) — 小欧-2026-10-28
    2026-11-08 小欧 词表补强(设计[15]三堂会审): ①补 throttling_exception(Bedrock限流,必须重试)
    /slow_down(OpenAI升速过快); ②resource_exhausted 二级判据(Gemini歧义: message 含 daily 归配额, 否则归限速);
    ③message 关键词兜底(quota exceeded/balance/insufficient balance 文案型 → 配额), 仅作 429 上下文内兜底
    2026-11-08 小欧 用户裁定修复: 商汤 429 "token plan entitlement exhausted" 实为配额耗尽(报告[14]实测), 原被误归
    RATE_LIMIT 可重试(4/5场景)→白打 L1 重试; 补 QUOTA 词表 token_plan_entitlement_exhausted + message 兜底
    entitlement exhausted/token plan — 用户-2026-11-08"""
    _t = (token or "").lower()
    # 2026-11-08 小欧 三堂会审: message 源统一——优先 error.response.text(与 resource_exhausted 分支一致),
    #   测试桩/非 SDK 抛错时 str(error) 可能不含响应体, _resp.text 是可靠真源; str(error) 兜底(主路径 client_sdk
    #   已把 server_msg 嵌入异常文本, 两者一致) — 小欧-2026-11-08
    _msg = str(error or "").lower()
    _resp = getattr(error, "response", None)
    if _resp is not None:
        _msg = (getattr(_resp, "text", "") or _msg).lower()
    # 2026-11-08 小欧 用户裁定: 高置信度 message 兜底优先——服务商 message 是最具体描述,
    #   entitlement exhausted/token plan/quota exceeded/insufficient balance 属明确配额语义词,
    #   即使 error.type 被误标 rate_limit_error 也应以 message 真相归 QUOTA(商汤 token plan entitlement exhausted) — 用户-2026-11-08
    if any(k in _msg for k in ("entitlement exhausted", "token plan", "quota exceeded", "insufficient balance")):
        return SystemErrorCategory.QUOTA_EXCEEDED
    if _t in ("insufficient_quota", "credit_balance_exhausted", "quota_exceeded", "billing_error",
              "token_plan_entitlement_exhausted"):  # 2026-11-08 小欧: 商汤 token plan entitlement exhausted 的 error.type/code snake_case 形式
        return SystemErrorCategory.QUOTA_EXCEEDED
    if _t in ("rate_limit_error", "overloaded_error", "requests_limit", "tokens_limit", "tpm_limit", "rpm_limit",
              "throttling_exception", "slow_down"):
        return SystemErrorCategory.RATE_LIMIT
    # Gemini RESOURCE_EXHAUSTED 歧义: message 含 daily 字样才归配额, 否则归限速 — 小欧-2026-11-08
    if _t == "resource_exhausted":
        if any(k in _msg for k in ("daily", "per day", "per_day")):
            return SystemErrorCategory.QUOTA_EXCEEDED
        return SystemErrorCategory.RATE_LIMIT
    # 低置信度 balance 兜底(仅 token 词表未命中时, 防误伤 load balance 等) — 小欧-2026-11-08
    if "balance" in _msg:
        return SystemErrorCategory.QUOTA_EXCEEDED
    return None


# HTTP状态码到错误类型的映射
# 4xx 客户端错(400/401/403)归 CLIENT 不可重试；429 限流归 RATE_LIMIT(可重试兜底, 分类时再按错误体 error.type 细分,
#   见 _extract_429_subcategory) — 小欧 2026-09-01 / 2026-10-28
HTTP_STATUS_TO_ERROR_TYPE: Dict[int, SystemErrorCategory] = {
    400: SystemErrorCategory.CLIENT,
    401: SystemErrorCategory.CLIENT,
    403: SystemErrorCategory.CLIENT,
    429: SystemErrorCategory.RATE_LIMIT,
    500: SystemErrorCategory.SERVER,
    502: SystemErrorCategory.SERVER,
    503: SystemErrorCategory.SERVER,
    504: SystemErrorCategory.SERVER,
}

# 错误类型到用户友好消息的映射
SYSTEM_ERROR_TYPE_TO_MESSAGE: Dict[SystemErrorCategory, Tuple[str, str]] = {
    SystemErrorCategory.CIRCUIT_OPEN: ("circuit_open", "服务暂时不可用，请稍后重试"),
    SystemErrorCategory.CLIENT: ("client", "请求参数有误（Client Error），请调整后重试"),
    SystemErrorCategory.SERVER: ("server", "模型服务繁忙（Server Error），请稍后重试或更换模型"),
    SystemErrorCategory.UNKNOWN: ("unknown", "模型处理返回异常（Unknown Error），请稍后重试"),
    SystemErrorCategory.EMPTY_RESPONSE: ("empty_response", "模型没有返回内容（Empty Response），请稍后重试"),
    SystemErrorCategory.IDLE_TIMEOUT: ("idle_timeout", "模型响应超时（Idle Timeout），请换个问法或稍后重试"),
    SystemErrorCategory.RATE_LIMIT: ("rate_limit", "模型限流（Rate Limit），请稍后再试"),   # 瞬态可重试 — 小欧 2026-10-28
    SystemErrorCategory.QUOTA_EXCEEDED: ("quota_exceeded", "模型配额/余额已用尽（Quota Exceeded），请升级配额后重试"),  # 账务性打死 — 小欧 2026-10-28; 2026-11-09 小欧 文案订正: 限额→配额(QUOTA=quota 配额, 非 limit 限额)
}


class SystemErrorClassifier:
    """系统级错误分类器"""

    @staticmethod
    def _check_special_errors(error: Exception) -> Optional[SystemErrorCategory]:
        """检查特殊错误 — 白名单例外，走非SERVER路径 — 小沈 2026-07-05 移除EndOfStream(黑名单默认处理)"""
        # 软配额排队超时熔断(pool_full) → CIRCUIT_OPEN 不可重试: 闸门满说明并发已满, 重试只会继续排队放大 — 小欧-2026-11-20
        _det = getattr(error, "details", None)
        if isinstance(_det, dict) and _det.get("error_type") == ERR_TYPE_POOL_FULL:
            return SystemErrorCategory.CIRCUIT_OPEN
        if IdleTimeoutError and isinstance(error, IdleTimeoutError):
            return SystemErrorCategory.IDLE_TIMEOUT
        try:
            from app.llm.core import LLMResponseError
            if LLMResponseError and isinstance(error, LLMResponseError):
                # 失败终态携带上游 error.code/type(details 单源): 确定性失败不重试, 否则默认 SERVER 可重试 — 小欧 2026-12-11
                _code = str(_det.get("error_code") or "").lower() if isinstance(_det, dict) else ""
                _typ = str(_det.get("error_type") or "").lower() if isinstance(_det, dict) else ""
                _toks = {t for t in (_code, _typ) if t}  # code/type 并行判定: 任一命中即定性, 防 code 具体未列名而 type 确定性失败漏判 — 小欧 2026-12-11
                if _toks & {"content_policy_violation", "content_filter", "invalid_prompt", "model_not_found",
                            "invalid_model", "model_not_available", "invalid_request_error"}:
                    return SystemErrorCategory.CLIENT
                if _toks & {"insufficient_quota", "credit_balance_exhausted", "quota_exceeded"}:
                    return SystemErrorCategory.QUOTA_EXCEEDED
                if _toks & {"rate_limit_exceeded", "rate_limit_error", "overloaded_error"}:
                    return SystemErrorCategory.RATE_LIMIT
                return SystemErrorCategory.SERVER  # LLM响应格式错误, 归SERVER(可重试, LLM可能自行纠正)
        except ImportError:
            pass
        # EndOfStream 由黑名单默认SERVER处理，不需特殊case — 小沈 2026-07-05
        return None

    _STATUS_CTX_RE = re.compile(r"status[_\s]*code['\"]?\s*[:=]?\s*(\d{3})", re.IGNORECASE)

    @staticmethod
    def _extract_http_status(error: Exception) -> Optional[int]:
        """从异常对象提取真实 HTTP 状态码 — 小沈 2026-08-29 修复#14: 优先用对象属性, 不依赖 str(error) 文本"""
        resp = getattr(error, "response", None)
        if resp is not None:
            code = getattr(resp, "status_code", None)
            if isinstance(code, int):
                return code
        code = getattr(error, "status_code", None)
        if isinstance(code, int):
            return code
        return None

    @staticmethod
    def _extract_429_subcategory(error: Exception) -> SystemErrorCategory:
        """429 限流细分(缓刑 vs 打死二级判据) — 小欧 2026-10-28
        读服务商错误体 error.type/error.code:
          - insufficient_quota / credit_balance_exhausted → QUOTA_EXCEEDED(配额/余额耗尽, 打死不可重试)
          - rate_limit_error / overloaded_error → RATE_LIMIT(瞬态限流, 缓刑可重试)
          - 裸 429(无头无 type) → RATE_LIMIT(保守可重试, 交给重试层按次数上限收敛)
        2026-11-08 小欧 用户裁定: 裸 429/type 误标时以 message 高置信度配额语义词(商汤 token plan entitlement
        exhausted)为准归 QUOTA, 防白打 L1 重试 — 用户-2026-11-08
        修正根因: 服务商返回 {"error":{"type":"rate_limit_error","code":"429003"}}(RPM/TPM限流)
        此前被 HTTP 状态码硬编码误报为"配额用尽"且一刀切不重试。"""
        _resp = getattr(error, "response", None)
        # 优先: client_sdk 已在异常对象上附加 error.type/error.code(_raise_http_error 解包) — 小欧 2026-10-28
        _et = getattr(error, "error_type", "") or ""
        _ec = getattr(error, "error_code", "") or ""
        _token = str(_et or _ec or "").lower()
        if _token:
            _cat = _subcategory_for_token(_token, error)
            if _cat is not None:
                logger.debug(f"[ErrorClassifier] HTTP 429 异常error_type/code={_token} → {_cat}")
                return _cat
        # 兜底: 读响应体 JSON 信封 error.type/error.code(测试桩/非 SDK 抛错时无附加属性)
        _body = None
        if _resp is not None:
            # httpx.Response: .text 触发 body 读取(已读则走缓存); 测试桩可能仅暴露 text/content/_content
            for _attr in ("text", "content", "_content"):
                _val = getattr(_resp, _attr, None)
                if _val:
                    _body = _val if isinstance(_val, str) else _val.decode("utf-8", "ignore")
                    break
        if not _body:
            # 退化: 从异常文本抠 error.type
            _body = str(error)
        if _body:
            try:
                _data = json.loads(_body)
                _err = _data.get("error") if isinstance(_data, dict) else None
                _et2 = (_err or {}).get("type") if isinstance(_err, dict) else None
                _ec2 = (_err or {}).get("code") if isinstance(_err, dict) else None
                _token = str(_et2 or _ec2 or "").lower()
                if _token:
                    _cat = _subcategory_for_token(_token, error)
                    if _cat is not None:
                        logger.debug(f"[ErrorClassifier] HTTP 429 错误体 type/code={_token} → {_cat}")
                        return _cat
            except (ValueError, TypeError):
                pass
        # 裸 429(无头无 type) → 保守可重试, 重试层按次数上限收敛 — 小欧 2026-10-28
        # 2026-11-08 小欧 用户裁定: 裸 429 但 message 含高置信度配额语义词(商汤 token plan entitlement exhausted)
        #   仍需 message 兜底归 QUOTA, 不得直接 RATE_LIMIT — 用户-2026-11-08
        _cat = _subcategory_for_token("", error)
        if _cat is not None:
            logger.debug(f"[ErrorClassifier] HTTP 429 裸状态码但 message 兜底命中: {str(error)[:80]} → {_cat}")
            return _cat
        logger.debug("[ErrorClassifier] HTTP 429 无细分判据(裸429), 保守归 RATE_LIMIT(可重试)")
        return SystemErrorCategory.RATE_LIMIT

    @staticmethod
    def _check_http_status_errors(error: Exception) -> Optional[SystemErrorCategory]:
        """检查HTTP状态码错误 — 小沈 2026-08-29 修复#14: 优先用真实响应状态码, 正则仅作文本补充
        2026-09-02 小欧 严谨修复404重试放大(北京老陈:三思三省不误伤不滥用): 未枚举4xx(404/405/422等)按HTTP语义一律CLIENT不重试, 未枚举5xx一律SERVER可重试, 杜绝黑名单兜底误判SERVER导致404配错重试12次"""
        # 优先: 直接从异常对象取真实 HTTP 状态码(如 httpx.HTTPStatusError), 规避 str(error) 无语境致正则失配
        status_code = SystemErrorClassifier._extract_http_status(error)
        if status_code is not None:
            if status_code == 429:
                # 429 限流细分: 读错误体 error.type 区分"缓刑(可重试)"与"打死(配额耗尽)" — 小欧 2026-10-28
                return SystemErrorClassifier._extract_429_subcategory(error)
            _cat = HTTP_STATUS_TO_ERROR_TYPE.get(status_code)
            if _cat is not None:
                logger.debug(f"[ErrorClassifier] 真实HTTP状态码={status_code}, 分类={_cat}")
                return _cat
            if 400 <= status_code < 500:
                _fallback = SystemErrorCategory.CLIENT
                logger.debug(f"[ErrorClassifier] 真实HTTP状态码={status_code}, 未枚举4xx→CLIENT不重试")
                return _fallback
            if 500 <= status_code < 600:
                _fallback = SystemErrorCategory.SERVER
                logger.debug(f"[ErrorClassifier] 真实HTTP状态码={status_code}, 未枚举5xx→SERVER可重试")
                return _fallback
            logger.debug(f"[ErrorClassifier] 真实HTTP状态码={status_code}, 分类=None(非HTTP错误域)")
            return None
        # 补充: 从错误文本正则抠状态码(上下文感知, 防误匹配裸数字) — 小欧 2026-07-18
        m = SystemErrorClassifier._STATUS_CTX_RE.search(str(error).lower())
        if m:
            _code = int(m.group(1))
            if _code == 429:
                return SystemErrorClassifier._extract_429_subcategory(error)
            _cat = HTTP_STATUS_TO_ERROR_TYPE.get(_code)
            if _cat is not None:
                return _cat
            if 400 <= _code < 500:
                return SystemErrorCategory.CLIENT
            if 500 <= _code < 600:
                return SystemErrorCategory.SERVER
            return None
        return None

    @staticmethod
    def classify_error(error: Exception) -> SystemErrorCategory:
        """
        分类系统级异常类型 — 黑名单策略，默认SERVER(retryable) — 小沈 2026-07-05
        
        黑名单原则：在LLM调用上下文中，绝大多数异常是网络/服务器问题，应重试。
        只有明确不该重试的（FC格式错、空响应、熔断、Python内置异常）才返回非SERVER。
        相比白名单（逐类列举httpx→httpcore→anyio异常，必然遗漏），
        黑名单不会漏掉httpx/httpcore/anyio任何层级的异常类型。
        
        Args:
            error: 异常对象
            
        Returns:
            SystemErrorCategory枚举值
        """
        error_msg = str(error).lower()

        # 1. 特殊错误（白名单例外，先于默认规则检查）
        category = SystemErrorClassifier._check_special_errors(error)
        if category:
            return category

        # 2. HTTP状态码错误 → 按真实状态码分类(4xx CLIENT 不可重试, 5xx SERVER 可重试)
        category = SystemErrorClassifier._check_http_status_errors(error)
        if category:
            return category

        # 2.5 本地连接池耗尽(PoolTimeout) → CIRCUIT_OPEN 不可重试:
        #   httpx.PoolTimeout=本地 max_connections 已满等不到连接, 重试只会继续占池放大雪崩, 短路失败 — 小欧-2026-11-20
        #   用 isinstance 精确判类型(原文 type().__name__ 字符串匹配会被同名异常误命中) — 小欧-2026-11-20 三堂会审
        if isinstance(error, httpx.PoolTimeout):
            return SystemErrorCategory.CIRCUIT_OPEN

        # 3. 系统级关键词
        if "circuit" in error_msg and "open" in error_msg:
            return SystemErrorCategory.CIRCUIT_OPEN

        if "empty" in error_msg and "response" in error_msg:
            return SystemErrorCategory.EMPTY_RESPONSE

        # 4. Python内置异常 → UNKNOWN（代码bug，重试无意义）— 小沈 2026-07-05
        _builtin_errors = {
            "ValueError", "TypeError", "AttributeError", "KeyError", "IndexError",
            "NameError", "SyntaxError", "RuntimeError",
        }
        if type(error).__name__ in _builtin_errors:
            return SystemErrorCategory.UNKNOWN

        # 5. 默认：SERVER(retryable) — 黑名单兜底
        #      httpx/httpcore/anyio 所有未识别异常类型自动走重试
        return SystemErrorCategory.SERVER

    @staticmethod
    def classify_error_message(error_type: str, error_message: str = "") -> Tuple[str, str]:
        """
        根据错误类型字符串分类,获取用户友好的错误信息
        
        Args:
            error_type: 错误类型标识
            error_message: 原始错误信息
            
        Returns:
            (code, message) 元组
        """
        error_type_lower = error_type.lower()
        for category in SystemErrorCategory:
            if category.value == error_type_lower or category.name.lower() == error_type_lower:
                if category in SYSTEM_ERROR_TYPE_TO_MESSAGE:
                    code, default_message = SYSTEM_ERROR_TYPE_TO_MESSAGE[category]
                    # M1: CLIENT(4xx)携带服务商真实错误文本时直接透出, 便于前端/用户定位根因 — 小欧 2026-07-16
                    if category == SystemErrorCategory.CLIENT and error_message:
                        return code, error_message
                    return code, default_message

        return 'server', f"服务调用失败: {error_message}"

    @staticmethod
    def get_error_info(error: Exception) -> Dict[str, Any]:
        """
        获取错误的完整信息
        
        Args:
            error: 异常对象
            
        Returns:
            包含错误分类、消息、是否可重试等信息的字典
        """
        category = SystemErrorClassifier.classify_error(error)
        code, message = SystemErrorClassifier.classify_error_message(category.value, str(error))

        return {
            "category": category,
            "code": code,
            "message": message,
            "retryable": category.is_retryable,
            "status": category.to_status,
            "description": category.description,
            "original_error": str(error),
            "error_type": type(error).__name__,
        }

