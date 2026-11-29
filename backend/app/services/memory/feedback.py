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
"""记忆二期观测：注入日志落表与采纳/纠正反馈回写。"""
import json
import logging
from datetime import datetime
from typing import List, Optional

from app.services.memory.models import InjectionResult

logger = logging.getLogger(__name__)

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
        " retrieval_ms, omitted_ids, created_at) VALUES (?,?,?,?,?,?)",
        (task_id or "", json.dumps(result.injected_ids, ensure_ascii=False),
         json.dumps(result.chars_by_scope, ensure_ascii=False), result.retrieval_ms,
         json.dumps(result.omitted, ensure_ascii=False), _now_iso()),
    )


def _apply_conn(conn, item_ids: List[str], accepted: bool, actor: str,
                task_id: Optional[str]) -> int:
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
    # 观测日志 accepted 由同一入口回填（该任务最近一条日志），禁止前端直接 UPDATE。
    if task_id:
        accepted_rows = conn.execute(
            "SELECT id FROM memory_injection_log WHERE task_id=? ORDER BY id DESC LIMIT 1",
            (task_id,)).fetchone()
        if accepted_rows:
            conn.execute("UPDATE memory_injection_log SET accepted=? WHERE id=?",
                         (1 if accepted else 0, accepted_rows["id"]))
    return changed


async def apply(*, item_ids: List[str], accepted: bool, actor: str = "user",
                task_id: Optional[str] = None) -> int:
    """采纳/纠正回写唯一入口（async）：经 db.atxn 子线程落库。

    返回受影响条目数；条目不存在不计入。观测回填失败不影响主流程。
    """
    if not item_ids:
        return 0
    try:
        from app.db.database import db
        return await db.atxn("chat", _apply_conn, item_ids, accepted, actor, task_id)
    except Exception as e:  # noqa: BLE001 - 反馈失败降级为 0, 不让任务失败
        logger.warning(f"[memory] 反馈回写失败, 降级: {type(e).__name__}: {e!r}")
        return 0
