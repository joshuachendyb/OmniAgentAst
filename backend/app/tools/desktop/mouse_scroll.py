# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
"""
mouse_scroll — 鼠标滚轮滚动
【2026-06-22 小健】从 desktop_tools.py/desktop_gui_tools.py 拆分为独立文件
"""
# 2026-07-30 - 小欧 - #13:llm_data"单位→次"与schema描述对齐
# 2026-07-30 - 小欧 - #26:summary方向改中文(向上/向下)
# 2026-07-31 - 小欧 - 三堂会审修复B25:amount<=0静默无操作,改返回错误提示amount必须为正整数
# 2026-07-31 - 小欧 - 三堂会审增强:schema层MouseScrollInput.amount加ge=1约束(由desktop_schema.py补),运行时guard与schema双重防御
# 2026-07-31 - 小欧 - 三堂会审修复:amount非int(如"ten")时原 amount<=0 抛TypeError崩溃,加类型守卫返回错误提示(与schema ge=1双重防御,LLM直接调函数路径不受Pydantic保护)
# 2026-08-05 - 小欧 - 三堂会审修复#4: direction 无运行时校验(非down值被静默当"上"), 加 up/down 校验与 schema Literal 双重防御
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - Phase1: status.message 收敛为三态词; 滚动细节保留在summary/detail/hint

import time as _time_mod
from typing import Any, Dict

from app.logger import logger
from app.tools.desktop.desktop_register import check_pyautogui_available
from app.tools.tool_constants import ERR_DESKTOP_MOUSE_SCROLL
from app.tools.tool_response import build_error, build_success


def _build_mouse_scroll_llm_data(exec_code: str, duration_ms: int, direction: str = "", amount: int = 0,
                                  err_code: str = "", detail: str = "", hint: str = "") -> dict:
    """mouse_scroll的llm_data构建函数 — 小健 2026-06-22 — 小欧 2026-07-05 加hint参数"""
    if exec_code == "error":
        return {
            "summary": "鼠标滚动，失败",
            "action": {"tool": "mouse_scroll", "tool_zh": "鼠标滚动", "params": {"direction": direction, "amount": amount}},
            "status": {"exec_code": "error", "message": "失败", "code": err_code or ERR_DESKTOP_MOUSE_SCROLL, "detail": detail, "hint": hint if hint else "请检查滚动参数"},
            "duration_ms": duration_ms, "metrics": {},
        }
    direction_cn = {"up": "向上", "down": "向下"}.get(direction, direction)
    return {
        "summary": f"鼠标滚动，成功：{direction_cn}，滚动{amount}次",  # 2026-10-14 小欧 - summary 统一口径: 完成改成功, 半角逗号改全角 — 小欧-2026-10-14
        "action": {"tool": "mouse_scroll", "tool_zh": "鼠标滚动", "params": {"direction": direction, "amount": amount}},
        "status": {"exec_code": "success", "message": "成功", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms, "metrics": {},
    }


def mouse_scroll(direction: str = "down", amount: int = 3) -> Dict[str, Any]:
    """鼠标滚轮滚动 — 小健 2026-06-22 拆分独立文件 — 小健 2026-06-22 修复计时铁规"""
    t0 = _time_mod.perf_counter()
    # 2026-08-05 小欧 #4: direction 运行时校验(防 LLM 传大写/非法方向被静默当"上")
    if direction not in ("up", "down"):
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_mouse_scroll_llm_data("error", duration_ms, direction, amount, err_code=ERR_DESKTOP_MOUSE_SCROLL, detail="direction必须为up或down", hint="请提供有效的滚动方向:up(向上)或down(向下)")
        return build_error(data={}, llm_data=llm_data)
    if not isinstance(amount, int) or isinstance(amount, bool):
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_mouse_scroll_llm_data("error", duration_ms, direction, amount, err_code=ERR_DESKTOP_MOUSE_SCROLL, detail="amount必须为正整数", hint="请提供大于0的整数滚动次数,amount必须为正整数")
        return build_error(data={}, llm_data=llm_data)
    if amount <= 0:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_mouse_scroll_llm_data("error", duration_ms, direction, amount, err_code=ERR_DESKTOP_MOUSE_SCROLL, detail="amount必须为正整数", hint="请提供大于0的滚动次数,amount必须为正整数")
        return build_error(data={}, llm_data=llm_data)
    if not check_pyautogui_available():
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        logger.error("mouse_scroll: pyautogui未安装,工具暂时不能使用。请执行: pip install pyautogui")
        return build_error(data={}, llm_data=_build_mouse_scroll_llm_data("error", duration_ms, direction, amount, "ERR_NO_PYAUTOGUI", hint="工具暂时不能使用:需要安装pyautogui库,请执行: pip install pyautogui"))
    try:
        import pyautogui
        scroll_amount = -amount if direction == "down" else amount
        pyautogui.scroll(scroll_amount)
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        data = {}
        llm_data = _build_mouse_scroll_llm_data("success", duration_ms, direction, amount)
        # ---- observation_formatter route -------------------------------------------
        # branch: #0 空data
        # trigger: data 为 {}
        # handler: 直接返回空字符串
        # file:    observation_formatter.py:73-74
        # ------------------------------------------------------------------------------
        return build_success(data=data, llm_data=llm_data)
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_mouse_scroll_llm_data("error", duration_ms, direction, amount, detail=str(e), hint="请检查滚动方向和数值参数是否正确")
        return build_error(data={}, llm_data=llm_data)


__all__ = ["mouse_scroll"]
