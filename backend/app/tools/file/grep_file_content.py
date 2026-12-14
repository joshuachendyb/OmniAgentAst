
# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
# 编辑历史:
# 2026-07-14 - 小沈 - grep搜索结果上限改用OBS_MAX_DISPLAY_ITEMS，区分"超时"与"达上限"两种截断
# 2026-07-18 - 小沈 - 灰区后缀跳过逻辑改为内容级探测(复用_detect_binary_content),修复日志轮转文件.log.1/.2被误判二进制跳过
# 2026-07-20 - 小欧 - 去噪去重 refactor:
#   1. 删 pattern 长度校验
#   2. 删匹配条数上限 head_limit/达上限标记
#   3. 工具返回全部匹配交显示域行×列
#   4. context 仅校验非负
#   5. 跳过目录名单改用公用 SKIP_DIRS
#   6. 文件读取走默认不限制大小
# 2026-07-23 - 小欧 - 新增 Tool 层输出截断
#    matches 超 GREP_OUTLIMIT_MATCHES_MAX=2000 截断 + data._truncated=True
#    单条 content/before/after 字符串超 GREP_OUTLIMIT_MATCH_CONTENT_CHARS=2000 尾部截断
#    total_matches 同步更新, 使 llm_data.summary 与实际 data 一致
#    formatter #9 传递 data 参数以读取 _truncated 标记
# 2026-07-23 - 小欧 - 输出截断第二轮增强: total_files 从截断结果重算
#    _apply_grep_outlim 返回 _real_files, GrepSyncResult 用真实值重建
#    summary.total_files 与实际匹配文件数一致, 避免误导 LLM 搜索范围判断
# 2026-08-07 - 小欧 - P06优化: 返回前过滤已被删除/重命名的文件(_apply_grep_outlim后最终结果上做, 条件重建GrepSyncResult重算files/matches, 避免双重重建) | py_compile ✓
# 2026-08-13 - 小欧 - A5职责拆分: hint_* 错误提示函数/导入源改 app.tools.toolhelper.error_hints
# 2026-08-21 - 小欧 - 删除根目录级搜索拒绝护栏。根目录(含文件系统根/或受控根)递归搜索技术上无禁止理由;
#    真实工具(grep -r /、rg /、findstr /s C:\)均允许从根搜索。grep内部已有 deadline 截断(TOOL_TIMEOUTS["grep"]=120s,
#    见_grep_files_sync)与 Tool 层输出截断(_apply_grep_outlim)兜底, 不会无限卡死, 故移除先前"想当然"的拒绝政策。
# 2026-10-12 小欧 - tool_zh改短名词: 内容搜索→搜内容
# 2026-10-16 - 小欧 - tool去检查化: 删 validate_path 合法性检查(归 路径安全层); 文件/目录分支是执行路由, 保留。
# 2026-10-17 小欧 - 接入 path_utils.check_path_four_level 四级合法性总入口(读类用 EXISTS)
# 2026-10-26 - 小欧 - grep matched 字段截断: 正则匹配原文超 GREP_OUTLIMIT_MATCHED_CHARS=500 尾部截断
#    修复 observation 帧因 matched 含 5.3MB 单行 JSON(.pytest_cache/conv_hist) 导致 SSE 单帧超 8MB 前端判帧损坏断连
#    同时 GREP_OUTLIMIT_MATCH_CONTENT_CHARS 2000→1000(content/before/after 同宽收窄, 与 display 行宽 OBS_GREP_MAX_ROW_CHARS=150 更协调)
# 2026-11-13 商量 - glob 支持花括号多扩展名: fnmatch 不认 {a,b}(shell 展开特性), LLM 常写
#   "*.{py,ts,tsx}" 表达多扩展名过滤, 原实现直接匹配必然 0 命中(表现为"明明有文件却搜不到"且无报错)。
#   改走单源 expand_braces 展开后任一模式命中即算命中(保持 fnmatch 原有大小写语义不变)。
# 2026-11-14 - 小欧 - 修单文件内正则灾难回溯导致的整服务假死(8100事故): deadline 原只在文件间(os.walk循环)
#   检查, re 引擎 finditer 对 (a|a)* 类回溯无超时保护且不可打断(实证: 单行回溯50.9s+, tool-sync线程卡死
#   20+分钟, HTTP全部无响应)。修法两层兜底: ①匹配引擎 re→regex 库(已装, 语法兼容, 对回溯有优化且支持
#   timeout, 每次finditer传 GREP_INPUT_MATCH_TIMEOUT_SECONDS=5s, 超时置 _deadline_exceeded 截止);
#   ②_search_one_file 逐行检查 deadline(防海量行慢循环)。超时走既有 truncated/warning 收口, 不新增分支。
# 2026-11-14 - 小欧 - 第二批治理(不设限制也能正常工作): ①safe_read_lines 流式化(头64KB采样探测编码+
#   逐行 yield, 内存 O(行), G级 log 可查; context>0 时才物化为列表供随机访问) ②删 _REDOS_PATTERNS
#   静态检测死代码(2条规则既漏报又误报, regex+timeout 已是真兜底, 超时收口唯一化)。
# 2026-11-15 小欧 - 匹配引擎换 regex 库(支持单次 finditer 超时), 每次匹配传
#   GREP_INPUT_MATCH_TIMEOUT_SECONDS=5s, 逐行检查 deadline; 超时走既有 truncated/warning 收口 — 小欧-2026-11-15
# 2026-12-05 小欧 - 读取改走编码判定单源: 采样边界回退完整 UTF-8 字符, 可疑文件聚合为 warning 显性上抛
# 2026-12-06 00:52 小欧 - 正文替换符超阈值纳入 suspect_files, 覆盖采样外内容损坏的静默盲区
# 2026-12-06 小欧 - 读不了的文件(safe_read_lines 返回 error)不再静默跳过: 收进 unreadable_files
#   并在 llm_data.warning 显性列出(旧实现 return 无声, 用户以为"没有匹配"其实是没读成)。
# 2026-12-09 23:42 小欧 - 三修(全仓404可疑拆解驱动): ①无后缀/未知后缀统一内容级二进制探测(is_binary_file纯扩展名对无后缀恒False, ruff缓存哈希文件曾逃逸误报编码可疑); ②正文替换符分桶 replacement_files(判定干净且整体strict可解码者=正文字面损坏, 更换encoding无用; 采样外真损坏仍入suspect_files); ③遍历剪枝改走 is_skip_dir(精确名单+改名venv前缀) — 小欧-2026-12-09
# 2026-12-14 小欧 - 路由注释同步(北京老陈令): _format_matches 新增 truncated_reason 参数随附渲染 — 小欧-2026-12-14
"""
F7: grep_file_content — 搜索文件内容

从file_tools.py拆分而来 — 小欧 2026-06-22
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - 补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics

import asyncio
import codecs
import fnmatch as fnm
import os
import time as _time_mod
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional

import regex as _regex_mod  # 2026-11-14 小欧 - 匹配引擎换regex库: 支持timeout防灾难回溯(事故根因), 语法兼容re

from app.tools.file.file_text_reader import safe_read_lines
from app.tools.tool_constants import (
    BINARY_EXTENSIONS,
    ERR_FILE_CONTENT_SEARCH_FAILED,
    GREP_INPUT_MATCH_TIMEOUT_SECONDS,
    GREP_OUTLIMIT_MATCH_CONTENT_CHARS,
    GREP_OUTLIMIT_MATCHED_CHARS,
    GREP_OUTLIMIT_MATCHES_MAX,
    TOOL_TIMEOUTS,
    is_skip_dir,
)
from app.tools.tool_response import build_error, build_success, build_warning
from app.tools.toolhelper.error_hints import hint_for_read_error
from app.tools.validate.file_type_checker import (
    TEXT_EXTENSIONS,
    _detect_binary_content,
)
from app.utils.glob_pattern import expand_braces  # 2026-11-13 商量 - 花括号展开(单源)
from app.utils.path_utils import (  # 2026-10-17 小欧 - 路径四级合法性总入口
    OpCategory,
    check_path_four_level,
)


class GrepSyncResult(NamedTuple):
    """_grep_files_sync 返回值 — 小沈 2026-07-05 — 小欧 2026-07-07 加truncated_by_deadline — 小欧 2026-12-06 加suspect_files/unreadable_files — 小欧 2026-12-09 加replacement_files(正文字面替换符, 与编码可疑分桶)"""
    results: List[Dict]
    total_files: int
    total_matches: int
    truncated: bool
    truncated_by_deadline: bool
    skipped_binaries: List[str]
    suspect_files: List[str]
    replacement_files: List[str]  # 判定干净且整体strict可解码、正文含字面替换符的文件 — 小欧 2026-12-09
    unreadable_files: List[str]  # 读不了的文件(权限/占用/编码不支持), 必须显性列出 — 小欧 2026-12-06


def _build_grep_file_content_llm_data(
    exec_code: str, duration_ms: int,
    pattern: str = "", path: str = "",
    total_files: int = 0, total_matches: int = 0,
    truncated: bool = False, detail: str = "", hint: str = "",
    user_glob: Optional[str] = None, user_ignore_case: Optional[bool] = None,
    truncated_by_deadline: bool = False,
    user_context: Optional[int] = None,
    suspect_files: Optional[List[str]] = None,
    replacement_files: Optional[List[str]] = None,
    unreadable_files: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """grep_file_content的llm_data构建函数 — 小健 2026-06-21 — 小欧 2026-06-22 — 小健 2026-06-23 添加结果数量限制提示 — 小欧 2026-07-07 超时秒数 — 小欧 2026-12-06 加可疑/不可读文件告警 — 小欧 2026-12-09 加正文替换符分桶告警"""
    _timeout_sec = TOOL_TIMEOUTS.get("grep", TOOL_TIMEOUTS["default"])
    _act_params = {"pattern": pattern, "path": path}
    if user_glob:
        _act_params["glob"] = user_glob
    if user_ignore_case is not None:
        _act_params["ignore_case"] = user_ignore_case
    if user_context:
        _act_params["context"] = user_context

    if exec_code == "error":
        return {
            "summary": f"搜内容{{{pattern}}}，失败",
            "action": {"tool": "grep", "tool_zh": "搜内容", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": ERR_FILE_CONTENT_SEARCH_FAILED, "detail": detail, "hint": hint if hint else "请检查搜索路径和搜索模式"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    if exec_code == "warning":
        _detail_parts = []
        _hint_parts = []
        summary_suffix = ""
        if truncated:
            _timeout_suffix = f"，超时({_timeout_sec}秒)" if truncated_by_deadline else ""
            summary_suffix += f"（结果被截断，可能不完整）{_timeout_suffix}"
            if truncated_by_deadline:
                _detail_parts.append(f"搜索超时（{_timeout_sec}秒）")
                _hint_parts.append(f"搜索超时（{_timeout_sec}秒），可缩小搜索范围或增加超时时间")
            _detail_parts.append("仅返回部分结果")
        if suspect_files:
            summary_suffix += f"（{len(suspect_files)}个文件编码判定可疑，内容可能乱码）"
            _detail_parts.append(f"编码判定可疑文件: {', '.join(suspect_files[:3])}")
            _hint_parts.append("可疑文件内容可能乱码, 请用 read 工具指定 encoding 参数复核")
        if replacement_files:
            summary_suffix += f"（{len(replacement_files)}个文件正文含替换符）"
            _detail_parts.append(f"正文含替换符的文件: {', '.join(replacement_files[:3])}")
            _hint_parts.append("正文替换符已写入文件内容, 更换 encoding 无法修复, 请按原文损坏处理")
        if unreadable_files:
            summary_suffix += f"（{len(unreadable_files)}个文件无法读取，未参与搜索）"
            _detail_parts.append(f"无法读取的文件: {', '.join(unreadable_files[:3])}")
            _hint_parts.append("无法读取的文件请检查权限/占用情况, 或先用 read 工具确认可读")
        warning_detail = "，".join(_detail_parts)
        warning_hint = "；".join(_hint_parts)
        return {
            "summary": f"搜内容{{{pattern}}}，成功：{total_files}个文件{total_matches}行匹配{summary_suffix}",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(搜内容), 去",提示说明" — 小欧-2026-10-14
            "action": {"tool": "grep", "tool_zh": "搜内容", "params": _act_params},
            "status": {"exec_code": "warning", "message": "完成但有警告：结果被截断，可能不完整" if truncated else "完成但有警告：结果可能不完整", "code": "", "detail": warning_detail, "hint": warning_hint},
            "duration_ms": duration_ms,
            "metrics": {
                "total_files": {"value": total_files, "text": f"{total_files}个文件"},
                "total_matches": {"value": total_matches, "text": f"{total_matches}行"},
            },
        }
    return {
        "summary": f"搜内容{{{pattern}}}，成功：{total_files}个文件{total_matches}行匹配",
        "action": {"tool": "grep", "tool_zh": "搜内容", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：{total_files}个文件{total_matches}行匹配", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {
            "total_files": {"value": total_files, "text": f"{total_files}个文件"},
            "total_matches": {"value": total_matches, "text": f"{total_matches}行"},
        },
    }


def _strict_decodable(fpath: Path, encoding: str) -> bool:
    """文件能否按判定编码整体严格解码(流式分块, 只在正文替换符跨阈值时调用一次) — 小欧 2026-12-09

    用于区分两种替换符来源: 整体可严格解码 → 正文里写着字面替换符(内容损坏);
    不可严格解码 → 采样外存在判定编码解不动的字节(编码可疑)。编码不存在/读失败按不可解码处理。
    """
    try:
        decoder = codecs.getincrementaldecoder(encoding)()
    except LookupError:
        return False
    try:
        with open(fpath, "rb") as fh:
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    break
                decoder.decode(chunk)
        decoder.decode(b"", final=True)
    except (UnicodeDecodeError, OSError):
        return False
    return True


def _grep_files_sync(
    path: Path,
    regex: _regex_mod.Pattern,
    glob_filter: Optional[str],
    deadline: float,
    context: int = 0,
) -> GrepSyncResult:
    """同步搜索文件内容 — 小欧 2026-06-22 — 小健 2026-06-24 增加二进制文件检测和提示 — 小沈 2026-07-05 接收已编译regex — 小欧 2026-07-11 支持context上下文行 — 小欧 2026-07-20 去 output_mode/only_files(默认content返回带file路径),支持单文件与目录"""
    results = []
    total_matches = 0
    total_files = 0
    skipped_binary_files = []  # 记录跳过的二进制文件
    suspect_files = []  # 编码判定可疑的文件, 收口时显性告知用户
    replacement_files = []  # 正文含字面替换符(判定干净且整体严格可解码), 与编码可疑分桶 — 小欧 2026-12-09
    unreadable_files = []  # 读不了的文件(权限/占用/编码不支持), 收口时显性列出 — 小欧 2026-12-06
    _deadline_exceeded = False
    # 2026-11-13 商量 - glob 花括号展开(单源 expand_braces): fnmatch 不认 {a,b}, LLM 常写
    #   "*.{py,ts,tsx}" 表达多扩展名过滤, 直接匹配必然 0 命中(表现为"明明有文件却搜不到")。
    #   展开一次, 遍历时任一模式命中即算命中(保持 fnmatch 原有大小写语义不变)。
    glob_patterns = expand_braces(glob_filter) if glob_filter else None

    def _search_one_file(fpath: Path) -> None:
        # 2026-11-14 小欧 - 单文件内也可超限截止: deadline 原只在文件间检查,
        #   单行灾难性回溯正则(finditer)会无限旋转拖死事件循环(8100假死事故根因), 逐行检查兜底。
        nonlocal total_matches, total_files, _deadline_exceeded
        # 检查是否为二进制文件 — 小健 2026-06-24 — 小欧 2026-06-24 扩展名已知直接跳过，未知才读内容
        # — 小欧 2026-07-12 灰区后缀与无后缀二进制也计入skipped_binary_files,消除静默跳过无提示
        suffix = fpath.suffix.lower()
        if suffix in BINARY_EXTENSIONS:
            skipped_binary_files.append(str(fpath))
            return
        # 无后缀/未知/灰区后缀:统一内容级探测是否二进制(覆盖日志轮转 .log.1 与无后缀缓存哈希文件;
        # 旧实现对无后缀只查纯扩展名的 is_binary_file 恒False, 无后缀二进制曾逃逸被误报编码可疑) — 小欧 2026-12-09
        if not suffix or suffix not in TEXT_EXTENSIONS:
            is_bin, _ = _detect_binary_content(fpath)
            if is_bin:
                skipped_binary_files.append(str(fpath))
                return

        _read = safe_read_lines(fpath)
        if _read.lines is None:
            # 2026-12-06 小欧 - 读不了的文件不再静默跳过(旧: return 无声), 收口显性列出
            unreadable_files.append(f"{fpath}({_read.error or '无法读取'})")
            return
        lines_iter, _verdict = _read.lines, _read.verdict
        if _verdict.suspect:
            suspect_files.append(str(fpath))
        # 2026-11-14 小欧 - safe_read_lines 流式化: context 需随机访问(lines[i])仅此时物化为列表,
        #   否则流式逐行消费, 内存 O(行), G级 log 可查
        lines = list(lines_iter) if context > 0 else lines_iter
        file_matched = False
        file_flagged = False
        for line_no, line in enumerate(lines, 1):
            if not file_flagged and line.count("\ufffd") >= 2:
                file_flagged = True
                # 分桶: 判定可疑或整体不可严格解码 → 编码可疑(采样外真损坏);
                # 判定干净且整体可严格解码 → 正文已写入的字面替换符(内容损坏, 非编码问题) — 小欧 2026-12-09
                if _verdict.suspect or not _strict_decodable(fpath, _verdict.encoding):
                    suspect_files.append(str(fpath))
                else:
                    replacement_files.append(str(fpath))
            if _time_mod.monotonic() > deadline:
                _deadline_exceeded = True
                break
            try:
                matches_in_line = list(regex.finditer(line, timeout=GREP_INPUT_MATCH_TIMEOUT_SECONDS))
            except TimeoutError:
                # 2026-11-14 小欧 - 单行匹配超时(灾难回溯): 截止本文件, 走既有truncated/warning收口
                #   注意: regex 库超时抛的是内置 TimeoutError(实测 regex 模块无 TimeoutError 属性,
                #   _regex_mod.TimeoutError 求值会抛 AttributeError 导致超时不被捕获而整个搜索报错)
                _deadline_exceeded = True
                break
            if not matches_in_line:
                continue
            matched_texts = [m.group(0) for m in matches_in_line]
            match_item = {
                "file": str(fpath),
                "line": line_no,
                "matched": matched_texts,
                "content": line.rstrip('\n\r'),
            }
            # context上下文行:前后各context行 — 小欧 2026-07-11
            if context > 0:
                lo = max(0, line_no - 1 - context)
                match_item["before"] = [
                    {"line": i + 1, "text": lines[i].rstrip('\n\r')}
                    for i in range(lo, line_no - 1)
                ]
                hi = min(len(lines), line_no + context)
                match_item["after"] = [
                    {"line": i + 1, "text": lines[i].rstrip('\n\r')}
                    for i in range(line_no, hi)
                ]
            results.append(match_item)
            total_matches += len(matched_texts)
            file_matched = True
        if file_matched:
            total_files += 1

    if path.is_file():
        if _time_mod.monotonic() <= deadline:
            _search_one_file(path)
        else:
            _deadline_exceeded = True
    elif path.is_dir():
        for root, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if not is_skip_dir(d)]
            if _time_mod.monotonic() > deadline:
                _deadline_exceeded = True
                break
            for fname in files:
                if _time_mod.monotonic() > deadline:
                    _deadline_exceeded = True
                    break
                fpath = Path(root) / fname
                if glob_patterns and not any(fnm.fnmatch(fname, p) for p in glob_patterns):
                    continue
                _search_one_file(fpath)

    truncated = _deadline_exceeded
    return GrepSyncResult(results, total_files, total_matches, truncated, _deadline_exceeded,
                          skipped_binary_files, list(dict.fromkeys(suspect_files)),
                          list(dict.fromkeys(replacement_files)), unreadable_files)


def _sort_grep_results_by_mtime(results: List[Dict]) -> None:
    """按文件修改时间降序排序 grep 结果 — 小欧 2026-07-05"""
    def _mtime(item: Dict) -> float:
        try:
            return Path(item["file"]).stat().st_mtime
        except OSError:
            return -1.0
    results.sort(key=_mtime, reverse=True)


async def grep(
    pattern: str,
    path: str,
    glob: Optional[str] = None,
    ignore_case: bool = True,
    context: int = 0,
) -> Dict[str, Any]:
    """搜索文件内容 — 小欧 2026-06-22 独立文件 — 小健 2026-06-24 参数简化 — 小欧 2026-07-11 新增context上下文行 — 小欧 2026-07-11 search_dir→path(单一路径参数统一命名path) — 小欧 2026-07-20 去 literal/output_mode,仅留90%场景参数(pattern/path/ignore_case/glob/context)

    参数说明:
        pattern: 正则表达式搜索模式(Python re 语法); 搜含 . ( ) [ ] 等特殊字符的纯文本请自行转义(如 foo\\.bar)
        path: 搜索文件或目录（必填）
        glob: 文件名过滤模式（如"*.py"，仅对目录递归搜索生效）；支持花括号多扩展名（如"*.{py,ts,tsx}"）
        ignore_case: 是否忽略大小写,默认True(等价于 pattern 前加 (?i))
        context: 返回匹配行前后各N行上下文,默认0(仅校验非负)
    """
    t0 = _time_mod.perf_counter()
    # 2026-10-17 小欧 - 路径检查走 check_path_four_level 四级合法性总入口(读类用 EXISTS)
    ok, err = check_path_four_level(path, OpCategory.EXISTS)
    if not ok:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_grep_file_content_llm_data("error", duration_ms, pattern=pattern, path=path, detail=err, hint="请检查搜索路径", user_glob=glob, user_ignore_case=ignore_case)
        return build_error(data={}, llm_data=llm_data)
    # context 仅校验非负(输入大小/长度限制已去除) — 小欧 2026-07-11 — 小欧 2026-07-20 去掉0-10上限
    if context < 0:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_grep_file_content_llm_data("error", duration_ms, pattern=pattern, path=path, detail=f"context不能为负数：{context}", hint="context 参数不能为负数", user_glob=glob, user_ignore_case=ignore_case)
        return build_error(data={}, llm_data=llm_data)
    if not path or not path.strip():
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_grep_file_content_llm_data("error", duration_ms, pattern=pattern, path=path, detail="path不能为空", hint="请指定有效的搜索目录", user_glob=glob, user_ignore_case=ignore_case)
        return build_error(data={}, llm_data=llm_data)
    if not pattern or not pattern.strip():
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_grep_file_content_llm_data("error", duration_ms, pattern=pattern, path=path, detail="搜索模式不能为空", hint="请提供搜索关键词", user_glob=glob, user_ignore_case=ignore_case)
        return build_error(data={}, llm_data=llm_data)

    # pattern 为正则表达式,直接编译(忽略大小写由 ignore_case 控制)
    # 2026-11-14 小欧 - 编译引擎 re→regex(语法兼容): regex 引擎对 (a|a)* 类灾难回溯有优化(实证 50.9s→0.0s),
    #   且每次匹配可传 timeout 兜底; re 引擎无任何超时保护, 是 8100 假死事故根因
    effective_pattern = pattern
    try:
        regex = _regex_mod.compile(effective_pattern, _regex_mod.IGNORECASE if ignore_case else 0)
    except _regex_mod.error as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_grep_file_content_llm_data("error", duration_ms, pattern=pattern, path=path, detail=f"正则表达式无效：{e}", hint="正则表达式语法错误，请检查并修正", user_glob=glob, user_ignore_case=ignore_case)
        return build_error(data={}, llm_data=llm_data)

    # 2026-10-16 小欧 - tool去检查化: 合法性由 路径安全层 唯一检查; 文件/目录分支是执行路由(决定怎么搜), 非校验, 保留
    search_path = Path(os.path.expanduser(path))
    if not search_path.is_file() and not search_path.is_dir():
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_grep_file_content_llm_data("error", duration_ms, pattern=pattern, path=path, detail=f"路径不存在或不是文件/目录：{path}", hint="请提供有效的文件或目录路径", user_glob=glob, user_ignore_case=ignore_case)
        return build_error(data={}, llm_data=llm_data)

    deadline = _time_mod.monotonic() + TOOL_TIMEOUTS.get("grep", TOOL_TIMEOUTS["default"]) - 2

    try:
        gr = await asyncio.to_thread(
            _grep_files_sync, search_path, regex, glob, deadline, context,
        )
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_grep_file_content_llm_data("error", duration_ms, pattern=pattern, path=path, detail=str(e), hint=hint_for_read_error(e, Path(path).name), user_glob=glob, user_ignore_case=ignore_case)  # 统一错误提示 - 小欧 2026-07-12
        return build_error(data={}, llm_data=llm_data)

    # 按 mtime 降序排序 — 小欧 2026-07-05
    if gr.results:
        _sort_grep_results_by_mtime(gr.results)

    # ── Tool 层输出截断 — 小欧 2026-07-23 ──
    # 匹配条目数截断: 超 GREP_OUTLIMIT_MATCHES_MAX 截断 + _truncated=True
    # 单条 content/before/after 字符串: 超 GREP_OUTLIMIT_MATCH_CONTENT_CHARS 尾部截断
    # formatter #9 读 data._truncated 自动在行/列截断外追加 tool 截断说明
    _tool_trunc = False
    _trunc_matches = False
    _trunc_content = False

    def _apply_grep_outlim(rs: list) -> tuple:
        """grep 内部: 行数截断+格截断+total_matches+total_files 重新计算 — 小欧 2026-07-23"""
        nonlocal _tool_trunc, _trunc_matches, _trunc_content
        if not rs:
            return [], 0, 0
        if len(rs) > GREP_OUTLIMIT_MATCHES_MAX:
            rs = rs[:GREP_OUTLIMIT_MATCHES_MAX]
            _tool_trunc = _trunc_matches = True
        _real_total = 0
        _out = []
        for m in rs:
            _nm = dict(m)
            if isinstance(_nm.get("content"), str) and len(_nm["content"]) > GREP_OUTLIMIT_MATCH_CONTENT_CHARS:
                _nm["content"] = _nm["content"][:GREP_OUTLIMIT_MATCH_CONTENT_CHARS] + "...(截断)"
                _tool_trunc = _trunc_content = True
            for _ctx_key in ("before", "after"):
                _ctx = _nm.get(_ctx_key)
                if _ctx:
                    _new_ctx = []
                    for _c in _ctx:
                        if isinstance(_c.get("text"), str) and len(_c["text"]) > GREP_OUTLIMIT_MATCH_CONTENT_CHARS:
                            _c = dict(_c)
                            _c["text"] = _c["text"][:GREP_OUTLIMIT_MATCH_CONTENT_CHARS] + "...(截断)"
                            _tool_trunc = _trunc_content = True
                        _new_ctx.append(_c)
                    _nm[_ctx_key] = _new_ctx
            _matched = _nm.get("matched", [])
            if isinstance(_matched, list):
                _new_matched = []
                for _mt in _matched:
                    if isinstance(_mt, str) and len(_mt) > GREP_OUTLIMIT_MATCHED_CHARS:
                        _mt = _mt[:GREP_OUTLIMIT_MATCHED_CHARS] + "...(截断)"
                        _tool_trunc = _trunc_content = True
                    _new_matched.append(_mt)
                _nm["matched"] = _new_matched
                _matched = _new_matched
            _real_total += len(_matched) if isinstance(_matched, list) else 1
            _out.append(_nm)
        _real_files = len({m.get("file", "") for m in _out if m.get("file")})
        return _out, _real_total, _real_files

    _truncated_results, _real_total_matches, _real_files = _apply_grep_outlim(gr.results)
    gr = GrepSyncResult(
        _truncated_results, _real_files, _real_total_matches,
        gr.truncated, gr.truncated_by_deadline, gr.skipped_binaries, gr.suspect_files,
        gr.replacement_files, gr.unreadable_files,
    )

    # P06优化: 过滤已被删除/重命名的文件(截断后最终结果上做,避免双重GrepSyncResult重建), 重算files/matches — 小欧 2026-08-07
    if gr.results:
        _alive = [m for m in gr.results if Path(m.get("file", "")).exists()]
        if len(_alive) < len(gr.results):
            gr = GrepSyncResult(
                _alive,
                len({m["file"] for m in _alive}),
                sum(len(m.get("matched", [])) for m in _alive),
                gr.truncated, gr.truncated_by_deadline, gr.skipped_binaries, gr.suspect_files,
                gr.replacement_files, gr.unreadable_files)

    # =============================================================================
    # 数据设计：total_matches/total_files 既留在 data 中（供前端/断言读取），
    # 也通过 llm_data.metrics 传入 summary
    # summary 示例: "搜内容{pat}，成功：3个文件5行匹配"
    # — 小欧 2026-07-06 18:46:13 原始设计移除data；小欧 2026-07-12 修正: 重新加回data(count模式此前返回空数据)
    # =============================================================================
    data: Dict[str, Any] = {"matches": gr.results, "total_matches": gr.total_matches, "total_files": gr.total_files}
    if _tool_trunc:
        data["_truncated"] = True
        _reason = []
        if _trunc_matches:
            _reason.append(f"匹配数超{GREP_OUTLIMIT_MATCHES_MAX}")
        if _trunc_content:
            _reason.append(f"匹配内容超{GREP_OUTLIMIT_MATCH_CONTENT_CHARS}字符")
        data["truncated_reason"] = "、".join(_reason)

    duration_ms = int((_time_mod.perf_counter() - t0) * 1000)

    exec_code = "warning" if (gr.truncated or gr.suspect_files or gr.replacement_files or gr.unreadable_files) else "success"
    llm_data = _build_grep_file_content_llm_data(
        exec_code, duration_ms, pattern=pattern, path=path,
        total_files=gr.total_files, total_matches=gr.total_matches, truncated=gr.truncated,
        user_glob=glob, user_ignore_case=ignore_case,
        truncated_by_deadline=gr.truncated_by_deadline,
        user_context=context,
        suspect_files=gr.suspect_files,
        replacement_files=gr.replacement_files,
        unreadable_files=gr.unreadable_files,
    )

    if exec_code == "warning":
        # ---- observation_formatter route -------------------------------------------
        # branch: #9 matches (grep subtype)
        # trigger: "matches" in data → ms[0] 含 "file" 键
        # handler: _format_matches(ms, data.get("truncated_reason", "")) — 工具层截断原因随附渲染
        # file:    observation_formatter.py _format_matches
        # ------------------------------------------------------------------------------
        return build_warning(data=data, llm_data=llm_data)
    # ---- observation_formatter route -------------------------------------------
    # branch: #9 matches (grep subtype)
    # trigger: "matches" in data → ms[0] 含 "file" 键
    # handler: _format_matches(ms, data.get("truncated_reason", "")) — 工具层截断原因随附渲染
    # file:    observation_formatter.py _format_matches
    # ------------------------------------------------------------------------------
    return build_success(data=data, llm_data=llm_data)

