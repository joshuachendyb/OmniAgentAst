# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
"""
S2: find_command — 查找系统命令路径

从shell_tools.py拆分而来 — 小欧 2026-06-22
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-10-12 小欧 - tool_zh改短名词（北京老陈令）: 查找命令→找命令
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics

import os
import shutil
import time as _time_mod
from typing import Any, Dict

from app.tools.tool_constants import (
    ERR_PARAMETER_EMPTY,
    ERR_SHELL_EXCEPTION,
    ERR_SHELL_FIND_COMMAND,
    SUBPROCESS_TIMEOUT_DEFAULT,
)
from app.tools.tool_response import build_error, build_success, build_warning
from app.proc.proc_io import (
    run as proc_run,  # 零线程读管道(取代 subprocess.run 的 _readerthread) — 2026-11-04 小欧
)


def _build_find_command_llm_data(
    exec_code: str, duration_ms: int, command: str = "",
    available: bool = False, path: str = "",
    paths: list = None, count: int = 0,
    err_code: str = "", detail: str = "", all_paths: bool = False, hint: str = "",
) -> Dict[str, Any]:
    """find_command的llm_data构建函数 — 小欧 2026-06-22 — 小欧 2026-07-05 新增hint"""
    _act_params = {"command": command}
    if all_paths:
        _act_params["all_paths"] = True
    if exec_code == "error":
        return {
            "summary": f"找命令{command}，失败",
            "action": {"tool": "which", "tool_zh": "找命令", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": err_code or ERR_SHELL_FIND_COMMAND, "detail": detail, "hint": hint if hint else "请检查命令名称是否正确"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    if exec_code == "warning":
        hint = "" if available else "找其他类似可用命令工具"
        return {
            "summary": f"找命令[{command}]，成功：命令不可用",
            "action": {"tool": "which", "tool_zh": "找命令", "params": _act_params},
            "status": {"exec_code": "warning", "message": "完成但有警告：命令不可用", "code": "", "detail": "命令不可用", "hint": hint},
            "duration_ms": duration_ms,
            "metrics": {"available": {"value": available, "text": "可用" if available else "不可用"}},
        }
    if paths is not None:
        return {
            "summary": f"找命令[{command}]，成功：找到{count}个路径",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(找命令), 成功后置 — 小欧-2026-10-14
            "action": {"tool": "which", "tool_zh": "找命令", "params": _act_params},
            "status": {"exec_code": "success", "message": f"成功：找到 {count} 个路径", "code": "", "detail": "", "hint": ""},
            "duration_ms": duration_ms,
            "metrics": {"count": {"value": count, "text": f"{count}个"}},
        }
    status = "可用" if available else "不可用"
    hint = "" if available else "找其他类似可用命令工具"
    return {
        "summary": f"找命令{command}，成功：{status}",
        "action": {"tool": "which", "tool_zh": "找命令", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：命令{status}", "code": "", "detail": "", "hint": hint},
        "duration_ms": duration_ms,
        "metrics": {"available": {"value": available, "text": status}},
    }


def which(command: str, all_paths: bool = False) -> Dict[str, Any]:
    """查找系统命令路径 — 小健 2026-06-21 — 小欧 2026-06-22 独立文件 — 小欧 2026-06-24 修复空值校验"""
    t0 = _time_mod.perf_counter()
    if not command or not isinstance(command, str) or not command.strip():
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_find_command_llm_data("error", duration_ms, str(command), False, "",
            err_code=ERR_PARAMETER_EMPTY, detail="command参数不能为空",
            all_paths=all_paths, hint="command参数不能为空")
        return build_error(data={}, llm_data=llm_data)
    try:
        if not all_paths:
            cmd_path = shutil.which(command)
            available = cmd_path is not None
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            if available:
                data = {"paths": [cmd_path]}
                llm_data = _build_find_command_llm_data("success", duration_ms, command, True, cmd_path or "",
                    all_paths=all_paths)
                # ---- observation_formatter route -------------------------------------------
                # branch: #22 which result — paths 命中专用分支
                # trigger: "paths" in data
                # handler: _format_which_result(data)
                # file:    observation_formatter.py:215
                # ------------------------------------------------------------------------------
                return build_success(data=data, llm_data=llm_data)
            llm_data = _build_find_command_llm_data("warning", duration_ms, command, available=False,
                all_paths=all_paths)
            return build_warning(data={}, llm_data=llm_data)
        else:
            if os.name == 'nt':
                result = proc_run(['where', command], capture_output=True, text=True, shell=False, timeout=SUBPROCESS_TIMEOUT_DEFAULT)
            else:
                result = proc_run(['which', '-a', command], capture_output=True, text=True, timeout=SUBPROCESS_TIMEOUT_DEFAULT)
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            if result.returncode == 0:
                paths = [p.strip() for p in result.stdout.strip().split('\n') if p.strip()]
                data = {"paths": paths}
                llm_data = _build_find_command_llm_data("success", duration_ms, command, paths=paths, count=len(paths),
                    all_paths=all_paths)
                # ---- observation_formatter route -------------------------------------------
                # branch: #22 which result — paths 命中专用分支
                # trigger: "paths" in data
                # handler: _format_which_result(data)
                # file:    observation_formatter.py:215
                # ------------------------------------------------------------------------------
                return build_success(data=data, llm_data=llm_data)
            else:
                llm_data = _build_find_command_llm_data("warning", duration_ms, command, available=False,
                    all_paths=all_paths)
                return build_warning(data={}, llm_data=llm_data)
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_find_command_llm_data("error", duration_ms, command,
            err_code=ERR_SHELL_EXCEPTION, detail=str(e),
            all_paths=all_paths, hint="查找命令异常，请检查PATH环境变量")  # 2026-10-14 小欧 - hint 修空话: "系统环境"不知查什么; 命令查找背后就是 PATH — 小欧-2026-10-14
        return build_error(data={}, llm_data=llm_data)
