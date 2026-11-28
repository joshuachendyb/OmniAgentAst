# -*- coding: utf-8 -*-
"""subagent_runner — 子 Agent 创建与运行

职责：
  1. 查 SubagentRegistry 获取 SubagentConfig
  2. 创建子 UniversalAgent（独立 task_id、工具子集）
  3. 组装子 Agent 的任务描述（任务描述段落 + prompt 执行规范 + context 附加上下文 + 输出要求）
  4. 在私有事件总线 + 克隆上下文中跑有界 run_react_cycle
  5. 从 FinalStep.response 提取结果 + accumulated_usage，组装返回值

事件总线（关键设计）：
  run_react_cycle 入口强制 get_stream_buffer(task_id) 非空，否则抛 RuntimeError。
  子 Agent 在 _delegate_scope 内用 create_task_stream_buffer(sub_task_id, "") 领一张
  纯内存通行证（无 journal_sink / persist_sink）：不进父 SSE、不落 chat_task_steps。
  上下文副本使 clear_temp_auth（以及 task_id 等 set/reset 类操作）只作用于子作用域，父零污染。
  不用走 run_agent_in_background：那是用户任务语义（台账/取消/重连/统计），
  子过程是同步计算，套完整 runner 属类别错误。

递归防护（fail-closed，三层）：
  1. 配置层：子 Agent 分类先扣拒绝分类（AGENT/SYSTEM/MEDIA/宿主副作用），看不到 subagent 委托工具
  2. 运行层：子作用域内 set_current_delegate_callback(None) → 工具即使被动态灌回也拿不到回调
  3. 深度层：_current_delegate_depth 硬顶（默认 1 层，精确 allow_delegate 放宽到 2 层），run_delegate 入口校验
  注：第 1 层单独不够 —— auto_inject_from_search 会按 searchtool 结果 load_category 把 AGENT
  整类灌回子 Agent，而 ToolRetryEngine 持有同一个 _tools_dict 引用。

编辑历史:
  2026-11-28 - 小欧 - 按参考设计落码：同步委托 + 私有 buffer + 上下文副本 +
    递归三层 fail-closed + 墙钟超时 + 父取消轮询 + 有界收口 + model 分支复用父池 +
    构造失败 _close_quietly（共享池 close 为 no-op）
  2026-11-28 - 小欧 - 异步委托落地：run_in_background=True 立即返回 delegate_id 并后台执行，完成后经既有 inbox 注入通知父任务；父取消联动复用 _run_child_guarded 的既有轮询
2026-11-28 小欧 - 整改：track_task 透传；精确 allow_delegate 真正放行嵌套委托且深度≤2；只读白名单 fail-closed 但不过度误拒 read 工具；provider/api_base 合并进 model: ModelRef；支持可选 api_key；异步委托 usage 合并父账
2026-11-28 小欧 - 异步路径改调公开的 merge_delegate_usage；
  allow_delegate 与 system_prompt 前缀改走 UniversalAgent 显式形参（消除实例猴子补丁）；
  新增委托链根任务ID ContextVar，嵌套场景的取消轮询/入口判定/异步通知统一查根任务
  （"sub-" 前缀子任务ID在 running_tasks 无登记，原嵌套取消轮询恒 False 为死代码）；
  独立子 client 构造期判空 api_key 给可读错误；只读全集快照改走注册表缓存（注册/注销自动失效）
2026-11-28 小欧 - 重命名 subagent_runner 后恢复丢失的 api_key 构造期判空
2026-11-28 小欧 - 修正独立 client 跨端点判据: api_base 经模型决议补齐后恒非空, 原以非空判跨端点致永不复用父池; 改为与父端点比较, 同 provider 同端点复用父 httpx 池（同上行契约，防退化为请求期才炸）
2026-11-28 小欧 - 跨端点判据提取 _endpoint_differs 去重(_needs_child_client 与 _cross_endpoint 共用), 移除未用的 ModelRef 导入与行尾空白
2026-11-28 小欧 - 凭据与端点同口径(_resolve_child_env): 跨 provider 取目标 provider 配置的 key, 不再回落父 key(实测 agnes key 打 sensenova 端点 401), 父无 key 时不再误报"独立凭据为空";
  空白 key 按无鉴权端点不发 Authorization 头(与 is_blank_secret/auth_headers/resolver 同一约定); 复用父池判据收敛为单次计算(仅同 provider 同端点未自带凭据且换 model 才复用)
2026-11-28 小欧 - 子Agent 快照补齐目标模型参数: 原只解析端点+凭据, 不解析 model_params, 跨 provider 子Agent 把全局 chat_template_kwargs 发给拒收它的上游(实测 opencli/beam-free 400 unsupported_parameter,
  其摘除声明本就在 config 的 model_params 里); 现与 resolver 会话快照同一解析口径(parse_model_params/_resolve_max_tokens, inherit_missing=False)
"""
import asyncio
import contextvars
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from app.logger import logger
from app.services.agent.universal_agent import UniversalAgent
from app.services.task.task_registry import inject_system_notice
from app.services.task.task_state import (
    create_task_stream_buffer,
    get_task_field,
    is_cancel_requested,
    reclaim_memory_buffer,
)
from app.tools.agent.subagent_config import (
    DELEGATE_DENY_CATEGORIES,
    DELEGATE_DENY_TOOLS,
    SubagentConfig,
    get_subagent_registry,
)
from app.tools.context import (
    _current_delegate_depth,
    get_delegate_root_task,
    reset_current_delegate_callback,
    reset_delegate_root_task,
    set_current_delegate_callback,
    set_delegate_root_task,
)
from app.tools.registry import tool_registry
from app.tools.tool_types import ToolCategory

MAX_DELEGATE_DEPTH = 1        # 默认 1 层委托；精确 allow_delegate=True 时放宽到 2 层，仍不超过 2
_POLL_S = 1.0                 # 取消/超时轮询步长（异步等待，不阻塞事件循环）
_CANCEL_GRACE_S = 5.0         # 取消后等待子任务真正退出的上限；超时即放弃等待并留错误日志

# 异步委托后台句柄表（delegate_id -> asyncio.Task） — 小欧 2026-11-28
# 只持强引用防任务被回收；生命周期由任务自身收口，父取消联动复用 _run_child_guarded 的既有轮询。
_background_delegates: Dict[str, asyncio.Task] = {}

# 子 Agent 只读能力白名单（fail-closed）：显式审计过的只读工具 + 元数据 read 工具可进；
# 拒绝分类/拒绝名单/需人工确认一律不进。显式白名单工具优先于 action_kind 元数据；
# 其余 read 工具按注册元数据放行，避免新增只读工具被无意义误拒，但写/未知工具仍拒绝。
DELEGATE_ALLOW_TOOLS = frozenset({
    "searchtool", "searchweb", "fetchpage", "timenow",
    "read", "find", "grep", "listdir", "tree",
    "httpget", "ping_port",
    "read_docx", "read_pdf", "read_pptx", "read_xlsx", "readmedia",
    "analyze_data", "filter_data", "get_db_schema", "query_sql",
})


@asynccontextmanager
async def _delegate_scope(sub_task_id: str):
    """私有事件总线 + 克隆上下文：子 Agent 的框架准入与全局状态隔离收口于此

    约束：返回的 ctx 只能交给一个 asyncio.create_task 使用 —— 同一个 Context 不能被两个
    任务同时进入（否则 RuntimeError: cannot enter context）。
    """
    create_task_stream_buffer(sub_task_id, "")   # journal_sink=None → 纯内存，无 SSE/DB sink；session_id 空串仅占位(不落库故无意义) — 小欧 2026-11-27
    ctx = contextvars.copy_context()
    try:
        yield ctx
    finally:
        # 走到这里时子任务必须已结束（成功/异常/取消都在 _run_child_guarded 收口），
        # 否则回收后子任务仍会往空 buffer 写 → publish/ask_question 抛 RuntimeError。
        reclaim_memory_buffer(sub_task_id)


async def _run_child_guarded(sub_agent, sub_task: str, max_steps: int, scope_ctx,
                             *, parent_task_id: str, timeout_s: float) -> None:
    """在子作用域内跑子 Agent：递归 fail-closed + 墙钟超时 + 父取消联动，收口在一处

    为什么不用 `await asyncio.create_task(...)` 直等：父任务被取消时，等的一方抛
    CancelledError 但**不会**取消被等的任务，子任务会继续跑；而 _delegate_scope 的
    finally 已经回收了 buffer → 子任务下一次 publish/ask_question 直接 RuntimeError。
    所以必须显式持有句柄：取消 → cancel() → 有界等待它真的结束 → 才允许回收
    （宽限期 `_CANCEL_GRACE_S` 内未退出则放弃等待并留错误日志，见 finally）。
    """
    async def _child():
        # 运行层 fail-closed：子作用域先清空委托回调；若子 Agent 精确放行嵌套委托，
        # 入口层在子 Agent 实际调用委托工具时重新注入，仍受深度硬顶约束。
        _cb_token = set_current_delegate_callback(None)
        _d_token = _current_delegate_depth.set(_current_delegate_depth.get() + 1)
        try:
            await sub_agent.run_react_cycle(task=sub_task, max_steps=max_steps)
        finally:
            _current_delegate_depth.reset(_d_token)
            reset_current_delegate_callback(_cb_token)

    task = asyncio.create_task(_child(), context=scope_ctx, name=f"delegate:{sub_agent.task_id}")
    deadline = time.monotonic() + float(timeout_s)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=_POLL_S)
            if task in done:
                task.result()                    # 子 Agent 的异常原样抛出（含 CancelledError）
                return
            if is_cancel_requested(parent_task_id):
                raise asyncio.CancelledError(f"父任务 {parent_task_id} 已取消，终止子Agent")
            if time.monotonic() >= deadline:
                raise asyncio.TimeoutError(f"子Agent超时({timeout_s}s)已强制终止")
    finally:
        if not task.done():
            task.cancel()
            # 有界等待：cancel() 只是"请求取消"，子任务若正卡在同步工具里，取消要等工具返回才生效。
            # 无界 await 会把父任务的超时/取消一起拖长（违背"耗时有界"），故设二次上限。
            _done, _ = await asyncio.wait({task}, timeout=_CANCEL_GRACE_S)
            if task not in _done:
                # 放弃等待：buffer 会被上层回收，子任务后续 publish 会抛 RuntimeError 并被任务自身吞进
                # "Task exception was never retrieved" 日志。这是"宁可留日志也不挂死父任务"的取舍。
                logger.error(
                    f"[subagent_runner] 子Agent {sub_agent.task_id} 取消后 {_CANCEL_GRACE_S}s 仍未退出，"
                    f"放弃等待（其后续输出将因 buffer 已回收而报错）"
                )


def _is_delegate_readonly(name: str, meta) -> bool:
    """子 Agent 只读判定：拒绝分类/拒绝名单/需人工确认先拒；显式只读白名单或 read 元数据放行 — 小欧 2026-11-28"""
    if meta is None or not meta.visible_to_llm:
        return False
    if name in DELEGATE_DENY_TOOLS or meta.category in DELEGATE_DENY_CATEGORIES:
        return False
    if meta.needs_confirmation or meta.confirm_fn is not None:
        return False
    if name in DELEGATE_ALLOW_TOOLS:
        return True
    return meta.action_kind == "read"


def _find_unattended_blocker(sub_agent, *, allow_delegate: bool = False) -> Optional[str]:
    """剩余工具里出现"需人工确认/交互"者即返回其名 — 子 Agent 没有前端出口，宁可拒绝委托

    覆盖面：AGENT 分类 + needs_confirmation/confirm_fn；不可见工具跳过；精确 allow_delegate 只放行 subagent 委托工具。
    只读面另由 _is_delegate_readonly 与 _excluded 同源过滤；写/未知工具默认拒绝。
    """
    for name in list(sub_agent._tools_dict.keys()):
        meta = tool_registry.get_tool(name)
        if meta is None:
            return f"{name}(未注册)"
        # 小欧 2026-11-28：对 LLM 不可见的工具（缺依赖/expose=False）不应触发拒绝
        if not meta.visible_to_llm:
            continue
        # 精确多层委托只放行 subagent 委托工具；AGENT 下的 question/schedule 等仍拒
        if name == "subagent" and allow_delegate:
            continue
        if meta.category is ToolCategory.AGENT or meta.needs_confirmation or meta.confirm_fn is not None:
            return name
    return None


async def _close_quietly(client) -> None:
    if client is None:
        return
    try:
        await client.close()
    except Exception as e:
        logger.warning(f"[subagent_runner] 关闭子 client 失败: {e}")


def _usage_of(sub_agent) -> Dict[str, int]:
    return dict(getattr(sub_agent, "accumulated_usage", {}) or {})


def _parent_http_client(parent_llm):
    """取父 Agent 的底层 httpx 连接池（供 model 分支子 client 复用）。

    小欧 2026-11-28 - 生产父 agent.llm_client 是 BaseAIService（无 .client，池在
    _shared_client，惰性建池走 ensure_client_pool）；设计参考代码按裸 LLMClient
    写的 .client。两处同源，按可用属性取，避免跨层摸私有。
    """
    direct = getattr(parent_llm, "client", None)
    if direct is not None:
        return direct
    ensure = getattr(parent_llm, "ensure_client_pool", None)
    if callable(ensure):
        return ensure()
    return getattr(parent_llm, "_shared_client", None)


def _resolve_subagent_model(model: Optional[Dict[str, Any]], config_model: Optional[Any],
                            parent_model: Any, agent_id: str) -> Any:
    """模型决议单一真源：优先级 工具model > config.model > 父模型；返回 ModelRef 或错误体 dict。
    ModelRef 只构造一次；api_base 未显式给出时按 provider 从 config 查（回退父端点）；白名单不合规回落 — 小欧 2026-11-28"""
    from app.db.models.chat_models import ModelRef
    from app.services.model.resolver import get_ai_config_resolver
    resolver = get_ai_config_resolver()

    chosen: Optional[Any] = None
    if model:
        try:
            # LLM 入参只认 provider+model（端点/凭据按 provider 从 config 查，不进工具参数）
            chosen = ModelRef(provider=model["provider"], model=model["model"])
        except Exception as e:
            return {"status": "error", "summary": f"子Agent {agent_id} 模型参数非法（需 provider+model）: {e}"}
        try:
            pcfg = resolver.get_service_config(chosen.provider, chosen.model)
            warn = resolver._validate_model_in_list(pcfg, chosen.provider, chosen.model)
            if warn:
                logger.warning(f"[subagent_runner] 子Agent {agent_id} 指定模型 {chosen.provider}/{chosen.model} 不在白名单，回落: {warn}")
                chosen = None
        except Exception as e:
            logger.warning(f"[subagent_runner] 子Agent {agent_id} 模型校验失败（provider 未配置），回落: {e}")
            chosen = None
    if chosen is None and config_model is not None:
        chosen = config_model
    if chosen is None:
        chosen = parent_model

    # api_base：显式值优先，否则按 provider 从 config 查，最后回退父端点
    if not chosen.api_base:
        try:
            chosen = chosen.model_copy(update={"api_base": resolver.get_service_config(
                chosen.provider, chosen.model).get("api_base") or parent_model.api_base})
        except Exception:
            chosen = chosen.model_copy(update={"api_base": parent_model.api_base})
    return chosen


def _resolve_child_env(config: SubagentConfig, model_ref: Any, provider_differs: bool,
                       agent: Any, agent_id: str) -> tuple:
    """子 client 的构造环境：凭据 + 目标模型参数，与端点同口径都按目标 provider+model 从 config 解析。

    凭据：显式 config.api_key > 目标 provider 配置 > 父凭据（仅同 provider 才可沿用）。
      跨 provider 绝不回落父凭据：父 key 属另一个 provider，发到目标端点必 401（实测 agnes key
      打 sensenova 端点 403/401）。目标 provider 配置留空 = 不带 Authorization 头，这是本机无鉴权
      端点（Ollama/vLLM）的既有约定，与 resolver.resolve_session_client、ProviderAdapter.auth_headers、
      is_blank_secret 三处口径一致。
    参数：目标 model 的 model_params（窗口 + 摘除声明 + 输出上限）。不解析就会把全局默认键
      （chat_template_kwargs 等）发给不支持的上游——实测 opencli/beam-free 400 unsupported_parameter，
      而其摘除声明就在 config 的 model_params 里（摘除契约见 parse_model_params / FUNCTIONS.md）。
      与 resolver 会话快照同一解析口径（inherit_missing=False：未配回落默认，绝不沿用旧模型）。
    返回 (快照 kwargs 字典, 错误体或 None) — 小欧 2026-11-28
    """
    from app.services.lifecycle.service import _resolve_max_tokens, parse_model_params
    from app.services.model.resolver import get_ai_config_resolver
    from app.utils.secret_utils import is_blank_secret
    try:
        pcfg = get_ai_config_resolver().get_service_config(model_ref.provider, model_ref.model)
    except Exception as e:
        if provider_differs:
            return {}, {"status": "error",
                        "summary": f"子Agent {agent_id} 目标 provider {model_ref.provider} 未配置: {e}"}
        pcfg = {}
    if config.api_key is not None:
        api_key = config.api_key
    elif provider_differs:
        api_key = "" if is_blank_secret(pcfg.get("api_key")) else str(pcfg["api_key"]).strip()
        if not api_key:
            logger.warning(f"[subagent_runner] 子Agent {agent_id} 目标 provider {model_ref.provider} "
                           f"未配置 api_key，按无鉴权端点处理（不带 Authorization 头）")
    else:
        api_key = agent.llm_client.api_key
    extra_body, context_length, user_max_tokens = parse_model_params(pcfg, model_ref.model)
    return {
        "api_key": api_key,
        "extra_body_params": extra_body,
        "context_length": context_length,
        "max_tokens": _resolve_max_tokens(pcfg, model_ref.model, user_max_tokens),
        "max_retries": pcfg.get("max_retries"),
        "timeout": pcfg.get("timeout"),
        "temperature": pcfg.get("temperature"),
        "top_p": pcfg.get("top_p"),
        "frequency_penalty": pcfg.get("frequency_penalty"),
        "presence_penalty": pcfg.get("presence_penalty"),
        "seed": pcfg.get("seed"),
    }, None


def _child_llm_client(parent_llm, model_ref: Any, env: dict, shared_client: Any):
    """子 Agent 的 llm_client 构造：优先父 BaseAIService.snapshot()。

    子 Agent 的 llm_call 按 StreamChunk 消费（llm_call.py 直读 chunk.stream_error），裸 LLMClient
    产原始 SSE 字符串，驱动 Agent 必崩（'str' object has no attribute 'stream_error'）——实测
    同 provider 换 model 即失败。snapshot 保 StreamChunk 语义、参数继承与 close 三分支（共享池
    close 为 no-op），与会话模型覆盖(resolver.resolve_session_client)同一路径。
    父为裸 LLMClient（探针场景）时才退回 create_llm_client — 小欧 2026-11-28
    """
    snapshot = getattr(parent_llm, "snapshot", None)
    if callable(snapshot):
        return snapshot(model_ref, shared_client=shared_client, inherit_missing=False, **env)
    from app.llm.client_sdk import create_llm_client
    return create_llm_client(llm_model=model_ref, api_key=env["api_key"], shared_client=shared_client)


async def run_delegate(
    agent,              # 父 Agent 实例（提供 llm_client / task_id）
    subagent_type: str,
    prompt: str,
    description: str = "",  # 本次委托简述，用于日志与 inbox 通知文案（父Agent快速识别）
    context: Optional[Dict[str, Any]] = None,
    run_in_background: bool = False,  # False 同步等待结果；True 后台运行 + inbox 回灌
    model: Optional[Dict[str, Any]] = None,  # 本次委托模型覆盖 {provider, model}（端点/凭据按 provider 从 config 查；None=用配置或父模型）
) -> Dict[str, Any]:
    """执行一次子 Agent 委托；run_in_background=True 立即返回 delegate_id，完成后经 inbox 通知父任务"""
    from app.services.agent.status_table import AgentStatus

    registry = get_subagent_registry()
    config = registry.get(subagent_type)
    if config is None:
        available = registry.list_available()
        return {
            "status": "error",
            "summary": f"未知 subagent_type '{subagent_type}'，可用: {available}",
        }

    # 深度硬顶：默认 1 层；精确 allow_delegate 的 Agent 放宽到 2 层
    # 子作用域 allow_delegate 与目标 agent allow_delegate 任一满足即可进入第 2 层，仍不超过 2 层
    depth = _current_delegate_depth.get()
    source_allows_delegate = bool(getattr(agent, "allow_delegate", False))
    max_depth = 2 if (config.allow_delegate or source_allows_delegate) else MAX_DELEGATE_DEPTH
    if depth >= max_depth:
        return {"status": "error",
                "summary": f"委托深度超限(当前 {depth}，上限 {max_depth})，子Agent不可再委托"}

    # 根任务ID：首层委托记录主任务行ID，嵌套层沿克隆上下文继承；
    # 取消轮询/入口取消判定必须查根任务（running_tasks 只登记主任务行，"sub-" 子任务ID查不到）
    _root_token = (
        set_delegate_root_task(agent.task_id)
        if depth == 0 and get_delegate_root_task() is None
        else None
    )
    try:
        root_task_id = get_delegate_root_task() or agent.task_id
        # 父任务已取消 → 不启动子 Agent（运行中的子 Agent 由 _run_child_guarded 轮询联动）
        if is_cancel_requested(root_task_id):
            return {"status": "error", "summary": "父任务已取消，跳过委托"}

        if not run_in_background:
            return await _execute_delegate(agent, config, prompt, context, AgentStatus,
                                           description=description, model=model, root_task_id=root_task_id)

        # 异步：后台句柄表持引用；父任务取消由 _run_child_guarded 的既有轮询联动终止子 Agent
        delegate_id = "d-" + uuid.uuid4().hex[:12]
        parent_task_id = root_task_id
        session_id = await get_task_field(parent_task_id, "session_id")

        async def _background():
            outcome = ""
            try:
                result = await _execute_delegate(agent, config, prompt, context, AgentStatus,
                                                 description=description, model=model, root_task_id=parent_task_id)
                outcome = f"异步委托[{description}] {delegate_id} 完成: {str(result.get('summary', ''))[:300]}"
                # 异步委托完成后同样记父账；记账失败不阻断 inbox 通知
                try:
                    from app.services.agent.tool_executor import merge_delegate_usage

                    await merge_delegate_usage(agent, result.get("usage") or {})
                except Exception as merge_error:
                    logger.warning(f"[subagent_runner] 异步委托 {delegate_id} usage 合并失败: {merge_error}")
            except asyncio.CancelledError:
                outcome = f"异步委托 {delegate_id} 因父任务取消而终止"
                raise
            except Exception as e:
                outcome = f"异步委托 {delegate_id} 失败: {e}"
            finally:
                _background_delegates.pop(delegate_id, None)
                if session_id:
                    await inject_system_notice(parent_task_id, outcome, session_id)
                else:
                    logger.warning(
                        f"[subagent_runner] 异步委托 {delegate_id} 无父会话归属，跳过 inbox 通知"
                    )

        _background_delegates[delegate_id] = asyncio.create_task(
            _background(), name=f"delegate-bg:{delegate_id}"
        )
        return {
            "status": "running", "delegate_id": delegate_id,
            "summary": "异步委托已启动，完成后经 inbox 通知父 Agent",
        }
    finally:
        if _root_token is not None:
            reset_delegate_root_task(_root_token)


async def _execute_delegate(agent, config: SubagentConfig, task: str,
                            context: Optional[Dict[str, Any]], AgentStatus,
                            *, description: str = "", model: Optional[Dict[str, Any]] = None,
                            root_task_id: str) -> Dict[str, Any]:
    """同步执行体（原 run_delegate 主体），同步/异步两条入口共用，零逻辑分叉"""
    agent_id = config.agent_id       # 日志与 sub_task_id 的单一取名源，与注册表键同源

    # 分类层：配置的 categories 再扣一遍拒绝分类（配置可能来自 manifest，不可信）。
    # 显式传集合：空集就是零工具；不可写 `or None` —— 那会回落到
    # UniversalAgent._INITIAL_CATEGORIES（含 AGENT），把刚剔除的分类工具又装回来。
    sub_categories = config.effective_categories()
    _allow_nested = bool(config.allow_delegate)

    # 只读白名单求差：已注册全集里不是只读者一律拒绝；再并拒绝清单，两层防线都保留。
    # 显式 allowlist + read 元数据均可放行，未知/写/需人工确认仍 fail-closed。
    # 全集快照走注册表缓存（注册/注销自动失效），不再每次委托逐分类合并 — 小欧 2026-11-28
    _registered: set = set(tool_registry.get_all_implementations())
    _readonly_registered = {
        _name
        for _name in _registered
        if _is_delegate_readonly(_name, tool_registry.get_tool(_name))
    }
    _excluded = DELEGATE_DENY_TOOLS | (_registered - _readonly_registered)

    # 精确多层委托：只放行 subagent 委托工具；question/schedule 等 AGENT 工具仍被拒绝清单挡住
    if _allow_nested:
        sub_categories = set(sub_categories) | {ToolCategory.AGENT}
        _excluded = _excluded - {"subagent"}

    # 创建子 Agent（独立 task_id；默认继承父 llm_client，零新建池）
    sub_task_id = f"sub-{agent.task_id}-{agent_id}-{uuid.uuid4().hex[:6]}"
    _sub_client = None
    # 模型决议单一函数：优先级 工具 model > config.model > 父模型；ModelRef 是唯一载体（provider+model，端点按 provider 查或回退父端点）— 小欧 2026-11-28
    _model_ref = _resolve_subagent_model(model, config.model, agent.llm_client.llm_model, agent_id)
    if isinstance(_model_ref, dict):   # 错误体（工具 model 非法）
        return _model_ref
    # 注意：同一 provider 从 config 查出的 api_base 与父相同，不能据此误判为自定义端点
    _parent_model = agent.llm_client.llm_model
    _provider_differs = _model_ref.provider != _parent_model.provider
    _endpoint_differs = bool(_model_ref.api_base and _model_ref.api_base != _parent_model.api_base)
    # 跨 provider / 跨端点 / 自带凭据：httpx 池与 base_url、凭据绑定，复用父池会错配到父端点
    _cross_endpoint = bool(_provider_differs or _endpoint_differs or config.api_key is not None)
    # 只有"同 provider + 同端点 + 未自带凭据、仅换 model"这一种情形复用父池
    if _cross_endpoint or _model_ref.model != _parent_model.model:
        # OCP 扩展位：新建 client（端点、凭据、模型参数都按目标 provider+model 解析）
        _env, _env_error = _resolve_child_env(config, _model_ref, _provider_differs, agent, agent_id)
        if _env_error is not None:
            return _env_error
        _shared = None if _cross_endpoint else _parent_http_client(agent.llm_client)
        _sub_client = _child_llm_client(agent.llm_client, _model_ref, _env, _shared)
        _llm_client = _sub_client
    else:
        _llm_client = agent.llm_client

    try:
        sub_agent = UniversalAgent(
            llm_client=_llm_client,
            task_id=sub_task_id,
            max_steps=config.max_steps,
            initial_categories=sub_categories,
            excluded_tools=_excluded,   # 只读：名单拒绝 ∪ (已注册全集 - 只读放行)，未知/写工具默认拒绝
            tool_names=config.tool_names,  # 名粒度放行：从 SubagentConfig 透传，构造前生效；不能扩大只读面
            track_task=config.track_task,   # 与设计一致：子过程默认不落 tasks 台账；仅显式配置才建行
            allow_delegate=_allow_nested,   # 嵌套委托许可走构造期显式形参，运行器按 agent.allow_delegate 读取
            system_prompt_prefix=config.system_prompt or "",  # 提示词前缀由 _get_system_prompt 统一拼接
        )
    except Exception as e:
        # 构造失败（task_id 非法/依赖缺失等）必须在这里收口：下面的 try/finally 还没开始，
        # 独立 client 否则永远不关（共享 client 时 close 是 no-op，但独立池会漏）。
        await _close_quietly(_sub_client)
        logger.warning(f"[subagent_runner] 子Agent {agent_id} 构造失败: {e}")
        return {"status": "error", "summary": f"子Agent构造失败: {e}"}

    # 配置层已扣分类，这里按工具元数据兜底：剩余工具若有需确认/交互者，直接拒绝委托
    _blocked = _find_unattended_blocker(sub_agent, allow_delegate=_allow_nested)
    if _blocked:
        await _close_quietly(_sub_client)
        return {"status": "error",
                "summary": f"subagent_type={agent_id} 的工具集含需人工确认/交互工具 {_blocked}，"
                           f"子Agent无交互出口，已拒绝委托"}

    sub_task = _build_sub_task(config, task, context, description=description)

    # 同步执行体：同步入口直接等结果；异步入口在后台任务里跑同一段，零逻辑分叉。
    # 私有事件总线 + 克隆上下文：子 Agent 的终态清理（clear_temp_auth 等）与工具回调
    # set/reset 全落在副本，父作用域零污染。
    try:
        async with _delegate_scope(sub_task_id) as scope_ctx:
            await _run_child_guarded(
                sub_agent, sub_task, config.max_steps, scope_ctx,
                parent_task_id=root_task_id, timeout_s=config.timeout_s,
            )
    except asyncio.TimeoutError as e:
        logger.warning(f"[subagent_runner] 子Agent {agent_id} 超时: {e}")
        return {"status": "error", "summary": str(e), "usage": _usage_of(sub_agent),
                "steps": sub_agent.llm_call_count}
    except asyncio.CancelledError:
        raise                                   # 父任务取消：继续向上取消，终态由父侧收口
    except Exception as e:
        logger.warning(f"[subagent_runner] 子Agent {agent_id} 异常: {e}")
        return {"status": "error", "summary": f"子Agent执行异常: {e}",
                "usage": _usage_of(sub_agent), "steps": sub_agent.llm_call_count}
    finally:
        await _close_quietly(_sub_client)       # 独立 client 归还（异常/取消路径同样清理）

    success = getattr(sub_agent, "status", None) == AgentStatus.COMPLETED
    summary = _extract_summary(sub_agent)
    usage = dict(sub_agent.accumulated_usage)  # 由 tool_executor 合并进父 Agent

    logger.info(
        f"[subagent_runner] 子Agent {agent_id} 完成: "
        f"status={'success' if success else 'failed'}, steps={sub_agent.llm_call_count}, "
        f"usage={usage}"
    )

    return {
        "status": "success" if success else "failed",
        "summary": summary,
        "usage": usage,
        "steps": sub_agent.llm_call_count,
    }


def _build_sub_task(config: SubagentConfig, task: str, context: Optional[Dict[str, Any]],
                    description: str = "") -> str:
    """组装子 Agent 的 task 描述（自包含，不继承父历史，长度有界且截断留痕）"""
    _task = task[:500]
    if len(task) > 500:
        logger.warning(f"[subagent_runner] task 超长已截断: {len(task)}→500 字")
    parts = []
    if description:
        parts.append(f"# 任务描述\n{description[:100]}")   # LLM 生成的任务本身描述（做什么）
    parts.append(f"## 执行规范\n{_task}")                    # prompt = 怎么做（步骤/方法/约束）
    if context:
        items = list(context.items())
        if len(items) > 20:
            logger.warning(f"[subagent_runner] context 键过多已截断: {len(items)}→20")
        lines = []
        for k, v in items[:20]:                            # 键数上限，防塞满
            _k = str(k)
            if len(_k) > 100:                              # 小欧 2026-11-28：键名也须有界
                logger.warning(f"[subagent_runner] context 键名超长已截断: {len(_k)}→100 字")
                _k = _k[:100]
            _v = str(v)
            if len(_v) > 200:
                logger.warning(f"[subagent_runner] context[{k}] 超长已截断: {len(_v)}→200 字")
                _v = _v[:200]
            lines.append(f"- {_k}: {_v}")                  # 单值上限，防大段文本
        if lines:
            parts.append("## 附加上下文\n" + "\n".join(lines))
    # 输出要求：配置给自由文本就用配置，否则用默认摘要要求（不再有封闭枚举 + if/else）
    parts.append("## 输出要求\n" + (
        config.output_instruction or "请输出简洁摘要（≤300字），包含关键发现和结论"
    ))
    return "\n\n".join(parts)


def _extract_summary(sub_agent) -> str:
    """从子 Agent 终态提取结果：FinalStep.response 是正文，reasoning 只是推理轨迹"""
    steps = getattr(sub_agent, "steps", []) or []
    for step in reversed(steps):
        if getattr(step, "TYPE", "") == "final":
            return (getattr(step, "response", "") or getattr(step, "error_message", "")
                    or getattr(step, "reasoning", "") or "")
    return steps[-1].get_content() if steps else ""      # 无终态时降级取末步正文
