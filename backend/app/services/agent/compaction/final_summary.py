# -*- coding: utf-8 -*-
# 编辑历史:
#   2026-12-15 小欧 - 新建 final 压缩摘要三件套(判定/拼装/注册执行): final 后异步把增量压成新摘要写回紧邻前任务行(下次 link 锚点前移), 失败不重试锚点不动 — 小欧-2026-12-15
#   2026-12-15 小欧 - 全量草案整改: 四条件纯判定/三态证据源/本任务段计数/全量token尺/两级feed/强引用防重登记/写回本任务行/同步登记 — 小欧-2026-12-15
#   2026-12-15 小欧 - 二次核查整改: assemble 改读 load_anchor_delta dict 口径; delta 空/生成空/写回失败三处静默返回补留痕(每次跳过/失败均写回留痕) — 小欧-2026-12-15
#   2026-12-15 小欧 - 留痕统一改标准 logger(禁 log_print): 登记/拼装/判定/两级feed/生成/写回/异常全链路带 task_id 与判定值, 静默返回点全覆盖 — 小欧-2026-12-15
#   2026-12-15 小欧 - 注释清理: 删除编辑历史与注释中的文档号/章节号/问题编号/会审标记, 保留全部技术事实与历史条目, 最新一条置于板块最下 — 小欧-2026-12-15
#   2026-12-15 小欧 - 判定改转载后口径: 先加载锚点后下一任务步起至当前步的转载段, 再对整段 delta 同时判定 token 与 FC 轮数 — 小欧-2026-12-15
#   2026-12-15 小欧 - 口径订正: 新建条目写回紧邻前任务行系草案旧述, 现行以写回本任务行成锚为准 — 小欧-2026-12-15
#   2026-12-15 小欧 - 第二级前加参数截断级保轮次, should删has_final冗余形参(三态已在execute早门校验), 超窗线注释补预算恒低于判定线说明 (两级丢弃顺序与estimator口径不变)
#   2026-12-15 小欧 - conv 组装环节补开始/完成两条链路留痕(旧摘要长/增量条数/增量token), 补齐真实后端定位组装阶段的盲区 — 小欧-2026-12-15
#   2026-12-15 小欧 - 终态压缩改用独立活客户端(从模型配置派生私有池快照, 不复用已 close 的任务快照, 治 UNKNOWN); 超窗 FC 处理按 26 号文档 §五定序(第一级 use_tool_observation 切详情→truncate_tool_call_args 截参数保轮→keep_valuable_messages 按价值丢轮, 每级后复算 ctx 口径 token 打 log, 末级预算恒低于 ctx 必然收敛), 不引 start 阶梯裁剪 — 小欧-2026-12-15
#   2026-12-15 小欧 - 超窗判定线改裸窗口 ctx(取消调节系数, 北京老陈定: ctx 就是窗口本身): 组装后与每级复算三处同对窗口一线, 100K 仍只作触发门槛; 第三级预算仍取 ctx 派生目标线恒低于窗口保收敛
#   2026-12-15 小欧 - final 生成摘要写回前加往次标签(北京老陈定): 生成非空后剥旧标签再前置往次标签(常量自带换行收尾)后存库, 下次 start 读锚先剥净重加不双层
#   2026-12-15 小欧 - 修 3 字段 SimpleNamespace 冒充真实 agent 致 LLM 链路缺 llm_call_count 等字段 AttributeError(final 恒失败): 改 _ClientOverride 委托包装(仅覆盖 llm_client, 其余属性反射真实 agent); 超窗第三级后仍超线文案随编号订正 — 小欧-2026-12-15
#   2026-12-15 小欧 - 调用前工作改同步前置(北京老陈定: final 落库完成后、后台启用前完成): 新增 prepare_final_compaction 同步做三态门/组装/统计判定/超窗三级处理(不通过返 None 不建后台任务), execute_final_compaction 只剩独立客户端/生成校验/加标签/写回, 登记签名收 prepared 结果
#   2026-12-15 小欧 - 前置异常自兜底: prepare 内部 try/except 归因"前置失败"返 None(与 execute 对称, 终态不受影响), 异常不再冒泡到收尾段外层被误称"登记失败" — 小欧-2026-12-15
#   2026-12-15 小欧 - 判定注释订正: should 的三态证据门表述由 execute 早门改同步前置(前置拆分后旧述失效), 判定逻辑与形参不变 — 小欧-2026-12-15
#   2026-12-15 小欧 - 终步摘要状态落库 mark_final_summary_status(skipped/pending/done/failed 写 chat_tasks 真源并播报 task_final_summary 唤醒); prepare 增结果版 prepare_final_compaction_outcome 区分跳过与异常失败
#   2026-12-15 小欧 - 三审清理: 删零生产调用的 prepare_final_compaction 包装(只保留 outcome 版单入口, 禁 backward); 写回让位(已有锚点)改标 done 不误报失败, 行不存在才标 failed
#   2026-12-19 小欧 - final 触发 tok 判定与 loop 裁剪同线(北京老陈定): should_final_compact 删 trigger_max_tokens 形参增 ctx 必填, 判定改用 trim_trigger_line 唯一真源; 调用处 _ctx 单点定义, 判定日志改打有效触发线与 ctx; linked/FC保活轮条件不变
#   2026-12-19 小欧 - 判定单点求值: should 改收调用方以 trim_trigger_line 算好的 trigger_line 必填回归纯判定(删函数内重复读配置, 日志线与判定线恒同源), 线非正时打留证日志不改变判定; 第3级目标线改复用已定义的 _ctx; 文档串中 100K 旧述改有效触发线表述 — 小欧-2026-12-19
"""compaction.final_summary — final 压缩摘要编排(触发判定/输入拼装/执行) — 小欧 2026-12-15

final 后异步增量压缩, 写回本任务行成锚点,
下个任务 start 零调用复用。本模块只编排, 摘要生成/模板/校验全复用 compaction 既有口径。
"""
import asyncio
from typing import Dict, List, Optional, Set, Tuple

from app.logger import (
    logger,  # 标准 logger 留痕(禁 log_print), 内容必带 task_id 与判定值 — 小欧-2026-12-15
)
from app.services.agent.agent_utils import (
    get_loop_trim_trigger_threshold,
    get_protected_rounds_from_config,
    trim_trigger_line,
)
from app.services.agent.compaction.assembler import normalize_persisted_messages
from app.services.agent.compaction.prune import (
    keep_valuable_messages,
    use_tool_observation,
)
from app.services.agent.compaction.split_turn import truncate_tool_call_args
from app.services.agent.compaction.summary import (
    estimate_summary_fed_messages_tokens,
    generate_merged_incremental_summary,
    remove_leading_summary_source_labels,
)
from app.services.agent.compaction.summary_prompt import load_summary_template_spec
from app.services.agent.compaction_constants import SUMMARY_PREFIX_PREVIOUS
from app.services.agent.fc_message_types import fc_atomic_units
from app.services.agent.message_builder import MessageBuilder
from app.services.agent.steps import FinalStep
from app.services.task.event_bus import publish_event, publish_for_task
from app.services.task.task_constant import (
    EVENT_TASK_FINAL_SUMMARY,
    FINAL_SUMMARY_STATUS_DONE,
    FINAL_SUMMARY_STATUS_FAILED,
    FINAL_SUMMARY_STATUSES,
)

_PENDING_TASKS: Set[asyncio.Task] = set()  # 强引用防 GC(connection_scope 同口径), done 回调释放
_REGISTERED: Set[str] = set()  # 以 task_id 防重复登记


def register_final_compaction(agent, prepared: Tuple[str, List[Dict], int]) -> Optional[asyncio.Task]:
    """异步登记(强引用持任务防 GC, 以 task_id 防重, 无运行事件循环返回 None; prepared 为同步前置处理结果, 由调用方在落库后登记前同步算好传入) — 小欧 2026-12-15"""
    _tid = getattr(agent, "task_id", "") or ""
    if not _tid:
        logger.warning("[final_summary] 登记跳过: task_id 为空, 不登记")
        return None
    if _tid in _REGISTERED:
        logger.info(f"[final_summary] 登记跳过(task={_tid}): 已登记防重")
        return None
    try:
        _loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.warning(f"[final_summary] 登记跳过(task={_tid}): 无运行事件循环, 下次 start 老路兜底")
        return None  # 无运行事件循环(同步路径)不登记, 下次 start 老路兜底
    _REGISTERED.add(_tid)
    logger.info(f"[final_summary] 已登记(task={_tid}): 后台压缩任务启动")
    _task = _loop.create_task(execute_final_compaction(agent, prepared), name=f"final-compact:{_tid}")
    _PENDING_TASKS.add(_task)

    def _done(t, _tid=_tid):
        _PENDING_TASKS.discard(t)
        _REGISTERED.discard(_tid)
        if t.cancelled():
            logger.warning(f"[final_summary] 后台任务已取消(task={_tid}): 锚点不动")
        elif t.exception() is not None:
            logger.error(f"[final_summary] 后台任务异常(task={_tid}): {t.exception()!r}", exc_info=t.exception())

    _task.add_done_callback(_done)
    return _task


async def mark_final_summary_status(agent, status: str, error: str = "") -> bool:
    """落库终步摘要状态并播报唤醒事件(task_final_summary); 状态词表只认 task_constant 单源 — 小欧 2026-12-15
    真源为 chat_tasks.final_summary_status, 事件仅作前端即时刷新唤醒; 落库失败只告警返回 False, 不抛异常。"""
    _tid = getattr(agent, "task_id", "") or ""
    if not _tid or status not in FINAL_SUMMARY_STATUSES:
        logger.warning(f"[final_summary] 状态落库跳过(task={_tid!r}, status={status!r}): 参数非法")
        return False
    _err = (error or "").strip()[:200]
    try:
        from app.db import db as _db
        from app.services.chat import storage as _storage
        _ok = await _db.atxn("chat", lambda c: _storage.set_final_summary_status(
            c, task_id=_tid, status=status, error=_err))
        if not _ok:
            logger.warning(f"[final_summary] 状态落库未命中(task={_tid}, status={status}): 任务行不存在或写库失败")
            return False
        _payload = {"error": _err} if _err else {}
        _meta = getattr(agent, "_start_meta", None) or {}
        _session_id = _meta.get("session_id") or ""
        if _session_id:
            publish_event(EVENT_TASK_FINAL_SUMMARY,
                          {"task_id": _tid, "status": status, "payload": _payload},
                          session_id=_session_id)
        else:
            publish_for_task(EVENT_TASK_FINAL_SUMMARY, _tid,
                             extra={"status": status, "payload": _payload})
        logger.info(f"[final_summary] 状态已落库并播报(task={_tid}): status={status}" + (f" error={_err}" if _err else ""))
        return True
    except Exception as e:
        logger.warning(f"[final_summary] 状态落库异常(task={_tid}, status={status}, 不影响主流程): {type(e).__name__}: {e!r}")
        return False


def _final_outcome(agent) -> str:
    """已发射 FinalStep 的 outcome(证据源=agent.steps 发射全量, 无 FinalStep 返回空) — 小欧 2026-12-15"""
    for _s in reversed(getattr(agent, "steps", []) or []):
        if isinstance(_s, FinalStep):
            return _s.outcome or ""
    return ""


def should_final_compact(*, linked: bool, fc_rounds: int, delta_tokens: int,
                         keep_rounds: int, trigger_line: int) -> bool:
    """触发判定(纯函数, 双阈值合取): linked 且 FC轮数>保活轮 且 增量估算>传入有效触发线(调用方以 trim_trigger_line 唯一真源单点求值后传入, 与 loop 裁剪同线) — 小欧 2026-12-15; 2026-12-19 小欧改收 trigger_line 必填回归纯判定; FinalStep 三态证据已在 prepare 同步前置校验, 本函数不重复形参"""
    return bool(linked and fc_rounds > keep_rounds and delta_tokens > trigger_line)


def _delta_fc_rounds(delta: List[Dict]) -> int:
    """转载后整段 delta 的 FC 轮数(fc_atomic_units 正规切分, 纯文本最终答复不计数) — 小欧 2026-12-15"""
    return sum(1 for _u in fc_atomic_units(delta)
               if _u and delta[_u[0]].get("role") == "assistant" and delta[_u[0]].get("tool_calls"))


def assemble_final_delta(agent) -> Tuple[str, List[Dict]]:
    """输入拼装(与 start 同一 conv 组装函数链): load_anchor_delta 加载(内部锚点查询+按界加载与 start 现状逐字同源, 返回 raw), 再以 start 同参数走 normalize_persisted_messages 与 remove_leading_summary_source_labels 归一 — 小欧 2026-12-15"""
    meta = getattr(agent, "_start_meta", None) or {}
    root_id = meta.get("context_root_task_id") or ""
    session_id = meta.get("session_id") or ""
    if meta.get("context_link_mode") != "linked" or not root_id or not session_id:
        logger.warning(f"[final_summary] 拼装跳过(task={getattr(agent, 'task_id', '')}): "
                       f"mode={meta.get('context_link_mode')!r} root={root_id!r} session={session_id!r}(须 linked 且三者齐全)")
        return "", []
    logger.info(f"[final_summary] 开始组装(task={agent.task_id}): session={session_id} root={root_id}(加载锚点后至本任务转载段)")
    from app.services.chat.history_loader import (
        load_anchor_delta,  # 局部导入防包级环(与 summary 局部 import MessageBuilder 同惯例)
    )
    _res = load_anchor_delta(session_id, root_id, agent.task_id, include_current=True)
    if not _res.get("ok"):
        logger.warning(f"[final_summary] 拼装跳过(task={agent.task_id}): 锚点增量加载未 ok(session={session_id}, root={root_id})")
        return "", []
    _anchor = _res.get("anchor") or {}
    _old_summary = remove_leading_summary_source_labels(_anchor.get("summary") or "")
    _delta = normalize_persisted_messages(_res.get("messages") or [], drop_last_user=False)
    logger.info(f"[final_summary] 组装完成(task={agent.task_id}): 旧摘要长={len(_old_summary)} 增量条数={len(_delta)} 增量token={MessageBuilder._estimate_tokens(_delta)}")
    return _old_summary, _delta


class _ClientOverride:
    """轻量委托包装: 仅覆盖 llm_client, 其余属性透传真实 agent — 小欧 2026-12-15

    替代仅 3 字段的 SimpleNamespace: LLM 成功/失败链路经 _log_llm_response 读 agent.llm_call_count
    等真实 agent 字段, 缺字段即 AttributeError 致 final 恒失败; 委托包装反射真实 agent, 后续链路
    增读字段不再静默崩。
    """
    def __init__(self, base, client):
        self._base = base
        self.llm_client = client

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_base"), name)


def prepare_final_compaction_outcome(agent) -> Tuple[Optional[Tuple[str, List[Dict], int]], str]:
    """调用 LLM 前同步前置(北京老陈定: final 落库完成后、后台启用前由收尾段同步执行): 三态门 → 组装 → 统计判定(能压才继续, 有效触发线) → 超窗 FC 处理(第一级切详情→参数截断→第三级按价值丢轮, 每级后复算 token 对裸窗口 ctx 打 log, 末级预算恒低于窗口)。任一门不通过返 (None, "")(留痕跳过, 不建后台任务); 通过返回 ((旧摘要, 处理后消息, 处理后 token), "") 供后台执行段消费; 自身异常自兜底返 (None, 归因) 并留痕 — 小欧-2026-12-15"""
    _tid = getattr(agent, "task_id", "") or ""
    try:
        _outcome = _final_outcome(agent)
        if _outcome not in ("completed", "failed", "cancelled"):
            logger.warning(f"[final_summary] 跳过(task={_tid}): 无 FinalStep 三态证据(outcome={_outcome!r}), 不执行")
            return None, ""
        anchor_summary, delta = assemble_final_delta(agent)
        if not delta:
            logger.warning(f"[final_summary] 跳过(task={_tid}, outcome={_outcome}): delta 为空(拼装无增量或被上游跳过, 见上行拼装日志), 锚点不动")
            return None, ""
        meta = getattr(agent, "_start_meta", None) or {}
        _rounds = _delta_fc_rounds(delta)
        _tokens = MessageBuilder._estimate_tokens(delta)
        _keep = get_protected_rounds_from_config()
        _linked = meta.get("context_link_mode") == "linked"
        # 判断组装后的 conv 的 token 是否达到压缩标准: linked 且 FC 轮数大于保护轮数且 token 大于有效触发线(与 loop 裁剪同线) — 小欧-2026-12-19
        _ctx = int(agent.message_builder.MAX_CONTEXT_TOKENS)
        _line = trim_trigger_line(_ctx)
        if _line <= 0:
            logger.warning(f"[final_summary] 触发线非正(task={_tid}, outcome={_outcome}): line={_line} ctx={_ctx}, 小窗口下 tok 条件对非空增量恒成立, 判定实质只剩 linked 与保活轮两条件")
        if not should_final_compact(
                linked=_linked,
                fc_rounds=_rounds, delta_tokens=_tokens,
                keep_rounds=_keep, trigger_line=_line):
            logger.info(f"[final_summary] 跳过(task={_tid}, outcome={_outcome}): 判定未达标 "
                        f"linked={_linked} rounds={_rounds}(须>{_keep}) tokens={_tokens}(须>{_line}) ctx={_ctx} delta条数={len(delta)}")
            return None, ""
        logger.info(f"[final_summary] 判定通过(task={_tid}, outcome={_outcome}): "
                    f"rounds={_rounds}(>{_keep}) tokens={_tokens}(>{_line}) ctx={_ctx} delta条数={len(delta)} 旧摘要长={len(anchor_summary or '')}")
        # 超窗 FC 处理(三级定序, 不引 start 阶梯裁剪):
        # 第一级 use_tool_observation 切详情段 →
        # 第二级参数截断级 truncate_tool_call_args 截巨型参数保轮次 →
        # 第三级 keep_valuable_messages 按价值丢轮;
        #   每级后复算 token 对判定线打 log; 判定线恒用裸窗口 ctx(北京老陈定: ctx 就是窗口本身, 不乘调节系数, 也不用触发线上限——有效触发线只在上方触发判定出现); 第三级预算=trim 目标线恒低于窗口, 处理后必然收敛到窗口线下, 才交后台调 LLM。
        summary_fed_messages = delta
        _cur = estimate_summary_fed_messages_tokens(summary_fed_messages)
        logger.info(f"[final_summary] 组装后(task={_tid}): 条数={len(summary_fed_messages)} fed_tokens={_cur} ctx线={_ctx}")
        if _cur > _ctx:
            summary_fed_messages, _released = use_tool_observation(summary_fed_messages)
            _cur = estimate_summary_fed_messages_tokens(summary_fed_messages)
            logger.info(f"[final_summary] 第1级:切详情段后(task={_tid}): 释放={_released} 条数={len(summary_fed_messages)} fed_tokens={_cur} ctx线={_ctx}")
        if _cur > _ctx:
            summary_fed_messages = truncate_tool_call_args(summary_fed_messages)
            _cur = estimate_summary_fed_messages_tokens(summary_fed_messages)
            logger.info(f"[final_summary] 第2级:参数截断后(task={_tid}): 条数={len(summary_fed_messages)} fed_tokens={_cur} ctx线={_ctx}")
        if _cur > _ctx:
            _target = get_loop_trim_trigger_threshold(_ctx)
            summary_fed_messages = keep_valuable_messages(summary_fed_messages, _target, estimate_summary_fed_messages_tokens)
            _cur = estimate_summary_fed_messages_tokens(summary_fed_messages)
            logger.info(f"[final_summary] 第3级:按价值丢轮后(task={_tid}): 条数={len(summary_fed_messages)} fed_tokens={_cur} 目标线={_target}(<ctx线{_ctx})")
            if _cur > _target:
                logger.warning(f"[final_summary] 第三级后仍超目标线(task={_tid}), 放行并留证")
        return (anchor_summary, summary_fed_messages, _cur), ""
    except Exception as e:
        logger.error(f"[final_summary] 前置失败(task={_tid}, 锚点不动): {type(e).__name__}: {e!r}", exc_info=True)
        return None, f"前置处理异常：{type(e).__name__}: {e}"


async def execute_final_compaction(agent, prepared: Tuple[str, List[Dict], int]) -> bool:
    """后台执行(仅剩调用 LLM 与写回): 独立活客户端 → loop 模板增量生成(内部校验) → 加往次标签 → 写回本任务行。失败恒 False 不重试, 全程留痕。不设执行期取消复查(outcome=cancelled 三态同等进入已在同步前置校验) — 小欧 2026-12-15"""
    _tid = getattr(agent, "task_id", "") or ""
    _fresh = None
    try:
        anchor_summary, summary_fed_messages, _cur = prepared
        # 独立活客户端(B): 任务终态已 close 快照, 从其模型配置派生携带私有池的新快照, 不复用已关闭句柄 → 治 UNKNOWN
        _fresh = agent.llm_client.snapshot()
        _mdl = getattr(_fresh, "llm_model", None)
        logger.info(f"[final_summary] 独立客户端就绪(task={_tid}): model={getattr(_mdl, 'model', '')} provider={getattr(_mdl, 'provider', '')}")
        logger.info(f"[final_summary] 开始生成(task={_tid}): fed条数={len(summary_fed_messages)} fed_tokens={_cur} 旧摘要长={len(anchor_summary or '')} loop模板")
        _llm_shim = _ClientOverride(agent, _fresh)
        new_summary = await generate_merged_incremental_summary(
            _llm_shim, summary_fed_messages, anchor_summary or None, template_spec=load_summary_template_spec(loop=True))
        if not new_summary:
            logger.warning(f"[final_summary] 跳过写回(task={_tid}): 生成摘要为空(LLM/校验层已留痕见上), 锚点不动")
            await mark_final_summary_status(agent, FINAL_SUMMARY_STATUS_FAILED, "生成摘要为空")
            return False
        # 写回前加往次标签(北京老陈定): 本任务行存带标签文本, 下个任务 start 读锚先剥净再按来源重加, 不双层
        new_summary = SUMMARY_PREFIX_PREVIOUS + remove_leading_summary_source_labels(new_summary).lstrip("\n")
        logger.info(f"[final_summary] 生成完成(task={_tid}): 新摘要长={len(new_summary)}, 准备写回本任务行")
        from app.db import db as _db
        from app.services.chat import storage as _storage
        _ok = await _db.atxn("chat", lambda c: _storage.save_final_cover_summary(
            c, current_task_id=_tid, summary=new_summary))
        if _ok:
            logger.info(f"[final_summary] 已写锚(task={_tid}): 本任务行 task_summary 已更新 len={len(new_summary)}, 下个 linked 任务 start 将复用为锚点")
            await mark_final_summary_status(agent, FINAL_SUMMARY_STATUS_DONE)
        else:
            logger.info(f"[final_summary] 未写回本任务行(task={_tid}): 已有锚点让位或行不存在(详见 storage 层日志), 锚点以先写者为准")
            _exist = await _db.atxn("chat", lambda c: c.execute(
                "SELECT task_summary FROM chat_tasks WHERE task_id=?", (_tid,)).fetchone())
            if _exist and (_exist[0] or "").strip():
                await mark_final_summary_status(agent, FINAL_SUMMARY_STATUS_DONE)
            else:
                await mark_final_summary_status(agent, FINAL_SUMMARY_STATUS_FAILED, "摘要写回失败（任务行不存在）")
        return bool(_ok)
    except Exception as e:
        logger.error(f"[final_summary] 执行失败(task={_tid}, 锚点不动): {type(e).__name__}: {e!r}", exc_info=True)
        await mark_final_summary_status(agent, FINAL_SUMMARY_STATUS_FAILED, f"生成异常：{type(e).__name__}: {e}")
        return False
    finally:
        if _fresh is not None:
            try:
                await _fresh.close()
                logger.info(f"[final_summary] 独立客户端已关闭(task={_tid})")
            except Exception as _ce:
                logger.warning(f"[final_summary] 关闭独立客户端失败(task={_tid}): {_ce}")
