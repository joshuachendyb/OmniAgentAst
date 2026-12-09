# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-08 小欧 - 新建: multi_edit 批量编辑工具。依 [1]Omni系统Tool编写规范: 结构化列表参数走扁平
#   List[Dict]+json_schema_extra(§2.4), 出口私有 builder 三态复用(§3.2), 错误码取 ERR_*(§3.2.1),
#   helper 只返 raw dict / 计时仅主函数(铁规1/3)。
# 2026-12-09 小欧 - 修正失败计数: detail/hint 的失败项数改用 records 真实计数(failure_count 参数), 不再用截断后 failures 列表长度, 与 metrics.failures 口径一致。
# 2026-12-09 小欧 - 归一化改逐项隔离: 文件级/编辑级结构错误只跳过该项并记入失败表, 仅 files 本身非法才整批失败, 避免一项结构错浪费整批已通过项。
# 2026-12-09 小欧 - edit_index 对齐原始序号: 归一化给干净 edit 带原始 1 基序号 idx, _build_plans 打标用 e["idx"], 不再用清洗后 enumerate 序号, 防剔除后错位。
# 2026-12-09 小欧 - 循环奇点整改(仅 multi_edit, 不动单 edit): old_string 同步 LF 归一防 CRLF 文件多行匹配失败; 三引号拒绝前置到替换前防误报未找到; before/after 空文件文案对齐; new_string 字面 \r 改义注释明示。
# 2026-12-09 小欧 - 出口三态拆分(依 [1] 规范 §3.2.3/§3.2.4/§3.4.2 范本): _build_multi_edit_llm_data 改显式三分支(error 全部失败/warning 部分成功/success 全部成功), 判态移至调用方显式传入, 不再在 builder 内由 success 推导 warning; message 两段组装(第1段三态短语+第2段关键结果), success 态 code/detail 恒空串, warning 态 detail 三源拼接不丢信息。设计说明书 5.5/4.7 旧写法与现行规范不符, 以规范为准。
# 2026-12-09 小欧 - 三态文案整改: error 的 message 只放分类要点不再整段复制 detail; summary 文件数统一为尝试数(error)/已落盘数(success/warning 并明示成功编辑); warning 的未替换处数明示属已成功编辑范围, 与失败项分开计数; error 缺省 hint 改中性重试提示, 不再对内部错误误指参数。
# 2026-12-09 小欧 - 出口承载整改(依 [1] §3.2.3/§3.2.4 与 formatter 已支持类型): data 按分发顺序定形状(success/warning 只带 diff 留 data 不进 llm_data 同单 edit :747-748 命中 #24; error 只带 rows+columns 命中 #5 rows, 同带两键必丢 diff); 失败全表进 status.detail(error 概要+逐条行/warning 逐条行); action.params 补 files 计数摘要供处理对象派生; error 态 metrics 补 files/failures 带 text 计数。
# 2026-12-09 小欧 - 三堂会审整改(全局KISS/10规范, 功能增强不退化): 阶段2逐文件try隔离+原子写(同目录临时文件fsync后os.replace, 失败清理临时文件不留半成品; hook路径备份由execute_with_safety提供, 无hook路径靠原子写保完整); 归一化补总量字节闸门+逐项裁剪记失败+sorted(key=repr)/resolve捕获ValueError+normcase去重; CRLF探测改open().read(8192)且读失败记文件级失败不静默按LF; 阶段1整文件处理下沉to_thread防阻塞事件循环; 失败翻转收敛单一_flip_file_records(异常分支翻转过不再双记); 全无操作判态明示未写盘; error metrics改真实计数; builder分类词显式传参category去冒号反解析+默认metrics补files键; 产物条目改artifact_from_file; _err_data/_fail_lines/_err_metrics提模块级。
# 2026-12-09 小欧 - 闸门复核整改: 删文件数/单文件编辑数/new_string总量三道入参硬闸(入参已被LLM输出长度天然封顶, 裁剪/拒执行白费一次调用, 改为全部执行逐项隔离); 失败表两常量改名MULTI_EDIT_OUTLIMIT_*归输出截断类; 单文件超EDIT_INPUT_MAX_BYTES改警告照常执行不再整文件拒绝, 警告并入plan safety_hint走warning出口。
# 2026-12-09 小欧 - 注册名 multi_edit→MultiEdit(Claude Code 原名): action.tool 同步改; 函数名 multi_edit 不动(内部调用)
"""
F14: multi_edit — 一次调用编辑多个文件的多处内容(逐项隔离部分成功)
"""
import asyncio
import difflib
import os
import time as _time_mod
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.db.models.operation_models import OperationType
from app.logger import logger
from app.tools.context import (
    _current_task_id,
    get_current_hooks_or_noop,
    take_multi_edit_excluded,
    take_multi_edit_pending,
)
from app.tools.file.edit_text_file import (
    anchor_signature_hint,
    apply_replacement,
    check_anchor_overlap,
    count_anchor_matches,
    count_skip_matches,
    is_dangerous_anchor,
    safety_short_old,
    safety_structure_loss,
    safety_wide_replace,
)
from app.tools.file.file_state import (
    check_external_mtime_change_strict,
    record_read,
    record_write,
)
from app.tools.file.file_text_reader import read_file_with_encodings
from app.tools.file.file_write_arbiter import acquire_write, release_write
from app.tools.file.fuzzy_match import fuzzy_find_replace
from app.tools.tool_constants import (
    EDIT_INPUT_MAX_BYTES,  # 与 edit 同一真源(10MB 参考上限), 直接复用不另定义
    EDIT_MODES,  # 与 edit 共用模式枚举单一真源
    EDIT_OUTPARM_LIMIT_SAFETY,  # safety_hint 并入编码回退后的截断上限(同 edit :710)
    ERR_FILE_EDIT_FAILED,  # 公用 edit 单码, 不新增错误码
    MULTI_EDIT_EDIT_KEYS,
    MULTI_EDIT_FILE_KEYS,
    MULTI_EDIT_OUTLIMIT_FAILURES_MAX,
    MULTI_EDIT_OUTLIMIT_REASON_MAX_CHARS,
)
from app.tools.tool_response import build_error, build_success, build_warning
from app.tools.toolhelper.syntax_validator import detect_language, validate_syntax
from app.tools.validate.file_type_checker import check_for_text_tool
from app.utils.artifacts import artifact_from_file, declare_artifacts
from app.utils.path_utils import (
    OpCategory,
    check_path_four_level,
    to_win_long_path,
    validate_path_for_write,
)

# 文件大小参考上限 EDIT_INPUT_MAX_BYTES 由 tool_constants 单一定义并 import（与 edit 同一真源，10MB，超则警告照常执行），本文件不另定义本地常量


def _normalize_files(files: Any) -> Tuple[List[Dict[str, Any]], str, List[str], List[Dict[str, Any]]]:
    """归一化 files -> (干净清单, 整体硬错误文案, 警告列表, 逐项失败记录) — 小欧 2026-12-09 改逐项隔离

    仅 files 本身非法(非 list/空数组)才整批硬错; 文件级结构错跳整文件、编辑级结构错
    跳该条, 各记一条失败记录(edit_index: 文件级 None / 编辑级 1 基), 其余项继续。
    path 不可读时失败记录 path 置空串, reason 内含项序与原始值, 供模型定位修正。"""
    if not isinstance(files, list) or not files:
        return [], "files 必须是非空数组", [], []
    warnings: List[str] = []
    failures: List[Dict[str, Any]] = []

    def _fail_file(_path: str, _reason: str) -> None:
        failures.append({"path": _path, "edit_index": None, "reason": _reason})

    def _fail_edit(_path: str, _idx: int, _reason: str) -> None:
        failures.append({"path": _path, "edit_index": _idx, "reason": _reason})

    normalized: List[Dict[str, Any]] = []
    seen = set()
    for i, fe in enumerate(files):
        if not isinstance(fe, dict):
            _fail_file("", f"第{i + 1}个文件项必须是对象")
            continue
        unknown = set(fe) - MULTI_EDIT_FILE_KEYS
        if unknown:
            _fail_file("", f"第{i + 1}个文件项含未知字段 {sorted(unknown, key=repr)}")
            continue
        p = fe.get("path")
        if not isinstance(p, str) or not p or "\x00" in p:
            _fail_file("", f"第{i + 1}个文件项 path 缺失或非法")
            continue
        try:
            resolved = str(Path(p).resolve())
        except (OSError, ValueError) as _e:
            _fail_file(p, f"第{i + 1}个文件项 path 无法解析: {p} ({_e})")
            continue
        _seen_key = os.path.normcase(resolved)   # Windows 大小写不敏感: A.py/a.py 同文件去重 — 小欧 2026-12-09
        if _seen_key in seen:
            _fail_file(p, f"同一路径重复: {p}（请合并为一个文件项）")
            continue
        seen.add(_seen_key)
        edits = fe.get("edits")
        if not isinstance(edits, list) or not edits:
            _fail_file(p, f"{p}: edits 必须是非空数组")
            continue
        encoding = fe.get("encoding")
        if encoding is not None and not isinstance(encoding, str):
            _fail_file(p, f"{p}: encoding 必须是字符串或省略")
            continue
        clean: List[Dict[str, Any]] = []
        for j, e in enumerate(edits):
            if not isinstance(e, dict):
                _fail_edit(p, j + 1, f"{p}: 第{j + 1}条编辑必须是对象")
                continue
            unknown_e = set(e) - MULTI_EDIT_EDIT_KEYS
            if unknown_e:
                _fail_edit(p, j + 1, f"{p}: 第{j + 1}条编辑含未知字段 {sorted(unknown_e, key=repr)}")
                continue
            old = e.get("old_string")
            if not isinstance(old, str) or not old:
                _fail_edit(p, j + 1, f"{p}: 第{j + 1}条编辑 old_string 必填且非空")
                continue
            new_string = e.get("new_string", "")
            if not isinstance(new_string, str):
                _fail_edit(p, j + 1, f"{p}: 第{j + 1}条编辑 new_string 必须是字符串")
                continue
            # 统一 LF(与解码层 _normalize_newlines 同口径): 文件内容已归一 LF, old/new 须同步归一,
            #   否则 CRLF 文件多行 old_string(含 \r\n)恒匹配失败; new_string 字面孤立 \r 将转 \n(防 \r\r\n, 有意改义) — 小欧 2026-12-09
            old = old.replace("\r\n", "\n").replace("\r", "\n")
            new_string = new_string.replace("\r\n", "\n").replace("\r", "\n")
            ignore_case = e.get("ignore_case", False)
            if not isinstance(ignore_case, bool):
                _fail_edit(p, j + 1, f"{p}: 第{j + 1}条编辑 ignore_case 必须是布尔值")
                continue
            raw_mode = e.get("mode", "once")
            # mode 合法性不在此判: 按逐项隔离原则交 _build_plans 逐条打标, 此处原样保留
            clean.append({
                "idx": j + 1,
                "old_string": old,
                "new_string": new_string,
                "mode": raw_mode,
                "ignore_case": ignore_case,
            })
        if not clean:
            continue
        normalized.append({"path": p, "resolved": resolved,
                           "encoding": encoding, "edits": clean})
    return normalized, "", warnings, failures


def _project_failures(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """非 passed 记录 -> failures 表(统一投影): 条数/单条原因按上限截断, 防批量失败撑爆上下文
    edit_index: edit 级为 1 基序号, 执行前剔除/文件级失败为 None。
    哨兵行计入上限内(最多 MULTI_EDIT_OUTLIMIT_FAILURES_MAX 条含哨兵), 与常量语义一致 — 小欧 2026-12-09"""
    _items = [{"path": _r["path"], "edit_index": _r["edit_index"],
               "reason": str(_r.get("reason") or "")[:MULTI_EDIT_OUTLIMIT_REASON_MAX_CHARS]}
              for _r in records if _r["status"] != "passed"]
    if len(_items) > MULTI_EDIT_OUTLIMIT_FAILURES_MAX:
        _dropped = len(_items) - (MULTI_EDIT_OUTLIMIT_FAILURES_MAX - 1)
        _items = _items[:MULTI_EDIT_OUTLIMIT_FAILURES_MAX - 1]
        _items.append({"path": "", "edit_index": None,
                       "reason": f"其余 {_dropped} 项失败已省略, 请按已列条目逐项修正"})
    return _items


def _flip_file_records(records: List[Dict[str, Any]], path: str, reason: str) -> bool:
    """把该文件已打标 passed 记录全部翻转为 failed(整文件不写), 返回是否翻转过 — 单一真源收敛四处手写翻转 — 小欧 2026-12-09"""
    _flipped = False
    for _r in records:
        if _r["path"] == path and _r["status"] == "passed":
            _r["status"] = "failed"
            _r["reason"] = reason
            _flipped = True
    return _flipped


def _fail_lines(rows: List[Dict[str, Any]]) -> str:
    """失败表 -> 逐条行文本(path#序号: reason), 供 status.detail 承载全表 — 模块级单一真源 — 小欧 2026-12-09"""
    return "；".join(
        f"{_f['path']}#{_f['edit_index']}: {_f['reason']}" if _f.get("edit_index") else f"{_f['path']}: {_f['reason']}"
        for _f in rows)


def _err_data(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """error 态 data 统一形状 {rows, columns}(命中 formatter #5 rows) — 模块级单一真源 — 小欧 2026-12-09"""
    return {"rows": rows, "columns": ["path", "edit_index", "reason"]}


def _err_metrics(failure_count: int, nfiles: int) -> Dict[str, Any]:
    """error 态 metrics: files/failures 两项带 text 说明(真实计数由调用方传) — 模块级单一真源 — 小欧 2026-12-09"""
    return {"files": {"value": nfiles, "text": f"尝试{nfiles}个文件"},
            "failures": {"value": failure_count, "text": f"{failure_count}项失败/剔除"}}


def _build_multi_edit_llm_data(
    exec_code: str, duration_ms: int, file_count: int = 0,
    applied: int = 0, total_matches: int = 0,
    added: int = 0, removed: int = 0,
    detail: str = "", hint: str = "", safety_hint: str = "",
    syntax_warning: str = "", batch_warnings: Optional[List[str]] = None,
    failures: Optional[List[Dict[str, Any]]] = None,
    failure_count: Optional[int] = None,
    metrics: Optional[Dict[str, Any]] = None,
    category: str = "",
) -> Dict[str, Any]:
    """批量 llm_data 三态组装 — 依 [1] 规范 §3.2.3/§3.2.4/§3.4.2 范本(显式三分支, 判态由调用方传入):
    error=全部失败(code=ERR_FILE_EDIT_FAILED, detail 分类详述真因, message 两段: 失败：{分类要点}, 不整段复制 detail);
    warning=部分成功(code="", detail 多源拼接不丢信息, message 两段: 完成但有警告：{关键结果});
    success=全部成功(code/detail 恒空串, message 两段: 成功：{关键结果})。
    file_count 口径: error 为尝试文件数(0 时省略数字), warning/success 为已落盘文件数(summary 明示成功编辑)。
    错误码公用 ERR_FILE_EDIT_FAILED(单码, 同 edit); files 为大型结构化数组, 入参快照省略(同 schedule, 依 §3.2.1)。
    失败计数用 records 真实数(failure_count), 不用截断后 failures 列表长度(超上限截断会少报) — 小欧 2026-12-09
    承载分工(2026-12-09 整改): diff 只进 data["diff"] 不进 llm_data(同单 edit); 失败全表进 status.detail
    (error 由调用方拼首条概要+指针, warning 由本函数拼逐条行); action.params 放 files 计数摘要字符串
    (list/dict 值会被观察行跳过, 字符串才渲染为处理对象); metrics 每项带 text 说明供 LLM/前端读 — 小欧 2026-12-09"""
    _action = {"tool": "MultiEdit", "tool_zh": "批量编辑",
               "params": {"files": f"{file_count}个文件"} if file_count else {}}
    if exec_code == "error":
        # message 第2段只放分类要点(category 由调用方显式传, 不再冒号反解析防盘符/路径冒号截错), 真因全文归 detail 行 — 小欧 2026-12-09
        _cat = category.strip()
        _msg = f"失败：{_cat}，失败明细见错误行" if _cat and _cat != "全部失败（成功0处）" else "失败：全部失败，失败明细见错误行"
        _summary = f"批量编辑{file_count}个文件，失败" if file_count else "批量编辑失败"
        return {
            "summary": _summary,
            "action": _action,
            "status": {"exec_code": "error", "message": _msg,
                       "code": ERR_FILE_EDIT_FAILED,
                       "detail": detail, "hint": hint if hint else "请按错误行逐项修正后重试"},
            "duration_ms": duration_ms,
            "metrics": metrics or {},
        }
    _failures = failures or []
    _fc = failure_count if failure_count is not None else len(_failures)
    _failure_summary = f"失败{_fc}项（成功{applied}处）" if _fc else ""
    _hint_parts = []
    if syntax_warning:
        _hint_parts.append("文件已写入；如需修正语法, 请用 edit 局部修改该处")
    if safety_hint:
        _hint_parts.append(safety_hint)
    if batch_warnings:
        _hint_parts.append("；".join(batch_warnings))
    if _failure_summary:
        _hint_parts.append(_failure_summary)
    _warning_msg = ""
    if total_matches > applied:
        # 此差值只统计已成功编辑的记录(未替换匹配), 与失败项分开计数, 文案明示范围防双重计数 — 小欧 2026-12-09
        _warning_msg = f"已成功编辑中还有{total_matches - applied}处匹配未替换"
        _hint_parts.append("建议使用 mode='all' 一次替换所有匹配")
    _hint = "；".join(_hint_parts) if _hint_parts else ""
    _metrics = metrics or {
        "applied": {"value": applied, "text": f"{applied}/{total_matches}处"},
        "total_matches": {"value": total_matches, "text": f"共{total_matches}处"},
        "added": {"value": added, "text": f"新增{added}行"},
        "removed": {"value": removed, "text": f"删除{removed}行"},
        "files": {"value": file_count, "text": f"{file_count}个文件"},
    }
    if exec_code == "warning":
        # detail 多源拼接(失败概要+逐条行/剩余未修改/语法警告/批次警告), 任一存在不丢信息 — 小欧 2026-12-09
        # 失败逐条行由 failures 表拼(path#序号: reason), 已截断至上限条数, 防 data.rows 在详情段被 1000 字腰斩 — 小欧 2026-12-09
        _batch = "；".join(batch_warnings) if batch_warnings else ""
        _detail = "；".join(x for x in (_failure_summary, _fail_lines(_failures), _warning_msg, syntax_warning, _batch) if x)
        summary = f"成功编辑{file_count}个文件，完成但有警告：替换 {applied}/{total_matches} 处；新增{added}行，删除{removed}行"
        if _warning_msg:
            summary += f"；注意: {_warning_msg}"
        if syntax_warning:
            summary += "；注意: 存在语法错误(已写入)"
        return {
            "summary": summary,
            "action": _action,
            "status": {"exec_code": "warning",
                       "message": f"完成但有警告：替换{applied}/{total_matches}处，失败{_fc}项" if _failures else f"完成但有警告：替换{applied}/{total_matches}处",
                       "code": "", "detail": _detail, "hint": _hint},
            "duration_ms": duration_ms,
            "metrics": _metrics,
        }
    # success 态: code/detail 恒空串(§3.2.3); hint 若非空说明调用方误传警告信号, 降级 warning 不静默吞 — 小欧 2026-12-09
    if _hint:
        return {
            "summary": f"成功编辑{file_count}个文件，完成但有警告：替换 {applied}/{total_matches} 处；新增{added}行，删除{removed}行",
            "action": _action,
            "status": {"exec_code": "warning",
                       "message": f"完成但有警告：替换{applied}/{total_matches}处",
                       "code": "", "detail": _hint, "hint": _hint},
            "duration_ms": duration_ms,
            "metrics": _metrics,
        }
    return {
        "summary": f"成功编辑{file_count}个文件，成功：替换 {applied}/{total_matches} 处；新增{added}行，删除{removed}行",
        "action": _action,
        "status": {"exec_code": "success",
                   "message": f"成功：替换{applied}/{total_matches}处，新增{added}行，删除{removed}行",
                   "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": _metrics,
    }


def _build_one_plan_sync(fe: Dict[str, Any], outcome: Any) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """单文件阶段1同步段(编码处置/逐条编辑/编码预检/语法/diff): 在线程池执行防阻塞事件循环。
    outcome 为已读文件结果(由 async 段 await read_file_with_encodings 取得, 该函数内部已 to_thread 读盘);
    返回 (plan 或 None, records), 不抛异常由调用方兜底 — 小欧 2026-12-09"""
    p = fe["path"]
    records: List[Dict[str, Any]] = []

    def _fail_file(_reason: str) -> None:
        records.append({"path": p, "edit_index": None, "status": "failed", "reason": _reason, "applied": 0, "total_matches": 0})

    long_path = to_win_long_path(Path(p).resolve())
    _has_crlf = False
    try:
        with open(long_path, "rb") as _bf:
            _has_crlf = b"\r\n" in _bf.read(8192)
    except OSError as _e:
        _fail_file(f"文件访问失败: {_e}")
        return None, records
    if outcome.error:
        _fail_file(outcome.error)
        return None, records
    used_enc = outcome.encoding
    _encoding_fallback = ""
    if outcome.lossy and not fe["encoding"]:
        _fail_file(f"文件按 {used_enc} 解码后含无法还原的字节（{outcome.reason or '存在替换符'}）；继续编辑会把替换符写回文件，已中止。请用 encoding 参数指定正确编码后重试")
        return None, records
    if outcome.lossy and fe["encoding"]:
        _encoding_fallback = f"按指定编码 {fe['encoding']} 读取含无法还原的字节，替换符可能随编辑写回文件；请确认内容无误"
    if outcome.suspect:
        _suspect_hint = "编码判定可疑, 内容可能乱码"
        if outcome.reason:
            _suspect_hint = f"{_suspect_hint}（{outcome.reason}）"
        if not fe["encoding"]:
            _suspect_hint = f"{_suspect_hint}；请用 encoding 参数指定正确编码后复核"
        _encoding_fallback = "; ".join(x for x in (_encoding_fallback, _suspect_hint) if x)
    record_read(p, outcome.content)
    result = outcome.content
    applied = 0
    total_matches = 0
    safety_hints: List[str] = []
    for e in fe["edits"]:
        if e["mode"] not in EDIT_MODES:
            records.append({"path": p, "edit_index": e["idx"], "status": "failed", "reason": f"无效mode：'{e['mode']}'，可选值：{', '.join(EDIT_MODES)}", "applied": 0, "total_matches": 0})
            continue
        if e["mode"] in ("before", "after"):
            if e["new_string"] == "":
                records.append({"path": p, "edit_index": e["idx"], "status": "failed", "reason": f"mode={e['mode']} 需要非空 new_string（插入内容不能为空）", "applied": 0, "total_matches": 0})
                continue
            _tm = count_anchor_matches(result, e["old_string"], e["ignore_case"])
            if _tm == 0:
                _reason = "未找到匹配内容：文件为空" if not result.strip() else f"未找到匹配内容：'{e['old_string']}'（mode={e['mode']}）"
                records.append({"path": p, "edit_index": e["idx"], "status": "failed", "reason": _reason, "applied": 0, "total_matches": 0})
                continue
            if _tm > 1:
                records.append({"path": p, "edit_index": e["idx"], "status": "failed", "reason": f"before/after模式要求唯一匹配，old_string在文件中出现{_tm}次，请提供更多上下文以精确定位", "applied": 0, "total_matches": _tm})
                continue
            _overlap = check_anchor_overlap(e["mode"], e["old_string"], e["new_string"])
            if _overlap:
                records.append({"path": p, "edit_index": e["idx"], "status": "failed", "reason": _overlap, "applied": 0, "total_matches": _tm})
                continue
            _ah = anchor_signature_hint(e["old_string"])
            if _ah:
                safety_hints.append(_ah)
        if e["old_string"] == e["new_string"] and e["mode"] in ("once", "all"):
            _skip_total = count_skip_matches(result, e["old_string"], e["mode"])
            total_matches += _skip_total
            records.append({"path": p, "edit_index": e["idx"], "status": "passed", "reason": "", "applied": 0, "total_matches": _skip_total})
            continue
        if e["mode"] == "all" and is_dangerous_anchor(e["old_string"]):
            records.append({"path": p, "edit_index": e["idx"], "status": "failed", "reason": f"拒绝 all 模式对 docstring 边界('{e['old_string']}')的替换——将破坏所有文档字符串。请用 mode='once'+含上下文的精确 old_string 替换目标行", "applied": 0, "total_matches": 0})
            continue
        new_result, count, total = apply_replacement(
            result, e["old_string"], e["new_string"], e["ignore_case"], e["mode"])
        if count == 0 and e["mode"] == "once" and not e["ignore_case"]:
            fuzzy_result, fuzzy_count, fuzzy_total, _ = fuzzy_find_replace(
                result, e["old_string"], e["new_string"])
            if fuzzy_count > 0:
                new_result, count, total = fuzzy_result, fuzzy_count, fuzzy_total
        if count == 0:
            if not result.strip():
                records.append({"path": p, "edit_index": e["idx"], "status": "failed", "reason": "未找到匹配内容：文件为空", "applied": 0, "total_matches": 0})
                continue
            _lines = result.split('\n')
            _reason = f"未找到匹配内容: '{e['old_string']}'。文件共{len(_lines)}行，前15行:\n{'\n'.join(_lines[:15])}"
            if e["mode"] == "once" and e["new_string"] and e["new_string"] in result:
                _reason += "。提示: new_string 在文件中但 old_string 未找到，可能参数填反"
            records.append({"path": p, "edit_index": e["idx"], "status": "failed", "reason": _reason, "applied": 0, "total_matches": total})
            continue
        for _h in (safety_structure_loss(result, new_result), safety_short_old(e["old_string"], e["mode"], total), safety_wide_replace(e["old_string"], e["mode"], total)):
            if _h:
                safety_hints.append(_h)
        applied += count
        total_matches += total
        records.append({"path": p, "edit_index": e["idx"], "status": "passed", "reason": "", "applied": count, "total_matches": total})
        result = new_result
    new_content = result
    write_content = new_content.replace("\n", "\r\n") if _has_crlf else new_content
    try:
        write_content.encode(used_enc)
    except UnicodeEncodeError as ex:
        _reason = f"替换后内容含编码 {used_enc} 不支持的字符: {ex}"
        if not _flip_file_records(records, p, _reason):
            _fail_file(_reason)
        return None, records
    _lang = detect_language(fe["resolved"], write_content)
    syn = validate_syntax(write_content, _lang, fe["resolved"])
    syntax_warning = ""
    if not syn.valid:
        _parts = [syn.error or "语法错误"]
        if syn.suggestion:
            _parts.append(f"建议:{syn.suggestion}")
        syntax_warning = "；".join(_parts)
        logger.warning(f"[multi_edit] 语法警告(照常落盘): {syntax_warning}")
    _sh = "；".join(filter(None, safety_hints))
    _merged_hint = f"{_sh}；{_encoding_fallback}" if (_sh and _encoding_fallback) else (_sh or _encoding_fallback)
    plan = {
        "path": p, "resolved": fe["resolved"], "edits": fe["edits"],
        "new_content": new_content,
        "encoding": used_enc, "long": long_path, "has_crlf": _has_crlf,
        "applied": applied, "total_matches": total_matches,
        "diff": "".join(difflib.unified_diff(
            outcome.content.splitlines(keepends=True),
            new_content.splitlines(keepends=True),
            fromfile=fe["resolved"], tofile=fe["resolved"], n=3)),
        "safety_hint": _merged_hint[:EDIT_OUTPARM_LIMIT_SAFETY],
        "syntax_warning": syntax_warning,
    }
    return plan, records


async def _build_plans(
    normalized: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """阶段1: 纯内存算出每文件新内容, 逐项收集 failures 不中断(文件级跳过整文件/edit级跳过该条)。helper 只返 raw dict(铁规1)

    逐文件 try/except 隔离: 任一未预期异常只否决该文件(记文件级 failure), 不中断整批。
    整文件同步处理下沉线程池(_build_one_plan_sync)防阻塞事件循环; 读文件本身已在
    read_file_with_encodings 内部 to_thread, 本函数只做路径预检+await 读+to_thread 同步段 — 小欧 2026-12-09
    """
    plans: List[Dict[str, Any]] = []
    records: List[Dict[str, Any]] = []   # 逐edit点: {path, edit_index(1基; 文件级为None), status(passed/failed), reason, applied, total_matches}

    def _fail_file(_p: str, _reason: str) -> None:
        """文件级失败: 该文件记一条 failed(edit_index=None), 整文件跳过 — 小欧 2026-12-08"""
        records.append({"path": _p, "edit_index": None, "status": "failed", "reason": _reason, "applied": 0, "total_matches": 0})

    for fe in normalized:
        p = fe["path"]
        try:
            ok, err = check_path_four_level(p, OpCategory.EXISTS)
            if not ok:
                _fail_file(p, err)
                continue
            ft_ok, ft_detail, _ = check_for_text_tool(p, check_content=True)
            if not ft_ok:
                _fail_file(p, ft_detail)
                continue
            _, _, _vpw_warn = validate_path_for_write(p)
            if _vpw_warn:
                logger.warning(f"[multi_edit] {_vpw_warn}")
            long_path = to_win_long_path(Path(p).resolve())
            try:
                size = Path(long_path).stat().st_size
            except OSError as _e:
                _fail_file(p, f"文件访问失败: {_e}")
                continue
            _size_hint = f"文件较大({size}字节, 超过参考上限{EDIT_INPUT_MAX_BYTES}字节), 已照常执行" if size > EDIT_INPUT_MAX_BYTES else ""
            outcome = await read_file_with_encodings(Path(long_path), preferred=fe["encoding"])
            _plan, _recs = await asyncio.to_thread(_build_one_plan_sync, fe, outcome)
            records.extend(_recs)
            if _plan is not None:
                if _size_hint:
                    _plan["safety_hint"] = (_plan["safety_hint"] + "；" if _plan["safety_hint"] else "") + _size_hint
                    _plan["safety_hint"] = _plan["safety_hint"][:EDIT_OUTPARM_LIMIT_SAFETY]
                plans.append(_plan)
        except Exception as _e:
            logger.error(f"[multi_edit] 阶段1文件处理异常: {p}: {_e!r}")
            # 已打标 passed 先翻转为 failed; 翻转过则不再双记文件级(与编码分支同口径, 防失败数虚高) — 小欧 2026-12-09
            if not _flip_file_records(records, p, f"内部错误: {_e}"):
                _fail_file(p, f"内部错误: {_e}")
    return plans, records


def _write_one(plan: Dict[str, Any]) -> bool:
    """单文件原子落盘: 同目录临时文件写满+fsync 后 os.replace 原子替换(失败清理临时文件, 原文件不留半成品)。
    CRLF 还原 + 长路径写入 + record_write。helper 只返 bool(铁规1)
    编码预检已在阶段1 对 write_content 完成(同 _replace_sync :535-539), 此处不再重复预检。— 小欧 2026-12-09"""
    content = plan["new_content"].replace("\n", "\r\n") if plan["has_crlf"] else plan["new_content"]
    _dir = os.path.dirname(plan["long"]) or "."
    _tmp = os.path.join(_dir, f".multi_edit_{uuid.uuid4().hex}.tmp")
    try:
        with open(_tmp, "w", encoding=plan["encoding"], newline="") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(_tmp, plan["long"])
    except Exception:
        try:
            os.unlink(_tmp)
        except OSError:
            pass
        raise
    record_write(plan["path"])
    return True


def _commit_plans(
    plans: List[Dict[str, Any]], records: List[Dict[str, Any]], task_id: str,
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """阶段2: 排序加锁 -> CAS 二次校验 -> 逐文件 hook 写盘(逐项隔离, 单文件失败不中断其余)。
    返回 (已写入路径, records): 冲突/变更/落盘失败把该文件 passed 记录翻转为 failed(回写同一数组)。
    阶段自身异常也不外抛: 未写文件记 failure, 已写文件如实保留(逐项隔离)。"""
    acquired: List[str] = []
    written: List[str] = []

    def _mark_file_failed(_p: Dict[str, Any], _reason: str) -> None:
        _flip_file_records(records, _p["path"], _reason)

    _failed: set = {p["resolved"] for p in plans if p["applied"] == 0}   # 已剔除集: 无成功编辑的计划不写盘(同单edit skipped不落盘), 后续阶段跳过
    try:
        for p in sorted(plans, key=lambda x: x["resolved"]):   # 排序防死锁
            if p["resolved"] in _failed:
                continue
            owner = acquire_write(p["path"], task_id)
            if owner:
                _mark_file_failed(p, f"写入冲突: 正被任务[{owner}]写入")
                _failed.add(p["resolved"])
                continue
            acquired.append(p["path"])
        for p in plans:                                   # CAS 二次校验
            if p["resolved"] in _failed:
                continue
            conflict = check_external_mtime_change_strict(p["path"])
            if conflict:
                _mark_file_failed(p, f"文件已变更: {conflict}")
                _failed.add(p["resolved"])
        hooks = get_current_hooks_or_noop()
        for p in plans:
            if p["resolved"] in _failed:
                continue
            # 逐文件 try 隔离: 任一文件 hook/落盘异常只否决该文件, 不中断其余文件写盘 — 小欧 2026-12-09
            try:
                op_id = hooks.record_operation(
                    task_id=task_id, operation_type=OperationType.MODIFY,
                    destination_path=p["path"], sequence_number=0)
                if op_id:
                    ok, detail = hooks.execute_with_safety(op_id, _write_one, p)
                else:
                    # 复刻 edit 的分支(edit_text_file.py:567-572): DB 不可用时不得因
                    #   execute_with_safety(None, ...) 报 "Operation not found" 而整文件判失败
                    logger.info("[multi_edit] Database unavailable, executing write without recording")
                    try:
                        ok, detail = _write_one(p), None
                    except Exception as _we:
                        ok, detail = False, str(_we)
            except Exception as _we:
                ok, detail = False, str(_we)
            if not ok:
                _mark_file_failed(p, f"写入失败: {detail}")
                continue
            written.append(p["path"])
        return written, records
    except Exception as _e:
        logger.error(f"[multi_edit] 阶段2写盘异常: {_e!r}")
        for p in plans:
            if p["path"] not in written and p["resolved"] not in _failed:
                _mark_file_failed(p, f"写盘阶段内部错误: {_e}")
        return written, records
    finally:
        for path in reversed(acquired):
            release_write(path, task_id)


async def multi_edit(files: List[Dict[str, Any]]) -> Dict[str, Any]:
    """一次编辑多个文件的多处内容; 逐项隔离部分成功(全部成功success/部分成功warning/全部失败failure) — 2026-12-08 小欧"""
    t0 = _time_mod.perf_counter()   # 计时只在主函数(铁规3), 第一行
    # data 形状按 formatter 分发顺序定(冒烟实测): #5 rows(:342) 先于 #24 diff(:411) 命中且只渲染一键,
    #   故 success/warning 只带 diff(失败明细由 status.detail 承载)、error 只带 rows+columns(诊断补充段渲染);
    #   同带两键必丢 diff、detail 写 data.rows 指针会触发补充段键名过滤整表丢失 — 小欧 2026-12-09
    def _fc_of(_recs: List[Dict[str, Any]]) -> int:
        return sum(1 for _r in _recs if _r["status"] != "passed")

    task_id = _current_task_id.get()
    if not task_id:
        return build_error(data=_err_data([]), llm_data=_build_multi_edit_llm_data(
            "error", int((_time_mod.perf_counter() - t0) * 1000),
            detail="当前没有活跃任务ID", hint="系统内部错误，请重试", category="系统错误"))

    records: List[Dict[str, Any]] = [{"path": _e["path"], "edit_index": _e["edit_index"], "status": "excluded", "reason": _e["reason"], "applied": 0, "total_matches": 0} for _e in take_multi_edit_excluded()]   # 执行前剔除项转记录(见 5.6)
    take_multi_edit_pending()   # 丢弃已获批待确认暂存, 防跨调用残留串扰
    try:
        normalized, err, warnings, norm_failures = _normalize_files(files)
    except Exception as _ne:
        # 归一化异常不得裸抛(工具层必须有 llm_data 错误体) — 小欧 2026-12-08 审查修正
        logger.error(f"[multi_edit] 归一化异常: {_ne!r}")
        _rows = _project_failures(records)
        return build_error(data=_err_data(_rows), llm_data=_build_multi_edit_llm_data(
            "error", int((_time_mod.perf_counter() - t0) * 1000),
            len(files) if isinstance(files, list) else 0,
            detail=f"参数错误: {_ne}", hint="请检查 files 数组结构与字段类型后重试",
            metrics=_err_metrics(_fc_of(records), len(files) if isinstance(files, list) else 0), category="参数错误"))
    # 逐项归一化失败并入 records(与执行前剔除同表): 文件级/编辑级结构错只跳该项, 不整批停 — 小欧 2026-12-09
    records += [{"path": _f["path"], "edit_index": _f["edit_index"], "status": "failed",
                 "reason": _f["reason"], "applied": 0, "total_matches": 0} for _f in norm_failures]
    # 全部路径被执行前安全检查剔除(files 剩空数组): 真实原因是路径被拒,
    # 不得误报"参数错误"误导模型改参数结构 — 走全部失败分支, detail 指向被拒原因
    if err and isinstance(files, list) and not files and records:
        _failures = _project_failures(records)
        _nfiles = len({r["path"] for r in records if r["path"]})
        return build_error(data=_err_data(_failures), llm_data=_build_multi_edit_llm_data(
            "error", int((_time_mod.perf_counter() - t0) * 1000),
            _nfiles,
            detail=f"全部失败（成功0处）: 全部路径被执行前安全检查剔除；{_fail_lines(_failures)}",
            hint="请按错误行逐项修正路径或授权后重试",
            metrics=_err_metrics(_fc_of(records), _nfiles), category="全部失败（成功0处）"))
    if err:
        _reason = f"参数错误: {err}"
        _failures = _project_failures(records)
        _rows = _failures + [{"path": "", "edit_index": None, "reason": _reason}]
        return build_error(data=_err_data(_rows), llm_data=_build_multi_edit_llm_data(
            "error", int((_time_mod.perf_counter() - t0) * 1000),
            len(files) if isinstance(files, list) else 0,
            detail=_reason, hint="请检查 files 数组结构与字段类型后重试",
            metrics=_err_metrics(_fc_of(records) + 1, len(files) if isinstance(files, list) else 0), category="参数错误"))
    if not normalized:
        # 全部项结构非法(无一可执行): 走全部失败分支, 逐项原因在 rows 表, 不误报参数结构错 — 小欧 2026-12-09
        _failures = _project_failures(records)
        return build_error(data=_err_data(_failures), llm_data=_build_multi_edit_llm_data(
            "error", int((_time_mod.perf_counter() - t0) * 1000),
            len(files) if isinstance(files, list) else 0,
            detail=f"全部失败（成功0处）: {_failures[0]['reason'] if _failures else '无可执行编辑'}；{_fail_lines(_failures)}",
            hint="请按错误行逐项修正参数结构后重试",
            metrics=_err_metrics(_fc_of(records), len(files) if isinstance(files, list) else 0), category="全部失败（成功0处）"))

    plans: List[Dict[str, Any]] = []
    written: List[str] = []
    try:
        plans, plan_records = await _build_plans(normalized)
        records += plan_records
        failures = _project_failures(records)
        if not plans:
            _detail = f"全部失败（成功0处）: {failures[0]['reason'] if failures else '无可执行编辑'}；{_fail_lines(failures)}"
            return build_error(data=_err_data(failures), llm_data=_build_multi_edit_llm_data(
                "error", int((_time_mod.perf_counter() - t0) * 1000),
                len(files) if isinstance(files, list) else 0,
                detail=_detail, hint="请按错误行逐项修正后重试",
                metrics=_err_metrics(_fc_of(records), len(files) if isinstance(files, list) else 0), category="全部失败（成功0处）"))

        written, records = await asyncio.to_thread(_commit_plans, plans, records, task_id)   # 写盘结果回写 records
        failures = _project_failures(records)
        if not written and failures:
            # 全部失败(无一文件成功落盘): data.rows 全表 + detail 概要+逐条行(见 4.7 特殊三态)
            return build_error(data=_err_data(failures), llm_data=_build_multi_edit_llm_data(
                "error", int((_time_mod.perf_counter() - t0) * 1000),
                len(files) if isinstance(files, list) else 0,
                detail=f"全部失败（成功0处）: {failures[0]['reason']}；{_fail_lines(failures)}",
                hint="请按错误行逐项修正后重试；已写入文件有回收站备份",
                metrics=_err_metrics(_fc_of(records), len(files) if isinstance(files, list) else 0), category="全部失败（成功0处）"))

        # success/warning 的 data 只带 diff(同单 edit data["diff"] 口径, 命中 #24 行×列渲染):
        #   只收 applied>0 且已落盘文件的 diff 按文件分段拼接; 逐文件 applied/total_matches 已在
        #   llm_data.metrics 汇总承载; 失败明细由 status.detail 逐条行承载, 不再单列 results/rows — 小欧 2026-12-09
        _diff_parts = [f"── {p['path']} ──\n{p['diff']}" for p in plans if p["applied"] > 0 and p["path"] in written]
        data: Dict[str, Any] = {"diff": "\n".join(_diff_parts)}
        _applied_total = sum(_r["applied"] for _r in records if _r["status"] == "passed")   # 单一真源: 从记录数组汇总
        _total_matches = sum(_r["total_matches"] for _r in records if _r["status"] == "passed")
        # 全无操作(全部 old==new 跳过, 无文件落盘): 不误报成功, 明示未写盘走 warning(同单 edit skipped 语义) — 小欧 2026-12-09
        if not written and _applied_total == 0 and not failures:
            return build_warning(data={}, llm_data=_build_multi_edit_llm_data(
                "warning", int((_time_mod.perf_counter() - t0) * 1000), 0,
                applied=0, total_matches=_total_matches,
                detail="全部编辑为无操作跳过，无文件被修改",
                hint="文件内容未发生变化；如需修改请提供与原文不同的 new_string",
                metrics={"files": {"value": 0, "text": "0个文件被修改"},
                         "total_matches": {"value": _total_matches, "text": f"共{_total_matches}处"}}))
        # added/removed 只统计真正落盘的文件(与 applied 口径一致, 不得算入写失败的编辑)
        _written_set = set(written)
        _added = sum(1 for p in plans if p["path"] in _written_set for _ln in p["diff"].splitlines()
                     if _ln.startswith("+") and not _ln.startswith("+++"))
        _removed = sum(1 for p in plans if p["path"] in _written_set for _ln in p["diff"].splitlines()
                       if _ln.startswith("-") and not _ln.startswith("---"))
        _failure_count = sum(1 for _r in records if _r["status"] != "passed")
        metrics = {
            "applied": {"value": _applied_total, "text": f"{_applied_total}/{_total_matches}处"},
            "total_matches": {"value": _total_matches, "text": f"共{_total_matches}处"},
            "added": {"value": _added, "text": f"新增{_added}行"},
            "removed": {"value": _removed, "text": f"删除{_removed}行"},
            "files": {"value": len(written), "text": f"{len(written)}个文件"},
        }
        if _failure_count:
            metrics["failures"] = {"value": _failure_count, "text": f"{_failure_count}项失败/剔除"}
        # 聚合后按上限再截断一次: 单文件各自截过, 但 20 文件聚合仍可数倍超长, hint 超长无益
        syntax_agg = "；".join(f"{p['path']}: {p['syntax_warning']}" for p in plans if p["path"] in _written_set and p["syntax_warning"])[:EDIT_OUTPARM_LIMIT_SAFETY]
        safety_agg = "；".join(f"{p['path']}: {p['safety_hint']}" for p in plans if p["path"] in _written_set and p["safety_hint"])[:EDIT_OUTPARM_LIMIT_SAFETY]
        # 判态在调用方(依 [1] §3.4.2 范本): 有任一警告信号即 warning(部分成功), 否则 success(全部成功); error 已在上方全灭分支返回 — 小欧 2026-12-09
        _is_warning = bool(failures or warnings or safety_agg or syntax_agg or _total_matches > _applied_total)
        llm_data = _build_multi_edit_llm_data(
            "warning" if _is_warning else "success", int((_time_mod.perf_counter() - t0) * 1000), len(written),
            applied=_applied_total, total_matches=_total_matches,
            added=_added, removed=_removed, safety_hint=safety_agg,
            syntax_warning=syntax_agg, batch_warnings=warnings, failures=failures,
            failure_count=_failure_count, metrics=metrics)
        # 多条目用 declare_artifacts 基座入口(规范 §3.3.2), 条目由 artifact_from_file 规范化(禁手搓 dict) — 小欧 2026-12-09
        other_data = declare_artifacts({}, [
            artifact_from_file(p["path"])
            for p in plans if p["path"] in _written_set   # 只声明已落盘文件为产物(同单edit成功后声明口径)
        ])
        if llm_data["status"]["exec_code"] == "warning":
            return build_warning(data=data, llm_data=llm_data, other_data=other_data)
        return build_success(data=data, llm_data=llm_data, other_data=other_data)
    except Exception as _e:
        # 主链路兜底: helper/聚合异常不得裸抛(工具层必须有 llm_data 错误体); 已写文件如实保留
        logger.error(f"[multi_edit] 主流程异常: {_e!r}")
        return build_error(data=_err_data([]), llm_data=_build_multi_edit_llm_data(
            "error", int((_time_mod.perf_counter() - t0) * 1000),
            len(files) if isinstance(files, list) else 0,
            detail=f"内部错误: {_e!r}",
            hint="请重试；若持续失败请缩小 files 范围",
            metrics=_err_metrics(_fc_of(records), len(files) if isinstance(files, list) else 0), category="内部错误"))


__all__ = ["multi_edit"]
