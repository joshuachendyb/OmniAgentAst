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
"""reasoning_guard — reasoning-only 空转防御（计数单一写者）

作用对象是跨轮空转计数，与 message_builder 同属 LLM 交互层，平铺于 app/services/agent/。
本模块为两类无进展计数（reasoning-only 与 empty/short_final 分 kind）的唯一写者；
重试域计数（_retry_count 统计总计 / _consecutive_retry_errors 连续门禁）归 react_loop 所有，本模块不读写。
base_agent.py 字段初始化保留（外部测试可能直读）。 — 小健 2026-09-05；2026-12-09 小欧 明确边界
"""
import logging

from app.config import get_config

logger = logging.getLogger(__name__)

REASONING_ONLY_MAX_ROUNDS = 3  # 小健 2026-09-05：从 answer_handler.py:62 迁移，逐字（连续容忍 3 轮，第 4 轮终止）
NO_PROGRESS_MAX_ROUNDS = 3  # 小欧 2026-12-09：单 kind 无进展连击上限（与REASONING_ONLY同值同语义：连续容忍3轮，第4轮分流）
# 短答提前收尾防御说明 — 小欧 2026-12-10
#   场景: 已执行>=2轮工具后模型以纯文本短答收尾——可能是浅推理提前收尾(任务未完先报完成),
#         也可能是信息完整的短答(状态汇报类, 实测53~104字含提交号/远端/工作区状态)。
#   方法: 正文短于门槛(配置 tuning.agent.premature_final_max_len, 默认25)时拦截终态, 原文留痕+
#         注入续跑提醒, 短答连击计数(工具轮不洗零), 第4击放行终答(有内容优先于失败终态)。
#         同类业界做法: 拦截终答+提醒续跑+次数封顶(完成守卫/Final Answer Guard/system-reminder注入/max_turns)。
#   缺陷: 字符数只是粗代理——完整短答与浅答仅靠长度区分(门槛200实测误伤53~104字完整答复致循环);
#         拦截即多付一轮LLM调用(长会话单轮十余万token), 误拦成本高; 不理解答复是否回应任务。
#   后续改进(备用): ①优先用语义完成信号(待办终态/模型显式完成声明)做判据, 字数仅兜底;
#         ②按"无实体信息"(无数字/路径/提交号)识别浅答, 信息完整短答直接放行;
#         ③门槛与拦截次数先观察日志拦截率再调(配置已就绪), 不再硬编码拍脑袋值。
PREMATURE_FINAL_MAX_LEN = 25  # 默认门槛(字符): 实际门槛读 premature_final_max_len()(配置 tuning.agent.premature_final_max_len, 5~200) — 小欧 2026-12-10
PREMATURE_FINAL_MIN_TOOL_ROUNDS = 2  # 小欧 2026-12-09：短答防御需任务内真实工具轮次>=2（1轮工具的简单任务合法短确认直接豁免）

STAGNATION_WARNING = (
    "<system-reminder>\n"
    "上一次你只是重复推理而没有采取行动, 下一次响应必须采取行动或者回答\n"
    "若所需工具不存在或反复失败, 勿再重复尝试; 请改用系统已有工具, 或基于已知信息直接给出最终回答\n"
    "</system-reminder>"
)

NO_PROGRESS_WARNING = (
    "<system-reminder>\n"
    "上一次响应没有调用工具且内容过短, 任务尚未完成信号不足, 下一次响应必须继续执行任务并调用工具\n"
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


def note_progress(agent, *, keep_short_final: bool = False):
    """非 reasoning-only 进展：归零空转计数 — 小健 2026-09-05（收口 6 处归零直写）
    2026-12-09 小欧 扩归零范围仅限本模块自有计数（empty/short_final 分 kind 同步归零）；重试域计数不归本模块写（归还 react_loop）
    2026-12-10 小欧 keep_short_final=True(仅工具真实执行点)时保留 _consecutive_short_final: 短答连击只在真终答
    (默认归零)或任务初始化时清零, 工具轮夹在中间不重置——否则续跑提醒逼出的工具调用会把计数洗掉形成死循环 — 小欧 2026-12-10"""
    if getattr(agent, "_consecutive_reasoning_only", 0) or getattr(agent, "_consecutive_empty", 0) or getattr(agent, "_consecutive_short_final", 0):
        _purge_reminders(agent)  # 小欧 2026-12-09 - 有连击残留才清历史提醒(零常态开销)
    agent._consecutive_reasoning_only = 0
    agent._consecutive_empty = 0
    if not keep_short_final:
        agent._consecutive_short_final = 0


def note_reasoning_only(agent):
    """reasoning-only 一轮：累加；超限返回 True（调用方走终止分支） — 小健 2026-09-05：唯一 +=1 收口 guard 内，超限返回 True 走终止分支"""
    agent._consecutive_reasoning_only += 1
    return agent._consecutive_reasoning_only > REASONING_ONLY_MAX_ROUNDS


def note_no_progress(agent, kind: str) -> bool:
    """单 kind 无进展一轮（kind="empty"/"short_final"，分 kind 独立计数）：累加；超限返回 True
    （空响应走失败终态、短答放行，由调用方分流） — 小欧 2026-12-09"""
    _attr = f"_consecutive_{kind}"
    _current = getattr(agent, _attr, 0)
    if not isinstance(_current, int) or isinstance(_current, bool):
        _current = 0  # 防御：测试替身/旧实例属性缺失或类型漂移时从零计（生产恒 int）
    _value = _current + 1
    setattr(agent, _attr, _value)
    return _value > NO_PROGRESS_MAX_ROUNDS


def tool_rounds(agent) -> int:
    """读本任务真实工具执行轮数（短答门槛与 loop 进展信号共用单点读，类型防御）— 小欧 2026-12-09（原跨模块直读字段属隐性耦合）"""
    _v = getattr(agent, "_task_tool_rounds", 0)
    return _v if isinstance(_v, int) and not isinstance(_v, bool) else 0


def note_tool_round(agent):
    """真实工具执行轮次 +1（唯一写者：handle_action 真实执行点调用）— 小欧 2026-12-09"""
    agent._task_tool_rounds = tool_rounds(agent) + 1


def premature_final_max_len() -> int:
    """短答收尾门槛(字符): 读配置 tuning.agent.premature_final_max_len(5~200, 缺省25),
    非法值(缺失/非数字/越界/bool)回落默认 — 小欧 2026-12-10"""
    try:
        raw = get_config().get("tuning.agent.premature_final_max_len", PREMATURE_FINAL_MAX_LEN)
    except Exception:
        return PREMATURE_FINAL_MAX_LEN
    if isinstance(raw, bool):
        return PREMATURE_FINAL_MAX_LEN
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    elif isinstance(raw, str) and raw.strip().lstrip("-").isdigit():
        raw = int(raw)
    if not isinstance(raw, int) or not 5 <= raw <= 200:
        return PREMATURE_FINAL_MAX_LEN
    return raw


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
    """无进展轮（空响应/短答提前收尾）注入续跑提醒 — 小欧 2026-12-09（复用notify_stagnation同通道append注入）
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
