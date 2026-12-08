
# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
"""
time_diff — 时间差值计算
【2026-06-22 小健】从 time_tools.py 拆分为独立文件
编辑历史:
# 2026-08-05 - 小欧 - 修复: is_future方向判断改为基于start→end(delta>=0),修正start/end同在过去或未来时"前/后"错判; 联动修正"刚刚/即将"
# 2026-10-12 小欧 - tool_zh改短名词（北京老陈令）: 时间差值→算时间差

# 2026-11-15 小欧 - 时间差补小时/分钟/带符号差值入 metrics: 原算出即丢弃, 带符号值给出方向语义
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics

import time as _time_mod
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.tools.tool_constants import ERR_TIME_DIFF
from app.tools.tool_fc_helper import parse_datetime_any as _parse_datetime_any
from app.tools.tool_response import build_error, build_success


def _build_time_diff_llm_data(exec_code: str, duration_ms: int, humanized: str, seconds: int, days: float, is_future: bool, detail: str = "", hint: str = "", user_start: str = "", user_end: Optional[str] = None, hours: float = 0.0, minutes: float = 0.0, signed_seconds: float = 0.0) -> dict:
    """time_diff的llm_data构建函数 — 小健 2026-06-21 — 小欧 2026-07-05 补start/end参数 + detail透传 — 小欧 2026-07-05 加hint参数"""
    _act_params = {"start": user_start} if user_start else {}
    if user_end is not None:
        _act_params["end"] = user_end
    if exec_code == "error":
        return {
            "summary": "算时间差，失败",
            "action": {"tool": "timediff", "tool_zh": "算时间差", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": ERR_TIME_DIFF, "detail": detail, "hint": hint if hint else "请检查时间格式"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    return {
        "summary": f"算时间差，成功：{humanized}（{round(days, 2)}天）",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(算时间差), 成功后置 — 小欧-2026-10-14
        "action": {"tool": "timediff", "tool_zh": "算时间差", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：{humanized}", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {"seconds": {"value": seconds, "text": f"{seconds}秒"}, "days": {"value": round(days, 2), "text": f"{round(days, 2)}天"},
                    # 2026-11-15 小欧 - 小时/分钟/带符号差值入 metrics(原先算出即丢弃, LLM 只能拿到天与秒): 带符号值给出方向语义
                    "hours": {"value": round(hours, 2), "text": f"{round(hours, 2)}小时"},
                    "minutes": {"value": round(minutes, 2), "text": f"{round(minutes, 2)}分钟"},
                    "signed_seconds": {"value": round(signed_seconds, 2), "text": f"{'+' if signed_seconds >= 0 else '-'}{round(abs(signed_seconds), 2)}秒"}},
    }


def timediff(start: str, end: Optional[str] = None) -> Dict[str, Any]:
    """计算时间差值 — 小健 2026-06-22 拆分独立文件 — 小健 2026-06-26 删除Union，只支持str"""
    t0 = _time_mod.perf_counter()
    try:
        start_dt = _parse_datetime_any(start)
        if start_dt is None:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_time_diff_llm_data("error", duration_ms, "", 0, 0, False, detail=f"无法解析开始时间: {start}", hint="请检查开始时间格式是否正确", user_start=start, user_end=end)
            return build_error(data={}, llm_data=llm_data)
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc).astimezone()

        if end is None:
            end_dt = datetime.now().astimezone()
        else:
            end_dt = _parse_datetime_any(end)
            if end_dt is None:
                duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
                llm_data = _build_time_diff_llm_data("error", duration_ms, "", 0, 0, False, detail=f"无法解析结束时间: {end}", hint="请检查结束时间格式是否正确", user_start=start, user_end=end)
                return build_error(data={}, llm_data=llm_data)
            if end_dt.tzinfo is None:
                end_dt = end_dt.replace(tzinfo=timezone.utc).astimezone()

        delta = end_dt - start_dt
        total_seconds = abs(delta.total_seconds())
        # 方向判断应基于 start→end 而非 end→now: end晚于start时is_future=True — 小欧 2026-08-05
        is_future = delta.total_seconds() >= 0

        seconds = int(total_seconds)
        minutes = total_seconds / 60.0
        hours = total_seconds / 3600.0
        days = total_seconds / 86400.0

        if total_seconds < 60:
            humanized = "刚刚" if not is_future else "即将"
        elif total_seconds < 3600:
            mins = int(total_seconds / 60)
            humanized = f"{mins}分钟前" if not is_future else f"{mins}分钟后"
        elif total_seconds < 86400:
            hrs = int(total_seconds / 3600)
            humanized = f"{hrs}小时前" if not is_future else f"{hrs}小时后"
        elif total_seconds < 2592000:
            d = int(total_seconds / 86400)
            humanized = f"{d}天前" if not is_future else f"{d}天后"
        elif total_seconds < 31104000:
            m = int(total_seconds / 2592000)
            humanized = f"{m}个月前" if not is_future else f"{m}个月后"
        else:
            y = int(total_seconds / 31104000)
            humanized = f"{y}年前" if not is_future else f"{y}年后"

        diff_signed = delta.total_seconds()
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        # =============================================================================
        # 数据设计：seconds/days 从 data 移除，通过 llm_data.metrics 传入 summary
        # summary 示例: "时间差: X天前（Y天）"
        # — 小欧 2026-07-06 18:46:13
        # =============================================================================
        llm_data = _build_time_diff_llm_data("success", duration_ms, humanized, seconds, days, is_future, user_start=start, user_end=end, hours=hours, minutes=minutes, signed_seconds=diff_signed)
        return build_success(data={}, llm_data=llm_data)
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_time_diff_llm_data("error", duration_ms, "", 0, 0, False, detail=str(e), hint="系统内部错误，请重试", user_start=start, user_end=end)
        return build_error(data={}, llm_data=llm_data)


__all__ = ["timediff"]

