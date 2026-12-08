# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
# 编辑历史:
# 2026-07-21 - 小欧 - 入参即信任: _build_event_log_llm_data 加 user_max_events 参数, 入 action.params, 支撑 formatter 动态调行数上限
# 2026-07-31 - 小欧 - 超时错误提示优化: 补充超时 hint 文本, user_max_events 参数传递到错误响应
# 2026-10-12 小欧 - tool_zh改短名词（北京老陈令）: 获取→读日志
"""
event_log — 获取系统事件日志
【2026-06-22 小健】从 system_tools.py 拆分为独立文件
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics
import json as json_module
import platform
import subprocess
import time as _time_mod
from datetime import datetime, timedelta
from typing import Optional

from app.logger import logger
from app.tools.tool_constants import (
    ERR_SHELL_COMMAND_NOT_FOUND,
    ERR_SYSTEM_EVENT_LOG,
    ERR_SYSTEM_TIMEOUT,
    TOOL_TIMEOUTS,
)
from app.tools.tool_response import build_error, build_success
from app.proc.proc_io import (
    run as proc_run,  # 零线程读管道(取代 subprocess.run 的 _readerthread) — 2026-11-04 小欧
)


def _build_event_log_llm_data(exec_code: str, duration_ms: int, log_name: str, event_count: int, level: str,
                              detail: str = "", err_code: str = "", hint: str = "",
                              user_max_events: Optional[int] = None) -> dict:
    """event_log的llm_data构建函数 — 小健 2026-06-22 — 小欧 2026-07-05 新增hint
    2026-07-21 入参即信任: 补 user_max_events 写入 action.params — 小欧"""
    _act_params = {"log_name": log_name}
    if level:
        _act_params["level"] = level
    if user_max_events is not None:
        _act_params["max_events"] = user_max_events
    if exec_code == "error":
        err_summary = f"读日志{log_name}，失败" + (f"：{detail}" if detail else "")
        return {
            "summary": err_summary,
            "action": {"tool": "event_log", "tool_zh": "读日志", "params": _act_params},
            "status": {"exec_code": "error", "message": f"失败：{detail}" if detail else "失败", "code": err_code or ERR_SYSTEM_EVENT_LOG, "detail": detail, "hint": hint if hint else "请检查日志名称、级别和权限"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    summary_text = f"读日志{log_name}，成功：{event_count}条事件" if event_count > 0 else f"读日志{log_name}，成功：指定时间范围内无匹配事件"  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(读日志), 去"说明信息/提示说明" — 小欧-2026-10-14
    return {
        "summary": summary_text,
        "action": {"tool": "event_log", "tool_zh": "读日志", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：{event_count}条事件", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {"events": {"value": event_count, "text": f"{event_count}条"}},
    }


def _get_windows_event_log(log_name: str, max_events: int, level: str,
                           source: Optional[str], start_time: datetime) -> dict:
    """Windows事件日志获取 — 小健 2026-06-22（返回原始dict，不含build3/llm_data）"""
    try:
        level_map = {"critical": "Critical", "error": "Error", "warning": "Warning", "info": "Information"}
        win_level = level_map.get(level, "Error")

        start_time_str = start_time.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        query_parts = [f"TimeCreated/@SystemTime >= '{start_time_str}'"]
        if level and level != "info":
            level_values = {"critical": "1", "error": "2", "warning": "3"}
            if level in level_values:
                query_parts.append(f"Level = {level_values[level]}")
        xpath_query = " and ".join(query_parts)

        cmd = ["wevtutil", "qe", log_name, f"/q:*[System[{xpath_query}]]", "/c:%d" % max_events, "/rd:true", "/f:text"]
        result = proc_run(cmd, capture_output=True, text=True, timeout=TOOL_TIMEOUTS.get("event_log", TOOL_TIMEOUTS["default"]))

        if result.returncode != 0:
            return {"error_detail": result.stderr, "params": {"log_name": log_name}, "_error_code": ERR_SYSTEM_EVENT_LOG}

        events = []
        current_event = {}
        last_key = None
        for line in result.stdout.splitlines():
            if line.startswith("Event["):
                if current_event:
                    events.append(current_event)
                current_event = {}
                last_key = None
            elif current_event is not None:
                if ":" in line:
                    key, value = line.split(":", 1)
                    current_event[key.strip()] = value.strip()
                    last_key = key.strip()
                elif last_key:
                    # 2026-08-05 小欧: 多行Message续行(无冒号)此前被丢弃,现累计到上一字段,避免信息丢失
                    current_event[last_key] = current_event[last_key] + " " + line.strip()
        if current_event:
            events.append(current_event)

        filtered_events = []
        for evt in events:
            evt_level = evt.get("Level", "")
            if level and win_level.lower() not in evt_level.lower():
                continue
            if source:
                evt_source = evt.get("Source Name", "")
                if source.lower() not in evt_source.lower():
                    continue
            filtered_events.append(evt)

        _events = filtered_events[:max_events]
        return {"events": _events}

    except subprocess.TimeoutExpired:
        return {"error_detail": "获取事件日志超时", "params": {"log_name": log_name}, "_error_code": ERR_SYSTEM_TIMEOUT}
    except FileNotFoundError:
        return {"error_detail": "wevtutil命令不存在", "params": {"log_name": log_name}, "_error_code": ERR_SHELL_COMMAND_NOT_FOUND}
    except Exception as e:
        return {"error_detail": str(e), "params": {"log_name": log_name}, "_error_code": ERR_SYSTEM_EVENT_LOG}


def _get_linux_event_log(log_name: str, max_events: int, level: str,
                         source: Optional[str], start_time: datetime) -> dict:
    """Linux事件日志获取 — 小健 2026-06-22（返回原始dict，不含build3/llm_data）"""
    try:
        level_map = {"critical": "emerg", "error": "err", "warning": "warning", "info": "info"}
        journal_level = level_map.get(level, "err")
        since_str = start_time.strftime("%Y-%m-%d %H:%M:%S")

        cmd = ["journalctl", f"--since={since_str}", f"--priority={journal_level}", f"--lines={max_events}", "--no-pager", "-o", "json"]
        result = proc_run(cmd, capture_output=True, text=True, timeout=TOOL_TIMEOUTS.get("event_log", TOOL_TIMEOUTS["default"]))

        if result.returncode != 0:
            return {"error_detail": result.stderr, "params": {"log_name": log_name}, "_error_code": ERR_SYSTEM_EVENT_LOG}

        events = []
        for line in result.stdout.splitlines():
            if line.strip():
                try:
                    evt = json_module.loads(line)
                    events.append({
                        "timestamp": evt.get("__REALTIME_TIMESTAMP", ""),
                        "hostname": evt.get("_HOSTNAME", ""),
                        "syslog_identifier": evt.get("SYSLOG_IDENTIFIER", ""),
                        "message": evt.get("MESSAGE", ""),
                        "priority": evt.get("PRIORITY", ""),
                    })
                except json_module.JSONDecodeError:
                    continue

        return {"events": events[:max_events]}

    except subprocess.TimeoutExpired:
        return {"error_detail": "获取事件日志超时", "params": {"log_name": log_name}, "_error_code": ERR_SYSTEM_TIMEOUT}
    except FileNotFoundError:
        return {"error_detail": "journalctl命令不存在", "params": {"log_name": log_name}, "_error_code": ERR_SHELL_COMMAND_NOT_FOUND}
    except Exception as e:
        return {"error_detail": str(e), "params": {"log_name": log_name}, "_error_code": ERR_SYSTEM_EVENT_LOG}


def event_log(log_name: str = "System", max_events: int = 50, level: str = "error",
              source: Optional[str] = None, time_range: str = "1h") -> dict:
    """获取系统事件日志 — 小健 2026-06-22 拆分独立文件"""
    t0 = _time_mod.perf_counter()
    try:
        time_map = {"10m": timedelta(minutes=10), "1h": timedelta(hours=1), "24h": timedelta(hours=24), "7d": timedelta(days=7)}
        time_delta = time_map.get(time_range, timedelta(hours=1))
        start_time = datetime.now() - time_delta

        if platform.system() == "Windows":
            result = _get_windows_event_log(log_name, max_events, level, source, start_time)
        else:
            result = _get_linux_event_log(log_name, max_events, level, source, start_time)

        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)

        if "error_detail" in result:
            error_code = result.pop("_error_code", ERR_SYSTEM_EVENT_LOG)
            error_detail = result.get("error_detail", "")
            if error_code == ERR_SYSTEM_TIMEOUT:
                timeout_sec = TOOL_TIMEOUTS.get("event_log", TOOL_TIMEOUTS["default"])
                llm_data = _build_event_log_llm_data("error", duration_ms, log_name, 0, level, detail="", err_code=error_code, hint="查询超时，请检查事件日志查询条件或增大时间范围", user_max_events=max_events)
                llm_data["summary"] = f"读日志{log_name}，失败：超时({timeout_sec}秒)"
            else:
                llm_data = _build_event_log_llm_data("error", duration_ms, log_name, 0, level, detail=error_detail, err_code=error_code, hint="请检查日志名称和级别", user_max_events=max_events)
            return build_error(data={}, llm_data=llm_data)
        else:
            events = list(result["events"])
            events_count = len(events)
            llm_data = _build_event_log_llm_data("success", duration_ms, log_name, events_count, level, user_max_events=max_events)
            # =============================================================================
            # 数据设计：count 从 data 移除，通过 llm_data.metrics 传入 summary
            # summary 示例: "获取 System，X条事件"
            # — 小欧 2026-07-06 18:46:13
            # =============================================================================
            return build_success(data={"events": events}, llm_data=llm_data)

    except Exception as e:
        logger.error(f"[event_log] 获取事件日志失败: {e}")
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_event_log_llm_data("error", duration_ms, log_name, 0, level, detail=str(e), hint="获取事件日志异常，请检查日志名称及事件日志服务状态")  # 2026-10-14 小欧 - hint 修空话: "系统状态"不知查什么, 点名输入+服务 — 小欧-2026-10-14
        return build_error(data={}, llm_data=llm_data)


__all__ = ["event_log"]
