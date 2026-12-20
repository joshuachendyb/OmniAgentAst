# 全局生命周期事件 Journal：跨任务起停/状态/HITL 信封的持久流水（落库/回放/游标播种/清理）
# 与 chat/stream_event_journal.py（按 task_id+seq 的 AI 正文流）正交——本模块的游标是全局单调 id，
# 一条常驻 SSE 凭它对任意断线/重启做精确续传。表由 db_initializer 建，本模块只读写、零 DDL。
# 编辑历史: 2026-12-07 小欧 - 新建: 生命周期事件由"可丢信封"升为"持久可靠流"。
#   只收不可再生事件(task_started/ended/status_changed/hitl_pending/settled),
#   心跳等可再生遥测不入库(见 event_bus.PERSISTED_EVENT_TYPES) — 小欧-2026-12-07
# 2026-12-09 小欧 - append检查rowcount, INSERT OR IGNORE未插入时warning防静默丢事件; 仍单worker部署
# 2026-12-13 小欧 - 回放归一: read_after 对存量平铺旧帧按 EVENT_FACT_KEYS 单源分流(事实键留顶层/内容键并入 payload, 终态补 result/runtime 子槽并 rc→exit_code), 新帧幂等直通; 归一只在回放读口, 不回写存量行 — 小欧-2026-12-13
# 2026-12-13 小欧 - 事实键白名单与分页大小收口至 task_constant 单源(原: 导入 event_bus 取键集、本模块自定 PAGE_SIZE), 归一逻辑不变
# 2026-12-13 小欧 - 回放归一补存量旧帧字段改名(HITL kind→hitl_kind、started command→label): 改名单收口 task_constant.REPLAY_FIELD_RENAMES 表驱动, 新帧无旧键则幂等跳过 — 小欧-2026-12-13
# 2026-12-13 小欧 - 注明回放归一日落: 旧平铺帧仅存量兼容, 事件流水按 journal_retention_days(默认7天)清理, 2026-12-20 后旧行已清完须删除旧帧归一分支与 REPLAY_FIELD_RENAMES, 只留新帧白名单直通(保留期被调大则按配置重算删除日) — 小欧-2026-12-13
# 2026-12-14 小欧 - 回放归一: result/runtime/label 旧帧平铺值逐项包条目; 改名落到事实键的字段回顶层; 顶层 exit_code 收进 result 槽 — 小欧-2026-12-14
# 2026-12-16 小欧 - 回放 label 旧字符串包成 {text: 条目} 条目表与前端读口对齐(原少包一层致回放期标题丢失); _entry 复用 plain 单口并补类型 — 小欧-2026-12-16
# 2026-12-20 小欧 - 三堂会审整改: 旧ended帧回放补二级迁移(_migrate_legacy_secondary按SECONDARY_SCHEMA把旧runtime二级键分区搬入secondary, 幂等); 新帧直通与平铺旧帧两分支共用 — 小欧-2026-12-20
import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from app.db import db
from app.logger import logger
from app.services.task.task_constant import (
    JOURNAL_PAGE_SIZE as PAGE_SIZE,  # 2026-12-13 小欧 - 分页大小单源收口至 task_constant
)
from app.services.task.task_payload import plain
from app.utils.json_utils import (
    safe_json_dumps,  # 复用 SafeJSONEncoder: 裸 json.dumps 遇不可序列化值会整帧丢失
)
from app.utils.time_utils import get_local_iso_timestamp


async def append(event_id: int, session_id: Optional[str], event_type: str, payload: dict) -> None:
    """单事件落库。id 由 event_bus 统一分配并播种自 DB 最大值, 跨重启连续;
    INSERT OR IGNORE 防重复投递(同一 id 只认一行)。retry_locked=3 抗并发写锁 —
    与 chat_stream_events 同款口径(5 会话并发实测撞锁)。
    rowcount==0 表示未插入(重复id/撞号/约束忽略), 记warning防静默丢事件。"""
    payload_json = safe_json_dumps(payload, ensure_ascii=False)
    created_at = get_local_iso_timestamp()

    def _insert(conn):
        cur = conn.execute(
            "INSERT OR IGNORE INTO lifecycle_events"
            "(id, session_id, event_type, payload_json, created_at) VALUES (?,?,?,?,?)",
            (event_id, session_id, event_type, payload_json, created_at))
        return cur.rowcount

    affected = await db.atxn("chat", _insert, retry_locked=3)
    if affected == 0:
        logger.warning(
            f"[Lifecycle] 事件未落库(INSERT OR IGNORE忽略) id={event_id} "
            f"type={event_type} session={session_id} (重复id/撞号, 请查单worker约束)")


def _entry(value: Any) -> Dict[str, Any]:
    """旧帧平铺值→条目: 已是条目(带 value)原样, 否则 plain 包条目(不猜显示名, name 缺省不占位)。"""
    if isinstance(value, dict) and "value" in value:
        return value
    return plain(value)


def _migrate_legacy_secondary(slots: dict, kind: Any) -> None:
    """旧ended帧二级迁移(幂等, 只改传入的槽副本): runtime中的二级键按SECONDARY_SCHEMA
    分区搬入secondary{runtime,result}, 一级runtime只留status; 已含secondary或无schema的kind原样;
    两槽都无二级键时不造空槽。日落随REPLAY_FIELD_RENAMES一并删除(旧ended行按保留期清完后) — 小欧-2026-12-20。"""
    if "secondary" in slots or not isinstance(slots.get("runtime"), dict):
        return
    from app.services.task.task_constant import (  # 2026-12-13 小欧 - 收口至 task_constant 单源
        SECONDARY_RESULT_KEYS,
        SECONDARY_RUNTIME_KEYS,
        SECONDARY_SCHEMA,
    )
    if kind not in SECONDARY_SCHEMA:
        return
    runtime = slots["runtime"]
    sec_runtime = {k: v for k, v in runtime.items()
                   if k in SECONDARY_RUNTIME_KEYS.get(kind, frozenset())}
    sec_result = {k: v for k, v in runtime.items()
                  if k in SECONDARY_RESULT_KEYS.get(kind, frozenset())}
    if not sec_runtime and not sec_result:
        return
    moved = set(sec_runtime) | set(sec_result)
    slots["runtime"] = {k: v for k, v in runtime.items() if k not in moved}
    slots["secondary"] = {"runtime": sec_runtime or None, "result": sec_result}


def normalize_replayed_event(event_type: str, payload: dict) -> dict:
    """存量旧帧回放归一(幂等): 新格式(已含 payload 子槽)按事实键白名单过滤后直通;
    平铺旧帧按 EVENT_FACT_KEYS 分流——事实键留顶层, 其余内容键并入 payload;
    task_ended 补 result/runtime 子槽, 旧 rc 更名 exit_code 进 payload;
    旧ended帧runtime二级键经 _migrate_legacy_secondary 分区迁入secondary(新帧已含secondary跳过)。 — 小欧-2026-12-13
    日落: 旧帧归一分支仅兼容存量平铺帧, 待 8500 编译实例重建停产旧键且旧行按保留期清完后删除, 只留新帧直通。 — 小欧-2026-12-13; 2026-12-20 小欧核查条件未满足, 暂缓 — 小欧-2026-12-20"""
    if not isinstance(payload, dict):
        return {}
    from app.services.task.task_constant import (  # 2026-12-13 小欧 - 收口至 task_constant 单源
        EVENT_FACT_KEYS,
        REPLAY_FIELD_RENAMES,
    )

    fact_keys = EVENT_FACT_KEYS.get(event_type)
    if fact_keys is None:
        return dict(payload)
    if "payload" in payload and (payload["payload"] is None or isinstance(payload["payload"], dict)):
        data = {k: payload[k] for k in fact_keys if k in payload}
        if event_type == "task_ended" and isinstance(data.get("payload"), dict):
            slots = dict(data["payload"])  # 迁移只改副本, 不动调用方入参 — 小欧-2026-12-20
            _migrate_legacy_secondary(slots, data.get("kind"))
            data["payload"] = slots
        return data
    data = {k: payload[k] for k in fact_keys if k in payload}
    content = {k: v for k, v in payload.items() if k not in fact_keys}
    for old_key, new_key in REPLAY_FIELD_RENAMES.get(event_type, {}).items():
        if old_key in content:
            val = content.pop(old_key)
            if new_key is not None:
                content.setdefault(new_key, val)
    # 改名后可能落到事实键(如 finished_at→finished_at_iso): 回顶层, 不进 payload
    for key in [k for k in content if k in fact_keys]:
        data[key] = content.pop(key)
    if event_type == "task_ended":
        result = content.pop("result", None)
        if not isinstance(result, dict):
            result = {}
        # 旧帧 result/runtime 是平铺标量, 新契约一律条目表: 逐项包条目, 新帧条目原样(幂等)
        result = {k: _entry(v) for k, v in result.items()}
        # 旧帧顶层 exit_code 属 result 槽, 收进条目表, 不在 payload 顶层另立
        if "rc" in content:
            content.setdefault("exit_code", content.pop("rc"))
        if "exit_code" in content:
            result.setdefault("exit_code", _entry(content.pop("exit_code")))
        result.setdefault("summary", {"value": ""})
        runtime = content.pop("runtime", None)
        if runtime is not None and not isinstance(runtime, dict):
            runtime = None
        elif isinstance(runtime, dict):
            runtime = {k: _entry(v) for k, v in runtime.items()}
        data["payload"] = {"result": result, "runtime": runtime, **content}
        _migrate_legacy_secondary(data["payload"], data.get("kind"))  # 平铺旧帧同口径迁移 — 小欧-2026-12-20
    else:
        # 旧帧 label 是纯字符串, 新契约是条目表: 包成条目; 新帧条目表原样(幂等)
        label = content.get("label")
        if label is not None and not (isinstance(label, dict) and "value" in label):
            content["label"] = {"text": _entry(label)}
        data["payload"] = content if content else None
    return data


async def read_after(after_id: int, limit: int = PAGE_SIZE) -> List[Tuple[int, str, Optional[str], dict]]:
    """回放读取：id > after_id 升序、分页。返回 [(id, event_type, session_id, payload), ...]。
    列 id 是 DB 权威游标（全局单调、必存在），回放推进只用它;
    payload 是外部 JSON, 形状不可信——解析失败给空 dict, 由调用方按 type 决定是否转发。"""
    def _q(conn):
        return conn.execute(
            "SELECT id, event_type, session_id, payload_json FROM lifecycle_events "
            "WHERE id > ? ORDER BY id LIMIT ?", (after_id, limit)).fetchall()

    rows = await db.atxn("chat", _q)
    out: List[Tuple[int, str, Optional[str], dict]] = []
    for r in rows:
        try:
            payload = json.loads(r["payload_json"])
            if not isinstance(payload, dict):
                payload = {}
        except Exception:
            payload = {}
        out.append((int(r["id"]), str(r["event_type"]), r["session_id"],
                    normalize_replayed_event(str(r["event_type"]), payload)))
    return out


async def max_id() -> int:
    """当前最大游标, 供 event_bus 启动播种 _next_id, 保证 id 跨重启连续不倒退。"""
    def _q(conn):
        row = conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM lifecycle_events").fetchone()
        return int(row["m"]) if row else 0

    return await db.atxn("chat", _q)


async def retention_cleanup(retention_days: int) -> int:
    """按创建时间清理超保留期事件, 返回删除行数。失败由调用方兜底(不阻断主链路)。"""
    days = int(retention_days)
    if days <= 0:
        return 0

    def _q(conn):
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        cur = conn.execute("DELETE FROM lifecycle_events WHERE created_at < ?", (cutoff,))
        return cur.rowcount or 0

    return await db.atxn("chat", _q)
