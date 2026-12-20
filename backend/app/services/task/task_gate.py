# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-20 - 小欧 - 新建: 自 agent_runner 迁入进程级 chat 并发闸门(_TASK_GATE/_TASK_GATE_LIMIT/
#   _task_gate → chat_task_gate), 调度策略归位 task 层; agent_runner.run_agent_gated 仅做接线。
#   配置热更语义不变(全空闲点重建, 不丢等待队列), 逻辑逐字搬迁
"""
task_gate — chat 任务并发闸门(进程级惰性单例)

职责: 只回答"当前允许几个 chat 任务同时跑、超限在哪排队", 不感知 agent 如何运行。
上限唯一真源: hub.capacity(KIND_CHAT)(即 tuning.concurrency.task_hub_kind_max.chat)。
Hub 只记账, 本闸门是 chat 配额的唯一执行点。

2026-12-20 小欧: 自 agent_runner 迁入(纯搬移), 让 agent 运行壳只负责接线。
"""

import asyncio
from typing import Optional

from app.logger import logger
from app.services.task.task_constant import KIND_CHAT
from app.services.task.task_hub import hub

# 进程内 agent 任务并发闸门(惰性单例)
#   惰性创建: 不在导入期绑定事件循环(模块导入可能早于 loop), 首次调用时建。
#   配置热更: 上限变化时仅在闸门全空闲时重建, 不丢等待队列。
_TASK_GATE: Optional[asyncio.Semaphore] = None
_TASK_GATE_LIMIT: Optional[int] = None


def chat_task_gate() -> asyncio.Semaphore:
    """取并发闸门单例(惰性), 配置热更在全空闲点生效

    chat 配额唯一执行点是本闸门(排队), Hub 只记账不二次判定; 上限读 `hub.capacity(chat)`。
    """
    global _TASK_GATE, _TASK_GATE_LIMIT
    want = hub.capacity(KIND_CHAT)
    if _TASK_GATE is None:
        _TASK_GATE = asyncio.Semaphore(want)
        _TASK_GATE_LIMIT = want
        logger.info(f"[TaskGate] chat 并发闸门初始化: 上限 {want}")
    elif want != _TASK_GATE_LIMIT and _TASK_GATE._value == _TASK_GATE_LIMIT:
        # 全空闲(持有数=0)才重建: 有等待者时重建会丢队列, 延后到下一个空闲点
        _TASK_GATE = asyncio.Semaphore(want)
        _TASK_GATE_LIMIT = want
        logger.info(f"[TaskGate] chat 并发闸门按配置热更: 上限 {want}")
    return _TASK_GATE
