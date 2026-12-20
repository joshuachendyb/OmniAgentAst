# -*- coding: utf-8 -*-
"""
background_tasks — fire-and-forget 后台协程的统一生成口 — 小欧 2026-11-03
病根: 裸 asyncio.create_task 只被事件循环弱引用(CPython 文档明示), 挂起中的任务
     可被 GC 中途销毁, 销毁不走 except → 后台落盘/统计静默丢失。
纪律: 统一走 spawn_bg() 由模块级集合持强引用, done 自动 discard 防集合泄漏。
"""
# 编辑历史:
# 2026-11-03 - 小欧 - 新建: main.py 四处"存引用防 GC"注释立规与 agent_runner._background_tasks
#   (set + done 回调 discard, 2026-07-13 会审产物)同款模式收口为公用件; 首接入 monitoring/middleware.py
# 2026-12-20 - 小欧 - 新增 await_shielded: 自 agent_runner._persist_final 逐字迁入
#   (shield 薄壳 + 二次 cancel 降级 + 孤儿任务异常必达 retrieve), 归位通用异步工具, 语义零变化

import asyncio
from typing import Any, Coroutine

from app.logger import logger

# 在跑的后台任务强引用集合(防 GC 中途销毁); done 由回调自动摘除, 不泄漏
_BG_TASKS: set = set()


def _on_done(task: asyncio.Task) -> None:
    _BG_TASKS.discard(task)
    # 未被 cancel 的任务咬取消化一次 exception(): 防全局 "Task exception was never
    # retrieved" 日志噪音(agent_runner 同款); 消费方协议为任务内自捕获落日志
    if not task.cancelled():
        task.exception()


def spawn_bg(coro: Coroutine[Any, Any, Any]) -> asyncio.Task:
    """生成引用受保护的后台任务 — 代替裸 asyncio.create_task — 小欧 2026-11-03

    语义与 create_task 相同(立即调度, 立即返回), 唯一差异: 本模块集合持强引用,
    done 回调摘除; 挂起中的任务不再可能被 GC 中途销毁。
    """
    task = asyncio.create_task(coro)
    _BG_TASKS.add(task)
    task.add_done_callback(_on_done)
    return task


async def await_shielded(coro: Coroutine[Any, Any, Any]) -> Any:
    """等待协程完成, 外层被取消也不半途丢弃(shield + 一次重试) — 小欧 2026-12-20

    自 agent_runner._persist_final 逐字迁入的通用异步工具, 用于"终态关键写":
      - shield 首次被 cancel 打断时, 内层任务已脱离外层继续执行;
      - 立即重试 await 内层一次(取消已消费, 通常直接等到完成);
      - 极端下再次被 cancel, 内层任务仍独立跑完(loop 存活即必达), done 回调确保异常
        必达 retrieve, 杜绝 "Task exception never retrieved" 日志噪声;
      - 等待有界由传入协程自身保证(如落库的锁退避上限), 本函数不额外加超时。
    返回内层结果; 双重 cancel 时返回 None(降级, 不 re-raise 防取消重入)。
    """
    task = asyncio.ensure_future(coro)
    # 孤儿task异常必达retrieve: 双重cancel下 await task 被 cancel 时内层 task 仍独立跑完,
    # done_callback 无条件调 t.exception() 标记异常已retrieve, 杜绝日志噪声
    task.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        try:
            return await task
        except asyncio.CancelledError:
            logger.debug("[await_shielded] 双重cancel, 孤儿task异常已由done_callback retrieve")
            return None
