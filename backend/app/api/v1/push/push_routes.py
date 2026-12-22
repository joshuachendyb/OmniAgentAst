# -*- coding: utf-8 -*-
# 2026-11-29 小欧 - 新建 WebPush 订阅端点。
#   GET    /push/vapid-public-key  取 VAPID 公钥(前端 PushManager.subscribe 需要)
#   POST   /push/subscribe         新增/覆盖订阅(endpoint 主键幂等)
#   DELETE /push/subscribe         退订(按 endpoint + device_id 精确删除)
#   全部经 main._mount() 挂载自动获得 Bearer 鉴权; device_id 从 X-Device-Id 头读取。
#   2026-12-21 小欧 - 审计整改: 设置读取支持 endpoint 精确回报 subscribed, 无 endpoint 时按
#     updated_at 取最新一行; 订阅入口对 enabled_types 白名单过滤(与设置入口同源)。 — 小欧-2026-12-21
# 2026-12-22 小欧 - 提示音开关 sound_enabled 随订阅/设置读写(缺省 1=响); PUT 未传时保留原值。
# 2026-12-22 小欧 - 设置读取返回具名结构(去 row 索引暴露上层), 避免 SQL 行结构泄漏到路由层; import 同源合并归一。
# 2026-12-22 小欧 - 会审整改: 订阅 upsert 省略字段保留旧值(不重置静音/类型); 读写统一类型白名单过滤。 — 小欧-2026-12-22
"""push — WebPush 订阅端点 — 小欧 2026-11-29"""
import json
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Header
from pydantic import BaseModel

from app.db import db
from app.services.push import DEFAULT_TYPES, vapid

router = APIRouter(prefix="/push", tags=["push"])


class SubscriptionKeys(BaseModel):
    p256dh: str
    auth: str


class SubscribeRequest(BaseModel):
    endpoint: str
    keys: SubscriptionKeys
    enabled_types: Optional[List[str]] = None
    sound_enabled: Optional[bool] = None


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
    raw_types = req.enabled_types if req.enabled_types is not None else list(DEFAULT_TYPES)
    types = json.dumps(_filter_types(raw_types))
    # 缺省 = 请求未提供: INSERT 用默认值, 冲突更新时保留旧行值 — 小欧-2026-12-22
    types_update = types if req.enabled_types is not None else None
    sound_insert = 1 if req.sound_enabled is None else int(req.sound_enabled)
    sound_update = None if req.sound_enabled is None else sound_insert

    def _upsert(conn):
        conn.execute(
            """
            INSERT INTO webpush_subscriptions
                (endpoint, p256dh, auth, device_id, enabled_types, sound_enabled, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(endpoint) DO UPDATE SET
                p256dh=excluded.p256dh,
                auth=excluded.auth,
                device_id=excluded.device_id,
                enabled_types=COALESCE(?, enabled_types),
                sound_enabled=COALESCE(?, sound_enabled),
                updated_at=excluded.updated_at
            """,
            (
                req.endpoint, req.keys.p256dh, req.keys.auth, x_device_id,
                types, sound_insert, now, now, types_update, sound_update,
            ),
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
    sound_enabled: Optional[bool] = None


def _filter_types(raw: List[str]) -> List[str]:
    """开关类型白名单过滤(读写同口): 未知值丢弃, 空列表保留表示全关。"""
    return [t for t in raw if t in DEFAULT_TYPES]


@router.get("/settings")
async def get_settings(
    endpoint: Optional[str] = None,
    x_device_id: str = Header(..., alias="X-Device-Id"),
):
    """读三级开关: 指定 endpoint 时精确判定该订阅是否仍在后端; 否则取该设备最近更新的一条。

    无订阅行时 subscribed=false 并返回默认全开: 前端据此改用本地缓存, 不用默认值覆盖用户偏好。
    """
    def _q(conn):
        if endpoint:
            row = conn.execute(
                "SELECT enabled_types, sound_enabled FROM webpush_subscriptions WHERE device_id=? AND endpoint=?",
                (x_device_id, endpoint),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT enabled_types, sound_enabled FROM webpush_subscriptions WHERE device_id=? "
                "ORDER BY updated_at DESC LIMIT 1",
                (x_device_id,),
            ).fetchone()
        if row is None:
            return None
        return {"enabled_types": row[0], "sound_enabled": row[1]}

    row = await db.atxn("chat", _q)
    try:
        raw = (
            json.loads(row["enabled_types"])
            if row and row["enabled_types"]
            else None
        )
    except Exception:
        raw = None
    types = _filter_types(raw) if isinstance(raw, list) else list(DEFAULT_TYPES)
    return {
        "success": True,
        "enabled_types": types,
        "sound_enabled": bool(row["sound_enabled"]) if row else True,
        "subscribed": row is not None,
    }


@router.put("/settings")
async def put_settings(
    req: SettingsRequest,
    x_device_id: str = Header(..., alias="X-Device-Id"),
):
    """写三级开关与提示音: 按 device_id 更新该设备全部 endpoint; 白名单过滤, 空列表=全关。

    sound_enabled 未传时用 COALESCE 保留原值; 返回更新后该设备最新一行的实际值。
    """
    types = _filter_types(req.enabled_types)
    sound = None if req.sound_enabled is None else int(req.sound_enabled)
    now = datetime.now().isoformat(timespec="seconds")

    def _u(conn):
        conn.execute(
            "UPDATE webpush_subscriptions SET enabled_types=?, "
            "sound_enabled=COALESCE(?, sound_enabled), updated_at=? WHERE device_id=?",
            (json.dumps(types), sound, now, x_device_id),
        )
        row = conn.execute(
            "SELECT sound_enabled FROM webpush_subscriptions WHERE device_id=? "
            "ORDER BY updated_at DESC LIMIT 1",
            (x_device_id,),
        ).fetchone()
        return bool(row[0]) if row else True

    actual_sound = await db.atxn("chat", _u)
    return {"success": True, "enabled_types": types, "sound_enabled": actual_sound}
