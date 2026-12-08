# -*- coding: utf-8 -*-
"""
subagent — 子智能体委托工具实现（入口函数名 delegateagent 与工具名同源）
小欧 2026-11-27

核心逻辑：
  1. 从 ContextVar 取 delegate_callback（入口层注入）
  2. 调 callback(agent, description, prompt, context, background, model)
  3. callback 内部：查 SubagentRegistry → 创建子智能体 → 跑 ReAct → 回传摘要 + usage（同步等待 / 后台异步）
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
2026-11-29 小欧 - error 文案整改：回调缺失改人话并给可执行出路，summary 带错误要点，统一"子智能体"空格
2026-11-29 小欧 - warning 文案整改：hint 改为 LLM 可执行动作，detail 说明回传摘要已缩短、完整结论见详情
2026-11-29 小欧 - 抽 _elapsed_ms 统一耗时计算；失败态不混入警告文案（避免谎报结果详情）
2026-11-29 小欧 - 参数名对齐业界：subagent_type→agent、run_in_background→background
2026-11-29 小欧 - total_tokens 缺失按分项回算；summary 截断计入省略号守住长度上限
2026-12-02 小欧 - 对齐 opencode 2.2.5: model 空值(None/空dict/空串)视为未传回落父模型; summary 嵌入 state 结构化标识(保留中文口径与前端展示, 不退化)
2026-12-02 14:17:53 小欧 - 空摘要补 NO_TEXT 兜底；后台返回文案补禁止 sleep/poll/询问状态/重复工作
2026-12-05 23:26 小欧 - 回传通道整改: result 按语义拆 content/error_message/message(一名一义), data 正文键名统一 content; 失败正文取带 error_type 前缀的 content 并按错误类型给 hint; 工具出口只有 success/error/warning 三态, runner 内部 running 状态不外泄, 启动返回 data 只留 delegate_id
2026-12-05 23:53 小欧 - 文案精装修: 状态词只在 formatter 观察行前缀出现一次(summary 去掉重复状态词); 失败观察行剥尾部建议句、hint 只给新动作; running 提示两句化; warnings 提示一句化; 参数校验空 agent 显示占位符
2026-12-06 00:36 小欧 - summary 职责回归: 成功态 llm_data.summary 放结论摘要(原误改为统计数字串), 统计归 metrics; 失败态 code/detail 同源 error_type; message 三态(超时经 reason 归一, 不再被外层状态覆盖成泛化码); 注释与编辑历史同步修正
2026-12-06 07:19 小欧 - 后台启动返回按三态规范整改: 取消四态说法(工具出口只有success/error/warning); message 用规范状态词成功, 行为约束归 status.hint(「建议:」行), summary 去 id/元话语改短状态, data 只留 delegate_id; runner 通知文案去重复标识
2026-12-06 07:25 小欧 - 结构重构(对齐 shell): 后台成功组装抽独立函数, 主函数用 if background 提前 return, 主体只走前台; 逻辑零改动
2026-12-06 07:48 小欧 - 命名整改(名副实): 后台函数名点明"启动成功返回"(不含结论全文)
2026-12-06 08:02 小欧 - 命名对称整改: 前台成功组装从主函数内联抽成独立函数, 与后台成功组装签名一致/命名 sync-background 配对; 主函数三分支全部调独立函数, 逻辑零改动
2026-12-06 08:07 小欧 - 命名整改: 前台成功组装→_build_sync_success_result, 后台→_build_background_success_result(均点明成功态, sync/background 区分前后台); 编辑历史旧名订正为最终名
2026-12-06 08:09 小欧 - 失败组装拆分: 原 _build_error_result 前后台共用文案不同(前台有 error_type 细分/后台启动失败一律委托失败), 拆成 _build_sync_error_result(前台执行失败)+_build_background_error_result(后台启动失败); 四函数对称 sync/background × success/error, 输出逐字不变
2026-12-06 08:32 小欧 - summary口径规范整改: 去 state=<exec_code> 英文码, 改 {前缀}(agent)，结论; 前台前缀委派subagent, 后台前缀后台执行subagent(builder 加 summary_prefix 参数); 修前台超时hint(原"改为前台执行"矛盾→"缩小任务范围后重派")与术语替换副作用文案(启用subagent不可用等)
2026-12-06 08:38 小欧 - 失败hint文案整改: 限流rate_limit→"等待一段时间重试或更换模型/provider", 配额quota_exceeded→"今日额度已用完更换模型/provider后重试", 二者拆开文案(语义不同, 配额等待无意义)
2026-12-06 08:42 小欧 - 正文键名 content→response(对齐 FinalStep.response 来源): 成功态 data={response: 全文}, formatter 专属分支同步判定 data.response 前置不截; LLM 全文出口不变
2026-12-06 08:47 小欧 - 后台启动失败分类整改: 原5种错误一套文案(4种不可重试却给"稍后重试"误导LLM循环撞墙), 按文案关键词分三类(可重试配额/需换配置未知agent+禁止委托/不可重试深度超限+父取消), message/code/hint 各给出路与细分; 用现成 ERR_INVALID_PARAMS/ERR_PERMISSION_DENIED
2026-12-06 08:52 小欧 - 根治分类依据: runner 5处error返回补结构化 error_type, 工具层改按 error_type 分派(文案改了不再失效); 同时整改后台成功分支 P1 message随warnings取"完成但有警告"(与前台对称)/P2 hint标点"。；"重复/P3 delegate_id缺失占位/P4 message缺失补行为约束兜底
2026-12-06 08:57 小欧 - 全局三堂会审整改: 删参数校验分支冗余 summary_prefix(默认值即委派subagent); 清术语残留空格(子智能体+空格)
2026-12-06 11:27 小欧 - 前台执行流程审查整改: _build_sync_error_result 补 construct_failed/blocked_tools/execution_error 三类的 code/message/hint(不可重试类不给"重试"), 与 runner 新 error_type 对齐
2026-12-06 11:32 小欧 - 三堂会审补漏: 入口校验错误(unknown_agent/agent_denied/delegate_depth_exceeded/parent_cancelled)前后台都可能产生, 前台 _build_sync_error_result 也补映射, 与后台同口径细分
2026-12-06 16:52 小欧 - 语义整改: _build_metrics 键 steps→llm_call_count、文案"N步"→"N轮"(值本就是LLM调用轮数非业务步数); 三处调用同步从 runner 的 llm_call_count 键取值, 消除"steps: 16步"失实
"""
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics
import time
from typing import Any, Dict, List, Optional, Tuple

from app.tools.context import get_current_delegate_callback
from app.tools.tool_constants import (
    ERR_DELEGATE,
    ERR_INVALID_PARAMS,
    ERR_PERMISSION_DENIED,
    SUBAGENT_CONTEXT_MAX_KEYS,
    SUBAGENT_MODEL_KEYS,
    SUBAGENT_SUMMARY_MAX_CHARS,
)
from app.tools.tool_response import build_error, build_success, build_warning

# 子智能体完成但无文本时的回传兜底 — 小欧 2026-12-02
NO_TEXT = "子智能体完成但未返回文本结果。"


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
    summary_prefix: str = "委派subagent",
) -> Dict[str, Any]:
    """subagent 的 llm_data 单一构造出口 — 小欧 2026-11-28
    summary 口径 "{summary_prefix}(<agent>)，<结论摘要>": 前台"委派subagent", 后台执行传"后台执行subagent" — 小欧 2026-12-06;
    不带 state=<exec_code> 英文码(LLM 看不懂); 人读状态词在 message 由 formatter 观察行渲染。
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
        # summary 口径: {前缀}(agent)，结论摘要; 前缀区分前台委派/后台执行, 无英文状态码 — 小欧 2026-12-06
        "summary": f"{summary_prefix}({agent})，{_summary_text}",
        "action": {"tool": "subagent", "tool_zh": "委派", "params": params},
        "status": status,
        "duration_ms": duration_ms,
        "metrics": metrics or {},
    }


def _build_metrics(rounds: int, usage: Dict[str, Any]) -> Dict[str, Any]:
    """轮数(llm_call_count)/usage 关键量转 {value, text} 形；usage 三字段原生存 value 供父账合并 — 小欧 2026-12-06
    rounds 来自 _execute_delegate 的 llm_call_count(LLM 调用轮数), 不是业务步数 step_count;
    键名与文案统一轮数口径, 避免 LLM 把轮数误读成步骤数 — 小欧 2026-12-06
    """
    if not usage and not rounds:
        return {}
    metrics: Dict[str, Any] = {
        "llm_call_count": {"value": rounds, "text": f"{rounds}轮"},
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


def _build_sync_success_result(
    result: Dict[str, Any], duration_ms: int, agent: str, params: Dict[str, Any],
    code: str, warnings: list,
) -> Dict[str, Any]:
    """成功态返回组装(前台同步执行完成) — 小欧 2026-12-06
    与 _build_background_success_result 对称(签名一致、sync/background 配对); warnings 非空内部走 build_warning。
    data.content 全文唯一出口, summary 结论摘要, usage/steps 归 metrics。
    """
    _content = result.get("content") or ""
    _usage = result.get("usage", {})
    _rounds = result.get("llm_call_count", 0)
    message = "完成但有警告" if code == "warning" else "成功"
    llm_data = _build_subagent_llm_data(
        code, duration_ms, agent, params, message,
        result_text=_content,
        detail="；".join(warnings) if warnings else "",
        hint="结论见详情；下次可少传 context 条目" if warnings else "",
        metrics=_build_metrics(_rounds, _usage),
    )
    data = {"response": _content}   # 正文全文唯一出口: observation 详情行渲染(键名对齐 FinalStep.response) — 小欧 2026-12-06
    if warnings:
        return build_warning(data=data, llm_data=llm_data)
    return build_success(data=data, llm_data=llm_data)


def _build_sync_error_result(
    result: Dict[str, Any], duration_ms: int, agent: str, params: Dict[str, Any],
) -> Dict[str, Any]:
    """前台执行失败的返回组装 — 小欧 2026-12-06
    与 _build_background_error_result 按前台/后台分开(文案不同: 前台有 error_type 细分, 后台启动失败一律委托失败)。
    code/detail 同源 _err_type; message 三态, 严格一一对应; code 不进 LLM 文本供程序消费。
    """
    _usage = result.get("usage", {})
    _rounds = result.get("llm_call_count", 0)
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
    # 入口校验错误(unknown_agent等)前后台都可能产生, 前台也要与后台同口径细分 — 小欧 2026-12-06
    _code = {
        "rate_limit": "ERR_RATE_LIMIT",
        "quota_exceeded": "ERR_QUOTA_EXCEEDED",
        "timeout": "ERR_TIMEOUT",
        "blocked_tools": ERR_PERMISSION_DENIED,
        "construct_failed": ERR_INVALID_PARAMS,
        "unknown_agent": ERR_INVALID_PARAMS,
        "agent_denied": ERR_PERMISSION_DENIED,
    }.get(_err_type, ERR_DELEGATE)
    _fail_message = {
        "rate_limit": "限流失败",
        "quota_exceeded": "配额不足",
        "timeout": "超时失败",
        "blocked_tools": "工具受限",
        "construct_failed": "构造失败",
        "execution_error": "执行异常",
        "unknown_agent": "agent不可用",
        "agent_denied": "agent不可用",
        "delegate_depth_exceeded": "委托层级超限",
        "parent_cancelled": "委托已取消",
    }.get(_err_type, "委托失败")
    # hint 按可重试性给: 限流/配额/超时/执行异常可重试; 其余不可重试, 不给"重试" — 小欧 2026-12-06
    if _err_type == "rate_limit":
        _hint = "等待一段时间重试，或更换模型/provider"
    elif _err_type == "quota_exceeded":
        _hint = "今日额度已用完，更换模型/provider 后重试"
    elif _err_type == "timeout":
        _hint = "稍后重试或缩小任务范围后重派"
    elif _err_type == "blocked_tools":
        _hint = "换用不含交互工具的子智能体类型，或由主智能体直接完成"
    elif _err_type == "construct_failed":
        _hint = "检查子智能体配置后重派，或由主智能体直接完成"
    elif _err_type == "execution_error":
        _hint = "按报错原因处理后重试或自行完成"
    elif _err_type in ("unknown_agent", "agent_denied"):
        _hint = "改用工具描述里列出的可用子智能体类型，或自行完成任务"
    elif _err_type == "delegate_depth_exceeded":
        _hint = "由主智能体直接完成，勿再嵌套委托"
    elif _err_type == "parent_cancelled":
        _hint = "任务已取消，无需操作"
    elif _result_status == "error":
        _hint = "按报错原因处理后重试或自行完成"
    else:
        _hint = "按原因处理后重试或自行完成"
    _detail_out = _detail
    if _fail_message and _fail_message not in _detail_out and _fail_message not in _hint:
        _detail_out = f"{_fail_message}: {_detail_out}"
    return build_error(
        data={},
        llm_data=_build_subagent_llm_data(
            "error", duration_ms, agent, params, f"失败：{_fail_message}" if _fail_message else "失败",
            result_text=_brief, code=_code, detail=_detail_out, hint=_hint,
            metrics=_build_metrics(_rounds, _usage),
        ),
    )


def _build_background_error_result(
    result: Dict[str, Any], duration_ms: int, agent: str, params: Dict[str, Any],
) -> Dict[str, Any]:
    """后台启动失败的返回组装 — 小欧 2026-12-06
    按 runner 返回的结构化 error_type 分派(不靠 error_message 文案匹配, 文案改了分类不失效):
      可重试(配额满)→稍后重试或改前台; 需换配置(未知agent/禁止委托)→换可用类型或自行完成;
      不可重试(深度超限/父取消)→主Agent直接完成/任务已取消无需操作。
    禁止给不可重试类"稍后重试"(会让 LLM 在 ReAct 循环反复撞墙) — 小欧 2026-12-06
    """
    _usage = result.get("usage", {})
    _rounds = result.get("llm_call_count", 0)
    _detail = str(result.get("error_message") or result.get("content") or "未知原因")
    # 按 error_type 结构化分派; 文案只作 detail, 不参与分类 — 小欧 2026-12-06
    _type = str(result.get("error_type") or "")
    _spec = {
        "background_quota_exceeded": ("配额不足", ERR_DELEGATE, "稍后重试或改为前台执行"),
        "unknown_agent": ("agent不可用", ERR_INVALID_PARAMS, "改用工具描述里列出的可用子智能体类型，或自行完成任务"),
        "agent_denied": ("agent不可用", ERR_PERMISSION_DENIED, "改用工具描述里列出的可用子智能体类型，或自行完成任务"),
        "delegate_depth_exceeded": ("委托层级超限", ERR_DELEGATE, "由主智能体直接完成，勿再嵌套委托"),
        "parent_cancelled": ("委托已取消", ERR_DELEGATE, "任务已取消，无需操作"),
    }
    _message, _code, _hint = _spec.get(_type, ("委托失败", ERR_DELEGATE, "按报错原因处理后重试或自行完成"))
    _detail_out = _detail
    if _message and _message not in _detail_out and _message not in _hint:
        _detail_out = f"{_message}: {_detail_out}"
    return build_error(
        data={},
        llm_data=_build_subagent_llm_data(
            "error", duration_ms, agent, params, f"失败：{_message}" if _message else "失败",
            result_text=_detail, code=_code, detail=_detail_out,
            hint=_hint,
            metrics=_build_metrics(_rounds, _usage),
            summary_prefix="后台执行subagent",
        ),
    )


def _build_background_success_result(
    result: Dict[str, Any], duration_ms: int, agent: str, params: Dict[str, Any],
    code: str, warnings: list,
) -> Dict[str, Any]:
    """后台委托"启动成功"返回组装(独立分支, 对齐 shell 的 if background 提前 return) — 小欧 2026-12-06
    三态自洽: status=running→success/warning(已受理, 结论走 inbox 回灌); 其余→error(启动失败, 走 _build_background_error_result)。
    成功分支行为约束归 status.hint「建议:」行; data 只留 delegate_id; summary 短状态不重复标识。
    命名: 与前台 _build_sync_success_result 对称; 后台完成不经工具层(走 inbox), 此处只组启动成功返回 — 小欧 2026-12-06
    """
    if result.get("status") != "running":
        return _build_background_error_result(result, duration_ms, agent, params)
    # message 随 warnings 取规范状态词(与前台 _build_sync_success_result 对称) — 小欧 2026-12-06
    message = "完成但有警告" if code == "warning" else "成功"
    # runner 通知文案是行为约束; 缺失时补兜底, 保证 LLM 拿到"别轮询"约束 — 小欧 2026-12-06
    _runner_msg = str(result.get("message") or "").strip()
    if not _runner_msg:
        _runner_msg = "后台任务已启动，完成后自动通知。不要轮询或重复执行；继续不重叠工作，或告知用户后结束本轮。"
    if warnings:
        # 避免 "。；" 重复标点: runner 文案以句号结尾时直接追加分句 — 小欧 2026-12-06
        _sep = "" if _runner_msg.endswith(("。", "；", ";")) else "；"
        _hint = _runner_msg + _sep + "下次可少传 context 条目"
    else:
        _hint = _runner_msg
    llm_data = _build_subagent_llm_data(
        code, duration_ms, agent, params, message,
        result_text="已启动，结果后续通知",
        detail="；".join(warnings) if warnings else "", hint=_hint,
        summary_prefix="后台执行subagent",
    )
    # delegate_id 缺失兜底: running 必带 id, 异常时给占位避免空值 — 小欧 2026-12-06
    _delegate_id = str(result.get("delegate_id") or "")
    if not _delegate_id:
        _delegate_id = "(未返回标识)"
    data = {"delegate_id": _delegate_id}
    if warnings:
        return build_warning(data=data, llm_data=llm_data)
    return build_success(data=data, llm_data=llm_data)


async def delegateagent(
    agent: str,
    prompt: str,
    description: str,
    context: Optional[Dict[str, Any]] = None,
    background: bool = False,
    model: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """委托子智能体执行任务 — 工具入口"""
    start = time.perf_counter()
    norm, err, warnings = _normalize_params(agent, prompt, description, context, background, model)
    if err:
        return build_error(data={}, llm_data=_build_subagent_llm_data(
            "error", _elapsed_ms(start), agent or "?",
            _build_action_params(agent, prompt, description, context, background, model),
            "失败：参数错误", result_text="参数错误", code=ERR_INVALID_PARAMS, detail=err,
            hint="补齐必填项：agent/prompt/description 非空，context 为字典，model 仅 provider/model",
        ))

    agent = norm["agent"]
    prompt = norm["prompt"]
    description = norm["description"]
    context = norm["context"]
    background = norm["background"]
    model = norm["model"]
    params = _build_action_params(agent, prompt, description, context, background, model)

    # 取回调（tool_executor 入口层注入）
    callback = get_current_delegate_callback()
    if callback is None:
        return build_error(data={}, llm_data=_build_subagent_llm_data(
            "error", _elapsed_ms(start), agent, params, "失败",
            result_text="当前环境未启用subagent委托能力", code=ERR_DELEGATE, detail="当前环境未启用子智能体委托能力",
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
    # 与 shell 同构: if background 提前 return 到独立函数, 主函数主体只走前台 — 小欧 2026-12-06
    if background:
        return _build_background_success_result(result, duration_ms, agent, params, code, warnings)
    if status == "success":
        return _build_sync_success_result(result, duration_ms, agent, params, code, warnings)
    return _build_sync_error_result(result, duration_ms, agent, params)
