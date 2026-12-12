# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs 调整: 删action.target(params承载目标)+document params file_path→path
"""
mouse_move — 移动鼠标到指定位置
【2026-06-22 小健】从 desktop_tools.py/desktop_gui_tools.py 拆分为独立文件
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-07-30 - 小欧 - 运行时异常hint去掉"或pyautogui库是否可用"(pyautogui已通过检查)
# 2026-10-12 小欧 - tool_zh改短名词（北京老陈令）: 鼠标移动→移动鼠标
# 2026-12-08 小欧 - status.message 收敛为三态词; 坐标不放入message
# 2026-12-12 小欧 - 成功 message 纯三态词(坐标在 params 承载, 不再回声进 message) — 小欧-2026-12-12

import time as _time_mod
from typing import Any, Dict

from app.logger import logger
from app.tools.desktop.desktop_register import check_pyautogui_available
from app.tools.tool_constants import ERR_DESKTOP_MOUSE_MOVE
from app.tools.tool_response import build_error, build_success


def _build_mouse_move_llm_data(exec_code: str, duration_ms: int, x: int, y: int,
                                err_code: str = "", detail: str = "", hint: str = "") -> dict:
    """mouse_move的llm_data构建函数 — 小健 2026-06-22 — 小欧 2026-07-05 加hint参数"""
    if exec_code == "error":
        return {
            "summary": f"移动鼠标到({x},{y})，失败",
            "action": {"tool": "mouse_move", "tool_zh": "移动鼠标", "params": {"x": x, "y": y}},
            "status": {"exec_code": "error", "message": "失败", "code": err_code or ERR_DESKTOP_MOUSE_MOVE, "detail": detail, "hint": hint if hint else "请检查坐标是否在屏幕范围内"},
            "duration_ms": duration_ms, "metrics": {},
        }
    return {
        "summary": f"移动鼠标到({x},{y})，成功",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(移动鼠标) — 小欧-2026-10-14
        "action": {"tool": "mouse_move", "tool_zh": "移动鼠标", "params": {"x": x, "y": y}},
        "status": {"exec_code": "success", "message": "成功", "code": "", "detail": "", "hint": ""},  # 2026-12-12 小欧 - message 纯三态词, 坐标在 params 承载
        "duration_ms": duration_ms, "metrics": {},
    }


def mouse_move(x: int, y: int) -> Dict[str, Any]:
    """移动鼠标到指定位置 — 小健 2026-06-22 拆分独立文件 — 小健 2026-06-22 修复计时铁规"""
    t0 = _time_mod.perf_counter()
    duration = 0
    if not check_pyautogui_available():
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        logger.error("mouse_move: pyautogui未安装,工具暂时不能使用。请执行: pip install pyautogui")
        return build_error(data={}, llm_data=_build_mouse_move_llm_data("error", duration_ms, x, y, "ERR_NO_PYAUTOGUI", hint="工具暂时不能使用:需要安装pyautogui库,请执行: pip install pyautogui"))
    try:
        import pyautogui
        pyautogui.moveTo(x, y, duration=duration)
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        data = {}
        llm_data = _build_mouse_move_llm_data("success", duration_ms, x, y)
        # ---- observation_formatter route -------------------------------------------
        # branch: #0 空data
        # trigger: data 为 {}
        # handler: 直接返回空字符串
        # file:    observation_formatter.py:73-74
        # ------------------------------------------------------------------------------
        return build_success(data=data, llm_data=llm_data)
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_mouse_move_llm_data("error", duration_ms, x, y, detail=str(e), hint="请检查坐标是否在屏幕范围内")
        return build_error(data={}, llm_data=llm_data)


__all__ = ["mouse_move"]
