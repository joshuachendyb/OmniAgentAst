# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-09-05 小健 - 新建: 一拆三——stream_reader.py 历史加载下沉。整份搬入
#   _parse_tool_calls/_parse_observations/_load_previous_messages 三函数(逐字复制零改动),
#   与 storage.py 的 fetch_session_user_message_pairs 做邻居(复用优先)。仅改导入归属, 业务逻辑一字不改,
#   删 stream_reader.py 空壳时不留垫片(禁 backward)。
# 2026-10-01 小欧 - load_execution_steps 调用补传 task_id(p["pair_task_id"]), 与 message_service/execution_stream 同源。本函数是"喂 LLM 的历史", 安全性依赖 fetch 的 upper_id 严格上界(排除本任务自身已实时落库的步骤, 防自我回灌), 补 task_id 只收窄不放开, 不改变该边界语义
# 2026-10-03 - 小欧 - _load_previous_messages 删 context_link_mode 形参与二次白名单;
#   两种兜底退化(仅下界=自我回灌 / 仅上界=越链灌入)均不安全, 塌缩为双边界齐全才装历史。
# 2026-10-04 - 小欧 - 字段精简: 删 llm_data_text 兜底——前端零引用,
#   实测 2306 条 tool_result 的 data_text 空值数为 0(兜底从未触发), 删后回放零退化 — 小欧-2026-10-04
# 2026-10-07 - 小欧 - 修复: FC对按step(轮次)分桶还原。原实现把整个任务(可含49轮)的全部action step
#   的tool_calls平铺进一条assistant, 再把全部observation extend到其后, 产出
#   `assistant(62个tool_calls) → tool×62`——语义变成"模型在同一次响应里并发发了62个工具调用",
#   与运行时"每轮一条assistant + 该轮tool"的真实结构完全不同, 且tool消息占历史91%、assistant仅5条,
#   注入给LLM的历史严重失真。改法: 新增 _collect_turns 按step分桶, 每轮产assistant(该轮tool_calls)
#   + 该轮tool交错; 任务最终答复(ai_content)独立成一条不带tool_calls的assistant。
#   同时合并原_parse_tool_calls/_parse_observations为_collect_turns: 原来两者各自json.loads +
#   各自预扫描同一份steps(孤儿tool_call的_obs_ids与孤儿truncated_output的_action_ids互为逆条件),
#   拆两处遍历必然漂移, 合并后配对一致性由构造保证。原两函数无外部调用方, 不保留兼容垫片。
# 2026-10-14 小欧 - linked 增量摘要: _load_previous_messages 增 lower_message_id 可选下界(缺省 None=老行为, 增量传锚点 uid+1) — 小欧-2026-10-14
# 2026-12-08 小欧 - 修复: 同一 AI 轮的步骤只装一次。同一 task 的多条 user 消息(运行中追加/修正)会被
#   pairs JOIN 到同一个 ai_message_id, 逐条装入会让同一 tool_call id 重复, provider 报 HTTP 400
#   Duplicate function call; 去重键含 pair_task_id(同 ai_message_id 可挂多个 task),
#   user 消息与逐行最终答复全部保留, 只对步骤去重。
# 2026-12-14 小欧 - 公开化改名: _load_previous_messages→load_chain_messages_in_id_range (名副其实: 按消息编号区间加载链消息, 逻辑不变, 调用方同步改)
# 2026-12-15 小欧 - _collect_turns 损坏JSON补warning留痕, legacy多余observation合并入同step首条防孤儿被剪 (信息不丢, 现代形态不变)
# 2026-12-15 小欧 - 新增 load_anchor_delta(锚点增量/全量老路二选一共享加载, 自 agent_runner._build_history_context 逐字迁入): start 与 final 共用同一取数口径, 降级语义不变
# 2026-12-15 小欧 - load_anchor_delta 改直连DB签名(session/root/current/include_current/upper), start 经闭包注入调用, final 直调; 锚点查询与区间加载与 start 现状同源
# 2026-12-15 小欧 - load_anchor_delta 返回值改 dict 口径 {ok,anchor,messages}(原 tuple 形态与现行口径不一致, 两调用方同步改读键) — 小欧-2026-12-15
# 2026-12-15 小欧 - load_anchor_delta 参数缺失/无任务行定界失败补 logger.warning, 成功补 debug(锚点任务/上下界/条数), 供 start/final 两调用方定位静默跳过 — 小欧-2026-12-15
# 2026-12-15 小欧 - 注释清理: 删除编辑历史与注释中的文档号/章节号/问题编号/会审标记, 保留全部技术事实与历史条目, 最新一条置于板块最下 — 小欧-2026-12-15
# 2026-12-15 小欧 - 锚点与转载尾口径订正: 锚点为同链带摘要最近前序任务行, 下界为其后下一任务首条; 上界为转载时刻 DB 尾排他哨兵(start 尾在当前 pair 前, final 尾在末个已落库 step 后), 两路同一区间加载 — 小欧-2026-12-15
# 2026-12-20 - 小欧 - 归位: 自 agent_runner._build_history_context 逐字迁入 build_history_context
#   (锚点增量/全量老路二选一 + 降级守卫), 历史取数决策回归 chat 层; 仅调整归属与文档口径, 逻辑零变化
# 2026-12-20 - 小欧 - 整改: 迁入函数日志前缀 [Runner]→[build_history_context](与本文件既有
#   [_collect_turns]/[load_anchor_delta] 前缀惯例一致, 消除迁移后归属误导), 仅日志文案, 逻辑零变化
"""
history_loader — 会话历史加载(多轮上下文DB读取)

小健 2026-09-05 自 stream_reader.py 搬迁: 历史加载(DB IO)与 SSE 转发各归其位(SRP);
与 storage.py 同层邻居, 复用 fetch_session_user_message_pairs(chat_messages 只写铁律同一来源)。
2026-11-13 商量 - 后台通知不装 user 轮: msg_kind=system_notice 的后台通知属系统消息, 不装入 user 轮,
  只保留真实用户发言, 免得模型把通知当成自己上轮说过的话 — 商量-2026-11-13
"""
import json
from typing import Any, Dict, List, Optional

from app.db import db
from app.logger import log_and_print, logger
from app.services.chat.storage import (
    fetch_session_user_message_pairs,  # 北京老陈 2026-08-22: 替代 chat_messages 读取(只写铁律)
    get_chain_summary_anchor,  # 2026-12-15 小欧 - load_anchor_delta 查锚点与 start 同源 — 小欧-2026-12-15
    load_execution_steps,  # 从chat_message_steps组装 — 小欧 2026-07-14
)
from app.utils.json_utils import (
    safe_json_dumps,  # steps序列化为JSON串供多轮上下文 — 小欧 2026-07-14
)


def _collect_turns(msg_id: int, exec_steps_json: str) -> Dict[int, Dict[str, List]]:
    """按 step(轮次)分桶收集一个任务的 FC 对 — 小欧 2026-10-07 新建(替代 _parse_tool_calls+_parse_observations)

    返回 {step号: {"tool_calls": [...], "observations": [...]}}, 调用方按 sorted(turns) 逐轮展开。
    分四步: ①预扫 observation 建 _obs_ids(丢弃无配对的孤儿 tool_call, 防 OpenAI 400)
            ②预扫 action 建 _action_ids(丢弃无配对的孤儿 truncated_output observation)
            ③遍历 action 按 step 分桶收 tool_calls  ④遍历 observation 按 step 分桶收 tool 消息
    兼容: 新 action(tools数组) + 老 action_tool(单工具); 老 observation content 同 step 多条时合并入首条内容防孤儿, 首条用 _legacy_seq 序号保证 tool_call_id 唯一。
    """
    try:
        exec_steps = json.loads(exec_steps_json)
    except Exception as e:
        logger.warning(f"[_collect_turns] steps JSON 解析失败(msg_id={msg_id}), 该轮 FC 不入历史: {e!r}")
        return {}
    if not isinstance(exec_steps, list):
        logger.warning(f"[_collect_turns] exec_steps非list, 跳过: {type(exec_steps)}")
        return {}

    turns: Dict[int, Dict[str, List]] = {}

    def _bucket(step_no: int) -> Dict[str, List]:
        return turns.setdefault(
            step_no, {"tool_calls": [], "observations": [], "thought": "", "reasoning": ""}
        )

    # ⓪ 收集每轮思考(对齐运行时 add_assistant_tool_call(content=llm_content, reasoning=llm_reasoning))
    #   原实现完全不读 thought step, 还原出的 assistant 只有空 content, 模型看不到决策轨迹。
    #   DB thought step: thought/content = llm_content(正文短句), reasoning = llm_reasoning(推理链)
    #   实测(2026-10-07): thought 非空 8/48 共 200 字符, reasoning 非空 48/48 共 37754 字符。
    #   两字段分开存, 与运行时 message_builder 的 assistant 结构一致(content + reasoning)。
    for _st in exec_steps:
        if not isinstance(_st, dict) or _st.get("type") != "thought":
            continue
        _b = _bucket(_st.get("step", 0))
        if not _b["thought"]:
            _b["thought"] = str(_st.get("thought") or _st.get("content") or "").strip()
        if not _b["reasoning"]:
            _b["reasoning"] = str(_st.get("reasoning") or "").strip()

    # ① 预扫描 observation 的 FC id 集合 — 仅保留与其配对的 action tool_call(小沈 2026-08-29 修复)
    _obs_ids: set = set()
    for _st in exec_steps:
        if not isinstance(_st, dict) or _st.get("type") != "observation":
            continue
        _os = _st.get("step", 0)
        _tr = _st.get("tool_result")
        if isinstance(_tr, list):
            for _oi, _el in enumerate(_tr):
                if not isinstance(_el, dict):
                    continue
                if not (_el.get("data_text") or ""):
                    continue
                _obs_ids.add(f"call_{msg_id}_{_os}_{_oi}")
        else:
            _oc = _st.get("content", "")
            if _oc:
                _obs_ids.add(f"call_{msg_id}_{_os}_{0}")

    # ② 预扫描 action 的 FC id 集合 — 供孤儿 truncated_output observation 跳过(小健 2026-08-18 修复)
    _action_ids: set = set()
    for _st in exec_steps:
        if not isinstance(_st, dict) or _st.get("type") != "action":
            continue
        _tools = _st.get("tools") or []
        if isinstance(_tools, list):
            for _i in range(len(_tools)):
                _action_ids.add(f"call_{msg_id}_{_st.get('step', 0)}_{_i}")

    # ③ 遍历 action — 按 step 分桶收集 tool_calls
    _step_count: Dict[int, int] = {}   # 兼容老 action_tool: 同 step 多工具追加组内序号
    _orphan_skipped = 0
    for step in exec_steps:
        if not isinstance(step, dict):
            continue
        _type = step.get("type", "")
        if _type not in ("action", "action_tool"):   # 兼容老数据 action_tool
            continue
        _s = step.get("step", 0)
        if _type == "action":
            tools = step.get("tools") or []
            if not isinstance(tools, list):
                continue
            for _i, t in enumerate(tools):
                if not isinstance(t, dict):
                    continue
                _tcid = f"call_{msg_id}_{_s}_{_i}"
                if _tcid not in _obs_ids:   # 丢弃无配对 observation 的孤儿 tool_call
                    _orphan_skipped += 1
                    continue
                _params = t.get("params") or {}
                try:
                    arguments = json.dumps(_params, ensure_ascii=False)
                except (TypeError, ValueError):
                    arguments = "{}"
                _bucket(_s)["tool_calls"].append({
                    "id": _tcid,
                    "type": "function",
                    "function": {"name": t.get("tool", ""), "arguments": arguments},
                })
        else:  # 老 action_tool: 逐个 step 一工具, 同 step 用 _step_count 补序号, 与老 observation 对齐
            _c = _step_count.get(_s, 0)
            _step_count[_s] = _c + 1
            _tcid = f"call_{msg_id}_{_s}_{_c}"
            if _tcid not in _obs_ids:
                continue
            try:
                arguments = json.dumps(step.get("tool_params", {}), ensure_ascii=False)
            except (TypeError, ValueError):
                arguments = "{}"
                logger.warning(f"[_collect_turns] tool_params不可序列化, 降级为{{}}: {step.get('tool_name')}")
            _bucket(_s)["tool_calls"].append({
                "id": _tcid,
                "type": "function",
                "function": {"name": step.get("tool_name", ""), "arguments": arguments},
            })

    # ④ 遍历 observation — 按 step 分桶收集 tool 消息
    _legacy_seq: Dict[int, int] = {}  # 老格式 content 回退分支同 step 多 observation 时 tool_call_id 唯一
    _orphan_merged = 0  # legacy 同 step 多余 observation 合并计数(留痕用)
    for step in exec_steps:
        if not isinstance(step, dict) or step.get("type") != "observation":
            continue
        _s = step.get("step", 0)
        tool_result = step.get("tool_result")
        if isinstance(tool_result, list) and tool_result:
            for _i, el in enumerate(tool_result):
                if not isinstance(el, dict):
                    continue
                content = el.get("data_text") or ""
                if not content:
                    continue
                _cum = el.get("tool_name", "") == "truncated_output"
                _cid = f"call_{msg_id}_{_s}_{_i}"
                if _cum and _cid not in _action_ids:   # 孤儿截断观测跳过, 防 LLM 历史不合法
                    continue
                _bucket(_s)["observations"].append({
                    "role": "tool",
                    "content": content,
                    "tool_call_id": _cid,
                })
        else:
            content = step.get("content", "")
            if content:
                _seq = _legacy_seq.get(_s, 0)
                _legacy_seq[_s] = _seq + 1
                if _seq > 0 and _bucket(_s)["observations"]:
                    _first_obs = _bucket(_s)["observations"][0]
                    _first_obs["content"] = f"{_first_obs['content']}\n{content}"
                    _orphan_merged += 1
                else:
                    _bucket(_s)["observations"].append({
                        "role": "tool",
                        "content": content,
                        "tool_call_id": f"call_{msg_id}_{_s}_{_seq}",
                    })

    # 只保留有 action tool_calls 的轮次。
    #   运行时 conversation_history 只在 _append_observation(有 action) 时 append assistant,
    #   故"只有 thought 没有 action"的轮次(如 step=40)在运行时根本不入历史, 这里同样丢弃,
    #   否则会产出孤立的 assistant(tool_calls=[]) 破坏 FC 配对。
    for _k in [k for k, v in turns.items() if not v["tool_calls"]]:
        turns.pop(_k, None)
    if _orphan_skipped > 0:
        logger.debug(f"[_collect_turns] 跳过{_orphan_skipped}个无配对observation的孤儿tool_call(msg_id={msg_id})")
    if _orphan_merged > 0:
        logger.warning(f"[_collect_turns] legacy多余observation已合并入同step首条(msg_id={msg_id}, 合并{_orphan_merged}条)")
    return turns


def load_chain_messages_in_id_range(session_id: str, context_root_task_id: Optional[str] = None,
                             upper_message_id: Optional[int] = None,
                             lower_message_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """从DB加载会话历史消息 — 小健 2026-06-17 委托db层，消除SQLite越界
    小欧 2026-06-25: 抽取 FC 对解析消除嵌套try/except
    小欧 2026-07-14: 从chat_message_steps组装
    2026-10-07 小欧: FC 对还原改按 step(轮次)分桶(见 _collect_turns), 每轮 assistant+该轮 tool 交错,
      最终答复独立成条 — 替代原"全任务塌成一条 assistant"
    2026-08-16 - 小欧 - S1(10.1.4⑤): 按任务链范围过滤——
      2026-10-02 小欧 - 链模式形参废止，开关改由 context_root_task_id 承载——
        None(link 关): 直接返回[](从零,不带历史,防误灌,等价原 independent);
        非空(link 开): 沿"链根任务首条user消息id → 本任务用户消息id前"范围加载(BETWEEN 下界 AND 上界),链外消息不进LLM;
      upper_message_id=排他上界(start 传本任务 uid 不含本任务整轮; final 经 load_anchor_delta 定为下一链任务首条 uid 或本任务追加上界)
      2026-10-14 小欧: 增 lower_message_id 可选下界(缺省 None=老行为; 增量传锚点 uid+1, 下界语义 cum.id>=该值)。 — 小欧-2026-10-14
      现行口径订正: 增量下界为锚点之后下一任务首条 uid(get_chain_summary_anchor 的 delta_lower_message_id), 非锚点 uid+1; 上界为转载时刻 DB 尾排他哨兵, 区间内 pair 加载其已落库 steps 至尾 pair 最后一个 step。 — 小欧-2026-12-15"""
    # link 关闭(链根为空)即无链可沿: 不装任何历史 — 小欧 2026-10-02
    if not context_root_task_id:
        return []
    try:
        with db.get_conn("chat") as conn:
            # 链根首条user消息id = chat_tasks(chain_root).user_message_id 起
            # 有下界传值(增量)则用之, 否则沿链根起算(老行为)。— 小欧 2026-10-14
            if lower_message_id is not None:
                _lower_id = lower_message_id
            else:
                _r = conn.execute(
                    "SELECT user_message_id FROM chat_tasks WHERE task_id=?",
                    (context_root_task_id,),
                ).fetchone()
                _lower_id = _r["user_message_id"] if (_r and _r["user_message_id"]) else None
            # 2026-10-03 小欧: 链范围须双边界齐全才装历史, 否则 fail-closed。
            #   原两种兜底都不安全(仅下界=自我回灌; 仅上界=越链灌入), 故全部删除。
            if _lower_id is None or upper_message_id is None:
                logger.warning(
                    f"[SSE] linked 链范围边界缺失(lower={_lower_id}, upper={upper_message_id}), "
                    f"按不装历史处理(session={session_id}, root={context_root_task_id})"
                )
                return []
            # 2026-08-17 - 小健: 改 id<upper(不含本任务 user 消息), 语义对齐"本任务前"
            # 北京老陈 2026-08-22 铁律: chat_messages 只写严禁读; 改读 chat_user_message+chat_tasks
            pairs = fetch_session_user_message_pairs(conn, session_id, lower_id=_lower_id, upper_id=upper_message_id)
            messages = []
            # 2026-12-08 小欧 - 同一 AI 轮的步骤只装一次: 同一 task 的多条 user 消息(运行中追加/修正)
            #   会被 pairs JOIN 到同一个 ai_message_id, 逐条装入会让同一 tool_call id 重复, provider 报
            #   HTTP 400 Duplicate function call. 键含 pair_task_id(同 ai_message_id 可挂多个 task),
            #   user 消息与逐行最终答复全部保留, 只对步骤去重。
            _seen_step_keys: set = set()
            for p in pairs:
                # 2026-11-13 商量: msg_kind=system_notice(后台唤醒通知)非用户发言, 不装 user 轮;
                #   其触发的 AI 答复(含工具轮)保留, 语义真实(答复内容已吸收通知信息)。
                if p.get("msg_kind") != "system_notice":
                    messages.append({"role": "user", "content": p["user_content"] or ""})
                ai_id = p["ai_message_id"]
                if ai_id is None:
                    continue

                # 2026-10-01 小欧: 补传 task_id, 与 message_service/execution_stream 同源。
                #   本函数是"喂 LLM 的历史", 安全性依赖 fetch 的 upper_id < 严格上界(排除本任务自身
                #   已实时落库的步骤, 防自我回灌); 补 task_id 只收窄不放开, 不改变该边界语义。
                steps = load_execution_steps(conn, ai_id, p.get("pair_task_id"))
                steps_json = safe_json_dumps(steps) if steps else None
                # 2026-10-07 小欧: 按 step(轮次)分桶还原 FC 对, 每轮一条 assistant + 该轮 tool 交错。
                #   任务最终答复(ai_content)独立成一条**不带 tool_calls** 的 assistant, 还原真实语义。
                _step_key = (ai_id, p.get("pair_task_id"))
                if steps_json and _step_key not in _seen_step_keys:
                    _seen_step_keys.add(_step_key)
                    turns = _collect_turns(ai_id, steps_json)
                    for _step_no in sorted(turns):
                        _turn = turns[_step_no]
                        _a: Dict[str, Any] = {
                            "role": "assistant",
                            "content": _turn["thought"],
                            "tool_calls": _turn["tool_calls"],
                        }
                        # 2026-10-07 小欧: reasoning 还原为独立字段, 不并入 content。
                        #   运行时 add_assistant_tool_call(content=llm_content, reasoning=llm_reasoning) 是
                        #   两个独立字段, prepare_messages_for_llm 再把 reasoning 转 reasoning_content 发给
                        #   API; 并入 content 会让模型只见混合文本、丢失推理区, 结构也与运行时不一致。
                        if _turn["reasoning"]:
                            _a["reasoning"] = _turn["reasoning"]
                        messages.append(_a)
                        messages.extend(_turn["observations"])
                # 最终答复独立成条(无 tool_calls), 还原"末轮 answer"的真实形态
                _final = p["ai_content"] or ""
                if _final:
                    messages.append({"role": "assistant", "content": _final})
        return messages
    except Exception as e:
        # 【修复】DB异常加日志而非静默吞掉 — chendyg 2026-06-26
        logger.warning(f"[SSE] 加载会话历史失败(session={session_id}): {e}")
        return []


def load_anchor_delta(session_id: str, context_root_task_id: str, current_task_id: str,
                      *, include_current: bool = False,
                      upper_message_id: Optional[int] = None) -> Dict[str, Any]:
    """锚点增量同源加载(与 start 现状逐字同源): 锚点查询定下界 + 按界加载返回 raw 消息 — 小欧 2026-12-15

    start(include_current=False, upper 传闭包 _user_msg_id) 与
     final(True, upper=None 查行定界) 共用同一实现与同一哨兵语义: 上界恒为转载时刻 DB 尾之后
     第一条 cum.id, 区间内 pair 加载其已落库 steps, 尾 pair 的最后一个已落库 step 即段尾。
     start 哨兵为当前 uid(尾在当前 pair 之前); final 哨兵为下一链任务首条 uid(已启动)或
     本任务已绑定追加行最大 id+1(未启动), 故 final 尾在当前任务最后一个已落库 step 之后。
    返回 {"ok": bool, "anchor": Optional[dict], "messages": raw 列表}:
      ok=False 表示参数缺失或上界无法定界(查不到当前任务行), 调用方按各自兜底处理(start 走现行全量老路, final 整条跳过);
      anchor=None 且 ok=True 表示无锚(messages 为根起全量段), 由调用方分流, 不与失败混同。
    归一不在本函数: 调用方走 normalize_persisted_messages/remove_leading_summary_source_labels(与 start 同一函数、同一参数)。
    upper_message_id 显式传入时以其为准且 include_current 失效; 缺省时查当前行 uid,
    start 上界 = uid(不含本任务整轮), final 上界见上(下一链任务首条 uid 或本任务追加最大 id+1)。
    下界均取 anchor[delta_lower_message_id](锚点之后下一任务首条 uid), 无锚点为 None(根起全量)。
    """
    if not session_id or not context_root_task_id or not current_task_id:
        logger.warning(f"[load_anchor_delta] 参数缺失返未 ok: session={session_id!r} root={context_root_task_id!r} current={current_task_id!r}")
        return {"ok": False, "anchor": None, "messages": []}
    with db.get_conn("chat") as conn:
        _anchor = get_chain_summary_anchor(conn, context_root_task_id=context_root_task_id,
                                           current_task_id=current_task_id)
        if upper_message_id is None:
            _row = conn.execute(
                "SELECT user_message_id FROM chat_tasks WHERE task_id=?", (current_task_id,)).fetchone()
            if not _row or _row[0] is None:
                logger.warning(f"[load_anchor_delta] 无当前任务行无法定界返未 ok: current={current_task_id} root={context_root_task_id}(final 整条跳过/start 老路兜底)")
                return {"ok": False, "anchor": None, "messages": []}  # 无当前任务行无法定界, 整条跳过不猜
            _uid = int(_row[0])
            if include_current:
                # 2026-12-15 小欧 - final 上界: 下一链任务已启动取其首条 uid 为界(不含下任务),
                #   未启动取本任务已绑定追加行最大 id+1(插话文本装入); 两者皆无回落 uid+1 — 小欧-2026-12-15
                _next = conn.execute(
                    "SELECT MIN(user_message_id) FROM chat_tasks "
                    "WHERE context_root_task_id = ? AND user_message_id IS NOT NULL AND user_message_id > ?",
                    (context_root_task_id, _uid),
                ).fetchone()
                if _next and _next[0] is not None:
                    _upper = int(_next[0])
                else:
                    _app = conn.execute(
                        "SELECT MAX(id) FROM chat_user_message WHERE session_id = ? AND task_id = ?",
                        (session_id, current_task_id),
                    ).fetchone()
                    _upper = (int(_app[0]) + 1) if (_app and _app[0] is not None) else _uid + 1
                    _upper = max(_upper, _uid + 1)
            else:
                _upper = _uid
        else:
            _upper = int(upper_message_id)
    _lower = _anchor["delta_lower_message_id"] if _anchor else None
    _raw = load_chain_messages_in_id_range(
        session_id, context_root_task_id=context_root_task_id,
        upper_message_id=_upper, lower_message_id=_lower)
    logger.debug(f"[load_anchor_delta] ok: current={current_task_id} anchor={(_anchor or {}).get('task_id')} "
                 f"lower={_lower} upper={_upper} include_current={include_current} 条数={len(_raw or [])}")
    return {"ok": True, "anchor": _anchor, "messages": _raw or []}


async def build_history_context(db_ops, session_id) -> dict:
    """构建传给 start 装配层的历史上下文(锚点增量 / 全量老路 二选一) — 小欧 2026-10-14

    适用场景: run_agent_in_background 装配 run_context 前唯一的历史取数入口(单一职责, SRP/SLAP:
      调用方只调本函数, 不再内联"查锚点+选范围+降级守卫"细节)。
    行为:
      - 命中同链摘要锚点 → 返回 {chain_summary_anchor, chain_delta_messages}(只含"锚点之后新增"那段,
        老历史不再拉, 也不再全量重压; 由 start_step 在 delta 超阈值时才调 LLM 增量压缩, 平时零调用);
      - 无锚点 → 返回 {previous_messages: 全量}(改造前老路, 行为一字不变);
      - 锚点查询/增量加载抛异常 → 告警后一律退回全量老路(零退化, 不让锚点机制反噬主链)。
    输入: db_ops(持久化回调命名空间, load_anchor_delta/load_previous)、session_id。
    输出: dict —— 供 run_context 使用的上下文片段(可能为空 dict)。
    关联逻辑: 本函数在 chat 层, 经 db_ops 契约取数, 不反向 import agent 层; 降级分支收敛于本函数一处(DRY)。
    2026-12-20 小欧: 自 agent_runner 逐字迁入, 仅归属与文档口径变化。
    """
    if not (session_id and db_ops and getattr(db_ops, "load_previous", None)):
        return {}
    # 2026-12-15 小欧 - 取数经 db_ops.load_anchor_delta 闭包(start 权威上界 uid): ok+锚点走增量, ok 无锚走全量; 未 ok/异常退回现行全量兜底(load_previous) — 小欧-2026-12-15
    try:
        _loader = getattr(db_ops, "load_anchor_delta", None)
        if _loader is not None:
            _res = _loader()
            _anchor, _msgs = _res.get("anchor"), _res.get("messages")
            if _res.get("ok") and _anchor:
                log_and_print(
                    f"[build_history_context] 增量摘要锚点命中(锚点task={_anchor.get('task_id')}, "
                    f"delta原始{len(_msgs or [])}条) — 只压新增段",
                    level="WARNING",
                )
                return {"chain_summary_anchor": _anchor, "chain_delta_messages": _msgs or []}
            if _res.get("ok"):
                return {"previous_messages": _msgs} if _msgs else {}
    except Exception as _e:
        logger.warning(f"[build_history_context] 摘要锚点/增量加载失败(降级为全量老路): {type(_e).__name__}: {_e!r}")
    _prev = db_ops.load_previous(session_id)
    return {"previous_messages": _prev} if _prev else {}
