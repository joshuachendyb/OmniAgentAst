# -*- coding: utf-8 -*-
"""
tool_executor — 工具执行逻辑

从universal_agent拆出 — 小沈 2026-06-17
"""

# 编辑历史:
# 2026-08-05 小欧 修复: auto_inject_from_search只对未加载分类调load_category并尊重返回值, 去掉对已加载分类的多余重复调用; 空实现分类不再被误标为已加载
# 2026-08-12 小欧 execute_tool 入口注入安全 hooks(经 ContextVar, try/finally reset),
#   并行/顺序两分支工具内 get_current_hooks() 读到注入值; getattr 通道支持子类自定义 hooks(OCP)
# 2026-08-13 小欧 A4收尾解耦: execute_tool 显式接收 retry_engine 依赖(去除对 agent._retry_engine 私有字段的强耦合, KISS-DIRECT);
#   两调用方(action_handler/tool_facade)显式传入同一引擎对象, 行为不变, 无退化; searchtool 自动注入仍走 agent 内部状态(领域正确)
# 2026-08-23 小欧 execute_tool 加 on_attempt_recorded 形参并
#   双分支透传(parallel→try_once / 顺序→execute_tool_with_retry)——补透传链缺跳, 缺此 kwargs 调用必 TypeError
# 2026-10-19 小欧 缺库守卫: 注册期不可用的工具不回 retry_engine(免缺库被当瞬态失败反复重试),
#   改走一次运行期惰性自愈; 自愈的 pip 是同步阻塞 IO, 经 to_thread 卸载, 并加冷却窗防每次调用都起 pip。
# 2026-10-19 小欧 装包进度播报: pip 动辄数十秒, 期间 SSE 无帧则用户只见转圈、与卡死无异。装包经 to_thread
#   后事件循环空出, 才能在装前发一条 MetaStep(type=installing) 到前端任务信息条(文案只报在装哪些包)。
# 2026-10-19 小欧 播报文案补工具名: 原为"正在安装依赖 html2text", 用户不知是哪个工具触发的。
#   现为"正在为 <tool> 安装依赖 <pkgs>"(为哪个工具/装哪些包/进行中); 不带安装指令——
#   该条给用户看, 用户不执行命令; 要执行的 LLM 走缺库错误体 hint, 那里才有完整指令。
# 2026-10-20 15:45 小欧 纯文本任务LLM通道注入(北京老陈令, fetchpage prompt提取用): execute_tool 持 agent,
#   注入压缩摘要同源 call_llm_text_task 闭包到 tools/context 的 _current_text_task ContextVar(hooks 同款
#   try/finally reset 管道); 工具层守护禁 tools→app.services, 故工具内只经 get_current_text_task 消费回调,
#   零越层。agent 无 llm_client 不注入(工具自降级); 并行/顺序两分支统一覆盖。
# 2026-10-25 小欧 - 通知信封收敛: 删除模块级 _emit_notice 重复实现, 改调 agent._step_emitter.emit_notice();
#   _emit_installing 文案不变, 调用点3处统一迁移 — 小欧-2026-10-25
# 2026-10-25 小欧 - taskinfo 文案压缩(≤15汉字): installing notice 去冗余词, 工具名移括号 — 小欧-2026-10-25
# 2026-10-25 小欧 - notice 调用点 log-print 补齐: 装包事前/成功补 logger.info, 失败补 logger.warning;
#   业务层日志提供模块级上下文(工具名+缺失包列表), 与 emit_notice 基础设施级 log_and_print 互补不冗余 — 小欧-2026-10-25
# 2026-10-26 小沈 - 注入notice回调(同text_task模式): 持agent注入emit_notice闭包到_current_notice_callback ContextVar;
#   工具经get_current_notice_callback消费, 未注入返None降级。
# 2026-11-18 商量 - 注入question阻塞问询回调(同notice模式): 持agent注入发射器ask_question闭包, try/finally reset;
#   工具层零越层, 未注入自行降级。
# 2026-11-19 小欧 - _invoke_notice 加 items 形参, 透传 emit_notice(schedule 清单经 notice 下发); 其它调用不变。
# 2026-11-19 小欧 - _invoke_notice 加 only_event 形参(默认 False), 透传 emit_notice(schedule error 仅事件列表); 其它调用不变。
# 2026-11-20 小欧 - 注入 generation 回调(生图/生视频): 闭包调 services/agent/media_generate.invoke_generate, try/finally reset; 工具层零越层拿产物
# 2026-11-20 小欧 - generation 回调闭包补传 session_id(agent._start_meta), 供 b64 产物(如 SenseNova)落盘为会话 attachment

# 2026-11-22 小欧 - execute_tool 消费/清理沙箱预检纯静态结果: 入口读 get_current_precheck_info 并重新 set 到当前
#   作用域(跨 await 边界), finally reset; 供 shell 等 tool 消费, 零越层未注入自行降级。
# 2026-11-25 商量 - 注入发起会话ID set_current_session_id(源同 _sid=agent._start_meta, 空串归一 None),
#   timer_set 等工具消费——定时器触发时回到发起会话创建任务; finally reset 防跨工具泄漏。
# 2026-11-28 小欧 - 委托回调注入：按归一名仅在 delegateagent 调用期注入，finally 按 token 守卫 reset；
#   同一 finally 内还要把子智能体 用量并入父账（成功失败都记）。
# 2026-11-28 小欧 - usage 合并容错：子用量非 dict 直接 no-op，脏数值安全归一为 0，不因记账击穿委托结果。
# 2026-11-28 小欧 - 委托用量合并函数转公开 merge_delegate_usage：异步后台路径(委托运行器)跨模块调用，
#   私有名下划线不再被外部 import，封装边界与调用关系一致。
# 2026-12-03 07:41 小欧 - session_id 继承断裂修复: _sid 读 _start_meta 为空时回退 get_current_session_id()
#   (copy_context 从父继承), 不再 set None 抹掉父会话ID; 不碰 _start_meta 属性本身以免触发 token 累计分支重复计数。
# 2026-12-03 08:10 小欧 - 权限拒绝分支 ContextVar 泄漏修复: 权限判定前置到任何 ContextVar 注入之前, deny/ask 直接返回,
#   不再注入 hooks/text/notice/question/generate/session/delegate 七个 token; 原早退只 reset permissions, 其余残留违反 finally 防泄漏契约。
#   同时对 ruleset 做 list 契约校验(与 subagent_config 同口径), 非法/未注入一律不判定。
# 2026-12-12 小欧 - 权限拒绝错误体改走build_synthetic_llm_data统一出口(体外合成llm_data收口), 字段内容不变
# 2026-12-12 小欧 - 权限拒绝message经msg_suffix追加短句(失败：权限被拒绝)

import asyncio
import time
from typing import Any, Callable, Dict, List, Optional, Set

from app.db import db
from app.logger import logger
from app.safety.default_hooks import (
    DefaultToolSecurityHooks,  # A1: 默认 hooks 转发壳 — 小欧 2026-08-12
)
from app.services.agent.llm_call import (
    call_llm_text_task,  # 2026-10-20 小欧 通用纯文本调用(全系统发起LLM调用唯一入口层, llm_call.py)
)
from app.services.agent.media_generate import invoke_generate  # 2026-11-20 小欧 生图/生视频回调实现
from app.services.agent.tool_cache_manager import invalidate_tool_cache, patch_search_desc
from app.services.chat import storage
from app.tools.context import (
    get_current_precheck_info,  # 2026-11-22 小欧 - 沙箱预检纯静态结果消费
    get_current_session_id,  # 2026-12-03 小欧 - session_id 继承断裂修复: 子智能体 无 _start_meta 时回退克隆上下文继承值
    reset_current_delegate_callback,  # 2026-11-28 小欧 - 委托回调
    reset_current_generate_callback,  # 2026-11-20 小欧 - 生成回调
    reset_current_hooks,
    reset_current_notice_callback,
    reset_current_permissions,  # 2026-11-29 小欧 - 子智能体权限ruleset
    reset_current_question_callback,
    reset_current_session_id,  # 2026-11-25 商量 - 发起会话ID
    reset_current_text_task,
    set_current_delegate_callback,  # 2026-11-28 小欧 - 委托回调
    set_current_generate_callback,  # 2026-11-20 小欧 - 生图/生视频回调
    set_current_hooks,
    set_current_notice_callback,  # A1 安全hooks + 2026-10-20 纯文本LLM回调 + 2026-10-26 notice回调 — 小欧/小沈
    set_current_permissions,  # 2026-11-29 小欧 - 子智能体权限ruleset
    set_current_precheck_info,  # 2026-11-22 小欧 - 沙箱预检纯静态结果注入
    set_current_question_callback,  # 2026-11-18 商量 - question 阻塞问询回调
    set_current_session_id,  # 2026-11-25 商量 - 发起会话ID(供 timer_set 等工具回会话建任务)
    set_current_text_task,
)
from app.tools.permission_rules import (
    check as check_permissions,  # 2026-11-29 小欧 - 声明式权限判定
)
from app.tools.tool_constants import ERR_PERMISSION_DENIED  # 2026-11-29 小欧 - 权限拒绝错误码
from app.tools.tool_response import (
    build_error,  # 2026-11-29 小欧 - 权限拒绝错误体
    build_synthetic_llm_data,  # 2026-12-12 小欧 - 体外合成llm_data统一出口
    is_success,
)
from app.tools.tool_types import ToolCategory
from app.tools.tools_alias_mapper import normalize_tool_name  # 2026-11-28 小欧 - 委托判据按归一名

#: 缺库自愈冷却窗(秒): 装不上时窗内不再重复起 pip, 直接回缺库契约。
#: 取值权衡: pip 冷启动+下载常需数十秒, 窗太小则每次工具调用都拖一次 pip 阻塞。
_HEAL_COOLDOWN_SEC = 300.0
#: 各工具上次自愈尝试的时刻(模块级, 进程生命周期内有效)。
_last_heal_attempt: Dict[str, float] = {}


async def execute_tool(agent, tool_name: str, tool_params: Dict[str, Any],
                       retry_engine: Any,
                       parallel: bool = False,
                       on_retry_started: Optional[Callable] = None,
                       on_attempt_recorded: Optional[Callable] = None) -> Dict[str, Any]:
    """执行工具（单入口）— 根据parallel参数分派try_once或带重试执行

    职责（SRP：只决定「执行方式」，不重写重试逻辑）：
    1. parallel=True → 调retry_engine.try_once() → 一次执行，不重试
       适用场景：action_handler并行分支（asyncio.gather），瞬态失败概率低
    2. parallel=False → 调retry_engine.execute_tool_with_retry() → 带重试
       适用场景：单工具/顺序执行，需要自动重试瞬态失败

    无论哪种路径，统一处理：
    - 耗时统计 + 日志输出
    - is_success状态判断
    - searchtool自动注入（searchtool成功时自动注入整个工具类别给LLM）

    Args:
        agent: UniversalAgent实例
        tool_name: 工具名
        tool_params: 工具参数字典
        parallel: True=并行模式用try_once，False=顺序模式用execute_tool_with_retry
        on_retry_started: 仅在parallel=False时透传给execute_tool_with_retry

    小健 2026-06-26: 修复状态判断逻辑
    小欧 2026-07-09: 新增parallel/on_retry_started参数，支持并行无重试模式
    """

    start = time.time()
    # 2026-10-19 小欧 - 缺库守卫: 注册期已知不可用的工具不真调, 直接回统一缺库契约。
    #   放 retry_engine 之前, 免得缺库错误被重试引擎当成瞬态失败反复重试、白耗时长。
    _missing = await _missing_dep_guard(agent, tool_name)
    if _missing is not None:
        _log_single_tool(tool_name, tool_params, time.time() - start, "fail")
        return _missing

    # 2026-12-03 小欧 - 权限判定前置: deny/ask 在注入任何 ContextVar 之前直接拒绝,
    #   避免早退分支遗留 hooks/text/notice/question/generate/session/delegate token(泄漏)。
    _agent_rules = getattr(agent, "_permissions", None)
    if not isinstance(_agent_rules, list):   # 契约: ruleset 为 List[Rule](subagent_config 同校验); 未注入/非法一律不判定
        _agent_rules = []
    if _agent_rules:
        _resources = [
            str(tool_params[k]) for k in ("path", "dest", "command", "url", "query", "pattern")
            if k in tool_params and tool_params[k] is not None
        ] or [normalize_tool_name(tool_name)]   # 无资源键的工具用工具名作 resource，避免空串触发默认 ask 误拒
        _effect = check_permissions(normalize_tool_name(tool_name), _resources, _agent_rules)
        if _effect in ("deny", "ask"):
            return build_error(data={}, llm_data=build_synthetic_llm_data(
                "error", summary=f"工具 {tool_name} 被权限规则拒绝", tool=tool_name,
                code=ERR_PERMISSION_DENIED, msg_suffix="权限被拒绝", detail=f"权限规则判定={_effect}",
                hint="该操作不在当前子智能体 的允许范围内，请改用其他方式或自行处理"))

    # 注入安全 hooks 到 ContextVar — 并行/顺序两分支统一覆盖。
    #   getattr 通道: 子类可在 agent 上挂 _security_hooks 自定义实现(OCP), 缺省用 DefaultToolSecurityHooks。
    _hooks = getattr(agent, "_security_hooks", None) or DefaultToolSecurityHooks()
    _hook_token = set_current_hooks(_hooks)
    # 2026-10-20 15:45 小欧 注入纯文本任务LLM回调(压缩摘要 call_llm_text_task 同源封装):
    #   仅 agent 含 llm_client 时注入; 无则不注入, 工具经 get_current_text_task() 得 None 自行降级。
    _llm_connected = getattr(agent, "llm_client", None) is not None

    async def _invoke_text_task(messages):
        return await call_llm_text_task(agent, messages)

    _text_token = set_current_text_task(_invoke_text_task) if _llm_connected else None

    # 2026-10-26 小沈 - 注入notice消息回调(同 text_task 模式), 工具经 get_current_notice_callback 消费
    _has_emitter = hasattr(agent, '_step_emitter') and agent._step_emitter is not None

    async def _invoke_notice(kind: str, phase: str, content: str, items=None, only_event=False):
        await agent._step_emitter.emit_notice(kind, phase, content, items=items, only_event=only_event)

    _notice_token = set_current_notice_callback(_invoke_notice) if _has_emitter else None

    # 2026-11-18 商量 - 注入 question 阻塞问询回调(同 notice 模式, 发射器挂 ask_question 内部调网关)
    async def _invoke_question(questions):
        return await agent._step_emitter.ask_question(questions)

    _question_token = set_current_question_callback(_invoke_question) if _has_emitter else None

    # 2026-11-20 小欧 - 注入生成回调(生图/生视频): 闭包调 invoke_generate, 工具层零越层拿产物。
    #   session_id 从 agent._start_meta 取, 供 b64 产物(如 SenseNova)落盘为 attachment
    # 2026-12-03 小欧 - 继承断裂修复: 子智能体 无 _start_meta（仅 chat 层 orchestrator 给主 Agent 注入），
    #   原直接读空串 → set_current_session_id(None) 会把 copy_context 继承的父 session_id 抹掉。
    #   回退到 ContextVar 继承值，既修断裂又不碰 _start_meta 属性本身
    #   （避免触发 react_loop/react_step 的 token 累计分支造成重复计数）。
    _sid = str((getattr(agent, "_start_meta", None) or {}).get("session_id")
               or get_current_session_id() or "")

    async def _invoke_generate(kind: str, model: str, prompt: str, **kwargs):
        return await invoke_generate(kind, model, prompt, session_id=_sid, **kwargs)

    _generate_token = set_current_generate_callback(_invoke_generate)
    # 2026-11-25 商量 - 注入发起会话ID(同 _sid 源): timer_set 等工具经 get_current_session_id 消费,
    #   定时器触发时回到发起会话创建任务; 空串归一 None(未注入语义, 工具自行降级)
    _session_token = set_current_session_id(_sid or None)
    # 2026-11-28 小欧 - 委托回调注入：只给 delegateagent 注入，按归一名判据（直调别名也覆盖）。
    #   其它工具零开销；run_delegate 惰性 import，避免非委托调用提前加载运行器。
    _delegate_token = None
    if normalize_tool_name(tool_name) == "subagent":
        from app.services.agent.subagent_runner import run_delegate

        async def _delegate_cb(**kwargs):
            return await run_delegate(parent_agent=agent, **kwargs)

        _delegate_token = set_current_delegate_callback(_delegate_cb)
    # 2026-11-29 小欧 - 注入当前 Agent 的声明式权限 ruleset（子智能体 由 runner 设 agent._permissions）
    #   判定已在入口前置完成, 此处仅注入供工具经 get_current_permissions 消费
    _perm_token = set_current_permissions(_agent_rules) if _agent_rules else None
    # 2026-11-22 小欧 - 消费沙箱预检纯静态结果(sandbox_resolve 注入): 读取后供 shell 等工具经
    #   get_current_precheck_info 消费, finally 置 None 清理防跨工具泄漏(未注入则 None, 工具自行降级)。
    _precheck_info = get_current_precheck_info()
    try:
        if parallel:
            # 并行分支：一次执行不重试，失败信息直接返回给LLM决策
            result = await retry_engine.try_once(tool_name, tool_params,
                                                 on_attempt_recorded=on_attempt_recorded)   # #18 — 小欧 2026-08-23
        else:
            # 单工具/顺序分支：带重试+回调通知
            result = await retry_engine.execute_tool_with_retry(
                tool_name, tool_params, on_retry_started=on_retry_started,
                on_attempt_recorded=on_attempt_recorded,   # #18 — 小欧 2026-08-23
            )
    finally:
        reset_current_hooks(_hook_token)
        if _text_token is not None:  # 2026-10-20 小欧 回调 token 采 get 置于 hooks 同一 finally, 零泄漏
            reset_current_text_task(_text_token)
        if _notice_token is not None:  # 2026-10-26 小沈 notice回调token同finally reset
            reset_current_notice_callback(_notice_token)
        if _question_token is not None:  # 2026-11-18 商量 question回调token同finally reset
            reset_current_question_callback(_question_token)
        if _generate_token is not None:  # 2026-11-20 小欧 生成回调token同finally reset
            reset_current_generate_callback(_generate_token)
        reset_current_session_id(_session_token)  # 2026-11-25 商量 会话ID token同finally reset
        if _delegate_token is not None:  # 2026-11-28 小欧 委托回调 token守卫reset(未set者reset(None)会抛ValueError)
            reset_current_delegate_callback(_delegate_token)
        if _perm_token is not None:  # 2026-11-29 小欧 权限 ruleset token守卫reset
            reset_current_permissions(_perm_token)
        if _precheck_info:  # 2026-11-22 小欧 沙箱预检纯静态结果作用域清理(防跨工具泄漏, 置 None 不残留)
            set_current_precheck_info(None)
    elapsed = time.time() - start

    # 小健 2026-06-26: 使用is_success函数判断状态，而非错误的result.get("code")
    status = "ok" if is_success(result) else "fail"
    _log_single_tool(tool_name, tool_params, elapsed, status)

    if tool_name == "searchtool":
        auto_inject_from_search(agent, result)
    # 2026-11-28 小欧 - 委托用量并入父账：按归一名判据，成功失败都记（有 usage 即记）
    #   2026-11-28 小欧 - 读口随 data 收敛迁移：usage 三字段现住 llm_data.metrics.usage.value，
    #   data 只放 final.response；逐层 isinstance 防御，不能让记账击穿工具返回
    if normalize_tool_name(tool_name) == "subagent":
        llm_data = result.get("llm_data") if isinstance(result, dict) else None
        metrics = llm_data.get("metrics") if isinstance(llm_data, dict) else None
        usage_slot = metrics.get("usage") if isinstance(metrics, dict) else None
        sub_usage = usage_slot.get("value") if isinstance(usage_slot, dict) else {}
        await merge_delegate_usage(agent, sub_usage or {})
    return result


def _safe_int(value) -> int:
    """脏数值安全归一：None/空串/非数字/NaN/inf -> 0；数字字符串与浮点字符串截断为 int — 小欧 2026-11-28"""
    try:
        if value is None:
            return 0
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError, OverflowError):
            return 0
    except OverflowError:
        return 0


async def merge_delegate_usage(agent, sub_usage: dict) -> None:
    """子智能体 用量并入父账 — 四层合并 + DB 落账（小欧 2026-11-28）

    成功与失败委托同样记账：子智能体 已消耗的 token 是真实花费。
    判据 usage 存在性，不用 is_success（后者读工具执行状态，与是否产生 token 是两件事）。
    子用量非 dict 直接 no-op；脏数值经 _safe_int 归一，不抛。
    公开接口：同步路径由本模块 execute_tool 调用，异步后台路径由委托运行器调用。
    """
    if not sub_usage or not isinstance(sub_usage, dict):
        return
    keys = ("prompt_tokens", "completion_tokens", "total_tokens")
    delta = {k: _safe_int(sub_usage.get(k)) for k in keys}
    for k in keys:
        agent.accumulated_usage[k] += delta[k]
        agent.task_accumulated_tokens[k] += delta[k]
    # session/chain 是基线 + 当前任务累计的派生值，合并时不再叠加基线（否则下一轮双计）
    zero = {k: 0 for k in keys}
    s_base = getattr(agent, "_session_acc_base", None) or zero
    c_base = getattr(agent, "_chain_acc_base", None) or zero
    agent.session_accumulated_tokens = {
        k: s_base[k] + agent.task_accumulated_tokens[k] for k in keys
    }
    agent.chain_accumulated_tokens = {
        k: c_base[k] + agent.task_accumulated_tokens[k] for k in keys
    }
    # DB 权威列必须落子用量：react_step 每轮只记本次 LLM 调用，取不到委托消耗
    sid = (getattr(agent, "_start_meta", None) or {}).get("session_id")

    def _write(conn):
        storage.update_task_accumulation(
            conn, task_id=agent.task_id, llm_call_count_token=delta)
        if sid:
            storage.update_session_accumulation(
                conn, session_id=sid, llm_call_count_token=delta)

    await db.atxn("chat", _write, retry_locked=3)


async def _emit_installing(agent, tool_name: str, pkgs: List[str]) -> None:
    """装包前播一条 notice(kind=installing, phase=start) 给前端 —— 小欧 2026-10-19

    pip 装包常需数十秒, 期间 SSE 无任何帧, 用户只看到转圈, 与"卡死"无法区分。
    装包已 to_thread 卸载, 事件循环空着, 这条消息才发得出去 —— 二者是同一处改动的两面。

    文案三要素: 为哪个工具 / 装哪些包 / 进行中。
    """
    if not pkgs:
        return
    await agent._step_emitter.emit_notice("installing", "start",
                       f"装{tool_name}依赖中({', '.join(pkgs)})")


async def _missing_dep_guard(agent, tool_name: str) -> Optional[Dict[str, Any]]:
    """缺库守卫: 返回错误体表示拦下了, 返回 None 表示可正常执行 — 小欧 2026-10-19

    先给一次惰性自愈机会(运行期装齐即原地恢复), 覆盖启动期批量装失败(离线/镜像不可达/打包版)。

    两处必须守住, 否则守卫本身变成故障源:
    1. 装包是同步 subprocess(pip 动辄数秒), 直接调会卡死事件循环, 故 to_thread 卸载;
       工作线程只装包不碰元数据, 元数据一律在本协程写(见 registry 两方法拆分说明);
    2. 装不上时每次调用都重试 = 每次都起一个 pip, 故加冷却窗, 窗内直接回契约不再试装。
    """
    from app.tools.registry import tool_registry
    from app.tools.tool_response import build_missing_dep_error

    meta = tool_registry.get_tool(tool_name)
    if meta is None or meta.available:
        return None

    now = time.time()
    if now - _last_heal_attempt.get(tool_name, 0.0) < _HEAL_COOLDOWN_SEC:
        return build_missing_dep_error(tool_name, meta.missing_deps)

    _last_heal_attempt[tool_name] = now
    _pending = registry_pending_deps(tool_name)
    if _pending:
        logger.info(f"[tool_executor] 开始自愈装包: {tool_name} 缺失 {_pending}")
        await _emit_installing(agent, tool_name, _pending)
    # pip 是同步阻塞 IO, 必须离开事件循环线程
    still = await asyncio.to_thread(tool_registry.heal_missing_deps, tool_name)
    if tool_registry.apply_heal_result(tool_name, still):
        logger.info(f"[tool_executor] {tool_name} 依赖安装完成")
        await agent._step_emitter.emit_notice("installing", "done",
                           f"{tool_name} 依赖安装完成")
        return None
    logger.warning(f"[tool_executor] {tool_name} 依赖安装失败, 缺失: {still}")
    await agent._step_emitter.emit_notice("installing", "failed",
                       f"{tool_name} 依赖安装失败")
    return build_missing_dep_error(tool_name, still)


def registry_pending_deps(tool_name: str) -> List[str]:
    """该工具当前缺失、且不在锁定包内的依赖名(供 installing 播报用)

    锁定包不进播报文案: 那类不自行安装(见 tool_response.build_missing_dep_error),
    报了"正在安装"却并没有安装动作, 属不实播报。
    """
    from app.tools.registry import tool_registry
    from app.utils.dependency import LOCKED_PACKAGES, dependency_status, normalize_dep
    meta = tool_registry.get_tool(tool_name)
    if meta is None:
        return []
    out = []
    for dep in (meta.dependencies or []):
        imp, pkg, ver, _pre = normalize_dep(dep)
        if not imp or pkg in LOCKED_PACKAGES:
            continue
        if not dependency_status(imp, pkg, ver):
            out.append(pkg)
    return sorted(dict.fromkeys(out))


def _log_single_tool(tool_name: str, params: Dict[str, Any], elapsed: float, status: str) -> None:
    """一行格式: [tool_executor] tool=xxx, 耗时=0.35s, 状态=ok, params无敏感字段"""
    keys = list(params.keys()) if params else []
    logger.info(f"[tool_executor] tool={tool_name}, 耗时={elapsed:.2f}s, 状态={status}, params={keys}")


def auto_inject_from_search(agent, result: Dict[str, Any]) -> None:
    """【候补注入】(Omni 专有名词) 从searchtool结果自动注入整个工具类给LLM — 小欧 2026-06-23 / 小沈 2026-12-02

    Omni 工具注入两套策略(专有名词): 见 universal_agent._INITIAL_CATEGORIES 处定义。
    本函数是"候补注入"的执行入口: 默认注入(FUNDAMENTAL/FILE/AGENT)之外的分类,
    靠 searchtool 动态发现后按整类注入。

    修复: 匹配到一个工具，就把该工具所在的整个类(如NETWORK)全部注入LLM。
    因为LLM知道类名后就能理解该类的所有工具，无需逐个注入。

    注意：注入(inject)是指将工具描述提供给LLM使用，工具函数已在启动时注册(register)
    """
    data = result.get("data", {})
    llm_matches = data.get("matches", [])
    if not llm_matches:
        return

    # 收集匹配工具所属的tool类别
    new_categories: Set[ToolCategory] = set()
    for m in llm_matches:
        cat_str = m.get("category", "")
        if cat_str:
            try:
                new_categories.add(ToolCategory(cat_str))
            except ValueError:
                continue

    if not new_categories:
        return

    # 只对尚未加载的分类调用load_category(单一权威, 见base_agent.load_category)
    # 2026-08-05 小欧 修复: 空实现分类load_category返回False, 不再被标记为已加载;
    #   同时去掉对已加载分类的多余重复调用
    loaded_any = False
    for cat in new_categories:
        if cat in agent._loaded_categories:
            continue
        if agent._tool_loader.load_category(cat):
            loaded_any = True

    if not loaded_any:
        return

    # 已加载分类的工具实现已在上方循环内写入_tools_dict
    invalidate_tool_cache(agent)
    patch_search_desc(agent)
