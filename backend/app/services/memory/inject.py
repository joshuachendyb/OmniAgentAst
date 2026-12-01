# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-29 小欧 - 新建: 记忆注入层一期(build_memory_context), 对齐记忆注入契约;
#   自经 db.atxn('chat') 子线程取数, 分档配额裁剪, 异常零退化; 只产出 system 消息, 不自建注入路径。
# 2026-11-30 小欧 - 审计整改: 分档分配顺序改为全局→项目→会话, 使总量封顶时按会话→项目→全局的顺序裁剪。
# 2026-11-30 小欧 - 整改: 程序块取步骤上移至 _collect(render_procedural_block 转纯渲染);
#   注入日志 injected_ids 记块内全部来源(source_refs), 修正多任务块只记首来源的少报。
# 2026-11-30 小欧 - 去透传(KISS-DIRECT): 删 steps_of 后在 _collect 惰性调 storage.load_steps_by_task,
#   保持 memory→chat 惰性导入(避免模块导入期环依赖), 步骤读取单一真源。
# 2026-11-30 小欧 - 真实场景整改: 锚定检索传当前 task_id 排除自引用; 空间不足只留前缀不截半行来源;
#   omitted 只记完全未注入的块, 截断仍注入的块不再混入观测。
# 2026-11-30 小欧 - 二期接入: _collect 按开关追加语义([语义记忆])/画像([用户画像])块,
#   复用 retrieve 检索与 global 配额, 默认关零注入。
# 2026-11-30 小欧 - 观测落表: 每次注入在 memory_injection_log 落一行(feedback.log_injection,
#   与一期注入日志同名同义), 观测失败捕获降级不影响注入主流程。
# 2026-11-30 小欧 - 语义块按条目实际 scope 分组渲染, 避免会话/项目事实占用 global 配额。
# 2026-11-30 小欧 - 注入结果增块级来源清单(kind/scope/source_ref/source_refs), 观测日志据此落来源。
# 2026-11-30 小欧 - 复核修复: 实际进入注入消息的条目做命中回写(use_count/last_used_at),
#   为长期 TTL 续期与 usage 打分提供数据源; 回写失败只降级不影响注入。
# 2026-11-30 opencode - 复盘公共化: _since_iso 提升为 since_iso, 供运行时视图复用同一回看时间窗。
# 2026-12-01 opencode - 语义召回依赖 recall_facts 兜底(空/未命中关键词不再空手);
#   画像由全局拓展为全局+当前项目(base_filter 多 scope), 按条目实际 scope 分组注入。
# 2026-12-01 opencode - 程序/情景记忆优先读 memory_items 沉淀条目(active)单一真源,
#   无 active 条目时回落一期实时派生(零退化), 不再以实时视图作并列第二数据源。
# 2026-12-01 opencode - 注入观测按块来源 id 空间分流, injected_ids 只记记忆条目 id,
#   任务 id 归 source_task_ids; 命中回写只作用于记忆条目, 避免 task_id 混入污染 precision@k 口径。
# 2026-12-01 opencode - 插话二次召回去重: 新增 exclude_ids 参数, 在检索层逐来源排除已注入条目/任务,
#   彻底消除部分重叠块整块重灌与重复落观测; 默认空集不影响开场注入。
# 2026-12-01 opencode - 沉淀条目注入 scope 改从 kind 策略表(_ITEMS_SCOPE)派生, 与写侧单一真源同口径。

# 2026-12-01 opencode - kind 标识符对齐业界四分: fact→semantic, episode→episodic, procedure→procedural
#   (preference 不变); _ITEMS_PREFIX 键与 _items_block 调用同步, 存量由 db_initializer 一次性迁移。

# 2026-12-01 opencode - 双轨收敛: 删除「沉淀条目注入」通道(_items_block/_ITEMS_SCOPE), 情景/步骤统一实时派生,
#   memory_items 只承载 semantic/preference; profile→preference, recall_facts→recall_semantic, 修 episodic_lookback_days 断裂。


"""记忆注入层（一期）：分档预算、块收集、裁剪、产出注入消息。"""
import logging
import time
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from app.services.memory import config_keys, feedback, preference, semantic, store
from app.services.memory.episodic import recall_episodes, render_episodic_block
from app.services.memory.models import InjectionResult, MemoryBlock, SignatureMatch
from app.services.memory.procedural import find_similar_tasks, render_procedural_block

logger = logging.getLogger(__name__)

# 分配顺序 = 裁剪顺序的反序：总量封顶时最后分配的场景最先被裁。
# 定案裁剪顺序为会话→项目→全局，故分配顺序为全局→项目→会话。
_TRIM_ORDER = ("global", "project", "session")


def since_iso() -> str:
    """按回看天数计算时间窗下界（本地 ISO，无 Z，与 chat_tasks.created_at 同构）。"""
    return (datetime.now() - timedelta(days=config_keys.episodic_lookback_days())).isoformat()


def _truncate_text(text: str, quota: int, prefix: str, source_line: str) -> str:
    """超配额截断正文，保留前缀与来源行。"""
    if len(text) <= quota:
        return text
    if quota <= 0:
        return ""
    tail = ("\n" + source_line) if source_line else ""
    header = prefix or ""
    room = quota - len(header) - len(tail) - 1
    # 空间不足以完整放下来源行时只留前缀，禁止截出半行"来源任务 x"这种残缺文案。
    if room < 8:
        return (header + "…")[:quota]
    body_start = len(header)
    body_end = len(text) - len(tail) if (tail and text.endswith(tail)) else len(text)
    body = text[body_start:body_end].strip("\n")
    if len(body) > room:
        body = body[:room].rstrip() + "…"
    return header + body + tail


def _apply_budget(blocks: List[MemoryBlock]) -> InjectionResult:
    """按 scope 配额与总量上限裁剪，产出 system 消息。"""
    quotas = {
        "session": config_keys.budget_session(),
        "project": config_keys.budget_project(),
        "global": config_keys.budget_global(),
    }
    cap = min(config_keys.total_budget(), sum(max(0, v) for v in quotas.values()))
    messages: List[Dict[str, Any]] = []
    chars_by_scope: Dict[str, int] = {}
    omitted: List[str] = []
    injected_ids: List[str] = []
    source_task_ids: List[str] = []
    sources: List[Dict[str, Any]] = []
    remaining = cap

    for scope in _TRIM_ORDER:
        scope_budget = min(max(0, quotas[scope]), remaining)
        used = 0
        for block in (b for b in blocks if b.scope == scope):
            avail = scope_budget - used
            if avail <= 0:
                omitted.append(block.source_ref or block.kind)
                continue
            text = _truncate_text(block.text, avail, block.prefix, block.source_line)
            if not text.strip():
                continue
            messages.append({"role": "system", "content": text})
            used += len(text)
            refs = [r for r in (block.source_refs or [block.source_ref]) if r]
            # 按来源 id 空间分流：条目块记 memory_items.mem_handle，任务块记 chat_tasks.task_id。
            # ref_kind 必填：空值属构造缺陷，fail-closed 丢弃该块来源而非误归任务空间。
            if block.ref_kind == "item":
                injected_ids.extend(refs)
            elif block.ref_kind == "task":
                source_task_ids.extend(refs)
            else:
                logger.warning(f"[memory] 块 ref_kind 缺失(kind={block.kind}), 丢弃来源观测")
                refs = []
            sources.append({"kind": block.kind, "scope": block.scope,
                            "ref_kind": block.ref_kind,
                            "source_ref": block.source_ref, "source_refs": refs})
        chars_by_scope[scope] = used
        remaining -= used

    return InjectionResult(
        messages=messages,
        chars_by_scope=chars_by_scope,
        retrieval_ms=0.0,
        omitted=omitted,
        injected_ids=injected_ids,
        source_task_ids=source_task_ids,
        sources=sources,
    )


# 程序/情景记忆统一走实时派生(episodic/procedural.py)，memory_items 只承载 semantic/preference，
# 不再有「沉淀条目注入」通道，从根上消除同名不同义的双轨。


def _collect(conn, *, signature: str, session_id: str, task_id: Optional[str],
             exclude_ids: Optional[Set[str]] = None) -> InjectionResult:
    """子线程内执行：收集程序/情景/语义/画像块并裁剪预算。单块失败不影响其它块。"""
    exclude_ids = exclude_ids or set()
    blocks: List[MemoryBlock] = []

    # 程序记忆(操作步骤)：实时从同签名历史任务派生，不落库。
    if signature:
        try:
            matches = find_similar_tasks(conn, signature, session_id=session_id,
                                         since=since_iso(), exclude_task_id=task_id or "")
        except Exception as e:  # noqa: BLE001 - 程序检索失败降级为空
            logger.warning(f"[memory] 程序记忆检索失败, 降级: {type(e).__name__}: {e!r}")
            matches = []
        if exclude_ids:
            matches = [m for m in matches if m.task_id not in exclude_ids]
        if matches:
            try:
                from app.services.chat.storage import load_steps_by_task
                entries: List[Tuple[SignatureMatch, List[Dict[str, Any]]]] = []
                for match in matches:
                    try:
                        entries.append((match, load_steps_by_task(conn, match.task_id)))
                    except Exception as e:  # noqa: BLE001 - 单任务取步骤失败不影响其它
                        logger.warning(f"[memory] 读取任务步骤失败(task={match.task_id}): {type(e).__name__}: {e!r}")
                block = render_procedural_block(entries) if entries else None
            except Exception as e:  # noqa: BLE001 - 渲染失败降级为空
                logger.warning(f"[memory] 程序记忆渲染失败, 降级: {type(e).__name__}: {e!r}")
                block = None
            if block:
                blocks.append(block)

    # 情景记忆(情景事件)：实时从会话历史任务派生，不落库。
    try:
        episodes = recall_episodes(conn, session_id=session_id or None, task_id=task_id,
                                   top_k=config_keys.top_k())
    except Exception as e:  # noqa: BLE001 - 情景检索失败降级为空
        logger.warning(f"[memory] 情景记忆检索失败, 降级: {type(e).__name__}: {e!r}")
        episodes = []
    if exclude_ids:
        episodes = [e for e in episodes if e.task_id not in exclude_ids]
    if episodes:
        try:
            block = render_episodic_block(episodes)
        except Exception as e:  # noqa: BLE001 - 渲染失败降级为空
            logger.warning(f"[memory] 情景记忆渲染失败, 降级: {type(e).__name__}: {e!r}")
            block = None
        if block:
            blocks.append(block)

    # 二期：语义记忆（按关键词检索，命中才灌）与用户偏好（全局常驻偏好），默认关。
    # 语义检索按当前会话收敛（scope_ref=session_id → 会话 + 全局常驻），杜绝跨会话召回；
    # 无会话锚定时不检索，避免退化为全范围拉取。 — 2026-11-30 小欧
    if config_keys.semantic_enabled() and session_id:
        try:
            facts = semantic.recall_semantic(conn, keyword=signature or "", scope_ref=session_id)
            if exclude_ids:
                facts = [f for f in facts if f.mem_handle not in exclude_ids]
            grouped: Dict[str, List[Any]] = {}
            for fact in facts:
                grouped.setdefault(fact.scope or "global", []).append(fact)
            for scope, items in grouped.items():
                block = semantic.render_semantic_block(items)
                if block:
                    blocks.append(block)
        except Exception as e:  # noqa: BLE001 - 语义记忆失败降级为空
            logger.warning(f"[memory] 语义记忆读取失败, 降级: {type(e).__name__}: {e!r}")
    if config_keys.preference_enabled():
        # 用户偏好 = 全局常驻偏好 + 当前项目偏好，无需关键词命中；按条目实际 scope 分组注入。
        try:
            from app.config import get_config
            project_ref = (get_config().get_project_root() or "").strip()
        except Exception as e:  # noqa: BLE001 - 项目根不可得时仅取全局偏好
            logger.warning(f"[memory] 项目根读取失败, 偏好仅取全局: {type(e).__name__}: {e!r}")
            project_ref = ""
        try:
            items = preference.load_preference(conn, scope_ref=project_ref or None)
            if exclude_ids:
                items = [it for it in items if it.mem_handle not in exclude_ids]
            grouped: Dict[str, List[Any]] = {}
            for item in items:
                grouped.setdefault(item.scope or "global", []).append(item)
            for scope, group_items in grouped.items():
                block = preference.render_preference_block(group_items, scope=scope)
                if block:
                    blocks.append(block)
        except Exception as e:  # noqa: BLE001 - 偏好读取失败降级为空
            logger.warning(f"[memory] 用户偏好读取失败, 降级: {type(e).__name__}: {e!r}")

    result = _apply_budget(blocks)
    # 命中回写：真正进入注入消息的条目累加使用次数并推进最近使用时间，供 TTL 续期与 usage 打分；
    # 回写失败只降级，不得影响注入主流程。非记忆条目的来源 id 不匹配即无操作。
    if result.injected_ids:
        try:
            store.touch_usage(conn, result.injected_ids)
        except Exception as e:  # noqa: BLE001 - 回写失败不影响注入
            logger.warning(f"[memory] 命中回写失败, 降级: {type(e).__name__}: {e!r}")
    return result


async def build_memory_context(*, signature: str = "", session_id: str = "",
                               task_id: Optional[str] = None,
                               exclude_ids: Optional[Iterable[str]] = None) -> InjectionResult:
    """构建记忆上下文（一期唯一入口）：开关关/异常/无命中一律返回空结果，零退化。

    exclude_ids: 已注入来源 id（记忆条目 id + 来源任务 id）；插话二次召回传入开场已注入来源，
    在检索层逐来源排除，避免同一批记忆重复灌入 system 与重复落 injection_log 污染 precision@k。
    """
    started = time.perf_counter()
    if not config_keys.memory_enabled():
        return InjectionResult(retrieval_ms=(time.perf_counter() - started) * 1000.0)

    try:
        from app.db.database import db
        result = await db.atxn("chat", _collect, signature=signature or "",
                               session_id=session_id or "", task_id=task_id,
                               exclude_ids=set(exclude_ids or ()))
    except Exception as e:  # noqa: BLE001 - 任何 DB/检索异常都零退化
        logger.warning(f"[memory] 记忆上下文构建失败, 零退化(task={task_id}): {type(e).__name__}: {e!r}")
        return InjectionResult(retrieval_ms=(time.perf_counter() - started) * 1000.0)

    result.retrieval_ms = (time.perf_counter() - started) * 1000.0
    if result.messages:
        # 二期观测落表：与文件日志字段同名同义，不产生两套口径；失败降级不影响注入。
        try:
            from app.db.database import db
            await db.atxn("chat", feedback.log_injection, task_id=task_id or "", result=result)
        except Exception as e:  # noqa: BLE001 - 观测落表失败不影响注入主流程
            logger.warning(f"[memory] 观测落表失败, 降级: {type(e).__name__}: {e!r}")
        # 观测记录字段名与二期 memory_injection_log 列同名同义(一期写日志通道, 二期落表)
        logger.info(
            f"[memory] 注入 task={task_id} scopes={result.chars_by_scope} "
            f"ms={result.retrieval_ms:.1f} omitted_ids={result.omitted} injected_ids={result.injected_ids}"
        )
    return result
