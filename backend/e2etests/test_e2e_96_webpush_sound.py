# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-22 - 小欧 - 首版: WebPush 提示音开关与通知载荷的真实后端 + 真实 SQLite 集成验证。
"""全链路E2E集成测试 - E2E-96: WebPush 提示音开关与通知载荷

验证(真实后端函数 + 真实 SQLite, 无 Mock):
  ① subscribe 写入 sound_enabled, get_settings 按 endpoint 精确回报
  ② put_settings 未传 sound_enabled 时 COALESCE 保留原值, 显式传则更新
  ③ _read_subs 逐订阅读出 sound 偏好
  ④ _payload_for 按 sound 注入 silent(关=静音, 开=响)
  ⑤ _translate 按类型给分类图标, HITL 带常驻与操作按钮

铁律: 测试库走 db._db_overrides 覆盖口, 不写真库/真配置; 不改生产解析逻辑; 禁止 Mock 业务。
-- 小欧 2026-12-22
"""
import json
from pathlib import Path
from typing import Optional

import pytest

from app.api.v1.push import push_routes
from app.db import db
from app.db.db_initializer import init_chat_db
from app.services.push import webpush_sink

DEVICE_ID = "e2e-96-device"


@pytest.fixture
def push_db(tmp_path: Path):
    """临时库隔离: 覆盖 chat 库解析到 tmp_path, 退出即恢复, 生产解析逻辑零改动。"""
    db._db_overrides["chat"] = str(tmp_path / "chat.db")
    init_chat_db(db.get_conn)
    try:
        yield db
    finally:
        db._db_overrides.pop("chat", None)


def _sub_req(endpoint: str, sound: Optional[bool]) -> push_routes.SubscribeRequest:
    return push_routes.SubscribeRequest(
        endpoint=endpoint,
        keys=push_routes.SubscriptionKeys(p256dh="p256dh-test", auth="auth-test"),
        enabled_types=["task_ended", "hitl_confirm", "hitl_question"],
        sound_enabled=sound,
    )


@pytest.mark.asyncio
async def test_01_subscribe_get_settings_sound(push_db):
    """① 订阅写入提示音, 设置读取按 endpoint 精确回报。"""
    req = _sub_req("https://push.example/e2e96-quiet", False)
    await push_routes.subscribe(req, x_device_id=DEVICE_ID)

    got = await push_routes.get_settings(endpoint=req.endpoint, x_device_id=DEVICE_ID)
    assert got["subscribed"] is True
    assert got["sound_enabled"] is False
    assert got["enabled_types"] == ["task_ended", "hitl_confirm", "hitl_question"]

    # 缺省订阅 = 响(sound_enabled 未传 → 1)
    req2 = _sub_req("https://push.example/e2e96-loud", None)
    await push_routes.subscribe(req2, x_device_id=DEVICE_ID)
    got2 = await push_routes.get_settings(endpoint=req2.endpoint, x_device_id=DEVICE_ID)
    assert got2["sound_enabled"] is True


@pytest.mark.asyncio
async def test_02_put_settings_keeps_sound_when_omitted(push_db):
    """② PUT 未传提示音保留原值, 显式传则更新, 回读确认。"""
    req = _sub_req("https://push.example/e2e96-keep", False)
    await push_routes.subscribe(req, x_device_id=DEVICE_ID)

    res = await push_routes.put_settings(
        push_routes.SettingsRequest(enabled_types=["hitl_confirm"]),
        x_device_id=DEVICE_ID,
    )
    assert res["sound_enabled"] is False
    assert res["enabled_types"] == ["hitl_confirm"]

    got = await push_routes.get_settings(endpoint=req.endpoint, x_device_id=DEVICE_ID)
    assert got["sound_enabled"] is False

    res2 = await push_routes.put_settings(
        push_routes.SettingsRequest(enabled_types=["hitl_confirm"], sound_enabled=True),
        x_device_id=DEVICE_ID,
    )
    assert res2["sound_enabled"] is True
    got2 = await push_routes.get_settings(endpoint=req.endpoint, x_device_id=DEVICE_ID)
    assert got2["sound_enabled"] is True


@pytest.mark.asyncio
async def test_03_read_subs_and_payload_silent(push_db):
    """③ 逐订阅读出 sound; ④ 载荷按 sound 注入 silent。"""
    quiet = _sub_req("https://push.example/e2e96-q", False)
    loud = _sub_req("https://push.example/e2e96-l", True)
    await push_routes.subscribe(quiet, x_device_id=DEVICE_ID)
    await push_routes.subscribe(loud, x_device_id=DEVICE_ID)

    subs = await webpush_sink._read_subs()
    by_ep = {s["endpoint"]: s for s in subs}
    assert by_ep[quiet.endpoint]["sound"] is False
    assert by_ep[loud.endpoint]["sound"] is True

    item = {"title": "任务完成", "body": "会话 abc 已结束"}
    q = json.loads(webpush_sink._payload_for(item, by_ep[quiet.endpoint]["sound"]))
    loud_payload = json.loads(
        webpush_sink._payload_for(item, by_ep[loud.endpoint]["sound"])
    )
    assert q["silent"] is True
    assert loud_payload["silent"] is False
    assert q["title"] == item["title"]


def test_04_translate_notify_options():
    """⑤ 分类图标 + HITL 常驻与操作按钮(纯函数, 不依赖 DB)。"""
    hitl = webpush_sink._translate(
        {
            "type": "hitl_pending",
            "data": {
                "task_id": "task-1",
                "payload": {"hitl_id": "h-1", "hitl_kind": "question", "count": 2},
            },
        },
        "session-12345678",
    )
    assert hitl is not None
    assert hitl["icon"] == "/notify-hitl-question.png"
    assert hitl["requireInteraction"] is True
    assert hitl["actions"] == [{"action": "open", "title": "打开会话"}]

    confirm = webpush_sink._translate(
        {
            "type": "hitl_pending",
            "data": {
                "task_id": "task-2",
                "payload": {"hitl_id": "h-2", "hitl_kind": "confirm"},
            },
        },
        "session-abcdefgh",
    )
    assert confirm is not None
    assert confirm["icon"] == "/notify-hitl-confirm.png"

    terminal = webpush_sink._translate(
        {"type": "task_ended", "data": {"owner_task_id": "task-3", "state": "failed"}},
        "session-aaaabbbb",
    )
    assert terminal is not None
    assert terminal["icon"] == "/notify-failed.png"
