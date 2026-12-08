# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
# 编辑历史:
# 2026-08-21 - 小欧 - 11.6.1: success分支调 with_artifact_file 声明产出物(截图文件)
# 2026-10-16 - 小欧 - tool去检查化: 删 validate_path 合法性检查(归路径安全层), 仅留 for_write 大文件警告。
# 2026-10-17 小欧 - 接入 path_utils.check_path_four_level 四级合法性总入口(输出目标用 WRITE)
# 2026-11-21 小欧 - 产物声明迁出 tool_response: 改 declare_artifact_file 挂 other_data["artifacts"],
#   条目补 form(file/dir/url) 形态(五字段契约见 app/utils/artifacts.py) — 小欧-2026-11-21
"""
screen_capture — 屏幕截图
【2026-06-22 小健】从 desktop_tools.py/desktop_gui_tools.py 拆分为独立文件
"""
# 2026-07-30 - 小欧 - #9:修复llm_data summary monitor_count=0时空洞Bug
# 2026-07-30 - 小欧 - #14/#20:dest类型str→Optional[str]; #15:error区分模式; #16/#19:去除_act_params中None值; #17:snapshot except补dest; #18:display=0报错不静默fallback
# 2026-07-30 - 小欧 - #2:hint区分依赖错误vs运行时错误,非依赖错误不再提示安装库
# 2026-07-30 - 小欧 - #7:region/dest类型hint统一Optional; #8:PIL import加ImportError处理
# 2026-07-31 - 小欧 - 修复B3:Pillow缺失时hint误导为装mss/pyautogui,改单独提示安装Pillow
# 2026-07-31 - 小欧 - 修复B23:data去掉"display": None冗余键(截图模式display_val为空)
# 2026-08-05 - 小欧 - 修复#5: dest=""空串绕过主函数校验后 Path("").mkdir() 报含糊错误, _screenshot/_snapshot 的 if dest is None 统一改 if not dest(空串也走临时路径)

# 2026-11-15 小欧 - 截图失败时回传失败参数: 原取出即丢弃, LLM 拿不到失败入参无法自纠, 现随错误体回传
# 2026-12-08 小欧 - Phase1: status.message 收敛为三态词; 失败/成功不再携带摘要细节
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
import os
import time as _time_mod
from pathlib import Path
from typing import Any, Dict, Optional

from app.logger import logger
from app.tools.tool_constants import ERR_SCREEN_SNAPSHOT, ERR_SCREENSHOT
from app.tools.tool_response import build_error, build_success
from app.utils.artifacts import declare_artifact_file  # 产物声明(五字段契约) — 小欧 2026-11-21
from app.utils.path_utils import (  # 2026-10-17 小欧 - 路径四级合法性总入口
    OpCategory,
    check_path_four_level,
    get_tool_dir,
    validate_path_for_write,  # 2026-10-16 小欧 - 仅业务警告, 合法性归路径安全层
)
from app.utils.time_utils import timestamp_for_filename


def _build_screen_capture_llm_data(exec_code: str, duration_ms: int, dest: Optional[str] = None, region=None,
                                    display: Optional[int] = None, monitor_count: int = 0,
                                    err_code: str = "", detail: str = "", hint: str = "") -> dict:
    """screen_capture的llm_data构建函数 — 小健 2026-06-22 — 小欧 2026-07-05 补dest入_act_params — 小欧 2026-07-05 加hint参数"""
    _act_params = {}
    if region is not None:
        _act_params["region"] = region
    if display is not None:
        _act_params["display"] = display
    if dest:
        _act_params["dest"] = dest
    if exec_code == "error":
        is_snapshot = (err_code == ERR_SCREEN_SNAPSHOT)
        mode = "多显示器" if is_snapshot else ""
        summary = f"{mode}屏幕截图，失败" if mode else "屏幕截图，失败"
        return {
            "summary": summary,
            "action": {"tool": "screen_capture", "tool_zh": "屏幕截图", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": err_code or ERR_SCREENSHOT, "detail": detail, "hint": hint if hint else "请检查屏幕显示设置和权限"},
            "duration_ms": duration_ms, "metrics": {},
        }
    metrics = {}
    if monitor_count > 0:
        metrics["monitors"] = {"value": monitor_count, "text": f"{monitor_count}个"}
        summary = f"屏幕截图，成功：已保存到{dest}（{monitor_count}个显示器）"  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(屏幕截图) — 小欧-2026-10-14
    else:
        summary = f"屏幕截图，成功：已保存到{dest}"
    return {
        "summary": summary,
        "action": {"tool": "screen_capture", "tool_zh": "屏幕截图", "params": _act_params},
        "status": {"exec_code": "success", "message": "成功", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms, "metrics": metrics,
    }


def _screenshot(dest: Optional[str] = None, region: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    """截取屏幕截图(内聚) — 小健 2026-06-22
    返回原始dict：成功 {"image_path": ...}，失败 {"error_detail": ..., "params": {...}}
    """
    try:
        import pyautogui
    except ImportError:
        logger.error("screen_capture._screenshot: pyautogui未安装,工具暂时不能使用。请执行: pip install pyautogui")
        return {"error_detail": "pyautogui库未安装,工具暂时不能使用", "params": {"library": "pyautogui"}}
    try:
        if not dest:  # dest为None或空串均生成默认输出路径 — 2026-11-20 小欧改走 get_tool_dir
            timestamp = timestamp_for_filename()
            dest = os.path.join(get_tool_dir("output"), f"screenshot_{timestamp}.png")

        if region:
            r = (region.get("x", 0), region.get("y", 0), region.get("width", 800), region.get("height", 600))
            img = pyautogui.screenshot(region=r)
        else:
            img = pyautogui.screenshot()

        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        img.save(dest)
        return {"image_path": dest, "region": region}
    except Exception as e:
        return {"error_detail": str(e), "params": {"library": "pyautogui"}}


def _snapshot(display: int = 1, dest: Optional[str] = None) -> Dict[str, Any]:
    """获取完整桌面状态快照(内聚) — 小健 2026-06-22 — 小欧 2026-07-05 修复:接受dest参数
    返回原始dict：成功 {"image_path": ..., "display": ..., "monitors": ...}，失败 {"error_detail": ..., "params": {...}}
    """
    try:
        import mss
    except ImportError:
        try:
            import pyautogui
            if not dest:  # 空串也生成默认输出路径 — 2026-11-20 小欧改走 get_tool_dir
                timestamp = timestamp_for_filename()
                dest = os.path.join(get_tool_dir("output"), f"snapshot_{timestamp}.png")
            img = pyautogui.screenshot()
            img.save(dest)
            return {"image_path": dest, "display": display, "monitors": 0}
        except ImportError:
            logger.error("screen_capture._snapshot: mss/pyautogui均未安装,工具暂时不能使用。请执行: pip install mss")
            return {"error_detail": "需要安装 mss 或 pyautogui 库,工具暂时不能使用", "params": {"libraries": ["mss", "pyautogui"]}}
    try:
        if not dest:  # 空串也生成默认输出路径 — 2026-11-20 小欧改走 get_tool_dir
            timestamp = timestamp_for_filename()
            dest = os.path.join(get_tool_dir("output"), f"snapshot_{timestamp}.png")
        with mss.mss() as sct:
            monitors = sct.monitors
            if display < 1 or display >= len(monitors):
                err_params = {"display": display}
                if dest:
                    err_params["dest"] = dest
                return {"error_detail": f"无效的显示器编号: {display}, 有效范围1~{len(monitors)-1}", "params": err_params}
            mon_index = display
            img = sct.grab(monitors[mon_index])
            try:
                from PIL import Image
            except ImportError:
                logger.error("screen_capture._snapshot: Pillow未安装,请执行: pip install Pillow")
                return {"error_detail": "Pillow库未安装,工具暂时不能使用。请执行: pip install Pillow", "params": {"library": "Pillow"}}
            pil_img = Image.frombytes("RGB", img.size, img.bgra, "raw", "BGRX")
            pil_img.save(dest)
        return {"image_path": dest, "display": display, "monitors": len(monitors) - 1}
    except Exception as e:
        params = {"display": display}
        if dest:
            params["dest"] = dest
        return {"error_detail": str(e), "params": params}


def screen_capture(dest: Optional[str] = None, region: Optional[Dict[str, int]] = None, display: Optional[int] = None) -> Dict[str, Any]:
    """统一屏幕截图入口 — 小健 2026-06-22 拆分独立文件"""
    t0 = _time_mod.perf_counter()
    # 2026-10-17 小欧 - 路径检查走 check_path_four_level 四级合法性总入口(输出目标用 WRITE)
    if dest:
        ok, err = check_path_four_level(dest, OpCategory.WRITE)
        if not ok:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_screen_capture_llm_data("error", duration_ms, dest, detail=err, hint="请检查输出路径")
            return build_error(data={}, llm_data=llm_data)
    if dest:
        # 2026-10-16 小欧 - tool去检查化: 合法性由路径安全层唯一检查, 此处仅业务警告(大文件覆盖)
        _, _, warn = validate_path_for_write(dest)
        if warn:
            logger.warning(f"[screen_capture] {warn}")

    if display is not None:
        result = _snapshot(display=display, dest=dest)
    else:
        result = _screenshot(dest=dest, region=region)

    duration_ms = int((_time_mod.perf_counter() - t0) * 1000)

    if "error_detail" in result:
        error_detail = result.pop("error_detail")
        err_params = result.pop("params", {})
        if display is not None:
            err_code = ERR_SCREEN_SNAPSHOT
        else:
            err_code = ERR_SCREENSHOT
        is_dep_error = any(kw in error_detail for kw in ["未安装", "No module named", "ImportError"])
        if "Pillow" in error_detail:
            hint = "工具暂时不能使用:需要安装Pillow库,请执行: pip install Pillow"
        elif is_dep_error:
            hint = "工具暂时不能使用:需要安装依赖库(mss/pyautogui),请执行: pip install mss"
        else:
            hint = "请检查屏幕截图参数和系统权限"
        llm_data = _build_screen_capture_llm_data("error", duration_ms, dest=dest, region=region, display=display, err_code=err_code, detail=error_detail, hint=hint)
        # 2026-11-15 小欧 - 失败参数随错误体回传(原取出后丢弃, LLM 无法据失败参数自纠): 与网络请求工具错误体口径一致
        return build_error(data={"error_detail": error_detail, "params": err_params}, llm_data=llm_data)

    image_path = result.pop("image_path", "")
    region_val = result.pop("region", None)
    # =============================================================================
    # 数据设计：monitors 从 data pop 出，通过 llm_data.metrics 传入 summary
    # summary 示例: "截图保存到: /path/screenshot.png（2个显示器）"
    # — 小欧 2026-07-06 18:46:13
    # =============================================================================
    monitor_count = result.pop("monitors", 0)
    display_val = result.pop("display", None)
    llm_data = _build_screen_capture_llm_data("success", duration_ms, image_path, region=region_val, display=display_val, monitor_count=monitor_count)
    # ---- observation_formatter route -------------------------------------------
    # branch: #21 fallback (key:val)
    # trigger: 无上述20条分支匹配 — image_path/display/monitors 不命中专用分支
    # handler: _format_scalar_data(data) — key | value 单行列表
    # file:    observation_formatter.py:214
    # ------------------------------------------------------------------------------
    data = {"image_path": image_path}
    if display_val is not None:
        data["display"] = display_val
    return build_success(data=data, llm_data=llm_data,
                         other_data=declare_artifact_file({}, image_path))


__all__ = ["screen_capture"]
