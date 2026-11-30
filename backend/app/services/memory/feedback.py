# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 反馈回写唯一入口 apply([63] 7.1.6);
#   accepted=True importance+0.05 并累加 use_count; accepted=False importance-0.10,
#   连续被纠正两次以上置 candidate 待复核; 两种都写 memory_audit(action='feedback');
#   同任务 memory_injection_log.accepted 由同一入口回填, 禁止前端直接 UPDATE 表。
# 2026-11-30 小欧 - 新建: 观测落表 log_injection(每次注入写 memory_injection_log 一行,
#   字段与一期注入日志同名同义: injected_ids/chars_by_scope/retrieval_ms/omitted);
#   观测失败捕获降级, 不得影响注入主流程。
# 2026-11-30 小欧 - 审查整改: 纠正降级改按"最近连续 reject"计数, 中间被采纳即中断,
#   不再按历史累计误判; 与设计"连续被纠正两次以上"口径对齐。
# 2026-11-30 小欧 - apply 改为同步 conn 入口(与 store 同一事务边界), 去掉 async 包装层; 清理无用 logger。
# 2026-11-30 小欧 - 观测回填改为所有包含该条目的注入日志(而非仅最新一条), 让每次注入都有采纳结论。
# 2026-11-30 小欧 - 注入日志增 sources(JSON 块级来源), 落表与 InjectionResult.sources 同源。
"""记忆二期观测：注入日志落表与采纳/纠正反馈回写。"""
import json
from datetime import datetime
from typing import List, Optional

from app.services.memory.models import InjectionResult

# 反馈降权阈值：连续被纠正达到此次数即置 candidate 待复核（§7.1.6）。
_REJECT_DOWNGRADE_THRESHOLD = 2


def _now_iso() -> str:
    return datetime.now().isoformat()


def log_injection(conn, *, task_id: str, result: InjectionResult) -> None:
    """每次注入落一行 memory_injection_log；字段与一期注入日志同名同义（不产生两套口径）。

    观测失败不得影响注入主流程——本函数被调用方包在独立 try/except 中。
    """
    conn.execute(
        "INSERT INTO memory_injection_log (task_id, injected_ids, chars_by_scope,"
        " retrieval_ms, omitted_ids, sources, created_at) VALUES (?,?,?,?,?,?,?)",
        (task_id or "", json.dumps(result.injected_ids, ensure_ascii=False),
         json.dumps(result.chars_by_scope, ensure_ascii=False), result.retrieval_ms,
         json.dumps(result.omitted, ensure_ascii=False),
         json.dumps(result.sources, ensure_ascii=False), _now_iso()),
    )


def apply(conn, *, item_ids: List[str], accepted: bool, actor: str = "user",
          task_id: Optional[str] = None) -> int:
    """采纳/纠正回写唯一入口：importance 升降、连续纠正降级并写审计。

    返回受影响条目数；条目不存在不计入。调用方负责事务边界。
    """
    if not item_ids:
        return 0
    now = _now_iso()
    changed = 0
    for item_id in item_ids or []:
        row = conn.execute("SELECT * FROM memory_items WHERE id=?", (item_id,)).fetchone()
        if not row:
            continue
        delta = 0.05 if accepted else -0.10
        importance = min(1.0, max(0.0, row["importance"] + delta))
        if accepted:
            conn.execute(
                "UPDATE memory_items SET importance=?, use_count=use_count+1, last_used_at=?"
                " WHERE id=?", (importance, now, item_id))
        else:
            conn.execute("UPDATE memory_items SET importance=? WHERE id=?", (importance, item_id))
        conn.execute(
            "INSERT INTO memory_audit (item_id, action, actor, task_id, before_json, after_json, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (item_id, "feedback", actor or "user", task_id,
             json.dumps(dict(row), ensure_ascii=False),
             json.dumps({"importance": importance, "accepted": accepted}, ensure_ascii=False),
             now),
        )
        changed += 1
    if not accepted:
        # 连续被纠正达到阈值才置 candidate 待复核（§7.1.6）：只数最近连续 reject，
        # 中间一旦被采纳即中断连续，避免按历史累计误降权。
        for item_id in item_ids or []:
            recent = conn.execute(
                "SELECT json_extract(after_json, '$.accepted') AS acc FROM memory_audit"
                " WHERE action='feedback' AND item_id=? ORDER BY id DESC LIMIT ?",
                (item_id, _REJECT_DOWNGRADE_THRESHOLD)).fetchall()
            if len(recent) >= _REJECT_DOWNGRADE_THRESHOLD and all(
                    r["acc"] == 0 for r in recent):
                conn.execute(
                    "UPDATE memory_items SET status='candidate'"
                    " WHERE id=? AND status='active'", (item_id,))
    # 观测日志 accepted 由同一入口回填：所有包含该条目的注入日志都写结论，禁止前端直接 UPDATE。
    if task_id:
        for item_id in item_ids or []:
            conn.execute(
                "UPDATE memory_injection_log SET accepted=? WHERE task_id=?"
                " AND EXISTS (SELECT 1 FROM json_each(injected_ids) WHERE value=?)",
                (1 if accepted else 0, task_id, item_id))
    return changed
