# -*- coding: utf-8 -*-
"""
subagent — 子Agent委托工具实现（入口函数名 delegateagent 与工具名同源）
小欧 2026-11-27

核心逻辑：
  1. 从 ContextVar 取 delegate_callback（入口层注入）
  2. 调 callback(subagent_type, description, prompt, context, run_in_background, model)
  3. callback 内部：查 SubagentRegistry → 创建子 Agent → 跑 ReAct → 回传摘要 + usage（同步等待 / 后台异步）
  4. 工具层零越层：不 import services/agent，只消费 ContextVar 回调
小欧 2026-11-28 收口回调返回体形状：非字典回传走既有错误分支，摘要缺失按空串处理，
避免异常穿出工具入口
小欧 2026-11-28 异步委托：status=running 视为成功启动，返回 delegate_id，不误报失败；完成走 inbox
小欧 2026-11-28 参数对齐业界：agent_id→subagent_type、task→prompt、wait→run_in_background(bool 反转)，
  description 必填、model 仅 provider+model；工具函数形参名与 run_delegate 严格一致（透传链靠参数名）
"""
import time
from typing import Any, Dict, Optional

from app.tools.context import get_current_delegate_callback
from app.tools.tool_response import build_error, build_success


async def delegateagent(
    subagent_type: str,
    prompt: str,
    description: str = "",
    context: Optional[Dict[str, Any]] = None,
    run_in_background: bool = False,
    model: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """委托子 Agent 执行任务 — 工具入口"""
    start = time.time()

    # 取回调（tool_executor 入口层注入）
    callback = get_current_delegate_callback()
    if callback is None:
        return build_error(llm_data={
            "summary": "subagent，失败：委托通道未注入",
            "action": {"tool": "subagent", "tool_zh": "委派", "params": {}},
            "status": {"exec_code": "error", "message": "失败",
                       "detail": "无可用 delegate_callback",
                       "hint": "请确认当前运行环境支持多 Agent 委托"},
        })

    try:
        result = await callback(subagent_type=subagent_type, prompt=prompt, description=description,
                                context=context, run_in_background=run_in_background, model=model)
        if not isinstance(result, dict):
            raise TypeError(f"委托回调返回非法形状: {type(result).__name__}")
    except Exception as e:
        return build_error(llm_data={
            "summary": f"subagent，失败：子 Agent 执行异常 {e}",
            "action": {"tool": "subagent", "tool_zh": "委派", "params": {}},
            "status": {"exec_code": "error", "message": "失败",
                       "detail": f"子 Agent 内部错误: {e}",
                       "hint": "可换其他 subagent_type 重试或自行处理"},
        })

    duration_ms = int((time.time() - start) * 1000)

    # result 结构由 callback 保证: {"summary", "usage", "status", "steps"}，llm_data 统一走项目契约
    status = result.get("status", "failed")
    # 小欧 2026-11-28 - 异步委托：running 是成功启动，不是失败；完成经 inbox 回灌
    if status == "running":
        return build_success(
            data={
                "subagent_type": subagent_type,
                "description": description,
                "status": "running",
                "delegate_id": result.get("delegate_id", ""),
                "summary": result.get("summary", ""),
            },
            llm_data={
                "summary": f"委托子Agent({subagent_type})[{description}]已后台启动: {result.get('delegate_id', '')}",
                "action": {"tool": "subagent", "tool_zh": "委派",
                           "params": {"subagent_type": subagent_type}},
                "status": {"exec_code": "success", "message": "已启动"},
            },
            other_data={"duration_ms": duration_ms},
        )
    if status == "success":
        _summary = result.get("summary") or ""
        return build_success(
            data={
                "subagent_type": subagent_type,
                "description": description,
                "summary": _summary,
                "usage": result.get("usage", {}),
                "steps": result.get("steps", 0),
            },
            llm_data={
                "summary": f"委托子Agent({subagent_type})[{description}]完成: {_summary[:120]}",
                "action": {"tool": "subagent", "tool_zh": "委派",
                           "params": {"subagent_type": subagent_type}},
                "status": {"exec_code": "success", "message": "成功"},
            },
            other_data={"duration_ms": duration_ms},
        )
    else:
        # 失败也带上 usage：子 Agent 可能已烧掉几步 token，父侧仍要记账
        return build_error(
            data={
                "subagent_type": subagent_type,
                "usage": result.get("usage", {}),
                "steps": result.get("steps", 0),
            },
            llm_data={
                "summary": f"subagent，失败：子Agent({subagent_type})执行未成功",
                "action": {"tool": "subagent", "tool_zh": "委派", "params": {}},
                "status": {"exec_code": "error", "message": "失败",
                           "detail": result.get("summary") or "未知原因",
                           "hint": "可检查任务描述是否清晰后重试，或自行处理"},
            },
            other_data={"duration_ms": duration_ms},
        )
