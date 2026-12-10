
# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-07-14 小欧 FC_FALLBACK_ENABLED/FC_MAX_RETRIES/LLM_TOOL_CHOICE导入源由base_service改为app.constants
# 2026-07-15 小欧 修复call_llm_with_fallback:FC重试循环内拦截type:error响应
# 2026-07-16 小欧 新增XML tool_call提取拦截点; M5解决空错误日志丢失根因
# 2026-07-17 小沈 FCFormatError→LLMResponseError等重命名
# 2026-07-18 小欧 修复: fallback前reset cancel状态; XML兜底补WARNING
# 2026-07-19 小欧 fc_context新增llm_reasoning字段(从stream reasoning累加结果传递)
# 2026-07-19 小欧 _build_answer_response新增finish_reason参数(SSE最后chunk的stop/length/content_filter,与usage同级提取)
# 2026-07-19 小欧 改善: _finish_reason用None哨兵(空值走_log_llm_response回退stop,日志正确)
# 2026-07-22 小欧 action/answer 响应 dict 加入 usage 字段，供 react_cycle 提取 prompt_tokens 做精确裁剪触发
# 2026-07-22 小欧 修复: usage_data 为 None 时不添加 null 字段，条件添加 usage
# 2026-07-26 小欧 L2重试加指数退避: 原 flat 0.5s → min(0.5 * 2^attempt, 30). 根因:429配额耗尽后快速原地重试只会反复失败, 指数退避给配额恢复机会.
# 2026-07-28 - 小欧 - 欧阳反馈修复: call_llm_with_fallback fallback前agent.llm_client._cancelled=False改agent.llm_client.reset_cancel(), 确保_current_response一并重置
# 2026-09-03 小欧 修复: call_llm_with_fallback新增CancelledError捕获+缓冲retry notice, 保证L1重试通知在任务取消后必落事件流不丢失
# 2026-08-14 - 小欧 - llm 独立为 app 顶层能力层目录(services/llm→app/llm), 本文件 import 路径同步
# 2026-08-23 - 小欧 - 落盘文件A/B 实施(文档落码): _build_tool_calls_response 的
#   result 与 _pending_calls 两处透传 params_raw_str(源=D0 base_service)——补链路缺口,
#   缺此跳 落盘闭包永远 fallback 到已解析 tool_params, 违背「LLM 原始参数」
# 2026-09-01 小欧 L1/L2去放大: _yield_error_response透传error_type + call_llm_with_fallback按error_type分流(传输/限流类yield+return不重试,其它保持L2重试) — 小欧 2026-09-01
# 2026-09-02 小欧 task005会审修复(北京老陈定案): L2去分流元组移除"server" — server(500/502/503)为瞬时/过载类错误
#   应走 L2 重试(re raise LLMResponseError→指数退避重试), 而非放行致任务永久失败; 重试耗尽仍走FC降级/error兜底, 无死循环, 不退化 — 小欧 2026-09-02
# 2026-09-02 小欧 设计文档v1.21落码(工具结果显示与taskinfo显示分析与设计-小欧-2026-09-01.md): L1 retry_notice现场透传
#   + L2/FC降级发 ("meta",{type:retrying}) 事件 — call_llm_stream 循环内 isinstance(chunk,StreamChunk) 检出 retry_notice(类型拦MagicMock,
#   规避既有测试 _make_chunk 误判回归) → yield meta; except LLMResponseError 分支与 FC降级分支各 yield meta(yield不return, 生成器自然透传;
#   FC降级内 Text 模式 L1 经 :305-306 天然透传零改动); 补 from app.llm.core import StreamChunk — 小欧 2026-09-02
# 2026-09-03 小沈 缓冲清除修正: yield item后清_pending_retry_notice=None, 防正常消费后CancelledError双重emit旧通知
# 2026-09-05 小健 8.5拆分(llm_stream.py→llm_call.py改名): 5个纯函数(builder成员)移出至llm_response_builder.py,
#   余部仅留call_llm_stream+call_llm_with_fallback两个"发起LLM调用"入口, stream之名已不准, git mv改名成实;
#   行为零改动, 引用路径同步(react_cycle.py:149/summary.py:29转引本模块)
# 2026-09-06 小欧 文档落码: 出口全StreamChunk化—L1 retry通知/L2重试/FC降级改create_payload_chunk构造;
#   chunk改SDK原生直透(弃ChunkStep包装删import); error分流/retrying缓冲判别改payload检查(分流常量元组与定案一字不改)
# 2026-09-07 小欧 病根修复(取消风暴/终态矛盾): ①L228放行元组补"cancelled"——用户取消(create_cancelled_chunk→
#   stream_error_type="cancelled")不再走L2重试2次+FC降级Text再调1次(取消一次白打3+次LLM, 约3分钟);
#   直接yield error放行, 由handle_answer置CANCELLED; ②except Exception分支 _cancelled=True 时由静默return
#   改yield error(cancelled)承接——杜绝下游空响应被set_failed标FAILED覆盖取消终态 — 小欧 2026-09-07
# 2026-09-17 小欧 文案修改: 去"LLM流式错误:"前缀, stream_error直接透传(错误类别由前端中文标签呈现); 分流/重试语义零改动 — 小欧-2026-09-17
# 2026-09-20 - 小欧 - 修复(测试红→绿): 删 FC降级前 `agent.llm_client.reset_cancel()`
#   (原 2026-07-28 修复的退化根因 —— reset_cancel 清 _cancelled 致已取消任务继续发降级请求);
#   改为降级前 _check_stop() 短路: 已取消则 yield create_cancelled_chunk 收尾不再发降级请求。
#   仅认类级 _check_stop(真实 BaseAIService), SimpleNamespace/MagicMock 测试桩忽略(不触发短路)。
#   compliance: KISS-DIRECT/禁止backward
# 2026-09-20 - 小欧 - 修复: ①删降级前reset_cancel(会清取消标志致已取消任务继续降级); ②hasattr(type(_lc))改getattr实例级检查(_check_stop是实例方法, type()检查永False→短路失效)
# 2026-09-22 小欧 - constants.py 配置化迁移：import 改别名 + tool_choice/fallback/retries 改读 tuning 配置
# 2026-10-20 16:2x 小欧 - 承接 call_llm_text_task(北京老陈裁定: 通用纯文本任务调用寄宿压缩摘要引擎不合SRP,
#   自 compaction/summary.py 原样迁入 — 本模块本就是全系统"发起LLM调用"唯一入口层, 与 call_llm_with_fallback
#   同类); 逻辑逐行复制未改(仅删同模块内对 call_llm_with_fallback 的冗余 lazy import), get_provider_adapter 升级为
#   顶部正式 import。fetchpage prompt提取(tool_executor 经 _current_text_task ContextVar 注入回调)与
#   session 摘要在内的所有调用方语义零变化
# 2026-10-28 小欧 - L2分流元组移除"rate_limit": RATE_LIMIT(429限流)已改为可重试(缓刑), L1已按次数上限重试,
#   到 L2 阶段不再放行式直接 return 也不进入 L2 重试放大(防 404 式重试放大回归); 配额耗尽(quota_exceeded)、
#   超时(idle_timeout)、客户端错(client)、取消(cancelled)仍直接放行致死 — 小欧-2026-10-28
# 2026-10-28 小欧 - L2退避裸30→_D_BACKOFF_CAP(与L1共用RETRY_BACKOFF_CAP=120, 用户裁定统一; DRY消魔数, 两层封顶一套) — 小欧-2026-10-28
# 2026-10-29 小欧 重试事件文案统一: ①L1/L2重试事件content统一为"[调用/响应]重试 n/N等w秒, 错误: [类名] msg"
#   (标签前置; L1透传retry_wait/retry_error_type自StreamChunk新字段); ②L2重试日志补"等待X秒"
#   (wait_time计算前移1行, 值不变); FC降级事件保持独立; 重试判定逻辑零改动 — 小欧-2026-10-29
# 2026-10-29 小欧 重试错误载荷修正(老陈裁定, 消双"错误"): client_sdk 构造 str(e)="HTTP {code} 错误: {server_msg}"
#   自带"错误:", 原模板再拼"错误: [...]"叠成双"错误"; 新增 _format_retry_payload——HTTP 拆出"(code)msg",
#   非 HTTP str(e) 英文按类名映射中文(_CN_MSG, 防英文名词与类名重复), 类名统一末尾: "错误: {payload} [ExcType]"。 小欧-2026-10-29
# 2026-10-29 小欧 KISS 审查(老陈裁定全部修复): L2 重试事件文案统一——原"错误: [LLMResponseError] {msg}"类名在前
#   且未走 _format_retry_payload, 与 L1 格式不一致; 改 _format_retry_payload(清洗 HTTP 前缀/英文转中文) + 类名末尾。 小欧-2026-10-29
# 2026-10-30 小欧 - 重试/FC降级阶段取消不产 cancelled final step 修复(北京老陈实测: 重试中取消等约2分钟,
#   toast 有取消提示但 step 无 final). 4 处: ①L2 重试循环顶查 _cancelled, 已取消不再发请求→yield
#   _yield_error_response(exc_type="cancelled"); ②L2 退避 asyncio.sleep → wait_for(_cancel_signal().wait(), timeout),
#   退避可被 cancel 唤醒, 唤醒后复查 _cancelled 短路; ③FC 降级取消短路由 create_cancelled_chunk 改
#   _yield_error_response — 前者 stream_error 无 payload, react_step 当空 chunk 致 llm_response=None →
#   set_failed 覆盖 cancelled 且不产 cancelled final step(病根), 后者带 error payload 由 handle_answer 转终态;
#   ④FC 降级 LLM 调用前查 _cancelled 短路。取消语义不变(请求中不打断, 调用前/响应后必终止) — 小欧-2026-10-30
# 2026-10-30 小欧 上条修正(单测实证后收敛, 非回退): ②撤销——response_retries=2 时退避仅 0.5+1.0s, 引入
#   _cancel_signal 可中断等待属过度设计且跨层用私有 API; ④删除——上方 _check_stop 已查取消, 与③重复。
#   真根因另在 request_stream 调用前裸 return(见 base_service 2026-10-30 条)。保留①(L2 循环顶查取消)
#   与③(FC 降级短路必须走 error payload: 该处直接 yield 给 react_step, 不经 call_llm_stream 的
#   stream_error 翻译, 裸 cancelled chunk 会被当空 chunk → llm_response=None → set_failed)。 小欧-2026-10-30
# 2026-11-03 小欧 - [Retry][L2] 重试日志 WARNING→INFO(重试属自愈流程, 非故障) — 小欧-2026-11-03
# 2026-11-04 小欧 - 删未使用的 create_cancelled_chunk(死导入) + 无占位符 f 前缀(F541) — 小欧-2026-11-04
# 2026-11-07 小欧 - call_llm_text_task 透传 retrying 事件给前端(摘要限流可见): 原只取 answer,
#   retrying 被吞 → 摘要重试前端无感知(死转圈); 检出 type=="retrying" 经 _step_emitter.emit_notice
#   转发, content(含重试次数/退避秒/错误) — 小欧-2026-11-07
# 2026-11-07 小欧 - 优化1: 摘要限流快速降级. call_llm_with_fallback 加 max_response_retries 参数,
#   call_llm_text_task 传 _SUMMARY_MAX_RETRIES=1(主链 response_retries=2). 根因: 摘要最早执行撞限流窗口,
#   L2×2+FC降级各带L1×3重试累计~6分钟全在窗口内必然失败; 减摘要L2重试→更快降级→不阻塞主链 — 小欧-2026-11-07
# 2026-11-08 小欧 设计[15]落码: ①call_llm_stream 入口 D 态冷却主动延迟(delay_info 区分限额/限速文案, 可取消小步sleep);
#   ②L1 循环透传 pause 帧(type=="pause")供 react_step 转 rate_limit_wait notice — 小欧-2026-11-08
# 2026-11-08 小欧: ①L1重试文案括号内标分类(429)→(429·限速/429·延时), 经 _format_retry_payload 新参 retry_kind;
#   ②冷却成功清零补调用点(_cd>0 且成功出口 clear, 原注册表 clear 全链零调用) — 小欧-2026-11-08
# 2026-11-08 小欧 三堂会审修复: 冷却成功清零改无条件调用(clear 内部有 if model_id in self._table 守卫, 幂等) —
#   原 if _cd>0 漏掉"冷却已过期但条目残留"(delay_info 返 0.0 不删条目), 成功调用后旧 hits 残留下次 mark 直接跳档; 现无条件清 — 小欧-2026-11-08

# 2026-11-24 小欧 - 摘要重试补 done: call_llm_text_task 原只发 summarizing start 无配对 done(前端死转圈);
#   跟踪 _summarizing_started, 流程结束(成功/失败)统一 emit_notice(summarizing, done) 复位
# 2026-12-01 opencode - 重试通知解耦(SRP): call_llm_text_task 新增 notice_kind 参数, None=不发通知;
#   仅 summary 显式传 summarizing 保持可见, fetchpage/记忆摄取复用不再冒充"摘要"文案; 桩 _notice_started 复位。
# 2026-12-10 小欧 推理闭环累积: loop内按id去重收集chunk.reasoning_items(带encrypted优先), 随action/answer解析结果透传builders落历史 — 小欧-2026-12-10

"""
llm_call — LLM流式调用入口(从llm_stream改名, 8.5拆分后专注"发起调用+重试+降级")

从llm_caller更名 — 小欧 2026-06-25 名实相符
2026-09-05 小健 8.5拆分后llm_stream→llm_call, 组装纯函数已移llm_response_builder.py

—— type 分类链（知识备忘 — 小欧 2026-07-15） ——
响应组装(body builder家族)在llm_response_builder.py; 本模块专注"发起LLM调用"：

  LLM 产 tool_calls → llm_response_builder._build_tool_calls_response() → {"type": "action"}
  LLM 仅文本        → llm_response_builder._build_answer_response()     → {"type": "answer"}
  流异常/出错       → llm_response_builder._yield_error_response()      → {"type": "error"}

关键认知：LLM 原生输出（OpenAI SSE）不含 type 字段，type 是 agent 推理加上的。
详见 llm/core.py 头部的完整分类说明。
"""

import asyncio
import contextlib
import json
import re
import time
from typing import Optional

from app.config import get_config
from app.constants import LLM_RESPONSE_FALLBACK as _D_FALLBACK
from app.constants import LLM_RESPONSE_RETRIES as _D_RETRIES
from app.constants import LLM_TOOL_CHOICE as _D_TOOL_CHOICE
from app.constants import RETRY_BACKOFF_CAP as _D_BACKOFF_CAP
from app.llm.adapters import (
    get_provider_adapter,  # 2026-10-20 小欧 call_llm_text_task 迁入(原 summary.py 内 lazy 导入)
)
from app.llm.core import (  # 小欧 2026-09-02: L1 retry_notice 检测判据(类型拦 MagicMock); 小欧 2026-09-06 +create_payload_chunk(出口统一构造); 2026-11-04 删未使用的 create_cancelled_chunk(已改 _yield_error_response) — 小欧-2026-11-04
    LLMResponseError,
    StreamChunk,
    create_payload_chunk,
)
from app.logger import logger
from app.logger.prompt_logger import get_prompt_logger
from app.services.agent.llm_response_builder import (  # 2026-09-05 小健 8.5拆分: builder成员同模块内互调, 原builders家族
    _build_answer_response,
    _build_tool_calls_response,
    _format_response_error,
    _resolve_chunk_model,  # 小健 2026-09-06: 路径2 出口统一取模型 ModelRef(复用2.5.2, 防二次重复)
    _yield_error_response,
)
from app.utils.astream import (
    aclose_stream,  # 2026-10-08 小欧 - 提前退出时关上游异步流(防连接池泄漏) — 小欧-2026-10-08
)
from app.utils.text_utils import extract_tool_call_xml

# 摘要L2重试上限: 比主链 response_retries(=2) 少, 撞限流窗口时更快降级不阻塞主链 — 小欧-2026-11-07
_SUMMARY_MAX_RETRIES = 1


# 重试错误载荷格式化 — 小欧 2026-10-29
# ① HTTP 错误: client_sdk 构造 str(e)="HTTP {code} 错误: {server_msg}", 拆出 (code)+msg, 消除"双错误";
# ② 非 HTTP 错误: str(e) 英文短语按类名映射中文(防英文名词与类名重复, 老陈裁定);
# ③ 类名统一末尾: "错误: {payload} [ExcType]"
_CN_MSG = {
    "ReadTimeout": "读取超时",
    "ConnectTimeout": "连接超时",
    "ConnectError": "连接失败",
    "RemoteProtocolError": "协议错误",
    "TimeoutException": "超时",
    "NetworkError": "网络错误",
    "PoolTimeout": "连接池等待超时",
}


def _format_retry_payload(notice: str, exc_type: str, retry_kind: str = None) -> str:
    """重试错误载荷: HTTP→(code)msg; 非HTTP→中文(防英文重复) — 小欧 2026-10-29
    2026-11-08 小欧: retry_kind(429·延时/429·限速)并入括号——(429) → (429·限速), 前端一眼辨分类"""
    _t = (notice or "").strip()
    _m = re.match(r"HTTP (\d+) 错误: (.+)", _t)
    if _m:
        _code = retry_kind if retry_kind else _m.group(1)  # 429 时换分类标签
        return f"({_code}){_m.group(2)}"
    if exc_type in _CN_MSG:
        return _CN_MSG[exc_type]
    return _t or (exc_type or "Exception")


async def call_llm_stream(agent, messages: list, openai_tools: list = None):
    """FC/Text双模式流式调用 — tools=None时走Text模式(降级后备) — 小沈 2026-06-12; 小欧 2026-06-25 tools=None支持"""
    full_content = ""
    full_reasoning = ""
    tool_calls_result = None
    reasoning_items_result = []  # 2026-12-10 小欧 推理闭环：本轮 Responses reasoning sidecar 累积（按 id 去重，带 encrypted 者优先），随解析结果落历史回放
    stream_error = None
    usage_data = None
    tool_choice = get_config().get("tuning.llm.tool_choice", _D_TOOL_CHOICE) if openai_tools else None
    _finish_reason = None  # 2026-07-19 小欧 新增: SSE最后chunk的finish_reason(None→_log_llm_response回退stop)

    llm_start = time.time()
    # 2026-10-08 小欧 - 上游流先取引用再进 try: 提前退出(break/异常)时在 finally 关它,
    #   否则 BaseAIService.request_stream 异步生成器悬挂, httpx 在飞响应不归还连接池
    #   (每轮 LLM 调用泄漏一次) — 小欧-2026-10-08
    # 2026-11-08 小欧(设计[15]三堂会审): D 态冷却——模型限速记忆, 发起前主动延迟(削峰减速带)
    #   key 用 provider+model(§4.2 粒度决策, 同模型名走不同网关限速互相独立)
    #   冷却等待可取消: 小步恒/递增 sleep 期间复查 _cancelled, 取消后≤0.5s 即停、交由下方
    #   request_stream 顶部短路产 cancelled chunk(对齐 §8 验收5 立即终止, 不跨层用私有 _cancel_signal,
    #   遵项目铁则 2026-10-30 —— 与 L2/FC 层"只读 _cancelled"同一约定, KISS)
    from app.llm.model_cooldown import ModelCooldownRegistry
    _mref = getattr(agent.llm_client, 'llm_model', None)
    _model_id = f"{_mref.provider}/{_mref.model}" if _mref else ''
    _cd, _is_quota = ModelCooldownRegistry.get().delay_info(_model_id)
    if _cd > 0:
        # 2026-11-08 小欧(设计[15]三堂会审+用户裁定): 区分冷却类型文案——限额(配额)冷却显"限额", 限速冷却显"限速",
        # 不混用; 与 §9 "429·限额/429·限速" 标签对齐
        _kind = "限额" if _is_quota else "限速"
        logger.info(f"[ModelCooldown] {_model_id} 冷却中({_kind})，等待 {_cd:.1f}s")
        yield create_payload_chunk(_resolve_chunk_model(agent), {
            "type": "retrying",
            "content": f"[冷却]模型{_kind}，等待{_cd:.0f}秒",
            "wait_time": _cd,
        })
        # 可取消冷却等待: 每 0.2s 复查一次 _cancelled(不跨层摸私有 _cancel_signal, 遵项目铁则);
        #   取消后立即 stop, request_stream 顶部短路产 cancelled chunk, 与现有取消语义一致 — 小欧-2026-11-08
        _remain = _cd
        while _remain > 0 and not getattr(agent.llm_client, '_cancelled', False):
            _step = min(0.2, _remain)
            _remain -= _step
            await asyncio.sleep(_step)
    _llm_stream = agent.llm_client.request_stream(
        messages=messages, tools=openai_tools, tool_choice=tool_choice,
    )
    try:
        async for chunk in _llm_stream:

            if chunk.stream_error:
                stream_error = chunk.stream_error
                break

            if isinstance(chunk, StreamChunk) and chunk.retry_notice:
                # 2026-09-06 小欧 文档落码: L1 重试通知以 create_payload_chunk 单协议承载,
                # 由 react_step/summary 消费转 MetaStep(type="retrying")
                yield create_payload_chunk(_resolve_chunk_model(agent), {
                    "type": "retrying",
                    "content": f"[调用]重试 {chunk.retry_attempt}/{chunk.retry_total}"
                                f"等{chunk.retry_wait or 0}秒, "
                                f"错误: {_format_retry_payload(chunk.retry_notice, chunk.retry_error_type or 'Exception', getattr(chunk, 'retry_kind', None))} "
                                f"[{chunk.retry_error_type or 'Exception'}]",
                    "wait_time": chunk.retry_wait,  # 小欧 2026-10-29: 透传退避秒数(原None, 前端只读展示)
                })
                continue

            if isinstance(chunk, StreamChunk) and getattr(chunk, "payload", None) \
                    and chunk.payload.get("type") == "pause":
                # 2026-11-08 小欧(设计[15]三堂会审): A 态 pause 帧透传——后端算好 wait_text,
                # 原样转发供 react_step 转 rate_limit_wait notice(前端倒计时, 可中断)
                yield chunk
                continue

            if chunk.tool_calls:
                if tool_calls_result is None:
                    tool_calls_result = chunk.tool_calls
                else:
                    tool_calls_result.extend(chunk.tool_calls)

            # 2026-12-10 小欧 推理闭环累积：sidecar 按 id 去重，带 encrypted 者覆盖同 id 旧项（done 帧晚于 added 帧）
            for _ri in (getattr(chunk, "reasoning_items", None) or []):
                if not isinstance(_ri, dict):
                    continue
                _rid = _ri.get("id")
                _pos = next((i for i, x in enumerate(reasoning_items_result) if _rid and x.get("id") == _rid), None)
                if _pos is None:
                    reasoning_items_result.append(_ri)
                elif _ri.get("encrypted_content"):
                    reasoning_items_result[_pos] = _ri

            if chunk.content:
                # is_reasoning 标记由 base_service.py 解析时打上（判定规则见 reasoning.py 模块注释）
                # 此处只消费该标记：True → 思考区，False → 答案区 — 小欧 2026-07-12
                is_reasoning = getattr(chunk, "is_reasoning", False)
                if is_reasoning:
                    full_reasoning += chunk.content
                else:
                    full_content += chunk.content
                yield chunk   # 路径2 单协议: SDK 原生 StreamChunk 直透, 消费侧读 .content/.is_reasoning — 小欧 2026-09-06

            if chunk.is_done:
                if chunk.usage:
                    usage_data = chunk.usage
                _finish_reason = getattr(chunk, "finish_reason", None) or None  # 2026-07-19 小欧
                break
        llm_elapsed = time.time() - llm_start
    except LLMResponseError:
        raise
    except Exception as e:
        if getattr(agent.llm_client, '_cancelled', False):
            logger.info("[LLM] 调用因取消而中断, 跳过异常响应")  # 2026-11-04 小欧: 去无占位符的 f 前缀(F541) — 小欧-2026-11-04
            yield _yield_error_response("LLM调用因用户取消而中断", agent, exc_type="cancelled")
            return
        yield _yield_error_response(f"LLM调用异常: {e}", agent, exc=e)
        return
    except asyncio.CancelledError:
        content = full_content or full_reasoning or ""
        logger.warning(f"[LLM] 流式调用被取消, 已累积内容({len(content)}字符)")
        get_prompt_logger().log_llm_response(
            round_number=agent.llm_call_count, response_content=content,
            raw_response="", response_type="answer", finish_reason="cancelled",
        )
        raise
    finally:
        # 2026-10-08 小欧 - 无论正常 break(is_done)/stream_error break/异常/取消, 都在此收尾
        await aclose_stream(_llm_stream)

    if stream_error:
        if tool_calls_result:
            logger.warning(f"[LLM] 流式错误, 丢弃{len(tool_calls_result)}个未完成的tool_calls")
            tool_calls_result = None
        yield _yield_error_response(stream_error, agent, exc_type=chunk.stream_error_type or "")
        return


    # 2026-11-08 小欧 三堂会审: D态冷却成功清零——无条件调用(clear 内部有 if model_id in self._table 守卫, 幂等)。
    #   ① 进入时 _cd>0(冷却中) 成功 → 清 hits 防下次跳档(设计[15]§4.2"成功调用后清除冷却");
    #   ② 进入时 _cd=0 但条目残留(冷却已过期 delay_info 返 0.0 不删条目) → 成功也须清, 否则旧 hits 残留下次 mark 直接跳档;
    #   ③ 从未冷却(无条目) → clear 守卫零副作用。
    #   stream_error/异常/取消均已在前面 return/raise, 走不到此处置信成功 — 小欧-2026-11-08
    ModelCooldownRegistry.get().clear(_model_id)

    # ════════════════════════════════════════════════════
    # type 推断：LLM 产了 tool_calls → action
    # ════════════════════════════════════════════════════
    if tool_calls_result:
        _fc_names = [tc.get("tool_name","?") if isinstance(tc,dict) else "?" for tc in tool_calls_result]
        _p = usage_data.get('prompt_tokens', '?') if usage_data else '?'
        _c = usage_data.get('completion_tokens', '?') if usage_data else '?'
        _t = usage_data.get('total_tokens', '?') if usage_data else '?'
        logger.info(f"[LLM] 解析结果: tool_calls({len(tool_calls_result)})={_fc_names}, tokens={_t}(prompt={_p}+completion={_c}), llm_dur={llm_elapsed:.2f}s")
        yield _build_tool_calls_response(full_content, tool_calls_result, usage_data, agent, full_reasoning, reasoning_items=reasoning_items_result)
        return

    # ════════════════════════════════════════════════════
    # XML tool_call 提取：LLM 降级使用旧 <tool_call> 格式时,
    # 从 reasoning（FC退化）或 content（Text fallback）中提取并执行 — 小欧 2026-07-16
    # ════════════════════════════════════════════════════
    if not tool_calls_result:
        search_text = full_reasoning or full_content
        if search_text:
            extracted = extract_tool_call_xml(search_text)
            if extracted:
                # 修复: XML兜底路径明确提示 — 小欧 2026-07-18
                #   原生FC为空才走此分支, 说明LLM未用标准tool_calls, 降级用旧<tool_call>格式
                #   打WARNING提升可观测性, 避免"既Thought又Action"看似bug实为容错
                logger.warning(
                    f"[LLM] 走XML <tool_call> 容错提取(非原生FC): "
                    f"tool_name={extracted['tool_name']}, "
                    f"来源={'reasoning' if full_reasoning else 'content'}"
                )
                # 防误提取（禁止退化）：FC 模式校验工具名在可用清单内，
                # 避免推理中讨论 XML 语法被误当作工具执行；不在清单则回落 answer
                # 容错：工具列表可能含异常条目（None/非dict），逐项防护，避免守卫自身崩溃
                if openai_tools is not None:
                    _available = {t.get("function", {}).get("name")
                                  for t in openai_tools
                                  if isinstance(t, dict) and isinstance(t.get("function"), dict)}
                    _valid = extracted["tool_name"] in _available
                else:
                    _valid = True   # Text fallback：无清单，由 action_handler 注册表校验
                if _valid:
                    synthetic_id = f"call_extracted_{agent.llm_call_count}"
                    extracted["tool_call_id"] = synthetic_id
                    extracted["tool_calls"] = [{
                        "id": synthetic_id, "type": "function",
                        "function": {
                            "name": extracted["tool_name"],
                            "arguments": json.dumps(extracted["tool_params"], ensure_ascii=False)
                        }
                    }]
                    tool_calls_result = [extracted]
                    yield _build_tool_calls_response(
                        full_content, tool_calls_result, usage_data, agent, full_reasoning or "", reasoning_items=reasoning_items_result)
                    return
                logger.info(f"[LLM] 提取 tool_name={extracted['tool_name']} 不在可用清单, 跳过XML执行, 回落answer")

    # ════════════════════════════════════════════════════
    # type 推断：LLM 无 tool_calls、仅文本 → answer
    # ════════════════════════════════════════════════════
    content = full_content or full_reasoning or ""
    _p = usage_data.get('prompt_tokens', '?') if usage_data else '?'
    _c = usage_data.get('completion_tokens', '?') if usage_data else '?'
    _t = usage_data.get('total_tokens', '?') if usage_data else '?'
    logger.info(f"[LLM] 解析结果: answer, len={len(content)}, tokens={_t}(prompt={_p}+completion={_c}), llm_dur={llm_elapsed:.2f}s")
    yield _build_answer_response(full_content, full_reasoning, usage_data, agent, _finish_reason, reasoning_items=reasoning_items_result)


async def call_llm_with_fallback(agent, messages, openai_tools, max_response_retries: Optional[int] = None):
    """FC模式失败时条件降级到Text模式 — 小欧 2026-06-25

    max_response_retries: 覆盖配置 tuning.llm.response_retries 的重试上限; None=读配置(主链默认),
      传入小值用于摘要等需快速降级的场景(撞限流窗口时不反复重试阻塞主链) — 小欧-2026-11-07
    """
    last_error = None
    # 小欧 2026-09-03 修复: 缓冲最近一次retry notice, CancelledError中断时保证重试通知必落事件流
    _pending_retry_notice = None
    _retries = max_response_retries if max_response_retries is not None \
        else get_config().get("tuning.llm.response_retries", _D_RETRIES)

    for attempt in range(_retries):
        # 2026-10-30 小欧: 重试循环顶查取消——已取消不再发请求/重试, 产 cancelled error 由 handle_answer 转终态
        if getattr(agent.llm_client, '_cancelled', False):
            yield _yield_error_response("LLM调用因用户取消而中断", agent, exc_type="cancelled")
            return
        try:
            async for item in call_llm_stream(agent, messages, openai_tools):
                # 流式error响应(type:"error")会绕过L2重试直抵set_failed使agent失败;此处转LLMResponseError交给上层重试 — 小欧 2026-07-15
                if isinstance(item, StreamChunk) and item.payload is not None \
                        and item.payload.get("type") == "error":
                    resp = item.payload
                    # 2026-09-01 小欧 L2去放大: 按error_type分流, 传输/限流类(L1已处理)直接放行不重试, 其它保持L2重试 — 小欧 2026-09-01
                    # 2026-09-02 小欧 task005会审(北京老陈定案): "server"(500/502/503)移出放行元组——瞬时/过载错误应走L2重试(否则本可恢复任务永久失败), 重试耗尽仍由外层FC降级/error兜底, 不退化 — 小欧 2026-09-02
                    # 2026-09-02 小欧 严谨修复404重试放大: 4xx配错(CLIENT→code=client)一律L1已判定不重试, L2亦直接放行不重试不降级, 杜绝404 Text降级再L1×3放大 — 小欧 2026-09-02
                    # 2026-10-28 小欧: L2分流元组移除"rate_limit"(RATE_LIMIT改可重试缓刑后, L1已重试至上限, 不再放行直接return, 防重试放大回归) — 小欧-2026-10-28
                    err_type = resp.get("error_type", "")
                    if err_type in ("quota_exceeded", "idle_timeout", "client", "cancelled"):
                        yield item
                        return
                    raise LLMResponseError(message=resp.get("content", "LLM流式错误"))
                # 小欧 2026-09-03 修复: 拦截retry notice并缓冲, 保证CancelledError中断时必落事件流
                if getattr(item, "payload", None) and item.payload.get("type") == "retrying":
                    _pending_retry_notice = item
                yield item
                # 2026-09-03 小沈 修正: 正常消费后清除缓冲, 防后续CancelledError补发已emit的旧通知(双重emit)
                _pending_retry_notice = None
            return
        except asyncio.CancelledError:
            # 小欧 2026-09-03 修复: CancelledError中断async for时, call_llm_stream已产出的retry notice
            #   未被消费即丢失; 此处缓冲保证重试通知必落event_log→SSE→前端可见
            if _pending_retry_notice is not None:
                logger.info("[P7] CancelledError中断, 补发缓冲的retry notice")
                yield _pending_retry_notice
                _pending_retry_notice = None
            raise
        except LLMResponseError as e:
            last_error = e
            wait_time = min(0.5 * (2 ** attempt), _D_BACKOFF_CAP)  # 2026-10-28 小欧: 裸30→_D_BACKOFF_CAP(与L1共用RETRY_BACKOFF_CAP, DRY消魔数)
            logger.info(f"[Retry][L2] LLM响应错误 第{attempt+1}/{_retries}次, 等待{wait_time}秒: {e}")  # 2026-11-03 小欧: 重试属自愈流程, 降 INFO
            # 小欧 2026-09-02: L2 重试事件透传发前端
            yield create_payload_chunk(_resolve_chunk_model(agent), {
                "type": "retrying",
                "content": f"[响应]重试 {attempt+1}/{_retries}等{wait_time}秒, "
                            f"错误: {_format_retry_payload(e.message or '', type(e).__name__)} "
                            f"[{type(e).__name__}]",  # 2026-10-29 小欧: L2 文案统一 _format_retry_payload + 类名末尾(与 L1 一致, 原为"错误: [类名] msg"类名在前)
                "wait_time": wait_time,
            })
            # 退避保持普通 sleep: response_retries=2 时最长 1s(0.5/1.0), 无可中断必要;
            #   且 BaseAIService 私有 _cancel_signal 不属本层契约(YAGNI/KISS) — 小欧-2026-10-30
            await asyncio.sleep(wait_time)
            continue

    if get_config().get("tuning.llm.response_fallback", _D_FALLBACK):
        logger.warning(f"[FC降级] FC模式{_retries}次重试均失败，降级到Text模式")
        # 修复(小欧 2026-09-20): 删降级前 reset_cancel()(会清掉取消标志 _cancelled, 致已取消任务继续降级请求);
        #   改为降级前 _check_stop() 短路: 若已取消直接 yield cancelled chunk 收尾, 不再发降级请求。
        #   修复(小欧 2026-09-20): hasattr(type(_lc)) 检查类而非实例, _check_stop是实例方法永不命中;
        #   改为 getattr 实例级检查 — 小欧-2026-09-20
        _cck = None
        _lc = getattr(agent, "llm_client", None)
        if _lc is not None and callable(getattr(_lc, "_check_stop", None)):
            _cck = _lc._check_stop
        if _cck is not None:
            try:
                _stopped = bool(await _cck())
            except Exception as _e:
                logger.warning(f"[FC降级] _check_stop 异常, 放行降级: {_e}")
                _stopped = False
            if _stopped:
                logger.info("[FC降级] 任务已取消, 短路取消收尾(不再发降级请求)")
                # 2026-10-30 小欧: 改 _yield_error_response(而非 create_cancelled_chunk)——后者 stream_error 无 payload,
                #   react_step 当空 chunk → llm_response 为 None → set_failed 覆盖 cancelled, 不产 cancelled final step
                yield _yield_error_response("LLM调用因用户取消而中断", agent, exc_type="cancelled")
                return
        # 小欧 2026-09-02: FC降级事件透传发前端（用户需知"FC失败已降级Text"）
        yield create_payload_chunk(_resolve_chunk_model(agent), {
            "type": "retrying",
            "content": f"FC模式{_retries}次重试均失败，降级到Text模式重试",
            "wait_time": None,
        })
        # 2026-10-30 小欧: FC降级 LLM 调用前不再重复查 _cancelled(上方 _check_stop 已查, 取消由
        #   request_stream 顶部短路产 cancelled chunk 兜底) — 单一守卫, 消重复判断
        try:
            async for item in call_llm_stream(agent, messages, openai_tools=None):
                yield item
        except LLMResponseError as e:
            error_msg = _format_response_error(e)
            logger.error(f"[FC降级] {error_msg}", exc_info=True)
            yield _yield_error_response(error_msg, agent)
    else:
        # LLM_RESPONSE_RETRIES=0时for循环不执行,last_error恒为None,直接_format_response_error(None)会AttributeError崩溃,故兜底 — 小欧 2026-07-15
        if last_error is None:
            error_msg = f"功能调用模式不可用(重试次数={_retries})，降级通道已关闭，无法继续执行任务"  # 保留重试次数诊断信息 — 小欧 2026-07-23
        else:
            error_msg = _format_response_error(last_error)
        yield _yield_error_response(error_msg, agent)


async def call_llm_text_task(llm_agent, feed: list, *, notice_kind: Optional[str] = None) -> str:
    """通用「纯文本任务」LLM 调用公用函数 — 小欧 2026-10-20 15:45 (2026-10-20 16:2x 自 compaction/summary.py 迁入本模块)

    职责归属: 本模块是全系统「发起LLM调用」唯一入口层, 该函数与其成员 call_llm_stream/call_llm_with_fallback
    同属一类(北京老陈裁定: 纯文本任务调用不该寄宿在压缩摘要引擎, SRP 归位)。任何 provider/model 通用。
    取 LLM 最终正文; error/action 返回空串不抛异常, 由调用方自定降级。
    2026-10-09 小欧: 先问适配器要不要接管本次纯文本调用(裁定"细节对主过程隐藏、
    调用者透明" —— 故此处不提任何 provider 名, 也不写门禁/端点细节, 那些全在适配器内):
      - 接管(返回 str)   → 直接用, 由适配器按该 provider 的约定发起(zen 免费层经 callTextForTask 补门禁)
      - 不接管(返回 None) → 走下方既有 call_llm_with_fallback, 行为与升格前完全一致
    输入: llm_agent Agent 对象(须含 .llm_client / _task_llm_model); feed 任意 role 消息列表(system/user/tool均可)。
    输出: str LLM 最终正文; 失败/错误响应返回空串(零退化语义同摘要主链)。
    通知: notice_kind 非空时, 限流重试经 _step_emitter 以该 kind 发 start/done 事件(供摘要等需要可见重试的场景);
          默认 None 则不发任何通知, 避免工具/记忆摄取等复用方冒充特定用途文案。
    前置条件: 仅要求传入含 .llm_client 的 agent 对象, 不绑定会话上下文; openai_tools 恒 None(纯文本, 不触发工具)。
    """
    try:
        _lc = getattr(llm_agent, "llm_client", None)
        # 任务级模型快照优先(同 react_step.py:341 写法); 摘要用全局当前模型, 不另配
        _tl = getattr(llm_agent, "_task_llm_model", None) or getattr(_lc, "llm_model", None)
        _adapter = get_provider_adapter(getattr(_tl, "provider", "") or "")
        _txt = await _adapter.callTextForTask(_lc, feed)
        if _txt is not None:
            return _txt
    except Exception as e:
        # 定制路径自身异常不得影响主链, 落回通用路径
        logger.warning(f"[llm_call] 定制调用钩子异常, 回落通用路径: {type(e).__name__}: {e}")

    content = ""
    _notice_started = False
    async for item in call_llm_with_fallback(agent=llm_agent, messages=feed, openai_tools=None,
                                             max_response_retries=_SUMMARY_MAX_RETRIES):
        _p = getattr(item, "payload", None)
        if _p is not None and isinstance(_p, dict):
            _ptype = _p.get("type")
            if _ptype == "retrying":
                # 2026-11-07 小欧 透传重试事件给前端(摘要限流可见): 原只取 answer, retrying 被吞
                #   → 摘要重试前端无感知(死转圈); 经 _step_emitter.emit_notice 转发 content(含重试次数/退避秒/错误)
                # 2026-12-01 opencode 通知解耦: 仅调用方显式指定 notice_kind 才发, 默认不发以避工具/摄取冒充摘要文案
                _emitter = getattr(llm_agent, "_step_emitter", None)
                if notice_kind and _emitter is not None:
                    with contextlib.suppress(Exception):
                        await _emitter.emit_notice(notice_kind, "start",
                            f"重试中({_p.get('content', '')})")
                    _notice_started = True
                continue
            if _ptype == "answer":
                c = str(_p.get("content") or "").strip()
                if c:
                    content = c
    # 2026-11-24 小欧 补 done: 原只发 start 无配对 done → 前端摘要重试死转圈; 流程结束(成功/失败)统一 done 复位
    if _notice_started:
        _emitter = getattr(llm_agent, "_step_emitter", None)
        if _emitter is not None:
            with contextlib.suppress(Exception):
                await _emitter.emit_notice(notice_kind, "done", "重试完成")
    return content

