# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-29 小欧 - 新建: 程序记忆一期函数(task_signature/find_similar_tasks/steps_of/
#   render_procedural_block), 对齐程序记忆契约; 只读 chat 库, 零新表, 索引扫描不外溢。
# 2026-11-30 小欧 - 审计整改: 签名匹配由双向包含收紧, 消除短签名对无关任务的误召回。
# 2026-11-30 小欧 - 整改: render_procedural_block 去 conn 取数, 改纯渲染(收 (任务,步骤) 对);
#   取步骤上移至 inject 层, 渲染不再触库, 名实相符; 补 source_refs 全来源。
# 2026-11-30 小欧 - 去透传(KISS-DIRECT): 删除 steps_of 薄封装, 调用方 inject 直接惰性调
#   storage.load_steps_by_task(匹配任务 task_id 为主键非空, 无需空值兜底); 步骤读取单一真源归位。
# 2026-11-30 小欧 - 真实场景整改: 签名保留引号内对象、只夹取独立数字串、路径只认盘符/UNC/根路径/多段;
#   空白全去消除变体漏召回; 检索排除当前任务、只取用户来源的已完成任务、签名严格相等。
# 2026-11-30 小欧 - 整改: 季度归一加 ASCII 词边界, seq1/mq1 不再误删 q1 归一成同一签名;
#   Q1/Q3 报告仍可去季度, 不把标识符内的 q1 当季度。
# 2026-11-30 小欧 - 三期: _extract_tool_steps 提升为公开 extract_tool_steps,
#   供巩固提炼做法模板复用同一「工具名+关键参数」渲染口径, 不另造第二套。
# 2026-11-30 小欧 - 复核修复: 用户来源常量改公开 USER_SOURCE, 供巩固提炼复用同一真源。
# 2026-12-01 opencode - 锚定检索改同会话优先、缺省跨会话召回(会话作排序权重而非硬过滤);
#   task_signature 保留数值以区分不同对象, 仅归一日期/季度/路径, 消除空格写法差异导致的漏召回。

# 2026-12-01 opencode - kind 标识符对齐业界四分: fact→semantic, episode→episodic, procedure→procedural
#   (preference 不变); 派生块 kind 字面量同步, 存量由 db_initializer 一次性迁移。

"""程序记忆（一期）：任务签名归一、锚定检索、步骤提取与程序块渲染。"""
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from app.constants import ChatTaskStatus
from app.services.memory import config_keys
from app.services.memory.models import MemoryBlock, SignatureMatch

logger = logging.getLogger(__name__)

# 保留中文、字母、数字与空白；其余一律视为标点分隔。
_NON_WORD_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff\s]")
# 路径只认盘符起 / UNC / 根路径起 / 两段以上的相对路径，避免 A/B、CI/CD 被误抹。
_PATH_RE = re.compile(r"(?:[a-z]:[\\/]|\\\\|/)\S+|(?:[^\s\\/]+[\\/]){2,}[^\s\\/]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_QUARTER_RE = re.compile(r"(?<![a-z0-9_])q[1-4](?![a-z0-9_])")
_QUOTE_RE = re.compile(r"\"([^\"]*)\"|'([^']*)'|“([^”]*)”|‘([^’]*)’")
USER_SOURCE = "user"  # 与 storage.insert_task 的 creation_source 默认值同源（跨模块共用）

# 工具步骤渲染时取的关键参数键（与工具常见入参对齐，缺失则只渲染工具名）。
_KEY_PARAM_KEYS = ("path", "dest", "command", "query", "url", "file_path", "pattern")
_MAX_PARAM_CHARS = 60
_MAX_PARAM_ITEMS = 3

_PROCEDURAL_PREFIX = "[程序性记忆] 同类历史任务的可复跑步骤（仅供参照，需按当前情况核验）："


def task_signature(user_input: str) -> str:
    """把任务输入归一为签名：去路径/日期/季度，保留数值以区分不同对象（金额、版本等）。

    引号只去掉符号、保留内部对象，避免不同文件被归一成同一签名；保留数值使
    "转账 1000 元"与"转账1000元"归一为同一签名，而与"转账 2000 元"签名不同；
    末尾去全部空白，使"整理报告"与"整理 报告"同签名。纯函数，不读库。
    """
    if not user_input:
        return ""
    s = user_input.lower().strip()
    s = _QUOTE_RE.sub(lambda m: next(g for g in m.groups() if g is not None), s)
    s = _PATH_RE.sub(" ", s)
    s = _DATE_RE.sub(" ", s)
    s = _QUARTER_RE.sub(" ", s)
    s = _NON_WORD_RE.sub(" ", s)
    return "".join(s.split())


def find_similar_tasks(conn, signature: str, *, session_id: str = "",
                       since: str = "", exclude_task_id: str = "",
                       top_k: Optional[int] = None,
                       candidates: Optional[int] = None) -> List[SignatureMatch]:
    """锚定检索同签名历史任务：动态拼 WHERE 走索引 + 有界候选内做内存签名匹配。

    只取用户手动发起的已完成任务，排除当前任务；签名严格相等，
    避免前缀包含把"整理 报告 再删除"误当"整理 报告"的模板。
    """
    if not signature:
        return []
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    _cand = config_keys.signature_candidates() if candidates is None else int(candidates)
    _cand = max(1, min(_cand, config_keys.MEMORY_SIGNATURE_CANDIDATES_HARD_CAP))

    clauses: List[str] = ["creation_source = ?", "status = ?"]
    args: List[Any] = [USER_SOURCE, ChatTaskStatus.COMPLETED.value]
    if since:
        clauses.append("created_at >= ?")
        args.append(since)
    if exclude_task_id:
        clauses.append("task_id <> ?")
        args.append(exclude_task_id)
    where = " WHERE " + " AND ".join(clauses)
    # 同会话优先、缺省允许跨会话召回：会话作排序权重而非硬过滤，长期记忆才能跨会话复用。
    order_sql = "created_at DESC"
    if session_id:
        order_sql = "(session_id = ?) DESC, created_at DESC"
        args.append(session_id)
    sql = (f"SELECT task_id, user_input, created_at FROM chat_tasks{where}"
           f" ORDER BY {order_sql} LIMIT ?")
    args.append(_cand)

    rows = conn.execute(sql, args).fetchall()
    matches: List[SignatureMatch] = []
    for row in rows:
        ui = row["user_input"] or ""
        sig = task_signature(ui)
        if sig == signature:
            matches.append(SignatureMatch(
                task_id=row["task_id"],
                user_input=ui,
                created_at=row["created_at"] or "",
                signature=sig,
            ))
            if len(matches) >= _top_k:
                break
    return matches


def _format_params(params: Dict[str, Any]) -> str:
    parts: List[str] = []
    for key in _KEY_PARAM_KEYS:
        if key in params and params[key] not in (None, ""):
            val = str(params[key]).replace("\n", " ").strip()
            if len(val) > _MAX_PARAM_CHARS:
                val = val[:_MAX_PARAM_CHARS - 3] + "..."
            parts.append(f"{key}={val}")
            if len(parts) >= _MAX_PARAM_ITEMS:
                break
    return ", ".join(parts)


def extract_tool_steps(steps: List[Dict[str, Any]], max_steps: int) -> List[str]:
    """从步骤数组提取「工具名(关键参数)」有序列表，最多 max_steps 条；供注入与提炼复用。"""
    out: List[str] = []
    for step in steps or []:
        if not isinstance(step, dict) or step.get("type") != "action":
            continue
        for tool in (step.get("tools") or []):
            if not isinstance(tool, dict):
                continue
            name = (tool.get("tool") or "").strip()
            if not name:
                continue
            params = tool.get("params") or {}
            rendered = _format_params(params if isinstance(params, dict) else {})
            out.append(f"{name}({rendered})" if rendered else name)
            if len(out) >= max_steps:
                return out
    return out


def render_procedural_block(entries: List[Tuple[SignatureMatch, List[Dict[str, Any]]]], *,
                            top_k: Optional[int] = None,
                            max_steps: Optional[int] = None) -> Optional[MemoryBlock]:
    """把 (任务, 步骤) 对渲染成 [程序性记忆] 块；纯渲染不读库，无可用步骤返回 None。"""
    if not entries:
        return None
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    _max_steps = config_keys.procedural_max_steps() if max_steps is None else int(max_steps)

    body_lines: List[str] = []
    source_lines: List[str] = []
    source_refs: List[str] = []
    first_source_time = ""
    for match, steps in entries[:_top_k]:
        tool_steps = extract_tool_steps(steps, _max_steps)
        if not tool_steps:
            continue
        if not source_refs:
            first_source_time = match.created_at or ""
        body_lines.append(f"任务{match.task_id}：")
        for i, item in enumerate(tool_steps):
            body_lines.append(f"  {i + 1}. {item}")
        date_part = (match.created_at or "")[:10]
        source_lines.append(f"（来源任务 {match.task_id}，{date_part}）")
        source_refs.append(match.task_id)

    if not body_lines:
        return None
    source_line = "\n".join(source_lines)
    text = _PROCEDURAL_PREFIX + "\n" + "\n".join(body_lines) + "\n" + source_line
    return MemoryBlock(
        scope="project",
        kind="procedural",
        text=text,
        source_ref=source_refs[0],
        source_refs=source_refs,
        ref_kind="task",  # 实时派生块来源是 chat_tasks.task_id，非 memory_items.mem_handle
        source_time=first_source_time,
        prefix=_PROCEDURAL_PREFIX + "\n",
        source_line=source_line,
    )
