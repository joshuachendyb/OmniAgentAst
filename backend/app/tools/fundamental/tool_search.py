# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-07-20 - 小欧 - 去噪 refactor:
#   1. 移除非BM25路径 data 中
#     total_matched/total_tools 重复字段
#   2. BM25 路径同样移除(data/llm_data重复)
# 2026-07-25 - 小欧 - 截断治理: all_items[:10]/meaningful[:10] → TOOL_SEARCH_INER_RESULTS_TOP 命名常量
# 2026-07-28 - 北京老陈 - BM25查询token去重优化(ordered unique代替set)
# 2026-08-05 - 小欧 - 实施《searchtool分词修复设计方案 v1.8》(共4处改动):
#   1. _tokenize 中文片段分流: ≥2字只生成bigram去单字, =1字保留单字(词不拆字)
#   2. _build_tool_search_llm_data 增加 warning 分支(无命中/纯符号: detail+hint)
#   3. searchtool 阈值过滤增加无命中判断(scored[0]["_score"]>0), 无命中返回空matches+warning
#   4. searchtool 空token分支(纯符号)不再返回全部工具top10, 返回空matches+warning
# 2026-08-07 - 小欧 - searchtool结果选取增加"分类级名额保底"(_apply_category_floor):
#   修复多类型混合搜索时高分类霸占top10名额, 低分分类被挤出导致一次搜索注不全分类(实测7类型混合仅命中4类)
# 2026-10-02 - 小欧 - BM25 索引文本追加分类名: 工具改名与挪分类后按分类名搜必然零结果(category 原不进索引),
#   使检索有"能力词"与"分类名"双路召回; category 重复率高, IDF 自动压权故不加权(不写×3);
# 2026-10-04 - 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
# 2026-10-12 小欧 - tool_zh改短名词（北京老陈令）: 搜索工具→搜TOOL 实测能力词类查询首位无倒置
# 2026-10-14 小欧 - BM25索引补中文分类名(name_cn): 2026-10-02只加了category.value(英文),
#   中文分类名从未进索引。实测搜"桌面"对DESKTOP类11工具零召回(且最高分是已加载的notify,
#   搜完等于没搜、LLM却以为搜到了); 补name_cn后9个分类中文名全部可召回, 既有关键词无退化。
# 2026-10-19 小欧 缺库工具不入 BM25 索引: 入索引则会被搜中并注入其分类, 而渲染时又被 visible_to_llm
#   滤掉, 结果是"搜到1个却注入0类"的误导(与上面 searchtool 自身不入索引是同一个坑)。
#   不可用的工具既不该被搜到, 也不该被承诺。
# 2026-11-27 小欧 description 改读 ToolMetadata.resolved_description(): 描述允许 callable(注册表快照动态生成),
#   BM25 索引与结果回填两处直接取字段会得到函数对象(callable 拼接抛 TypeError)
# 2026-12-02 小沈 落地searchtool改进方案v1.8四项P0(召回与可控性):
#   P0-1 _schema_index_text: schema docstring(能力详情主体)+参数名/描述(末位补充)入BM25索引。
#     原索引只吃register一句话描述,承载核心能力的docstring整体缺席——搜"五种模式"命中5个全错工具而read自己不在列。
#   P0-4 _stem_en: 英文词形归一(轻量后缀剥离)接入_tokenize 4处英文token产出点,索引/查询双端统一。
#     writing files/searching files/listing directories等合法英文表达原全部零召回。
#   P0-2 searchtool增limit参数(建议返回量非硬截断): _apply_category_floor改limit仅约束分数填充名额、
#     分类代表reps全保留(原(reps+rest)[:top_n]在limit<分类数时会饿死低分分类);ToolSearchInput加limit字段暴露给LLM。
#   P0-3 warning分支detail附当前可搜能力面(11分类中文名),避免把检索失败误判为无此能力(业界Hermes available_sources同思路)。
"""
searchtool — BM25 全文检索搜索工具
【2026-06-22 小健】从 fundamental_tools.py 拆分为独立文件
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics
import math
import time
from collections import Counter
from typing import Any, Dict, List, Tuple

from app.tools.registry import tool_registry
from app.tools.tool_constants import ERR_DOC_QUERY_EMPTY, TOOL_SEARCH_INER_RESULTS_TOP
from app.tools.tool_response import build_error, build_success
from app.tools.tool_types import ToolCategory


def _stem_en(tok: str) -> str:
    """英文词形归一(轻量后缀剥离), 供 BM25 索引/查询双端统一 — 小沈 2026-12-02
    只处理长度足够、后缀明确的词, 避免过度剥离(如 bus→bu)。中文 token 不经此函数。
    """
    if len(tok) <= 3:
        return tok                      # 护栏: 过短词不归一
    for suf in ("ies", "ing", "ed", "es", "s"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            return tok[: -len(suf)]
    return tok



def _tokenize(text: str) -> List[str]:
    """中英混合分词：中文按词组切分，英文按词切分，统一小写 — 小沈 2026-06-14
    小欧 2026-08-05 修复: 中文≥2字只生成bigram去单字; =1字保留单字(词不拆字)
    """
    tokens: List[str] = []
    buf: List[str] = []
    chinese_buf: List[str] = []
    for ch in text.lower():
        if '\u4e00' <= ch <= '\u9fff':
            if buf:
                tokens.append(_stem_en("".join(buf)))
                buf.clear()
            chinese_buf.append(ch)
        else:
            if chinese_buf:
                # 中文片段收尾: ≥2字生成bigram, =1字保留单字 — 小欧 2026-08-05
                if len(chinese_buf) >= 2:
                    for i in range(len(chinese_buf) - 1):
                        tokens.append(chinese_buf[i] + chinese_buf[i + 1])
                else:
                    tokens.append(chinese_buf[0])
                chinese_buf.clear()
            if ch == '_':
                if buf:
                    tokens.append(_stem_en("".join(buf)))
                    buf.clear()
            elif ch.isalnum():
                buf.append(ch)
            else:
                if buf:
                    tokens.append(_stem_en("".join(buf)))
                    buf.clear()
    if chinese_buf:
        # 中文片段收尾: ≥2字生成bigram, =1字保留单字 — 小欧 2026-08-05
        if len(chinese_buf) >= 2:
            for i in range(len(chinese_buf) - 1):
                tokens.append(chinese_buf[i] + chinese_buf[i + 1])
        else:
            tokens.append(chinese_buf[0])
    if buf:
        tokens.append(_stem_en("".join(buf)))
    return tokens


def _schema_index_text(metadata) -> str:
    """提取 schema 侧索引文本: docstring(能力详情主体) + 参数名/描述(末位补充) — 小沈 2026-12-02
    docstring 是主搜索对象之一, 参数说明仅兜底, 故 docstring 在前、参数在后。
    """
    schema = metadata.input_schema or {}
    parts: List[str] = []
    # 顶层 description = schema 类 docstring = 能力详情主体(主搜索对象)
    doc = schema.get("description")
    if doc:
        parts.append(str(doc))
    # 参数名 + 参数描述(末位补充, 不主导命中)
    props = schema.get("properties") or {}
    for pname, pmeta in props.items():
        parts.append(str(pname))
        if isinstance(pmeta, dict):
            desc = pmeta.get("description")
            if desc:
                parts.append(str(desc))
    return " ".join(parts)


def _build_bm25() -> Tuple[List[List[str]], List[str], float, Counter]:
    """从工具注册表构建 BM25 语料库 — 小沈 2026-06-14

    2026-10-02 小欧: 索引文本追加分类名, 使按分类搜也能召回(category 重复率高, IDF 自动压权, 不加权)
    2026-10-14 小欧: 追加 category.name_cn(中文分类名)。2026-10-02 那次加的是 category.value(英文),
      中文分类名从未进索引 —— 实测搜"桌面"零召回 DESKTOP 类全部 11 个工具, 搜"desktop"却全部命中。
    2026-12-02 小沈: 追加 schema 侧文本(_schema_index_text: docstring 能力详情主体 + 参数名/描述末位补充)。
      原索引只吃 register 一句话描述, 承载核心能力的 schema docstring 整体缺席 —— 实测搜"五种模式"
      命中 5 个全错的工具而 read 自己不在列(docstring 未进索引, 工具搜不到自己的能力详情)。
      拼接按重要性: 工具名(×3) → register 描述 → schema docstring+参数 → 分类名。
    """
    docs: List[List[str]] = []
    tool_names: List[str] = []
    for name, metadata in tool_registry._tools.items():
        # searchtool 自身不入索引: 它是首轮已注入的检索器, 搜任何词命中自己纯属噪声
        # (实测"进程"等禁用词因出现在本工具描述里而命中自己, 反而把"零命中"变成"匹配1个但注入0类",
        #  正是本机制要根治的误导)。searchtool 首轮恒在, 无需搜自己 - 小欧 2026-10-14
        if name == "searchtool":
            continue
        # 2026-10-19 小欧 - 缺库工具不入索引: 入索引则会被搜中并注入其分类, 而渲染时
        # 又被 visible_to_llm 滤掉, 结果是"搜到1个却注入0类"的误导(与上面 searchtool
        # 自身那类是同一个坑)。不可用的工具既不该被搜到, 也不该被承诺。
        if not metadata.visible_to_llm:
            continue
        text = (
            " ".join([name] * 3)
            + " " + metadata.resolved_description()
            + " " + _schema_index_text(metadata)
            + " " + metadata.category.value
            + " " + metadata.category.name_cn
        )
        docs.append(_tokenize(text))
        tool_names.append(name)

    N = len(docs)
    avgdl = sum(len(d) for d in docs) / max(N, 1)

    df: Counter = Counter()
    for doc in docs:
        for term in set(doc):
            df[term] += 1

    return docs, tool_names, avgdl, df


def _bm25_scores(
    query_tokens: List[str],
    docs: List[List[str]],
    avgdl: float,
    df: Counter,
    k1: float = 1.5,
    b: float = 0.75,
) -> List[float]:
    """计算 BM25 分数（Okapi BM25） — 小沈 2026-06-14"""
    N = len(docs)
    if N == 0:
        return []

    doc_tfs = [Counter(d) for d in docs]
    scores = [0.0] * N

    unique_terms = []
    seen_terms = set()
    for term in query_tokens:
        if term not in seen_terms:
            seen_terms.add(term)
            unique_terms.append(term)
    for term in unique_terms:
        n = df.get(term, 0)
        if n == 0:
            continue
        idf = math.log((N - n + 0.5) / (n + 0.5) + 1.0)
        for i in range(N):
            tf = doc_tfs[i].get(term, 0)
            if tf == 0:
                continue
            doc_len = len(docs[i])
            scores[i] += idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * doc_len / avgdl))

    return scores


def _build_tool_search_llm_data(exec_code: str, duration_ms: int, query: str,
                                 total_matched: int, total_tools: int,
                                 matches: list) -> dict:
    """tool_search的llm_data构建函数 — 小健 2026-06-21"""
    if exec_code == "error":
        return {
            "summary": "搜TOOL，失败：关键词为空",
            "action": {"tool": "searchtool", "tool_zh": "搜TOOL", "params": {"query": query}},
            "status": {"exec_code": "error", "message": "失败", "code": ERR_DOC_QUERY_EMPTY, "detail": "搜索关键词不能为空", "hint": "请输入有效的搜索关键词"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    if exec_code == "warning":
        # 无命中/纯符号: 正确告知LLM + hint, 避免误导LLM与错误注入 — 小欧 2026-08-05
        # 2026-12-02 小沈: 附当前可搜的能力面(分类中文名)摘要, 避免把"检索失败"误判为"无此能力" —
        #   业界 Hermes 在 no-match 时返回 available_sources 同思路; 只列分类中文名(一行), 不列单工具, 体量固定。
        _available = "、".join(c.name_cn for c in ToolCategory)
        return {
            "summary": f"搜TOOL'{query}'，成功：未匹配到工具（共 {total_tools} 个工具）",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(搜TOOL), 补"成功"(零匹配是成功执行) — 小欧-2026-10-14
            "action": {"tool": "searchtool", "tool_zh": "搜TOOL", "params": {"query": query}},
            "status": {"exec_code": "warning", "message": "完成但有警告：未找到匹配工具", "code": "",
                       "detail": f"未找到与关键词匹配的工具。当前可搜的能力面: {_available}",
                       "hint": "建议更换关键词后重试（可参考上述能力面），或直接描述你要完成的任务"},
            "duration_ms": duration_ms,
            "metrics": {"matched": {"value": 0, "text": "0个"}, "total": {"value": total_tools, "text": f"{total_tools}个"}},
        }
    return {
        "summary": f"搜TOOL'{query}'，成功：匹配 {total_matched} 个（共 {total_tools} 个工具）",
        "action": {"tool": "searchtool", "tool_zh": "搜TOOL", "params": {"query": query}},
        "status": {"exec_code": "success", "message": f"成功：匹配{total_matched}个", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {"matched": {"value": total_matched, "text": f"{total_matched}个"}, "total": {"value": total_tools, "text": f"{total_tools}个"}},
    }


def _apply_category_floor(meaningful: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    """分类级名额保底 — 小欧 2026-08-07

    多类型混合搜索时, dataanalysis/fundamental 等高分类霸占 top_n 名额,
    把 document/desktop/timer 等低分分类代表挤出 top10, 导致一次搜索注不全分类。
    本函数保证每个"已过阈值"的分类至少 1 个代表入选, 再按分数填充剩余名额。
    meaningful 必须已按 _score 降序排列(由调用方保证)。

    2026-12-02 小沈 改: limit 仅约束"分数填充的 rest 名额", 分类代表 reps 永远全保留。
      原 (reps+rest)[:top_n] 在 limit<分类数 时会把低分分类直接饿死, 破坏本函数存在的意义。
      现 len(reps)<=limit 时行为等价于现状; limit<len(reps) 时仍返回全部 reps(保底优先于限额),
      故 limit 是"建议返回量"而非"硬截断"。
    """
    if not meaningful:
        return []

    # 分类代表保底: 每分类最高分工具作为代表(meaningful 已降序, 首个即该分类最高分)
    cat_rep: Dict[str, Dict[str, Any]] = {}
    for r in meaningful:
        c = r.get("category", "")
        if c and c not in cat_rep:
            cat_rep[c] = r

    reps = sorted(cat_rep.values(), key=lambda x: x["_score"], reverse=True)
    rep_names = {r["name"] for r in reps}
    rest = [r for r in meaningful if r["name"] not in rep_names]
    room = max(0, limit - len(reps))
    return reps + rest[:room]


def searchtool(query: str, limit: int = TOOL_SEARCH_INER_RESULTS_TOP) -> Dict[str, Any]:
    """按关键词搜索匹配的工具列表（BM25 全文检索） — 小健 2026-06-22 拆分独立文件
    小欧 2026-07-04 修复: 增加None/类型校验防止崩溃
    小沈 2026-12-02: 增 limit 参数(建议返回量, 非硬截断) — 分类代表全保留, limit 仅约束分数填充名额,
      与 _apply_category_floor 协同; 缺省沿用 TOOL_SEARCH_INER_RESULTS_TOP, 不改变默认行为。
    """
    t0 = time.perf_counter()
    if not isinstance(query, str) or not query.strip():
        duration_ms = int((time.perf_counter() - t0) * 1000)
        llm_data = _build_tool_search_llm_data("error", duration_ms, query, 0, 0, [])
        return build_error(data={}, llm_data=llm_data)

    # limit 规整: 下限1、上限 TOOL_SEARCH_INER_RESULTS_TOP, 避免 LLM 传 1000 — 小沈 2026-12-02
    try:
        limit = max(1, min(int(limit), TOOL_SEARCH_INER_RESULTS_TOP))
    except (TypeError, ValueError):
        limit = TOOL_SEARCH_INER_RESULTS_TOP

    all_tools = tool_registry._tools
    if not all_tools:
        duration_ms = int((time.perf_counter() - t0) * 1000)
        data = {
            "matches": [],
        }
        llm_data = _build_tool_search_llm_data("success", duration_ms, query, 0, 0, [])
        return build_success(data=data, llm_data=llm_data)

    query_tokens = _tokenize(query.strip())
    if not query_tokens:
        # 纯符号/空分词(如 '?'/'？？？'/'___'): token为空无查询语义, 不再返回全部工具top10,
        # 返回空matches + warning(detail+hint), 不注入任何分类 — 小欧 2026-08-05
        duration_ms = int((time.perf_counter() - t0) * 1000)
        data = {
            "matches": [],
        }
        llm_data = _build_tool_search_llm_data("warning", duration_ms, query, 0, len(all_tools), [])
        return build_success(data=data, llm_data=llm_data)

    docs, tool_names, avgdl, df = _build_bm25()
    scores = _bm25_scores(query_tokens, docs, avgdl, df)

    scored: List[Dict[str, Any]] = []
    for i, name in enumerate(tool_names):
        metadata = all_tools.get(name)
        if not metadata:
            continue
        scored.append({
            "name": metadata.name,
            "category": metadata.category.value,
            "_score": round(scores[i], 4),
        })

    scored.sort(key=lambda x: x["_score"], reverse=True)
    # 修复 2026-06-23 小欧: 相对阈值过滤,只保留分数>=最高分10%的结果
    # 2026-08-05 小欧 无命中修复: 完全无命中时max_score=0→threshold=0→全部工具过阈值,
    # 须先判"最高分>0"才计算阈值, 否则meaningful=[] (修复误报"匹配63个"并错误注入)
    if scored and scored[0]["_score"] > 0:
        threshold = scored[0]["_score"] * 0.1
        meaningful = [r for r in scored if r["_score"] >= threshold]
    else:
        meaningful = []
    top_results = _apply_category_floor(meaningful, limit)

    if not meaningful:
        # 无命中: 空matches + warning(detail+hint), auto_inject_from_search见空直接return不注入 — 小欧 2026-08-05
        duration_ms = int((time.perf_counter() - t0) * 1000)
        llm_data = _build_tool_search_llm_data("warning", duration_ms, query, 0, len(all_tools), [])
        return build_success(data={"matches": []}, llm_data=llm_data)

    duration_ms = int((time.perf_counter() - t0) * 1000)
    # =============================================================================
    # 数据设计：total_matched/total_tools 从 data 移除，通过 llm_data.metrics 传入 summary
    # summary 示例: "搜索 'xxx'，匹配 X 个工具（共 Y 个）"
    # — 小欧 2026-07-06 18:46:13
    # =============================================================================
    # data.matches已精简为仅name+category，LLM仅需知道"搜到了/没搜到"，
    # 工具详情感知由auto_inject_from_search自动注入整个分类 — 北京老陈 2026-06-26
    data = {
        "matches": [
            {
                "name": r["name"],
                "category": r["category"],
                "description": all_tools[r["name"]].resolved_description(),
            }
            for r in top_results
        ],
    }
    llm_data = _build_tool_search_llm_data("success", duration_ms, query, len(meaningful), len(all_tools),
                                            [{"name": r["name"], "category": r["category"]} for r in top_results])
    # ---- observation_formatter route -------------------------------------------
    # branch: #9 matches (searchtool subtype)
    # trigger: "matches" in data → ms[0] 含 "category" 键
    # handler: _format_searchtool_results(ms)
    # file:    observation_formatter.py:152-178
    # ------------------------------------------------------------------------------
    return build_success(data=data, llm_data=llm_data)


__all__ = ["searchtool"]
