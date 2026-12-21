# -*- coding: utf-8 -*-
# 修改历史:
# 2026-12-07 小欧 新建: 子智能体二级聚合与运行期采样。按序从持久化的 action 步抽工具名拼链;
#   从子智能体对象轻量采样轮数/调用链/当前步/产出物; 产出物路径抽取。只读, 不改任何状态。
# 2026-12-07 小欧 采样去重: 同一步号会先发预览(全部待执行call)再发 canonical(实际执行集),
#   改按步号聚合、以后者覆盖前者; 消除 tool_calls 双计与把被拦截工具算进链。
# 2026-12-08 小欧 口径订正: 调用链语义改为"尝试集"——按(步号,工具名)有序
#   去重合并 action(预览/canonical)与 rejected 三类事件; 被拦截/拒绝/超时工具经
#   rejected.tool_name 进链(全拦截轮不再漏计、部分拦截不再丢项); 运行期采样与终态建链同口径。
# 2026-12-13 小欧 - 采样上限三常量收口至 task_constant 单源, 本模块改导入复用(采样逻辑不变)
# 2026-12-14 小欧 - delegate 运行期采样改条目表(轮数/工具调用/工具链/当前动作/状态/产物), 逻辑字段名不变
# 2026-12-16 小欧 - artifacts 条目补显示名「产出物」(与同表其余条目同规, 前端零映射取 name)
# 2026-12-17 小欧 - status 采样取枚举 value(原 str(AgentStatus.X) 上报 "AgentStatus.X" 裸枚举名)
# 2026-12-18 小欧 - 订正 docstring 一句后果表述(采样返回 None 时调用方保留最近快照, 非「前端不画二级区」; 逻辑不变) — 小欧-2026-12-18
# 2026-12-20 小欧 - artifacts 退出运行期采样: 键归二级 result 子槽, 改由 finish/取消收敛一次性写入; 采样器只产 runtime 四键+status — 小欧-2026-12-20
# 2026-12-20 小欧 - LLM轮数归一级: 采样器产出不变(status/llm_call_count供一级runtime, current/tool_calls/tool_chain供二级runtime), 归属由Hub分区键集决定 — 小欧-2026-12-20
# 2026-12-21 小欧 - 三级轻量增量同链产出: 游标补latest(带步号的最近步投影, 与last同源同刻更新)与step_count(游标已处理步数i), 随扁平表上路经Hub分区归tertiary.runtime — 小欧-2026-12-21
# 2026-12-21 小欧 - 采集审查整改C1/C2: step_count改按落库谓词且(步号,类型)去重计数(与GET条数同口径, 消三口径跳变); latest_step只在落库步上刷新(不再指向未落库的SSE-only步) — 小欧-2026-12-21
"""子智能体二级聚合与运行期采样(只读, 不改任何状态)。

边界: 只从既有数据抽轻量聚合, 不落库、不取锁、不 await; 工具链数据源是持久化步骤,
未持久化时查空返回空链, 不造假。
"""
from typing import Any, Dict, List, Optional

from app.logger import logger
from app.monitoring.agent_telemetry import is_persisted_step_type
from app.services.task.task_payload import field, plain


def _as_step_dict(step: Any) -> Dict[str, Any]:
    """步骤兼容取 dict: 主链路是带 to_dict 的对象, 测试夹具可能是 dict。"""
    if isinstance(step, dict):
        return step
    to_dict = getattr(step, "to_dict", None)
    if callable(to_dict):
        try:
            d = to_dict()
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}
    return {}


def _iter_attempt_tools(step_dict: Dict[str, Any]) -> List[str]:
    """从单个步骤事件抽取"尝试过的工具名"(只读)。

    链语义=尝试集: action 步(预览或 canonical)取其 tools 的工具名;
    rejected 步取其 tool_name(被拦截/拒绝/超时/未注册)。同一步号内三者并集
    即该轮尝试全集, 由调用方按 (步号, 工具名) 有序去重——预览先到、canonical
    为执行子集、rejected 补被拦截项, 去重后单计且顺序为尝试顺序。
    """
    stype = str(step_dict.get("type") or "")
    if stype == "action":
        tools = step_dict.get("tools")
        names: List[str] = []
        if isinstance(tools, list):
            for t in tools:
                name = t.get("tool") if isinstance(t, dict) else None
                if isinstance(name, str) and name:
                    names.append(name)
        return names
    if stype == "rejected":
        name = step_dict.get("tool_name")
        if isinstance(name, str) and name:
            return [name]
    return []


def build_tool_chain(conn, sub_task_id: str) -> List[str]:
    """按序抽"尝试过的工具名"拼链, 只留最近若干个。

    数据源是持久化的步骤记录; 持久化未完成时查空返回空链(如实, 不造假)。
    链=尝试集: action(执行)与 rejected(拦截/拒绝/超时)同纳入, 按 (步号, 工具名)
    有序去重——同一步内预览不落库、canonical 为执行集、rejected 补被拦截项, 去重
    后单计且顺序为尝试顺序, 与运行期 sample_delegate_runtime 同口径。
    """
    try:
        from app.services.chat.storage import load_steps_by_task
        steps = load_steps_by_task(conn, sub_task_id)
    except Exception as exc:
        logger.warning(f"[subagent_step_reader] 工具链读取失败 {sub_task_id}: {exc!r}")
        return []
    chain: List[str] = []
    seen: set = set()
    for step in steps:
        step_dict = _as_step_dict(step)
        step_no = step_dict.get("step")
        for name in _iter_attempt_tools(step_dict):
            key = (step_no, name)
            if key in seen:
                continue
            seen.add(key)
            chain.append(name)
    return chain


def artifacts_paths(sub_agent) -> List[str]:
    """产出物路径列表(有产出才给): 子智能体遥测的产出物转路径串, 全量不截断。"""
    telemetry = getattr(sub_agent, "telemetry", None)
    arts = getattr(telemetry, "_artifacts", None) if telemetry is not None else None
    if not isinstance(arts, list):
        return []
    out: List[str] = []
    for a in arts:
        if isinstance(a, dict):
            p = str(a.get("path") or a.get("name") or "")
            if p:
                out.append(p)
        elif isinstance(a, str) and a:
            out.append(a)
    return out


def sample_delegate_runtime(sub_agent, cursor: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """运行期采样(二级明细+三级轻量增量同链产出): 同步、廉价、不改状态; 调用方持锁串行推进游标, 防并发错乱。

    由 adapter 经台账采样回调注册, 心跳循环与单条只读口共用;
    cursor 是增量游标({"i","seen","chain","last","latest"}), 只处理新增步骤, 不每拍全扫;
    latest 与 last 同源同刻更新仅多带步号; step_count 为落库口径去重计数(与 GET 条数同口径) — 小欧-2026-12-21;
    子智能体为 None(尚未建出/已回收)或异常时返回 None, 调用方(_runtime_state)保留最近成功快照、不造假。

    链=尝试集: action(预览或 canonical)与 rejected(拦截/拒绝/超时)同纳入, 按
    (步号, 工具名) 有序去重——同一步预览先到、canonical 后到为执行子集、rejected
    补被拦截项, 去重后单计且顺序为尝试顺序; 与终态 build_tool_chain 同口径。
    step_count 按落库谓词且(步号,类型)去重(与 GET 落库条数同口径), latest_step 只认落库步。
    """
    try:
        if sub_agent is None:
            return None
        cur = cursor if cursor is not None else {}
        cur.setdefault("i", 0)
        cur.setdefault("seen", set())
        cur.setdefault("chain", [])
        cur.setdefault("last", None)
        cur.setdefault("latest", None)
        # persisted_seen: 落库口径去重集(步号,类型) — 与 GET 落库条数同口径(预览/canonical 同键只计一次) — 小欧-2026-12-21
        cur.setdefault("persisted_seen", set())
        steps = getattr(sub_agent, "steps", None) or []
        i = int(cur.get("i", 0))
        seen = cur["seen"]
        chain = cur["chain"]
        persisted_seen = cur["persisted_seen"]
        while i < len(steps):
            step_dict = _as_step_dict(steps[i])
            i += 1
            stype = str(step_dict.get("type") or "")
            step_no = step_dict.get("step")
            for name in _iter_attempt_tools(step_dict):
                key = (step_no, name)
                if key in seen:
                    continue
                seen.add(key)
                chain.append(name)
            # 落库谓词单源(子链口径): 预览帧与 SSE-only 步不入计数/不入最新步, rejected 例外保留
            if (not step_dict.get("_live_only")
                    and is_persisted_step_type(stype, allow_rejected=True)):
                pkey = (step_no, stype)
                if pkey not in persisted_seen:
                    persisted_seen.add(pkey)
                tool = ""
                tools = step_dict.get("tools")
                if isinstance(tools, list) and tools and isinstance(tools[0], dict):
                    tool = str(tools[0].get("tool") or "")
                elif stype == "rejected":
                    tool = str(step_dict.get("tool_name") or "")
                summary = str(step_dict.get("summary") or step_dict.get("response") or "")
                cur["last"] = {"type": stype, "tool": tool,
                               "summary": summary}
                # 三级最新步与 last 同源同刻, 仅多带步号(步号缺失回落已处理下标) — 小欧-2026-12-21
                cur["latest"] = {"step": step_no if isinstance(step_no, int)
                                 and not isinstance(step_no, bool) else i - 1,
                                 "type": stype, "tool": tool, "summary": summary}
        cur["i"] = i
        # 2026-12-17 小欧 - 状态取枚举 value, 避免 str(AgentStatus.X) 变成 "AgentStatus.X" 裸枚举名上报前端
        raw_status = getattr(sub_agent, "status", "") or ""
        status = getattr(raw_status, "value", raw_status)
        payload: Dict[str, Any] = {
            "llm_call_count": field("LLM轮数", int(getattr(sub_agent, "llm_call_count", 0) or 0)),
            "tool_calls": field("工具调用", len(chain)),
            "tool_chain": field("工具链", chain),
            "current": field("当前动作", cur.get("last")),
            "status": plain(str(status)),
            # 三级轻量增量同链产出(Hub三分区归tertiary.runtime): 步数=落库口径去重计数, 最新步与current同源 — 小欧-2026-12-21
            "step_count": plain(len(persisted_seen)),
            "latest_step": plain(cur.get("latest")),
        }
        return payload
    except Exception as exc:
        logger.warning(f"[subagent_step_reader] 运行期采样失败: {exc!r}")
        return None
