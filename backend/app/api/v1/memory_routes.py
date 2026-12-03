# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 记忆管理路由薄壳(候选队列读取/批量确认/批量拒绝/条目列表/删除/反馈回写),
#   业务全部下沉到 services.memory, 路由只做参数解包与 db.atxn 离载; 挂载走 main._mount 自动鉴权。
# 2026-11-30 小欧 - 整改: 删除接口仅删除, 移除 soft=false 物理删除通道。
# 2026-11-30 opencode - 补齐治理入口: 恢复删除(POST /memory/items/{id}/restore, rejected→候选)与
#   单条目审计链查询(GET /memory/items/{id}/audit), 业务下沉 store, 路由仅解包与 db.atxn 离载。
# 2026-11-30 opencode - 条目列表升级为多条件分页(来源/关键字/时间窗/排序/offset, 返回同口径 total),
#   新增 GET /memory/stats 健康度概览, 承接管理页概览与下钻。
# 2026-11-30 opencode - 新增 GET /memory/runtime 运行时只读视图(情景四场景 + 程序同类任务步骤),
#   业务下沉 runtime_view, 路由仍只解包与 db.atxn 离载。

# 2026-12-02 opencode - 术语统一: 恢复软删除→恢复删除、安全拒绝脱敏壳→安全拦截脱敏壳; 历史措辞同步, 路由契约不变。
# 2026-12-02 opencode - 候选队列收紧: GET /memory/candidates 只返回需人工确认的候选(模型推断/外部导入/
#   替换记忆)并附 review 风险说明, user_implicit 交频次与超时自动处理、另计 auto_handled, 不占用人工队列。
# 2026-12-02 22:35:13 小欧 - GET /memory/stats 删 expiring_days 查询参数(恒零统计已移除)。
# 2026-12-03 小欧 - 新增 POST /memory/items/{mem_handle}/edit: 人工编辑正文/标题/主体, 走
#   write_gate.revise_item 候选制修正(正文/类型变更生成修正候选经 revises 链替换、撞活条目报 conflict
#   不静默合并、纯标注就地 amend); 敏感内容由 revise 内部门控同口径拦截。
# 2026-12-03 opencode - 三堂会审落实: edit 仅 active/candidate 可编辑(其它状态 reason=invalid_status);
#   正文/类型变更统一为确认后经 revises 链替换旧条目(候选不再编辑时提前作废)。
# 2026-12-03 opencode - 管理端彻底删除: 新增 POST /memory/items/{mem_handle}/purge(store.purge_item 物理移除
#   条目+审计链+向量行, FTS 触发器自清, 不可恢复), 与 DELETE(丢弃=软删可恢复)语义相反; DELETE 仅注释补"丢弃"。
# 2026-12-03 opencode - 三堂会审修正: edit 契约明确为标题/正文/主题(不含 kind/importance), 修正候选再编辑
#   时后端继承原 revises 目标准确替换原活条目; 补 rejected 结果的 dangerous 兜底, 不把门控拒绝误报为 revised。
# 2026-12-03 opencode - 三堂会审核实整改: 反馈术语统一为"加分/减分", FeedbackIn.accepted 描述与
#   submit_feedback docstring 对齐前端及 [70] 文档; accepted 语义与升降权行为不变。

"""记忆管理路由：管理页候选批量操作与反馈回写的薄壳入口。"""
import logging
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.db.database import db
from app.services.memory import feedback as feedback_service
from app.services.memory import runtime_view, store, write_gate

logger = logging.getLogger(__name__)

router = APIRouter()


class MemHandlesIn(BaseModel):
    mem_handles: List[str] = Field(..., description="记忆条目 id 列表")
    task_id: Optional[str] = Field(default=None, description="关联任务 id（可选，用于审计与观测回填）")


class FeedbackIn(BaseModel):
    mem_handles: List[str] = Field(..., description="被标注的记忆条目 id 列表")
    accepted: bool = Field(..., description="True=加分，False=减分（质量评价/升降权）")
    task_id: Optional[str] = Field(default=None, description="关联任务 id（可选，用于观测回填）")


@router.get("/memory/items")
async def list_items(
    status: Optional[str] = Query(default=None),
    kind: Optional[str] = Query(default=None),
    scope: Optional[str] = Query(default=None),
    source_type: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, description="标题/主题/内容关键字"),
    recorded_from: Optional[str] = Query(default=None, description="记录时间下界(ISO)"),
    recorded_to: Optional[str] = Query(default=None, description="记录时间上界(ISO)"),
    confidence_below: Optional[float] = Query(default=None, ge=0.0, le=1.0, description="置信度下探阈值"),
    expiring_days: Optional[int] = Query(default=None, ge=0, le=365, description="临期窗口(天)"),
    max_use_count: Optional[int] = Query(default=None, ge=0, description="使用次数上限"),
    sort: str = Query(default="recorded_desc", description="排序白名单键"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    """按多条件分页列出记忆条目；返回同口径 total 供分页显示真实总量。"""
    def _load(conn):
        items = store.list_items(
            conn, status=status, kind=kind, scope=scope, source_type=source_type,
            q=q, recorded_from=recorded_from, recorded_to=recorded_to,
            confidence_below=confidence_below, expiring_days=expiring_days,
            max_use_count=max_use_count, sort=sort, limit=limit, offset=offset)
        total = store.count_items(
            conn, status=status, kind=kind, scope=scope, source_type=source_type,
            q=q, recorded_from=recorded_from, recorded_to=recorded_to,
            confidence_below=confidence_below, expiring_days=expiring_days,
            max_use_count=max_use_count)
        return {"items": [asdict(i) for i in items], "total": total}

    return await db.atxn("chat", _load)


@router.get("/memory/stats")
async def memory_stats(
    low_confidence: float = Query(default=0.5, ge=0.0, le=1.0),
) -> Dict[str, Any]:
    """记忆健康度聚合概览：状态/类型/范围计数与低置信。"""
    return await db.atxn(
        "chat",
        lambda c: store.stats(c, low_confidence=low_confidence))


@router.get("/memory/runtime")
async def memory_runtime(
    session_id: str = Query(..., description="会话锚点（必填）"),
    task_id: Optional[str] = Query(default=None, description="任务锚点（可选，用于断点续跑/决策溯源/程序记忆）"),
    user_input: Optional[str] = Query(default=None, description="任务输入原文（可选，缺省按 task_id 回查）"),
) -> Dict[str, Any]:
    """运行时记忆只读视图：按会话/任务实时派生情景四场景与程序同类任务步骤，不落库。"""
    return await db.atxn(
        "chat",
        lambda c: runtime_view.build_runtime_view(
            c, session_id=session_id, task_id=task_id, user_input=user_input))


@router.get("/memory/candidates")
async def list_candidates(limit: int = Query(default=200, ge=1, le=500)) -> Dict[str, Any]:
    """待确认队列（管理页批量通过/拒绝的数据源）。

    只返回需人工判断真实性的候选（模型推断/外部导入/替换记忆），每条附 review 风险说明；
    user_implicit 由频次达标自动确认与超时作废自动收敛，不进人工队列，另计 auto_handled。
    """
    items = await db.atxn("chat", lambda c: store.list_candidates(c, limit=limit))
    review_items: List[Dict[str, Any]] = []
    auto_handled = 0
    for item in items:
        plan = write_gate.review_plan(item)
        if plan is None:
            auto_handled += 1
            continue
        payload = asdict(item)
        payload["review"] = plan
        review_items.append(payload)
    return {"items": review_items, "auto_handled": auto_handled}


@router.post("/memory/candidates/confirm")
async def confirm_candidates(body: MemHandlesIn) -> Dict[str, Any]:
    """批量通过候选：走 write_gate.confirm_items 同一入口。"""
    changed = await db.atxn(
        "chat", lambda c: write_gate.confirm_items(
            c, body.mem_handles, actor="admin", task_id=body.task_id))
    return {"ok": True, "changed": changed}


class EditItemIn(BaseModel):
    title: Optional[str] = Field(default=None, description="新标题（可选，缺省不改）")
    content: Optional[str] = Field(default=None, description="新正文（可选，缺省不改）")
    subject: Optional[str] = Field(default=None, description="新主题（可选，缺省不改）")


@router.post("/memory/items/{mem_handle}/edit")
async def edit_item(
    mem_handle: str,
    body: EditItemIn,
    task_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """人工编辑条目正文/标题/主体：走 write_gate.revise_item 候选制修正。

    仅 active/candidate 可编辑, 其它状态返回 invalid_status；正文变更生成修正候选，经 revises
    链在确认后替换旧条目；撞活条目返回 conflict 不静默合并；纯标注就地 amend；命中敏感内容返回
    dangerous。返回 change_type 供前端提示。kind 重分类与 importance 调分不在此入口受理。
    """
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        return {"ok": False, "reason": "empty_changes"}
    result = await db.atxn(
        "chat", lambda c: write_gate.revise_item(
            c, mem_handle, changes, actor="admin", task_id=task_id))
    if result is None:
        return {"ok": False, "reason": "not_found"}
    if "error" in result:
        reason = "dangerous" if result["error"] == "dangerous_content" else result["error"]
        return {"ok": False, "reason": reason, "mem_handle": mem_handle}
    if "conflict_with" in result:
        return {"ok": False, "reason": "conflict", **result}
    # 兜底: 门控若把修正落为 rejected(非预期), 按 dangerous 如实返回, 不误报为 revised 成功。
    if result.get("status") == "rejected":
        return {"ok": False, "reason": "dangerous", "mem_handle": mem_handle}
    change_type = ("amended" if result.get("amended")
                   else "unchanged" if result.get("unchanged") else "revised")
    return {"ok": True, "change_type": change_type, **result}


@router.post("/memory/candidates/reject")
async def reject_candidates(body: MemHandlesIn) -> Dict[str, Any]:
    """批量拒绝候选：走 write_gate.reject_items 同一入口。"""
    changed = await db.atxn(
        "chat", lambda c: write_gate.reject_items(
            c, body.mem_handles, actor="admin", task_id=body.task_id))
    return {"ok": True, "changed": changed}


@router.delete("/memory/items/{mem_handle}")
async def delete_item(
    mem_handle: str,
    task_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """丢弃记忆条目（软删、可恢复：置 rejected 保留审计链）。"""
    ok = await db.atxn(
        "chat", lambda c: store.delete_item(
            c, mem_handle, actor="admin", task_id=task_id))
    return {"ok": ok}


@router.post("/memory/items/{mem_handle}/purge")
async def purge_item(
    mem_handle: str,
    task_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """彻底删除记忆条目（物理移除、不可恢复）：区别于丢弃（置 rejected 可恢复）。"""
    ok = await db.atxn(
        "chat", lambda c: store.purge_item(c, mem_handle))
    logger.info("memory purge handle=%s ok=%s task_id=%s", mem_handle, ok, task_id)
    return {"ok": ok}


@router.post("/memory/items/{mem_handle}/restore")
async def restore_item(
    mem_handle: str,
    task_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """恢复删除条目：rejected → candidate（仍需确认才生效）；安全拦截脱敏壳不可恢复。"""
    ok = await db.atxn(
        "chat", lambda c: store.restore_item(
            c, mem_handle, actor="admin", task_id=task_id))
    return {"ok": ok}


@router.get("/memory/items/{mem_handle}/audit")
async def list_item_audit(
    mem_handle: str,
    limit: int = Query(default=50, ge=1, le=200),
) -> Dict[str, Any]:
    """单条目审计链（最新在前），供管理页还原治理过程。"""
    items = await db.atxn(
        "chat", lambda c: store.list_item_audit(c, mem_handle, limit=limit))
    return {"items": items}


@router.post("/memory/feedback")
async def submit_feedback(body: FeedbackIn) -> Dict[str, Any]:
    """加分/减分回写：走 feedback.apply 同一入口。"""
    changed = await db.atxn(
        "chat", lambda c: feedback_service.apply(
            c, mem_handles=body.mem_handles, accepted=body.accepted,
            actor="user", task_id=body.task_id))
    return {"ok": True, "changed": changed}
