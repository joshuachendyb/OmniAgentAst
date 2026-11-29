# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-29 小欧 - 新建: 程序记忆一期函数(task_signature/find_similar_tasks/steps_of/
#   render_procedural_block), 对齐 [63] 7.1.3; 只读 chat 库, 零新表, 索引扫描不外溢。
"""程序记忆（一期）：任务签名归一、锚定检索、步骤提取与程序块渲染。"""
import logging
import re
from typing import Any, Dict, List, Optional

from app.services.memory import config_keys
from app.services.memory.models import MemoryBlock, SignatureMatch

logger = logging.getLogger(__name__)

# 保留中文、字母、数字与空白；其余一律视为标点分隔。
_NON_WORD_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff\s]")
_PATH_RE = re.compile(r"\S*[\\/]\S*")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_QUARTER_RE = re.compile(r"q[1-4]")
_DIGITS_RE = re.compile(r"\d+")

# 工具步骤渲染时取的关键参数键（与工具常见入参对齐，缺失则只渲染工具名）。
_KEY_PARAM_KEYS = ("path", "dest", "command", "query", "url", "file_path", "pattern")
_MAX_PARAM_CHARS = 60
_MAX_PARAM_ITEMS = 3

_PROCEDURAL_PREFIX = "[程序性记忆] 同类历史任务的可复跑步骤（仅供参照，需按当前情况核验）："


def task_signature(user_input: str) -> str:
    """把任务输入归一为签名：去变量值（路径/日期/季度/数字/引号内），保动作与对象 — [63] 7.1.3。

    纯函数，不读库、不调 LLM、不 import agent 层；空签名返回 ""。
    """
    if not user_input:
        return ""
    s = user_input.lower().strip()
    # 去引号内内容（成对单/双引号与中英文引号）
    s = re.sub(r"\"[^\"]*\"|'[^']*'|“[^”]*”|‘[^’]*’", " ", s)
    # 去路径串、日期、季度、纯数字
    s = _PATH_RE.sub(" ", s)
    s = _DATE_RE.sub(" ", s)
    s = _QUARTER_RE.sub(" ", s)
    s = _DIGITS_RE.sub(" ", s)
    # 去标点，仅留中文/字母/数字/空白
    s = _NON_WORD_RE.sub(" ", s)
    # 折叠连续空白
    return " ".join(s.split())


def find_similar_tasks(conn, signature: str, *, session_id: str = "",
                       since: str = "", top_k: Optional[int] = None,
                       candidates: Optional[int] = None) -> List[SignatureMatch]:
    """锚定检索同签名历史任务：动态拼 WHERE 走索引 + 有界候选内做内存签名匹配。

    - 禁止 LIKE 全表扫描；candidates 夹到硬上限 50；
    - session_id / since 为空则不加对应条件（由调用方决定时间窗）；
    - 在已收敛候选集内按签名相等或包含匹配，created_at 倒序取前 top_k。
    """
    if not signature:
        return []
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    _cand = config_keys.signature_candidates() if candidates is None else int(candidates)
    _cand = max(1, min(_cand, config_keys.MEMORY_SIGNATURE_CANDIDATES_HARD_CAP))

    clauses: List[str] = []
    args: List[Any] = []
    if session_id:
        clauses.append("session_id = ?")
        args.append(session_id)
    if since:
        clauses.append("created_at >= ?")
        args.append(since)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = f"SELECT task_id, user_input, created_at FROM chat_tasks{where} ORDER BY created_at DESC LIMIT ?"
    args.append(_cand)

    rows = conn.execute(sql, args).fetchall()
    matches: List[SignatureMatch] = []
    for row in rows:
        ui = row["user_input"] or ""
        sig = task_signature(ui)
        if not sig:
            continue
        if sig == signature or signature in sig or sig in signature:
            matches.append(SignatureMatch(
                task_id=row["task_id"],
                user_input=ui,
                created_at=row["created_at"] or "",
                signature=sig,
            ))
            if len(matches) >= _top_k:
                break
    return matches


def steps_of(conn, task_id: str) -> List[Dict[str, Any]]:
    """按 task_id 读全部步骤（升序），复用 storage.load_steps_by_task 走 idx_steps_task。"""
    if not task_id:
        return []
    from app.services.chat.storage import load_steps_by_task
    return load_steps_by_task(conn, task_id)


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


def _extract_tool_steps(steps: List[Dict[str, Any]], max_steps: int) -> List[str]:
    """从步骤数组提取「工具名(关键参数)」有序列表，最多 max_steps 条。"""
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


def render_procedural_block(conn, matches: List[SignatureMatch], *,
                            top_k: Optional[int] = None,
                            max_steps: Optional[int] = None) -> Optional[MemoryBlock]:
    """把命中的历史任务步骤渲染成 [程序性记忆] 块；无可用步骤返回 None。"""
    if not matches:
        return None
    _top_k = config_keys.top_k() if top_k is None else int(top_k)
    _max_steps = config_keys.procedural_max_steps() if max_steps is None else int(max_steps)

    body_lines: List[str] = []
    source_lines: List[str] = []
    for match in matches[:_top_k]:
        try:
            steps = steps_of(conn, match.task_id)
        except Exception as e:  # noqa: BLE001 - 单任务读取失败不影响其它任务
            logger.warning(f"[memory] 读取任务步骤失败(task={match.task_id}): {type(e).__name__}: {e!r}")
            continue
        tool_steps = _extract_tool_steps(steps, _max_steps)
        if not tool_steps:
            continue
        body_lines.append(f"任务{match.task_id}：")
        for i, item in enumerate(tool_steps):
            body_lines.append(f"  {i + 1}. {item}")
        date_part = (match.created_at or "")[:10]
        source_lines.append(f"（来源任务 {match.task_id}，{date_part}）")

    if not body_lines:
        return None
    source_line = "\n".join(source_lines)
    text = _PROCEDURAL_PREFIX + "\n" + "\n".join(body_lines) + "\n" + source_line
    return MemoryBlock(
        scope="project",
        kind="procedure",
        text=text,
        source_ref=matches[0].task_id,
        source_time=matches[0].created_at,
        prefix=_PROCEDURAL_PREFIX + "\n",
        source_line=source_line,
    )
