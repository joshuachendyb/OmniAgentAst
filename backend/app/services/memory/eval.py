# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 三期评测口径, 四项指标从 chat_tasks/token_usage/memory_injection_log 直接算;
#   权重走配置不写死, 汇总结果可对比不同 memory.score.* 下的 precision@5。
# 2026-11-30 小欧 - 三期: 二次成本先按 task_id 聚合 SUM(total_tokens) 再比首末,
#   不再把一任务多次 LLM 调用当多次同类任务; precision@k 改按注入条目(k 条口径)统计采纳比例;
#   新增 calibrate 复用 retrieve.search(weights=) 对回放用例集挑最优权重; 新增 replay_cases
#   从真实已完成任务+被采纳注入派生 20~30 回放用例, 免人工造数。
# 2026-11-30 小欧 - 复核清理注释中的非技术标记。
"""记忆三期评测：四项量化指标（从现有表直接算，不靠人工估算）+ 权重校准。"""
import json
from typing import Any, Dict, List, Optional

from app.constants import ChatTaskStatus
from app.services.memory import config_keys, procedural


def repeat_error_rate(conn, *, since: str = "", limit: int = 50) -> Dict[str, Any]:
    """重复犯错率：同类任务重复出现同一 error_type 的比例。"""
    clauses: List[str] = []
    args: List[Any] = []
    if since:
        clauses.append("created_at >= ?")
        args.append(since)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT user_input, error_type FROM chat_tasks{where} "
        "ORDER BY created_at DESC LIMIT ?", (*args, limit)).fetchall()
    groups: Dict[tuple, int] = {}
    for row in rows:
        if not row["error_type"]:
            continue
        sig = procedural.task_signature(row["user_input"] or "")
        if sig:
            key = (sig, row["error_type"])
            groups[key] = groups.get(key, 0) + 1
    repeated = sum(n - 1 for n in groups.values() if n > 1)
    total = len(rows)
    return {"repeated": repeated, "total": total,
            "rate": (repeated / total) if total else 0.0}


def resume_success_rate(conn, *, since: str = "") -> Dict[str, Any]:
    """跨会话续做成功率：断点续做任务最终 completed 的比例。"""
    clauses = ["context_link_mode IS NOT NULL", "context_link_mode <> ''"]
    args: List[Any] = []
    if since:
        clauses.append("created_at >= ?")
        args.append(since)
    rows = conn.execute(
        f"SELECT status FROM chat_tasks WHERE {' AND '.join(clauses)}", args).fetchall()
    done = sum(1 for r in rows if r["status"] == ChatTaskStatus.COMPLETED.value)
    total = len(rows)
    return {"completed": done, "total": total,
            "rate": (done / total) if total else 0.0}


def second_run_cost_ratio(conn, *, limit: int = 50) -> Dict[str, Any]:
    """同类任务二次成本：先按 task_id 聚合 token（一任务多次 LLM 调用合并），再比首末。"""
    rows = conn.execute(
        "SELECT t.task_id, t.user_input, t.created_at, SUM(u.total_tokens) AS tokens "
        "FROM chat_tasks t JOIN token_usage u ON u.task_id = t.task_id "
        "WHERE t.creation_source='user' AND t.status=? "
        "GROUP BY t.task_id, t.user_input, t.created_at "
        "ORDER BY t.created_at LIMIT ?",
        (ChatTaskStatus.COMPLETED.value, limit)).fetchall()
    first: Dict[str, float] = {}
    ratios: List[float] = []
    for row in rows:
        sig = procedural.task_signature(row["user_input"] or "")
        if not sig:
            continue
        tokens = float(row["tokens"] or 0)
        if sig not in first:
            first[sig] = tokens
        elif first[sig] > 0:
            ratios.append(tokens / first[sig])
    return {"samples": len(ratios),
            "ratio": (sum(ratios) / len(ratios)) if ratios else 0.0}


def precision_at_k(conn, *, k: int = 5) -> Dict[str, Any]:
    """检索 precision@k：注入条目（每条日志前 k 条口径）中被采纳的比例。

    采纳结论由 feedback.apply 回填到 memory_injection_log.accepted（整次注入结论），
    此处按该日志实际注入条目数（截断到 k）计入分子/分母，而非按日志行均值。
    """
    rows = conn.execute(
        "SELECT injected_ids, accepted FROM memory_injection_log "
        "WHERE accepted IS NOT NULL ORDER BY created_at DESC").fetchall()
    accepted_entries = 0
    total_entries = 0
    for row in rows:
        try:
            ids = json.loads(row["injected_ids"] or "[]")
        except (TypeError, ValueError):
            ids = []
        if not isinstance(ids, list) or not ids:
            continue
        counted = len(ids[:max(1, int(k))])
        total_entries += counted
        if row["accepted"] == 1:
            accepted_entries += counted
    return {"accepted": accepted_entries, "total": total_entries,
            "precision": (accepted_entries / total_entries) if total_entries else 0.0}


def replay_cases(conn, *, limit: int = 30) -> List[Dict[str, Any]]:
    """从真实库派生回放用例：已完成用户任务 + 其注入条目被采纳的记录，作为 {query, expected}。

    无需人工造数：expected 取该任务最近一次被采纳注入的条目 id，query 取任务原始 user_input。
    """
    rows = conn.execute(
        "SELECT t.task_id, t.user_input, l.injected_ids "
        "FROM chat_tasks t JOIN memory_injection_log l ON l.task_id = t.task_id "
        "WHERE t.status=? AND t.creation_source='user' AND l.accepted=1 "
        "AND l.id = (SELECT MAX(l2.id) FROM memory_injection_log l2 "
        "            WHERE l2.task_id = t.task_id AND l2.accepted=1) "
        "ORDER BY t.created_at DESC LIMIT ?",
        (ChatTaskStatus.COMPLETED.value, max(1, int(limit)))).fetchall()
    cases: List[Dict[str, Any]] = []
    for row in rows:
        query = row["user_input"] or ""
        try:
            expected = json.loads(row["injected_ids"] or "[]")
        except (TypeError, ValueError):
            expected = []
        if query and isinstance(expected, list) and expected:
            cases.append({"query": query, "expected": expected})
    return cases


def calibrate(conn, cases: List[Dict[str, Any]],
              candidates: Optional[List[Dict[str, float]]] = None,
              *, k: int = 5) -> Dict[str, Any]:
    """按回放用例集校准检索权重：同一检索管道跑各组候选，取平均 precision@k 最优者。

    cases 每项 {query, scope?, scope_ref?, expected:[item_id...]}；expected 为人工判定应命中的条目。
    真实资产不入库，由外部回放脚本读取后传入。
    """
    from app.services.memory import retrieve
    weight_sets = candidates or [config_keys.score_weights()]
    report: List[Dict[str, Any]] = []
    best: Optional[Dict[str, Any]] = None
    for weights in weight_sets:
        hits = 0
        expected_total = 0
        for case in cases or []:
            query = str(case.get("query") or "")
            expected = set(case.get("expected") or [])
            if not query or not expected:
                continue
            found = retrieve.search(
                conn, query, scope=case.get("scope"), scope_ref=case.get("scope_ref"),
                top_k=k, weights=weights)
            found_ids = [item.id for item in found][:k]
            hits += len(set(found_ids) & expected)
            expected_total += len(expected)
        precision = (hits / expected_total) if expected_total else 0.0
        entry = {"weights": weights, "precision": precision, "expected_total": expected_total}
        report.append(entry)
        if best is None or precision > best["precision"]:
            best = entry
    return {"best": best, "report": report}


def evaluate(conn) -> Dict[str, Any]:
    """四项指标汇总（一次调用，供回放脚本与权重校准共用）。"""
    return {
        "repeat_error": repeat_error_rate(conn),
        "resume_success": resume_success_rate(conn),
        "second_run_cost": second_run_cost_ratio(conn),
        "precision_at_5": precision_at_k(conn, k=5),
        "score_weights": config_keys.score_weights(),
    }
