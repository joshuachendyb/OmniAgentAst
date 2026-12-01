# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 记忆三期巩固作业 consolidate.run 五步框架; 近重复合并:
#   正文去标点/空白归一后分组, 组内按 len(content)*importance 保留信息量最大条,
#   其余走 store.supersede_item 统一写口; 幂等靠 status=active 过滤。
# 2026-11-30 小欧 - 冲突消解: 同 subject 按来源权威阶梯取最新, 其余走统一 supersede 写口;
#   权威阶梯复用 store.source_authority 唯一真源。
# 2026-11-30 小欧 - 提炼: episode 升 fact 候选、同类成功任务升 procedure 候选, 均经候选唯一写入口;
#   同类判定复用 task_signature 与时间窗收敛, 不自动生效。
# 2026-11-30 小欧 - 衰减归档: 按半衰期降 importance, 低于阈值且长期未用置 archived;
#   归档仅改状态, 检索基座过滤即生效, 不物理删除。
# 2026-11-30 小欧 - 整改:
#   接任务收尾异步/启动延迟/定时空闲三触发, run_once 互斥防重入, 关闭开关即空跑;
#   衰减改增量锚点(structured._decayed_at), 同批连跑两次 importance 不再二次复利;
#   procedure 候选复用 storage.load_steps_by_task + procedural.extract_tool_steps 落可复跑步骤;
#   提炼候选上限走 config_keys.signature_candidates, 代表任务经 find_similar_tasks 同口径取;
#   归档走 store.archive_item 统一写口并落 memory_audit; run 返回 elapsed_ms 供 ≤5s 探针;
#   冲突分组按 scope+scope_ref+kind+subject 收敛, 不跨项目/类型误 supersede。
# 2026-11-30 小欧 - 三期复查修复: 去重/冲突消解复用 store.base_filter 有效性条件(双时态),
#   过期条目不再参与合并或 supersede 当前有效条目; 提炼判重补 scope+scope_ref, 跨项目同内容不误抑制。
# 2026-11-30 小欧 - 复核修复: 提炼取任务改引用 procedural.USER_SOURCE, 消除 creation_source 字面量重复。
# 2026-12-01 opencode - MEM-01/06: 提炼产物先脱敏路径/凭据再经门控入库, procedure 按可信来源
#   tool_observed 落 active(短 TTL)可被注入; episode 升 fact 仍脱敏且走候选, 不放行敏感原文。
"""记忆三期巩固作业：近重复合并→冲突消解→提炼→衰减→归档（+可选增强建边）。"""
import asyncio
import json
import logging
import re
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.constants import ChatTaskStatus
from app.services.memory import config_keys, procedural, store, write_gate

logger = logging.getLogger(__name__)

_PUNCT = re.compile(r"[\s,，。.!！?？~～、「」『』“”‘’'\"()（）\[\]【】:：;；/\\|—\-_]+")

# 衰减锚点写在 structured 内的保留键（不新增表/列，不影响其它 structured 内容）。
_DECAY_ANCHOR_KEY = "_decayed_at"

# 启动后延迟秒数（错开启动高峰，避免与主链路争用）；定时间隔走配置。
_STARTUP_DELAY_SECONDS = 120

# run_once 互斥：同一事件循环内三触发不并发跑同一批数据。
_running = False
# 任务收尾异步触发的任务强引用集合（防 create_task 结果被 GC 提前回收）。
_bg_tasks: set = set()


def _normalize_text(content: str) -> str:
    """正文归一化：去全部空白与常见标点、小写，用于近重复分组。"""
    return _PUNCT.sub("", (content or "").lower())


def _dedup(conn) -> Dict[str, int]:
    """近重复合并：正文归一后同组，保留信息量最大条，其余 superseded。"""
    valid_where, valid_args = store.base_filter(None, None)
    rows = conn.execute(
        f"SELECT * FROM memory_items WHERE {valid_where}"
        " ORDER BY scope, scope_ref, kind, recorded_at DESC", valid_args).fetchall()
    groups: Dict[tuple, List] = {}
    for row in rows:
        norm = _normalize_text(row["content"])
        if not norm:
            continue
        key = (row["scope"], row["scope_ref"], row["kind"], norm)
        groups.setdefault(key, []).append(row)
    merged = 0
    for items in groups.values():
        if len(items) < 2:
            continue
        winner = max(
            items,
            key=lambda r: (len(r["content"] or "") * float(r["importance"]), r["id"]))
        for loser in items:
            if loser["id"] != winner["id"]:
                merged += int(store.supersede_item(
                    conn, loser["id"], winner["id"], actor="consolidate"))
    return {"merged": merged}


def _conflict(conn) -> Dict[str, int]:
    """冲突消解：同 scope+scope_ref+kind+subject 多条有效，按来源权威阶梯取最新，其余 superseded。

    分组限定到四维：跨项目/跨类型的同名 subject 不互相 supersede；
    权威阶梯与读时去冗同源复用 store.source_authority，不另立排序。
    """
    valid_where, valid_args = store.base_filter(None, None)
    rows = conn.execute(
        f"SELECT * FROM memory_items WHERE {valid_where} AND subject IS NOT NULL "
        "ORDER BY scope, scope_ref, kind, subject, recorded_at DESC", valid_args).fetchall()
    groups: Dict[tuple, List] = {}
    for row in rows:
        key = (row["scope"], row["scope_ref"], row["kind"], row["subject"])
        groups.setdefault(key, []).append(row)
    resolved = 0
    for items in groups.values():
        if len(items) < 2:
            continue
        winner = max(
            items,
            key=lambda r: (store.source_authority(r["source_type"]), r["recorded_at"] or "", r["id"]))
        for loser in items:
            if loser["id"] != winner["id"]:
                resolved += int(store.supersede_item(
                    conn, loser["id"], winner["id"], actor="consolidate"))
    return {"resolved": resolved}


def _distill_episodes(conn) -> int:
    """episode 稳定结论升 fact 候选，经候选唯一写入口，不自动生效。"""
    rows = conn.execute(
        "SELECT * FROM memory_items WHERE kind='episode' AND status='active'").fetchall()
    made = 0
    for row in rows:
        content = write_gate.redact_dangerous(row["content"] or "")
        if not content:
            continue
        h = store.compute_content_hash(content)
        if conn.execute(
                "SELECT 1 FROM memory_items WHERE kind='fact' AND scope=? AND scope_ref=?"
                " AND content_hash=? LIMIT 1",
                (row["scope"], row["scope_ref"], h)).fetchone():
            continue
        write_gate.propose_candidate(conn, {
            "scope": row["scope"], "scope_ref": row["scope_ref"], "kind": "fact",
            "subject": row["subject"], "title": row["title"], "content": content,
            "source_type": "agent_inferred", "source_ref": row["id"],
            "confidence": 0.5, "importance": float(row["importance"]),
            "structured": json.dumps({"distilled_from": row["id"]}),
        }, actor="consolidate")
        made += 1
    return made


def _load_tool_steps(conn, task_id: str) -> List[str]:
    """复用 storage.load_steps_by_task + procedural.extract_tool_steps 取可复跑步骤。"""
    if not task_id:
        return []
    from app.services.chat import storage
    try:
        steps = storage.load_steps_by_task(conn, task_id)
    except Exception as exc:  # noqa: BLE001 - 取步骤失败不阻断提炼, 退化为签名模板
        logger.warning(f"[memory] 提炼读取任务步骤失败(task={task_id}): {exc}")
        return []
    return procedural.extract_tool_steps(steps, config_keys.procedural_max_steps())


def _render_procedure_content(success_count: int, sig: str, steps: List[str]) -> str:
    """渲染做法模板正文：成功次数 + 签名 + 可复跑步骤（无步骤时明示）。"""
    lines = [f"同类任务成功完成 {success_count} 次（签名：{sig}）"]
    if steps:
        lines.append("可复跑步骤：")
        lines.extend(f"{i + 1}. {s}" for i, s in enumerate(steps))
    else:
        lines.append("暂无可复跑步骤记录")
    return "\n".join(lines)


def _distill_procedures(conn) -> int:
    """同类任务成功≥3次升 procedure 可信条目（tool_observed，经门控按来源权威生效；复用签名与时间窗）。"""
    since = (datetime.now() - timedelta(days=config_keys.episode_lookback_days())).isoformat()
    limit = config_keys.signature_candidates()
    rows = conn.execute(
        "SELECT task_id, user_input, error_message FROM chat_tasks "
        "WHERE creation_source=? AND status=? AND created_at >= ? "
        "ORDER BY created_at DESC LIMIT ?",
        (procedural.USER_SOURCE, ChatTaskStatus.COMPLETED.value, since, limit)).fetchall()
    groups: Dict[str, List] = {}
    for row in rows:
        if row["error_message"]:
            continue
        sig = procedural.task_signature(row["user_input"] or "")
        if sig:
            groups.setdefault(sig, []).append(row)
    made = 0
    for sig, tasks in groups.items():
        if len(tasks) < 3:
            continue
        # 已存在同签名做法的条目（含被拒绝）不再重复产出，避免每轮堆叠候选并尊重拒绝态。
        if conn.execute(
                "SELECT 1 FROM memory_items WHERE kind='procedure' AND subject=? LIMIT 1",
                (sig,)).fetchone():
            continue
        # 代表任务走 find_similar_tasks 同口径取最新，且必须是本组无错误任务，保证步骤来源成功。
        matches = procedural.find_similar_tasks(
            conn, sig, since=since, top_k=max(1, len(tasks)))
        success_ids = {t["task_id"] for t in tasks}
        source_task_id = next(
            (m.task_id for m in matches if m.task_id in success_ids), tasks[0]["task_id"])
        # 路径/凭据先脱敏再入库：系统提炼产物按可信来源(tool_observed)落 active，
        # 既满足全来源安全拦截，又让程序模板可被注入（MEM-01/MEM-06 闭环）。
        steps = [write_gate.redact_dangerous(s)
                 for s in _load_tool_steps(conn, source_task_id)]
        content = _render_procedure_content(len(tasks), sig, steps)
        write_gate.propose_candidate(conn, {
            "scope": "global", "scope_ref": "", "kind": "procedure",
            "subject": sig, "title": "同类任务可复跑步骤", "content": content,
            "source_type": "tool_observed", "source_ref": source_task_id,
            "confidence": 0.5, "importance": 0.5,
            "structured": json.dumps({
                "signature": sig, "success_count": len(tasks),
                "source_task_id": source_task_id, "steps": steps}),
        }, actor="consolidate")
        made += 1
    return made


def _distill(conn) -> Dict[str, int]:
    """提炼：episode 升 fact 候选（agent_inferred）；同类成功任务升 procedure 可信条目
    （tool_observed，经门控按来源权威直接生效并可注入）。两者来源口径不同，见各子函数。"""
    return {
        "fact_candidates": _distill_episodes(conn),
        "procedure_candidates": _distill_procedures(conn),
    }


def _decay_anchor(row) -> Optional[datetime]:
    """取衰减锚点：使用/记录/上次衰减三者最新者，使再次使用后从新锚点衰减。"""
    candidates: List[str] = []
    for key in ("last_used_at", "recorded_at"):
        if row[key]:
            candidates.append(row[key])
    try:
        anchor_data = json.loads(row["structured"] or "{}")
    except (ValueError, TypeError):
        anchor_data = {}
    if isinstance(anchor_data, dict) and anchor_data.get(_DECAY_ANCHOR_KEY):
        candidates.append(str(anchor_data[_DECAY_ANCHOR_KEY]))
    best: Optional[datetime] = None
    for value in candidates:
        try:
            parsed = datetime.fromisoformat(value)
        except (ValueError, TypeError):
            continue
        if best is None or parsed > best:
            best = parsed
    return best


def _decay(conn) -> Dict[str, int]:
    """衰减：按半衰期降低 importance；锚点增量推进，同批连跑两次不再二次复利（幂等）。

    锚点取 last_used_at/recorded_at/structured._decayed_at 最新者；仅对锚点至今整数天>0 的条目
    乘一次因子并把锚点推进到当前时刻，故同日第二次执行因子为 1、importance 不变。
    """
    now = datetime.now()
    half_life = config_keys.consolidate_half_life_days()
    rows = conn.execute(
        "SELECT id, importance, recorded_at, last_used_at, structured FROM memory_items "
        "WHERE status='active' ORDER BY recorded_at").fetchall()
    decayed = 0
    for row in rows:
        anchor = _decay_anchor(row)
        if anchor is None:
            continue
        age_days = (now - anchor).days
        if age_days <= 0:
            continue
        new_importance = float(row["importance"]) * (0.5 ** (age_days / half_life))
        try:
            structured = json.loads(row["structured"] or "{}")
        except (ValueError, TypeError):
            structured = {}
        if not isinstance(structured, dict):
            structured = {}
        structured[_DECAY_ANCHOR_KEY] = now.isoformat()
        conn.execute(
            "UPDATE memory_items SET importance=?, structured=? WHERE id=?",
            (new_importance, json.dumps(structured, ensure_ascii=False), row["id"]))
        decayed += 1
    return {"decayed": decayed}


def _archive(conn) -> Dict[str, int]:
    """归档：低于阈值且长期未用置 archived（不物理删除，走统一写口并落审计）。"""
    threshold = config_keys.consolidate_archive_below()
    ttl_cutoff = (datetime.now() - timedelta(days=config_keys.ttl_days())).isoformat()
    rows = conn.execute(
        "SELECT id FROM memory_items WHERE status='active' AND importance < ? "
        "AND COALESCE(last_used_at, recorded_at) < ?",
        (threshold, ttl_cutoff)).fetchall()
    archived = 0
    for row in rows:
        archived += int(store.archive_item(conn, row["id"], actor="consolidate"))
    return {"archived": archived}


def _enhance(conn) -> Dict[str, int]:
    """可选增强建边：仅实体两跳开关开启时按 scope/scope_ref 共现建邻接边，关闭即零影响。"""
    if not config_keys.enhance_graph_enabled():
        return {"edges": 0}
    from app.services.memory import enhance
    enhance.ensure_graph_table(conn)
    return {"edges": enhance.build_edges(conn)}


def run(conn, *, mode: str = "incremental") -> Dict[str, Any]:
    """巩固作业五步 + 可选增强，每步独立 try/except，单步失败记录原因继续；返回含耗时。"""
    t0 = time.perf_counter()
    result: Dict[str, Any] = {"mode": mode}
    steps = (("dedup", _dedup), ("conflict", _conflict), ("distill", _distill),
             ("decay", _decay), ("archive", _archive), ("enhance", _enhance))
    for name, fn in steps:
        try:
            result[name] = fn(conn)
        except Exception as exc:
            result[name] = {"error": str(exc)}
            logger.warning(f"[memory] consolidate step {name} failed: {exc}")
    result["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return result


# ---- 运行期三触发：任务收尾异步 / 启动延迟 / 定时空闲 ----

async def run_once(mode: str = "scheduled") -> Optional[Dict[str, Any]]:
    """执行一轮巩固；开关关闭或已有在跑则跳过（互斥，避免三触发并发重入）。"""
    global _running
    if not config_keys.consolidate_enabled():
        return None
    if _running:
        return None
    _running = True
    try:
        from app.db import db as db_manager
        result = await db_manager.atxn("chat", lambda conn: run(conn, mode=mode))
        if result:
            logger.info(f"[memory] 巩固完成(mode={mode}, {result.get('elapsed_ms')}ms)")
        return result
    except Exception as exc:  # noqa: BLE001 - 巩固失败只告警, 绝不阻塞主链路
        logger.warning(f"[memory] 巩固作业执行失败(mode={mode}): {exc}")
        return None
    finally:
        _running = False


async def periodic_loop(*, sleep=asyncio.sleep, initial_delay: int = _STARTUP_DELAY_SECONDS,
                        max_rounds: Optional[int] = None, mode: str = "scheduled") -> None:
    """启动后延迟 + 定时空闲循环；每轮仅开关开启时执行，关闭即空跑（零行为变化）。"""
    if initial_delay and initial_delay > 0:
        await sleep(initial_delay)
    rounds = 0
    while True:
        await run_once(mode)
        rounds += 1
        if max_rounds is not None and rounds >= max_rounds:
            return
        await sleep(max(1, config_keys.consolidate_interval_minutes()) * 60)


def schedule_after_task() -> Optional["asyncio.Task"]:
    """任务收尾后异步触发一轮巩固；无运行中循环/开关关闭时直接跳过（不阻塞收尾）。"""
    if not config_keys.consolidate_enabled():
        return None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    task = loop.create_task(run_once("after_task"))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)
    return task
