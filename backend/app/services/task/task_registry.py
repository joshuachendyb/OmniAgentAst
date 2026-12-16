# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-07-15 - 小欧 - 注释说明 TASK_TIMEOUT 兜底清理意义(防 running_tasks 内存注册表泄漏); 按终态+超时清理: 仅清非活跃(running/paused 外)且超1h任务, 避免误伤长任务/暂停任务
# 2026-09-20 - 小欧 - B组修复(并发守卫 + 收尾窗口 orphan 兜底): ①register_task 锁内同会话活跃任务互斥守卫(TOCTOU根治, 同会话任务必须串行, 违反即抛RuntimeError);
#   ②cleanup_task 删任务前把未吸收的 inbox 消息转入模块级 _orphaned_inbox(task_id→list), drain_inbox 任务已删时从 orphan 找回——收尾窗口注入不静默丢失。
#   compliance: SRP/KISS-DIRECT/DRY(复用inbox队列)/禁止backward
# 2026-09-20 - 小欧 - 修复: cleanup_expired_tasks过期清理前补orphan转移(与cleanup_task对齐, 防收尾窗口静默丢失)
# 2026-09-20 - 小欧 - 提交前审查缺口补(3项): ①串行守卫命中加专属log(编排泛化error看不清TOCTOU根因);
#   ②drain_inbox orphan找回路径加warning log(兜底命中可查); ③_orphaned_inbox加_ORPHAN_MAX_ITEMS=100上限
#   与_trim_orphaned_inbox(终态任务无drain_inbox消费, 无上限即永久滞留内存), cleanup/过期两处转移后接入。
#   compliance: KISS-DIRECT(上限防滞留即可, 不做TTL定时器)/禁止backward
# 2026-09-20 - 小欧 - 串行守卫改占位返回(弃抛异常): register_task 守卫命中由 raise RuntimeError 改为
#   返回占位活跃task_id(str), 注册成功返回 None —— 调用方(编排层)拿返回值改道注入占位任务, 竞态下消息不丢;
#   签名 None → Optional[str]。compliance: 与"注入不静默丢失"红线同哲学(KISS-DIRECT)
# 2026-09-22 小欧 - constants.py 配置化迁移：import TASK_TIMEOUT 改别名 + timedelta 改读 tuning 配置
# 2026-09-24 21:36:38 小欧 - 配置组改名 tuning.stream_task→tuning.live_front：任务保留时长读取键路径同步，
#   清理逻辑/默认值 1 小时零改动 — 小欧-2026-09-24
# 2026-09-25 小欧 - ConnectionScope连接池统一所有者: register_task 删 ai_service 参数与 "ai_service" 字段(全仓零消费点核证, YAGNI 消亡), 任务只登记标识与状态
# 2026-09-25 小欧 - v1.11 类型标注补齐(AGENTS 要求 type hints): _drain_inbox(q) 补 q: asyncio.Queue
# 2026-09-25 小欧 - v1.12 DRY 归一: 抽出 _drain_inbox(q) 供 drain_inbox / cleanup_task /
#   cleanup_expired_tasks 三处共用(原三份逐字拷贝, 竞态兜底写法易漂移成不一致); 排空统一用
#   except asyncio.QueueEmpty 兜底 break, 不用 while q.empty() 单一判据(empty() 与 get_nowait() 之间可能已被取空) — 小欧 2026-09-25); registry 只存任务身份/状态/inbox, 不 import 不持资源句柄(欠账②)
# 2026-09-28 小欧 - 活跃任务注入缺陷修复: ①inbox 改投(内容, user_message_id)二元组,
#   uid 随消息同行, agent 侧不再重落库取 id(根治重复落库); ②_orphaned_inbox 值类型同步元组(收尾窗口不丢 uid);
#   ③Queue(maxsize=INBOX_MAX) 队列上限 + QueueFull 捕获(满则 return False 走编排降级, 防异常上抛);
#   ④uid<=0 拒注入(uid 缺失防御)。
#   compliance: SRP/KISS-DIRECT/DRY/禁止backward(删 str 兼容分支)
# 2026-09-28 21:29 小欧 撤销前一版"同 task_id 重复注册 return None"的守卫:
#   ①YAGNI — task_id 由 generate_task_id()=uuid4().hex 生成, 重复分支不可达;
#   ②语义二义 — register_task 返回 Optional[str] 中 None=注册成功, 该守卫返 None 会被编排
#      (stream_orchestrator `if _reg_res:` 假值分支) 误判为"注册成功" → 同一 task_id 启动第二个
#      agent 共享旧 inbox/pause_event/状态, 比修复前的"覆盖丢消息"失败模式更坏。
#   故删除守卫恢复原行为, 不留半吊子防御(禁止 backward / KISS-DIRECT)。 — 小欧-2026-09-28
# 2026-10-30 小欧 - 新增 set_agent_task: 登记 agent 协程句柄(编排层 create_task 创建, 与 SSE 请求任务不同一个),
#   供 cancel_task 直接 cancel 该协程 —— flag+关连接打不断"响应头未到"(TTFB)的等待, 只有任务取消能在任意
#   await 点立即生效。只登记句柄, 生命周期/强引用仍归编排层(_agent_tasks)。 — 小欧-2026-10-30
# 2026-10-30 小欧 - 新增 claim_agent_task_for_cancel: 原子"首次领取取消权"(锁内判 agent_cancel_claimed
#   并置位), 首次返回 agent 协程句柄, 其后恒 None —— 堵 cancel_task 重复调用时二次 cancel 打断
#   agent_runner finally 收尾(final_stats 丢失 / done 不置位 / SSE 等约 60s)。判据刻意不用
#   task["cancelled"](它可能在协程登记前已置位, 会误丢唯一一次打断机会)。 — 小欧-2026-10-30
# 2026-11-03 小欧 - uid 非法拒绝注入 WARNING→DEBUG(调用方参数非法) — 小欧-2026-11-03
# 2026-11-04 小欧 - 删 8 个零使用的 task_state 再导出 + 未用 TASK_TIMEOUT(死导入);
#   门面/调用方改直连 task_state 真源 — 小欧-2026-11-04
# 2026-11-13 商量 - 后台命令续跑: 新增 get_task_session(任务→会话反查) +
#   inject_system_notice(锁内检查存活+落 system_notice 消息+投 inbox 原子完成, 供后台完成唤醒);
#   cleanup_task/cleanup_expired_tasks 删除任务前 terminate 未退出后台进程, 生命周期绑定不留孤儿 — 商量-2026-11-13
# 2026-11-13 商量 - 复核修正4项: ①删 get_task_session(内存注册表查不到已清理任务, 会话反查
#   改走 chat_tasks DB 真源, bg_shell_notifier 直查); ②inject_system_notice 锁内 await 违反锁内禁挂起
#   纪律, 改两段锁(锁内校验→锁外落库→二次锁内校验+投递, 窗口终态删消息补偿不留脏数据);
#   ③task_cleanup 增 terminal_status 判据, 正常完成不杀后台进程(否则完成后唤醒续跑被掐死),
#   仅非正常终态杀进程树; ④上一条"cleanup_task/cleanup_expired_tasks 删任务前 terminate 后台进程"
#   记载与实现不符, 实际两处均未 terminate, 以本条为准 — 商量-2026-11-13
# 2026-11-14 商量 - 补偿删除 SQL 收口到 storage.delete_user_message(与续跑失败补偿同一出口, DRY) — 商量-2026-11-14
# 2026-11-24 商量 - 任务诞生广播: register_task 注册成功分支播 task_started(信封带 task_id/session_id/created_at),
#   前端一条常驻 SSE 即时接流, 替代 ChatPage 每 3 秒查库轮询; 选本函数作播报点是因"任何任务诞生必过此处",
#   挂编排层/业务调用点必漏(resume_session_with_notice 与 _create_and_launch_task 是两条独立路径, timer 是第三条);
#   返回占位 tid(同会话已占位)时未真正注册, 不播报
# 2026-12-05 - 小欧 - 取消预告统一由 Hub 发, set_cancelled 只写业务真相; 暂停/恢复经 Hub 台账
#   播报(无记录时保留旧路径), task_started 信封增 kind; 任务清理改按 owner 交 Hub 级联取消,
#   删除对工具层的反向依赖
# 2026-12-13 小欧 - 全链路整改: 暂停/恢复改 Hub 台账为状态权威闸门——台账已终态时拒绝且不写字典(执行真源), 杜绝字典 paused 与台账终态双真源分叉; 无台账时仍走字典+旧播报回退 — 小欧-2026-12-13
# 2026-12-05 - 小欧 - 暂停/恢复先查台账状态, 区分"无台账"与"状态未变": 仅无台账才回退旧播报,
#   重复暂停不再双发 task_status_changed — 小欧-2026-12-05
# 2026-12-06 13:47 小欧 - inject_system_notice 返回结构化结果(delivered/persisted/reason), 根治"已落库但投递失败"与"未落库"混淆导致调用方 fallback 重复落库; 全系统一致性整改
# 2026-12-13 小欧 - chat 开始事件对齐统一信封: 删 data 内冗余 session_id(会话定位走 publish_event 的 session_id 参数), 补 heartbeat_interval_s(与 Hub 同一配置源) 与 payload=null — 小欧-2026-12-13
# 2026-12-13 小欧 - 开始事件载荷收口至 TaskHub.build_started_data 单一构造口(删本文件手工字典复制, 输出不变) — 小欧-2026-12-13
# 2026-12-13 小欧 - 事件名与孤儿缓存上限常量收口至 task_constant 单源, 本模块改导入复用(注册逻辑不变); 头部续行错位已归位
# 2026-12-14 小欧 - register_task 增 last_message, 开始事件 label 改条目表(消息, 截断 200)经 event_fields 下发
"""
task_registry — running_tasks 数据层唯一入口

写操作(register/cleanup/set)保留在本文件。
纯读查询函数已迁移至 task_state_queries.py，本文件re-export保持兼容。

Author: 小健 - 2026-05-31
更新: 小健 - 2026-06-17 读查询函数迁移至task_state_queries.py
"""

import asyncio
from datetime import datetime, timedelta
from typing import (  # 2026-09-20 小欧: drain_inbox 返回 List[str] 所需; 2026-09-28 inbox 元组化加 Tuple — 小欧-2026-09-28
    Any,
    Dict,
    List,
    Optional,
    Tuple,
)

from app.config import get_config
from app.constants import INBOX_MAX  # 2026-09-28 小欧: 注入 inbox 队列上限
from app.db import db
from app.logger import logger
from app.services.agent.steps import MetaStep  # 小欧 2026-07-13: build_step_dict 统一走 MetaStep
from app.services.chat.storage import bind_message_to_task, delete_user_message, insert_user_message
from app.services.task.event_bus import (
    publish_event,  # 2026-11-24 商量: 任务生命周期广播(前端即时接流, 替代 3 秒轮询)
)
from app.services.task.task_constant import (  # 2026-12-13 小欧 - 事件名收口至 task_constant 单源
    _ORPHAN_MAX_ITEMS,
    EVENT_TASK_STARTED,
    EVENT_TASK_STATUS_CHANGED,
)
from app.services.task.task_hub import (  # 2026-12-05 小欧: 后台任务治理统一台账(取消级联); chat_status_payload 为状态事件单一 schema
    chat_status_payload,
    hub,
)
from app.services.task.task_payload import field
from app.services.task.task_state import (
    running_tasks,
    running_tasks_lock,
)
from app.utils.response_utils import api_failure, api_success

# B组调制(2026-09-20 小欧): 任务被 cleanup 删除后, 未吸收的 inbox 消息转入此处,
# drain_inbox 找不到任务时从 orphan 找回, 保证收尾窗口注入不静默丢失 — SRP: 孤儿缓存独立于 running_tasks 生命周期
# 2026-09-28 小欧: 值类型同步元组(内容, uid) — orphan 路径不改则收尾窗口注入的 uid 丢失, 重演同一根因
_orphaned_inbox: Dict[str, List[Tuple[str, int]]] = {}

# orphan 上限 _ORPHAN_MAX_ITEMS 已收口至 task_constant(2026-12-13): 超出丢弃最旧(dict 插入序), KISS 不做 TTL 定时器


def _trim_orphaned_inbox() -> None:
    """孤儿缓存超上限丢弃最旧条目 — 2026-09-20 小欧(缺口补)"""
    while len(_orphaned_inbox) > _ORPHAN_MAX_ITEMS:
        _old_tid = next(iter(_orphaned_inbox))
        _dropped = _orphaned_inbox.pop(_old_tid, None)
        logger.warning(
            f"[TaskRegistry] orphan缓存超限({_ORPHAN_MAX_ITEMS}), 丢弃最旧任务 {_old_tid} "
            f"未吸收注入消息 {len(_dropped) if _dropped else 0} 条")

# ============================================================
# 注册 / 清理
# ============================================================

async def register_task(task_id: str, session_id: Optional[str] = None,
                        last_message: Optional[str] = None) -> Optional[str]:  # 删 ai_service 参数 — 小欧-2026-09-25
    """注册任务到 running_tasks — 小欧 2026-09-20 X5: 增 session_id + 任务级 inbox(运行中注入) — 小欧-2026-09-20
    last_message: 本次用户输入(或续跑通知)的短显, 进 started 的 label 条目表(与 shell/delegate 同规)。
    串行守卫(2026-09-20 小欧): 锁内检查同 session 已有活跃任务(running/paused), 存在即
    **返回该活跃任务 task_id** 而非抛异常 —— 根治编排层 has_active_task_in_session 与 register_task 分离 await
    的 TOCTOU(两会话并发双请求可注册双任务), 且不丢消息: 调用方(编排层)拿返回值改道注入占位任务, 消息保住。
    返回 None=注册成功(本任务已入表); 返回 str=同会话已占位(本任务未入表)。同会话任务必须串行。"""
    async with running_tasks_lock:
        if session_id:
            for _tid, _t in running_tasks.items():
                if (_tid != task_id
                        and _t.get("session_id") == session_id
                        and _t.get("status") in ("running", "paused")):
                    # 2026-09-20 小欧: 返回占位tid, 由调用方改道注入(不丢消息), 不再抛异常
                    logger.warning(
                        f"[B-3串行守卫] 会话 {session_id} 已被占位 {_tid}, 拒绝并行注册 {task_id}"
                        f"(TOCTOU: 编排层 has_active_task 与本注册存在分离窗口, 返回占位tid供注入)")
                    return _tid
        _created_at = datetime.now()
        running_tasks[task_id] = {
            "status": "running",
            "cancelled": False,
            "paused": False,
            "session_id": session_id,          # X5/X6 同会话判定
            "_inbox": asyncio.Queue(maxsize=INBOX_MAX),  # B机制: 运行中注入消息队列, agent 侧每轮 LLM 调用前合并吸收; 2026-09-28 小欧 加上限防无界堆积
            "created_at": _created_at,
            "_task": asyncio.current_task(),
            "_pause_event": asyncio.Event(),
        }
        running_tasks[task_id]["_pause_event"].set()
        # 2026-11-24 商量 - 任务诞生广播: 前端据此立即接流(替代 3 秒查库轮询)。
        #   信封带 created_at 让前端无需查库即可 reanchorToTask, 这是消除延迟的关键;
        #   同步 put_nowait 无 await, 锁内调用安全。任务诞生必过本函数, 故播报点不可能漏。
        # 收口至 TaskHub.build_started_data 单一构造口(与 Hub 台账路径同一份 schema, 不再手工复制);
        # chat 任务自身即根任务(owner=task_id), 开始态 running, payload 只放 label 条目表(无输入为 None) — 小欧-2026-12-13
        _adapter_fields = (
            {"label": {"last_message": field("消息", last_message[:200])}}
            if last_message else None)
        publish_event(EVENT_TASK_STARTED, hub.build_started_data(
            "chat", task_id, task_id, "running",
            _created_at.isoformat(), hub.heartbeat_interval_s(), _adapter_fields), session_id)
        return None


async def has_active_task_in_session(session_id: str) -> Optional[str]:
    """X5/B: 该会话是否已有活跃任务(running/paused)。返回活跃 task_id(供注入); 无则 None。 — 小欧 2026-09-20"""
    if not session_id:
        return None
    async with running_tasks_lock:
        for _tid, _t in running_tasks.items():
            if _t.get("session_id") == session_id and _t.get("status") in ("running", "paused"):
                return _tid
    return None


async def inject_system_notice(task_id: str, content: str, session_id: Optional[str] = None) -> Dict[str, Any]:
    """向运行中任务注入一条系统通知(后台命令完成唤醒) — 商量 2026-11-13

    锁内只做存活判定与投递(零 await, 锁内禁挂起纪律), 落库在锁外:
      ①锁内存活校验 → ②锁外落库 → ③二次锁内存活校验+投 inbox;
    ②③窗口内任务终态则删除已落库消息补偿, 不留脏消息。

    返回结构化结果(2026-12-06 全局整改): delivered=已投 inbox, persisted=消息已落库,
      reason=not_alive/no_session/save_failed/inbox_full/task_ended。
    调用方据此区分"落库失败需兜底"(persisted=False)与"已落库但投递失败"(persisted=True,
    delivered=False)——避免 fallback 重复落库。bool(result) 仍可用(有 dict 即真), 但调用方应读字段。
    """
    async with running_tasks_lock:
        _t = running_tasks.get(task_id)
        if not _t or _t.get("status") not in ("running", "paused"):
            return {"delivered": False, "persisted": False, "reason": "not_alive"}
        _sid = _t.get("session_id") or session_id
        if not _sid:
            logger.warning(f"[TaskRegistry] 任务 {task_id} 无会话归属, 系统通知无法落库")
            return {"delivered": False, "persisted": False, "reason": "no_session"}
    try:
        def _insert_and_bind(c):
            _uid = insert_user_message(
                c, session_id=_sid, content=content, msg_kind="system_notice")
            bind_message_to_task(c, _uid, task_id)  # 执行期归属, 与用户注入消息一致
            return _uid
        _uid = await db.atxn("chat", _insert_and_bind, retry_locked=3)
    except Exception as e:
        logger.error(f"[TaskRegistry] 系统通知落库失败(task={task_id}): {e}")
        return {"delivered": False, "persisted": False, "reason": "save_failed"}
    if (_uid or 0) <= 0:
        return {"delivered": False, "persisted": False, "reason": "save_failed"}
    async with running_tasks_lock:
        _t = running_tasks.get(task_id)
        _q = _t.get("_inbox") if _t else None
        if _t and _t.get("status") in ("running", "paused") and _q is not None:
            try:
                _q.put_nowait((content, _uid))
                return {"delivered": True, "persisted": True, "reason": ""}
            except asyncio.QueueFull:
                logger.warning(f"[TaskRegistry] 任务 {task_id} inbox 已满({INBOX_MAX}), 系统通知未投递(消息已落库)")
                return {"delivered": False, "persisted": True, "reason": "inbox_full"}
    # 落库窗口内任务已终态: 删除已落库消息补偿, 不留脏消息
    try:
        await db.atxn("chat", lambda c: delete_user_message(c, _uid), retry_locked=3)
    except Exception as e:
        logger.warning(f"[TaskRegistry] 系统通知补偿删除失败(task={task_id}, uid={_uid}): {e}")
    return {"delivered": False, "persisted": False, "reason": "task_ended"}


async def inject_message_to_task(task_id: str, content: str, user_message_id: int) -> bool:
    """B机制: 向运行中任务 inbox 投递一条新用户消息(不打断工具执行, 由 agent 下一轮 LLM 调用前合并吸收)。
    返回 True=已投递; False=任务不存在/已终态/队列已满/uid非法(均由编排降级为新任务)。
    2026-09-28 小欧: 改投(内容, uid)二元组, agent 侧直接取真实 uid 不再重落库;
    uid<=0 拒注入(防御, 绝不重落库); QueueFull 捕获 — maxsize 后满队列 put_nowait 抛异常上抛会使降级失效。"""
    async with running_tasks_lock:
        _t = running_tasks.get(task_id)
        if not _t or _t.get("status") not in ("running", "paused"):
            return False
        _q = _t.get("_inbox")
        if _q is None:
            return False
        if (user_message_id or 0) <= 0:   # None/0/负 均拒(防 None 传入 TypeError, 兜底编排降级)
            logger.debug(f"[TaskRegistry] uid={user_message_id} 非法, 拒绝注入(task={task_id})")  # 2026-11-03 小欧: 参数非法, 降 DEBUG
            return False
        try:
            _q.put_nowait((content, user_message_id))
        except asyncio.QueueFull:
            logger.warning(
                f"[TaskRegistry] 任务 {task_id} inbox 已满({INBOX_MAX}), 拒绝注入(编排降级新任务)")
            return False
    return True


async def drain_inbox(task_id: str) -> List[Tuple[str, int]]:
    """B机制: agent 侧取走 inbox 全部积压消息(每轮 LLM 调用前合并吸收)。返回 [(内容, uid)] 列表(可为空)。
    兜底(2026-09-20 小欧): 任务已被 cleanup 删除(收尾窗口)时, 从 _orphaned_inbox 找回未吸收注入消息,
    保证注入成功即不静默丢失(编排可据此降级/续聊)。
    2026-09-28 小欧: 返回契约改元组, uid 随消息同行。 — 小欧 2026-09-20"""
    async with running_tasks_lock:
        _t = running_tasks.get(task_id)
        if not _t:
            # 缺口补(2026-09-20 小欧): orphan 找回路径必须可查(收尾窗口兜底命中 = 注入后任务已终态)
            _orphan = _orphaned_inbox.pop(task_id, [])
            if _orphan:
                logger.warning(
                    f"[B-4/B-7] 任务 {task_id} 已从running_tasks删除, 从orphan找回未吸收注入消息 {len(_orphan)} 条")
            return list(_orphan)
        _q = _t.get("_inbox")
        if _q is None:
            return []
        _msgs = _drain_inbox(_q)
    return _msgs


def _drain_inbox(q: asyncio.Queue) -> list:
    """排空 inbox 队列 — 唯一权威(DRY 归一: drain_inbox / cleanup_task / cleanup_expired_tasks 三处共用) — 小欧 2026-09-25
    竞态说明: 不用 while q.empty() 单一判据收尾——empty() 与 get_nowait() 之间可能已被其他协程取空,
    必须 except asyncio.QueueEmpty 兜底 break; 三份拷贝易漂移成不一致的竞态处理, 故归一"""
    msgs = []
    while not q.empty():
        try:
            msgs.append(q.get_nowait())
        except asyncio.QueueEmpty:
            break
    return msgs


async def cleanup_task(task_id: str) -> bool:
    """清理非cancelled任务,返回True=已清理,False=保留(cancelled记录)
    兜底(2026-09-20 小欧): 删除任务前把未吸收的 inbox 消息转入 _orphaned_inbox,
    收尾窗口注入不随队列销毁丢失(drain_inbox 可找回)。"""
    async with running_tasks_lock:
        if task_id not in running_tasks:
            return False
        if running_tasks[task_id].get("status") != "cancelled":
            _q = running_tasks[task_id].get("_inbox")
            if _q is not None:
                _leftover = _drain_inbox(_q)
                if _leftover:
                    _orphaned_inbox[task_id] = _leftover
                    _trim_orphaned_inbox()  # 缺口补(2026-09-20 小欧): 防 orphan 无上限滞留内存
                    logger.warning(
                        f"[TaskRegistry] 任务 {task_id} cleanup 时存在未吸收注入消息 {len(_leftover)} 条, "
                        f"已转 orphan 供找回(防收尾窗口静默丢失)")
            del running_tasks[task_id]
            return True
        return False


async def cleanup_expired_tasks() -> None:
    """清理过期任务(running_tasks 内存注册表兜底防泄漏) — 小欧 2026-07-15 注释说明

    设计意图:
      - running_tasks 是进程内内存字典, 正常任务跑完会由 cleanup_task/pop_task_field 自行移除;
        本函数仅作兜底, 清理遗留僵尸任务, 防内存注册表泄漏。
      - 判定依据(按终态+超时, 避免误伤长任务):
        仅清理「非活跃状态」且「创建超过 TASK_TIMEOUT(1小时)」的任务。
        活跃状态(running/paused)即使超 1 小时也保留 —— running 可能是 legit 长任务,
        paused 是用户暂停待恢复, 均不应被自动清掉; 取消(cancelled)等终态任务无恢复意义, 超时即清理。
        注: 本字典 status 实际取值仅 running/cancelled/paused(status_table 的 completed/failed 是 agent 对象枚举, 不写此字典)。
    """
    now = datetime.now()
    _task_timeout = timedelta(hours=get_config().get("tuning.live_front.task_timeout_hours", 1))  # 2026-09-24 小欧 组名 stream_task→live_front — 小欧-2026-09-24
    async with running_tasks_lock:
        expired = [
            tid for tid, t in running_tasks.items()
            if t.get("created_at") and now - t["created_at"] > _task_timeout
            and t.get("status") not in ("running", "paused")
        ]
        for tid in expired:
            # 修复(小欧 2026-09-20): 过期清理前把未吸收inbox消息转入orphan, 与cleanup_task对齐(防收尾窗口静默丢失)
            _q = running_tasks[tid].get("_inbox")
            if _q is not None:
                _leftover = _drain_inbox(_q)
                if _leftover:
                    _orphaned_inbox[tid] = _leftover
                    _trim_orphaned_inbox()  # 缺口补(2026-09-20 小欧): 防 orphan 无上限滞留内存
                    logger.warning(
                        f"[TaskRegistry] 过期任务 {tid} cleanup时存在未吸收注入消息 {len(_leftover)} 条, "
                        f"已转orphan供找回")
            del running_tasks[tid]
        if expired:
            logger.info(f"[TaskRegistry] 清理了 {len(expired)} 个过期任务")


# ============================================================
# 读写操作(pop — 读取并删除)
# ============================================================

async def pop_task_field(task_id: str, field: str) -> Any:
    """从任务中弹出一个字段"""
    async with running_tasks_lock:
        task = running_tasks.get(task_id)
        if task:
            return task.pop(field, None)
        return None


# ============================================================
# 写操作(set)
# ============================================================

async def set_cancelled(task_id: str, **extra) -> bool:
    """设置任务为cancelled状态,返回是否成功"""
    async with running_tasks_lock:
        task = running_tasks.get(task_id)
        if not task:
            return False
        task["cancelled"] = True
        task["status"] = "cancelled"
        task.update(extra)
        # 2026-12-05 小欧 - 取消预告事件改由 hub.cancel 统一发, 此处只保留业务真相写入, 防双发。
        return True


async def set_agent_task(task_id: str, agent_task) -> None:
    """登记 agent 协程句柄(创建于编排层, 与 SSE 请求任务不同一个) — 小欧 2026-10-30
    用途: 取消时直接 cancel 该协程, 在任意 await 点立即生效; 仅登记, 不做生命周期管理(强引用由编排层持有)。"""
    async with running_tasks_lock:
        task = running_tasks.get(task_id)
        if task is not None:
            task["agent_task"] = agent_task


async def claim_agent_task_for_cancel(task_id: str):
    """原子领取"取消 agent 协程"的权利: 首次返回句柄, 其后恒 None — 小欧 2026-10-30

    用途: cancel_task 可能被重复调用(用户连点 / 前端异常路径复位后再次点击 / 取消期间删会话),
    第二次 cancel() 会打断 agent_runner finally 内正在跑的收尾 —— _publish_final_stats 无 shield、
    done.set() 在其后, 结果是终态统计丢失 + SSE 要等 journal 判死约 60s 才关。
    幂等判据用"首次实际领取"(本函数置位并用掉一次), 不用 task["cancelled"]: 该标记可能在 agent
    协程登记之前就被置位, 拿它当判据会丢掉唯一一次打断 in-flight await 的机会。"""
    async with running_tasks_lock:
        task = running_tasks.get(task_id)
        if task is None or task.get("agent_cancel_claimed"):
            return None
        agent_task = task.get("agent_task")
        if agent_task is None or agent_task.done():
            return None
        task["agent_cancel_claimed"] = True
        return agent_task


async def set_paused(task_id: str) -> dict:
    """设置任务暂停,返回 {"success": bool, "message": str}"""
    async with running_tasks_lock:
        task = running_tasks.get(task_id)
        if not task:
            return api_failure(message=f"任务 {task_id} 不存在")
        if task.get("cancelled"):
            return api_failure(message=f"任务 {task_id} 已被中断,无法暂停")
        # 2026-12-13 小欧 - Hub 台账为状态权威——已终态直接拒绝且不动字典(执行真源), 防字典 paused 与台账终态分叉
        _hub_key = f"chat:{task_id}"
        _hub_state = hub.state_of(_hub_key)
        if _hub_state in ("completed", "failed", "cancelled"):
            return api_failure(message=f"任务 {task_id} 已结束,无法暂停")
        task["paused"] = True
        task["status"] = "paused"
        pause_event = task.get("_pause_event")
        if pause_event:
            pause_event.clear()
        # 2026-12-05 小欧 - 先查台账: 无记录(排队期/治理降级)才回退旧播报;
        #   有记录时 set_state 返回 False(重复暂停/状态未变)不再重复播报, 避免同一状态双发。
        # 2026-12-13 小欧 - 台账状态已在上方闸门读取, 有记录直接同步台账, 不再二次查(单点判定) — 小欧-2026-12-13
        if _hub_state is None:
            publish_event(EVENT_TASK_STATUS_CHANGED,
                          chat_status_payload(task_id, "paused"), task.get("session_id"))
        else:
            hub.set_state(_hub_key, "paused")
        return api_success(message=f"任务 {task_id} 已暂停")


async def set_resumed(task_id: str) -> dict:
    """设置任务恢复,返回 {"success": bool, "message": str}"""
    async with running_tasks_lock:
        task = running_tasks.get(task_id)
        if not task:
            return api_failure(message=f"任务 {task_id} 不存在")
        if task.get("cancelled"):
            return api_failure(message=f"任务 {task_id} 已被中断,无法恢复")
        if not task.get("paused"):
            return api_failure(message=f"任务 {task_id} 未暂停,无法恢复")
        # 2026-12-13 小欧 - 台账已终态拒绝恢复且不动字典(同 set_paused 闸门)
        _hub_key = f"chat:{task_id}"
        _hub_state = hub.state_of(_hub_key)
        if _hub_state in ("completed", "failed", "cancelled"):
            return api_failure(message=f"任务 {task_id} 已结束,无法恢复")
        task["paused"] = False
        task["status"] = "running"
        # 2026-11-28 小欧 - 恢复必须一并清 _was_paused: 暂停超时自动恢复走本函数, 原不清会让
        #   下次 task_pause_check 误判"已提示过暂停"而跳过暂停帧/状态更新 — 小欧-2026-11-28
        task["_was_paused"] = False
        pause_event = task.get("_pause_event")
        if pause_event:
            pause_event.set()
        # 2026-12-05 小欧 - 同 set_paused: 仅无台账才回退旧播报, 有台账由 Hub 统一播报
        # 2026-12-13 小欧 - 复用上方闸门读数, 不再二次查台账 — 小欧-2026-12-13
        if _hub_state is None:
            publish_event(EVENT_TASK_STATUS_CHANGED,
                          chat_status_payload(task_id, "running"), task.get("session_id"))
        else:
            hub.set_state(_hub_key, "running")
        return api_success(message=f"任务 {task_id} 已继续")


async def set_was_paused(task_id: str, value: bool) -> None:
    """设置 _was_paused 标志"""
    async with running_tasks_lock:
        task = running_tasks.get(task_id)
        if task:
            task["_was_paused"] = value


# ============================================================
# 薄包装: 仅供外部调用
# ============================================================

async def pause_task(task_id: str, session_id=None) -> dict:
    """暂停指定的流式任务"""
    if session_id:
        logger.info(f"[Pause] 会话 {session_id} 暂停任务 {task_id}")
    result = await set_paused(task_id)
    if result["success"]:
        logger.info(f"[Pause] 任务 {task_id} 已暂停")
    return result


async def resume_task(task_id: str, session_id=None) -> dict:
    """继续指定的流式任务"""
    if session_id:
        logger.info(f"[Resume] 会话 {session_id} 恢复任务 {task_id}")
    result = await set_resumed(task_id)
    if result["success"]:
        logger.info(f"[Resume] 任务 {task_id} 已继续")
    return result


async def task_cleanup(task_id: str, llm_call_count: int = 0,
                       terminal_status: str = "completed") -> None:
    """任务完成后清理 — terminal_status 供后台 shell 连带处置判定 — 商量-2026-11-13"""
    logger.info(
        f"[LLM Total Counter] ====== Conversation finished, total LLM calls: {llm_call_count} ======"
    )
    cleaned = await cleanup_task(task_id)
    # 2026-11-13 商量(复核修正): 后台 shell 连带处置按终态分流 — 正常完成(completed)不杀,
    #   进程继续跑、完成后照常唤醒续跑; 非正常终态(failed/cancelled)杀进程树防孤儿。
    # 2026-12-05 小欧: 改为 Hub 统一级联(非阻塞): 按 owner 收掉名下 shell/delegate,
    #   替代原先只杀 shell 的 kill_background_by_task; 看护协程负责真正 terminate。
    if terminal_status != "completed":
        hub.cancel(owner_task_id=task_id)
    if cleaned:
        logger.info(f"[Cleanup] 任务 {task_id} 正常完成,已清理")
    else:
        logger.info(f"[Cleanup] 任务 {task_id} 已被中断,保留记录")


def build_step_dict(step: Optional[int], step_type: str, message: str, data=None) -> dict:
    """构建step字典 — 统一走 MetaStep，生命周期事件(type=cancelled/paused/resumed)直接产出 — 小欧 2026-07-13
    说明: 不再产出 incident 裸 dict，前端按 step.type 直接渲染（禁止 backward：代码路径单一）"""
    return MetaStep(type=step_type, step=step, content=message or "", data=data or {}).to_dict()
