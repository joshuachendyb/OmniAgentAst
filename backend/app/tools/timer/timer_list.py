
# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
"""
timer_list — 列出所有定时器
【2026-06-22 小健】从 timer_tools.py 拆分为独立文件
编辑历史:
# 2026-07-24 - 小欧 - timers[:5] → TIMER_LIST_OUTPARM_LIMIT_TIMER_IDS(魔数→命名常量)
# 2026-08-05 - 小欧 - 修复: DB数据并入后统一按trigger_at排序(此前混排); data层保持完整列表(预览限制仅限metrics,见常量注释"预览数量")
# 2026-08-21 - 小欧 - 任务计数单口径(按文档设计落地, 文档漏此文件): db.get_conn("operations")→db.get_conn("timers"),
#   定时器查询切换到 timers.db 独立库(SRP), 与 writer(timer_set/timer_clear)保持读写同库一致性 — 小欧 2026-08-21
# 2026-10-12 小欧 - tool_zh改短名词（北京老陈令）: 列出定时器→列定时器
# 2026-11-25 商量 - 持久调度器(3.5): 内存与DB两路输出补 session_id(定时器触发时回的会话), 便于核对归属
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics
import time as _time_mod
from typing import Any, Dict

from app.db import db
from app.tools.timer.timer_set import _timer_callbacks, _timer_lock
from app.tools.tool_constants import ERR_TIMER_LIST, TIMER_LIST_OUTPARM_LIMIT_TIMER_IDS
from app.tools.tool_response import build_error, build_success


def _build_timer_list_llm_data(exec_code: str, duration_ms: int, count: int, ids: list, detail: str = "", hint: str = "") -> dict:
    """timer_list的llm_data构建函数 — 小健 2026-06-22 — 小欧 2026-07-05 新增hint"""
    if exec_code == "error":
        return {
            "summary": "列定时器，失败",
            "action": {"tool": "timer_list", "tool_zh": "列定时器", "params": {}},
            "status": {"exec_code": "error", "message": "失败", "code": ERR_TIMER_LIST, "detail": detail, "hint": hint if hint else "请检查定时器状态"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    return {
        "summary": f"列定时器，成功：共{count}个",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(列定时器) — 小欧-2026-10-14
        "action": {"tool": "timer_list", "tool_zh": "列定时器", "params": {}},
        "status": {"exec_code": "success", "message": f"成功：共{count}个", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {"count": {"value": count, "text": f"{count}个"}},
    }


async def timer_list() -> Dict[str, Any]:
    """列出所有活跃定时器 — 小健 2026-06-22 拆分独立文件 — 小欧 2026-07-10 async+锁"""
    t0 = _time_mod.perf_counter()
    try:
        async with _timer_lock:
            timers = []
            for timer_id, info in _timer_callbacks.items():
                timers.append({
                    "timer_id": timer_id,
                    "callback": info.get("callback", ""),
                    "session_id": info.get("session_id", ""),  # 2026-11-25 商量 - 触发时回的会话
                    "created_at": info.get("created_at", ""),
                    "trigger_at": info.get("trigger_at", ""),
                    "status": "active",
                })
        try:
            with db.get_conn("timers") as conn:
                rows = conn.execute("SELECT timer_id, callback, session_id, created_at, trigger_at, triggered_at, status FROM timers ORDER BY created_at DESC LIMIT 50").fetchall()
                for r in rows:
                    d = dict(r)
                    if not any(t["timer_id"] == d["timer_id"] for t in timers):
                        timers.append({
                            "timer_id": d["timer_id"],
                            "callback": d["callback"],
                            "session_id": d["session_id"] or "",  # 2026-11-25 商量
                            "created_at": d["created_at"],
                            "trigger_at": d["trigger_at"],
                            "triggered_at": d["triggered_at"],
                            "status": d["status"],
                        })
        except Exception:
            pass
        # 内存与DB数据合并后统一按触发时间排序，保证整体有序 — 小欧 2026-08-05
        timers.sort(key=lambda x: x.get("trigger_at", ""))
        # data 返回完整列表(含新建定时器,不被预览限制截断); 预览限制仅用于 metrics 的 timer_id 预览 — 小欧 2026-08-05
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_timer_list_llm_data("success", duration_ms, len(timers), [t["timer_id"] for t in timers[:TIMER_LIST_OUTPARM_LIMIT_TIMER_IDS]])
        # ---- observation_formatter route -------------------------------------------
        # branch: #21 fallback
        # trigger: 无专用分支匹配 — "timers" 键
        # handler: _format_scalar_data(data) — key | value 单行列表
        # file:    observation_formatter.py:214
        # ------------------------------------------------------------------------------
        return build_success(data={"timers": timers}, llm_data=llm_data)
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_timer_list_llm_data("error", duration_ms, 0, [], detail=str(e), hint="请检查定时器状态")
        return build_error(data={}, llm_data=llm_data)


__all__ = ["timer_list"]

