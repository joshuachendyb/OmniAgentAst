# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 三期评测口径, 四项指标从 chat_tasks/token_usage/memory_injection_log 直接算;
#   权重走配置不写死, 汇总结果可对比不同 memory.score.* 下的 precision@5。
# 2026-11-30 小欧 - 三期: 二次成本先按 task_id 聚合 SUM(total_tokens) 再比首末,
#   不再把一任务多次 LLM 调用当多次同类任务; precision@k 改按注入条目(k 条口径)统计采纳比例;
#   新增 calibrate 复用 retrieve.search(weights=) 对回放用例集挑最优权重; 新增 replay_cases
#   从真实已完成任务+被采纳注入派生 20~30 回放用例, 免人工造数。
# 2026-11-30 小欧 - 复核清理注释中的非技术标记。
# 2026-12-01 opencode - precision@k 改条目级, 采纳结论取 memory_audit(action='feedback')
#   逐条决策而非整次注入结论, 消除"采纳1条放大k条"; 回放用例同样按条目级采纳派生, 只统计 memory id。
# 2026-12-01 opencode - 真实场景复核: 管理页反馈可能不带 task_id, precision/replay 对缺失 task_id
#   回退到条目全局最新决策, 避免真实反馈被静默漏统(precision 恒 0)。
# 2026-12-01 opencode - 修复 replay 回退空实现: 全局(NULL task)采纳并入逐任务接受集, 经注入集求交后生效。
"""记忆三期评测：四项量化指标（从现有表直接算，不靠人工估算）+ 权重校准。"""
from typing import Any, Dict, List, Optional

from app.constants import ChatTaskStatus
from app.services.memory import config_keys, procedural
from app.utils.json_utils import parse_json


def _parse_id_list(raw: Any) -> List[str]:
    """解析 injected_ids JSON 列为 id 列表；非 list/异常一律空（单一口径，消除重复 try/except）。

    复用 `app.utils.json_utils.parse_json` 唯一 JSON 解析入口（禁止重造轮子）；
    `or "[]"` 规避其对 None/空串返回 None，`isinstance` 兜底非 list。
    """
    ids = parse_json(raw or "[]")
    return [str(x) for x in ids] if isinstance(ids, list) else []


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
    """条目级 precision@k：注入条目（每条日志前 k 条口径）中被采纳条目的比例。

    采纳结论取 memory_audit(action='feedback') 的逐条决策（同一 (task_id,mem_handle) 取最新一次），
    不再用 memory_injection_log.accepted 的整次注入结论——采纳 1 条只让分子 +1，不会放大 k 倍。
    仅统计至少含 1 条反馈决策的注入日志；injected_ids 已是记忆条目 id，不再混入任务 id。
    """
    decisions: Dict[tuple, int] = {}
    per_item: Dict[str, int] = {}
    for row in conn.execute(
        "SELECT mem_handle, task_id, json_extract(after_json, '$.accepted') AS acc"
        " FROM memory_audit WHERE action='feedback' ORDER BY id").fetchall():
        value = 1 if row["acc"] == 1 else 0
        decisions[(row["task_id"] or "", row["mem_handle"])] = value
        per_item[row["mem_handle"]] = value
    if not decisions:
        return {"accepted": 0, "total": 0, "precision": 0.0}

    def _verdict(task_id: str, mem_handle: str) -> Optional[int]:
        key = (task_id, mem_handle)
        if key in decisions:
            return decisions[key]
        # 管理页反馈可能不带 task_id，回退到该条目的全局最新决策。
        return per_item.get(mem_handle)

    rows = conn.execute(
        "SELECT task_id, injected_ids FROM memory_injection_log "
        "ORDER BY created_at DESC").fetchall()
    accepted_entries = 0
    total_entries = 0
    limit = max(1, int(k))
    for row in rows:
        ids = _parse_id_list(row["injected_ids"])
        if not ids:
            continue
        tid = row["task_id"] or ""
        paced = [(mem_handle, _verdict(tid, mem_handle)) for mem_handle in ids[:limit]]
        if all(v is None for _, v in paced):
            continue  # 无任何条目级反馈的注入不计入评测
        total_entries += len(paced)
        accepted_entries += sum(1 for _, v in paced if v == 1)
    return {"accepted": accepted_entries, "total": total_entries,
            "precision": (accepted_entries / total_entries) if total_entries else 0.0}


def replay_cases(conn, *, limit: int = 30) -> List[Dict[str, Any]]:
    """从真实库派生回放用例：已完成用户任务 + 其被采纳的注入条目，作为 {query, expected}。

    无需人工造数：expected 取该任务 memory_audit(action='feedback') 中逐条采纳、且确实出现在
    注入日志 injected_ids 的记忆条目 id（条目级，避免整次注入结论把未采纳条目也算进来）。
    """
    rows = conn.execute(
        "SELECT task_id, user_input FROM chat_tasks "
        "WHERE status=? AND creation_source='user' ORDER BY created_at DESC LIMIT ?",
        (ChatTaskStatus.COMPLETED.value, max(1, int(limit)))).fetchall()
    if not rows:
        return []
    task_ids = [r["task_id"] for r in rows]
    ph = ",".join("?" for _ in task_ids)
    # 批量取数替代逐任务往返（N+1）：一次取全部采纳决策、一次取全部注入日志，内存建索引。
    accepted_by_task: Dict[str, set] = {}
    for r in conn.execute(
            "SELECT task_id, mem_handle FROM memory_audit WHERE action='feedback'"
            f" AND (task_id IN ({ph}) OR task_id IS NULL)"
            " AND json_extract(after_json, '$.accepted')=1", task_ids).fetchall():
        accepted_by_task.setdefault(r["task_id"] or "", set()).add(r["mem_handle"])
    injected_by_task: Dict[str, set] = {}
    for r in conn.execute(
            f"SELECT task_id, injected_ids FROM memory_injection_log WHERE task_id IN ({ph})",
            task_ids).fetchall():
        injected_by_task.setdefault(r["task_id"] or "", set()).update(
            _parse_id_list(r["injected_ids"]))
    cases: List[Dict[str, Any]] = []
    for row in rows:
        query = row["user_input"] or ""
        tid = row["task_id"] or ""
        # 缺失 task_id 的全局采纳并入本任务候选；第 175 行再与注入集求交, 仅保留确被本任务注入的条目。
        accepted = accepted_by_task.get(tid, set()) | accepted_by_task.get("", set())
        injected = injected_by_task.get(tid, set())
        # 确定性：set 推导的列表顺序不稳定，排序后回放基线可复现。
        expected = sorted(mem_handle for mem_handle in accepted if mem_handle in injected)
        if query and expected:
            cases.append({"query": query, "expected": expected})
    return cases


def calibrate(conn, cases: List[Dict[str, Any]],
              candidates: Optional[List[Dict[str, float]]] = None,
              *, k: int = 5) -> Dict[str, Any]:
    """按回放用例集校准检索权重：同一检索管道跑各组候选，取平均 precision@k 最优者。

    cases 每项 {query, scope?, scope_ref?, expected:[mem_handle...]}；expected 为人工判定应命中的条目。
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
            found_ids = [item.mem_handle for item in found][:k]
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
