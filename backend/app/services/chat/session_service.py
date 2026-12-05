# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-08-13 - 小欧 - 新建: A7 会话业务服务(方案4.7.3步骤3)。从 api/v1/sessions.py 复制 create_session/list_sessions/
#   update_session/get_session_titles_batch/delete_session + 辅助函数(build_list_where/resolve_update_mode/build_update_sql/
#   build_update_params/record_title_history), 仅改导入归属, 业务逻辑一字不改。删除会话的 display_name 清理改为调
#   message_service.delete_session_display_names(经方法调用, 不 direct import 缓存对象, 单向方法调用)。API 层薄壳化改调本服务。
# 2026-08-19 - 小欧 - v2.0核心数据模型重构(9.5): 删record_title_history函数及update_session内调用
#   (chat_session_title_history死表退役, 系统已不消费该历史)
# 2026-08-22 - 小欧 - 北京老陈 2026-08-22 定: L2 会话级模型覆盖 model_override→sessionModel 结构化(系统首个结构化 model 定义):
#   ①SessionUpdate.sessionModel: Optional[SessionModelOverride](provider+model+display_name?); ②update_session 改 exclude_unset 区分"未提供/显式清空(null)/设置",
#     sessionModel 以 JSON 落库(替原 model_override 字符串); ③list_sessions SELECT sessionModel 列 + _parse_session_model 还原结构; ④新增 _parse_session_model(容错返 None)
# 2026-08-22 - 小欧 - 三堂会审复核整改(北京老陈 2026-08-22): ①删除本文件重复的 _parse_session_model, 改从 storage 导入全系统唯一 parse_session_model(DRY, 杜绝双份实现漂移); ②update_session 乐观锁加固: UPDATE WHERE 追加 `AND version = ?`(比对 SELECT 时的旧版本)+ rowcount==0 抛 409, 兜住 SELECT→UPDATE 并发竞态窗口的丢失更新(与 line160 客户端版本检查互补)
# 2026-08-22 - 小欧 - BUG修复(北京老陈 2026-08-22 铁律"系统代码不得退化"): 三堂会审乐观锁加固引入的参数顺序错乱——params 先 append session["version"] 后 append session_id, 而 SQL WHERE 为 `id = ? ... version = ?`, 致 id 占位被填成版本号→恒 rowcount==0→所有 update_session 必 409。修正: 先 append session_id 再 append session["version"], 与 WHERE 占位顺序一致。冒烟测试(临时脚本)捕获此回归
# 2026-08-26 - 小欧 - D-2(8.D): 新增 get_session_info(session_id), GET /sessions/{session_id} 单会话信息路由,
#   使用场景: 设置界面读取会话级信息(title/created_at/updated_at/sessionModel), 现有端点无单会话详情。
# 2026-08-26 - 小欧 - 三堂会审整改(get_session_info): ①SELECT 删除未消费的 title_locked/title_updated_at 两列(YAGNI,
#   SessionResponse 无此二字段, 查了不用); ②conn.cursor() 两步改为 conn.execute 直取, 与本文件 update/delete 路径风格一致;
#   ③docstring 使用场景补顶栏时间悬浮(已知事项①), 与设置界面并列。pytest -k "task or session" 158 passed 回归通过。
# 2026-08-29 - 小沈 - 修复: update_session 的 WHERE 裸 `version = ?` 对 version 为 NULL 的行永远不匹配(SELECT 用 COALESCE(version,1), UPDATE 未对齐)→ 迁移库 version=NULL 行更新必 409。改为 WHERE `COALESCE(version,1) = ?` 与 SELECT 对齐; 同步 SET `COALESCE(version,1)+1` 防 NULL+1=NULL 使版本号退化为空。
# 2026-09-20 - 小欧 - H1 会话删除级联取消(消除删除会话后孤儿任务继续写死数据的窗口):
#   新增 _cancel_cascade + delete_session 入口级联: 删会话前收集该 session 全部 running/paused 任务,
#   经任务原 loop run_coroutine_threadsafe 提交取消(注册 loop 判定 + self-loop 内联同步置态防死锁 +
#   收集全部 Future 等待 result(timeout=5) 落定, 杜绝 fire-and-forget 遗留后台写库窗口)。
#   compliance: SRP(级联职责收口本服务)/KISS-DIRECT/禁止backward
# 2026-09-20 - 小欧 - 三堂会审修复: _cancel_cascade二次扫描补提交快照期间新注册任务(缩小漏取消窗口)
# 2026-09-20 - 小欧 - D-2修复(删会话内存ID泄漏): delete_session 级联取消后调用 storage.forget_session_message_ids
#   (内存 track 字典 + allocator _user_ids/_assistant_ids 双侧清空), 防同 session_id 复用/内存无限增长。
#   compliance: SRP(历史归属 service)/禁止backward
# 2026-10-01 小欧 - 解 [1] E8: 删除 save_execution_steps/ExecutionStepsUpdate 导入(随 sessions.py 端点与 storage 空壳退役, 本文件零使用)
# 2026-10-03 - 小欧 - 文档[4] 5.7 项3/4: SessionResponse 补 link_enabled + 新增窄写函数 set_session_link
# 2026-10-03 - 小欧 - 文档[4] 5.7.14 单元4: set_session_link 的 UPDATE 下沉 storage.set_session_link_conn,
#   本函数改为委托(DRY, SQL 单一来源); 改判 rowcount 返回值, 不用 conn.total_changes 差值反推。
#   对外签名与 404 fail-loud 语义不变, 故 test_session_link_api.py 读写 case 继续有效。
# 2026-10-03 - 小欧 - 文档[4] 5.7.5/5.7.6 废止: 回退 SessionResponse.link_enabled 与 list_sessions/get_session_info
#   的 COALESCE(link_enabled) 两处 SELECT。理由: 前端唯一读真源是 GET /sessions/{id}/messages(5.7.13),
#   本字段零消费 —— 同一真源两个 HTTP 读出口即双通道隐患(DRY), 零消费字段即死重量(YAGNI)。
#   本条以"生产代码质量由自身判据裁决"为准, 不因既有 case 断言而保留(错误 case 一并废止, 禁以测试背书烂代码)。
# 2026-10-03 - 小欧 - 文档[4] 5.7.7/5.7.8 废止: 删除 set_session_link 函数与 PATCH /sessions/{id}/link 端点。
#   北京老陈定案: "切换开关 发到后端只能和消息一起发出, 严禁独立去影响后端的任何东西"。
#   该端点前端零调用, 即零消费死端点, 与 5.7.5/5.7.6 同类同判据(YAGNI)。写入口收敛为唯一一条:
#   消息体 link_enabled -> stream_orchestrator -> storage.set_session_link_conn。
# 2026-10-24 - 小欧 - create_session 标题截断200字符: useChatSend 把完整消息内容当标题, SessionCreate.title 无长度限制致超长标题入库, 后续 update_session 的 SessionUpdate.title max_length=200 校验必422。在此截断根治。
# 2026-11-16 - 小欧 - [23]阶段D: SessionUpdate/SessionResponse/update_session/list_sessions/get_session_info 增 routingMode
#   (会话级能力路由模式 suggest/auto/strict; 存量 NULL 读出归一 suggest) — 小欧-2026-11-16

# 2026-11-16 - 小欧 - 修正: get_session_info 输出乐观锁 version 真值(此前单会话 GET 不返回, 前端 409
#   回读恒兜底为 1 反污染共享版本); update_session 只回 success+version, 不再回显请求入参值
# 2026-11-16 - 小欧 - bug猎修: list_sessions/create_session 补 version 真值出口(此前仅 get_session_info
#   返回, 列表刷新/新建后前端无锁基准, 乐观锁保护出现空窗)
# 2026-11-18 - 小欧 - 历史页批量清理: 新增 cleanup_sessions(mode=invalid|older, days, preview)——
#   invalid=is_valid=false 或无消息/任务的空壳会话; older=updated_at 早于 N 天前;
#   在跑任务所属会话跳过, 软删除+清 workspace+清内存缓存, 预览只统计不写 — 小欧-2026-11-18
# 2026-11-18 - 小欧 - 批量清理会审整改: ①invalid 判据删 is_valid 分支(is_valid 只是创建入参 +
#   存消息后自愈置真, 拿它判空壳会连"有消息但标记未翻真"的会话一起删), 空壳只按"无用户消息且无任务"判; ②活跃集抽 _active_session_ids, 内存
#   running_tasks ∪ chat_tasks 在跑行(重启遗留任务不再漏判), 执行前二次取集宁少删不误删;
#   ③deleted 改累加 UPDATE rowcount(并发/软删出头不再虚报), 预览不下发 session_ids —
#   前端拿 ids 即清 Store, 预览阶段后端一行未删 — 小欧-2026-11-18
# 2026-12-05 - 小欧 - 删会话级联末尾追加治理台账的会话级取消, 收掉已完成会话名下仍在跑的后台任务,
#   堵孤儿进程无人收的漏洞

"""
session_service — 会话业务服务(services/chat)

职责(方案4.7.3, 小欧 2026-08-13): 会话 CRUD(创建/列表/更新/删除/批量标题) + 乐观锁 + 标题历史。
API 层仅路由薄壳 + DTO, 业务逻辑单一归属本服务(SRP)。
"""
import json
import uuid
from datetime import datetime, timedelta
from typing import List, Literal, Optional, Tuple

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.db import db
from app.db.models.chat_models import (
    BatchTitleResponse,
    SessionListResponse,
    SessionModelOverride,
    SessionResponse,
)
from app.logger import logger
from app.services.chat.message_service import delete_session_display_names
from app.services.chat.storage import (  # count_session_messages: 消息数真值唯一出口(小欧 2026-09-30)
    count_session_messages,
    forget_session_message_ids,
    list_running_tasks,
    parse_session_model,
)
from app.utils.time_utils import (  # 小欧 2026-08-08 全程统一本地时区
    format_timestamp,
    get_local_iso_timestamp,
    now_str,
    to_local_iso,
)


class SessionUpdate(BaseModel):
    """会话更新请求 — 小沈 2026-02-17; 2026-08-22 小欧 增 sessionModel(L2 会话级模型覆盖, 结构化 provider+model)"""
    title: Optional[str] = Field(None, description="会话标题", min_length=1, max_length=200)
    version: Optional[int] = Field(None, ge=1, description="乐观锁版本号")
    updated_by: Optional[str] = Field(None, description="修改者")
    sessionModel: Optional[SessionModelOverride] = Field(None, description="会话级模型覆盖(L2, 结构化 provider+model), None/不带=不改动; 显式传 null=清空跟随全局")
    routingMode: Optional[Literal["suggest", "auto", "strict"]] = Field(None, description="会话级能力路由模式, None/不带=不改动; 显式传 null=清空回默认 suggest")


def build_list_where(keyword: Optional[str], is_valid: Optional[bool],
                      for_count: bool = False) -> Tuple[str, List]:
    """过滤条件。追加"有真实内容"(北京老陈裁定隐藏空会话); 不用 is_valid——它建会话即 true, 过滤等于不过滤 — 小欧 2026-09-30"""
    where = "WHERE is_deleted = FALSE"
    params: List = []
    if keyword:
        where += " AND title LIKE ?"
        params.append(f"%{keyword}%")
    if is_valid is not None:
        where += " AND is_valid = ?"
        params.append(1 if is_valid else 0)
    where += (" AND (EXISTS(SELECT 1 FROM chat_user_message u WHERE u.session_id = chat_sessions.id)"
              "      OR EXISTS(SELECT 1 FROM chat_tasks t WHERE t.session_id = chat_sessions.id))")
    return where, params


# ===== CRUD 业务函数 =====

def create_session(session_create):
    """创建会话 — 自 api/v1/sessions.py 迁入"""
    session_id = str(uuid.uuid4())
    title = session_create.title if session_create and session_create.title else f"新会话 {now_str('%Y-%m-%d %H:%M')}"
    # 2026-10-24 小欧 - 标题截断200字符: useChatSend传完整消息内容做标题, 超长触发后续SessionUpdate 422
    title = title[:200]
    is_valid = session_create.is_valid if session_create and session_create.is_valid is not None else False
    local_time = get_local_iso_timestamp()

    with db.get_conn("chat") as conn:
        cursor = conn.cursor()
        cursor.execute(
            '''INSERT INTO chat_sessions
               (id, title, created_at, updated_at, title_locked, title_updated_at, version, is_valid)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            (session_id, title, local_time, local_time, False, local_time, 1, is_valid)
        )

    logger.info(f"创建会话成功: id={session_id}, title={title}, is_valid={is_valid}")

    return SessionResponse(
        session_id=session_id,
        title=title,
        created_at=local_time,
        updated_at=local_time,
        message_count=0,
        is_valid=is_valid,
        version=1,
    )


def list_sessions(
    page: int = 1,
    page_size: int = 20,
    keyword: Optional[str] = None,
    is_valid: Optional[bool] = None,
):
    """获取会话列表 — 自 api/v1/sessions.py 迁入"""
    with db.get_conn("chat") as conn:
        cursor = conn.cursor()

        where, params = build_list_where(keyword, is_valid, for_count=True)
        cursor.execute(f"SELECT COUNT(*) FROM chat_sessions {where}", params)
        total = cursor.fetchone()[0]

        where, params = build_list_where(keyword, is_valid, for_count=False)
        offset = (page - 1) * page_size
        cursor.execute(
            f"SELECT id, title, created_at, updated_at, is_valid, sessionModel, routingMode, "
            f"COALESCE(version, 1) as version "
            f"FROM chat_sessions {where} ORDER BY updated_at DESC, created_at DESC "
            f"LIMIT ? OFFSET ?",
            params + [page_size, offset]
        )
        rows = cursor.fetchall()
        # message_count 计数器退役, 改真值: 只数本页这些 id, 不扫全表(0.65ms/页) — 小欧 2026-09-30
        message_counts = count_session_messages(conn, [row['id'] for row in rows])

    sessions = [
        SessionResponse(
            session_id=row['id'],
            title=row['title'],
            created_at=format_timestamp(row['created_at']),
            updated_at=format_timestamp(row['updated_at']),
            message_count=message_counts[row['id']],
            is_valid=row['is_valid'],
            sessionModel=parse_session_model(row['sessionModel']),
            routingMode=row['routingMode'] or "suggest",
            version=row['version'],
        )
        for row in rows
    ]

    logger.info(f"获取会话列表: page={page}, page_size={page_size}, "
                 f"keyword={keyword}, count={len(sessions)}")
    return SessionListResponse(total=total, page=page, page_size=page_size, sessions=sessions)


def update_session(session_id: str, update_data: SessionUpdate):
    """更新会话(标题 / 会话级模型覆盖 sessionModel, 各自独立可选) — 北京老陈 2026-08-22 L2 会话级闭环:
    用 exclude_unset 区分"未提供/显式清空/设置": 仅用户实际传入的字段进 SET; sessionModel 以 JSON 结构化落库;
    version 仅自增一次; 乐观锁(version 提供且不符则 409)。"""
    provided = update_data.model_dump(exclude_unset=True)
    if ("title" not in provided and "sessionModel" not in provided
            and "routingMode" not in provided):
        raise HTTPException(status_code=400, detail="标题、模型覆盖或路由模式至少提供一个")
    try:
        with db.get_conn("chat") as conn:
            cursor = conn.cursor()
            local_time = get_local_iso_timestamp()
            cursor.execute(
                "SELECT id, COALESCE(version, 1) as version "
                "FROM chat_sessions WHERE id = ? AND is_deleted = FALSE",
                (session_id,),
            )
            session = cursor.fetchone()
            if not session:
                raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")
            if update_data.version is not None and update_data.version != session["version"]:
                logger.warning(f"版本冲突: session_id={session_id}, client_version={update_data.version}, server_version={session['version']}")
                raise HTTPException(status_code=409, detail="会话已被其他用户修改,请刷新后重试")

            set_parts: list = []
            params: list = []
            if "title" in provided:
                set_parts.append("title = ?")
                params.append(provided["title"])
                set_parts.append("title_locked = ?")
                params.append(1)
                set_parts.append("title_updated_at = ?")
                params.append(local_time)
            if "sessionModel" in provided:
                set_parts.append("sessionModel = ?")
                sm = provided["sessionModel"]  # dict 或 None(显式清空)
                params.append(json.dumps(sm, ensure_ascii=False) if sm else None)
            if "routingMode" in provided:
                set_parts.append("routingMode = ?")
                params.append(provided["routingMode"])  # 值或 None(显式清空回默认)
            set_parts.append("updated_at = ?")
            params.append(local_time)
            set_parts.append("version = COALESCE(version, 1) + 1")
            params.append(session_id)   # WHERE id = ? 占位(顺序须与SQL一致)
            params.append(session["version"])  # 乐观锁: WHERE version = ? 比对 SELECT 时的旧版本, 防并发丢失更新
            cursor.execute(
                f"UPDATE chat_sessions SET {', '.join(set_parts)} WHERE id = ? AND is_deleted = FALSE AND COALESCE(version, 1) = ?",
                params,
            )
            if cursor.rowcount == 0:
                # SELECT 与 UPDATE 之间版本被其他请求改写, 原子级冲突 → 409(与 line160 客户端版本检查互补, 兜住并发竞态窗口)
                raise HTTPException(status_code=409, detail="会话已被其他用户修改,请刷新后重试")
            new_version = session["version"] + 1
        _sm_out = provided.get("sessionModel")
        logger.info(f"更新会话成功: id={session_id}, title={provided.get('title')}, sessionModel={_sm_out}, routingMode={provided.get('routingMode')}, version={new_version}")
        return {"success": True, "version": new_version}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新会话失败: session_id={session_id}, error={str(e)}")
        raise HTTPException(status_code=500, detail="更新会话失败,请重试")


def delete_session(session_id: str):
    """删除会话(软删) + 清理 display_name 缓存 — 自 api/v1/sessions.py 迁入, 缓存清理改经 message_service 方法"""
    # 2026-09-20 小欧 H1: 删会话前级联取消该会话名下活跃任务(防孤儿任务继续写死数据) — 小欧-2026-09-20
    _cancel_cascade(session_id)
    with db.get_conn("chat") as conn:
        cursor = conn.cursor()
        cursor.execute(
            'SELECT id FROM chat_sessions WHERE id = ? AND is_deleted = FALSE',
            (session_id,)
        )
        session = cursor.fetchone()
        if not session:
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")
        local_time = get_local_iso_timestamp()
        cursor.execute(
            'UPDATE chat_sessions SET is_deleted = TRUE, updated_at = ? WHERE id = ?',
            (local_time, session_id)
        )
        # 2026-10-10 小欧 - 文档[16]: 硬删该会话 workspace 行。软删下 FK 永不触发, 此处是唯一清理出口
        # 不删物理目录（目录留存项目根, 用户自行清理）
        cursor.execute("DELETE FROM chat_session_workspaces WHERE session_id = ?", (session_id,))

    delete_session_display_names(session_id)
    forget_session_message_ids(session_id)  # D-2(2026-09-20 小欧): 清理内存消息ID缓存, 防驻留/陈旧复活
    logger.info(f"删除会话成功: id={session_id}")
    return {"success": True, "message": "会话删除成功"}


def _active_session_ids(conn) -> set:
    """在跑任务所属会话集合 — 小欧 2026-11-18

    两源取并: 本进程内存 running_tasks(实时 running/paused) ∪ chat_tasks 在跑行
    (list_running_tasks, 与历史页角标同一真源)。只查内存会漏掉服务重启后无人接管的
    在跑任务, 批量清理会把它们所属会话连带软删。
    """
    # 延迟导入避环(与 _cancel_cascade 同款)
    from app.services.task.task_state import running_tasks

    ids = {
        meta.get("session_id")
        for meta in list(running_tasks.values())
        if meta.get("status") in ("running", "paused")
    }
    ids.update(t["session_id"] for t in list_running_tasks(conn))
    ids.discard(None)
    return ids


def cleanup_sessions(mode: str, days: int = 30, preview: bool = False) -> dict:
    """批量清理会话(软删除) — 小欧 2026-11-18

    mode='invalid': 空壳会话(无任何用户消息且无任何任务);
    mode='older': updated_at 早于「现在 - days 天」(本地 ISO 字符串同格式可比)。
    在跑任务所属会话一律跳过并计入 skipped_active(内存 ∪ DB 在跑行), 执行前二次核验。
    preview=True 只统计不写库, session_ids 返回空(未删的 id 不能给前端清 Store);
    执行时软删除 + 清 workspace 行 + 清 display_name/消息ID 内存缓存。
    返回 count(命中数)/sample_titles/session_ids/skipped_active/cutoff/deleted(实删行数)。
    """
    cutoff = (datetime.now() - timedelta(days=days)).isoformat()
    where = "is_deleted = FALSE"
    params: list = []
    if mode == "invalid":
        # 空壳的唯一事实判据是"没有用户消息且没有任务"。is_valid 不作判据: 它只是创建时入参
        # (前端传 true, 测试/旧数据可为 false) + 首次存消息时的自愈标记, 拿它判空壳会命中"有
        # 消息但标记尚未翻真"的会话, 把内容一起软删(与 build_list_where 不用 is_valid 同判)。
        where += (
            " AND NOT EXISTS(SELECT 1 FROM chat_user_message u WHERE u.session_id = chat_sessions.id)"
            " AND NOT EXISTS(SELECT 1 FROM chat_tasks t WHERE t.session_id = chat_sessions.id)"
        )
    elif mode == "older":
        where += " AND updated_at IS NOT NULL AND updated_at < ?"
        params.append(cutoff)
    else:
        raise HTTPException(status_code=400, detail=f"未知清理模式: {mode}")

    with db.get_conn("chat") as conn:
        rows = conn.execute(
            f"SELECT id, title FROM chat_sessions WHERE {where} ORDER BY updated_at ASC",
            params,
        ).fetchall()
        _active = _active_session_ids(conn)
        targets = [(r["id"], r["title"]) for r in rows if r["id"] not in _active]
        result = {
            "mode": mode,
            "days": days,
            "cutoff": cutoff if mode == "older" else None,
            "count": len(targets),
            "skipped_active": len(rows) - len(targets),
            "sample_titles": [title for _, title in targets[:5]],
            "session_ids": [] if preview else [sid for sid, _ in targets],
            "deleted": 0,
        }
        if preview or not targets:
            return result
        # 预览到执行之间(弹窗停留/用户操作)可能新起任务, 写前二次取活跃集, 宁少删不误删
        _still_active = _active_session_ids(conn)
        kept = [(sid, title) for sid, title in targets if sid not in _still_active]
        ids = [sid for sid, _ in kept]
        result.update(
            count=len(kept),
            skipped_active=len(rows) - len(kept),
            sample_titles=[title for _, title in kept[:5]],
            session_ids=ids,
        )
        if not ids:
            return result
        now = get_local_iso_timestamp()
        deleted = 0
        # 分批 UPDATE 避开 SQLite 变量上限(999)
        for start in range(0, len(ids), 400):
            chunk = ids[start:start + 400]
            ph = ",".join("?" for _ in chunk)
            # 2026-11-18 小欧 - 补 is_deleted = FALSE: targets 取自 where(is_deleted=FALSE) 的快照, 但预览到
            #   执行之间可能有并发删除; 不限定未删行会把已删行再算一次 rowcount, deleted 虚高(实删数失真) — 小欧-2026-11-18
            cur = conn.execute(
                f"UPDATE chat_sessions SET is_deleted = TRUE, updated_at = ? "
                f"WHERE id IN ({ph}) AND is_deleted = FALSE",
                [now] + chunk,
            )
            deleted += cur.rowcount or 0
            conn.execute(
                f"DELETE FROM chat_session_workspaces WHERE session_id IN ({ph})",
                chunk,
            )
        result["deleted"] = deleted

    if result["deleted"]:
        for sid in result["session_ids"]:
            delete_session_display_names(sid)
            forget_session_message_ids(sid)
        logger.info(f"批量清理会话成功: mode={mode} count={result['deleted']}")
    return result


def _cancel_cascade(session_id: str) -> None:
    """H1: 取消该会话下全部 running_tasks 中活跃任务 — 小欧 2026-09-20
    sync 函数(delete_session 走 API 线程池)不能直接 await cancel_task; 任务注册时已绑定自身 loop
    (_task 字段), 用 run_coroutine_threadsafe 把取消动作提交回该任务的原 loop —— asyncio.Lock 不跨 loop,
    绝不在本线程新建 loop(asyncio.run 会新建 loop → running_tasks_lock 绑定错 loop → 状态写坏/卡死)。
    2026-09-20 小欧 A-5: 收集全部 Future 并等待完成 —— 级联取消先于删除会话落定, 杜绝 fire-and-forget
    遗留后台写库窗口; f.result(timeout=5) 超时仅告警不阻断删除(KISS, 防死等)。
    self-loop 分支(async 内联调 _cancel_cascade, 当前线程即目标 loop 线程): run_coroutine_threadsafe
    提交的协程永得不到调度(future.result 阻塞 loop) → 死锁; 故直接同步置态(事件循环单线程, sync
    函数不 yield, 与 loop 内协程互不并发, 等价于持 running_tasks_lock 的串行写), 并仍 create_task
    调度 cancel_task 拿全 agent 取消信号。仅内联测试场景触发, 生产 delete_session 走线程池非 self-loop。"""
    import asyncio  # 2026-09-20 小欧 H1: run_coroutine_threadsafe/get_event_loop 需 asyncio — 小欧-2026-09-20
    import threading  # 2026-09-20 小欧 A-5: _thread_id 判 self-loop — 小欧-2026-09-20
    try:
        from app.services.task.task_runtime import cancel_task
        from app.services.task.task_state import running_tasks
        submitted = set()  # 修复(小欧 2026-09-20): 追踪已提交取消的task, 防快照间漏取消
        futures = []
        for _tid, _meta in list(running_tasks.items()):
            if _meta.get("session_id") == session_id and _meta.get("status") in ("running", "paused"):
                submitted.add(_tid)
                _task_obj = _meta.get("_task")
                _loop = _task_obj.get_loop() if _task_obj is not None else asyncio.get_event_loop()
                # loop 已关闭则跳过: 不创建 coroutine, 防 never awaited 警告 — 小欧-2026-09-20
                if _loop.is_closed():
                    logger.info(f"[H1] 目标loop已关闭, 任务已终止: session={session_id}, task={_tid}")
                    continue
                # self-loop 检测: 当前线程即目标 loop 运行线程(仅内联调用) — 小欧 2026-09-20
                if getattr(_loop, "_thread_id", None) == threading.get_ident():
                    _meta["cancelled"] = True
                    _meta["status"] = "cancelled"
                    _loop.create_task(cancel_task(_tid, session_id, "session_deleted"))
                    logger.info(f"[H1] 会话删除级联取消(self-loop同步置态): session={session_id}, task={_tid}")
                else:
                    _future = asyncio.run_coroutine_threadsafe(
                        cancel_task(_tid, session_id, "session_deleted"), _loop)
                    futures.append((_tid, _future))
                    logger.info(f"[H1] 会话删除级联取消任务: session={session_id}, task={_tid}")
        # 修复(小欧 2026-09-20): 二次扫描, 补提交快照期间新注册的任务(缩小漏取消窗口)
        for _tid2, _meta2 in list(running_tasks.items()):
            if _tid2 not in submitted and _meta2.get("session_id") == session_id and _meta2.get("status") in ("running", "paused"):
                _task_obj2 = _meta2.get("_task")
                _loop2 = _task_obj2.get_loop() if _task_obj2 is not None else asyncio.get_event_loop()
                if _loop2.is_closed():
                    continue
                if getattr(_loop2, "_thread_id", None) == threading.get_ident():
                    _meta2["cancelled"] = True
                    _meta2["status"] = "cancelled"
                    _loop2.create_task(cancel_task(_tid2, session_id, "session_deleted"))
                else:
                    _future2 = asyncio.run_coroutine_threadsafe(
                        cancel_task(_tid2, session_id, "session_deleted"), _loop2)
                    futures.append((_tid2, _future2))
                logger.info(f"[H1] 二次扫描补提交取消: session={session_id}, task={_tid2}")
        # 等待全部取消完成(超时仅告警不阻断删除) — 小欧 2026-09-20
        for _tid, _future in futures:
            try:
                _future.result(timeout=5.0)
            except Exception as _e:  # TimeoutError/CancelledError/任务内异常均告警放行
                logger.warning(f"[H1] 级联取消任务 {_tid} 等待超时/失败: {_e}")
        # 2026-12-05 小欧: 收尾补 Hub 会话级联(非阻塞) — 堵"chat 已终态、名下 shell/delegate 无人收"的孤儿漏洞
        from app.services.task.task_hub import hub
        hub.cancel(session_id=session_id)
    except Exception as _e:
        logger.warning(f"[H1] 级联取消遍历失败(session={session_id}): {_e}")


def get_session_titles_batch(session_ids: str):
    """批量获取会话标题 — 自 api/v1/sessions.py 迁入"""
    id_list = [sid.strip() for sid in session_ids.split(',') if sid.strip()]

    if not id_list:
        raise HTTPException(status_code=400, detail="会话ID列表不能为空")

    if len(id_list) > 100:
        raise HTTPException(status_code=400, detail="最多一次查询100个会话")

    with db.get_conn("chat") as conn:
        cursor = conn.cursor()
        placeholders = ','.join(['?' for _ in id_list])
        cursor.execute(
            f'''SELECT id, title,
                     COALESCE(title_locked, 0) as title_locked,
                     COALESCE(title_updated_at, created_at) as title_updated_at
                FROM chat_sessions
                WHERE id IN ({placeholders}) AND is_deleted = FALSE''',
            id_list
        )
        rows = cursor.fetchall()

    sessions = []
    for row in rows:
        sessions.append({
            "session_id": row['id'],
            "title": row['title'],
            "title_locked": bool(row['title_locked']),
            "title_updated_at": to_local_iso(row['title_updated_at'])
        })

    logger.info(f"批量获取会话标题: count={len(sessions)}, session_ids={session_ids}")
    return BatchTitleResponse(sessions=sessions)


def get_session_info(session_id: str):
    """D-2(8.D): 单会话信息 — 返回 chat_sessions 单行(title/created_at/updated_at/is_valid/sessionModel/routingMode/version) + 真值消息数。
    使用场景: 设置界面读取会话级信息(8.D-2 验收) + 顶栏创建/更新时间悬浮数据源(8.B 已知事项①), 现有端点无单会话信息 — 小欧 2026-08-26
    message_count 改真值(计数器退役) — 小欧 2026-09-30"""
    with db.get_conn("chat") as conn:
        row = conn.execute(
            "SELECT id, title, created_at, updated_at, is_valid, "
            "sessionModel, routingMode, COALESCE(version, 1) as version "
            "FROM chat_sessions WHERE id = ? AND is_deleted = FALSE",
            (session_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")
        message_count = count_session_messages(conn, [session_id])[session_id]
    return SessionResponse(
        session_id=row['id'],
        title=row['title'],
        created_at=format_timestamp(row['created_at']),
        updated_at=format_timestamp(row['updated_at']),
        message_count=message_count,
        is_valid=row['is_valid'],
        sessionModel=parse_session_model(row['sessionModel']),
        routingMode=row['routingMode'] or "suggest",
        version=row['version'],
    )
