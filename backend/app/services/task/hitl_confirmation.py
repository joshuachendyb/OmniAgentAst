# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-07-18 - 小欧 - 修复: wait_for_confirmation_result 超时返回加 expired=True 标记, 供 action_handler 分流超时/拒绝
# 2026-07-18 - 小欧 - 修复: _pending_confirmations 加 threading.Lock 防并发读写
# 2026-08-16 - 小欧 - S2: "信任本次会话"落库闭环——
#   _PendingConfirmation 加 tool_name 字段; create_confirmation 增 tool_name 透传参数;
#   resolve_confirmation confirm 成功+trust_session=True 时, 经 confirm_id 拆 task_id 反查 session_id(禁伪 agent.session_id)
#   落 insert_session_trust(chat_session_trust), 落库失败只留日志不影响确认结果
# 2026-08-17 - 小健 - T1修复: 落库用 normalize_tool_name(entry.tool_name) 规范名,
#   与豁免查询侧(action_handler 端 normalize)一致, 防止 LLM 以别名(write_text/writefile)提名时信任落库别名、
#   而查询用规范名导致漏配失效仍触发二次 HITL(与写保护修复同模式)。
# 2026-08-24 - 小欧 - 后端卡死修复收尾(offload): resolve_confirmation 为同步函数(API层直调),
#   "信任本次会话"旁路落库块改 daemon 线程投递(本块原为 fire-and-forget: 失败只留日志不影响确认结果),
#   调用线程零 sqlite3 I/O+锁重试 sleep, 落库语义不变
# 2026-09-02 - 小欧 - 会话信任功能修复:
#   resolve_confirmation 由同步函数改 async def, 信任落库由 daemon Thread 异步投递改 await db.atxn 同步提交(删Thread, API返回前信任行已落库零竞态);
#      反查 session_id 失败由静默跳过改 raise→atxn 回滚并告警(根因修复, 杜绝"勾信任却不落库"静默丢失);
#   _PendingConfirmation 增 path 字段; create_confirmation 增 path 透传参数(tool+path 精确信任落库)
# 2026-09-03 - 小欧 - 清理过期确认超时可配置化: _cleanup_stale_confirmations 改读
#   security.hitl_timeout(config.yaml优先, HITL_TIMEOUT 默认120兜底), 与真HITL确认超时同源。
# 2026-09-03 - 小欧 - HITL全链路补日志: create_confirmation/wait_for_confirmation/resolve_confirmation
#   _cleanup_stale_confirmations 四处关键路径补info/warning日志, 改前静默返回False无法排查confirm_id去向
# 2026-09-04 小健 第1阶段拆分: 内联落库逻辑→import trust.save_session_trust
#   [改法] resolve_confirmation内联落库逻辑替换为 from app.safety.trust import save_session_trust(路径已订正为终态; 日期/署名/描述原样)
#   [效果] DRY(落库逻辑集中在trust.py), hitl_confirmation.py职责更单一
# 2026-09-22 小欧 - constants.py 配置化迁移：import HITL 常量改别名 + 使用点改读 tuning 配置
# 2026-10-11 - 小欧 - 等待超时日志措辞去歧义: 等待结束处日志原写"[HITL] 确认超时", 易被读成
#   "工具执行慢", 改写为"确认窗口已关闭(未获人工授权)"。expired 返回值/键名/超时时长来源均不变,
#   仅日志措辞; 该措辞经 safety_gate 转译为 rejected.content 反馈给 LLM(同批 safety_gate 改动) — 小欧 2026-10-11
# 2026-10-14 小欧 - save_session_trust 改从 app.safety.trust 导入
# 2026-10-18 小欧 - 旧键残留修复: _cleanup_stale_confirmations 读口未随 security 分组迁移改名 ——
#   security.hitl_timeout → security.hitl.timeout; 改前 registry 只出后者, 本处恒读不到(恒走常量),
#   过期清理判据与真 HITL 确认超时不再同源。
# 2026-10-18 小欧 - 注释精简冗余标注(S2/T1/超时配置化/路径订正 四处, 技术说明与日期署名原样保留)。
# 2026-11-03 小欧 - 确认失效/重复确认/窗口关闭三处 WARNING→DEBUG/INFO(请求侧状态与正常超时) — 小欧-2026-11-03
# 2026-11-24 商量 - 新增 HITL 待处理广播: create_confirmation/resolve_confirmation 经 event_bus 播报 hitl_pending/hitl_settled 信封; 新增 list_pending_confirmations 供前端对账(只返回 id+定位, 不含弹窗正文)
# 2026-11-27 12:00:19 小欧 - 多目标一次确认全授: _PendingConfirmation.paths 存全部授权根,
#   resolve_confirmation 逐行落信任; create_confirmation 增 paths 形参 — 小欧-2026-11-27
# 2026-11-27 小欧 - 待确认条目收敛为 paths 单源: 删 path 字段与 resolve 兜底分支(create 已折算),
#   避免"path/paths 双字段、到底哪个落库"两处判断 — 小欧-2026-11-27
# 2026-11-29 18:28:29 小欧 - hitl_settled 广播补齐定位信息: 改走 publish_for_task 与 pending 同路径,
#   信封补齐 session_id 与 task_id(原 publish_event 传 None 使 session_id 恒缺失) — 小欧-2026-11-29
# 2026-12-13 小欧 - pending/settled 广播改统一信封: 内容进 payload, kind 改名 hitl_kind(避与外壳 kind=chat 冲突) — 小欧-2026-12-13
# 2026-12-13 小欧 - 事件名与清理节拍常量收口至 task_constant 单源(与 question 同名同值双源已消), 本模块改导入复用
# 2026-12-13 小欧 - pending 项 path 恒空修复: paths 收敛删除 path 字段后 list 仍取 entry.path 恒空,
#   改由 paths 单源派生(path 取首项, paths 下发全量); create 广播同由已存 paths 派生, 只传 paths 的调用方不再丢路径 — 小欧-2026-12-13
# 2026-12-14 小欧 - task_constant 导入多行化整理(无逻辑变更)
"""
hitl_confirmation — HITL人工确认机制(业务逻辑层)

从 app.api.v1.chat.confirm_operation 下沉而来,消除服务层→API层的反向依赖。
API层仅保留路由函数confirm_operation,业务逻辑全部在此。

小沈 2026-06-17

编辑历史:
  2026-07-14 小欧 集中MAX_PENDING_CONFIRMATIONS至app.constants(代码变迁遗留,非功能退化,同步改导入)
"""

import asyncio
import threading
import time
from dataclasses import dataclass
from typing import Dict, Optional, Tuple
from uuid import uuid4

from app.config import get_config
from app.constants import HITL_TIMEOUT as _D_HITL_TIMEOUT
from app.constants import MAX_PENDING_CONFIRMATIONS as _D_MAX_CONFIRM
from app.logger import logger
from app.services.task.event_bus import publish_for_task  # 商量 2026-11-24: HITL 待处理广播
from app.services.task.task_constant import (  # 2026-12-13 小欧 - 收口至 task_constant 单源
    _CLEANUP_INTERVAL,
    EVENT_HITL_PENDING,
    EVENT_HITL_SETTLED,
)
from app.services.task.task_runtime import check_cancelled


@dataclass
class _PendingConfirmation:
    """待确认请求"""
    future: asyncio.Future
    created_at: float
    tool_name: str = ""  # ②-5 S2(10.1.7②-5): tool_name 随 create_confirmation 透传, 供 trust 落库 — 小欧 2026-08-16
    paths: Tuple[str, ...] = ()  # 全部授权根(单源, 单路径确认亦折算入此): 一次确认逐行落信任 — 小欧-2026-11-27
# 注: MAX_PENDING_CONFIRMATIONS 已集中迁移至 app.constants(2026-07-14 小欧)
# 修复: 加锁防并发读写_pending_confirmations — 小欧 2026-07-18
_pending_confirmations: Dict[str, _PendingConfirmation] = {}
_pending_lock = threading.Lock()
_last_cleanup_time: float = 0.0


def _cleanup_stale_confirmations():
    """清理过期/已完成的确认请求（防止内存泄漏）"""
    global _last_cleanup_time
    now = time.time()

    if now - _last_cleanup_time < _CLEANUP_INTERVAL:
        return

    _last_cleanup_time = now
    from app.config import (
        get_config as _get_cfg_cln,  # 对应 config.yaml security.hitl.timeout(过期清理判据与确认等待同源,默认120); 兜底常量 HITL_TIMEOUT — 小欧 2026-09-03
    )
    _hitl_timeout = int(float(_get_cfg_cln().get("security.hitl.timeout", _D_HITL_TIMEOUT)))
    with _pending_lock:
        stale = [k for k, v in _pending_confirmations.items()
                 if v.future.done() or now - v.created_at > _hitl_timeout]
        for k in stale:
            _pending_confirmations.pop(k, None)
        # 2026-09-03 小欧: 清理补日志 — 改前静默清理, 无法追踪confirm_id生命周期
        if stale:
            logger.info(f"[HITL] 清理过期confirm: {stale}, hitl_timeout={_hitl_timeout}s")


async def create_confirmation(task_id: str, tool_name: str = "", path: Optional[str] = None,
                              paths: Tuple[str, ...] = ()) -> str:
    """
    创建确认请求，返回confirm_id

    在action_handler中调用，先创建再发射MetaStep

    小沈 2026-06-17 从confirm_operation.py下沉
    2026-08-16 小欧 S2(10.1.7②-5): 增 tool_name 透传参数, 存入 _PendingConfirmation
    供 trust 落库(confirm 成功回调经 task_id 反查 session_id 后写 chat_session_trust)
       2026-09-02 小欧 v1.5: 增 path 透传参数, 存入 _PendingConfirmation,
    供 tool+path 精确信任落库(check_session_trust 前缀递归匹配豁免)
    """
    _cleanup_stale_confirmations()
    with _pending_lock:
        _max_confirm = get_config().get("security.hitl.timing.max_pending_confirmations", _D_MAX_CONFIRM)  # 2026-12-12 小欧 - 旧键 tuning.hitl.max_pending_confirmations 废弃 — 小欧-2026-12-12
        if len(_pending_confirmations) >= _max_confirm:
            raise RuntimeError(f"待确认操作数已达上限({_max_confirm})")

        confirm_id = f"{task_id}:{uuid4().hex[:8]}"
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        _scope_paths = paths or ((path,) if path else ())
        _pending_confirmations[confirm_id] = _PendingConfirmation(
            future=future, created_at=time.time(), tool_name=tool_name,
            paths=_scope_paths,
        )
        # 2026-09-03 小欧: create_confirmation补日志 — 确认confirm_id生命周期起点
        logger.info(f"[HITL] 创建confirm: confirm_id={confirm_id}, tool={tool_name}, path={path}")
    # 2026-11-24 商量 - HITL 待处理广播: 多端/后台标签页即时可见待确认项(信封不含正文, 前端按 confirm_id 拉详情)
    publish_for_task(EVENT_HITL_PENDING, task_id, {
        "payload": {
            "hitl_id": confirm_id,
            "hitl_kind": "confirm",
            "tool_name": tool_name,
            "path": _scope_paths[0] if _scope_paths else "",
            "paths": list(_scope_paths),
        },
    })
    return confirm_id


async def wait_for_confirmation_result(confirm_id: str, timeout: int = 120) -> Dict:
    """
    等待用户确认结果

    在action_handler中调用，等待前端弹窗的用户选择

    Returns:
        {"confirmed": bool, "trust_session": bool}

    小沈 2026-06-17 从confirm_operation.py下沉
    chendyg 2026-06-26 修复: 等待确认时检查任务取消状态
    """
    with _pending_lock:
        entry = _pending_confirmations.get(confirm_id)
    if entry is None:
        # 2026-09-03 小欧: entry=None补日志 — 改前静默返回False, 无法区分"不存在"和"已处理"
        logger.debug(f"[HITL] wait_for_confirmation: entry=None confirm_id={confirm_id}")  # 2026-11-03 小欧: 确认已失效, 降 DEBUG
        return {"confirmed": False, "trust_session": False}

    try:
        # 修复: 等待确认期间检查任务是否已取消 — chendyg 2026-06-26
        task_id = confirm_id.split(":")[0] if ":" in confirm_id else ""
        check_interval = 2
        elapsed = 0
        while elapsed < timeout:
            wait_time = min(check_interval, timeout - elapsed)
            try:
                result = await asyncio.wait_for(
                    asyncio.shield(entry.future), timeout=wait_time,
                )
                return result
            except asyncio.TimeoutError:
                elapsed += wait_time
                if task_id and await check_cancelled(task_id):
                    logger.info(f"[HITL] 任务已取消,终止确认等待: confirm_id={confirm_id}")
                    return {"confirmed": False, "trust_session": False}
           # 2026-10-11 小欧 - 日志措辞对齐: expired 的语义是"确认窗口关闭、未收到人工授权",
        #   与工具执行耗时无关; 原写"确认超时"易被误读为工具慢。键名/返回值不变。
        logger.info(f"[HITL] 确认窗口已关闭(未获人工授权): confirm_id={confirm_id}, timeout={timeout}s")  # 2026-11-03 小欧: 超时拒属正常流程, 降 INFO
        return {"confirmed": False, "trust_session": False, "expired": True}
    finally:
        with _pending_lock:
            _pending_confirmations.pop(confirm_id, None)


async def resolve_confirmation(confirm_id: str, confirmed: bool, trust_session: bool) -> bool:
    """
    解除确认等待(由API层路由调用)

    Returns:
        True=成功解除, False=confirm_id不存在或已处理

    小沈 2026-06-17 从confirm_operation.py下沉
    2026-09-02 小欧 5.1/3.2修复: 同步函数改 async; 信任落库由 daemon Thread 异步投递
    改 await db.atxn 同步提交, API 返回前信任行已落库(零竞态强一致, 删 Thread);
    反查 session_id 失败由静默跳过改 raise→atxn 回滚并告警, 杜绝"勾信任却不落库"静默丢失;
     5.5(v1.5): 落库增 entry.path 透传, tool+path 精确信任
    """
    with _pending_lock:
        entry = _pending_confirmations.get(confirm_id)
    if entry is None:
        # 2026-09-03 小欧: entry=None补日志 — 改前静默返回False, 无法排查confirm_id去向
        logger.debug(f"[HITL] resolve_confirmation: entry=None confirm_id={confirm_id}")  # 2026-11-03 小欧: 确认已失效, 降 DEBUG
        return False

    if entry.future.done():
        # 2026-09-03 小欧: future.done()补日志 — 改前静默返回False, 无法确认是否已超时/已resolve
        logger.debug(f"[HITL] resolve_confirmation: future已done confirm_id={confirm_id}")  # 2026-11-03 小欧: 重复确认, 降 DEBUG
        return False

    _task_id = confirm_id.split(":")[0] if ":" in confirm_id else ""

    entry.future.set_result({"confirmed": confirmed, "trust_session": trust_session})

    if confirmed and trust_session and entry.tool_name and _task_id:
        # 2026-11-27 小欧 - 一次确认的全部授权根逐行落信任(不逐个弹窗); paths 为单源,
        #   create_confirmation 已把单路径参数折算进 paths — 小欧-2026-11-27
        _paths = tuple(getattr(entry, "paths", ()) or ())
        from app.safety.trust import save_session_trust
        # 无路径确认(工具级通配)无授权根: 仍落一条 path=NULL 行, 任意路径查询命中(既有语义)
        for _p in (_paths or (None,)):
            # 逐路径独立兜底: 单个路径失败不影响其余目标落库(一次点击全授的承诺不被一条坏数据打断)
            try:
                await save_session_trust(_task_id, entry.tool_name, _p)
            except Exception as _te:
                logger.warning(f"[HITL] 会话信任落库失败: task_id={_task_id}, "
                               f"tool_name={entry.tool_name}, path={_p}, err={_te}")

    _cleanup_stale_confirmations()

    logger.info(f"[HITL] 用户确认: confirm_id={confirm_id}, confirmed={confirmed}, trust_session={trust_session}")
    # 2026-11-24 商量 - 待处理项已解决广播: 其他端收起弹窗, 避免"一端已批、另一端仍挂着"
    # 2026-11-29 18:28:29 小欧 - settled 改走 publish_for_task(与 create 的 pending 同路径):
    #   信封补齐 session_id 与 task_id, 不再恒为 None
    publish_for_task(EVENT_HITL_SETTLED, _task_id, {"payload": {"hitl_id": confirm_id, "hitl_kind": "confirm"}})
    return True


def list_pending_confirmations() -> list:
    """列出当前未处理的确认请求(权威快照) — 商量 2026-11-24

    用途: 前端"待处理项"对账源。信封(hitl_pending)可能因断线丢失, 重连后凭本函数重建集合;
    与信封同为"只报 id + 定位信息", **不含弹窗正文**(params/content/safety_level 由内容流的
    interact 帧提供) —— 信封只负责叫醒, 真相去内容流拿。

    返回项: {hitl_id, kind, task_id, session_id, tool_name, path, paths, created_at, age_s}
    path/paths 由 paths 单源派生(path 取首项、无路径为空串, paths 为全量授权根, 与 interact 帧 trust_paths 同口径);
    task_id 取自 hitl_id 前缀(create_confirmation 的 f"{task_id}:{hex}" 约定);
    session_id 从内存活跃表反查, 查不到为 None(前端按 task_id 仍可定位)。
    """
    _cleanup_stale_confirmations()   # 先清理, 避免把已超时项当待处理返回
    from app.services.task.task_state import running_tasks

    now = time.time()
    out = []
    with _pending_lock:
        snapshot = list(_pending_confirmations.items())
    for hitl_id, entry in snapshot:
        if entry.future.done():      # 已被处理(set_result)但尚未被清理 → 不是待处理
            continue
        task_id = hitl_id.split(":")[0] if ":" in hitl_id else ""
        _t = running_tasks.get(task_id) if task_id else None
        out.append({
            "hitl_id": hitl_id,
            "kind": "confirm",
            "task_id": task_id,
            "session_id": _t.get("session_id") if _t else None,
            "tool_name": entry.tool_name or "",
            "path": entry.paths[0] if entry.paths else "",
            "paths": list(entry.paths or ()),
            "created_at": entry.created_at,
            "age_s": round(now - entry.created_at, 1),
        })
    return out


__all__ = ["create_confirmation", "wait_for_confirmation_result", "resolve_confirmation",
           "list_pending_confirmations"]
