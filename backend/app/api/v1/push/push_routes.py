# -*- coding: utf-8 -*-
# 2026-11-29 小欧 - 新建 WebPush 订阅端点。
#   GET    /push/vapid-public-key  取 VAPID 公钥(前端 PushManager.subscribe 需要)
#   POST   /push/subscribe         新增/覆盖订阅(endpoint 主键幂等)
#   DELETE /push/subscribe         退订(按 endpoint + device_id 精确删除)
#   全部经 main._mount() 挂载自动获得 Bearer 鉴权; device_id 从 X-Device-Id 头读取。
"""push — WebPush 订阅端点 — 小欧 2026-11-29"""
import json
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Header
from pydantic import BaseModel

from app.db import db
from app.services.push import DEFAULT_TYPES
from app.services.push import vapid

router = APIRouter(prefix="/push", tags=["push"])


class SubscriptionKeys(BaseModel):
    p256dh: str
    auth: str


class SubscribeRequest(BaseModel):
    endpoint: str
    keys: SubscriptionKeys
    enabled_types: Optional[List[str]] = None


class UnsubscribeRequest(BaseModel):
    endpoint: str


@router.get("/vapid-public-key")
def get_vapid_public_key():
    return {"success": True, "public_key": vapid.public_key()}


@router.post("/subscribe")
async def subscribe(
    req: SubscribeRequest,
    x_device_id: str = Header(..., alias="X-Device-Id"),
):
    now = datetime.now().isoformat(timespec="seconds")
    types = json.dumps(req.enabled_types or DEFAULT_TYPES)

    def _upsert(conn):
        conn.execute(
            """
            INSERT INTO webpush_subscriptions
                (endpoint, p256dh, auth, device_id, enabled_types, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(endpoint) DO UPDATE SET
                p256dh=excluded.p256dh,
                auth=excluded.auth,
                device_id=excluded.device_id,
                enabled_types=excluded.enabled_types,
                updated_at=excluded.updated_at
            """,
            (req.endpoint, req.keys.p256dh, req.keys.auth, x_device_id, types, now, now),
        )

    await db.atxn("chat", _upsert)
    return {"success": True}


@router.delete("/subscribe")
async def unsubscribe(
    req: UnsubscribeRequest,
    x_device_id: str = Header(..., alias="X-Device-Id"),
):
    def _delete(conn):
        conn.execute(
            "DELETE FROM webpush_subscriptions WHERE endpoint=? AND device_id=?",
            (req.endpoint, x_device_id),
        )

    await db.atxn("chat", _delete)
    return {"success": True}


class SettingsRequest(BaseModel):
    enabled_types: List[str]


@router.get("/settings")
async def get_settings(x_device_id: str = Header(..., alias="X-Device-Id")):
    """读三级开关: 按 device_id 取一条订阅的 enabled_types; 未订阅返回默认全开。"""
    def _q(conn):
        row = conn.execute(
            "SELECT enabled_types FROM webpush_subscriptions WHERE device_id=? LIMIT 1",
            (x_device_id,),
        ).fetchone()
        return row[0] if row else None

    raw = await db.atxn("chat", _q)
    try:
        types = json.loads(raw) if raw else DEFAULT_TYPES
    except Exception:
        types = DEFAULT_TYPES
    return {"success": True, "enabled_types": types}


@router.put("/settings")
async def put_settings(
    req: SettingsRequest,
    x_device_id: str = Header(..., alias="X-Device-Id"),
):
    """写三级开关: 按 device_id 更新该设备全部 endpoint; 白名单过滤, 空列表=全关。"""
    types = [t for t in req.enabled_types if t in DEFAULT_TYPES]
    now = datetime.now().isoformat(timespec="seconds")

    def _u(conn):
        conn.execute(
            "UPDATE webpush_subscriptions SET enabled_types=?, updated_at=? WHERE device_id=?",
            (json.dumps(types), now, x_device_id),
        )

    await db.atxn("chat", _u)
    return {"success": True, "enabled_types": types}
