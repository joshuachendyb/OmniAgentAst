# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 记忆三期可选增强(向量列/实体两跳邻接表), 默认关闭零影响;
#   按需建表, 本地模型缺失时向量项降级为空, 两跳只走 SQLite 邻接表无图库依赖。
# 2026-11-30 小欧 - 三期: 向量召回补真实实现(本地字符 n-gram 哈希向量+余弦,
#   无需外部模型即可用, 仅开关开启时惰性建表/补索引, 关闭零影响); 新增 build_edges 按
#   scope/scope_ref 共现与 structured.entities 建邻接边, 供 consolidate 与 retrieve 两跳接入。
# 2026-11-30 小欧 - 三期复查修复: vector_candidates 接受调用方检索基座 where/args, 向量候选
#   与词法同口径过滤(状态+双时态+scope/kind+TTL), 杜绝跨范围泄漏与超期复活; memory_embeddings
#   增 text_hash 指纹, index_items 按正文指纹检测陈旧并重建, 内容更新后旧向量不再残留。
# 2026-11-30 小欧 - 复核清理注释中的非技术标记。
"""记忆三期可选增强：向量列与实体两跳邻接表（默认关闭，关闭时零影响）。"""
import array
import hashlib
import json
import logging
import math
from typing import Dict, List, Optional

from app.services.memory import config_keys
from app.utils.time_utils import get_local_iso_timestamp as _now_iso

logger = logging.getLogger(__name__)

# 本地轻量向量：固定维度字符 n-gram 哈希 + L2 归一，余弦召回；不依赖外部模型/网络。
_VECTOR_DIM = 256
_VECTOR_MODEL = "hash-ngram-v1"
_VECTOR_CANDIDATE_CAP = 500
_VECTOR_MIN_SCORE = 0.05
# 单轮惰性补索引条数上限，防首次检索一次性扫过大。
_INDEX_BATCH = 200
# 邻接表共现建边上限（单轮），防宽泛主题把边数放大。
_EDGE_PAIR_CAP = 2000


def ensure_vector_table(conn) -> None:
    """按需建向量表（仅开关开启时调用；关闭时库内无此表）。"""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS memory_embeddings ("
        "mem_handle TEXT PRIMARY KEY, model TEXT NOT NULL, "
        "embedding BLOB NOT NULL, text_hash TEXT, created_at TEXT NOT NULL)")
    # 增量迁移：旧库无 text_hash 列时补列，既有行 text_hash 为 NULL 视为陈旧，下一轮索引自愈重建。
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(memory_embeddings)").fetchall()}
    # 列名统一：旧库 item_id 列改名为 mem_handle，与记忆句柄口径一致。
    if "item_id" in cols and "mem_handle" not in cols:
        conn.execute("ALTER TABLE memory_embeddings RENAME COLUMN item_id TO mem_handle")
        cols.discard("item_id")
        cols.add("mem_handle")
    if "text_hash" not in cols:
        conn.execute("ALTER TABLE memory_embeddings ADD COLUMN text_hash TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_mem_emb_model ON memory_embeddings(model)")


def ensure_graph_table(conn) -> None:
    """按需建邻接表（仅开关开启时调用；关闭时库内无此表）。"""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS memory_edges ("
        "src TEXT NOT NULL, dst TEXT NOT NULL, relation TEXT NOT NULL, "
        "PRIMARY KEY (src, dst, relation))")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_mem_edges_dst ON memory_edges(dst)")


def _tokenize(text: str) -> List[str]:
    """切词：ASCII 词整体 + 中文单字 + 中文相邻二元组（无外部分词依赖）。"""
    raw = (text or "").lower()
    tokens: List[str] = []
    buf: List[str] = []
    for ch in raw:
        if ch.isascii() and (ch.isalnum() or ch == "_"):
            buf.append(ch)
            continue
        if buf:
            tokens.append("".join(buf))
            buf = []
        if "\u4e00" <= ch <= "\u9fff":
            tokens.append(ch)
    if buf:
        tokens.append("".join(buf))
    cjk = [c for c in raw if "\u4e00" <= c <= "\u9fff"]
    tokens.extend(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
    return tokens


def embed_text(text: str) -> array.array:
    """把文本编码为定长归一向量（特征哈希），确定性、可复现、无需模型文件。"""
    vec = [0.0] * _VECTOR_DIM
    for tok in _tokenize(text):
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "big")
        idx = h % _VECTOR_DIM
        vec[idx] += 1.0 if (h >> 8) & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return array.array("f", vec)


def _unpack(blob) -> array.array:
    vec = array.array("f")
    vec.frombytes(blob)
    return vec


def _cosine(a: array.array, b: array.array) -> float:
    if len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


def _text_sig(text: str) -> str:
    """正文指纹：变更即重建向量，保证向量与正文同步。"""
    return hashlib.blake2b(text.encode("utf-8"), digest_size=16).hexdigest()


def index_items(conn, *, limit: int = _INDEX_BATCH) -> int:
    """为缺失向量或正文已变更的 active 条目重建向量（有界重建批，返回本轮重建条数）。

    以正文指纹判定陈旧：内容更新过（含旁路 UPDATE）指纹不符即重建，旧向量不再残留；
    扫描全量 active 元数据用于检测，重建写操作按 limit 封顶，跨轮渐进收敛且不退化。
    """
    rows = conn.execute(
        "SELECT m.mem_handle AS mem_handle, m.title, m.subject, m.content, e.text_hash AS old_hash "
        "FROM memory_items m LEFT JOIN memory_embeddings e "
        "ON e.mem_handle = m.mem_handle AND e.model=? WHERE m.status='active'",
        (_VECTOR_MODEL,)).fetchall()
    cap = max(1, int(limit))
    indexed = 0
    for row in rows:
        if indexed >= cap:
            break
        text = f"{row['title'] or ''} {row['subject'] or ''} {row['content'] or ''}"
        sig = _text_sig(text)
        if row["old_hash"] == sig:
            continue
        conn.execute(
            "INSERT OR REPLACE INTO memory_embeddings"
            " (mem_handle, model, embedding, text_hash, created_at) VALUES (?,?,?,?,?)",
            (row["mem_handle"], _VECTOR_MODEL, embed_text(text).tobytes(), sig, _now_iso()))
        indexed += 1
    return indexed


def vector_candidates(conn, query: str, limit: int, *,
                      where: str = "", args: Optional[List] = None) -> Dict[str, float]:
    """向量召回：惰性补索引后按余弦取候选；开关关闭或异常时返回空（主检索不受影响）。

    where/args 由调用方传入检索同一基座（状态+双时态+范围+TTL），向量候选与词法候选
    同口径过滤，杜绝跨 scope/kind 泄漏与超期复活；调用方不传时只保证 active。
    """
    if not config_keys.enhance_vector_enabled():
        return {}
    try:
        ensure_vector_table(conn)
        index_items(conn)
        qvec = embed_text(query)
        if not any(qvec):
            return {}
        scope_clause = f" AND ({where})" if where else ""
        rows = conn.execute(
            "SELECT e.mem_handle, e.embedding FROM memory_embeddings e "
            "JOIN memory_items m ON m.mem_handle = e.mem_handle "
            "WHERE e.model=? AND m.status='active'" + scope_clause + " LIMIT ?",
            [_VECTOR_MODEL, *(args or []), _VECTOR_CANDIDATE_CAP]).fetchall()
    except Exception as exc:  # noqa: BLE001 - 向量增强失败只少召回, 不得拖垮主检索
        logger.warning(f"[memory] 向量增强降级: {type(exc).__name__}: {exc}")
        return {}
    scored = []
    for row in rows:
        try:
            score = _cosine(qvec, _unpack(row["embedding"]))
        except (TypeError, ValueError):
            continue
        if score > _VECTOR_MIN_SCORE:
            scored.append((row["mem_handle"], score))
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return {mem_handle: score for mem_handle, score in scored[:max(1, int(limit))]}


def build_edges(conn) -> int:
    """按同 scope/scope_ref 主题共现 + structured.entities 建邻接边，返回新增边数。

    两跳只走 SQLite 邻接表，无图库依赖；主题数过多时按上限截断，避免边爆炸。
    """
    rows = conn.execute(
        "SELECT subject, scope, scope_ref, structured FROM memory_items "
        "WHERE status='active' AND subject IS NOT NULL AND subject <> ''").fetchall()
    groups: Dict[tuple, set] = {}
    for row in rows:
        groups.setdefault((row["scope"], row["scope_ref"]), set()).add(row["subject"])
    made = 0
    examined = 0
    for subjects in groups.values():
        ordered = sorted(subjects)
        capped = ordered[:_EDGE_PAIR_CAP]
        for i in range(len(capped)):
            for j in range(i + 1, len(capped)):
                if examined >= _EDGE_PAIR_CAP:
                    break
                examined += 1
                made += int(conn.execute(
                    "INSERT OR IGNORE INTO memory_edges (src, dst, relation) VALUES (?,?,?)",
                    (capped[i], capped[j], "co_scope")).rowcount or 0)
            if examined >= _EDGE_PAIR_CAP:
                break
        if examined >= _EDGE_PAIR_CAP:
            break
    for row in rows:
        try:
            data = json.loads(row["structured"] or "{}")
        except (TypeError, ValueError):
            continue
        entities = data.get("entities") if isinstance(data, dict) else None
        if not isinstance(entities, list):
            continue
        for entity in entities:
            if isinstance(entity, str) and entity and entity != row["subject"]:
                made += int(conn.execute(
                    "INSERT OR IGNORE INTO memory_edges (src, dst, relation) VALUES (?,?,?)",
                    (row["subject"], entity, "mentions")).rowcount or 0)
    return made


def graph_neighbors(conn, subject: str, *, hops: int = 2) -> List[str]:
    """实体两跳：只走 SQLite 邻接表，从文件扩到项目约定，无图库依赖。"""
    if not config_keys.enhance_graph_enabled() or not subject:
        return []
    seen = {subject}
    frontier = [subject]
    for _ in range(max(1, hops)):
        nxt: List[str] = []
        for node in frontier:
            rows = conn.execute(
                "SELECT dst FROM memory_edges WHERE src=?", (node,)).fetchall()
            rows.extend(conn.execute(
                "SELECT src FROM memory_edges WHERE dst=?", (node,)).fetchall())
            for row in rows:
                if row[0] not in seen:
                    seen.add(row[0])
                    nxt.append(row[0])
        frontier = nxt
        if not frontier:
            break
    seen.discard(subject)
    return list(seen)
