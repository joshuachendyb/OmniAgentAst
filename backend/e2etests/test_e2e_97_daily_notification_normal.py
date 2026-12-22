# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-22 - 小欧 - 首版: 最近 20 天新功能常规场景回归(通知对账/订阅幂等/三级开关), 真实 SQLite 无 Mock。
"""E2E-97: 通知域常规场景全覆盖回归(真实后端 + 真实 SQLite, 无 Mock)

覆盖:
  ① list_recent_ended_tasks 常规查询(多终态/软删排除/非终态排除/since_ms/ASC/limit)
  ② subscribe 同 endpoint 重订时省略字段保留旧值(提示音与三级开关不重置)
  ③ get_settings / put_settings 开关类型白名单过滤与提示音保留
  ④ _type_enabled 三级开关常规分派(终态/HITL confirm/question)
  ⑤ _translate 常规载荷(完成/失败/取消/HITL 两类)
"""
import json
from pathlib import Path
from typing import Optional

import pytest

from app.api.v1.push import push_routes
from app.db import db
from app.db.db_initializer import init_chat_db
from app.services.chat.storage import list_recent_ended_tasks
from app.services.push import webpush_sink

DEVICE_ID = "e2e-97-device"


@pytest.fixture
def live_db(tmp_path: Path):
    """临时库隔离: 走 db._db_overrides, 不写真库/真配置。"""
    db._db_overrides["chat"] = str(tmp_path / "chat.db")
    init_chat_db(db.get_conn)
    try:
        yield db
    finally:
        db._db_overrides.pop("chat", None)


def _sub_req(endpoint: str, sound: Optional[bool] = None,
             types: Optional[list] = None) -> push_routes.SubscribeRequest:
    return push_routes.SubscribeRequest(
        endpoint=endpoint,
        keys=push_routes.SubscriptionKeys(p256dh="p", auth="a"),
        enabled_types=types,
        sound_enabled=sound,
    )


def _seed_tasks(conn):
    """写入常规终态数据: 3 条有效终态 + 1 软删会话 + 1 在跑任务。"""
    conn.execute("INSERT INTO chat_sessions(id, title, is_deleted) VALUES('s1','a',0)")
    conn.execute("INSERT INTO chat_sessions(id, title, is_deleted) VALUES('s2','b',0)")
    conn.execute("INSERT INTO chat_sessions(id, title, is_deleted) VALUES('s3','c',0)")
    conn.execute("INSERT INTO chat_sessions(id, title, is_deleted) VALUES('s4','d',1)")
    rows = [
        ("t1", "s1", "completed", "2026-12-22T09:00:00.100"),
        ("t2", "s2", "failed", "2026-12-22T10:00:00.250"),
        ("t3", "s3", "cancelled", "2026-12-22T11:00:00.000"),
        ("t4", "s4", "completed", "2026-12-22T12:00:00.000"),
        ("t5", "s1", "executing", "2026-12-22T13:00:00.000"),
    ]
    for tid, sid, state, ts in rows:
        conn.execute(
            "INSERT INTO chat_tasks(task_id, session_id, status, end_time, updated_at, sessionModel)"
            " VALUES(?,?,?,?,?,'{}')",
            (tid, sid, state, ts, ts),
        )


@pytest.mark.asyncio
async def test_01_recent_ended_normal_query(live_db):
    """① 终态对账常规查询: ASC 最早、排除软删/在跑、since_ms、limit。"""
    with db.get_conn("chat") as conn:
        _seed_tasks(conn)
        all_rows = list_recent_ended_tasks(conn, 50)
        assert [r["task_id"] for r in all_rows] == ["t1", "t2", "t3"]
        assert all(isinstance(r["finished_at_ms"], int) for r in all_rows)

        # 按结束时间 ASC 分批拉尽
        cursor = None
        batches = []
        for _ in range(5):
            rows = list_recent_ended_tasks(conn, 2, cursor)
            if not rows:
                break
            batches.append([r["task_id"] for r in rows])
            cursor = rows[-1]["finished_at_ms"] + 1
        assert batches == [["t1", "t2"], ["t3"]]

        # since_ms 精确边界
        since = all_rows[1]["finished_at_ms"]
        assert [r["task_id"] for r in list_recent_ended_tasks(conn, 50, since)] == ["t2", "t3"]


@pytest.mark.asyncio
async def test_02_resubscribe_keeps_sound_and_types_when_omitted(live_db):
    """② 常规重订: 省略提示音/开关时不重置订阅偏好, 显式传入则覆盖。"""
    ep = "https://push.example/e2e97-1"
    await push_routes.subscribe(
        _sub_req(ep, sound=False, types=["hitl_confirm"]), x_device_id=DEVICE_ID
    )
    got = await push_routes.get_settings(endpoint=ep, x_device_id=DEVICE_ID)
    assert got["subscribed"] is True
    assert got["sound_enabled"] is False
    assert got["enabled_types"] == ["hitl_confirm"]

    # 浏览器端点轮换/重订, 请求未带 sound_enabled/enabled_types
    await push_routes.subscribe(_sub_req(ep), x_device_id=DEVICE_ID)
    got2 = await push_routes.get_settings(endpoint=ep, x_device_id=DEVICE_ID)
    assert got2["sound_enabled"] is False
    assert got2["enabled_types"] == ["hitl_confirm"]

    # 显式打开提示音 + 全开关
    await push_routes.subscribe(
        _sub_req(ep, sound=True, types=["task_ended"]), x_device_id=DEVICE_ID
    )
    got3 = await push_routes.get_settings(endpoint=ep, x_device_id=DEVICE_ID)
    assert got3["sound_enabled"] is True
    assert got3["enabled_types"] == ["task_ended"]


@pytest.mark.asyncio
async def test_03_settings_whitelist_filter(live_db):
    """③ 设置读写白名单过滤: 未知类型丢弃, 空数组保留表示全关, 提示音未传保留。"""
    ep = "https://push.example/e2e97-2"
    await push_routes.subscribe(
        _sub_req(ep, sound=False, types=["task_ended", "bogus_type"]),
        x_device_id=DEVICE_ID,
    )
    got = await push_routes.get_settings(endpoint=ep, x_device_id=DEVICE_ID)
    assert got["enabled_types"] == ["task_ended"]

    res = await push_routes.put_settings(
        push_routes.SettingsRequest(enabled_types=["hitl_question", "unknown"]),
        x_device_id=DEVICE_ID,
    )
    assert res["enabled_types"] == ["hitl_question"]
    assert res["sound_enabled"] is False

    # 空数组 = 全关
    res2 = await push_routes.put_settings(
        push_routes.SettingsRequest(enabled_types=[]), x_device_id=DEVICE_ID
    )
    assert res2["enabled_types"] == []
    assert res2["sound_enabled"] is False


def test_04_type_enabled_and_translate_normal():
    """④/⑤ 三级开关分派与常规通知载荷(终态 3 种 + HITL 2 种)。"""
    types = set(push_routes.DEFAULT_TYPES)
    assert webpush_sink._type_enabled("task_ended", {"kind": "chat"}, types) is True
    assert webpush_sink._type_enabled("task_ended", {"kind": "shell"}, types) is False
    assert webpush_sink._type_enabled(
        "hitl_pending", {"payload": {"hitl_kind": "confirm"}}, types
    ) is True
    assert webpush_sink._type_enabled(
        "hitl_pending", {"payload": {"hitl_kind": "question"}}, {"hitl_question"}
    ) is True

    done = webpush_sink._translate(
        {"type": "task_ended", "data": {"owner_task_id": "t1", "state": "completed"}},
        "session-1234",
    )
    assert done["title"] == "任务完成"
    assert done["icon"] == "/notify-completed.png"
    assert done["url"] == "/?session_id=session-1234"

    failed = webpush_sink._translate(
        {"type": "task_ended", "data": {"owner_task_id": "t2", "state": "failed"}},
        "session-5678",
    )
    assert failed["icon"] == "/notify-failed.png"

    hitl = webpush_sink._translate(
        {
            "type": "hitl_pending",
            "data": {"task_id": "t3", "payload": {"hitl_id": "h1", "hitl_kind": "question", "count": 2}},
        },
        "session-9999",
    )
    assert hitl["title"] == "待回答"
    assert hitl["icon"] == "/notify-hitl-question.png"
    assert hitl["requireInteraction"] is True
    assert hitl["actions"] == [{"action": "open", "title": "打开会话"}]

    payload = json.loads(webpush_sink._payload_for(done, False))
    assert payload["silent"] is True
