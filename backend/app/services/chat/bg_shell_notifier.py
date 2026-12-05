# -*- coding: utf-8 -*-
# 2026-11-13 商量 - 新建: 后台命令完成通知路由(services 层)。tools/shell_background 只产生
#   完成事实并经注入回调转交, 本模块负责注入活跃任务或唤醒续跑, 保持 tools→services 不越层
# 编辑历史:
# (初版)
# 2026-11-14 商量 - 注入失败分流: 目标任务窗口内终态 → 改走续跑唤醒(原直接落盘会丢唤醒);
#   任务仍活跃(inbox满)时保持落盘兜底, 不再无意义重试 — 商量-2026-11-14
# 2026-11-21 小欧 - 后台查询工具删除后, 落盘兜底的说明同步: 输出文件保留供后续直接读取
# 2026-11-21 小欧 - 降级落盘落实: 四条投递失败路径(无会话归属/inbox满/续跑失败)原只写日志,
#   通知正文实际丢失; 改为追加进输出文件尾部(shell_background.persist_notice_text) — 小欧-2026-11-21
# 2026-12-04 小欧 - 路由入口无条件播报 bg_shell_done(前端即时对账); 僵尸判定用 is_task_stale(DB终态∪Journal有final)
#   决定注入或续跑, 清僵尸归位编排层; 关键分叉留日志 — 小欧-2026-12-04
# 2026-12-05 小欧 - 播报收口: 删 bg_shell_done(终态由 Hub task_ended(kind=shell) 发); 补会话存活校验
#   (已删会话只落盘, 不注入/不续跑, 堵删除窗口竞态) — 小欧-2026-12-05
# 2026-12-05 小欧 - 三堂会审 P2-12: 会话存活查询包 try, DB 抖动按"未知→存活"处理, 不再让异常
#   冒泡到 _finish_and_notify 兜底落盘 — 小欧-2026-12-05
"""
S: bg_shell_notifier — 后台命令完成后的业务路由

按 session 级两级判定:
  同会话有活跃任务 → 注入 system_notice 到活跃任务 inbox(下一轮吸收)
  同会话无活跃任务 → resume_session_with_notice 自动续跑(wake-on-idle)
两者都失败时由调用方(shell_background)保留输出文件, 供后续直接读取。
"""
from app.db import db
from app.logger import logger
from app.services.chat.storage import get_task_session_id
from app.services.chat.stream_event_journal import is_task_stale
from app.services.chat.stream_orchestrator import resume_session_with_notice
from app.services.task.task_registry import (
    has_active_task_in_session,
    inject_system_notice,
)
from app.services.task.task_state import get_running_task_status
from app.tools.fundamental.shell_background import persist_notice_text


async def notify_bg_shell_done(*, shell_id: str, task_id: str, notice_id: str,
                               text: str, output_file: str) -> None:
    """后台命令完成通知路由 — 商量 2026-11-13

    投递失败(无会话归属/inbox满/续跑失败)一律把通知正文追加到输出文件尾部:
    否则 LLM 永远收不到"命令已结束", 磁盘上只剩裸输出 — 小欧-2026-11-21
    """
    try:
        session_id = await db.atxn("chat", lambda c: get_task_session_id(c, task_id))
    except Exception as e:
        logger.warning(f"[bg_shell] {shell_id} 会话反查DB异常(task={task_id}): {e}")
        session_id = None
    if not session_id:
        logger.warning(f"[bg_shell] {shell_id} 任务已清理/无会话归属, 通知降级落盘: {output_file}")
        persist_notice_text(output_file, text)
        return
    # 会话已删: 只落盘, 不播报/不注入/不续跑(hub.cancel 异步, 进程可能先正常结束) — 小欧-2026-12-05
    # 查询异常按"未知→存活"处理: 不能因一次 DB 抖动把正常完成通知降级落盘 — 小欧-2026-12-05
    _deleted = False
    try:
        _alive = await db.atxn("chat", lambda c: c.execute(
            "SELECT 1 FROM chat_sessions WHERE id=? AND is_deleted=FALSE", (session_id,)).fetchone())
        _deleted = _alive is None
    except Exception as e:
        logger.warning(f"[bg_shell] {shell_id} 会话存活查询异常(按存活处理): {e}")
    if _deleted:
        logger.warning(f"[bg_shell] {shell_id} 会话已删除, 通知降级落盘: {output_file}")
        persist_notice_text(output_file, text)
        return
    # 2026-12-05 小欧 - 播报已交 Hub(task_ended(kind=shell)), 本函数只留业务路由(8.3.8)。

    active_tid = await has_active_task_in_session(session_id)
    logger.info(
        f"[bg_shell] {shell_id} 路由入口 source_task={task_id} session={session_id} "
        f"active={active_tid or '-'} notice={notice_id or '-'}"
    )
    if active_tid is not None:
        # is_task_stale 判活: 真活跃才注入, 僵尸跳过注入走续跑(清僵尸归位编排层) — 小欧-2026-12-04
        _stale = await is_task_stale(active_tid)
        logger.info(
            f"[bg_shell] {shell_id} 目标任务僵死判定 target={active_tid} stale={_stale}"
        )
        if not _stale:
            ok = await inject_system_notice(active_tid, text)
            logger.info(f"[bg_shell] {shell_id} 注入结果 target={active_tid} ok={ok}")
            if ok:
                return
            # 注入失败精确判活：仅注册表仍 running/paused 才是真 inbox 满 → 落盘。
            if await get_running_task_status(active_tid) in ("running", "paused"):
                logger.warning(f"[bg_shell] {shell_id} 注入失败且目标任务仍活跃, 降级落盘: {output_file}")
                persist_notice_text(output_file, text)
                return
        # 目标僵死(或注入失败但已非活跃): 会话若有新活跃任务(期间发了新消息)优先注入, 否则续跑
        new_active = await has_active_task_in_session(session_id)
        if new_active and new_active != active_tid and not await is_task_stale(new_active):
            logger.info(f"[bg_shell] {shell_id} 改注入新活跃任务 {new_active}")
            if await inject_system_notice(new_active, text):
                return
        logger.info(f"[bg_shell] {shell_id} 目标僵死, 改走续跑唤醒")
    ok = await resume_session_with_notice(
        session_id, text, notice_id=notice_id, source_task_id=task_id)
    logger.info(f"[bg_shell] {shell_id} 续跑结果 ok={ok}")
    if not ok:
        logger.warning(f"[bg_shell] {shell_id} 续跑发起失败, 降级落盘: {output_file}")
        persist_notice_text(output_file, text)
