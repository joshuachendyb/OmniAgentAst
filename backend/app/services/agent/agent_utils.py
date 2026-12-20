# -*- coding: utf-8 -*-
# 编辑历史:
#   2026-10-30 小欧 token_estimate 新建: chars→token 估算收口为唯一实现——refs.budget._tokens_of 与
#     compaction.prune._released_tokens 原各写一份同款单行(DRY 违反), 本轮 5 处调用点改本函数 — 小欧-2026-10-30
#   2026-10-30 小欧 落位说明: 与唯一真源 CHARS_PER_TOKEN 同域(services.agent), 引用域本就依赖
#     compaction_constants, 沿同一方向复用; 未放 app/utils 以免 utils 反向依赖 services — 小欧-2026-10-30
#   2026-10-31 小欧 改名合并(北京老陈令): token_estimate.py → agent_utils.py, agent 层公用函数收口一处;
#     同批并入 start_step.start_compress_summary_threshold(超窗判定与锚点增量阈值唯一真源),
#     调用方(refs/budget、refs/notice、compaction/prune、start_step)导入路径同步改 — 小欧-2026-10-31
#   2026-10-31 小欧 新增 trim_conv_threshold(北京老陈令): loop 裁剪触发阈值 =
#     (窗口 - 输出缓冲 - tools预留) × 调节系数, 与 start_compress_summary_threshold 同款模式;
#     消费方 message_builder._trim_signal 的 abs_trigger 改调本函数 — 小欧-2026-10-31
#   2026-10-31 小欧 新增 trim_budget_base(北京老陈令): 裁剪预算基准 = 窗口 - 输出缓冲 - tools预留,
#     单点给出; trim_conv_threshold 改为以它为乘数底数, message_builder._trim_signal 内联算式删除,
#     refs.limits.budget_base 同步改调本函数(引用域与裁剪域预算口径合一) — 小欧-2026-10-31
#   2026-10-31 小欧 改名(北京老陈令): start_compress_summary_threshold → compress_summary_threshold,
#     去掉 start 前缀以表明它只管「窗口×限制系数」这一口径, 非 start 阶段专用; 调用方(start_step
#     两处、导入)同步改名, 零行为变化 — 小欧-2026-10-31
#   2026-10-31 小欧 新增 trim_queue_budget(北京老陈令): 队列预算 = 裁剪预算基准 × 调节系数²,
#     原 message_builder.trim_history 内联算式删除改调本函数; 至此 loop 裁剪三个口径
#     (基准/触发线/队列预算)全部单点 — 小欧-2026-10-31
#   2026-10-31 小欧 新增 conv_threshold(北京老陈令): start 压缩前 conv 超窗判定线 = 窗口 × 调节系数,
#     直接对窗口取比例(不扣 buffer/tools 预留); 消费方 start_step._compact_injected_history —
#     超此线才阶梯裁剪到 trim_conv_threshold(目标线)以内再压缩 — 小欧-2026-10-31
#   2026-11-07 小欧 新增 fmt_tok: token 体积紧凑文案(<1000 原值, ≥1000 折K, ≥1_000_000 折M, 带 tok 单位);
#     消费方 start_step 摘要提示; 与 estimate_tokens 同域(SRP: token 估算与格式化同归本模块) — 小欧-2026-11-07
#   2026-12-12 小欧 新增 trim_trigger_line(触发线封顶 = min(基准×系数, trigger_max_tokens)) 与
#     trim_exit_budget(出口 = min(队列预算, 上限×系数²)): 大窗口模型(1M/4M)下防止触发线随窗口等比放大、
#     并保持出口低于触发线防空转; 消费方 message_builder._trim_signal / trim_history — 小欧-2026-12-12
#   2026-12-14 小欧 - 阈值函数改名: trim_conv_threshold→get_loop_trim_trigger_threshold, conv_threshold→get_summary_overwindow_threshold, 参数 ctx→context_window_tokens (名副其实, 逻辑不变, 调用方同步改)
#   2026-12-14 小欧 - 参数 ctx 统一改名 context_window_tokens (compress_summary_threshold/trim_budget_base/trim_trigger_line/trim_exit_budget/trim_queue_budget, 全仓无 ctx= 关键字调用实测, 逻辑不变)
#   2026-12-14 小欧 - get_protected_rounds_from_config 自 split_turn 迁入 (配置取值归阈值域, 逻辑不变, 调用方同步改)
#   2026-12-15 小欧 - 新增 get_trim_trigger_max_tokens(触发线上限单源读数): trim_trigger_line/trim_exit_budget 两处内联读数收口改调本函数, final 压缩判定共用同一门槛值
#   2026-12-19 小欧 - 登记订正: trim_trigger_line 适用场景补 final 压缩判定消费方(原「唯一消费方」过期), get_trim_trigger_max_tokens 关联逻辑注明 final 经 trim_trigger_line 间接共用, 并补入 __all__ 与公开登记对齐; 阈值数值口径不变 — 小欧-2026-12-19
#   2026-12-20 小欧 - get_loop_trim_trigger_threshold 返回值钳制 >=0(小窗口下基准为负时旧值负数流入裁剪目标线, shrink 本就 no-op, 钳制后触发语义不变仅消除负数日志)
#   2026-12-20 小欧 - trim_queue_budget 同步钳制 >=0(三口径负值收口一致; 出口经既有守卫早退, 行为不变)

"""services.agent.agent_utils — agent 域公用函数收口 — 小欧 2026-10-31

职责(单一职责): 只承载 agent 域内被多处复用的纯计算函数(文本→token 估算、压缩摘要阈值、裁剪触发阈值)。

为什么放这里而不放 app/utils: 本模块依赖 services.agent.compaction_constants 的常量真源;
  放进 app/utils 会让底层 utils 反向依赖 services 层(层级倒置), 沿 2026-10-30 token_estimate
  既定方向 — 公用函数与它的常量真源同域。

不做的事(SRP):
  - 不数「消息列表」的预算占用。MessageBuilder._estimate_tokens 估算的是含 tool_calls 结构开销的
    消息列表总量(_total_chars 口径), 输入口径与该函数不同, 不并入。
  - 不做裁剪动作本身(分区/切点/重建): 那是 message_builder.trim_history 的职责, 本模块只给阈值。
"""
from app.config import get_config
from app.services.agent.compaction_constants import (
    COMPACTION_BUFFER,
    KEEP_RECENT_ROUNDS,
    PROTECT_ROUNDS_MAX,
    PROTECT_ROUNDS_MIN,
    START_LIMIT_RATIO,
    TOOLS_TOKEN_RESERVE,
    TRIM_TRIGGER_MAX_TOKENS,  # 2026-12-12 小欧 - 触发线上限(与 TRIM_TRIGGER_RATIO 同域) — 小欧-2026-12-12
    TRIM_TRIGGER_RATIO,
)

# chars→token 换算系数 — 小欧 2026-10-31
# 意义: 本文件是全仓唯一定义处, 与消费它的估算函数 estimate_tokens 同址; 其他模块一律导入, 禁止另立。
# 取值: 1.86 字/token —— 2483 次真实调用实测(消息字符 + tools schema 口径) Σ字符/Σprompt_tokens=1.860;
#   原 2.25 系统性低估 21%(中位 25%、p90 55%), 改后取实测下界(系数取小=估算偏大=偏保守, 不低估撞窗)。
CHARS_PER_TOKEN = 1.86


def estimate_tokens(content) -> int:
    """估算文本 content 的 token 数(整数, 向下取整); None/空 → 0。

    适用场景: 任意纯文本的体积估算(引用正文、旧 tool 输出释放量等)。
    使用方法: 直接调用, 传文本(或可 str() 的对象)。
    输入: content —— 任意对象; None 视为空。
    输出: int, token 数(向下取整)。
    设计边界: str() 兜底 —— 引用正文恒为 str, 但 compaction 的 tool 消息 content 可能已是非字符串
      历史脏值, 原 _released_tokens 用 str() 兜底, 此处保持同一鲁棒性。
    """
    return int(len(str(content or "")) / CHARS_PER_TOKEN)


def compress_summary_threshold(context_window_tokens: int) -> int:
    """压缩摘要阈值: 超窗判定与锚点增量阈值的唯一真源 — 小欧 2026-10-31

    适用场景: ①超窗判定(start_step._maybe_compact_injected_history)
              ②锚点增量阈值(start_step._assemble_anchor_delta);
              ③其余按「窗口 × 限制系数」取压缩摘要 limit 的场景(与 start 阶段无关的调用方同样可用)。
    使用方法: 传运行时上下文窗口 token 数, 返回压缩摘要 limit token 数。
    输入: context_window_tokens = agent.message_builder.MAX_CONTEXT_TOKENS(agent_runner 已覆盖为模型 context_length)。
    输出: int(context_window_tokens × 限制系数)。
    前置条件: context_window_tokens > 0。
    公式: int(context_window_tokens × tuning.compaction.start_limit_ratio), 缺省 START_LIMIT_RATIO=0.5。
    关联逻辑: 原两处重复算式抽为一个函数(DRY)。术语: 本值是「压缩摘要 limit」—— 由「限制系数」
      (0.5)乘窗口得出; 不是 loop 裁剪的「调节系数」(tuning.trim.trigger_ratio), 两者不得混用。
      两处同源后, 超窗判定与增量复用同尺, 不会一处改了另一处不动。
    """
    return int(context_window_tokens * float(get_config().get(
        'tuning.compaction.start_limit_ratio', START_LIMIT_RATIO)))


def trim_budget_base(context_window_tokens: int) -> int:
    """loop 裁剪预算基准: 触发判定与队列预算的共同分母 — 小欧 2026-10-31

    适用场景: ①_trim_signal 的信号三元组(供 trim_history 后续判定)
              ②get_loop_trim_trigger_threshold 的乘数底数。
    使用方法: 传运行时上下文窗口 token 数, 返回可用内容预算 token 数。
    输入: context_window_tokens = MessageBuilder.MAX_CONTEXT_TOKENS(agent_runner 已覆盖为模型 context_length)。
    输出: context_window_tokens - 输出缓冲 - tools 预留。
    前置条件: 无; context_window_tokens 过小时结果为负, 由调用方按既有语义处理(恒触发/让位)。
    公式: context_window_tokens - tuning.trim.compaction_buffer - tuning.trim.tools_token_reserve;
      缺省 COMPACTION_BUFFER=20000 / TOOLS_TOKEN_RESERVE=30000。
    关联逻辑: 引用域 refs.limits 的 budget_base 同用本函数(预算口径全仓一处), 不再各自写算式。
    """
    cfg = get_config()
    return (int(context_window_tokens)
            - int(cfg.get('tuning.trim.compaction_buffer', COMPACTION_BUFFER))
            - int(cfg.get('tuning.trim.tools_token_reserve', TOOLS_TOKEN_RESERVE)))


def get_loop_trim_trigger_threshold(context_window_tokens: int) -> int:
    """loop 裁剪触发阈值: 「绝对值触发」条件的唯一真源 — 小欧 2026-10-31; 2026-12-14 改名(原 trim_conv_threshold, 名副其实)

    适用场景: message_builder._trim_signal 的 abs_trigger 判定(粗估 > 本阈值即触发裁剪)。
    使用方法: 传运行时上下文窗口 token 数, 返回触发阈值 token 数。
    输入: context_window_tokens = MessageBuilder.MAX_CONTEXT_TOKENS(agent_runner 已覆盖为模型 context_length)。
    输出: max(0, int(trim_budget_base(context_window_tokens) × 调节系数))（小窗口钳制下限 0, 见前置条件）。
    前置条件: 无; 预算基准为负时本值钳制为 0(恒触发语义不变: 非空估算 > 0) — 小欧 2026-12-20。
    公式: trim_budget_base(context_window_tokens) × tuning.trim.trigger_ratio; 缺省 TRIM_TRIGGER_RATIO。
    关联逻辑: 预算基准由 trim_budget_base 单点给出(与 trim_history 溢窗判据/队列预算同源),
      本函数只负责「基准 × 调节系数」这一乘积口径。术语: 「调节系数」只服务 loop 裁剪,
      与压缩摘要的「限制系数」(compress_summary_threshold)不得混用。
    取整说明: 与 compress_summary_threshold 同款向下取整, 阈值最多低不到 1 token。
    """
    return max(0, int(trim_budget_base(context_window_tokens) * float(get_config().get(
        'tuning.trim.trigger_ratio', TRIM_TRIGGER_RATIO))))


def get_trim_trigger_max_tokens() -> int:
    """触发线上限读数(配置单源): tuning.trim.trigger_max_tokens, 缺省 TRIM_TRIGGER_MAX_TOKENS — 小欧 2026-12-15

    使用方法: 直接调用取当前有效上限值。
    输出: int, 运行时配置值(缺省 100000)。
    关联逻辑: trim_trigger_line/trim_exit_budget 与 final 压缩判定(经 trim_trigger_line)共用本函数, 同一门槛单源防漂移。 — 小欧 2026-12-15
    """
    _raw = get_config().get('tuning.trim.trigger_max_tokens', TRIM_TRIGGER_MAX_TOKENS)  # 小欧 2026-12-15 - 非法值兜底常量(防配置写错毒死触发判定)
    try:
        if isinstance(_raw, bool):
            raise ValueError("bool 非法触发线上限")
        _val = int(_raw)
    except (TypeError, ValueError):
        return TRIM_TRIGGER_MAX_TOKENS
    return _val if _val > 0 else TRIM_TRIGGER_MAX_TOKENS


def trim_trigger_line(context_window_tokens: int) -> int:
    """loop 有效触发线: min(裁剪触发阈值, 触发线上限) — 小欧 2026-12-12

    适用场景: MessageBuilder._trim_signal 的绝对值触发判定与 final 压缩触发判定(compaction.final_summary)。
    使用方法: 传运行时上下文窗口 token 数, 返回封顶后的触发线 token 数。
    输入: context_window_tokens = MessageBuilder.MAX_CONTEXT_TOKENS(agent_runner 已覆盖为模型 context_length)。
    输出: min(get_loop_trim_trigger_threshold(context_window_tokens), tuning.trim.trigger_max_tokens)。
    前置条件: 无。
    公式: 大窗口模型(1M/4M 级)下触发线封顶, 防触发线随窗口等比放大; 小窗口(阈值<上限)不封顶, 行为不变。
    关联逻辑: 出口见 trim_exit_budget(同一上限再乘系数², 保持出口低于本线); 两者若分叉会致裁完仍触发、每轮空转。
    """
    return min(get_loop_trim_trigger_threshold(context_window_tokens),
               get_trim_trigger_max_tokens())


def trim_exit_budget(context_window_tokens: int) -> int:
    """loop 裁剪出口预算: min(队列预算, 触发线上限 × 系数²) — 小欧 2026-12-12

    适用场景: MessageBuilder.trim_history 的出口(裁到多少以下才停)。
    使用方法: 传运行时上下文窗口 token 数, 返回出口预算 token 数。
    输入: context_window_tokens = MessageBuilder.MAX_CONTEXT_TOKENS(agent_runner 已覆盖为模型 context_length)。
    输出: min(trim_queue_budget(context_window_tokens), trigger_max_tokens × 调节系数²), 结果恒 >=0(队列预算已钳制)。
    前置条件: 无(结果为 0 时 trim_history 按既有守卫早退, 保留原历史)。
    公式: 大窗口下触发线封顶 100K, 出口按同一封顶再乘一次系数², 保持"出口低于触发线"不变式,
      否则裁完仍触发, 每轮空转。
    关联逻辑: 触发线见 trim_trigger_line; 队列预算见 trim_queue_budget。
    """
    _ratio = float(get_config().get('tuning.trim.trigger_ratio', TRIM_TRIGGER_RATIO))
    _cap = get_trim_trigger_max_tokens()
    return min(trim_queue_budget(context_window_tokens), int(_cap * _ratio * _ratio))


def trim_queue_budget(context_window_tokens: int) -> int:
    """loop 裁剪队列预算: 「可裁队列」能占用的 token 上限 — 小欧 2026-10-31

    适用场景: loop 裁剪出口的组成项之一(出口见 trim_exit_budget = min(本值, 上限×系数²))。
    使用方法: 传运行时上下文窗口 token 数, 返回队列预算 token 数(尚未扣保护区占用)。
    输入: context_window_tokens = MessageBuilder.MAX_CONTEXT_TOKENS(agent_runner 已覆盖为模型 context_length)。
    输出: max(0, int(trim_budget_base(context_window_tokens) × 调节系数²))。
    前置条件: 无; 基准为负时钳制为 0(出口随之 0, trim_history 按守卫/溢窗语义处理), 与触发阈值钳制同口径 — 小欧 2026-12-20。
    公式: trim_budget_base(context_window_tokens) × tuning.trim.trigger_ratio²; 缺省 TRIM_TRIGGER_RATIO。
    关联逻辑: 与 get_loop_trim_trigger_threshold(基准 × 系数, 一次方 = 触发线)同基准、差一次幂;
      大窗口下触发线被封顶(见 trim_trigger_line), 本值可能高于触发线, 故出口须再与
      "上限×系数²"取小(trim_exit_budget), 否则裁完仍触发即空转。
      基准由 trim_budget_base 单点给出, 本函数只负责这一乘积口径。
    取整说明: 与 get_loop_trim_trigger_threshold 同款向下取整。
    """
    _ratio = float(get_config().get('tuning.trim.trigger_ratio', TRIM_TRIGGER_RATIO))
    return max(0, int(trim_budget_base(context_window_tokens) * _ratio * _ratio))


def get_protected_rounds_from_config() -> int:
    """保护区/注入件尾部轮数配置取值(单一真源): tuning.trim.keep_recent_rounds, 夹取 5~20 — 小欧-2026-10-29; 2026-12-14 改名并迁入本模块(原 split_turn.resolve_protect_rounds)

    适用场景: 运行时裁剪保护区(message_builder._keep_recent_rounds)与启动摘要注入件尾部轮数
      (start_step._extract_summary_tail)共用同一保真哲学("最近 N 个 FC 工具轮不许 degrade"),
      必须同源同值——两处各自定 5 会在运维调参时语义分裂(调保护区 10 而注入件仍 5)。
    使用方法: 直接调用, 返回轮数; 消费方(find_recent_rounds_start / 附件提取)持返回值走流程。
    输出: int, clamp 到 [PROTECT_ROUNDS_MIN, PROTECT_ROUNDS_MAX], 默认 KEEP_RECENT_ROUNDS。
    关联逻辑: 与 message_builder 旧夹取表达式同式(收敛后该处改调本函数, 全域只此一处算式)。
    """
    return max(PROTECT_ROUNDS_MIN, min(PROTECT_ROUNDS_MAX, int(get_config().get('tuning.trim.keep_recent_rounds', KEEP_RECENT_ROUNDS))))


def get_summary_overwindow_threshold(context_window_tokens: int) -> int:
    """start 压缩前 conv 超窗判定线: 窗口 × 调节系数 — 小欧 2026-10-31; 2026-12-14 改名(原 conv_threshold, 名副其实)

    适用场景: start_step._compact_injected_history 进入压缩前的唯一判定——注入历史估算
      超过本阈值才做阶梯裁剪, 未超则不裁直接压缩(零行为变化)。
    使用方法: 传运行时上下文窗口 token 数, 返回判定线 token 数。
    输入: context_window_tokens = MessageBuilder.MAX_CONTEXT_TOKENS(agent_runner 已覆盖为模型 context_length)。
    输出: int(context_window_tokens × 调节系数), 缺省 TRIM_TRIGGER_RATIO=0.7（2026-12-12 小欧 - 缺省由 0.8→0.5→0.7）— 小欧-2026-12-12。
    前置条件: context_window_tokens > 0。
    关联逻辑: 与 get_loop_trim_trigger_threshold 分工——本函数=「要不要裁」(直接对窗口取比例, 不扣
      buffer/tools 预留); get_loop_trim_trigger_threshold=「裁到哪」(对裁剪预算基准取比例)。
      因基准 = 窗口 - 50000, 故目标线恒低于判定线, 裁完必落在判定线之下。
    取整说明: 与 get_loop_trim_trigger_threshold 同款向下取整。
    """
    return int(int(context_window_tokens) * float(get_config().get(
        'tuning.trim.trigger_ratio', TRIM_TRIGGER_RATIO)))


def fmt_tok(n: int) -> str:
    """token 体积紧凑文案: <1000 原值, ≥1000 折K一位, ≥1_000_000 折M一位, 带 tok 单位 — 小欧 2026-11-07

    适用场景: 给用户看的提示/notice 中 token 体积的紧凑表达(如 "38.0Ktok"/"1.5Mtok")。
    使用方法: 直接调用, 传 token 数(int)。
    输入: n —— token 数; 负数或 None 视为 0。
    输出: str, 如 "500tok" / "38.0Ktok" / "1.5Mtok"。
    关联逻辑: 与 estimate_tokens 同域——估算出 int 后由本函数转紧凑文案(SRP: 估算与格式化同归本模块)。
    """
    n = int(n or 0)
    if n < 0:
        n = 0
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}Mtok"
    if n >= 1000:
        return f"{n / 1000:.1f}Ktok"
    return f"{n}tok"


__all__ = ["estimate_tokens", "compress_summary_threshold",
           "trim_budget_base", "get_loop_trim_trigger_threshold", "trim_trigger_line", "trim_queue_budget",
           "trim_exit_budget", "get_trim_trigger_max_tokens",
           "get_summary_overwindow_threshold", "get_protected_rounds_from_config", "fmt_tok"]
