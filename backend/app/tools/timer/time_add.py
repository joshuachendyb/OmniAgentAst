# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
"""
time_add — 时间加减运算
【2026-06-22 小健】从 time_tools.py 拆分为独立文件
编辑历史:
# 2026-08-05 - 小欧 - 修复: months单位统一按30天/月近似计算,移除dateutil强依赖(两条路径精度不一致)
# 2026-10-12 小欧 - tool_zh改短名词（北京老陈令）: 时间加减→加减时间

# 2026-11-15 小欧 - 星期信息入 metrics: 原算出即丢弃, 补星期与周序, 结果日是周几对 LLM 可直接使用
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics

import time as _time_mod
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Literal, Optional

from app.tools.tool_constants import ERR_TIME_ADD
from app.tools.tool_fc_helper import parse_datetime_any as _parse_datetime_any
from app.tools.tool_response import build_error, build_success


def _build_time_add_llm_data(exec_code: str, duration_ms: int, result_time: str, unit: str, delta: float, detail: str = "", hint: str = "", user_start: Optional[str] = None, weekday: str = "", isoweekday: int = 0) -> dict:
    """time_add的llm_data构建函数 — 小健 2026-06-21 — 小欧 2026-07-05 补start参数 + detail透传 — 小欧 2026-07-05 加hint参数"""
    _act_params = {"delta": delta, "unit": unit}
    if user_start is not None:
        _act_params["start"] = user_start
    if exec_code == "error":
        return {
            "summary": f"加减时间{delta:+g} {unit}，失败",
            "action": {"tool": "timeadd", "tool_zh": "加减时间", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": ERR_TIME_ADD, "detail": detail, "hint": hint if hint else "请检查参数"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    return {
        "summary": f"加减时间{delta:+g} {unit}，成功：{result_time}",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(加减时间), 成功后置 — 小欧-2026-10-14
        "action": {"tool": "timeadd", "tool_zh": "加减时间", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：{result_time}", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        # 2026-11-15 小欧 - 星期信息入 metrics(原先算出即丢弃, LLM 拿不到结果日是周几): 仅在成功分支给出
        "metrics": {"weekday": {"value": isoweekday, "text": weekday}},
    }


def timeadd(delta: float, start: Optional[str] = None, unit: Literal["days", "hours", "minutes", "seconds", "months"] = "days") -> Dict[str, Any]:
    """时间加减计算 — 小健 2026-06-22 拆分独立文件 — 小健 2026-06-26 删除Union，只支持str"""
    t0 = _time_mod.perf_counter()
    try:
        if start is None:
            start_dt = datetime.now().astimezone()
        else:
            start_dt = _parse_datetime_any(start)
            if start_dt is None:
                duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
                llm_data = _build_time_add_llm_data("error", duration_ms, "", unit, delta, detail=f"无法解析基准时间: {start}", hint="请检查基准时间格式是否正确", user_start=start)
                return build_error(data={}, llm_data=llm_data)

        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc).astimezone()

        unit_lower = unit.lower()
        _DELTA_BUILDERS = {
            "days": timedelta(days=delta),
            "hours": timedelta(hours=delta),
            "minutes": timedelta(minutes=delta),
            "seconds": timedelta(seconds=delta),
        }
        if unit_lower in _DELTA_BUILDERS:
            new_dt = start_dt + _DELTA_BUILDERS[unit_lower]
        elif unit_lower == "months":
            # months 统一按 30天/月 近似计算，与 days/hours/minutes 口径一致(无需dateutil) — 小欧 2026-08-05
            new_dt = start_dt + timedelta(days=delta * 30)
        else:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_time_add_llm_data("error", duration_ms, "", unit, delta, detail=f"不支持的单位: {unit_lower}", hint="请使用days/hours/minutes/seconds/months作为单位", user_start=start)
            return build_error(data={}, llm_data=llm_data)

        result_time_str = new_dt.strftime("%Y-%m-%d %H:%M:%S")
        dt_parsed = _parse_datetime_any(result_time_str)
        weekday = dt_parsed.strftime("%A") if dt_parsed else ""
        isoweekday = dt_parsed.isoweekday() if dt_parsed else 0

        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_time_add_llm_data("success", duration_ms, result_time_str, unit_lower, delta, user_start=start, weekday=weekday, isoweekday=isoweekday)
        return build_success(data={}, llm_data=llm_data)
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_time_add_llm_data("error", duration_ms, "", unit, delta, detail=str(e), hint="系统内部错误，请重试", user_start=start)
        return build_error(data={}, llm_data=llm_data)


__all__ = ["timeadd"]
