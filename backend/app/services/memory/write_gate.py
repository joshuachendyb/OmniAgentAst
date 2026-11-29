# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 写入门控 classify/apply_gate([63] 3.3.2/7.1.6);
#   按 source_type 分派 status/confidence: user_stated=active/1.0, agent_inferred=candidate/0.5,
#   tool_observed=active/0.8(短 TTL), doc_imported=candidate/0.4 禁自动提升;
#   涉路径/凭据/破坏性操作一律 rejected(安全收紧); 外部内容永不自动变高置信。
# 2026-11-30 小欧 - 候选确认闭环: propose_candidate(过门控落库)/confirm_items(显式提升 active/1.0)/
#   reject_items(批量拒绝)/expire_stale_candidates(30 天超时降级), 状态转换唯一入口, 均写审计。
# 2026-11-30 小欧 - 审查整改: 危险内容拒绝仅作用于 doc_imported(与设计 §3.3.2 一致);
#   user_stated/tool_observed 属可信来源不做该过滤; 工具侧已禁止模型自证这两类来源。
"""记忆二期写入门控：来源分级与候选制判定（唯一分派口径）。"""
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from app.services.memory import config_keys

logger = logging.getLogger(__name__)

# 危险主题词表（路径、凭据、破坏性操作）——命中一律拒绝，不进入记忆。
_PATH_HINT = re.compile(r"(?:[a-z]:[\\/]|\\\\|/)\S+", re.IGNORECASE)
_CREDENTIAL_HINTS = ("密码", "凭据", "口令", "secret", "password", "token", "apikey", "api_key", "私钥")
_DESTRUCTIVE_HINTS = ("rm -rf", "删除", "格式化", "清空", "destroy", "drop table", "wipe", "format ")


def _looks_dangerous(candidate: Dict[str, Any]) -> bool:
    text = " ".join(str(candidate.get(k) or "") for k in ("subject", "title", "content")).lower()
    if _PATH_HINT.search(text):
        return True
    if any(h in text for h in _CREDENTIAL_HINTS):
        return True
    return any(h in text for h in _DESTRUCTIVE_HINTS)


def classify(candidate: Dict[str, Any]) -> Tuple[str, float]:
    """按来源分派（status, confidence）；纯函数，不读库。

    - user_stated    → active / 1.0（用户明说或显式记住）
    - agent_inferred → candidate / 0.5（模型推断，不得直接 active）
    - tool_observed  → active / 0.8（工具观测，短 TTL，由 apply_gate 附加）
    - doc_imported   → candidate / 0.4（外部内容，禁止自动提升；涉路径/凭据/破坏一律 rejected）
    """
    source_type = str(candidate.get("source_type") or "").strip()
    if source_type == "doc_imported" and _looks_dangerous(candidate):
        return "rejected", 0.0
    if source_type == "user_stated":
        return "active", 1.0
    if source_type == "tool_observed":
        return "active", 0.8
    if source_type == "doc_imported":
        return "candidate", 0.4
    # 未知来源按最严口径降级为候选低置信，绝不直通 active（fail-closed）。
    if source_type != "agent_inferred":
        logger.warning(f"[memory] 未知 source_type={source_type!r}, 按最低候选置信降级")
    return "candidate", 0.5


def apply_gate(candidate: Dict[str, Any]) -> Dict[str, Any]:
    """在候选 dict 上落门控结果：status/confidence；工具观测附加短 TTL valid_to。"""
    status, confidence = classify(candidate)
    gated = dict(candidate)
    gated["status"] = status
    gated["confidence"] = confidence
    if gated.get("source_type") == "tool_observed" and status == "active":
        gated["valid_to"] = (datetime.now() + timedelta(days=config_keys.tool_observed_ttl_days())).isoformat()
    return gated


# ---- 候选确认闭环：状态转换唯一入口（对话内确认与管理页批量共用）----

_CANDIDATE_STALE_DAYS = 30


def propose_candidate(conn, candidate: Dict[str, Any], *, actor: str,
                      task_id: Optional[str] = None) -> str:
    """任务收尾产出候选：过门控后落库，写 memory_audit(action='propose')。

    唯一候选写入路径——任何来源的候选都必须经此，禁止旁路直写 active 绕过门控。
    """
    from app.services.memory import store
    from app.services.memory.models import MemoryItem

    gated = apply_gate(candidate)
    item = MemoryItem(**{k: v for k, v in gated.items() if k in MemoryItem.__dataclass_fields__})
    item_id = store.upsert_item(conn, item)
    _audit(conn, item_id, "propose", actor, task_id, after=gated)
    return item_id


def confirm_items(conn, item_ids: List[str], *, actor: str,
                  task_id: Optional[str] = None) -> int:
    """显式确认（用户「记住」/管理页通过）：候选提升为 active/1.0，写审计。

    唯一提升路径——候选制下不经确认永不出现 active 的推断条目。
    """
    changed = 0
    for item_id in item_ids or []:
        row = conn.execute(
            "SELECT * FROM memory_items WHERE id=? AND status='candidate'", (item_id,)).fetchone()
        if not row:
            continue
        conn.execute(
            "UPDATE memory_items SET status='active', confidence=1.0 WHERE id=?", (item_id,))
        _audit(conn, item_id, "confirm", actor, task_id,
               before=dict(row), after={"status": "active", "confidence": 1.0})
        changed += 1
    if changed:
        logger.info(f"[memory] 候选确认提升 {changed} 条(actor={actor})")
    return changed


def reject_items(conn, item_ids: List[str], *, actor: str,
                 task_id: Optional[str] = None) -> int:
    """批量拒绝（管理页/超时降级共用）：置 rejected，写审计。"""
    changed = 0
    for item_id in item_ids or []:
        row = conn.execute("SELECT * FROM memory_items WHERE id=?", (item_id,)).fetchone()
        if not row:
            continue
        conn.execute("UPDATE memory_items SET status='rejected' WHERE id=?", (item_id,))
        _audit(conn, item_id, "reject", actor, task_id,
               before=dict(row), after={"status": "rejected"})
        changed += 1
    return changed


def expire_stale_candidates(conn, *, now: Optional[str] = None) -> int:
    """超时自动降级：候选超 30 天未确认且未再触发（last_used_at 亦陈旧）→ rejected。

    不无限堆积；走与手动拒绝同一 reject_items 入口，不产生第二套状态机。
    """
    now = now or _now_iso()
    threshold = (datetime.fromisoformat(now) - timedelta(days=_CANDIDATE_STALE_DAYS)).isoformat()
    rows = conn.execute(
        "SELECT id FROM memory_items WHERE status='candidate' AND recorded_at < ?"
        " AND (last_used_at IS NULL OR last_used_at < ?)",
        (threshold, threshold)).fetchall()
    return reject_items(conn, [r["id"] for r in rows], actor="system") if rows else 0


def _now_iso() -> str:
    return datetime.now().isoformat()


def _audit(conn, item_id: str, action: str, actor: str,
           task_id: Optional[str], before: Any = None, after: Any = None) -> None:
    conn.execute(
        "INSERT INTO memory_audit (item_id, action, actor, task_id, before_json, after_json, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (item_id, action, actor or "system", task_id,
         json.dumps(before, ensure_ascii=False) if before is not None else None,
         json.dumps(after, ensure_ascii=False) if after is not None else None,
         _now_iso()),
    )
