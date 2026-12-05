# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-05 小欧 新建: 治理层 E2E 专用辅助 — 统一快照端点/事件流订阅/链路信封读取,
#   供 E2E-90~95 复用(DRY, 与 e2e_helpers 同范式, 测试代码不入库)。
"""治理层 E2E 辅助: bg-tasks 快照 + /chat/events 生命周期信封订阅。"""
import asyncio
import json
from typing import Any, Dict, List, Optional

import httpx

from e2emodel.e2e_helpers import API_PREFIX, AUTH_HEADERS, BASE_URL


async def get_bg_tasks(session_id: Optional[str] = None,
                       include_terminal: bool = True,
                       include_metrics: bool = False) -> Dict[str, Any]:
    """GET /chat/bg-tasks 快照。返回后端原始 JSON(success/items[/metrics])。"""
    params = {}
    if session_id:
        params["session_id"] = session_id
    if include_terminal:
        params["include_terminal"] = "1"
    if include_metrics:
        params["include_metrics"] = "1"
    async with httpx.AsyncClient(timeout=20, headers=AUTH_HEADERS) as c:
        r = await c.get(f"{BASE_URL}{API_PREFIX}/chat/bg-tasks", params=params)
        r.raise_for_status()
        return r.json()


async def delete_session(session_id: str) -> bool:
    """DELETE /sessions/{id}(删会话级联)。"""
    async with httpx.AsyncClient(timeout=20, headers=AUTH_HEADERS) as c:
        r = await c.delete(f"{BASE_URL}{API_PREFIX}/sessions/{session_id}")
        return r.status_code < 400


async def collect_lifecycle_events(seconds: float = 30.0,
                                   stop_types: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """订阅 GET /chat/events, 收集生命周期信封(task_started/task_status_changed/task_ended)。

    stop_types: 收到全部指定 type 后提前结束(避免长等待); 缺省收满 seconds。
    用 asyncio.wait_for 强制限时——SSE 常驻流 aiter_lines() 无内置超时, 不包会永久挂起。
    """
    events: List[Dict[str, Any]] = []
    stop = set(stop_types or [])

    async def _read() -> None:
        async with httpx.AsyncClient(timeout=None, headers=AUTH_HEADERS) as c:
            try:
                async with c.stream("GET", f"{BASE_URL}{API_PREFIX}/chat/events") as resp:
                    if resp.status_code != 200:
                        return
                    async for line in resp.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if not raw:
                            continue
                        try:
                            ev = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        if ev.get("type") in ("task_started", "task_status_changed", "task_ended"):
                            events.append(ev)
                        if stop and stop <= {e.get("type") for e in events}:
                            break
            except (httpx.HTTPError, asyncio.CancelledError):
                return

    try:
        await asyncio.wait_for(_read(), timeout=seconds)
    except asyncio.TimeoutError:
        pass  # 到达观察窗, 返回已收事件
    return events


async def cancel_chat_task(task_id: str, session_id: Optional[str] = None) -> Dict[str, Any]:
    """POST /chat/stream/cancel/{task_id} 取消 chat 任务。"""
    url = f"{BASE_URL}{API_PREFIX}/chat/stream/cancel/{task_id}"
    if session_id:
        url += f"?session_id={session_id}"
    async with httpx.AsyncClient(timeout=20, headers=AUTH_HEADERS) as c:
        r = await c.post(url)
        return {"status": r.status_code, "body": r.json() if r.content else {}}


async def wait_for_bg_task(session_id: str, key_prefix: str,
                           timeout: float = 90.0,
                           wanted_state: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """轮询快照直到出现指定前缀的台账项(可选等其到 wanted_state)。"""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        data = await get_bg_tasks(session_id, include_terminal=True)
        for item in data.get("items", []):
            if item.get("task_key", "").startswith(key_prefix):
                if wanted_state is None or item.get("state") == wanted_state:
                    return item
        await asyncio.sleep(1.0)
    return None
