# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 记忆管理路由薄壳(候选队列读取/批量确认/批量拒绝/条目列表/软删除/反馈回写),
#   业务全部下沉到 services.memory, 路由只做参数解包与 db.atxn 离载; 挂载走 main._mount 自动鉴权。
# 2026-11-30 小欧 - 整改: 删除接口仅软删除, 移除 soft=false 物理删除通道。
# 2026-11-30 opencode - 补齐治理入口: 恢复软删除(POST /memory/items/{id}/restore, rejected→候选)与
#   单条目审计链查询(GET /memory/items/{id}/audit), 业务下沉 store, 路由仅解包与 db.atxn 离载。
"""记忆管理路由：管理页候选批量操作与反馈回写的薄壳入口。"""
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.db.database import db
from app.services.memory import feedback as feedback_service
from app.services.memory import store, write_gate

router = APIRouter()


class ItemIdsIn(BaseModel):
    item_ids: List[str] = Field(..., description="记忆条目 id 列表")
    task_id: Optional[str] = Field(default=None, description="关联任务 id（可选，用于审计与观测回填）")


class FeedbackIn(BaseModel):
    item_ids: List[str] = Field(..., description="被标注的记忆条目 id 列表")
    accepted: bool = Field(..., description="True=采纳，False=纠正")
    task_id: Optional[str] = Field(default=None, description="关联任务 id（可选，用于观测回填）")


@router.get("/memory/items")
async def list_items(
    status: Optional[str] = Query(default=None),
    kind: Optional[str] = Query(default=None),
    scope: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
) -> Dict[str, Any]:
    """按状态/类型/范围列出记忆条目（管理页浏览与删除）。"""
    items = await db.atxn(
        "chat", lambda c: store.list_items(c, status=status, kind=kind, scope=scope, limit=limit))
    return {"items": [asdict(i) for i in items]}


@router.get("/memory/candidates")
async def list_candidates(limit: int = Query(default=200, ge=1, le=500)) -> Dict[str, Any]:
    """候选队列（管理页批量通过/拒绝的数据源）。"""
    items = await db.atxn("chat", lambda c: store.list_candidates(c, limit=limit))
    return {"items": [asdict(i) for i in items]}


@router.post("/memory/candidates/confirm")
async def confirm_candidates(body: ItemIdsIn) -> Dict[str, Any]:
    """批量通过候选：走 write_gate.confirm_items 同一入口。"""
    changed = await db.atxn(
        "chat", lambda c: write_gate.confirm_items(
            c, body.item_ids, actor="admin", task_id=body.task_id))
    return {"ok": True, "changed": changed}


@router.post("/memory/candidates/reject")
async def reject_candidates(body: ItemIdsIn) -> Dict[str, Any]:
    """批量拒绝候选：走 write_gate.reject_items 同一入口。"""
    changed = await db.atxn(
        "chat", lambda c: write_gate.reject_items(
            c, body.item_ids, actor="admin", task_id=body.task_id))
    return {"ok": True, "changed": changed}


@router.delete("/memory/items/{item_id}")
async def delete_item(
    item_id: str,
    task_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """软删除记忆条目（置 rejected，保留审计链）。"""
    ok = await db.atxn(
        "chat", lambda c: store.delete_item(
            c, item_id, actor="admin", task_id=task_id))
    return {"ok": ok}


@router.post("/memory/items/{item_id}/restore")
async def restore_item(
    item_id: str,
    task_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """恢复软删除条目：rejected → candidate（仍需确认才生效）；安全拒绝脱敏壳不可恢复。"""
    ok = await db.atxn(
        "chat", lambda c: store.restore_item(
            c, item_id, actor="admin", task_id=task_id))
    return {"ok": ok}


@router.get("/memory/items/{item_id}/audit")
async def list_item_audit(
    item_id: str,
    limit: int = Query(default=50, ge=1, le=200),
) -> Dict[str, Any]:
    """单条目审计链（最新在前），供管理页还原治理过程。"""
    items = await db.atxn(
        "chat", lambda c: store.list_item_audit(c, item_id, limit=limit))
    return {"items": items}


@router.post("/memory/feedback")
async def submit_feedback(body: FeedbackIn) -> Dict[str, Any]:
    """采纳/纠正回写：走 feedback.apply 同一入口。"""
    changed = await db.atxn(
        "chat", lambda c: feedback_service.apply(
            c, item_ids=body.item_ids, accepted=body.accepted,
            actor="user", task_id=body.task_id))
    return {"ok": True, "changed": changed}
