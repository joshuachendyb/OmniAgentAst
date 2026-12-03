# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 反馈回写唯一入口 apply;
#   accepted=True importance+0.05 并累加 use_count; accepted=False importance-0.10,
#   连续被纠正两次以上置 candidate 待复核; 两种都写 memory_audit(action='feedback');
#   同任务 memory_injection_log.accepted 由同一入口回填, 禁止前端直接 UPDATE 表。
# 2026-11-30 小欧 - 新建: 观测落表 log_injection(每次注入写 memory_injection_log 一行,
#   字段与一期注入日志同名同义: injected_ids/chars_by_scope/retrieval_ms/omitted);
#   观测失败捕获降级, 不得影响注入主流程。
# 2026-11-30 小欧 - 整改: 纠正降级改按"最近连续 reject"计数, 中间被采纳即中断,
#   不再按历史累计误判; 与设计"连续被纠正两次以上"口径对齐。
# 2026-11-30 小欧 - apply 改为同步 conn 入口(与 store 同一事务边界), 去掉 async 包装层; 清理无用 logger。
# 2026-11-30 小欧 - 观测回填改为所有包含该条目的注入日志(而非仅最新一条), 让每次注入都有采纳结论。
# 2026-11-30 小欧 - 注入日志增 sources(JSON 块级来源), 落表与 InjectionResult.sources 同源。
# 2026-11-30 小欧 - 复核修复: 连续纠正触发 active→candidate 时补 downgrade 审计, 状态实变不留审计旁路。
# 2026-12-01 opencode - 观测落表增 source_task_ids 列, 与 injected_ids(记忆条目id)分属两个
#   id 空间; 回填 accepted 只匹配 injected_ids, 纯程序/情景(任务id)注入不再恒不命中。
# 2026-12-01 小欧 - 单一真源: 采纳结论唯一写入 memory_audit(action='feedback'),
#   移除对 memory_injection_log.accepted 的第二套回填(eval 已改读 audit)。
# 2026-12-01 opencode - 移除 memory_injection_log.accepted 死列(建表已删+启动 _drop_column 清理), 消除兼容残留。
# 2026-12-01 opencode - 10大规范整改: 反馈与降级审计改走 store.audit_log 单写口
#   (原 feedback/downgrade 内联 INSERT 收敛), 消除 memory_audit 重复写链。
# 2026-12-03 小欧 - 术语正名: accepted=False 由"纠正"改称"有误"(质量反馈/降权), 与"编辑内容"区分;
#   行为不变(importance-0.10、连续两次有误回退候选复核), 仅注释/文案口径对齐。
# 2026-12-03 opencode - 三堂会审落实: 降权反馈口径统一为"有误"(文档串与注释), 行为不变。
# 2026-12-03 opencode - 三堂会审核实整改: 模块/函数 docstring 与降权注释术语统一为"加分/减分", 对齐前端及
#   [70] 文档; accepted 语义与升降权行为不变, 编辑历史旧条目按规矩不删。
"""记忆二期观测：注入日志落表与加分/减分反馈回写。"""
import json
from typing import List, Optional

from app.services.memory import store
from app.services.memory.models import InjectionResult
from app.utils.time_utils import get_local_iso_timestamp as _now_iso

# 反馈降权阈值：连续减分达到此次数即置 candidate 待复核。
_REJECT_DOWNGRADE_THRESHOLD = 2


def log_injection(conn, *, task_id: str, result: InjectionResult) -> None:
    """每次注入落一行 memory_injection_log；字段与一期注入日志同名同义（不产生两套口径）。

    观测失败不得影响注入主流程——本函数被调用方包在独立 try/except 中。
    """
    conn.execute(
        "INSERT INTO memory_injection_log (task_id, injected_ids, source_task_ids,"
        " chars_by_scope, retrieval_ms, omitted_ids, sources, created_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (task_id or "", json.dumps(result.injected_ids, ensure_ascii=False),
         json.dumps(result.source_task_ids, ensure_ascii=False),
         json.dumps(result.chars_by_scope, ensure_ascii=False), result.retrieval_ms,
         json.dumps(result.omitted, ensure_ascii=False),
         json.dumps(result.sources, ensure_ascii=False), _now_iso()),
    )


def apply(conn, *, mem_handles: List[str], accepted: bool, actor: str = "user",
          task_id: Optional[str] = None) -> int:
    """加分/减分反馈回写唯一入口：importance 升降、连续减分降级并写审计。

    返回受影响条目数；条目不存在不计入。调用方负责事务边界。
    """
    if not mem_handles:
        return 0
    now = _now_iso()
    changed = 0
    for mem_handle in mem_handles or []:
        row = conn.execute("SELECT * FROM memory_items WHERE mem_handle=?", (mem_handle,)).fetchone()
        if not row:
            continue
        delta = 0.05 if accepted else -0.10
        importance = min(1.0, max(0.0, row["importance"] + delta))
        if accepted:
            conn.execute(
                "UPDATE memory_items SET importance=?, use_count=use_count+1, last_used_at=?"
                " WHERE mem_handle=?", (importance, now, mem_handle))
        else:
            conn.execute("UPDATE memory_items SET importance=? WHERE mem_handle=?", (importance, mem_handle))
        store.audit_log(
            conn, mem_handle, "feedback", actor=actor or "user",
            before=dict(row),
            after={"importance": importance, "accepted": accepted},
            task_id=task_id)
        changed += 1
    if not accepted:
        # 连续减分达到阈值才置 candidate 待复核：只数最近连续 reject，
        # 中间一旦被采纳即中断连续，避免按历史累计误降权。
        for mem_handle in mem_handles or []:
            recent = conn.execute(
                "SELECT json_extract(after_json, '$.accepted') AS acc FROM memory_audit"
                " WHERE action='feedback' AND mem_handle=? ORDER BY id DESC LIMIT ?",
                (mem_handle, _REJECT_DOWNGRADE_THRESHOLD)).fetchall()
            if len(recent) >= _REJECT_DOWNGRADE_THRESHOLD and all(
                    r["acc"] == 0 for r in recent):
                row = conn.execute(
                    "SELECT * FROM memory_items WHERE mem_handle=? AND status='active'",
                    (mem_handle,)).fetchone()
                if not row:
                    continue
                conn.execute(
                    "UPDATE memory_items SET status='candidate' WHERE mem_handle=?", (mem_handle,))
                # 状态实变必须留独立审计，与 store 层状态转换写口同口径，可回滚可解释。
                store.audit_log(
                    conn, mem_handle, "downgrade", before=dict(row),
                    after={"status": "candidate"}, actor=actor, task_id=task_id)
    # 采纳结论唯一真源 = memory_audit(action='feedback') 逐条决策（上方已写），
    # 不再回填 memory_injection_log.accepted：避免整次结论与条目级结论双轨并存（eval 已改读 audit）。
    return changed
