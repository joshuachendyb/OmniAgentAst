# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-01 opencode - 新建(MEM-05/06): 任务收尾自动摄取"情景记忆"落 memory_items;
#   规则化提炼成功/失败情景, 路径/凭据先经 write_gate.redact_dangerous 脱敏, 再经
#   propose_candidate 唯一门控入口入库; 编排层只调 extract_from_task 单一入口(SLAP);
#   开关关闭或异常均静默降级, 不阻塞主链路。
# 2026-12-01 小欧 - 复核整改(单一真源/fail-closed): 删除零调用方 ingest_task_by_id 与纯透传
#   ingest_after_task, extract_from_task 成唯一入口; grounded 改整句匹配防 5 字子串伪造 user_stated;
#   裸 token 纳入门控拦截与脱敏; 截断/置信常量单点持有; 落库失败带丢弃数告警;
#   confidence 入参失效已移除, 由门控按来源唯一分派; 批内去重用归一串不重复哈希。
# 2026-12-01 opencode - MEM-05/03: 摄取扩为"情景+显式事实/偏好"双通道; 规则化从用户原文抽取
#   user_stated/user_implicit 候选(来源可达), LLM 抽取产出 agent_inferred 候选(受信来源仍机密过滤);
#   LLM 标注的 user_stated 必须先与用户原文对齐(grounded)才保留, 否则降级 agent_inferred, 防模型自证。
# 2026-12-01 opencode - 真实场景复核: 规则抽取改按中文逗号再切子句, 修复"事实，偏好"复句被整条
#   误判为单一偏好(名字事实丢失); "记住，X"省略式引导语取后继子句为用户明说事实。
# 2026-12-01 小欧 - 10大规范复查: 移除 _norm 透传函数, 归一化唯一真源直接用 store.normalize_text(KISS-DIRECT/DRY)。
"""任务收尾记忆摄取：把关键情景与稳定事实/偏好沉淀为 memory_items（经门控脱敏，非模型自证来源）。"""
import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional

from app.services.memory import config_keys, procedural, store, write_gate

logger = logging.getLogger(__name__)

# 显式陈述线索：命中后按用户原文抽取 user_stated（用户明说，经门控可直接生效）。
_STATED_CUES = (
    "记住我", "请记住我", "我的名字", "我叫", "我的生日", "我住在",
    "我的邮箱", "我的手机", "我的偏好是", "我的习惯是",
)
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
_EPISODE_INPUT_CHARS = 80
_EPISODE_ERROR_CHARS = 120
_TITLE_CHARS = 24
_STATED_IMPORTANCE = 0.8   # 用户明说：高置信
_IMPLICIT_IMPORTANCE = 0.6  # 隐含偏好/情景：候选与待确认
_VALID_KINDS = ("fact", "preference", "episode", "procedure")

# 任务结论抽取指令：只产出值得长期保留、且不含敏感数据的条目；来源由系统二次校验。
_EXTRACT_SYSTEM_PROMPT = (
    "你是记忆抽取器。从给定的用户任务与任务结论中，提炼值得长期复用的记忆条目。"
    "只输出 JSON 数组，不要任何解释或代码块标记。每个元素形如："
    '{"kind":"fact|preference|episode|procedure","content":"一句完整中文","'
    '"source_type":"user_stated|user_implicit|agent_inferred","importance":0.0到1.0}。'
    "规则：只记稳定事实、长期偏好、可复用做法或关键教训；不记一次性任务参数；"
    "禁止包含密码、密钥、口令、token、绝对路径等敏感内容；没有可记内容时输出 []。"
)


def _episode_content(row: Dict[str, Any]) -> str:
    """把任务行渲染成一句情景摘要（成功/失败/进展），供后续脱敏入库。"""
    status = (row.get("status") or "").strip()
    summary = (row.get("task_summary") or "").strip()
    user_input = (row.get("user_input") or "").strip()
    error = (row.get("error_message") or "").strip()
    if error:
        head = "任务失败教训"
    elif status == "completed":
        head = "任务成功完成"
    else:
        head = "任务进展"
    parts = [head]
    if summary:
        parts.append(f"结论：{summary}")
    elif user_input:
        parts.append(f"任务：{user_input[:_EPISODE_INPUT_CHARS]}")
    if error:
        parts.append(f"错误：{error[:_EPISODE_ERROR_CHARS]}")
    return "；".join(parts)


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
    """规则化抽取：情景 + 用户原文中的显式事实/偏好；纯函数，不读库。"""
    candidates: List[Dict[str, Any]] = []
    user_input = (row.get("user_input") or "").strip()
    if user_input or row.get("task_summary") or row.get("error_message"):
        candidates.append({
            "kind": "episode", "source_type": "tool_observed",
            "content": _episode_content(row), "importance": _IMPLICIT_IMPORTANCE,
        })
    for raw in _SENTENCE_SPLIT.split(user_input):
        clauses = [c.strip() for c in _CLAUSE_SPLIT.split(raw) if c.strip()]
        for idx, clause in enumerate(clauses):
            if not (_MIN_SENTENCE_CHARS <= len(clause) <= _MAX_SENTENCE_CHARS):
                # 引导语后接真正内容: "记住，项目用 pnpm" → 取后一句作为用户明说事实。
                if clause in _BARE_CUES and idx + 1 < len(clauses):
                    nxt = clauses[idx + 1]
                    if _MIN_SENTENCE_CHARS <= len(nxt) <= _MAX_SENTENCE_CHARS:
                        candidates.append({
                            "kind": "fact", "source_type": "user_stated",
                            "content": nxt, "importance": _STATED_IMPORTANCE,
                        })
                continue
            if any(cue in clause for cue in _STATED_CUES):
                candidates.append({
                    "kind": "preference" if any(c in clause for c in _IMPLICIT_CUES) else "fact",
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
        kind = str(item.get("kind") or "fact").strip()
        if kind not in _VALID_KINDS:
            kind = "fact"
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
    """把抽取结果整理成门控入参（脱敏、补 scope/title/subject/source_ref）。"""
    session_id = (row.get("session_id") or "").strip()
    kind = cand.get("kind") or "fact"
    content = write_gate.redact_dangerous(str(cand.get("content") or ""))
    scope = "session" if kind == "episode" and session_id else "global"
    title = "任务情景" if kind == "episode" else content[:_TITLE_CHARS]
    # 主题只对"任务型"条目(情景/做法)取任务签名; 事实/偏好主题留空, 避免同任务多条事实被冲突消解误并。
    subject = (procedural.task_signature(row.get("user_input") or "") or None
               if kind in ("episode", "procedure") else None)
    return {
        "scope": scope,
        "scope_ref": session_id if scope == "session" else "",
        "kind": kind,
        "subject": subject,
        "title": title or "记忆条目",
        "content": content,
        "source_type": cand.get("source_type") or "agent_inferred",
        "source_ref": row.get("task_id") or "",
        "importance": cand.get("importance", 0.5),
        # confidence 由 write_gate.apply_gate/classify 按来源唯一分派，入参无效，不传（单一真源）。
    }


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
    return [item_id for item_id in saved if item_id]


def _fetch_row(conn, task_id: str, *, status_override: Optional[str] = None
               ) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT task_id, session_id, user_input, status, task_summary, error_message"
        " FROM chat_tasks WHERE task_id = ?", (task_id,)).fetchone()
    if not row or not (row["user_input"] or row["task_summary"] or row["error_message"]):
        return None
    data = {key: row[key] for key in row.keys()}
    # 收尾点在 chat_tasks 终态落库之前，用运行态终态覆盖，保证成功/失败情景定性准确。
    if status_override:
        data["status"] = status_override
    return data


async def extract_from_task(task_id: str, *, llm_agent=None,
                            status_override: Optional[str] = None) -> List[str]:
    """收尾抽取单入口：规则化必跑，LLM 抽取按开关/可用性追加；返回入库条目 id 列表。"""
    if not task_id or not config_keys.memory_enabled():
        return []
    from app.db.database import db
    try:
        row = await db.atxn("chat", _fetch_row, task_id=task_id,
                            status_override=status_override)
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
