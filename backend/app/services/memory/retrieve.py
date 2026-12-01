# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 混合检索 retrieve.search;
#   范围过滤(status=active + valid_to 有效 + scope/scope_ref) 先于词法检索;
#   查询分发(>=3 字 trigram, =2 字 unicode61, 未命中且候选已收敛走候选内 LIKE 兜底, 绝不全表 LIKE);
#   打分权重走 memory.score.* 配置(不写死), 同 subject 去冗余保留信息量最大条, top_k 有界返回。
# 2026-11-30 小欧 - 去冗余改按来源权威性+记录时间(与设计同口径), 范围过滤补长期 TTL,
#   LIKE 兜底候选按重要性/时间排序后再截断, 避免任意 200 条决定命中。
# 2026-11-30 小欧 - 范围过滤补 valid_from(未来生效条目不召回)与 kind 下推;
#   scope_ref 过滤保留 global 常驻条目, 让 relatedness 权重真正区分同引用与全局。
# 2026-11-30 小欧 - 补同 subject 扩召回: 按命中条目的主题回捞同主题有效条目参与对账,
#   subject 数与回捞条数双上限; 扩召回条目词法分记 0, 只让权威版本在去冗余中胜出, 不空降挤占直命中。
# 2026-11-30 小欧 - 整改: 范围过滤基座 base_filter 下沉至 store 公用(状态+双时态有效+范围),
#   检索端在此基座上叠加长期 TTL; 画像端不叠 TTL, 二者各取所需不共用一条写死过滤。
# 2026-11-30 小欧 - 三期增强: 检索末尾加可选向量候选合并, 增强关闭或本地模型缺失时降级为空,
#   不影响词法结果。
# 2026-11-30 小欧 - 三期: 接入实体两跳扩召回(_expand_graph, 关闭零影响);
#   search 增 weights 传参供权重校准复用同一检索管道, 不传仍走 memory.score.* 配置。
# 2026-11-30 小欧 - 三期复查修复: 向量候选合并复用检索基座 where/args, 与词法同口径按
#   状态+双时态+scope/kind+TTL 过滤, 消除跨范围泄漏与超期复活。
# 2026-11-30 小欧 - 复核清理注释中的非技术标记。
"""记忆二期检索：双 FTS 混合检索 + 候选内 LIKE 兜底 + 同 subject 扩召回 + 配置化打分。"""
import logging
import math
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.services.memory import config_keys
from app.services.memory.models import MemoryItem
from app.services.memory.store import base_filter, row_to_item, source_authority

logger = logging.getLogger(__name__)

# 观测钩子（验收口径）：最近一次候选内 LIKE 兜底的 EXPLAIN QUERY PLAN，
# 供测试与运维核查"LIKE 只出现在 id IN (候选集) 内、无全表 SCAN"。非注入路径数据。
last_like_plan: Optional[str] = None

# 候选集有界上限：超出即夹紧，防个别配置放大成全表拉取（与签名检索同纪律）。
_CANDIDATE_CAP = 200
# 同 subject 扩召回的主题数上限：subject 是冲突消解键而非宽泛主题，回捞只为版本对账；
# 限死主题数，防空/泛主题把同主题全族拉进候选池。
_SUBJECT_EXPAND_MAX = 20

_SCOPE_MATCH = {"session": 1.0, "project": 0.8, "global": 0.6}


def _escape_fts(query: str) -> str:
    return '"' + query.replace('"', '""') + '"'


def _escape_like(query: str) -> str:
    return query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _ttl_clause() -> tuple:
    """长期 TTL 子句：记录时间或最近使用时间在 memory.ttl_days 内；仅检索端叠加。"""
    threshold = (datetime.now() - timedelta(days=config_keys.ttl_days())).isoformat()
    clause = "(recorded_at >= ? OR (last_used_at IS NOT NULL AND last_used_at >= ?))"
    return clause, [threshold, threshold]


def _fts_candidates(conn, table: str, query: str, where: str, args: List[Any],
                    limit: int) -> Dict[str, float]:
    """单张 FTS 表检索：返回 {mem_handle: lexical 归一分}。"""
    sql = (
        f"SELECT i.mem_handle AS mem_handle, i.rowid AS rowid, bm25({table}) AS rank"
        f" FROM {table} f JOIN memory_items i ON i.rowid = f.rowid"
        f" WHERE {table} MATCH ? AND {where}"
        f" ORDER BY rank LIMIT ?"
    )
    rows = conn.execute(sql, [_escape_fts(query), *args, limit]).fetchall()
    out: Dict[str, float] = {}
    for r in rows:
        rank = r["rank"]
        # bm25 返回负值且越小越好；归一到 0..1（1 为最佳）。
        out[r["mem_handle"]] = 1.0 / (1.0 + abs(float(rank))) if isinstance(rank, (int, float)) else 0.5
    return out


def _like_fallback(conn, query: str, where: str, args: List[Any], limit: int) -> Dict[str, float]:
    """候选内 LIKE 兜底：LIKE 仅出现在 id IN (候选集) 内，绝不全表。"""
    global last_like_plan
    cand_sql = (
        f"SELECT mem_handle FROM memory_items WHERE {where}"
        f" ORDER BY importance DESC, recorded_at DESC LIMIT ?"
    )
    cand_ids = [r["mem_handle"] for r in conn.execute(cand_sql, [*args, _CANDIDATE_CAP]).fetchall()]
    if not cand_ids:
        last_like_plan = "候选集为空, 未执行 LIKE"
        return {}
    pat = f"%{_escape_like(query)}%"
    in_clause = ",".join("?" for _ in cand_ids)
    like_sql = (
        f"SELECT mem_handle FROM memory_items WHERE mem_handle IN ({in_clause})"
        f" AND (title LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\' OR subject LIKE ? ESCAPE '\\')"
        f" LIMIT ?"
    )
    plan = " ".join(r["detail"] for r in conn.execute(
        "EXPLAIN QUERY PLAN " + like_sql, [*cand_ids, pat, pat, pat, limit]).fetchall())
    last_like_plan = plan
    rows = conn.execute(like_sql, [*cand_ids, pat, pat, pat, limit]).fetchall()
    return {r["mem_handle"]: 0.5 for r in rows}


def _subject_fallback(conn, where: str, args: List[Any], query: str, limit: int) -> Dict[str, float]:
    """FTS 不可用降级：subject 精确匹配 + 范围过滤。"""
    rows = conn.execute(
        f"SELECT mem_handle FROM memory_items WHERE {where} AND subject = ? LIMIT ?",
        [*args, query, limit]).fetchall()
    return {r["mem_handle"]: 0.5 for r in rows}


def _expand_same_subject(conn, hits: Dict[str, float], where: str,
                         args: List[Any], limit: int) -> Dict[str, float]:
    """按命中条目的 subject 回捞同主题有效条目，作为权威版本对账的候补。

    扩召回条目无词法命中，词法分记 0：去冗余按"权威性 → 记录时间 → 得分"取同主题最优，
    故它只有在权威性/时间更高时才会取代词法命中的低权威版本，不会凭词法分挤占直命中。
    subject 与回捞条数双上限，防宽泛主题放大候选池；空 subject 不扩。
    """
    if not hits:
        return {}
    ids = list(hits)
    id_ph = ",".join("?" for _ in ids)
    subjects = [r["subject"] for r in conn.execute(
        f"SELECT DISTINCT subject FROM memory_items WHERE mem_handle IN ({id_ph})"
        f" AND subject IS NOT NULL AND subject <> '' LIMIT ?",
        [*ids, _SUBJECT_EXPAND_MAX]).fetchall()]
    if not subjects:
        return {}
    sql = (
        f"SELECT mem_handle FROM memory_items WHERE {where}"
        f" AND subject IN ({','.join('?' for _ in subjects)})"
        f" AND mem_handle NOT IN ({id_ph})"
        f" ORDER BY importance DESC, recorded_at DESC LIMIT ?"
    )
    rows = conn.execute(sql, [*args, *subjects, *ids, limit]).fetchall()
    return {r["mem_handle"]: 0.0 for r in rows}


def _expand_graph(conn, hits: Dict[str, float], where: str,
                  args: List[Any], limit: int) -> Dict[str, float]:
    """实体两跳扩召回：命中条目的 subject 经邻接表扩 1~2 跳，回捞关联主题条目。

    增强关闭或无边时返回空；扩召回条目词法分记 0，只补充候选不空降挤占直命中。
    """
    if not config_keys.enhance_graph_enabled() or not hits:
        return {}
    from app.services.memory import enhance
    enhance.ensure_graph_table(conn)
    ids = list(hits)
    id_ph = ",".join("?" for _ in ids)
    subjects = [r["subject"] for r in conn.execute(
        f"SELECT DISTINCT subject FROM memory_items WHERE mem_handle IN ({id_ph})"
        f" AND subject IS NOT NULL AND subject <> ''", ids).fetchall()]
    if not subjects:
        return {}
    neighbors: set = set()
    for subject in subjects:
        neighbors.update(enhance.graph_neighbors(conn, subject, hops=2))
    neighbors -= set(subjects)
    if not neighbors:
        return {}
    # 固定为有序列表：占位符生成与参数绑定必须迭代同一确定性序列，避免 set 二次迭代的顺序依赖。
    neighbor_list = sorted(neighbors)
    subject_ph = ",".join("?" for _ in neighbor_list)
    sql = (
        f"SELECT mem_handle FROM memory_items WHERE {where}"
        f" AND subject IN ({subject_ph}) AND mem_handle NOT IN ({id_ph})"
        f" ORDER BY importance DESC, recorded_at DESC LIMIT ?"
    )
    rows = conn.execute(sql, [*args, *neighbor_list, *ids, limit]).fetchall()
    return {r["mem_handle"]: 0.0 for r in rows}


def _recency(recorded_at: Optional[str]) -> float:
    try:
        days = (datetime.now() - datetime.fromisoformat(recorded_at or "")).days
    except (TypeError, ValueError):
        return 0.5
    return max(0.0, min(1.0, 0.5 ** (max(days, 0) / 30.0)))


def _score(item: MemoryItem, lexical: float, weights: Dict[str, float],
           query_scope_ref: Optional[str]) -> float:
    if query_scope_ref is None:
        related = 0.5
    elif item.scope == "global":
        related = 0.5
    else:
        related = 1.0 if (item.scope_ref or "") == query_scope_ref else 0.0
    usage = min(1.0, math.log1p(item.use_count) / math.log1p(100))
    scope_match = _SCOPE_MATCH.get(item.scope, 0.5)
    return (weights["lexical"] * lexical
            + weights["recency"] * _recency(item.recorded_at)
            + weights["importance"] * min(1.0, max(0.0, item.importance))
            + weights["usage"] * usage
            + weights["relatedness"] * related
            + weights["scope_match"] * scope_match)


def search(conn, query: str, *, scope: Optional[str] = None,
           scope_ref: Optional[str] = None, kind: Optional[str] = None,
           top_k: Optional[int] = None,
           weights: Optional[Dict[str, float]] = None) -> List[MemoryItem]:
    """混合检索：先范围过滤后词法检索，打分去冗余后返回 top_k。

    任何检索异常降级为空结果（记忆层异常不得让任务失败）。
    weights 传参供评测权重校准使用；不传则走 memory.score.* 配置（默认生产口径）。
    """
    global last_like_plan
    q = (query or "").strip()
    if not q:
        return []
    _top_k = config_keys.top_k() if top_k is None else max(1, int(top_k))
    last_like_plan = None
    where, args = base_filter(scope, scope_ref, kind)
    ttl_clause, ttl_args = _ttl_clause()
    where = f"{where} AND {ttl_clause}"
    args = [*args, *ttl_args]
    limit = min(max(_top_k * 5, 5), _CANDIDATE_CAP)

    try:
        hits: Dict[str, float] = {}
        if len(q) >= 3:
            # 长词子串走 trigram，整词命中走 unicode61，两路并集去重。
            hits.update(_fts_candidates(conn, "memory_fts_uni", q, where, args, limit))
            for mem_handle, lex in _fts_candidates(conn, "memory_fts_tri", q, where, args, limit).items():
                hits[mem_handle] = max(hits.get(mem_handle, 0.0), lex)
        else:
            hits.update(_fts_candidates(conn, "memory_fts_uni", q, where, args, limit))
            if not hits:
                hits = _like_fallback(conn, q, where, args, limit)
    except Exception as e:  # noqa: BLE001 - FTS 不可用降级 subject 精确 + 范围过滤
        logger.warning(f"[memory] FTS 检索降级为 subject 精确匹配: {type(e).__name__}: {e!r}")
        try:
            hits = _subject_fallback(conn, where, args, q, limit)
        except Exception as e2:  # noqa: BLE001
            logger.warning(f"[memory] 检索失败, 降级为空: {type(e2).__name__}: {e2!r}")
            return []

    # 可选增强：向量候选（增强关闭或本地模型缺失时降级为空，不影响词法结果）。
    if config_keys.enhance_vector_enabled():
        try:
            from app.services.memory import enhance
            enhance.ensure_vector_table(conn)
            for mem_handle, vec_score in enhance.vector_candidates(
                    conn, q, limit, where=where, args=args).items():
                hits[mem_handle] = max(hits.get(mem_handle, 0.0), vec_score)
        except Exception as e:  # noqa: BLE001 - 增强失败只少召回, 不得拖垮主检索
            logger.warning(f"[memory] 向量增强降级, 保留词法结果: {type(e).__name__}: {e!r}")

    if not hits:
        return []
    # 同 subject 扩召回：仅按命中条目的主题回捞兄弟条目，双上限封顶；失败不拖垮主检索。
    try:
        for mem_handle, lex in _expand_same_subject(conn, hits, where, args, limit).items():
            hits.setdefault(mem_handle, lex)
    except Exception as e:  # noqa: BLE001 - 扩召回失败只是少召回, 不得让任务失败
        logger.warning(f"[memory] 同 subject 扩召回失败, 保留词法命中: {type(e).__name__}: {e!r}")
    # 三期可选增强：实体两跳扩召回（关闭或无边时为空，不改变词法/同主题结果）。
    try:
        for mem_handle, lex in _expand_graph(conn, hits, where, args, limit).items():
            hits.setdefault(mem_handle, lex)
    except Exception as e:  # noqa: BLE001 - 两跳失败只是少召回
        logger.warning(f"[memory] 实体两跳扩召回失败, 保留已召回: {type(e).__name__}: {e!r}")
    rows = conn.execute(
        f"SELECT * FROM memory_items WHERE mem_handle IN ({','.join('?' for _ in hits)})",
        list(hits)).fetchall()
    _weights = config_keys.score_weights() if weights is None else weights
    scored = [(i, _score(i, hits.get(i.mem_handle, 0.0), _weights, scope_ref))
              for i in (row_to_item(r) for r in rows)]

    # 去冗余：同 subject 只留来源权威性最高且最新的一条（权威性相同再比记录时间与得分）。
    best_by_subject: Dict[Any, tuple] = {}
    for item, score in scored:
        key = item.subject if item.subject else f"#{item.mem_handle}"
        rank = (source_authority(item.source_type), item.recorded_at or "", score)
        cur = best_by_subject.get(key)
        if cur is None or rank > cur[0]:
            best_by_subject[key] = (rank, item, score)
    picked = sorted(((it, sc) for _, it, sc in best_by_subject.values()),
                    key=lambda t: t[1], reverse=True)
    return [it for it, _ in picked[:_top_k]]
