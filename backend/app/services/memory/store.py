# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 记忆二期 store(upsert_item/get_item/delete_item/touch_usage/
#   compute_content_hash), 对齐 [63] 7.1.6/3.3.4; 冲突续期(ON CONFLICT 同 hash 不重复插入,
#   use_count 累加 + last_used_at 前进); 软删除置 rejected 并写审计, 禁止物理删除审计链。
"""记忆二期 store：memory_items 增删改查、冲突续期与审计。"""
import hashlib
import json
import logging
import uuid
from datetime import datetime
from typing import List, Optional

from app.services.memory.models import MemoryItem

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now().isoformat()


def compute_content_hash(content: str) -> str:
    """正文归一化（去全部空白、小写）后取 sha256；同义空白变体归同 hash，供 UNIQUE 去重。"""
    normalized = "".join((content or "").lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _row_to_item(row) -> MemoryItem:
    return MemoryItem(
        id=row["id"], scope=row["scope"], scope_ref=row["scope_ref"], kind=row["kind"],
        subject=row["subject"], title=row["title"], content=row["content"],
        structured=row["structured"], source_type=row["source_type"], source_ref=row["source_ref"],
        confidence=row["confidence"], importance=row["importance"],
        valid_from=row["valid_from"], valid_to=row["valid_to"],
        recorded_at=row["recorded_at"], superseded_by=row["superseded_by"],
        status=row["status"], last_used_at=row["last_used_at"],
        use_count=row["use_count"], content_hash=row["content_hash"],
    )


def upsert_item(conn, item: MemoryItem) -> str:
    """写入条目；同 (scope, scope_ref, kind, content_hash) 冲突时续期，不重复插入。

    冲突视为"再次触发"：use_count + 1、last_used_at 前进，正文不覆盖（同 hash 即同义）。
    """
    if not item.id:
        item.id = f"mem_{uuid.uuid4().hex[:16]}"
    if not item.content_hash:
        item.content_hash = compute_content_hash(item.content)
    now = _now_iso()
    recorded_at = item.recorded_at or now
    last_used_at = item.last_used_at or now
    conn.execute(
        "INSERT INTO memory_items (id, scope, scope_ref, kind, subject, title, content, structured,"
        " source_type, source_ref, confidence, importance, valid_from, valid_to, recorded_at,"
        " superseded_by, status, last_used_at, use_count, content_hash)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(scope, scope_ref, kind, content_hash) DO UPDATE SET"
        "  last_used_at = excluded.last_used_at,"
        "  use_count = memory_items.use_count + 1",
        (item.id, item.scope, item.scope_ref or "", item.kind, item.subject, item.title,
         item.content, item.structured, item.source_type, item.source_ref, item.confidence,
         item.importance, item.valid_from, item.valid_to, recorded_at, item.superseded_by,
         item.status, last_used_at, item.use_count, item.content_hash),
    )
    # 冲突续期时 SQLite 不返回原行 id，按唯一键反查真实落库 id。
    row = conn.execute(
        "SELECT id FROM memory_items WHERE scope=? AND scope_ref=? AND kind=? AND content_hash=?",
        (item.scope, item.scope_ref or "", item.kind, item.content_hash),
    ).fetchone()
    return row["id"] if row else item.id


def get_item(conn, item_id: str) -> Optional[MemoryItem]:
    """按 id 读取完整条目；不存在返回 None。"""
    if not item_id:
        return None
    row = conn.execute("SELECT * FROM memory_items WHERE id=?", (item_id,)).fetchone()
    return _row_to_item(row) if row else None


def delete_item(conn, item_id: str, *, actor: str, soft: bool = True,
                task_id: Optional[str] = None) -> bool:
    """删除条目（默认软删除）；行存在返回 True，不存在返回 False。

    软删除置 status='rejected' 并写 memory_audit，保留行与审计链可恢复；物理删除仅治理用。
    """
    if not item_id:
        return False
    row = conn.execute("SELECT * FROM memory_items WHERE id=?", (item_id,)).fetchone()
    if not row:
        return False
    now = _now_iso()
    before_json = json.dumps(dict(row), ensure_ascii=False)
    if soft:
        conn.execute("UPDATE memory_items SET status='rejected' WHERE id=?", (item_id,))
        after_json = json.dumps({**dict(row), "status": "rejected"}, ensure_ascii=False)
    else:
        conn.execute("DELETE FROM memory_items WHERE id=?", (item_id,))
        after_json = None
    conn.execute(
        "INSERT INTO memory_audit (item_id, action, actor, task_id, before_json, after_json, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (item_id, "delete", actor or "system", task_id, before_json, after_json, now),
    )
    return True


def touch_usage(conn, item_ids: List[str]) -> None:
    """使用命中回写：use_count + 1、last_used_at 前进；只改使用字段不改正文。"""
    if not item_ids:
        return
    now = _now_iso()
    conn.execute(
        f"UPDATE memory_items SET use_count = use_count + 1, last_used_at = ?"
        f" WHERE id IN ({','.join('?' for _ in item_ids)})",
        [now, *item_ids],
    )
