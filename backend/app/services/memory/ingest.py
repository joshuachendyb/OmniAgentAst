# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-01 opencode - 新建: 任务收尾自动摄取"情景记忆"落 memory_items;
#   规则化提炼成功/失败情景, 路径/凭据先经 write_gate.redact_dangerous 脱敏, 再经
#   propose_candidate 唯一门控入口入库; 编排层只调 extract_from_task 单一入口(SLAP);
#   开关关闭或异常均静默降级, 不阻塞主链路。
# 2026-12-01 小欧 - 复核整改(单一真源/fail-closed): 删除零调用方 ingest_task_by_id 与纯透传
#   ingest_after_task, extract_from_task 成唯一入口; grounded 改整句匹配防 5 字子串伪造 user_stated;
#   裸 token 纳入门控拦截与脱敏; 截断/置信常量单点持有; 落库失败带丢弃数告警;
#   confidence 入参失效已移除, 由门控按来源唯一分派; 批内去重用归一串不重复哈希。
# 2026-12-01 opencode - 摄取扩为"情景+显式事实/偏好"双通道; 规则化从用户原文抽取
#   user_stated/user_implicit 候选(来源可达), LLM 抽取产出 agent_inferred 候选(受信来源仍机密过滤);
#   LLM 标注的 user_stated 必须先与用户原文对齐(grounded)才保留, 否则降级 agent_inferred, 防模型自证。
# 2026-12-01 opencode - 真实场景复核: 规则抽取改按中文逗号再切子句, 修复"事实，偏好"复句被整条
#   误判为单一偏好(名字事实丢失); "记住，X"省略式引导语取后继子句为用户明说事实。
# 2026-12-01 小欧 - 10大规范复查: 移除 _norm 透传函数, 归一化唯一真源直接用 store.normalize_text(KISS-DIRECT/DRY)。
# 2026-12-01 opencode - _candidate_payload 改走 build_candidate 单口, 标题/scope/脱敏口径随 kind 策略统一。

# 2026-12-01 opencode - kind 标识符对齐业界四分: fact→semantic, episode→episodic, procedure→procedural
#   (preference 不变); 本文件规则/LLM 抽取/归一化的 kind 字面量与提示同步, 存量由 db_initializer 一次性迁移。

# 2026-12-01 opencode - 双轨收敛: 删除落库情景(_episode_content 与规则情景追加), 抽取仅产 semantic/preference;
#   _candidate_payload 去 subject/scope_ref 分支, 去 procedural 依赖。

# 2026-12-01 opencode - 复核整改: 歧义引导语"记住我/我叫"改正则前瞻(排除"我们/你您他她它我"),
#   杜绝"记住我们…/我叫你帮我…"祈使句被误判 user_stated 直落 active; 移除死参数 status_override
#   及 chat_tasks.status 冗余读取(status 不参与抽取), _fetch_row 收口为纯读取。
# 2026-12-02 opencode - 复核整改: 明说偏好线索抽为 _STATED_PREFERENCE_CUES 单一真源并并入 _STATED_CUES,
#   stated 分支 kind 判定补该线索, 修正"我的偏好是X/我的习惯是X"被误标 semantic(应为 preference);
#   歧义前瞻补复数"俩仨"(挡"记住我俩…"), 不枚举亲属名词避免误伤"我老家"等本人事实。
# 2026-12-02 opencode - 复核结论: 收尾摄取不补 subject。经评估以正文前缀充当 subject 会让
#   _conflict 把开头相同、内容不同的两条事实误判同主题并 supersede 掉其一(丢事实), 故保持
#   subject=None; 正文重复由 _dedup 全文归一覆盖, 语义改口走 create_memory/amend 显式写入。


"""任务收尾记忆摄取：把关键情景与稳定事实/偏好沉淀为 memory_items（经门控脱敏，非模型自证来源）。"""
import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional

from app.services.memory import candidate as kind_policy
from app.services.memory import config_keys, store, write_gate

logger = logging.getLogger(__name__)

# 明说偏好线索：既属用户明说(user_stated)，kind 又应归 preference（与事实线索分开，避免标签错判）。
_STATED_PREFERENCE_CUES = ("我的偏好是", "我的习惯是")
# 显式陈述线索：命中后按用户原文抽取 user_stated（用户明说，经门控可直接生效）。
_STATED_CUES = (
    "我的名字", "我的生日", "我住在", "我的邮箱", "我的手机",
) + _STATED_PREFERENCE_CUES
# "记住我"/"我叫"最易误命中：裸子串匹配会把"记住我们/我俩…""我叫你帮我…"这类祈使/称谓语整句
# 误判为用户自述事实直落 active，故用正则前瞻排除后续代词/复数；其余字面明确线索仍走子串。
# 注：仅排除单字/复数(们俩仨)，不枚举亲属名词(如"我闺蜜")，避免误伤"我老家"等本人事实。
_STATED_CUE_PATTERNS = (
    re.compile(r"记住我(?![们俩仨])"),
    re.compile(r"我叫(?![你您他她它们我])"),
)


def _is_stated_clause(clause: str) -> bool:
    """子句是否用户明确陈述：无歧义线索子串命中，或歧义引导语正则命中。"""
    return (any(cue in clause for cue in _STATED_CUES)
            or any(p.search(clause) for p in _STATED_CUE_PATTERNS))
# 隐含偏好线索：命中后抽 user_implicit（候选制，出现次数达标或确认后提升）。
_IMPLICIT_CUES = (
    "我喜欢", "我不喜欢", "我偏好", "我习惯", "我倾向于", "我讨厌",
    "以后都", "以后用", "以后请", "每次都用", "请始终", "请一直",
    "不要用", "别用",
)
_SENTENCE_SPLIT = re.compile(r"[。！？!?；;\n]+")
# 中文复句常见"事实，偏好"并列：按逗号再切分, 避免把"我叫张伟，以后请用中文"整条误判成单一偏好。
_CLAUSE_SPLIT = re.compile(r"[，,]+")
# 仅作引导语的短句(后接真正内容), 用于"记住，项目用 pnpm"这类省略式陈述。
_BARE_CUES = ("记住", "请记住", "牢记")
_MIN_SENTENCE_CHARS = 4
_MAX_SENTENCE_CHARS = 160
_MAX_LLM_CONTENT_CHARS = 200
# 渲染/标题截断口径单点持有，禁止散落魔法数（确定性：同一任务文本各处截取一致）。
_STATED_IMPORTANCE = 0.8   # 用户明说：高置信
_IMPLICIT_IMPORTANCE = 0.6  # 隐含偏好：候选与待确认
_VALID_KINDS = ("semantic", "preference")

# 任务结论抽取指令：只产出值得长期保留、且不含敏感数据的条目；来源由系统二次校验。
_EXTRACT_SYSTEM_PROMPT = (
    "你是记忆抽取器。从给定的用户任务与任务结论中，提炼值得长期复用的记忆条目。"
    "只输出 JSON 数组，不要任何解释或代码块标记。每个元素形如："
    '{"kind":"semantic|preference","content":"一句完整中文","'
    '"source_type":"user_stated|user_implicit|agent_inferred","importance":0.0到1.0}。'
    "规则：只记稳定事实与长期偏好（情景事件/操作步骤由系统实时派生，无需抽取）；不记一次性任务参数；"
    "禁止包含密码、密钥、口令、token、绝对路径等敏感内容；没有可记内容时输出 []。"
)


def _grounded_in_user(content: str, user_input: str) -> bool:
    """判断候选是否**完整**来自用户原文，防模型把推断/扩写标成用户明说。

    fail-closed：只有用户原文中确实出现了完整候选（或候选按中文分句后每一分句都在原文中）
    才算 grounded；5 字子串这种局部命中会把"我叫张伟，是管理员"这类扩写误判为明说，
    必须以整句为依据，杜绝来源伪造直落 active/1.0。
    """
    norm_content = store.normalize_text(content)
    norm_user = store.normalize_text(user_input)
    if len(norm_content) < _MIN_SENTENCE_CHARS:
        return False
    if norm_content in norm_user:
        return True
    # 候选含多个分句时，要求每个分句（去标点后）都在原文出现，防夹带私货的扩写。
    clauses = [c for c in re.split(_CLAUSE_SPLIT, content)
               if len(store.normalize_text(c)) >= _MIN_SENTENCE_CHARS]
    if len(clauses) >= 2 and all(store.normalize_text(c) in norm_user for c in clauses):
        return True
    return False


def _rule_candidates(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    """规则化抽取：仅从用户原文抽显式事实/偏好；纯函数，不读库。"""
    candidates: List[Dict[str, Any]] = []
    user_input = (row.get("user_input") or "").strip()
    for raw in _SENTENCE_SPLIT.split(user_input):
        clauses = [c.strip() for c in _CLAUSE_SPLIT.split(raw) if c.strip()]
        for idx, clause in enumerate(clauses):
            if not (_MIN_SENTENCE_CHARS <= len(clause) <= _MAX_SENTENCE_CHARS):
                # 引导语后接真正内容: "记住，项目用 pnpm" → 取后一句作为用户明说事实。
                if clause in _BARE_CUES and idx + 1 < len(clauses):
                    nxt = clauses[idx + 1]
                    if _MIN_SENTENCE_CHARS <= len(nxt) <= _MAX_SENTENCE_CHARS:
                        candidates.append({
                            "kind": "semantic", "source_type": "user_stated",
                            "content": nxt, "importance": _STATED_IMPORTANCE,
                        })
                continue
            if _is_stated_clause(clause):
                candidates.append({
                    "kind": "preference" if (any(c in clause for c in _IMPLICIT_CUES)
                                             or any(c in clause for c in _STATED_PREFERENCE_CUES))
                            else "semantic",
                    "source_type": "user_stated", "content": clause, "importance": _STATED_IMPORTANCE,
                })
            elif any(cue in clause for cue in _IMPLICIT_CUES):
                candidates.append({
                    "kind": "preference", "source_type": "user_implicit",
                    "content": clause, "importance": _IMPLICIT_IMPORTANCE,
                })
    return candidates


def _parse_llm_json(text: str) -> List[Dict[str, Any]]:
    """从 LLM 正文中稳健解析 JSON 数组；失败返回空列表，不抛异常。"""
    raw = (text or "").strip()
    if not raw:
        return []
    start, end = raw.find("["), raw.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        data = json.loads(raw[start:end + 1])
    except (ValueError, TypeError):
        return []
    return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []


async def _llm_candidates(llm_agent, row: Dict[str, Any]) -> List[Dict[str, Any]]:
    """调用当前模型抽取候选；结果强制过来源与敏感性校验，失败/超时返回空（不阻塞收尾）。"""
    from app.services.agent.llm_call import call_llm_text_task

    user_input = (row.get("user_input") or "").strip()
    feed = [
        {"role": "system", "content": _EXTRACT_SYSTEM_PROMPT},
        {"role": "user", "content": (
            f"用户任务：{user_input or '（无）'}\n"
            f"任务结论：{(row.get('task_summary') or '（无）').strip()}\n"
            f"错误：{(row.get('error_message') or '（无）').strip()}")},
    ]
    text = await asyncio.wait_for(
        call_llm_text_task(llm_agent, feed),
        timeout=config_keys.ingest_llm_timeout_seconds())
    out: List[Dict[str, Any]] = []
    for item in _parse_llm_json(text):
        content = str(item.get("content") or "").strip()
        if not (_MIN_SENTENCE_CHARS <= len(content) <= _MAX_LLM_CONTENT_CHARS):
            continue
        kind = str(item.get("kind") or "semantic").strip()
        if kind not in _VALID_KINDS:
            kind = "semantic"
        source_type = str(item.get("source_type") or "agent_inferred").strip()
        # 模型无权自证"用户明说/隐含"：必须能在用户原文中找到依据，否则降级推断候选。
        if source_type in ("user_stated", "user_implicit"):
            if not _grounded_in_user(content, user_input):
                source_type = "agent_inferred"
        else:
            source_type = "agent_inferred"
        try:
            importance = float(item.get("importance", 0.5))
        except (TypeError, ValueError):
            importance = 0.5
        out.append({
            "kind": kind, "source_type": source_type, "content": content,
            "importance": min(1.0, max(0.0, importance)),
        })
    return out


def _candidate_payload(row: Dict[str, Any], cand: Dict[str, Any]) -> Dict[str, Any]:
    """把抽取结果交候选归一化单口：按 kind 策略补 title/source_ref 并脱敏。"""
    return kind_policy.build_candidate(
        cand.get("kind") or "semantic", content=str(cand.get("content") or ""),
        source_type=cand.get("source_type") or "agent_inferred",
        importance=cand.get("importance", 0.5),
        source_ref=row.get("task_id") or "", redact=True)


def _persist_candidates(conn, *, row: Dict[str, Any],
                        candidates: List[Dict[str, Any]]) -> List[str]:
    """同步入库：去空/批内去重/限量后逐条走候选唯一写入口，返回条目 id 列表。"""
    task_id = row.get("task_id") or ""
    max_items = config_keys.ingest_max_items()  # 循环外取一次，避免每次迭代走 get_config
    seen: set = set()
    saved: List[str] = []
    for cand in candidates:
        if len(saved) >= max_items:
            break
        payload = _candidate_payload(row, cand)
        content = payload["content"].strip()
        if not content:
            continue
        # 批内去重：复用 store.normalize_text 唯一归一化真源（propose_candidate 内部另有 sha256 落库去重，不重复哈希）。
        dedup_key = store.normalize_text(content)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        saved.append(write_gate.propose_candidate(
            conn, payload, actor="ingest", task_id=task_id or None))
    return [mem_handle for mem_handle in saved if mem_handle]


def _fetch_row(conn, task_id: str) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT task_id, session_id, user_input, task_summary, error_message"
        " FROM chat_tasks WHERE task_id = ?", (task_id,)).fetchone()
    if not row or not (row["user_input"] or row["task_summary"] or row["error_message"]):
        return None
    return {key: row[key] for key in row.keys()}


async def extract_from_task(task_id: str, *, llm_agent=None) -> List[str]:
    """收尾抽取单入口：规则化必跑，LLM 抽取按开关/可用性追加；返回入库条目 id 列表。"""
    if not task_id or not config_keys.memory_enabled():
        return []
    from app.db.database import db
    try:
        row = await db.atxn("chat", _fetch_row, task_id=task_id)
        if not row:
            return []
        candidates = _rule_candidates(row)
        if llm_agent is not None and config_keys.ingest_llm_enabled():
            try:
                candidates.extend(await _llm_candidates(llm_agent, row))
            except Exception as e:  # noqa: BLE001 - LLM 抽取失败降级为规则化，不阻塞收尾
                logger.warning(
                    f"[memory] LLM 抽取降级(task={task_id}): {type(e).__name__}: {e!r}")
        if not candidates:
            return []
        try:
            return await db.atxn("chat", _persist_candidates, row=row, candidates=candidates)
        except Exception as e:  # noqa: BLE001 - 落库失败单独捕获，带产物数告警，避免 LLM 结果静默丢失
            logger.warning(
                f"[memory] 任务摄取落库失败(task={task_id}, 丢弃候选数={len(candidates)}): "
                f"{type(e).__name__}: {e!r}")
            return []
    except Exception as e:  # noqa: BLE001 - 摄取失败只告警, 不影响收尾
        logger.warning(f"[memory] 任务摄取失败(task={task_id}): {type(e).__name__}: {e!r}")
        return []
