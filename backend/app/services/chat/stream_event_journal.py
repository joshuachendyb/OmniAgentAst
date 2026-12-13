# 事件 Journal：SSE 事件的持久流水（落库/回放/判活/读终态/清理），供内存缓冲回收或后端重启后回放
# SQLite，与 LLM 的 httpx 池正交。表由 db_initializer 建，本模块只读写、零 DDL — 小欧 2026-09-29
# 编辑历史: 2026-09-29 21:37:55 小欧 - 纯格式零逻辑: retention_cleanup 内注释缩进由 4 空格对齐到函数体 8 空格,
#   与本文件其余函数体风格统一(缩进错位会让后续维护者误判其为模块级语句) — 小欧-2026-09-29 21:37:55
# 编辑历史: 2026-10-03 小欧 - 新增 journal_steps_reconcile: Journal(③) vs chat_task_steps(②) 启动期对账,
#   只告警不自动修(反推业务步需重放落库过滤判定 = 第二套真源, 违反 DRY/SRP) — 文档[5] 5.3 D2 — 小欧-2026-10-03
# 编辑历史: 2026-11-04 小欧 - append 的 atxn 补 retry_locked=3: 每 SSE 事件逐条高频写, 5 会话并发实测撞锁
#   (database.py:293 ×4), atxn 已有退避仅显式开启 — 小欧-2026-11-04
# 编辑历史: 2026-12-04 小欧 - 新增 is_task_stale: 僵尸判定唯一口径(DB终态∪Journal有final), 供通知路由层
#   与续跑编排层共用, 堵住 agent 产出 final 到 DB 落库窗口内的 inbox 注入无人吸收缺陷 — 小欧-2026-12-04
# 编辑历史: 2026-12-13 小欧 - TERMINAL 与分页大小收口至 task_constant 单源(原与 task_hub 同值双定义), 本模块改导入复用
import json
from datetime import datetime, timedelta
from typing import Optional

from app.db import db
from app.services.chat.storage import get_task_detail
from app.utils.json_utils import (
    safe_json_dumps,  # 复用 SafeJSONEncoder: 裸 json.dumps 遇不可序列化值会整帧丢失
)
from app.utils.time_utils import get_local_iso_timestamp

from app.services.task.task_constant import JOURNAL_PAGE_SIZE as PAGE_SIZE, TERMINAL  # 2026-12-13 小欧 - 终态词表与分页大小单源收口至 task_constant
_CLOCK_SKEW_TOLERANCE_SECONDS = 5   # 未来时间戳容差：机器时钟微跳不算脏数据（2026-09-29 小欧）


async def append(task_id: str, session_id: str, seq: int, event_type: str, payload: dict) -> None:
    """单事件落库（基线形态）；合批挂载点见 3.5.2 落地注记——届时本函数扩展为可接收事件列表
    （同名接口向内兼容，单事件路径不变），一次事务提交多行，帧 1:1、seq 逐帧"""
    payload_json = safe_json_dumps(payload, ensure_ascii=False)
    created_at = get_local_iso_timestamp()
    # 2026-11-04 小欧 - retry_locked=3: 每 SSE 事件逐条高频写, 5会话并发实测撞锁(database.py:293 ×4), atxn 已有退避仅显式开启
    await db.atxn("chat", lambda conn: conn.execute(
        "INSERT OR IGNORE INTO chat_stream_events"
        "(task_id, session_id, seq, event_type, payload_json, created_at) VALUES (?,?,?,?,?,?)",
        (task_id, session_id, seq, event_type, payload_json, created_at)), retry_locked=3)


async def read_after(task_id: str, after_seq: int, limit: int = PAGE_SIZE):
    """回放读取：seq >= after_seq；分页 limit；同事务附终态存在性与归属 session_id
    返回 (events, has_terminal, owner_session_id)：
      events = [(列 seq, 解析后 payload), ...]。**列 seq 是 DB 权威序号**（INTEGER、单调、必存在），
      回放的游标推进与缺口检测一律只用它；payload 是外部 JSON，形状不可信（可能非 dict、可能缺 seq），
      是否转发交调用方做类型闸门决定。
    owner 供 journal_reader 做归属校验，防知道 task_id 就能读他人流（3.7 一致性要求）"""
    def _q(conn):
        rows = conn.execute(
            "SELECT seq, event_type, payload_json FROM chat_stream_events "
            "WHERE task_id=? AND seq>=? ORDER BY seq LIMIT ?", (task_id, after_seq, limit)).fetchall()
        term = conn.execute(
            "SELECT 1 FROM chat_stream_events WHERE task_id=? AND event_type IN ('final','final_stats') LIMIT 1",
            (task_id,)).fetchone()
        owner = conn.execute(
            "SELECT session_id FROM chat_stream_events WHERE task_id=? LIMIT 1", (task_id,)).fetchone()
        return rows, term is not None, (owner["session_id"] if owner else None)
    rows, has_terminal, owner = await db.atxn("chat", _q)
    return [(r["seq"], json.loads(r["payload_json"])) for r in rows], has_terminal, owner


async def get_persisted_task_status(task_id: str):
    """终态权威 chat_tasks.status 的唯一读取口（3.10.1）；复用既有 get_task_detail。
    命名对立（[63] v1.33 北京老陈裁定"绝不允许同名"）：本函数读 **DB chat_tasks 持久行**，
    故名 get_persisted_task_status；task_state 侧读**内存 running_tasks 活跃表**的那一只
    （原名 get_task_status）同步改名为 get_running_task_status（见 3.6.2 末 hunk）。
    两者语义域正交（进程内活跃态 vs 跨重启终态权威），严禁同名、严禁互相替代。"""
    def _q(conn):
        row = get_task_detail(conn, task_id)
        return row.get("status") if row else None
    return await db.atxn("chat", _q)


async def is_task_stale(task_id: str) -> bool:
    """僵尸判定唯一口径: DB 终态 ∪ Journal 有 final/final_stats(两者共用) — 小欧-2026-12-04

    语义边界(刻意取舍, 非缺陷):
      Journal 已落 final/final_stats ⇒ 该任务的 SSE 已收尾、inbox 不再被消费, 此时即使 chat_tasks.status
      尚未落库(写库滞后/进程重启残留)也必须判 stale, 否则通知注入进无人消费的 inbox = 通知永久丢失;
      反之 DB 已终态也一律 stale。故本判定是"宁可判死、不可注入僵尸"的单向保守口径:
      误判 stale 的代价是多走一次续跑(可恢复), 误判存活的代价是后台完成通知丢失(不可恢复)。
    调用方按"stale ⇒ 不注入、改走续跑/落盘"路由(见 background_notifier 路由入口), 勿在此放宽为"终态但无 final 才算死"。
    """
    _persisted = await get_persisted_task_status(task_id)
    if _persisted in TERMINAL:
        return True
    _, _has_terminal, _ = await read_after(task_id, 0, 1)
    return _has_terminal


async def is_producer_alive(task_id: str, window_seconds: int = 60) -> bool:
    """产出方存活判定：最近一条事件的写入时间在 window 内即视为活着。
    非终态不等于已停摆——任务仍在跑、只是长时间无新事件（慢思考/HITL 静默/工具长耗时）
    时也会这样，误判会中断回放 — 小欧 2026-09-29
    """
    def _q(conn):
        row = conn.execute(
            "SELECT created_at FROM chat_stream_events WHERE task_id=? "
            "ORDER BY seq DESC LIMIT 1", (task_id,)).fetchone()
        return row["created_at"] if row else None
    last = await db.atxn("chat", _q)
    if not last:
        return False
    try:
        age = (datetime.now() - datetime.fromisoformat(last)).total_seconds()
    except ValueError:          # 历史脏数据格式异常：按不存活处理，不让回放链路因解析失败崩
        return False
    # 未来时间戳（时钟回拨/脏数据）不得判活：否则死任务永不收敛，reader 无限等
    return -_CLOCK_SKEW_TOLERANCE_SECONDS <= age < window_seconds


async def checkpoint_wal() -> Optional[dict]:
    """WAL checkpoint（PASSIVE）：把 WAL 里的页回写主库并截断

    自动 checkpoint 阈值约 1000 页，写够就同步做一次，实测会把单帧落库卡到 0.6~1.1s。
    挪到保留期任务（每小时）里做，尖峰只落在清理那一刻。
    PASSIVE 不阻塞其他连接：忙时返回 busy=1 并跳过，不与写入抢锁。
    """
    def _q(conn):
        return conn.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
    row = await db.atxn("chat", _q)
    return dict(row) if row else None


async def retention_cleanup(retention_days: int) -> int:
    """清理已终态且超保留期的事件。活跃/非终态永不删；end_time 缺失的终态任务按 created_at 双倍保留期兜底清理"""
    days = int(retention_days)   # 容忍 yaml 写成 "7"；非数值由 settings range 闸门在配置加载期拦
    def _q(conn):
        # 全精度 isoformat()：与 get_local_iso_timestamp() 存储格式一致；timespec="seconds"
        # 截微秒会让同秒边界的字符串比较误判 — 小欧 2026-09-29 21:37:55
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        fallback = (datetime.now() - timedelta(days=days * 2)).isoformat()
        rows = conn.execute(
            "SELECT DISTINCT e.task_id FROM chat_stream_events e "
            "LEFT JOIN chat_tasks t ON t.task_id = e.task_id "
            # 孤儿行（无 chat_tasks 行：建 buffer 早于 insert_task，写库失败即产生）按事件自身 created_at 兜底清理，
            # 否则 INNER JOIN 会把它整个丢弃、永不清理导致 Journal 无限增长
            "WHERE (t.status IN ('completed','failed','cancelled') "
            "       AND ((t.end_time IS NOT NULL AND t.end_time < ?) "
            "         OR (t.end_time IS NULL AND t.created_at < ?))) "
            "   OR (t.task_id IS NULL AND e.created_at < ?)",
            (cutoff, fallback, fallback)).fetchall()
        ids = [r["task_id"] for r in rows]
        for tid in ids:
            conn.execute("DELETE FROM chat_stream_events WHERE task_id=?", (tid,))
        return len(ids)
    return await db.atxn("chat", _q)


async def journal_steps_reconcile() -> list:
    """③ Journal vs ② chat_task_steps 启动期对账, 只告警不自动补 — 文档[5] 5.3 D2 - 小欧 2026-10-03

    不自动补写: 反推业务步需重放落库侧过滤判定 = 第二套真源(违反 DRY/SRP), 且该集合增项时会静默漏补。
    不做运行期实时对账: 矛盾只在进程被杀时产生, 启动期一次性可检出; 实时比对 = O(n) 扫描拖慢热路径(KISS-DIRECT)。

    口径: Journal 不过滤、业务步含 4 类 + 5 类"落库但不计业务步"的框架步, 故帧数 > 行数属正常;
    **行数 > 帧数才是异常**(Journal 丢帧 → 该任务重连回放缺内容)。
    返回: 仅异常项 [{task_id, journal_frames, step_rows}], 无异常返回 []。
    """
    def _q(conn):
        rows = conn.execute(
            "SELECT e.task_id AS task_id, COUNT(*) AS journal_frames, "
            "(SELECT COUNT(*) FROM chat_task_steps s WHERE s.task_id = e.task_id) AS step_rows "
            "FROM chat_stream_events e GROUP BY e.task_id"
        ).fetchall()
        return [{"task_id": r["task_id"], "journal_frames": r["journal_frames"],
                 "step_rows": r["step_rows"]}
                for r in rows if r["step_rows"] > r["journal_frames"]]
    return await db.atxn("chat", _q)
