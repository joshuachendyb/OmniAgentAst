# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 记忆二期 store(upsert_item/get_item/delete_item/touch_usage/
#   compute_content_hash), 对齐记忆存储契约; 冲突续期(ON CONFLICT 同 hash 不重复插入,
#   use_count 累加 + last_used_at 前进); 删除置 rejected 并写审计, 禁止物理删除审计链。
# 2026-11-30 小欧 - 冲突续期改为按来源权威性合并状态(生效不被降级, 用户再次明说可复活历史拒绝态),
#   并补列表读取(list_items/list_candidates)供管理入口复用。
# 2026-11-30 小欧 - 审计补全: 复活(revive)/续期实变(renew)写 memory_audit, 消除 store 侧
#   状态转换无审计的旁路(治理层最小集: 删除+审计双时态)。
# 2026-11-30 小欧 - delete_item 增 action 参数(默认 delete, 模型遗忘传 forget), 审计动作区分调用方。
# 2026-11-30 小欧 - 整改: 删除仅置 rejected+审计, 移除物理删除通道, 保留可恢复审计链。
# 2026-11-30 小欧 - 提炼公用 base_filter(状态+双时态有效+scope/scope_ref/kind, 不含 TTL);
#   检索端叠加长期 TTL, 画像端只取稳定存量不叠 TTL, 消除画像复用检索过滤导致的偏好静默消失。
# 2026-11-30 小欧 - 三期: 提炼统一 supersede 写口(置状态+superseded_by+valid_to+审计), 供巩固去重/
#   冲突消解与修正确认共用, 消除分散的 UPDATE 链。
# 2026-11-30 小欧 - 三期: 新增 archive_item 归档统一写口(active→archived+审计),
#   供巩固归档复用, 消除归档直接 UPDATE 无审计的旁路。
# 2026-11-30 小欧 - 复核修复: 审计写口公开为 audit_status_change 供反馈降级复用;
#   新增 revive_item, 同身份受 UNIQUE 约束无法新建时把终结态墓碑复活为候选, 消除修正静默失败;
#   去掉函数内重复 import json。
# 2026-11-30 opencode - 新增 restore_item(删除恢复: rejected→candidate, 排除安全门控脱敏壳)与
#   list_item_audit(单条目审计链只读), 补齐管理页"可恢复"与"审计可查"两项治理能力。
# 2026-11-30 opencode - 列表治理扩展: list_items 增来源/关键字(q,LIKE转义)/记录时间窗/排序白名单/
#   offset 分页, 新增 count_items 同口径总数与 stats 健康度聚合(过期/临期/低置信), 支撑概览与下钻。
# 2026-11-30 opencode - 修复: 恢复安全壳判定改取最近一次 propose(中间 delete 审计不再绕过),
#   仅当原有效期已过期才重置 valid_to(未过期保留原窗口), 过期计数限定 active 与临期/低置信同口径。
# 2026-12-01 opencode - 10大规范整改: memory_audit 写口统一为 audit_log(原 audit_status_change 通用化),
#   delete_item/feedback 内联 INSERT 全部改调 audit_log(DRY 单写口); delete_item 补 status 守卫防重复删除;
#   _items_filter 临期筛选与 status 互斥(临期语义隐含 active, 忽略冲突 status 防恒空)。
# 2026-12-01 opencode - 语义句柄 id: 新条目 id 由无意义 mem_<hex> 随机串改为 <kind前缀>-<标题slug>,
#   模型可理解/可回传、可语义自纠错, 降低 identifier hallucination; 撞车按 -2/-3 取空闲序号。
#   id 仅对外句柄, 内部身份仍以 (kind, content_hash) 判定, 改 id 不动去重/冲突链; episodic/procedural 派生不落库, 前缀预留。

# 2026-12-01 opencode - 命名统一: 语义句柄对外统一 mem_handle(去 id 后缀, 名副其实);
#   MemoryItem.id→mem_handle, 函数/参数/局部 resolve_mem_handle/_build_mem_handle/KIND_HANDLE_PREFIX;
#   memory_items 主键列 id→mem_handle, memory_audit.item_id→mem_handle, 内部身份仍以 (kind, content_hash) 为准。
# 2026-12-02 opencode - 术语统一: 软删除/软恢复/检测删除→删除/恢复, 仅注释与文档措辞, 读写行为不变。
# 2026-12-02 22:35:13 小欧 - stats 删 expired/expiring_soon 及 expiring_days 参数: 落库 kind 全为 ttl=long
#   不写 valid_to, 二统计恒 0; list 筛选的 expiring_days 作为通用 API 能力保留不改。
# 2026-12-03 小欧 - 人工编辑走 write_gate.revise_item(候选制修正): 正文/类型变更生成修正候选经
#   revises 链替换、撞活条目报冲突而非静默合并; store 不再持独立 edit_content 原地改写路径。
# 2026-12-03 opencode - 管理端彻底删除: 新增 purge_item(物理移除 memory_items+审计链+向量行, FTS 触发器
#   自清, 不可恢复), 与 delete_item 软删(置 rejected 可恢复)语义相反; 供管理页"彻底删除"强操作走独立写口。
# 2026-12-03 opencode - 三堂会审修正: purge_item 文档收敛为"主行+自身审计链+向量行", 不再夸大"全部痕迹"
#   (历史注入日志与他条审计快照的句柄属既有事实, 残留无功能副作用), 行为不变。

"""记忆二期 store：memory_items 增删改查、冲突续期与审计。"""
import difflib
import hashlib
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.services.memory.models import MemoryItem
from app.utils.time_utils import get_local_iso_timestamp as _now_iso

logger = logging.getLogger(__name__)


def normalize_text(content: str) -> str:
    """正文归一化（去全部空白、小写）单一真源；供 hash、去重、grounded 匹配复用，禁止各处重写。"""
    return "".join((content or "").lower().split())


def compute_content_hash(content: str) -> str:
    """正文归一化后取 sha256；同义空白变体归同 hash，供 UNIQUE 去重。"""
    return hashlib.sha256(normalize_text(content).encode("utf-8")).hexdigest()


# 语义句柄：<kind前缀>-<标题slug>[-序号]。落库仅 semantic/preference 两类有持久 mem_handle；
# episodic/procedural 实时派生不落库，前缀预留将来落库直接复用。
KIND_HANDLE_PREFIX: Dict[str, str] = {
    "semantic": "fact",
    "preference": "pref",
    "episodic": "epi",
    "procedural": "proc",
}
_HANDLE_SLUG_CHARS = 16


def _handle_slug(text: str) -> str:
    """提取句柄 slug：仅留中文/字母/数字并转小写（str.isalnum 覆盖汉字），删空白与标点，截断定长。"""
    kept = "".join(ch for ch in (text or "") if ch.isalnum()).lower()
    return kept[:_HANDLE_SLUG_CHARS]


def _build_mem_handle(conn, kind: str, title: str, content: str) -> str:
    """生成语义句柄：<前缀>-<slug>[-序号]。

    slug 优先取 title、再退正文；均无可用字符时退回 hex 尾段防纯编号无意义。
    撞车由 DB 主键唯一性兜底：按 -2/-3 递增取首个空闲 id。
    """
    prefix = KIND_HANDLE_PREFIX.get((kind or "").strip(), "mem")
    slug = _handle_slug(title) or _handle_slug(content) or uuid.uuid4().hex[:8]
    base = f"{prefix}-{slug}"
    candidate, n = base, 2
    while conn.execute("SELECT 1 FROM memory_items WHERE mem_handle=?", (candidate,)).fetchone():
        candidate = f"{base}-{n}"
        n += 1
    return candidate


# 自纠错候选上限：多命中全返回，零命中只给最近似的若干条供模型改用。
_RESOLVE_SUGGEST_LIMIT = 5


def resolve_mem_handle(conn, raw: str) -> Dict[str, Any]:
    """把模型给的 id 或语义描述解析为真实条目 id（get/update/delete 唯一解析入口）。

    精确命中直接返回；否则按归一化(去空白小写)与语义片段(中英文数字子串)匹配 id 与标题：
    唯一命中即自动纠正(exact=False)、多命中返回候选交模型择一、零命中按字符相似度给最近似。
    记忆规模小，整表扫描一次完成，不拼多轮模糊 SQL。
    """
    raw = (raw or "").strip()
    if not raw:
        return {"mem_handle": None, "exact": False, "candidates": []}
    exact = conn.execute("SELECT mem_handle FROM memory_items WHERE mem_handle=?", (raw,)).fetchone()
    if exact:
        return {"mem_handle": exact["mem_handle"], "exact": True, "candidates": []}
    rows = conn.execute("SELECT mem_handle, title FROM memory_items").fetchall()
    norm_raw = normalize_text(raw)
    slug_raw = _handle_slug(raw)
    hits: List[str] = []
    for row in rows:
        rid = row["mem_handle"]
        if norm_raw == normalize_text(rid) or (slug_raw and (
                slug_raw in _handle_slug(rid) or slug_raw in _handle_slug(row["title"] or ""))):
            hits.append(rid)
    hits = list(dict.fromkeys(hits))
    if len(hits) == 1:
        return {"mem_handle": hits[0], "exact": False, "candidates": hits}
    if len(hits) > 1:
        return {"mem_handle": None, "exact": False, "candidates": hits}
    scored = sorted(
        rows,
        key=lambda r: difflib.SequenceMatcher(
            None, norm_raw, normalize_text(f"{r['mem_handle']} {r['title'] or ''}")).ratio(),
        reverse=True)
    return {"mem_handle": None, "exact": False,
            "candidates": [r["mem_handle"] for r in scored[:_RESOLVE_SUGGEST_LIMIT]]}


def row_to_item(row) -> MemoryItem:
    """行→MemoryItem 的唯一公开入口（禁止再造别名/私有重复，遵循 DRY + 禁止 backward）。"""
    return MemoryItem(
        mem_handle=row["mem_handle"], scope=row["scope"], scope_ref=row["scope_ref"], kind=row["kind"],
        subject=row["subject"], title=row["title"], content=row["content"],
        structured=row["structured"], source_type=row["source_type"], source_ref=row["source_ref"],
        confidence=row["confidence"], importance=row["importance"],
        valid_from=row["valid_from"], valid_to=row["valid_to"],
        recorded_at=row["recorded_at"], superseded_by=row["superseded_by"],
        status=row["status"], last_used_at=row["last_used_at"],
        use_count=row["use_count"], content_hash=row["content_hash"],
    )


# 来源权威性阶梯：冲突续期与去冗余都按此口径，避免散落第二套排序。
_SOURCE_AUTHORITY = {
    "user_stated": 4,
    "user_implicit": 3,
    "tool_observed": 2,
    "agent_inferred": 1,
    "doc_imported": 0,
}


def source_authority(source_type: str) -> int:
    """返回来源权威性分值（高者优先）；未知来源按最低处理。"""
    return _SOURCE_AUTHORITY.get((source_type or "").strip(), 0)


def base_filter(scope: Optional[str], scope_ref: Optional[str],
                kind: Optional[str] = None) -> tuple:
    """构造「当前有效且命中范围」的 WHERE 子句与参数（不含时效 TTL）。

    status=active + valid_to 未过期 + valid_from 已生效 + scope/scope_ref/kind。
    检索端在此基座上叠加长期 TTL；画像端只要稳定存量，不叠 TTL，
    避免长期未用的偏好被时效过滤静默丢弃且无回写复活路径。
    """
    now = datetime.now().isoformat()
    clauses = ["status='active'", "(valid_to IS NULL OR valid_to > ?)",
               "(valid_from IS NULL OR valid_from <= ?)"]
    args: List[object] = [now, now]
    if scope:
        clauses.append("scope = ?")
        args.append(scope)
    if scope_ref is not None:
        # 未限定 scope 时保留 global 常驻条目; 已限定 scope 时按引用精确收敛。
        if scope:
            clauses.append("scope_ref = ?")
            args.append(scope_ref)
        else:
            clauses.append("(scope_ref = ? OR (scope='global' AND scope_ref=''))")
            args.append(scope_ref)
    if kind:
        clauses.append("kind = ?")
        args.append(kind)
    return " AND ".join(clauses), args


def audit_log(conn, mem_handle: str, action: str, *, actor: str = "system",
              task_id: Optional[str] = None, before: Any = None,
              after: Any = None) -> None:
    """memory_audit 唯一写入口：状态实变/删除/反馈/遗忘等全部审计动作共用（DRY 单写口）。

    before/after 传可 JSON 序列化对象或 None（None 表示该侧不记录，落 NULL）。
    """
    conn.execute(
        "INSERT INTO memory_audit (mem_handle, action, actor, task_id, before_json, after_json, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (mem_handle, action, actor or "system", task_id,
         json.dumps(before, ensure_ascii=False) if before is not None else None,
         json.dumps(after, ensure_ascii=False) if after is not None else None,
         _now_iso()),
    )


def supersede_item(conn, old_id: str, new_id: str, *, actor: str = "system",
                   task_id: Optional[str] = None) -> bool:
    """统一 supersede 写口：置 status=superseded + superseded_by + valid_to + 审计。

    巩固去重/冲突消解与修正确认共用此唯一写口，禁止另起 UPDATE 链。
    仅当旧条目仍 active/candidate 时生效，避免覆盖已治理(rejected/archived)状态。
    """
    old = conn.execute("SELECT * FROM memory_items WHERE mem_handle=?", (old_id,)).fetchone()
    if not old or old["status"] not in ("active", "candidate"):
        return False
    now = _now_iso()
    conn.execute(
        "UPDATE memory_items SET status='superseded', superseded_by=?, valid_to=? WHERE mem_handle=?",
        (new_id, now, old_id))
    audit_log(
        conn, old_id, "supersede", before=dict(old),
        after={"status": "superseded", "superseded_by": new_id, "valid_to": now},
        actor=actor, task_id=task_id)
    return True


def archive_item(conn, mem_handle: str, *, actor: str = "consolidate",
                 task_id: Optional[str] = None) -> bool:
    """归档写口：active→archived 并写 memory_audit，与 supersede 同属状态实变统一出口。

    归档仅改状态不物理删除，检索基座 status='active' 过滤即生效；失败/非 active 返回 False。
    """
    old = conn.execute("SELECT * FROM memory_items WHERE mem_handle=?", (mem_handle,)).fetchone()
    if not old or old["status"] != "active":
        return False
    conn.execute("UPDATE memory_items SET status='archived' WHERE mem_handle=?", (mem_handle,))
    audit_log(
        conn, mem_handle, "archive", before=dict(old), after={"status": "archived"},
        actor=actor, task_id=task_id)
    return True


def revive_item(conn, mem_handle: str, item: MemoryItem, *, actor: str = "system",
                task_id: Optional[str] = None) -> bool:
    """把同身份的历史终结条目（archived/rejected/superseded）复活为新候选并覆盖为本次内容。

    同身份受 UNIQUE(scope, scope_ref, kind, content_hash) 约束无法并存第二行；修正回一条已被
    终结的正文时必须复用该行，否则 upsert 只会续期墓碑而生成不了候选。仅处理终结态，
    active/candidate 属冲突判定范围，不在此处覆盖。
    """
    old = conn.execute("SELECT * FROM memory_items WHERE mem_handle=?", (mem_handle,)).fetchone()
    if not old or old["status"] in ("active", "candidate"):
        return False
    now = _now_iso()
    conn.execute(
        "UPDATE memory_items SET status=?, confidence=?, source_type=?, source_ref=?,"
        " title=?, content=?, subject=?, structured=?, importance=?, valid_from=?, valid_to=?,"
        " superseded_by=NULL, recorded_at=?, last_used_at=?, use_count=use_count+1 WHERE mem_handle=?",
        (item.status, item.confidence, item.source_type, item.source_ref,
         item.title, item.content, item.subject, item.structured, item.importance,
         item.valid_from, item.valid_to, now, now, mem_handle))
    audit_log(
        conn, mem_handle, "revive", before=dict(old),
        after={"status": item.status, "confidence": item.confidence,
               "source_type": item.source_type, "title": item.title,
               "content": item.content, "subject": item.subject},
        actor=actor, task_id=task_id)
    return True


def _merge_conflict(existing, item: MemoryItem):
    """计算冲突续期后的 (status, confidence, source_type)。

    续期语义：使用统计永远累加；生效记忆不被低权威来源降级；只有权威性不低于现有条目的
    生效来源才能把 rejected/superseded/candidate 复活为 active。避免用户再次明说仍被历史拒绝态锁死。
    """
    cur_status = existing["status"] or "candidate"
    cur_source = existing["source_type"] or ""
    cur_conf = float(existing["confidence"] or 0.0)
    in_source = item.source_type or ""
    in_conf = float(item.confidence or 0.0)
    higher = source_authority(in_source) > source_authority(cur_source)
    if cur_status == "active":
        return "active", max(cur_conf, in_conf), (in_source if higher else cur_source)
    if item.status == "active" and source_authority(in_source) >= source_authority(cur_source):
        return "active", max(cur_conf, in_conf), in_source
    if cur_status == "candidate":
        return "candidate", max(cur_conf, in_conf), (in_source if higher else cur_source)
    return cur_status, max(cur_conf, in_conf), cur_source


def upsert_item(conn, item: MemoryItem) -> str:
    """写入条目；同 (scope, scope_ref, kind, content_hash) 冲突时续期，不重复插入。

    冲突视为"再次触发"：use_count + 1、last_used_at 前进，正文不覆盖（同 hash 即同义）；
    状态与来源按权威性阶梯合并（见 _merge_conflict）。
    """
    if not item.mem_handle:
        item.mem_handle = _build_mem_handle(conn, item.kind, item.title, item.content)
    if not item.content_hash:
        item.content_hash = compute_content_hash(item.content)
    item.scope_ref = item.scope_ref or ""
    now = _now_iso()
    existing = conn.execute(
        "SELECT mem_handle, status, source_type, confidence FROM memory_items"
        " WHERE scope=? AND scope_ref=? AND kind=? AND content_hash=?",
        (item.scope, item.scope_ref, item.kind, item.content_hash),
    ).fetchone()
    if existing:
        status, confidence, source_type = _merge_conflict(existing, item)
        if status == "active" and existing["status"] != "active":
            # 从 rejected/superseded/candidate 复活时补齐正文：拒绝态只存脱敏壳，用户再次明说需恢复原文。
            conn.execute(
                "UPDATE memory_items SET last_used_at=?, use_count = use_count + 1,"
                " status=?, confidence=?, source_type=?, title=?, content=?, subject=?,"
                " structured=?, importance=? WHERE mem_handle=?",
                (item.last_used_at or now, status, confidence, source_type, item.title,
                 item.content, item.subject, item.structured, item.importance, existing["mem_handle"]),
            )
            # 复活是状态实变（含 confidence/source_type/正文恢复），必须留审计行：
            # 否则 store 侧成为 write_gate"状态转换唯一入口均写审计"的旁路（治理层最小集）。
            audit_log(
                conn, existing["mem_handle"], "revive", before=dict(existing),
                after={"status": status, "confidence": confidence, "source_type": source_type,
                       "title": item.title, "content": item.content, "subject": item.subject},
                actor=item.source_type or "system")
        else:
            conn.execute(
                "UPDATE memory_items SET last_used_at=?, use_count = use_count + 1,"
                " status=?, confidence=?, source_type=? WHERE mem_handle=?",
                (item.last_used_at or now, status, confidence, source_type, existing["mem_handle"]),
            )
            # 非复活但状态/来源/置信度有实变（如 candidate 升置信、来源权威性变更）同样留审计。
            if (status, confidence, source_type) != (
                    existing["status"], float(existing["confidence"] or 0.0), existing["source_type"] or ""):
                audit_log(
                    conn, existing["mem_handle"], "renew", before=dict(existing),
                    after={"status": status, "confidence": confidence, "source_type": source_type},
                    actor=item.source_type or "system")
        return existing["mem_handle"]
    conn.execute(
        "INSERT INTO memory_items (mem_handle, scope, scope_ref, kind, subject, title, content, structured,"
        " source_type, source_ref, confidence, importance, valid_from, valid_to, recorded_at,"
        " superseded_by, status, last_used_at, use_count, content_hash)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (item.mem_handle, item.scope, item.scope_ref, item.kind, item.subject, item.title,
         item.content, item.structured, item.source_type, item.source_ref, item.confidence,
         item.importance, item.valid_from, item.valid_to, item.recorded_at or now,
         item.superseded_by, item.status, item.last_used_at or now, item.use_count,
         item.content_hash),
    )
    return item.mem_handle


# 条目列表排序白名单：键→ORDER BY，前端入参只做查表，绝不拼进 SQL。
_ITEM_SORT = {
    "recorded_desc": "recorded_at DESC",
    "recorded_asc": "recorded_at ASC",
    "used_desc": "use_count DESC, last_used_at DESC",
    "confidence_desc": "confidence DESC",
    "importance_desc": "importance DESC",
}


def _items_filter(*, status: Optional[str] = None, kind: Optional[str] = None,
                  scope: Optional[str] = None, source_type: Optional[str] = None,
                  q: Optional[str] = None, recorded_from: Optional[str] = None,
                  recorded_to: Optional[str] = None, confidence_below: Optional[float] = None,
                  expiring_days: Optional[int] = None,
                  max_use_count: Optional[int] = None) -> tuple:
    """构造条目列表/计数的共享 WHERE 子句与参数。

    覆盖状态/类型/范围/来源/关键字/记录时间窗/置信下探/临期窗口/使用次数上限，
    所有筛选都在 SQL 侧完成，保证分页 total 与下钻结果一致。
    """
    # 临期筛选隐含 status='active'；调用方若同时传 status 会与 active 条件互相冲突致恒空，
    # 故以临期语义为优先，忽略传入的 status。
    if expiring_days is not None:
        status = None
    clauses: List[str] = []
    args: List[object] = []
    for column, value in (("status", status), ("kind", kind),
                          ("scope", scope), ("source_type", source_type)):
        if value:
            clauses.append(f"{column} = ?")
            args.append(value)
    text = (q or "").strip()
    if text:
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{escaped}%"
        clauses.append(
            "(title LIKE ? ESCAPE '\\' OR subject LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\')")
        args.extend([like, like, like])
    if recorded_from:
        clauses.append("recorded_at >= ?")
        args.append(recorded_from)
    if recorded_to:
        clauses.append("recorded_at <= ?")
        args.append(recorded_to)
    if confidence_below is not None:
        clauses.append("confidence < ?")
        args.append(float(confidence_below))
    if max_use_count is not None:
        clauses.append("use_count <= ?")
        args.append(int(max_use_count))
    if expiring_days is not None:
        now_iso = _now_iso()
        horizon = (datetime.now() + timedelta(days=max(0, int(expiring_days)))).isoformat()
        clauses.append(
            "status='active' AND valid_to IS NOT NULL AND valid_to > ? AND valid_to <= ?")
        args.extend([now_iso, horizon])
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, args


def list_items(conn, *, status: Optional[str] = None, kind: Optional[str] = None,
               scope: Optional[str] = None, source_type: Optional[str] = None,
               q: Optional[str] = None, recorded_from: Optional[str] = None,
               recorded_to: Optional[str] = None, confidence_below: Optional[float] = None,
               expiring_days: Optional[int] = None, max_use_count: Optional[int] = None,
               sort: str = "recorded_desc", limit: int = 200, offset: int = 0) -> List[MemoryItem]:
    """按筛选条件列条目，排序走白名单，limit/offset 有界，供管理页分页。"""
    where, args = _items_filter(
        status=status, kind=kind, scope=scope, source_type=source_type,
        q=q, recorded_from=recorded_from, recorded_to=recorded_to,
        confidence_below=confidence_below, expiring_days=expiring_days,
        max_use_count=max_use_count)
    capped = max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    order = _ITEM_SORT.get((sort or "").strip(), _ITEM_SORT["recorded_desc"])
    rows = conn.execute(
        f"SELECT * FROM memory_items{where} ORDER BY {order} LIMIT ? OFFSET ?",
        [*args, capped, offset]).fetchall()
    return [row_to_item(r) for r in rows]


def count_items(conn, *, status: Optional[str] = None, kind: Optional[str] = None,
                scope: Optional[str] = None, source_type: Optional[str] = None,
                q: Optional[str] = None, recorded_from: Optional[str] = None,
                recorded_to: Optional[str] = None, confidence_below: Optional[float] = None,
                expiring_days: Optional[int] = None, max_use_count: Optional[int] = None) -> int:
    """与 list_items 同口径的总数，供分页显示真实总量（不受单页上限影响）。"""
    where, args = _items_filter(
        status=status, kind=kind, scope=scope, source_type=source_type,
        q=q, recorded_from=recorded_from, recorded_to=recorded_to,
        confidence_below=confidence_below, expiring_days=expiring_days,
        max_use_count=max_use_count)
    row = conn.execute(f"SELECT COUNT(*) AS c FROM memory_items{where}", args).fetchone()
    return int(row["c"]) if row else 0


def list_candidates(conn, *, limit: int = 200) -> List[MemoryItem]:
    """候选队列（管理页批量确认/拒绝的数据源）。"""
    return list_items(conn, status="candidate", limit=limit)


def stats(conn, *, low_confidence: float = 0.5) -> dict:
    """记忆健康度聚合：各状态/类型/范围计数 + 低置信，供管理页概览与下钻。"""

    def group(column: str) -> dict:
        rows = conn.execute(
            f"SELECT {column} AS k, COUNT(*) AS c FROM memory_items GROUP BY {column}").fetchall()
        return {r["k"]: int(r["c"]) for r in rows}

    def count(where: str, args: list) -> int:
        row = conn.execute(
            f"SELECT COUNT(*) AS c FROM memory_items WHERE {where}", args).fetchone()
        return int(row["c"]) if row else 0

    total_row = conn.execute("SELECT COUNT(*) AS c FROM memory_items").fetchone()
    return {
        "total": int(total_row["c"]) if total_row else 0,
        "by_status": group("status"),
        "by_kind": group("kind"),
        "by_scope": group("scope"),
        "low_confidence": count(
            "status='active' AND confidence < ?", [float(low_confidence)]),
    }


def get_item(conn, mem_handle: str) -> Optional[MemoryItem]:
    """按 id 读取完整条目；不存在返回 None。"""
    if not mem_handle:
        return None
    row = conn.execute("SELECT * FROM memory_items WHERE mem_handle=?", (mem_handle,)).fetchone()
    return row_to_item(row) if row else None


def delete_item(conn, mem_handle: str, *, actor: str,
                task_id: Optional[str] = None, action: str = "delete") -> bool:
    """删除条目；行存在返回 True，不存在返回 False。

    置 status='rejected' 并写 memory_audit，保留行与审计链可恢复（管理页称"丢弃"）。
    彻底删除（物理移除、不可恢复）走 purge_item；本函数保持软删可恢复语义不变。
    action 供审计区分调用方：管理页删除=delete，模型遗忘=forget。
    """
    if not mem_handle:
        return False
    row = conn.execute("SELECT * FROM memory_items WHERE mem_handle=?", (mem_handle,)).fetchone()
    if not row:
        return False
    # 状态守卫：已 rejected 的条目无需重复删除，与 confirm/reject 的候选守卫对称，避免重复审计。
    if row["status"] == "rejected":
        return False
    conn.execute("UPDATE memory_items SET status='rejected' WHERE mem_handle=?", (mem_handle,))
    audit_log(conn, mem_handle, action, actor=actor, task_id=task_id,
              before=dict(row), after={**dict(row), "status": "rejected"})
    return True


def list_item_audit(conn, mem_handle: str, *, limit: int = 50) -> List[dict]:
    """列出单条目审计链（最新在前）；limit 有界，供管理页还原治理过程。"""
    if not mem_handle:
        return []
    capped = max(1, min(int(limit), 200))
    rows = conn.execute(
        "SELECT id, mem_handle, action, actor, task_id, before_json, after_json, created_at"
        " FROM memory_audit WHERE mem_handle=? ORDER BY id DESC LIMIT ?",
        (mem_handle, capped)).fetchall()
    return [dict(r) for r in rows]


def restore_item(conn, mem_handle: str, *, actor: str = "admin",
                 task_id: Optional[str] = None) -> bool:
    """删除恢复：把 rejected 条目回到 candidate 待确认，并写审计；不可恢复返回 False。

    仅回 candidate 不回 active，遵守候选制（恢复仍须人工确认才会生效）。安全门控直接拒绝的
    条目落库即脱敏壳，其最近一次产出(propose)审计即 status=rejected；以该审计判定而非最近一条，
    避免中间的删除/拒绝审计覆盖后把脱敏壳重新放回候选。恢复保留原有效期，仅当有效期已过期时
    重置为长期，交由再次确认后的生命周期接管。
    """
    if not mem_handle:
        return False
    row = conn.execute(
        "SELECT * FROM memory_items WHERE mem_handle=? AND status='rejected'", (mem_handle,)).fetchone()
    if not row:
        return False
    last_propose = conn.execute(
        "SELECT after_json FROM memory_audit WHERE mem_handle=? AND action='propose'"
        " ORDER BY id DESC LIMIT 1",
        (mem_handle,)).fetchone()
    if last_propose:
        try:
            after = json.loads(last_propose["after_json"] or "{}")
        except (ValueError, TypeError):
            after = {}
        if after.get("status") == "rejected":
            return False
    now_iso = _now_iso()
    valid_to = (row["valid_to"] or "").strip()
    reset_valid_to = bool(valid_to) and valid_to <= now_iso
    if reset_valid_to:
        conn.execute(
            "UPDATE memory_items SET status='candidate', superseded_by=NULL, valid_to=NULL"
            " WHERE mem_handle=?", (mem_handle,))
    else:
        conn.execute(
            "UPDATE memory_items SET status='candidate', superseded_by=NULL WHERE mem_handle=?",
            (mem_handle,))
    after = {"status": "candidate"}
    if reset_valid_to:
        after["valid_to"] = None
    audit_log(
        conn, mem_handle, "restore", before=dict(row), after=after,
        actor=actor, task_id=task_id)
    return True


def purge_item(conn: Any, mem_handle: str) -> bool:
    """彻底删除（管理端强操作）：物理移除该条目的主行、自身审计链与向量行，不可恢复。

    2026-12-03 opencode - 区别于 delete_item(置 rejected 软删可恢复): 依次物理删除
    memory_audit 中该 mem_handle 的审计链 / memory_embeddings 向量行(增强关闭态库可能无此表,
    PRAGMA 探测幂等兜底) / memory_items 主行(触发 _ad 自动清 FTS 双索引)。不写审计——彻底删除即不留痕。
    历史注入日志 injected_ids 与他条审计快照中的句柄属既有事实记录, 不在本操作清除范围;
    残留句柄仅作历史追溯, 确认链路 supersede 对已删目标幂等无副作用。
    条目不存在返回 False；actor 不入参，本操作不写 memory_audit，由路由层自行记日志。
    """
    if not mem_handle:
        return False
    exists = conn.execute(
        "SELECT 1 FROM memory_items WHERE mem_handle=?", (mem_handle,)
    ).fetchone()
    if not exists:
        return False
    conn.execute("DELETE FROM memory_audit WHERE mem_handle=?", (mem_handle,))
    if conn.execute("PRAGMA table_info(memory_embeddings)").fetchall():
        conn.execute("DELETE FROM memory_embeddings WHERE mem_handle=?", (mem_handle,))
    conn.execute("DELETE FROM memory_items WHERE mem_handle=?", (mem_handle,))
    return True


def touch_usage(conn, mem_handles: List[str]) -> None:
    """使用命中回写：use_count + 1、last_used_at 前进；只改使用字段不改正文。"""
    if not mem_handles:
        return
    now = _now_iso()
    conn.execute(
        f"UPDATE memory_items SET use_count = use_count + 1, last_used_at = ?"
        f" WHERE mem_handle IN ({','.join('?' for _ in mem_handles)})",
        [now, *mem_handles],
    )
