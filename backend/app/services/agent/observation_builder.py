# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-09-04 小健 第3阶段拆分: 从 action_handler 完整复制 build_observation + ObservationContext + _add_denial_feedback; [背景] build_observation 职责远超"构建观察", 实为观察反馈构建层(写LLM历史+record_operation+编排决策收集); [改法] 先复制后修改: 本文件保留原名完整复制(逻辑零改动), 仅迁移存放位置; [效果] action_handler 920→~596行纯编排调度层, 本文件与 observation_formatter 同层(LLM交互反馈层); [YAGNI] _add_denial_feedback(19行)与 build_observation 同层配套, 并入本文件(不单拆 feedback_writer.py)
# 2026-10-13 小欧 tool_result 增 raw_data(原始data)供前端raw展示: 原改动把 data_text 改名为 raw_data 属语义替换(data_text 是格式化可读文本且为 LLM tool message 与 history_loader 回放的唯一来源, raw_data 是原始dict), 改名致回放空白+LLM content 类型错+丢 warning; 改为纯增量: data_text 保留, 另加 raw_data — 小欧-2026-10-13
# 2026-10-17 小欧 - _add_denial_feedback 删死参 fc_context(函数体零使用, YAGNI)。
# 2026-10-29 小欧 - 通电 _summary stash(北京老陈令): build_observation 主循环把工具层 llm_data.summary
#   经 add_tool_result 第三参 stash 为 tool 消息独立字段 _summary, 供 compaction.use_tool_summary
#   语义替换原 content(此前生产端6处调用点均未传 summary=, 消费端 use_tool_summary 恒空转);
#   异常分支无 llm_data 置空串安全(空值不 stash); _add_denial_feedback 为拒答提示语无摘要维持不传;
#   发送前由 prepare_messages_for_llm 剥离, 不进 LLM wire; 跨任务历史重载经 _strip_history_msgs 不保留属预期。 — 小欧-2026-10-29
# 2026-10-30 小欧 - 三堂会审修复(北京老陈令): _summary stash 前补 isinstance(llm_data, dict) 守卫 ——
#   原式对非 dict 的非空 llm_data 抛 AttributeError, 且位于 try 之外会中断整轮观察构建;
#   _summary 仍只服务 get_last_tool_summary(死循环纠偏), 不再用于改写 tool content — 小欧-2026-10-30
# 2026-11-03 小欧 - 参数截断修复提示 WARNING→INFO(自愈修复非故障) — 小欧-2026-11-03
# 2026-11-10 小欧 - 拒绝观察前缀去重: 拒绝源reason自带"工具 X"(未注册/路径不合法/用户拒绝)时不再重复拼接 —
#   实证喂回"工具 websearch 工具 websearch 未注册", 重复病句加剧弱模型误判 — 小欧-2026-11-10
# 2026-11-10 小欧 - 禁用5件套反馈: 命中 UNAVAILABLE_OFFICIAL_TOOLS 时不说"未注册", 点明全组5个均禁用勿再尝试, 防弱模型逐个试错
# 2026-11-10 小欧 - 禁用名单配置化: 判定改经 is_disabled_tool + 全组提示按生效清单动态点数(读 config tuning.agent.disabled_tools, 缺键回落内置)
# 2026-11-11 小欧 - 禁用工具反馈措辞改版: "禁止使用"→"已禁用"; 点名全组+给替代方式(question→直接向用户提问/execute→bash/skill、subagent、patch→已有工具组合), 勿再尝试合并一句
# 2026-12-02 小沈 - 禁用工具提示自适应: 替代方式只对实际在禁用名单内的工具给出(原硬编码 question/subagent 已启用, 会误导模型); 未收录工具统一指向现有工具组合; 精简品牌重复与标点
# 2026-12-02 小沈 - 替代指引工具名订正: skill 替代由幻觉拼写 toolserach 改为真实注册名 searchtool(tool_search.py), 防 LLM 照错名调不存在的工具; 同步"其它"→"其他"口径
# 2026-12-10 小欧 - patch 替代指引改为真实注册名 MultiEdit(批量编辑), 替代原泛指 edit/write — 小欧-2026-12-10
# 2026-12-10 小欧 - 推理闭环透传: add_assistant_tool_call增传 fc_context.llm_reasoning_items 落历史 — 小欧-2026-12-10
# 2026-12-12 小欧 - 安全拦截合成占位status由单exec_code补全五字段(message纯"失败"/code=ERR_SAFETY_INTERCEPTED/detail点名被拦截工具/hint给替代出口), summary原文保留
# 2026-12-12 小欧 - 安全拦截合成占位改走build_synthetic_llm_data统一出口(体外合成llm_data收口), 并新增action(被拦截工具名)及duration_ms/metrics空键, 其余字段内容不变
# 2026-12-12 小欧 - 安全拦截message经msg_suffix追加短句(失败：已被安全拦截)
# 2026-12-14 小欧 - 订正旧名引用: 上方 2026-10-29 条中的 _strip_history_msgs 现名为 compaction.assembler.normalize_persisted_messages(已迁入单源), 仅补登订正不回改历史行。(原订正行误记 strip_history_msgs, 三审整改更正 — 小欧-2026-12-14)
from dataclasses import dataclass
from itertools import zip_longest
from typing import Any, Dict, List

from app.db.models.operation_models import OperationStatus
from app.logger import logger
from app.logger.prompt_logger import get_prompt_logger
from app.services.agent.observation_formatter import build_observation_text
from app.services.agent.steps import ObservationStep
from app.tools.tool_constants import ERR_SAFETY_INTERCEPTED  # 2026-12-12 小欧 - 安全拦截合成结果错误码
from app.tools.tool_response import build_synthetic_llm_data  # 2026-12-12 小欧 - 体外合成llm_data统一出口
from app.tools.tools_alias_mapper import (  # 2026-11-10 小欧: 禁用名单配置化, 反馈点明生效全组
    get_disabled_official_tools,
    is_disabled_tool,
)

# 禁用工具替代指引: 仅对生效名单内命中的工具取用, 名单随配置变化不失效 — 小沈-2026-12-02
_DISABLED_TOOL_ALTERNATIVES = {
    "execute": "改用 bash 工具执行命令",
    "skill": "改用 searchtool 加载注入所需工具，或用 subagent 完成",
    "patch": "改用 MultiEdit 工具完成批量编辑",
}


@dataclass
class ObservationContext:
    """构建observation所需的上下文 — 遵守ISP原则"""
    agent: Any
    all_calls: List[Dict]
    results: List[Any]
    step: int
    tool_name: str
    tool_params: Dict
    is_parallel: bool
    pending_calls: List
    fc_context: Dict = None


def _add_denial_feedback(agent, denied_items):
    """HITL拒绝/拦截→把反馈写入LLM历史, 让LLM换方案(符合人类认知: 拒绝≠失败) — 小欧 2026-07-13

    2026-08-11 小欧 fix D2: 精确到call对象, 只对被拒call写observation:
      原实现遍历all_calls按tool_name匹配→同批同名工具(实际会执行)被误标"被拦截",
      且自行add_assistant_tool_call→与build_observation的assistant双重写, LLM历史矛盾;
      现assistant统一由build_observation写(L649), 本函数在execute_tools后只补被拒call的tool result。
    """
    for _cn, _reason, _call in (denied_items or []):
        _tid = _call.get("_tool_call_id", "")
        # 2026-11-10 小欧 前缀去重: reason已含"工具 X"则不再拼前缀(单出口治未注册/路径不合法/用户拒绝三源)
        _tag = f"工具 {_cn}"
        if is_disabled_tool(_cn):
            # 禁用名单命中(可配置): 点明生效名单并给替代; 替代指引只取名单内工具, 不误导已启用工具 — 小沈-2026-12-02
            _disabled = get_disabled_official_tools()
            _alts = "；".join(
                f"{_n}→{_DISABLED_TOOL_ALTERNATIVES[_n]}"
                for _n in _disabled
                if _n in _DISABLED_TOOL_ALTERNATIVES
            )
            _tail = f"；可用替代：{_alts}" if _alts else ""
            _obs = (
                f"[Observation] 工具 {_cn} 在本系统已禁用，请勿再调用。"
                f"当前禁用工具：{'、'.join(_disabled)}。"
                f"请改用其他已注册工具完成用户任务{_tail}。"
            )
        else:
            _obs = f"[Observation] {_reason if _tag in _reason else _tag + ' ' + _reason}. 请改用其他工具或方式完成用户任务。"
        try:
            agent.message_builder.add_tool_result(_tid, _obs)
        except Exception as e:
            logger.debug(f"add_tool_result(_tid={_tid})失败, 尝试空ID: {e}")
            try:
                agent.message_builder.add_tool_result("", _obs)
            except Exception as e2:
                logger.debug(f"add_tool_result(空ID)也失败: {e2}")


async def build_observation(ctx: ObservationContext) -> "tuple[List, Dict]":
    """构建 observation - tool_result 数组方案 — 2026-08-18 小欧

    职责不变: 1条assistant(tool_calls)+逐工具add_tool_result喂LLM; record_operation双表同号
    变更: 删 ActionStep 发射/删 _merge_other_data/删顶层 llm_data/tool_result/other_data/parallel_results
          ObservationStep 仅 tool_result 数组; 编排层从各 tool_result[i].other_data 收集(return_direct/attachment/warning)
    返回: (events, orchestration)  orchestration={"return_direct","attachments","warning","return_direct_message"}
    """
    events: List = []
    tool_result: List[Dict[str, Any]] = []
    orchestration = {"return_direct": False, "attachments": [], "warning": "", "return_direct_message": ""}

    # assistant+tool 配对 — 建1条assistant带所有tool_calls
    _fc = ctx.fc_context or {}
    _shared_tc = _fc.get("tool_calls", [])
    if _shared_tc:
        ctx.agent.message_builder.add_assistant_tool_call(
            _shared_tc, content=_fc.get("llm_content", "") or None,
            reasoning=_fc.get("llm_reasoning", "") or None,
            reasoning_items=_fc.get("llm_reasoning_items"),  # 2026-12-10 小欧 推理闭环 sidecar 透传落历史
        )

    for call, result in zip_longest(ctx.all_calls, ctx.results):
        if call is None:
            continue
        # 2026-09-03 小欧 修复: 全工具被安全拦截时 results 可能缺失该 call 的结果(zip_longest 补 None),
        #   用合成"无结果"占位, 使 ObservationStep 必然发出、前端 results 保长度, 齿轮/动画不再永驻
        # 2026-09-03 小欧 D2-01: synthetic补summary使折叠区可见“已安全拦截：tool”
        if result is None:
            _syn_tool = call.get("tool_name", "?") if isinstance(call, dict) else "?"
            result = {"llm_data": build_synthetic_llm_data("error", summary=f"已安全拦截：{_syn_tool}", tool=_syn_tool, code=ERR_SAFETY_INTERCEPTED, msg_suffix="已被安全拦截", detail=f"工具 {_syn_tool} 已被安全拦截，未执行", hint="请改用其他方式完成任务，或调整参数后重试"), "other_data": {"synthetic": True}}
        if isinstance(result, Exception):
            obs_text = f"Observation: 工具{call.get('tool_name', '?')}执行异常: {result}"
            _is_failed = True
        else:
            obs_text = build_observation_text(result, call.get("tool_name", ""), call.get("tool_params", {}))
            _llm_data = result.get("llm_data") if isinstance(result.get("llm_data"), dict) else {}
            # 2026-08-18 小健 三堂会审 修复: status 可能为 str(工具实现不规范), 防御防 AttributeError
            _status = _llm_data.get("status") if isinstance(_llm_data.get("status"), dict) else {}
            _ec = _status.get("exec_code", "")
            _is_failed = _ec == "error"

        get_prompt_logger().log_observation(
            step_name=f"步骤{ctx.step}: 工具执行结果",
            observation_content=obs_text, tool_name=call.get("tool_name", ""),
            tool_params=call.get("tool_params", {}), round_number=ctx.step, raw_data=result,
        )
        _tool = call.get("tool_name", "?")
        ctx.agent.record_operation(
            _tool,
            status=OperationStatus.FAILED.value if _is_failed else OperationStatus.SUCCESS.value,
            error=str(result) if _is_failed else None,
        )
        repair_warning = call.get("_repair_warning", "")
        if repair_warning:
            obs_text = f"Observation: {repair_warning}\n{obs_text}"
            logger.info(f"[action_handler] step={ctx.step}, {_tool} 参数截断修复: {repair_warning}")  # 2026-11-03 小欧: 自愈修复, 降 INFO
        # 2026-10-29 小欧 - 通电 _summary stash: 工具摘要独立字段随 tool 消息 tuck(北京老陈令);
        #   异常分支( result=Exception )无 llm_data → 空串 → add_tool_result 不 stash(空值安全) — 小欧-2026-10-29
        # 2026-10-30 小欧 - 三堂会审修复: llm_data 加 isinstance 守卫(与上方 :92/:136 同口径) ——
        #   原式 (result.get("llm_data") or {}).get(...) 在 llm_data 为非 dict 非空值时抛 AttributeError,
        #   且本行在 try 之外会炸掉整个 build_observation(工具实现不规范时整轮观察全丢) — 小欧-2026-10-30
        _stash_summary = ""
        if isinstance(result, dict):
            _stash_llm = result.get("llm_data") if isinstance(result.get("llm_data"), dict) else {}
            _stash_summary = str(_stash_llm.get("summary", "") or "")
        try:
            tc_id = call.get("_tool_call_id", "")
            ctx.agent.message_builder.add_tool_result(tc_id, obs_text, summary=_stash_summary)
        except Exception as e:
            logger.warning(f"[action_handler] add_tool_result异常: {type(e).__name__}: {e!r}")
            try:
                ctx.agent.message_builder.add_tool_result("", obs_text, summary=_stash_summary)
            except Exception as e2:
                logger.warning(f"[action_handler] add_tool_result最终异常: {type(e2).__name__}: {e2!r}")

        # ── 构建 tool_result[i]（每元素自包含, other_data 1:1 不合并）── 2026-08-18 小欧
        # 2026-08-18 小健 三堂会审 修复: 删除死变量 _data(只赋值未使用, 原始 data 由 data_text/dl 承载)
        # 2026-10-04 小欧 字段精简: 删 llm_data_text——前端零引用, 回放兜底实测 0/2306 触发,
        #   且本体是 llm_data 的 indent=2 冗余副本(体积反超本体 28%), 删零行为变化 — 小欧-2026-10-04
        # 2026-10-13 小欧: 新增 raw_data(原始data), 供前端 raw 展示。**不可用它替换 data_text** ——
        #   两者语义不同: data_text=obs_text 是格式化可读str(含 repair_warning), 为 LLM 与回放的唯一文本源;
        #   raw_data=result["data"] 是原始dict, 直接填 tool message 会触发 LLM content 类型错误。
        if isinstance(result, dict):
            _llm = result.get("llm_data") if isinstance(result.get("llm_data"), dict) else {}
            _other = result.get("other_data") if isinstance(result.get("other_data"), dict) else {}
            _raw = result.get("data")
        else:
            _llm, _other, _raw = {}, {}, None
        tool_result.append({
            "tool_name": _tool,
            "llm_data": _llm,
            "data_text": obs_text,
            "raw_data": _raw,
            "other_data": _other,
        })
        # ── 编排层收集（取代旧 _merge_other_data 盲目合并）── 2026-08-18 小欧
        if _other.get("return_direct"):
            orchestration["return_direct"] = True
            # 2026-08-18 小健 修复: status 可能非 dict, .get 前防御 (line 732 同各 status 取值点)
            _rd_status = _llm.get("status") if isinstance(_llm.get("status"), dict) else {}
            orchestration["return_direct_message"] = _rd_status.get("message", "") or obs_text
        if _other.get("attachment") is not None:
            orchestration["attachments"].append(_other["attachment"])
        if _other.get("warning"):
            _w = str(_other["warning"])
            orchestration["warning"] = (orchestration["warning"] + "\n\n" + _w).strip() if orchestration["warning"] else _w

    # 2026-09-03 小欧 修复: 无条件发 ObservationStep(即使 tool_result 为空/全拦截),
    #   前端 results 到达即卸载等待动画, 杜绝齿轮/动画永驻(改前空 tool_result 直接 return 不发事件)
    # 2026-09-03 小欧 D2-01补：all_calls空时不发空观察（无工具调用无需观察）
    # 4C(5.8.2): ObservationStep 不进缓冲由本层发布——事件统一在 react_step 分发消费(await _dispatch_handler 逐条
    #   publish)发出, 本层仍返 events 列表(4B 纯函数垫), DRY 单一发射面, 避免同步函数 await 事件循环(追朔后回退) — 小欧-2026-09-06
    if ctx.all_calls:
        events.append(ctx.agent._step_emitter.emit(ObservationStep(step=ctx.step, tool_result=tool_result)))
    return events, orchestration
