# -*- coding: utf-8 -*-
# v2.0 C1/C2 任务级回放与统计接口 — 小欧 2026-08-19
# 2026-08-29 - 小沈 - 修复#17: 两端点读库由同步 db.get_conn 改为 db.atxn 离载子线程, 不阻塞事件循环
# 2026-10-11 10:13:16 - 小欧 - 北京老陈令「final 的时候回填事件列表」: 新增 POST /chat/execution/task/{task_id}/process-events 端点 + ProcessEventsBody(不设条数上限/不校验 kind, 送什么存什么); 落库经 db.atxn offload(同文件 C1/C2 范式), 存在性用轻量 SELECT 1(不用 get_task_detail 避白跑解析), 404 显式回抛、其余异常只记日志不阻断 — 小欧-2026-10-11
# 2026-11-17 - 小欧 - [46b] P2b 任务列表数据契约对齐: ProcessEventsBody 增可选 ref_ledger(前端 final 帧上交的引用台账 wire 快照, 权威源在前端 store), 端点在 save_process_events 后直写 chat_tasks.ref_ledger_json 列(任务已终态, 幂等覆盖, 只写本列不触其他字段) — 小欧-2026-11-17
# 2026-11-18 - 小欧 - [46b] 会审整改: ref_ledger 收口到 update_task 唯一写路径(原裸 UPDATE 绕开白名单/
#   序列化/0 行告警, 同一列两套写法); 并补 wire schema 校验(条目形状/长度/条数上限), 空 path 条目落库前丢弃;
#   空数组不再覆盖已有快照 — 小欧-2026-11-18
# 2026-11-18 opencode - RefLedgerEntry 补 kind(引用种类随快照落库): 前端冷启动按 url 开外链;
#   可选字段, 存量快照无值时按文件处理 — opencode-2026-11-18
# 2026-12-21 小欧 - steps读口增 since_index 增量游标与 total: 三级弹窗运行期按已加载最大step_index续拉尾部(全量重拉O(n²)整改); 旧调用不传参行为不变, 每步附step_index供合并去重 — 小欧-2026-12-21
"""
task_execution — C1 任务详情统计 + C2 按 task_id 步骤回放
落在 chat 域（与 execution_stream C3 同域）
"""
from typing import List, Optional  # [46b] P2b: ProcessEventsBody.ref_ledger 可选字段

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import db
from app.logger import logger
from app.services.chat.storage import (
    get_task_detail,
    get_task_tool_stats,
    load_step_rows,
    load_user_message_by_task,
    save_process_events,
    update_task,
)

router = APIRouter()


class LineRange(BaseModel):
    """台账条目的行区间 — 小欧 2026-11-18"""
    start: int = Field(..., ge=0)
    end: int = Field(..., ge=0)


class RefLedgerEntry(BaseModel):
    """引用台账 wire 条目 — 小欧 2026-11-18

    与前端 task.api.ts RefLedgerWireEntry 同形。path 缺省空串用于兼容存量快照(旧版写过 ''),
    落库前统一丢弃空 path 条目 —— 点不动的台账行没有展示意义。
    """
    label: str = Field(..., max_length=300)
    path: str = Field("", max_length=1024)
    lineRange: Optional[LineRange] = None
    # 2026-11-18 opencode - 引用种类落库(前端按 url 开外链/其余重读文件); 存量快照无此字段=
    #   None, 读侧按文件处理, 不改变旧数据行为
    kind: Optional[str] = Field(None, max_length=20)
    ts: int


class ProcessEventsBody(BaseModel):
    """事件列表快照请求体 — 小欧 2026-10-11

    **不做条数限制, 不校验 kind 合法性**(北京老陈令「不能限制」+「送什么存什么」):
    本层零事件类型知识、不维护任何类型清单、不设条数上限, 原样存前端送来的事件列表。
    真实任务的事件量由前端 useTaskInfo 自然决定(条数等同该任务实际发生的过程事件)。

    typescript 侧对应: TaskDetail.process_events(历史回放读侧) — 小欧-2026-10-11
    """
    events: list = Field(default_factory=list)
    # [46b] P2b 小欧 2026-11-17: 可选引用台账快照(wire 形态, 前端 final 帧上交, 只存路径不存正文)
    # 2026-11-18 - 小欧 - 补形状/条数校验: 台账是前端上交的外部输入, 无上限入库会撑爆行且前端渲染无界
    ref_ledger: Optional[List[RefLedgerEntry]] = Field(None, max_length=100)


@router.get("/chat/execution/task/{task_id}")
async def get_task_detail_endpoint(task_id: str):
    """C1: 任务详情 + 工具统计"""
    def _read(conn):
        task = get_task_detail(conn, task_id)
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        tool_stats = get_task_tool_stats(conn, task_id)
        user_msg = load_user_message_by_task(conn, task_id)
        return {
            "task": task,
            "tool_stats": tool_stats,
            "user_message": user_msg,
        }
    return await db.atxn("chat", _read)


@router.get("/chat/execution/task/{task_id}/steps")
async def get_task_steps_endpoint(task_id: str, since_index: int = -1):
    """C2: 按 task_id 步骤回放; since_index(缺省-1=全量含首行, 兼容旧调用)之后增量返回,
    每步附 step_index, total 为库内该任务总步数(增量时判断是否还有更多) — 小欧-2026-12-21
    存在性语义: task_id 不存在与存在但无步同形(200 空列表), 调用方不得据此判任务存在性 — 小欧-2026-12-21"""
    def _read(conn):
        steps = [{**d, "step_index": idx}
                 for idx, d in load_step_rows(conn, task_id, since_index)]
        total = int(conn.execute(
            "SELECT COUNT(*) FROM chat_task_steps WHERE task_id=?", (task_id,)
        ).fetchone()[0])
        return {"task_id": task_id, "steps": steps, "count": len(steps), "total": total}
    return await db.atxn("chat", _read)


@router.post("/chat/execution/task/{task_id}/process-events")
async def save_task_process_events_endpoint(task_id: str, body: ProcessEventsBody):
    """事件列表快照回填(北京老陈令「final 的时候回填事件列表」) — 小欧 2026-10-11

    数据源是前端 useTaskInfo 产出的 processEvents(即事件列表/浮层显示的那份),
    前端收到 type='final' 帧时调用一次。**排除 heartbeat 由前端 filter 完成, 本层不判类型。**

    **不做条数限制**(北京老陈令「不能限制」), 原样存前端送来的事件列表。

    落库 offload 出事件循环(同本文件 C1/C2 范式): 被动写端点不做 loop 内同步 DB I/O。
    失败只记日志不回滚 —— 北京老陈定案「回填失败就失败, 不紧要」, 且绝不让
    快照写入失败打断任务收尾链路。

    幂等: 同 task_id 重复调用覆盖为最新快照。
    """
    def _write(conn):
        # 存在性校验用轻量单列查询, 不用 get_task_detail —— 后者会连带跑 parse_json(artifacts/
        # process_events)+ parse_session_model + history_context 子查询, 为一次存在性判断白跑
        # 四段解析(KISS-DIRECT/SLAP: 写端点只需"这行在不在")。
        exists = conn.execute(
            "SELECT 1 FROM chat_tasks WHERE task_id=?", (task_id,)
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        save_process_events(conn, task_id, body.events)
        # [46b] P2b 小欧 2026-11-17: 台账快照随任务终态快照落库(幂等覆盖)
        # 2026-11-18 - 小欧 - 会审整改: 改走 update_task 唯一写路径(白名单/序列化/0 行告警同源),
        #   不再裸 UPDATE; 空数组不覆盖已有快照(冷启动空 store 上传 [] 会擦掉真实数据)
        _refs = [e.model_dump() for e in body.ref_ledger or [] if e.path]
        if _refs:
            update_task(conn, task_id=task_id, ref_ledger=_refs)
    try:
        await db.atxn("chat", _write)
    except HTTPException:
        raise                              # 任务不存在 = 调用方错误, 显式 404 不吞
    except Exception as e:
        # 北京老陈定案「回填失败就失败, 不紧要」: 非 404 的异常(如 DB 锁/IO)只记日志,
        # 返回 success 避免前端误判打断任务收尾。atxn 会回抛异常, 故此处能捕获。
        logger.warning(f"[task] 事件列表快照回填失败(task={task_id}): {e}")
    return {"success": True, "count": len(body.events)}
