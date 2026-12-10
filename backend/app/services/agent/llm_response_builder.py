# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-09-05 小健 8.5拆分(llm_stream.py提取builder成员): 5个纯函数逐字移入本文件(仅改import路径, 业务零改动)
#   _build_tool_calls_response/_log_llm_response/_format_response_error/_yield_error_response/_build_answer_response
#   原llm_stream.py余部只剩call_llm_stream+call_llm_with_fallback, git mv改名llm_call.py
# 2026-09-06 小欧 文档落码: 三装配函数 return由("response",dict) 改 create_payload_chunk(payload=dict),
#   载荷与改造前全等; 新增模块私有 _resolve_chunk_model(任务快照优先, 三堂会审同react_step判定)
# 2026-09-17 小欧 文案修改: _format_response_error 去LLM前缀改口语"模型响应解析失败" — 小欧-2026-09-17
# 2026-10-06 小欧 修 P1-02: _log_llm_response 的 response_content 走公共 truncate_text 截断预览
#   (契约要求 截断版/完整版 分离, 原同传 assembled_json 致落盘两字段全等且体积翻倍)
# 2026-11-04 小欧 _yield_error_response: rate_limit(自愈性外部限速,L1/L2可恢复)日志ERROR→WARNING, 致死类不动 — 小欧-2026-11-04
# 2026-12-10 小欧 两构建器增 reasoning_items 透传: action入fc_context.llm_reasoning_items, answer入result.reasoning_items(空不带出); 供观察构建/答复落历史sidecar — 小欧-2026-12-10
"""
llm_response_builder — LLM响应组装纯函数

type 分类链的主体：LLM 原生输出（OpenAI SSE）不含 type 字段，type 是 agent 推理加上的。
call_llm_stream() 在流结束后根据 LLM 输出做"事后分类"：

  LLM 产 tool_calls → _build_tool_calls_response() → {"type": "action"}
  LLM 仅文本        → _build_answer_response()     → {"type": "answer"}
  流异常/出错       → _yield_error_response()      → {"type": "error"}
"""

import json
from typing import Optional

from app.llm.core import LLMResponseError, create_payload_chunk
from app.logger import logger
from app.logger.prompt_logger import get_prompt_logger
from app.tools.tool_constants import RESPONSE_PREVIEW_LIMIT_CHARS
from app.utils.text_utils import (
    truncate_text,  # 2026-10-06 小欧 P1-02: response_content 截断预览复用公共函数
)


def _resolve_chunk_model(agent):
    """解析 chunk_model — 任务级快照优先(三堂会审, 同 react_step 判别); _task_llm_model 缺省回退 llm_client.llm_model
    — 小欧 2026-09-06"""
    return getattr(agent, "_task_llm_model", None) or getattr(agent.llm_client, "llm_model", None)


def _build_tool_calls_response(full_content, tool_calls_result, usage_data, agent, full_reasoning="", reasoning_items=None):
    """构建action类型响应 — 小欧 2026-06-25 抽取_log_llm_response"""
    for tc in tool_calls_result:
        if "tool_params" in tc and tc["tool_params"] is None:
            logger.warning(f"[LLM] 生成残缺tool_call: {tc.get('tool_name', '?')} tool_params为None, 由工具层降级校验")
    first = tool_calls_result[0]
    built_tool_calls = []
    for tc in tool_calls_result:
        for call in tc.get("tool_calls", []):
            if isinstance(call, dict):
                built_tool_calls.append(call)

    _pending_calls = []
    for tc in tool_calls_result[1:]:
        _pending_calls.append({
            "tool_name": tc.get("tool_name", ""), "tool_params": tc.get("tool_params") or {},
            "_tool_call_id": tc.get("tool_call_id") or "",
            "_repair_warning": tc.get("_repair_warning", ""),
            "params_raw_str": tc.get("params_raw_str", ""),   # 并行调用各自原始串透传 — 小欧 2026-08-23
        })

    logger.info(f"[LLM] 原始响应(action): tool={first.get('tool_name','?')}, parallel={len(_pending_calls)}")
    full_content = full_content.strip()
    full_reasoning = full_reasoning.strip()
    assembled = {"content": full_content, "reasoning": full_reasoning, "tool_calls": built_tool_calls}
    _log_llm_response(agent, json.dumps(assembled, ensure_ascii=False), "action", usage_data,
                      tool_name=first.get("tool_name", "?"), parallel_calls=len(_pending_calls))
    result = {
        "type": "action", "thought": full_content, "reasoning": full_reasoning,
        "fc_context": {"tool_call_id": first.get("tool_call_id") or "", "tool_calls": built_tool_calls, "llm_content": full_content, "llm_reasoning": full_reasoning, "llm_reasoning_items": reasoning_items or []},  # 2026-07-19 小欧 新增/传递 llm_reasoning；2026-12-10 小欧 增 llm_reasoning_items 推理闭环 sidecar
        "_pending_calls": _pending_calls, "tool_name": first.get("tool_name", ""),
        "tool_params": first.get("tool_params") or {}, "tool_call_id": first.get("tool_call_id") or "",
        "params_raw_str": first.get("params_raw_str", ""),   # 主调用原始 arguments 串透传; 源=D0 base_service — 小欧 2026-08-23
        "_repair_warning": first.get("_repair_warning", ""),
    }
    if usage_data is not None:  # 2026-07-22 - 小欧 - 修复: usage 为 None 时不添加 null 字段
        result["usage"] = usage_data
    # chunk 产物即 StreamChunk(create_payload_chunk 工厂构造, payload 装 result dict 全保真) — 小欧 2026-09-06
    return create_payload_chunk(_resolve_chunk_model(agent), result)


def _log_llm_response(agent, assembled_json, response_type, usage_data, finish_reason=None, **extra):
    """统一LLM响应日志 — 小欧 2026-06-25 SRP提取"""
    if finish_reason is None:
        finish_reason = "tool_calls" if response_type == "action" else "stop"
    # 2026-10-06 小欧 修 P1-02: 契约要求 response_content=截断预览 / raw_response=完整不截断
    #   (prompt_logger.log_llm_response docstring 明述), 原两者同传 assembled_json →
    #   落盘「解析结果」恒等于「原始响应」且体积翻倍; 截断复用公共 truncate_text(复用优先)
    _preview, _ = truncate_text(assembled_json, RESPONSE_PREVIEW_LIMIT_CHARS)
    get_prompt_logger().log_llm_response(
        round_number=agent.llm_call_count, response_content=_preview,
        raw_response=assembled_json, response_type=response_type,
        finish_reason=finish_reason,
        extra_info={**extra, "usage": usage_data} if usage_data else {**extra},
    )


def _format_response_error(e: "LLMResponseError") -> str:
    """格式化LLM响应错误为前端友好信息 — 小沈 2026-07-17"""
    return f"模型响应解析失败：{e.message}"  # 2026-09-17 小欧 去LLM前缀改口语, 与base_service tool_calls文案联动 — 小欧-2026-09-17


def _yield_error_response(error_msg: str, agent, exc: Optional[BaseException] = None, exc_type: str = ""):
    """统一错误响应构建 — 小健 2026-06-18 DRY提取

    type="error" 的含义: LLM 流式调用出现异常/出错,agent 以此终止任务并设 FAILED。
    由 _dispatch_handler(react_cycle.py) 分派到 handle_answer() 的 error 分支。"""
    # 【E-4修复】返回type:error,DispatchHandler的error分支处理 — 小欧 2026-06-28
    # M5: 空消息场景补强诊断上下文(exc类型/分类), 防根因丢失 — 小欧 2026-07-16
    diag = f" | exc={type(exc).__name__}" if exc else (f" | type={exc_type}" if exc_type else "")
    # 2026-11-04 小欧 - rate_limit属外部瞬态限速,L1/L2重试自愈(对齐llm_call.py:340降级先例); 致死类仍ERROR
    (logger.warning if exc_type == "rate_limit" else logger.error)(f"[LLM] {error_msg}{diag}")
    _log_llm_response(agent, error_msg, "error", None, finish_reason="error")
    # chunk 产物即 StreamChunk(工厂构造, payload 装 {"type":"error",...} 全保真) — 小欧 2026-09-06
    return create_payload_chunk(
        _resolve_chunk_model(agent),
        {"type": "error", "content": error_msg, "error_type": exc_type},
    )


def _build_answer_response(full_content, full_reasoning, usage_data, agent, finish_reason=None, reasoning_items=None):
    """构建answer类型响应 — 小欧 2026-06-25 抽取_log_llm_response
    
    type="answer" 的含义: agent 推断 LLM 已完成任务(无 tool_calls,仅文本输出),
    将此文本作为任务最终答复,后续由 handle_answer() → FinalStep 结束循环。
    — 小欧 2026-07-19 新增 finish_reason 参数(API最后chunk回传:stop/length/content_filter)"""
    logger.info("[LLM] 原始响应(answer):\n")
    full_content = full_content.strip()
    full_reasoning = full_reasoning.strip()
    assembled = {"content": full_content, "reasoning": full_reasoning}
    _log_llm_response(agent, json.dumps(assembled, ensure_ascii=False), "answer", usage_data, finish_reason=finish_reason)
    result = {"type": "answer", "content": full_content, "reasoning": full_reasoning, "finish_reason": finish_reason}
    if reasoning_items:
        result["reasoning_items"] = reasoning_items  # 2026-12-10 小欧 推理闭环 sidecar 随答复落历史（空不带出，chat 路径零污染）
    if usage_data is not None:  # 2026-07-22 - 小欧 - 修复: usage 为 None 时不添加 null 字段
        result["usage"] = usage_data
    # chunk 产物即 StreamChunk(create_payload_chunk 工厂构造, payload 装 answer dict 全保真) — 小欧 2026-09-06
    return create_payload_chunk(_resolve_chunk_model(agent), result)
