
# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
"""
list_tasks — 列出Windows计划任务
【2026-06-22 小健】从 system_tools.py 拆分为独立文件
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-10-12 小欧 - tool_zh改短名词（北京老陈令）: 列出任务→列任务
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics
# 2026-12-08 小欧 - P1 no-loss: 失败原因为空时补默认失败原因, 原message信息进入detail
# 2026-12-08 小欧 - Phase3: summary 去与 detail/metrics 绝对重复的内容
import platform
import subprocess
import time as _time_mod
from typing import Dict, List, Optional, Tuple

from app.logger import logger
from app.tools.tool_constants import (
    ERR_DESKTOP_PLATFORM_NOT_SUPPORTED,
    ERR_SHELL_COMMAND_NOT_FOUND,
    ERR_SHELL_TIMEOUT,
    ERR_TASK_EMPTY,
    ERR_TASK_LIST,
    TOOL_TIMEOUTS,
)
from app.tools.tool_response import build_error, build_success
from app.proc.proc_io import (
    run as proc_run,  # 零线程读管道(取代 subprocess.run 的 _readerthread) — 2026-11-04 小欧
)


def _run_schtasks_query() -> str:
    """执行 schtasks /query /fo list /v,返回 stdout 文本 — 小沈 2026-05-25"""
    cmd = ["schtasks", "/query", "/fo", "list", "/v"]
    result = proc_run(cmd, capture_output=True, encoding='gbk', errors='ignore', timeout=TOOL_TIMEOUTS.get("task_control", TOOL_TIMEOUTS["default"]))
    if result.returncode != 0:
        raise RuntimeError(f"schtasks 执行失败: {result.stderr}")
    if not result.stdout:
        raise ValueError("计划任务列表为空")
    return result.stdout


def _parse_task_entries(stdout: str) -> List[Dict[str, str]]:
    """解析 schtasks /query /fo list /v 输出为结构化 dict 列表 — 小沈 2026-05-25 — 小欧 2026-06-24 修复中英文locale兼容"""
    tasks, current = [], {}
    task_name_prefixes = ("TaskName:", "任务名:")
    next_run_prefixes = ("Next Run Time:", "下次运行时间:")
    status_prefixes = ("Status:", "状态:")
    cmd_prefixes = ("Task To Run:", "要运行的任务:")
    for line in stdout.splitlines():
        s = line.strip()
        if any(s.startswith(p) for p in task_name_prefixes):
            if current and "name" in current:
                tasks.append(current)
            current = {"name": s.split(":", 1)[1].strip()}
        elif any(s.startswith(p) for p in next_run_prefixes):
            current["next_run"] = s.split(":", 1)[1].strip()
        elif any(s.startswith(p) for p in status_prefixes):
            raw = s.split(":", 1)[1].strip()
            current["status"] = {"Ready": "ready", "Running": "running", "Disabled": "disabled",
                                 "就绪": "ready", "正在运行": "running", "已禁用": "disabled"}.get(raw, "other")
            current["status_desc"] = raw
        elif any(s.startswith(p) for p in cmd_prefixes):
            current["command"] = s.split(":", 1)[1].strip()
    if current and "name" in current:
        tasks.append(current)
    return tasks


def _filter_tasks(tasks: List[Dict], filter_name: Optional[str], filter_status: str, max_results: int) -> Tuple[List[Dict], int]:
    """过滤 + 截断,返回 (limited, matched_count) — 小沈 2026-05-25"""
    matched = []
    for t in tasks:
        if filter_name and filter_name.lower() not in t.get("name", "").lower():
            continue
        if filter_status != "all" and t.get("status", "") != filter_status:
            continue
        matched.append(t)
    return matched[:max_results], len(matched)


def _build_list_tasks_llm_data(exec_code: str, duration_ms: int, tasks: List[Dict], total_raw: int, total_matched: int,
                               detail: str = "", hint: str = "", task_name: str = "", state: str = "all",
                               err_code: str = "") -> dict:
    """list_tasks的llm_data构建函数 — 小健 2026-06-22 — 小沈 2026-07-05 新增detail/hint/params — 小欧 2026-07-05 加err_code+条件_params"""
    _params = {"state": state}
    if task_name:
        _params["task_name"] = task_name
    if exec_code == "error":
        _detail = detail if detail else "获取计划任务列表失败"
        return {
            "summary": "列任务，失败",
            "action": {"tool": "list_tasks", "tool_zh": "列任务", "params": _params},
            "status": {"exec_code": "error", "message": f"失败：{_detail}" if _detail else "失败", "code": err_code or ERR_TASK_LIST, "detail": _detail, "hint": hint if hint else "请检查任务名称和系统设置"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    return {
        "summary": f"列任务，成功：共{total_raw}个，匹配{total_matched}个",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(列任务) — 小欧-2026-10-14
        "action": {"tool": "list_tasks", "tool_zh": "列任务", "params": _params},
        "status": {"exec_code": "success", "message": f"成功：共{total_raw}个，匹配{total_matched}个", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {"total": {"value": total_raw, "text": f"{total_raw}个"}, "matched": {"value": total_matched, "text": f"{total_matched}个"}},
    }


def list_tasks(task_name: Optional[str] = None, state: str = "all") -> dict:
    """列出Windows计划任务 — 小健 2026-06-22 拆分独立文件"""
    t0 = _time_mod.perf_counter()
    try:
        if platform.system() != "Windows":
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_list_tasks_llm_data("error", duration_ms, [], 0, 0, detail="list_tasks仅支持Windows系统", hint="当前系统不是Windows", task_name=task_name or "", state=state, err_code=ERR_DESKTOP_PLATFORM_NOT_SUPPORTED)
            return build_error(data={}, llm_data=llm_data)

        stdout = _run_schtasks_query()
        tasks = _parse_task_entries(stdout)
        limited, matched = _filter_tasks(tasks, task_name, state, 100)

        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        # =============================================================================
        # 数据设计：total/returned 从 data 移除，通过 llm_data.metrics 传入 summary
        # summary 示例: "共 X 个计划任务，匹配 Y 个，返回 Z 个"
        # — 小欧 2026-07-06 18:46:13
        # — 小欧 2026-07-06 data["returned"] 冗余移除
        # =============================================================================
        data = {"tasks": limited}
        llm_data = _build_list_tasks_llm_data("success", duration_ms, limited, len(tasks), matched, task_name=task_name or "", state=state)
        # ---- observation_formatter route -------------------------------------------
        # branch: #14 tasks table
        # trigger: "tasks" in data — tasks 是 List[dict]
        # handler: _format_tasks(data)
        # file:    observation_formatter.py:192-194
        # ------------------------------------------------------------------------------
        return build_success(data=data, llm_data=llm_data)

    except subprocess.TimeoutExpired:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        timeout_sec = TOOL_TIMEOUTS.get("task_control", TOOL_TIMEOUTS["default"])
        # 超时真因进 detail(原覆盖 summary), 不再用默认失败原因冒充
        llm_data = _build_list_tasks_llm_data("error", duration_ms, [], 0, 0, detail=f"命令执行超时({timeout_sec}秒)", hint="命令执行超时，可重试", task_name=task_name or "", state=state, err_code=ERR_SHELL_TIMEOUT)
        return build_error(data={}, llm_data=llm_data)
    except ValueError as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_list_tasks_llm_data("error", duration_ms, [], 0, 0, detail=str(e), hint="请检查任务名称是否正确", task_name=task_name or "", state=state, err_code=ERR_TASK_EMPTY)
        return build_error(data={}, llm_data=llm_data)
    except FileNotFoundError:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_list_tasks_llm_data("error", duration_ms, [], 0, 0, detail="schtasks命令不存在,无法查询计划任务", hint="请确认系统支持schtasks命令", task_name=task_name or "", state=state, err_code=ERR_SHELL_COMMAND_NOT_FOUND)
        return build_error(data={}, llm_data=llm_data)
    except Exception as e:
        logger.error(f"[list_tasks] 获取计划任务列表失败: {e}")
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_list_tasks_llm_data("error", duration_ms, [], 0, 0, detail=str(e), hint="请检查系统任务计划程序状态", task_name=task_name or "", state=state, err_code=ERR_TASK_LIST)
        return build_error(data={}, llm_data=llm_data)


__all__ = ["list_tasks"]

