# -*- coding: utf-8 -*-
# 编辑历史:
#   2026-08-16 小欧 新增: C3 剪枝引擎 prune_tool_outputs(借鉴 opencode prune, 纯规则零 LLM)
#   2026-08-16 小欧 新增: t1_reuse_summary(复用工具层 llm_data.summary) + value_first_prune(按价值权重保留)
#   2026-08-17 小健 落地: 四函数合并 prune.py, 常量自 agent.compaction_constants(DRY)
#                        t1_compress_observations 实现为通用字符串级摘要兜底(去 per-tool 模板过度设计,
#                        14.9.6 明示 t1_reuse_summary 强推荐替代逐工具模板; 本版为无 _summary 时的兜底)
#   2026-08-17 小健 补全: 各函数 docstring 补全适用场景/使用方法/前置条件/输入输出, 常量注释补意义/依据/可选范围
#                        (043ed9c54, 对齐老陈函数名符其实要求), 并清除模块头残留措辞
#   2026-08-17 小健 改名: 8 函数名符其实——prune_tool_outputs→clear_tool_outputs, t1_reuse_summary→use_tool_summary,
#                        t1_compress_observations→compress_long_tool_output, value_first_prune→keep_valuable_messages;
#                        模块级注释/函数关系/设计文档引用同步, 编辑历史保留原名(历史事实)
#   2026-08-17 小健 常量归属迁移(北京老陈驱动): 压缩/裁剪常量权威迁至 agent 层根 compaction_constants.py, 本模块导入路径由 compaction.compaction_constants 改为 app.services.agent.compaction_constants
#   2026-10-04 小欧 CHARS_PER_TOKEN 改浮点(1.8)后两处 `// c` 返回 float, 改 int(x / c) 与 MessageBuilder 同口径
#   2026-10-08 小欧 摘要降本接线 + 两处修复(单测实测暴露, 非风格调整):
#     ①新增 prune_tool_output_keeping_tail(messages, tail_start): 保尾区 tool 原样/更早的清零, 已接入 start_step;
#       边界由调用方给(find_tail_start 算), 故本模块不 import split_turn(零新依赖职责不混);
#     ②keep_valuable_messages 两处修: FC 对原子化(新增 _fc_atomic_units, 修"决策留下/结果被删"→provider 400)
#       + 无条件保留收窄到 system(原 weight>=70 使 FC 单元永不丢, 实测 budget=2000 输出 83164 tok 超 41 倍);
#     ③新增 _msg_cost 统一 token 口径(复用 MessageBuilder._estimate_tokens, 原 len/c 自算漏 tool_calls 开销)。 — 小欧-2026-10-08
#   2026-10-20 小欧 FC 单元划分迁协议层: 删除本地 _fc_atomic_units, 复用 fc_message_types.fc_atomic_units
#     (message_builder 裁剪也需同一划分, 而 prune 顶层 import message_builder, 反向导入必成环;
#      迁至零依赖协议模块即解环, 两边共用一份真源)。行为不变。 — 小欧-2026-10-20
#   2026-10-29 小欧 两修(北京老陈令, 未提交先修): ①use_tool_summary 增 _raw 保长守卫(truncate 已存的全量
#     原文不得被截断头覆盖, 保住原文尾部); ②增最小长度门槛 USE_SUMMARY_MIN_CHARS=300——短小观察(文件清单/命中数/
#     行数, 40~80字)信息密集, 换一行模板摘要在 token 收益趋零下灭失信息, 仅长文本才值得整条换取真摘要 — 小欧-2026-10-29
#   2026-10-29 小欧 魔法数字清账(北京老陈令): _value_weight 六权重值与 clear_tool_outputs 头部截长 [:120] 迁
#     compaction_constants.VALUE_WEIGHT_*/TOOL_SUMMARY_HEAD_CHARS 常量域, 代码零行为变化 — 小欧-2026-10-29
#   2026-10-30 小欧 收尾(北京老陈令): ①use_tool_summary/compress_long_tool_output 两处 _raw 写入改调
#     MessageBuilder.keep_full_raw 单点(原 use_tool_summary 内联"已有更长不覆盖"守卫, 与其他两处同构重复, DRY);
#     ②use_tool_summary docstring 补"当前无生产调用点"警示(trim 语义替换已实测撤销, 接线前须坐实 summary 含正文) — 小欧-2026-10-30
#   2026-10-30 小欧 观测/DRY 收口: 删除私有 _released_tokens, clear_tool_outputs/compress_long_tool_output
#     两处调用改公共 estimate_tokens(与 refs.budget 原 _tokens_of 同一实现收口, 原两份同款单行) — 小欧-2026-10-30
#   2026-10-31 小欧 clear_tool_outputs 增 _compressed 守卫(北京老陈令): 已按首段压过的 tool 消息不得再被清零,
#     供 shrink_to_budget 第2级"保首 + 清零"两步串联(先 compress_long_tool_output 再清剩余);
#     此前该函数只服务"远段全清零", 无 _compressed 来源, 故旧调用方行为不变 — 小欧-2026-10-31
#   2026-12-14 小欧 keep_valuable_messages 价值判定改造(北京老陈令): 由纯 role 六档拍脑袋权重改为
#     基线分(_value_weight 保留为下限) + 内容信号(报错/裁定词/写类工具)+ 后文引用 + 时序位置 - 成本惩罚
#     四路修正(修正值归 compaction_constants.VALUE_SIGNAL_*), 装箱排序改组有效分; 分组/原序还原不变 — 小欧-2026-12-14
#   2026-12-14 小欧 新增 distill_fc_rounds(北京老陈令): 指定 FC 轮区间, 区间内每整轮折叠为一条索引
#     assistant 消息(轮级蒸馏, 非消息级压缩); 私有辅助 _round_digest/_result_brief/_args_brief/_clip_inline/_size_text,
#     常量归 compaction_constants.DISTILL_*; 未接线, 零行为变化 — 小欧-2026-12-14
#   2026-12-14 小欧 新增 use_tool_observation(北京老陈令): tool 结果只留 llm_data 观察段, 丢弃 data 详情段
#     (详情/错误详情/诊断补充), assistant 与 FC 配对不动; 原文存 _raw 并标 _compressed; 未接线, 零行为变化 — 小欧-2026-12-14
#   2026-12-14 小欧 详情标记收口(北京老陈令): _OBS_DETAIL_MARKERS 只保留详情/错误详情两段(与 observation_formatter
#     同一通道), 不再保留已下线的 JSON 补丁段标记 — 小欧-2026-12-14
#   2026-12-14 小欧 - 两函数整改: use_tool_observation 改名 truncate_tool_results_to_observation_segment 并改末标记截断与不改入参浅拷贝, keep_valuable_messages 增 estimator 必填改同一把尺并返回浅拷贝, _msg_cost 改名 _message_token_cost 保留供蒸馏用 (配对/结构锚/时序逻辑不变, 调用方同步改)
#   2026-12-14 小欧 - 函数名改回 use_tool_observation (截断长名不够顺口, 北京老陈定; 末标记截断与不改入参浅拷贝逻辑保留不变)
#   2026-12-15 小欧 - _salient_tokens 改线性切分替代灾难回溯正则 (无空白无点号长串挂死根治, 命中语义同旧正则, 引用判定不变)
#   2026-12-16 小欧 - 删除零生产调用备用函数 use_tool_summary(_summary 全库仅状态/计数行, 替换灭失正文; 插槽由 compress_long_tool_output 占据), 同步删 USE_SUMMARY_MIN_CHARS 常量与现行注释 — 小欧-2026-12-16
#   2026-12-16 小欧 - compress_long_tool_output 摘要改保首+保尾(TOOL_SUMMARY_TAIL_CHARS 与保首同源 500): 治尾部报错堆栈/结论被首段摘要丢掉的问题; 短文本头尾重叠跳过防反向膨胀 — 小欧-2026-12-16
#   2026-12-16 小欧 - compress_long_tool_output 出入口扩展: 新增 in_place/ignore_compressed 两可选关键字参(默认保持 start 原地改行为), 供 loop 三级渐进干净复用 — 小欧-2026-12-16
#   2026-12-16 小欧 - compress_long_tool_output 缺省门槛改读配置(prune_protect/minimum 两键进设置页裁剪组, 非法值回落常量; 显式传参调用方不受影响) — 小欧-2026-12-16
"""compaction.prune — C3 剪枝压缩 + 观察收敛 + 价值优先保留 — 小欧 2026-08-16 / 小健 2026-08-17

职责(单一职责): 仅承载「同一窗口内的消息级压缩/剪枝取舍与 FC 轮级折叠」, 不含触发判定(归 trigger)与语义摘要(归 summary)。
函数关系见下行清单。

函数关系:
  - clear_tool_outputs: 通用清零旧 tool output, 保留 tool_call 参数(零 LLM)。
  - use_tool_observation: tool 结果只留 llm_data 观察段(丢 data 详情段), 结构与 FC 配对不动, 不改入参元素。
  - compress_long_tool_output: 通用字符串级摘要兜底(无 per-tool 模板, 保首段+保尾段, 不依赖 stash 的 `_summary`)。
  - keep_valuable_messages: 按价值权重保留, 预算内先丢低价值 FC 轮(保真增强, FC 对原子不可拆)。
  - distill_fc_rounds: 指定 FC 轮区间内整轮折叠为索引消息(轮级蒸馏, 保留轮次语义, 不产生 dangling FC 对)。

全部纯规则零 LLM; 复用既有 `_compressed` 防重复标记; 常量不硬编码(DRY);
内部标记 `_summary`/`_compressed`/`_pruned`/`_raw` 由 prepare_messages_for_llm 与 `_temp_*` 同段剥离。
"""
import json
import logging
import math
import re
from typing import Callable, Dict, List, Optional, Set

from app.config import get_config

# 2026-10-31 小欧: CHARS_PER_TOKEN 迁至 agent_utils(与 token 估算代码同址), 改从此处导入 — 小欧-2026-10-31
from app.services.agent.agent_utils import (
    CHARS_PER_TOKEN,
    estimate_tokens,  # 2026-10-30 小欧: chars→token 唯一实现(原私有 _released_tokens, DRY); 2026-10-31 迁 agent_utils
)
from app.services.agent.compaction_constants import (
    DISTILL_ARG_CHARS,  # 2026-12-14 小欧: FC 轮蒸馏门槛与索引行各段截长 — 小欧-2026-12-14
    DISTILL_ERROR_CHARS,
    DISTILL_HEAD_CHARS,
    DISTILL_INTENT_CHARS,
    DISTILL_MAX_LINES,
    DISTILL_ROUND_MIN_CHARS,
    PRUNE_MINIMUM_TOKENS,
    PRUNE_PROTECT_TOKENS,
    SUMMARY_PREFIX_CURRENT,  # 2026-12-14 小欧 三审收口: 结构锚前缀走常量真源(原独立副本) — 小欧-2026-12-14
    SUMMARY_PREFIX_PREVIOUS,
    TOOL_SUMMARY_HEAD_CHARS,  # 2026-10-29 小欧: 原文摘要头部截长(魔法数字清账)
    TOOL_SUMMARY_TAIL_CHARS,  # 2026-12-16 小欧: 原文摘要保尾段(与保首同源)
    VALUE_SIGNAL_CONSTRAINT_BONUS,  # 2026-12-14 小欧 - 四路信号修正值 — 小欧-2026-12-14
    VALUE_SIGNAL_COST_PENALTY_CAP,
    VALUE_SIGNAL_ERROR_BONUS,
    VALUE_SIGNAL_RECENCY_MAX,
    VALUE_SIGNAL_REFERENCED_BONUS,
    VALUE_SIGNAL_STATE_CHANGE_BONUS,
    VALUE_WEIGHT_ASSISTANT,  # 2026-10-29 小欧: 消息价值权重族(魔法数字清账, 原内联权重值直迁)
    VALUE_WEIGHT_HISTORY_MEM,
    VALUE_WEIGHT_OTHER,
    VALUE_WEIGHT_SYSTEM,
    VALUE_WEIGHT_TOOL,
    VALUE_WEIGHT_TOOL_CALL_DECISION,
)
from app.services.agent.fc_message_types import (
    fc_atomic_units,  # 2026-10-20 小欧: FC 单元划分唯一源迁协议层(解循环, message_builder 裁剪共用)
)
from app.services.agent.message_builder import (
    MessageBuilder,  # 2026-10-08 小欧: 预算口径与 split_turn/message_builder 统一(DRY) — 小欧-2026-10-08
)

logger = logging.getLogger(__name__)

# ---- C3 策略实现: clear_tool_outputs 通用清零(14.9.3②) ————————————————————————————————


def clear_tool_outputs(messages: List[Dict]) -> tuple[List[Dict], int]:
    """清旧 tool output、保留 tool_call 参数与消息结构 — 小欧 2026-08-16

    适用场景: C3 剪枝压缩核心; 上下文超窗但无需语义保真时, 快速释放 tool 输出 token。
    使用方法: 直接对消息列表调用, 返回 (新列表, 释放 token 估算); 近端受保护由上层依 reserve 决定。
    输入: messages 消息列表(含 role/tool_call_id/content 等字段)。
    输出: (处理后消息列表, 释放的 token 估算 int)。被清 tool 打 `_pruned=True` 标记。
    前置条件: 无; 只清 role=tool 且有 tool_call_id 的消息的 content, 保留结构与 tool_call 参数。
    2026-10-31 小欧: 带 `_compressed` 的 tool 消息跳过(已被 compress_long_tool_output 压成首段摘要,
      再清等于把刚留下的首段抹掉); 供 shrink_to_budget 第2级"保首 + 清零"串联使用。— 小欧-2026-10-31
    """
    released = 0
    pruned = []
    for msg in messages:
        if msg.get("role") == "tool" and msg.get("tool_call_id"):
            if msg.get("_compressed"):
                pruned.append(msg)          # 已压首段, 保留
                continue
            content = msg.pop("content", None)
            if content:
                released += estimate_tokens(content)
            msg.update({"_pruned": True, "content": ""})
        pruned.append(msg)
    return pruned, released


# ---- 观察段收敛: tool 结果只留 llm_data 渲染段(丢 data 详情) — 小欧-2026-12-14 ----

# data 详情段的追加标记(与 observation_formatter.format_llm_observation 的拼接一一对应):
#   "\n详情:"(成功/警告) / "\n错误详情:"(错误)。
# 只在换行后匹配且取最后一个标记(拼接详情段追加在观察段末尾, 正文前段偶现同字样不误切)。
_OBS_DETAIL_MARKERS = ("\n错误详情:", "\n详情:")


def use_tool_observation(messages: List[Dict]) -> tuple[List[Dict], int]:
    """tool 结果只留 llm_data 观察段, 丢弃 data 详情段; assistant 与 FC 配对不动 — 小欧 2026-12-14; 2026-12-14 改末标记截断与不改入参(函数名定回 use_tool_observation)

    适用场景: FC 轮里 tool 正文远大于结构化观察时, 保留"观察行/状态/参数/metrics"骨架,
              丢掉由 data 渲染的详情(命中明细/文件清单/错误堆栈补充)。
    使用方法: 对 conv 消息列表调用, 返回新列表(被截工具消息为浅拷贝, 入参元素不改)与释放 token 估算。
    输入: messages 消息列表。
    输出: (处理后新列表, 释放的 token 估算 int); 被截消息的浅拷贝带 `_raw`(原 content) 与 `_compressed=True`。
    前置条件: 无; 无详情标记、content 非 str/空、切完不省 token 的消息原样保留(天然幂等)。
    截断点: 取最后一个详情标记(拼接详情段追加在观察段末尾), 正文前段偶现的同字样标题不误切。
    2026-12-14 小欧: data_text 是 LLM 与历史回放的唯一文本源, 故只切其尾部详情段、绝不整条删除;
      区别于一行式摘要(只留一行片段), 本函数保留整个 llm_data 渲染段
      (summary+action+status+metrics), 信息更全、压缩率更低; 两者互斥选用, 不叠加接线。 — 小欧-2026-12-14
    """
    released = 0
    out: List[Dict] = []
    for msg in messages:
        if msg.get("role") != "tool":
            out.append(msg)
            continue
        raw = msg.get("content")
        if not isinstance(raw, str) or not raw:
            out.append(msg)
            continue
        cuts = [raw.rfind(mark) for mark in _OBS_DETAIL_MARKERS if mark in raw]
        cut = max(cuts) if cuts else -1
        if cut <= 0:
            out.append(msg)
            continue
        kept = raw[:cut].rstrip()
        saved = estimate_tokens(raw) - estimate_tokens(kept)
        if saved <= 0:
            out.append(msg)
            continue
        new_msg = dict(msg)
        MessageBuilder.keep_full_raw(new_msg, raw)
        new_msg["content"] = kept
        new_msg["_compressed"] = True
        out.append(new_msg)
        released += saved
    return out, released


# ---- C3 策略实现: compress_long_tool_output 通用摘要兜底(设计文档) —————


def compress_long_tool_output(messages: List[Dict],
                             min_release: Optional[int] = None,
                             protect_tokens: Optional[int] = None,
                             *, in_place: bool = True,
                             ignore_compressed: bool = False) -> tuple[List[Dict], int]:
    """逐工具观测压缩：超长 tool 输出压缩为保首+保尾的一行摘要 — 小健 2026-08-17

    适用场景: 超长 tool 输出的通用字符串级一行摘要兜底——不依赖工具 stash 的 `_summary`,
              保首段(目标/开头)+保尾段(报错堆栈/最终状态), 中段明示省略字数。
    使用方法: 对消息列表调用, 返回 (新列表, 释放 token 估算); 默认受保护/最小释放阈值由常量控制。
    输入: messages 消息列表; min_release 最小需释放 token(None 时读 tuning.trim.prune_minimum_tokens, 缺省常量 20000);
          protect_tokens 受保护 token 阈值(None 时读 tuning.trim.prune_protect_tokens, 缺省常量 40000, 短输出不压缩防反向膨胀);
          in_place 是否原地改(默认 True=现行行为; False=逐条浅拷贝后改、返回新列表不改入参);
          ignore_compressed 是否忽略 `_compressed` 守卫(默认 False; 为真时已压过的长条继续压, 供观察段收敛后串联)。
    输出: (处理后的消息列表, 释放的 token 估算 int); 被压缩消息带 `_raw` 与 `_compressed=True` 标记。
    前置条件: 无; 只处理 role=tool 且未 `_compressed` 的消息(ignore_compressed=True 时含已压者), 已压缩/短输出/头尾重叠的自动跳过。

    设计文档: compress_long_tool_output Tool-Summary + 14.9.6 C2——不依赖工具层 stash 的 `_summary`,
    直接用内容首段+尾段+中略字数生成"一行摘要"(零 per-tool 模板, 去 14.7 指出的过度设计)。
    2026-12-16 小欧 - 保尾理由: 报错堆栈/最终状态常在尾部, 只保首段的旧摘要会丢结论([25] 实测三方法均丢 AssertionError); 短文本头尾重叠会反向膨胀, 跳过不压。
    """
    # 缺省门槛读配置(设置页可调, 非法值回落常量; 显式传参的调用方不受此键影响) — 小欧-2026-12-16
    if min_release is None:
        _raw_min = get_config().get('tuning.trim.prune_minimum_tokens', PRUNE_MINIMUM_TOKENS)
        try:
            if isinstance(_raw_min, bool):
                raise ValueError("bool 非法最小释放")
            min_release = int(_raw_min)
        except (TypeError, ValueError):
            min_release = PRUNE_MINIMUM_TOKENS
    if protect_tokens is None:
        _raw_prot = get_config().get('tuning.trim.prune_protect_tokens', PRUNE_PROTECT_TOKENS)
        try:
            if isinstance(_raw_prot, bool):
                raise ValueError("bool 非法保护阈值")
            protect_tokens = int(_raw_prot)
        except (TypeError, ValueError):
            protect_tokens = PRUNE_PROTECT_TOKENS
    released = 0
    out: List[Dict] = []
    for msg in messages:
        if msg.get("role") != "tool" or (msg.get("_compressed") and not ignore_compressed):
            out.append(msg)
            continue
        raw = str(msg.get("content", "") or "")
        if len(raw) <= protect_tokens * CHARS_PER_TOKEN:   # 近期/短输出受保护, 不压缩(防小输出反向膨胀)
            out.append(msg)
            continue
        if len(raw) <= TOOL_SUMMARY_HEAD_CHARS + TOOL_SUMMARY_TAIL_CHARS + 20:  # 头尾重叠/无中略空间: 压了反而变大
            out.append(msg)
            continue
        release = estimate_tokens(raw)
        if release < min_release:
            out.append(msg)
            continue                          # 释放不足 PRUNE_MINIMUM_TOKENS 跳过(防抖动, 借鉴 OPENCODE)
        normalized = " ".join(raw.split())
        head = normalized[:TOOL_SUMMARY_HEAD_CHARS]
        tail = normalized[-TOOL_SUMMARY_TAIL_CHARS:]
        target = msg if in_place else dict(msg)   # in_place=False 逐条浅拷贝, 不改入参元素 — 小欧-2026-12-16
        MessageBuilder.keep_full_raw(target, raw)   # 2026-10-30 小欧: _raw 写入收口 message_builder 单点
        target["content"] = f"[tool-summary] {head}…(中略 {len(raw)} 字符)…{tail}"
        target["_compressed"] = True
        out.append(target)
        released += release
    return (messages if in_place else out), released


def prune_tool_output_keeping_tail(messages: List[Dict],
                                    tail_start: int) -> tuple[List[Dict], int]:
    """摘要降本: 保尾区 tool 原样, 更早的清零 — 小欧 2026-10-07

    传消息列表 + 保尾起点下标(由 split_turn.find_tail_start 算), 返回 (新列表, 释放 token); 不改入参。
    边界由调用方给: "怎么算边界"属 split_turn 语义, 本函数只管"前清后保", 故不 import split_turn。
    只动 content 不删消息, FC 结构原样配对不受影响; 当前调用方=start_step 摘要前置。— 小欧-2026-10-08
    """
    cut = max(0, min(int(tail_start), len(messages)))
    head, released = clear_tool_outputs([dict(m) for m in messages[:cut]])
    return head + [dict(m) for m in messages[cut:]], released


# ---- 按价值保留策略实现: keep_valuable_messages(保真增强) ——————————————————————


def _value_weight(msg: Dict) -> int:
    """消息类型基线分(下限, 非最终价值) — 小欧 2026-08-16; 2026-12-14 小欧: 最终分见 _value_score, 本值仅作起点 — 小欧-2026-12-14"""
    role = msg.get("role")
    if msg.get("_history_mem"):
        return VALUE_WEIGHT_HISTORY_MEM         # History Memory 最高
    if role == "system":
        return VALUE_WEIGHT_SYSTEM
    if role == "assistant" and msg.get("tool_calls"):
        return VALUE_WEIGHT_TOOL_CALL_DECISION  # 决策: 调了什么工具
    if role == "assistant":
        return VALUE_WEIGHT_ASSISTANT           # thought/answer
    if role == "tool":
        return VALUE_WEIGHT_TOOL                # 纯输出基线最低; 含报错等内容信号时由 _value_score 大幅修正
    if role == "user":
        return VALUE_WEIGHT_ASSISTANT           # 2026-12-14 小欧 - 任务定义不得低于模型正文(原 OTHER=50 本末倒置) — 小欧-2026-12-14
    return VALUE_WEIGHT_OTHER


# ---- 四路信号修正(2026-12-14 小欧, 纯文本扫描零 LLM) ——————————————————————————————
# 报错标记: 英中双语常见失败词(casefold 后子串匹配, 词表刻意短小防误报泛滥) — 小欧-2026-12-14
_ERROR_MARKERS = ("error", "failed", "failure", "traceback", "exception", "timeout",
                  "报错", "失败", "异常", "超时")
# 裁定词: 约束/决策文本的显性标志 — 小欧-2026-12-14
_CONSTRAINT_MARKERS = ("禁止", "必须", "不要", "定为", "改为", "裁定", "结论", "决定", "约束")
# 写类工具名子串: 命中即状态已变更(结果是现态依据) — 小欧-2026-12-14
_STATE_CHANGE_TOOL_HINTS = ("write", "edit", "delete", "patch", "shell", "exec", "bash", "move", "rename", "create")
# 显著 token: 路径式串(供后文引用扫描), 长度下限防 "a.py" 级短串满屏误命中 — 小欧-2026-12-14; 2026-12-15 改线性切分(见 _salient_tokens, 不再用回溯正则)
# 结构锚前缀: start 摘要/loop 锚常驻豁免; 摘要来源前缀走常量真源(本模块已 import compaction_constants 叶子模块, 无环) — 小欧-2026-12-14
_ANCHOR_PREFIXES = ("[loop摘要锚] ", SUMMARY_PREFIX_CURRENT, SUMMARY_PREFIX_PREVIOUS)


def _msg_text(msg: Dict) -> str:
    """取消息可扫文本(content 非 str 时归一空串; tool_calls 参数不进正文扫描) — 小欧-2026-12-14"""
    c = msg.get("content")
    return c if isinstance(c, str) else ""


def _is_structural_anchor(msg: Dict) -> bool:
    """结构锚判定: _history_mem/system/start摘要/loop锚 无条件保留, 不参与打分 — 小欧-2026-12-14"""
    if msg.get("_history_mem") or msg.get("role") == "system":
        return True
    return _msg_text(msg).lstrip().startswith(_ANCHOR_PREFIXES)


def _salient_tokens(text: str) -> Set[str]:
    """提取显著 token(路径/含路径片段), 供后文引用扫描; 单条上限 20 防病态长文爆量 — 小欧-2026-12-14; 2026-12-15 改线性切分(无空白无点号长串单遍过滤, 与旧正则命中语义同源)"""
    candidates: List[str] = []
    for _seg in re.split(r"[\s'\"`<>|]+", text):
        _seg = _seg.strip(".,;:()[]{}")
        if "." not in _seg:
            continue
        _head, _, _ext = _seg.rpartition(".")
        if not _head or not _ext:
            continue
        if "/" in _seg:
            _valid = 1 <= len(_ext) <= 8 and _ext.isascii() and _ext.isalnum()
        else:
            _valid = 1 <= len(_ext) <= 8 and _ext.isascii() and _ext.isalpha() and any(c.isalpha() for c in _head)
        if _valid:
            candidates.append(_seg)
    return {t for t in list(dict.fromkeys(candidates))[:20] if len(t) >= 4}


def _referenced_flags(messages: List[Dict]) -> List[bool]:
    """后文引用标志: 本条显著 token 出现在任一后文 content 中即 True(承重墙信号) — 小欧-2026-12-14

    复杂度: 每条文本单遍切分提取显著 token 并记 token→最后出现位, 逐条比下标, 全程线性不回溯 — 小欧-2026-12-15
    """
    def _scan_text(m: Dict) -> str:
        _text = _msg_text(m)
        _calls = m.get("tool_calls") or []
        if _calls:
            _text += " " + " ".join(str((tc.get("function") or {}).get("arguments", "")) for tc in _calls if isinstance(tc, dict))
        return _text

    toks_per = [_salient_tokens(_scan_text(m)) for m in messages]
    last_seen: Dict[str, int] = {}
    for idx, tset in enumerate(toks_per):
        for t in tset:
            last_seen[t] = idx
    return [any(last_seen.get(t, -1) > i for t in toks_per[i]) for i in range(len(messages))]


def _value_score(msg: Dict, idx: int, total: int, referenced: bool, estimator: Callable[[List[Dict]], int]) -> float:
    """单条消息最终价值分: 基线分 + 内容/时序/引用信号 - 成本惩罚 — 小欧-2026-12-14

    四路修正(修正值全归 compaction_constants.VALUE_SIGNAL_*):
      ①内容: tool 输出含报错词 +ERROR; 正文含裁定词 +CONSTRAINT; tool_calls 命中写类工具名 +STATE_CHANGE;
      ②引用: 显著 token 被后文提到 +REFERENCED(由 _referenced_flags 前置算好);
      ③时序: 相对位置 idx/total 线性 0~RECENCY_MAX(最新最高; 早期强信号凭①②翻盘, 年龄不设硬门);
      ④成本: -min(CAP, 10*log10(1+cost/1000)), cost 为该条估算 token(estimator 同口径, 与装箱成本同一把尺), 防巨型条挤占预算。
    结构锚由调用方先行无条件保留, 本函数不处理。纯文本扫描, 零 LLM、零外部状态。
    """
    score = float(_value_weight(msg))
    text = _msg_text(msg)
    low = text.casefold()
    # 报错加分只给真实 tool 输出(2026-12-14 小欧实测修正): thought 正文“讨论错误”亦含报错词, 全角色加分会挤掉真报错组 — 小欧-2026-12-14
    if msg.get("role") == "tool" and any(m in low for m in _ERROR_MARKERS):
        score += VALUE_SIGNAL_ERROR_BONUS
    # 裁定词只认本方文本(user/assistant/system): tool 输出里的约束词多为被读文件内容引用, 非本方裁定
    if msg.get("role") != "tool" and any(m in text for m in _CONSTRAINT_MARKERS):
        score += VALUE_SIGNAL_CONSTRAINT_BONUS
    if msg.get("role") == "assistant" and msg.get("tool_calls"):
        names = " ".join(str((tc.get("function") or {}).get("name", ""))
                         for tc in msg["tool_calls"] if isinstance(tc, dict)).casefold()
        if any(h in names for h in _STATE_CHANGE_TOOL_HINTS):
            score += VALUE_SIGNAL_STATE_CHANGE_BONUS
    if referenced:
        score += VALUE_SIGNAL_REFERENCED_BONUS
    if total > 0:
        score += VALUE_SIGNAL_RECENCY_MAX * (idx + 1) / total
    cost = estimator([msg])
    score -= min(VALUE_SIGNAL_COST_PENALTY_CAP, 10 * math.log10(1 + cost / 1000.0))
    return score


def _message_token_cost(msg: Dict) -> int:
    """单条消息的预算占用 token — 小欧 2026-10-08

    原用 len(content)/CHARS_PER_TOKEN 自算, 漏算 assistant.tool_calls 结构开销(实测决策消息 0 vs 41)
    → budget 约束不准(budget=2000 实测输出 10245 tok)。现复用 MessageBuilder._estimate_tokens,
    与 split_turn/message_builder 同一真源; message_builder 不 import compaction, 无循环依赖。
    """
    return MessageBuilder._estimate_tokens([msg])


# 已接线经 compaction.final_summary final 两级 feed 第二级调用（用途/概要逻辑见 docstring 首段）— 小欧-2026-12-15
def keep_valuable_messages(messages: List[Dict], budget_tokens: int, estimator: Callable[[List[Dict]], int],
                           *, protect_user_final_pairs: bool = False,
                           boundary_final_present: bool = False) -> List[Dict]:
    """按四路信号价值分保留, 预算内先丢低价值 FC 轮 — 小欧 2026-08-16; 2026-12-14 小欧 改造价值判定 — 小欧-2026-12-14

    【备用件说明·有独特价值】用途：关键决策发生在早期轮时的保真裁剪——按语义价值而非年龄决定去留（与现行“保最近 N 轮”互补）。概要逻辑：FC 对原子分组 → 每条按 _value_score 四路合成（基线分 + 内容信号：报错/裁定词/写类工具名 + 后文引用 + 时序位置 − 成本惩罚）→ 组分取组内最高 → 高分整组优先装箱、整组不拆 → 按原始时序还原；结构锚（history_mem/system/摘要锚）无条件保留（2026-10-08 已修 FC 原子性与无条件保留收窄两处实测 bug）。当前状态：已接 final 两级 feed 第二级（经 compaction.final_summary 子模块路径调用，不统一导出）（2026-12-15 小欧订正接线状态）。

    适用场景: 关键决策发生在早期轮时, 替代"保最近 N 轮"; 与 T1 组合增强保真。
    使用方法: 对消息列表 + 预算 token 调用, 返回按原始时序还原的保留列表。
    输入: messages 消息列表; budget_tokens 允许保留的 token 预算上限; estimator 体积估算函数(与判定同一把尺, 摘要路径传 estimate_summary_fed_messages_tokens)。
    输出: 保留的消息列表(原始顺序, 元素为浅拷贝, 不改入参)。结构锚无条件保留(结构性必需), 其余组按有效分降序、整组装箱至预算, 装不下整组丢弃后继续试更小的组。
    2026-10-08 小欧 两处修正(单测实测暴露): ①FC 对原子化(修"决策留下/结果被删"→ provider 400);
      ②无条件保留收窄到 system(原 ≥70 使 FC 单元永不丢, 实测 budget=2000 输出 83164 tok 超 41 倍)。 — 小欧-2026-10-08
    2026-12-14 小欧 价值判定改造(北京老陈令): 纯 role 六档权重废为基线下限, 叠四路信号修正(_value_score);
      装箱排序键由基线权重改组有效分(组内最高条分 − 组成本惩罚已含在条分内, 组不再二次扣); 结构锚判定
      扩至 start 摘要/loop 锚前缀(原仅 _WEIGHT_ALWAYS_KEEP>=90 的两类)。 — 小欧-2026-12-14
    protect_user_final_pairs(2026-12-16 小欧, 北京老陈令): 为真时有最终答复的任务段 user+最终答复
      无条件保留(防悬空答复, 与 trim_conv_history ④成对保留同口径), 无答复段不保护; 默认 False
      保持 final 既有行为不变, 仅 loop 渐进③开启。
    boundary_final_present(2026-12-16 小欧): 调用方告知末段最终答复落在传入列表之外(如保护区)时,
      末段 user 一并无条件保留, 防跨界对子被拆散。
    """
    if not messages:
        return []
    total = len(messages)
    referenced = _referenced_flags(messages)
    scores = [_value_score(m, i, total, referenced[i], estimator) for i, m in enumerate(messages)]
    units = fc_atomic_units(messages)
    # 成对保护索引集(可选): 有最终答复的任务段 user+最终答复无条件保留 — 小欧-2026-12-16
    pair_idx: Set[int] = set()
    if protect_user_final_pairs:
        _seg_u, _seg_finals = None, []
        for _i, _m in enumerate(messages):
            if _m.get("role") == "user":
                if _seg_u is not None and _seg_finals:
                    pair_idx.update([_seg_u] + _seg_finals)
                _seg_u, _seg_finals = _i, []
            elif _seg_u is not None and _m.get("role") == "assistant" and not _m.get("tool_calls"):
                _seg_finals.append(_i)
        if _seg_u is not None and _seg_finals:
            pair_idx.update([_seg_u] + _seg_finals)
        if boundary_final_present and _seg_u is not None:
            pair_idx.add(_seg_u)   # 末段最终答复在列表之外: 末段 user 必须留 — 小欧-2026-12-16
    # 组有效分: 组内最高条分(FC 组由决策条抬分, tool 结果不单独计价); 成本已在条分内扣罚, 组级不再二次扣 — 小欧-2026-12-14
    ranked = sorted(units, key=lambda g: max(scores[j] for j in g), reverse=True)
    kept_idx: List[int] = []
    used = 0
    for grp in ranked:
        cost = estimator([messages[j] for j in grp])
        if any(_is_structural_anchor(messages[j]) or j in pair_idx for j in grp):
            kept_idx.extend(grp)
            used += cost
        elif used + cost <= budget_tokens:
            kept_idx.extend(grp)
            used += cost
    # 按原始下标升序还原(保 LLM 阅读时序)
    return [dict(messages[i]) for i in sorted(kept_idx)]


# ---- FC 轮级蒸馏: 指定轮区间整轮折叠为索引消息(北京老陈令) — 小欧-2026-12-14 ----


def _clip_inline(text: object, limit: int) -> str:
    """单行化并截长(whitespace 归一 + 省略号), 索引行各字段共用 — 小欧-2026-12-14"""
    flat = " ".join(str(text or "").split())
    return flat if len(flat) <= limit else flat[:limit] + "…"


def _args_brief(tc: Dict) -> str:
    """工具参数摘要: 关键键 k=v 优先, 无关键键退整串, 总长 DISTILL_ARG_CHARS — 小欧-2026-12-14"""
    raw = (tc.get("function") or {}).get("arguments")
    data = raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            data = None
    if isinstance(data, dict):
        keyed = [f"{k}={_clip_inline(data[k], DISTILL_ARG_CHARS)}"
                 for k in ("path", "file", "file_path", "cmd", "command", "query", "url")
                 if data.get(k) is not None]
        if keyed:
            return _clip_inline(", ".join(keyed), DISTILL_ARG_CHARS)
        pairs = [f"{k}={v}" for k, v in data.items() if isinstance(v, (str, int, float, bool))]
        if pairs:
            return _clip_inline(", ".join(pairs), DISTILL_ARG_CHARS)
    if isinstance(raw, str):
        return _clip_inline(raw, DISTILL_ARG_CHARS)
    return _clip_inline(json.dumps(data, ensure_ascii=False) if data is not None else "", DISTILL_ARG_CHARS)


def _result_brief(msgs: List[Dict]) -> Dict:
    """一组 tool 结果的体积/首行/错误行/成败(错误行按 _ERROR_MARKERS 取首条) — 小欧-2026-12-14"""
    text = "".join(str(m.get("content") or "") for m in msgs)
    line_list = text.splitlines()
    head = next((ln.strip() for ln in line_list if ln.strip()), "")
    err = next((ln.strip() for ln in line_list
                if any(mark in ln.casefold() for mark in _ERROR_MARKERS)), "")
    return {"chars": len(text), "lines": len(line_list) if text else 0,
            "head": head, "err": err, "ok": not err}


def _size_text(chars: int, lines: int) -> str:
    """体积文案: ≥1024 字符折 KB, 否则原字符数; 均带行数 — 小欧-2026-12-14"""
    size = f"{chars / 1024:.1f}KB" if chars >= 1024 else f"{chars}字符"
    return f"{size}/{lines}行"


def _round_digest(messages: List[Dict], unit: List[int], round_no: int) -> str:
    """一轮 FC → 一条索引文本: [FCn] 意图 | 工具(参数) → 成败 | 体积 | 首行 | 错误行 — 小欧-2026-12-14

    多调用逐行列出(最多 DISTILL_MAX_LINES 行), 其余折成 …(+N 调用);
    索引是目录卡: 保留"做过什么/成没成/错在哪", 丢正文细节。
    """
    head_msg = messages[unit[0]]
    intent = _clip_inline(head_msg.get("content") or "", DISTILL_INTENT_CHARS)
    header = f"[FC{round_no}]" + (f" 意图: {intent}" if intent else "")
    calls = [tc for tc in (head_msg.get("tool_calls") or []) if isinstance(tc, dict)]
    segs: List[str] = []
    for tc in calls[:DISTILL_MAX_LINES]:
        name = (tc.get("function") or {}).get("name") or "?"
        results = [messages[j] for j in unit
                   if messages[j].get("role") == "tool" and messages[j].get("tool_call_id") == tc.get("id")]
        if not results:
            segs.append(f"{name}({_args_brief(tc)}) → 无结果")
            continue
        brief = _result_brief(results)
        seg = f"{name}({_args_brief(tc)}) → {'成功' if brief['ok'] else '失败'} | {_size_text(brief['chars'], brief['lines'])}"
        if brief["head"]:
            seg += f" | 首: \"{_clip_inline(brief['head'], DISTILL_HEAD_CHARS)}\""
        if brief["err"] and brief["err"] != brief["head"]:
            seg += f" | 错: \"{_clip_inline(brief['err'], DISTILL_ERROR_CHARS)}\""
        segs.append(seg)
    if len(calls) > len(segs):
        segs.append(f"…(+{len(calls) - len(segs)} 调用)")
    if not segs:
        return header
    return header + " | " + segs[0] + "".join(f"\n  | {s}" for s in segs[1:])


def distill_fc_rounds(messages: List[Dict], from_round: int, to_round: int = 1,
                      *, keep_raw: bool = False) -> tuple[List[Dict], int, int]:
    """指定 FC 轮区间, 把区间内每一整轮折叠为一条索引 assistant 消息 — 小欧 2026-12-14

    适用场景: loop 远期历史只删不压时, 用接近删除的体积保留"做过什么/成没成/错在哪"的骨架;
              区间由调用方指定(如 M-N..1 = 保护区之外全部), 本函数不做"该不该蒸"的策略判断。
    使用方法: 对 conv 消息列表调用, 返回 (新列表, 释放 token 估算, 实际蒸馏轮数);
              有改动时必须用返回值覆盖原历史, 无改动时原样返回入参列表。
    输入: messages 消息列表; from_round/to_round FC 轮序号(1 基, 自最前面数, 两端可反, 越界夹取);
          keep_raw 是否把被替换整组原文存进索引消息的 `_round_raw`(默认否)。
    输出: (处理后列表, 释放 token 估算 int, 蒸馏轮数 int)。
    前置条件: 无; 只处理以 assistant(tool_calls) 开头的 FC 原子单元(fc_atomic_units 分组),
              组内总字符 < DISTILL_ROUND_MIN_CHARS 或蒸后不省 token 的轮原样跳过。
    2026-12-14 小欧: 整组原子替换(assistant 决策 + 全部 tool 结果 → 一条不带 tool_calls 的
      assistant 索引), 两端同时移除, 不产生 dangling FC 对, 无需 remove_dangling_tool_calls;
      轮号按当前列表现算, 已蒸过的轮不占号, 调用方每轮重算端点即可。 — 小欧-2026-12-14
    """
    int_from, int_to = int(from_round), int(to_round)
    lo, hi = min(int_from, int_to), max(int_from, int_to)
    units = fc_atomic_units(messages)
    rounds = [u for u in units
              if messages[u[0]].get("role") == "assistant" and messages[u[0]].get("tool_calls")]
    lo, hi = max(1, lo), min(len(rounds), hi)
    if lo > hi:
        return messages, 0, 0
    replace_at: Dict[int, Dict] = {}
    drop: Set[int] = set()
    released = 0
    for round_no in range(lo, hi + 1):
        unit = rounds[round_no - 1]
        group = [messages[j] for j in unit]
        if sum(len(str(m.get("content") or "")) for m in group) < DISTILL_ROUND_MIN_CHARS:
            continue
        index_msg: Dict = {"role": "assistant",
                           "content": _round_digest(messages, unit, round_no),
                           "_distilled": True}
        if keep_raw:
            index_msg["_round_raw"] = group
        before = sum(_message_token_cost(m) for m in group)
        after = _message_token_cost(index_msg)
        if before <= after:
            continue
        replace_at[unit[0]] = index_msg
        drop.update(unit[1:])
        released += before - after
    if not replace_at:
        return messages, 0, 0
    out: List[Dict] = []
    for i, msg in enumerate(messages):
        if i in replace_at:
            out.append(replace_at[i])
        elif i in drop:
            continue
        else:
            out.append(msg)
    return out, released, len(replace_at)
