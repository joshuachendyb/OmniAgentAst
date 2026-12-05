# -*- coding: utf-8 -*-
"""
subagent — 子Agent委托工具实现（入口函数名 delegateagent 与工具名同源）
小欧 2026-11-27

核心逻辑：
  1. 从 ContextVar 取 delegate_callback（入口层注入）
  2. 调 callback(agent, description, prompt, context, background, model)
  3. callback 内部：查 SubagentRegistry → 创建子 Agent → 跑 ReAct → 回传摘要 + usage（同步等待 / 后台异步）
  4. 工具层零越层：不 import services/agent，只消费 ContextVar 回调
小欧 2026-11-28 收口回调返回体形状：非字典回传走既有错误分支，摘要缺失按空串处理，
避免异常穿出工具入口
小欧 2026-11-28 异步委托：status=running 视为成功启动，返回 delegate_id；完成走 inbox
2026-11-28 小欧 - 整改出口：抽 builder 三态复用，summary 动词取 tool_zh、口径统一；
  status 五字段齐全；duration_ms/metrics 归位 llm_data；data 去入参回显；action.params 补全；计时改 perf_counter
2026-11-28 小欧 - 补 callback 缺失/异常两支失败 data={}；description 去默认值与 Schema 对齐
2026-11-28 小欧 - 补 tool 内入口归一化：硬错误拒绝，context 键数超限记 warning
2026-11-28 小欧 - data 收敛为只放 final.response；usage 三字段移入 llm_data.metrics.usage.value 供父账合并
2026-11-28 小欧 - summary 特殊化：llm_data.summary 按上限截断(上下文隔离, 省略号留痕)，data 的 final.response 全文不截
2026-11-28 小欧 - summary 目标文案改"委派subagent"，与工具注册名一致
2026-11-29 小欧 - error 文案整改：回调缺失改人话并给可执行出路，summary 带错误要点，统一"子 Agent"空格
2026-11-29 小欧 - warning 文案整改：hint 改为 LLM 可执行动作，detail 说明回传摘要已缩短、完整结论见详情
2026-11-29 小欧 - 抽 _elapsed_ms 统一耗时计算；失败态不混入警告文案（避免谎报结果详情）
2026-11-29 小欧 - 参数名对齐业界：subagent_type→agent、run_in_background→background
2026-11-29 小欧 - total_tokens 缺失按分项回算；summary 截断计入省略号守住长度上限
2026-12-02 小欧 - 对齐 opencode 2.2.5: model 空值(None/空dict/空串)视为未传回落父模型; summary 嵌入 state 结构化标识(保留中文口径与前端展示, 不退化)
2026-12-02 14:17:53 小欧 - 空摘要补 NO_TEXT 兜底；后台返回文案补禁止 sleep/poll/询问状态/重复工作
2026-12-05 23:26 小欧 - 回传通道整改: result 按语义拆 content/error_message/message(一名一义), data 正文键名统一 content; 失败正文取带 error_type 前缀的 content 并按错误类型给 hint; running 中间态不泄露到工具返回层, data 只留 delegate_id/message
2026-12-05 23:53 小欧 - 文案精装修: 状态词只在 formatter 观察行前缀出现一次(summary 去掉重复状态词); 失败观察行剥尾部建议句、hint 只给新动作; running 提示两句化; warnings 提示一句化; 参数校验空 agent 显示占位符
2026-12-06 00:36 小欧 - summary 职责回归: 成功态 llm_data.summary 放结论摘要(原误改为统计数字串), 统计归 metrics; 失败态 code/message/detail 三者同源 error_type(超时经 reason 归一, 不再被外层状态覆盖成泛化码); 注释与编辑历史同步修正
"""
import time
from typing import Any, Dict, List, Optional, Tuple

from app.tools.context import get_current_delegate_callback
from app.tools.tool_constants import (
    ERR_DELEGATE,
    ERR_INVALID_PARAMS,
    SUBAGENT_CONTEXT_MAX_KEYS,
    SUBAGENT_MODEL_KEYS,
    SUBAGENT_SUMMARY_MAX_CHARS,
)
from app.tools.tool_response import build_error, build_success, build_warning

# 子 Agent 完成但无文本时的回传兜底 — 小欧 2026-12-02
NO_TEXT = "子 Agent 完成但未返回文本结果。"


def _normalize_params(
    agent: str,
    prompt: str,
    description: str,
    context: Optional[Dict[str, Any]],
    background: bool,
    model: Optional[Dict[str, Any]],
) -> Tuple[Dict[str, Any], str, List[str]]:
    """subagent 参数归一化(校验+context键数告知)，返回(归一化参数, 硬错误, 警告) — 小欧 2026-11-29
    返回 (归一化参数, 硬错误文案, 警告列表); 硬错误非空即拒绝, context 键数超限记 warning 继续。
    agent 存在性校验在 runner(回可用列表), 此处不重复查表以免两处口径漂移。
    """
    warnings: List[str] = []
    norm: Dict[str, Any] = {}

    if not isinstance(agent, str) or not agent.strip():
        return {}, "agent 必须是非空字符串", warnings
    norm["agent"] = agent

    if not isinstance(prompt, str) or not prompt.strip():
        return {}, "prompt 必须是非空字符串（执行规范：怎么做）", warnings
    norm["prompt"] = prompt

    if not isinstance(description, str) or not description.strip():
        return {}, "description 必须是非空字符串（任务描述：做什么）", warnings
    norm["description"] = description

    if context is None:
        norm["context"] = None
    else:
        if not isinstance(context, dict):
            return {}, "context 必须是键值对字典", warnings
        items = list(context.items())
        if len(items) > SUBAGENT_CONTEXT_MAX_KEYS:
            warnings.append(
                f"context {len(items)} 键，超上限 {SUBAGENT_CONTEXT_MAX_KEYS}，已全量传递"
            )
        norm_context: Dict[str, str] = {}
        for k, v in items:   # 全量透传，不截断 — 小欧 2026-11-29
            norm_context[str(k)] = str(v)
        norm["context"] = norm_context

    if not isinstance(background, bool):
        return {}, "background 必须是布尔值", warnings
    norm["background"] = background

    if not model:  # None / 空 dict / 空串 均视为未传，回落 config/父模型 — 小欧 2026-12-02
        norm["model"] = None
    else:
        if not isinstance(model, dict):
            return {}, "model 必须是 {provider, model} 字典", warnings
        extra = set(model.keys()) - SUBAGENT_MODEL_KEYS
        if extra:
            return {}, f"model 含未知字段 {sorted(extra)}, 只允许 provider/model", warnings
        missing = SUBAGENT_MODEL_KEYS - set(model.keys())
        if missing:
            return {}, f"model 缺少必填字段 {sorted(missing)}", warnings
        for key in SUBAGENT_MODEL_KEYS:
            if not isinstance(model[key], str) or not model[key].strip():
                return {}, f"model.{key} 必须是非空字符串", warnings
        norm["model"] = model

    return norm, "", warnings


def _build_action_params(
    agent: str,
    prompt: str,
    description: str,
    context: Optional[Dict[str, Any]],
    background: bool,
    model: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """本次入参快照：键用原始参数名，只放非空值 — 小欧 2026-11-28"""
    params: Dict[str, Any] = {
        "agent": agent,
        "description": description,
        "prompt": prompt,
    }
    if context:
        params["context"] = context
    if background:
        params["background"] = True
    if model:
        params["model"] = model
    return params


def _build_subagent_llm_data(
    exec_code: str,
    duration_ms: int,
    agent: str,
    params: Dict[str, Any],
    message: str,
    result_text: str = "",
    code: str = "",
    detail: str = "",
    hint: str = "",
    metrics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """subagent 的 llm_data 单一构造出口 — 小欧 2026-11-28
    summary 统一"委派subagent(<agent>, state=<exec_code>)，<结论摘要>"口径: 人读状态词在 message, 由 formatter 观察行渲染 — 小欧 2026-12-05;
    summary 只承载结论摘要(此处按上限截断+省略号), 全文归 data.content, 统计归 metrics — 小欧 2026-12-06;
    status 五字段齐全，message 由调用处写死状态词；duration_ms/metrics 归 llm_data
    """
    status = {
        "exec_code": exec_code,
        "message": message,
        "code": code,
        "detail": detail,
        "hint": hint,
    }
    # 上下文隔离：llm_data.summary 给父LLM的回传摘要按上限截断并留省略号；data 的 final.response 全文不截 — 小欧 2026-11-28
    # 2026-11-29 小欧 - 省略号占 1 字，正文截到上限-1，保证含省略号总长不超上限
    _summary_text = result_text or NO_TEXT
    if len(_summary_text) > SUBAGENT_SUMMARY_MAX_CHARS:
        _summary_text = _summary_text[:SUBAGENT_SUMMARY_MAX_CHARS - 1] + "…"
    return {
        # summary 只放结论摘要(上层已截断); 人读状态词在 message, 由 formatter 观察行渲染 — 小欧 2026-12-06
        "summary": f"委派subagent({agent}, state={exec_code})，{_summary_text}",
        "action": {"tool": "subagent", "tool_zh": "委派", "params": params},
        "status": status,
        "duration_ms": duration_ms,
        "metrics": metrics or {},
    }


def _build_metrics(steps: int, usage: Dict[str, Any]) -> Dict[str, Any]:
    """steps/usage 关键量转 {value, text} 形；usage 三字段原生存 value 供父账合并 — 小欧 2026-11-28
    前端按 {text, value} 渲染标签，tool_executor 读 usage.value 记账，两处共用同一槽位不重复
    """
    if not usage and not steps:
        return {}
    metrics: Dict[str, Any] = {
        "steps": {"value": steps, "text": f"{steps}步"},
    }
    if isinstance(usage, dict) and usage:
        prompt = usage.get("prompt_tokens", 0)
        completion = usage.get("completion_tokens", 0)
        # 2026-11-29 小欧 - total_tokens 缺省时按分项回算，避免展示 0 与分项矛盾
        #   （prompt/completion 均 0 时保留原值 0，不臆造用量）
        total = usage.get("total_tokens")
        if not isinstance(total, (int, float)) or isinstance(total, bool):
            total = prompt + completion
        metrics["usage"] = {
            "value": {
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "total_tokens": total,
            },
            "text": f"{total} tokens",
        }
    return metrics


def _elapsed_ms(start: float) -> int:
    """统一耗时计算(perf_counter 差值)，四处出口共用 — 小欧 2026-11-29"""
    return int((time.perf_counter() - start) * 1000)


async def delegateagent(
    agent: str,
    prompt: str,
    description: str,
    context: Optional[Dict[str, Any]] = None,
    background: bool = False,
    model: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """委托子 Agent 执行任务 — 工具入口"""
    start = time.perf_counter()
    norm, err, warnings = _normalize_params(agent, prompt, description, context, background, model)
    if err:
        return build_error(data={}, llm_data=_build_subagent_llm_data(
            "error", _elapsed_ms(start), agent or "?",
            _build_action_params(agent, prompt, description, context, background, model),
            "参数错误", result_text="参数错误", code=ERR_INVALID_PARAMS, detail=err,
            hint="补齐必填项：agent/prompt/description 非空，context 为字典，model 仅 provider/model",
        ))

    agent = norm["agent"]
    prompt = norm["prompt"]
    description = norm["description"]
    context = norm["context"]
    background = norm["background"]
    model = norm["model"]
    params = _build_action_params(agent, prompt, description, context, background, model)
    # 警告只来自 context 键数偏多；文案用人话，且不声称"见结果详情"（失败态没有结果详情）
    trunc_detail = "；".join(warnings) if warnings else ""
    trunc_hint = "结论见详情；下次可少传 context 条目" if warnings else ""

    # 取回调（tool_executor 入口层注入）
    callback = get_current_delegate_callback()
    if callback is None:
        return build_error(data={}, llm_data=_build_subagent_llm_data(
            "error", _elapsed_ms(start), agent, params, "失败",
            result_text="委托不可用", code=ERR_DELEGATE, detail="当前环境未启用子 Agent 委托能力",
            hint="自行完成或改用其他工具，勿重复委托",
        ))

    try:
        result = await callback(**norm)   # norm 键与 run_delegate 形参一致，透传已归一化的干净参数
        if not isinstance(result, dict):
            raise TypeError(f"委托回调返回非法形状: {type(result).__name__}")
    except Exception as e:
        return build_error(data={}, llm_data=_build_subagent_llm_data(
            "error", _elapsed_ms(start), agent, params, "失败",
            result_text="委托调用异常", code=ERR_DELEGATE, detail=str(e),
            hint="换其他 agent 重试或自行处理",
        ))

    duration_ms = _elapsed_ms(start)
    status = result.get("status", "failed")
    code = "warning" if warnings else "success"
    message = "完成但有警告" if warnings else "成功"
    # status=running 为后台启动成功；完成经 inbox 回灌
    if status == "running":
        _delegate_id = result.get("delegate_id", "")
        llm_data = _build_subagent_llm_data(
            code, duration_ms, agent, params, "已启动",
            result_text=f"{_delegate_id}，详见详情",
            detail=trunc_detail, hint=trunc_hint,
        )
        # running 是 runner 内部中间态, 不泄露到工具返回层(那里只有 success/warning/error) — 小欧 2026-12-05
        data = {
            "delegate_id": _delegate_id,
            "message": str(result.get("message", "")),
        }
        if warnings:
            return build_warning(data=data, llm_data=llm_data)
        return build_success(data=data, llm_data=llm_data)
    if status == "success":
        _content = result.get("content") or ""
        _usage = result.get("usage", {})
        _steps = result.get("steps", 0)
        # summary 放结论摘要(builder 内按上限截断+省略号), data.content 放全文, 统计归 metrics — 小欧 2026-12-06
        llm_data = _build_subagent_llm_data(
            code, duration_ms, agent, params, message,
            result_text=_content,
            detail=trunc_detail, hint=trunc_hint, metrics=_build_metrics(_steps, _usage),
        )
        data = {"content": _content}   # 正文全文唯一出口: observation 详情行渲染
        if warnings:
            return build_warning(data=data, llm_data=llm_data)
        return build_success(data=data, llm_data=llm_data)
    else:
        _usage = result.get("usage", {})
        _steps = result.get("steps", 0)
        _err_type = str(result.get("error_type") or "")
        if not _err_type and result.get("reason") == "timeout":
            _err_type = "timeout"   # 墙钟超时走 status=error 分支, 靠 reason 归一 — 小欧 2026-12-06
        # 失败正文取带 error_type 前缀的 content; 观察行去尾部建议句, 详情保留全文 — 小欧 2026-12-05
        _detail = str(result.get("content") or result.get("error_message") or "未知原因")
        if _err_type and not _detail.startswith("["):
            _detail = f"[{_err_type}] {_detail}"
        _brief = _detail
        for _suffix in ("，请稍后再试", "，请稍后重试"):
            if _brief.endswith(_suffix):
                _brief = _brief[: -len(_suffix)]
                break
        _result_status = str(result.get("status") or "")
        # code/message/detail 三者同源 _err_type, 严格一一对应 (code 不进 LLM 文本, 供程序消费) — 小欧 2026-12-06
        _code = {
            "rate_limit": "ERR_RATE_LIMIT",
            "quota_exceeded": "ERR_QUOTA_EXCEEDED",
            "timeout": "ERR_TIMEOUT",
        }.get(_err_type, ERR_DELEGATE)
        _fail_message = {
            "rate_limit": "限流失败",
            "quota_exceeded": "配额不足",
            "timeout": "超时失败",
        }.get(_err_type, "委托失败")
        if _err_type in {"rate_limit", "quota_exceeded"}:
            _hint = "也可换模型或 provider，勿原样立即重试"
        elif _result_status == "error":
            _hint = "稍后重试或改为前台执行"
        else:
            _hint = "按原因处理后重试或自行完成"
        return build_error(
            data={},
            llm_data=_build_subagent_llm_data(
                "error", duration_ms, agent, params, _fail_message,
                result_text=_brief, code=_code, detail=_detail, hint=_hint,
                metrics=_build_metrics(_steps, _usage),
            ),
        )
