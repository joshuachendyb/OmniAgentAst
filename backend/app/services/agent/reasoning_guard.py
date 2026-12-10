# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-09-05 小健 新建：空转防御单一 owner，收口 action/answer 两文件 7 处 _consecutive_reasoning_only 直写（不变量照搬 answer_handler 注释：仅 reasoning-only 累加、余者归零）
# 2026-10-09 小欧 北京老陈裁定：reasoning-only 检测到即注入 user 警告，替代原 assistant 推理回灌 — 见 notify_stagnation
# 2026-11-10 小欧 语义扩展: 被拒/空名action轮=无进展(handle_action侧改调note_reasoning_only计入连击, 真实执行才归零); STAGNATION_WARNING补出路, 防"必须行动"把想收场的模型推回假动作(实证beam-free被推回5次)
# 2026-12-09 小欧 无进展守卫统一: 新增note_no_progress/notify_no_progress, 空响应与工具后短答提前收尾纳入守卫(阈值200字符, 上限连续3轮同REASONING_ONLY口径)
# 2026-12-09 小欧 同日整改: _retry_count写权归还react_loop(本模块不再写重试域计数, 统计与行为门禁拆分见react_loop双限); 无进展连击改分kind(empty/short_final独立计数, 消除混合序列分流突变); 短答门槛改工具轮数>=2
# 2026-12-10 小欧 短答门槛配置化: 硬编码200→tuning.agent.premature_final_max_len(默认25, 可调5~200)——实测完整终答(commit/远端/工作区状态齐全)仅53~104字, 200误伤面过大反复拦截致死循环; 真浅答多为个位数确认句 — 小欧 2026-12-10
# 2026-12-09 小欧 提醒取数修正: _first_user_text 改取当前任务文本(agent._current_task_text, initialize 留存), 长会话扫历史首条会拼上最早任务致模型答错任务 — 实测提醒串味修正
# 2026-12-09 小欧 去重撤销: notify_no_progress 不再查历史存量, 空响应/短答每轮 append 新提醒(与 notify_stagnation 同口径)
# 2026-12-09 小欧 提醒清除机制: 新增 _purge_reminders, 两 notify append 前清旧条只留最新, note_progress 有连击残留时归零并清除残留提醒
# 2026-12-10 小欧 短答连击不随工具进展归零: note_progress 增 keep_short_final 入参(仅 handle_action 真实执行点传 True)——
#   续跑提醒本身要求模型调工具, 工具轮若洗掉短答计数, "短答→工具→短答"交替序列永远攒不满上限死循环(实测 SubQ 短答 53~104 字连轮不终);
#   终答/错误终态的默认归零与每任务初始化清零不变 — 小欧 2026-12-10
# 2026-12-10 小欧 短答提前收尾拦截取消（北京老陈令）：守卫层短答门槛已删（handle_answer 门槛块、premature_final_max_len 配置读取、本文件短答常量与 keep_short_final 入参一并摘除）；空响应守卫与推理闭环保留不变，设置页 tuning.agent.premature_final_max_len 配置项暂留为死设置待日后清理
"""reasoning_guard — reasoning-only 空转防御（计数单一写者）

作用对象是跨轮空转计数，与 message_builder 同属 LLM 交互层，平铺于 app/services/agent/。
本模块为两类无进展计数（reasoning-only 与 empty）的唯一写者；
重试域计数（_retry_count 统计总计 / _consecutive_retry_errors 连续门禁）归 react_loop 所有，本模块不读写。
base_agent.py 字段初始化保留（外部测试可能直读）。 — 小健 2026-09-05；2026-12-09 小欧 明确边界
"""
import logging

logger = logging.getLogger(__name__)

REASONING_ONLY_MAX_ROUNDS = 3  # 小健 2026-09-05：从 answer_handler.py:62 迁移，逐字（连续容忍 3 轮，第 4 轮终止）
NO_PROGRESS_MAX_ROUNDS = 3  # 小欧 2026-12-09：单 kind 无进展连击上限（与REASONING_ONLY同值同语义：连续容忍3轮，第4轮分流）
# 短答提前收尾拦截已取消 — 小欧 2026-12-10（北京老陈令：长度门槛误伤合法短答、治标不治本；根因走推理状态闭环而非收尾拦截。原门槛常量/配置读取函数/keep_short_final 入参一并摘除，仅空响应 kind 保留）

STAGNATION_WARNING = (
    "<system-reminder>\n"
    "上一次你只是重复推理而没有采取行动, 下一次响应必须采取行动或者回答\n"
    "若所需工具不存在或反复失败, 勿再重复尝试; 请改用系统已有工具, 或基于已知信息直接给出最终回答\n"
    "</system-reminder>"
)

NO_PROGRESS_WARNING = (
    "<system-reminder>\n"
    "上一次响应为空, 没有产出任何内容, 下一次响应必须继续执行任务并调用工具或给出完整答复\n"
    "若确实已全部完成，请直接给出完整最终答复; 若所需工具不存在或反复失败，请基于已知信息给出最终答复\n"
    "</system-reminder>"
)


def _purge_reminders(agent):
    """清除历史中已落的提醒消息（停滞/续跑警告）— 小欧 2026-12-09：append 前清旧条只留最新、进展归零时一并清除，防陈旧提醒长期残留误导"""
    _hist = getattr(agent.message_builder, "conversation_history", None)
    if not _hist:
        return
    agent.message_builder.conversation_history[:] = [
        _m for _m in _hist
        if not any(_w in str(_m.get("content") or "") for _w in (STAGNATION_WARNING, NO_PROGRESS_WARNING))
    ]


def note_progress(agent):
    """非 reasoning-only 进展：归零空转计数 — 小健 2026-09-05（收口 6 处归零直写）
    2026-12-09 小欧 扩归零范围仅限本模块自有计数（empty kind 同步归零）；重试域计数不归本模块写（归还 react_loop）
    2026-12-10 小欧 短答拦截已取消，keep_short_final 入参一并摘除（北京老陈令）"""
    if getattr(agent, "_consecutive_reasoning_only", 0) or getattr(agent, "_consecutive_empty", 0):
        _purge_reminders(agent)  # 小欧 2026-12-09 - 有连击残留才清历史提醒(零常态开销)
    agent._consecutive_reasoning_only = 0
    agent._consecutive_empty = 0


def note_reasoning_only(agent):
    """reasoning-only 一轮：累加；超限返回 True（调用方走终止分支） — 小健 2026-09-05：唯一 +=1 收口 guard 内，超限返回 True 走终止分支"""
    agent._consecutive_reasoning_only += 1
    return agent._consecutive_reasoning_only > REASONING_ONLY_MAX_ROUNDS


def note_no_progress(agent, kind: str) -> bool:
    """单 kind 无进展一轮（kind="empty"，分 kind 独立计数，kind 保留供后续扩展）：累加；超限返回 True（调用方走失败终态） — 小欧 2026-12-09"""
    _attr = f"_consecutive_{kind}"
    _current = getattr(agent, _attr, 0)
    if not isinstance(_current, int) or isinstance(_current, bool):
        _current = 0  # 防御：测试替身/旧实例属性缺失或类型漂移时从零计（生产恒 int）
    _value = _current + 1
    setattr(agent, _attr, _value)
    return _value > NO_PROGRESS_MAX_ROUNDS


def tool_rounds(agent) -> int:
    """读本任务真实工具执行轮数（loop 进展信号单点读，类型防御）— 小欧 2026-12-09（原跨模块直读字段属隐性耦合；短答拦截已取消后仅 loop 进展归零信号使用）"""
    _v = getattr(agent, "_task_tool_rounds", 0)
    return _v if isinstance(_v, int) and not isinstance(_v, bool) else 0


def note_tool_round(agent):
    """真实工具执行轮次 +1（唯一写者：handle_action 真实执行点调用）— 小欧 2026-12-09"""
    agent._task_tool_rounds = tool_rounds(agent) + 1


def _first_user_text(agent) -> str:
    """取当前任务文本（提醒拼接用） — 小欧 2026-12-09 抽取共用（notify_stagnation/notify_no_progress 同源）；
    优先 agent._current_task_text（initialize_run_state 每任务留存），长会话历史首条 user 是最早任务不可用；
    该属性缺失（测试替身/旧实例）回落扫历史首条兜底 — 实测提醒串味修正"""
    _cur = getattr(agent, "_current_task_text", "")
    if isinstance(_cur, str) and _cur:
        return _cur
    for _m in agent.message_builder.conversation_history:
        if _m.get("role") == "user":
            return _m.get("content") or ""
    return ""


def notify_stagnation(agent):
    """reasoning-only 检测到即注入 user 警告 — 小欧 2026-10-09（北京老陈裁定）

    替代原 assistant 推理回灌（handle_answer.py:182-188）。删回灌的两个理由：
      ① 模型看不到两条推理 —— 回灌消息带 _temp_ 标记，每轮发送后即被清除（message_builder.py:335-338），
         故模型永远只收到自己上一轮那一条，无法对比是否在重复；
      ② 单条推理可达 20K 字符，回灌既挤占上下文，又可能反向诱导模型继续思考。
    不挂 _temp_：警告保留至进展或下次提醒（append 前清旧条只留最新，进展归零时一并清除），空转期间反复提醒，直到模型采取行动。 — 小欧 2026-12-09 修订
    """
    _purge_reminders(agent)  # 小欧 2026-12-09 - append 前清旧提醒, 历史只留最新一条
    _task = _first_user_text(agent)  # 小欧 2026-12-09 抽取共用
    agent.message_builder.conversation_history.append({
        "role": "user",
        "content": f"{_task}\n{STAGNATION_WARNING}" if _task else STAGNATION_WARNING,
    })
    logger.warning(
        f"[reasoning_guard] 连续{agent._consecutive_reasoning_only}轮reasoning-only无进展, 已注入user警告"
    )


def notify_no_progress(agent, kind: str):
    """无进展轮注入续跑提醒（kind 分渠道，kind 保留供后续扩展） — 小欧 2026-12-09（复用notify_stagnation同通道append注入）
    2026-12-09 小欧 去重撤销：每轮都 append 新提醒（与 notify_stagnation 同口径，当下问题当下提醒，不查历史存量）"""
    _purge_reminders(agent)  # 小欧 2026-12-09 - append 前清旧提醒, 历史只留最新一条
    _task = _first_user_text(agent)
    agent.message_builder.conversation_history.append({
        "role": "user",
        "content": f"{_task}\n{NO_PROGRESS_WARNING}" if _task else NO_PROGRESS_WARNING,
    })
    logger.warning(
        f"[reasoning_guard] 无进展轮(kind={kind}, 连续={getattr(agent, f'_consecutive_{kind}', 0)})已注入续跑提醒"
    )
