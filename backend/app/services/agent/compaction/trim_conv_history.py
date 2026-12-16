# -*- coding: utf-8 -*-
# 编辑历史:
#   2026-12-12 小欧 新增: 自 message_builder.trim_history 抽出纯列表手术(循环删最旧工具轮至
#                  出口预算内), 编排(信号/冷却/标志位/日志)仍留 MessageBuilder; 行为不变 — 小欧-2026-12-12
#   2026-12-12 小欧 修复: user+最终答复成对判定改扫整段任务(含保护区), 原仅扫队列在答复/后续轮
#                  落入保护区时误删 user, 留有答无问 — 小欧-2026-12-12
#   2026-12-16 小欧 - trim_history 增 progressive 开关与三级渐进块(切详情+截参数→压content→价值丢轮), 达标用头部+队列判定、保护区不计入, 反空转; 默认 True, 传 False 回退纯最旧删除 — 小欧-2026-12-16
"""compaction.trim_conv_history — loop 裁剪的纯列表手术(无状态, 不读信号/不写标志位) — 小欧 2026-12-12

职责(单一职责):
  给定消息列表 + 出口预算 + 保护轮数, 先对保护轮外的队列做三级渐进处理(切详情截参数→压
  content→价值丢轮), 再循环删除最旧的工具轮, 直到达标或队列里没有可删的工具轮。
  返回新列表与"是否发生裁剪"。

轮的定义(北京老陈 2026-12-12 确认):
  层级: 任务轮 ⊃ 工具轮。
  - 任务轮 = 自一条 user 消息起至下一条 user 消息前的整段; 一个任务轮里含很多工具轮;
  - 工具轮 = 一次 loop = assistant(tool_calls) + 其全部 tool 结果;
  - loop 阶段历史的任务轮数量有三种情形(北京老陈 2026-12-12 订正):
      (1) 非 link 任务: 无注入历史, 只有当前任务轮;
      (2) start 压缩成功: conv = system + 摘要 + 最近尾轮, 无多任务完整历史;
      (3) 无摘要进入 loop(未触发压缩/开关关/失败回退): 注入的多任务 conv 原样进 loop, 多任务轮存在。
  本函数的保护与删除都按工具轮计, 任务(user)消息不参与轮数; 情形 (3) 下删轮跨任务删除。

不做的事(SRP):
  - 不判断"要不要裁"(信号计算归 MessageBuilder._trim_signal);
  - 不守冷却、不写 _trimmed_this_round 等标志位、不打业务日志(归 MessageBuilder.trim_history);
  - 不读配置(出口预算与保护轮数由调用方解析后传入)。
"""
from typing import Dict, List, Tuple

from app.services.agent.agent_utils import CHARS_PER_TOKEN
from app.services.agent.compaction.assembler import remove_dangling_tool_calls
from app.services.agent.compaction.prune import (
    compress_long_tool_output,
    keep_valuable_messages,
    use_tool_observation,
)
from app.services.agent.compaction.split_turn import (
    count_system_prefix,
    find_recent_rounds_start,
    truncate_oversized_message,
    truncate_tool_call_args,
)
from app.services.agent.compaction_constants import TOOL_SUMMARY_HEAD_CHARS
from app.services.agent.message_builder import MessageBuilder


def estimate_tokens(messages: List[Dict]) -> int:
    """体积估算(与裁剪判定同一把尺, DRY): 委托 MessageBuilder._estimate_tokens。"""
    return MessageBuilder._estimate_tokens(messages)


def trim_history(messages: List[Dict], exit_budget: int,
                 keep_recent_rounds: int, trim_base_limit: int,
                 *, progressive: bool = True) -> Tuple[List[Dict], bool]:
    """循环删除最旧工具轮直到不高于出口预算, 保护区不动 — 小欧 2026-12-12

    适用场景: loop 裁剪的真删动作(由 MessageBuilder.trim_history 在信号触发且冷却放行后调用)。
    使用方法: 传当前历史 + 出口预算 + 保护轮数, 返回 (处理后的新列表, 是否发生裁剪)。
    输入: messages 消息列表; exit_budget 出口预算 token 数(调用方按 min(触发阈值, 队列预算) 解析);
          keep_recent_rounds 最近 N 个 FC 工具轮的硬保护轮数;
          trim_base_limit 预算基准 token 数(粗估超过即真溢窗, 此时保护区再大也必须裁队列防 400);
          progressive 是否先走三级渐进(默认 True; False 回退纯最旧删除)。
    输出: (新列表, did_trim); did_trim=False 表示原样保留(调用方可保留原历史且不复位冷却)。
    前置条件: 无; 空列表直接返回 ([], False)。
    渐进(默认 True, 守卫之后): 队列依次①切详情+截参数(不丢轮)②压 content(不丢轮)
      ③价值丢轮, 每级用"头部+该级队列 ≤ 出口"判达标(保护区不计入), 有进展才接受;
      仍未达标再进④最旧删除循环。
    边界:
      - 头部连续 system 恒保留;
      - 保护区(最近 N 个 FC 工具轮)在循环外算一次, 循环内不重算;
      - 头部+保护区已超出口时不裁(删光队列也到不了出口, 防把队列删空);
      - 每趟必须消息条数严格减少才继续, 切不动即停, 不会死循环;
      - 工具轮删光后保留该任务的 user+最终答复(response)这一对(北京老陈 2026-12-12 定);
        无最终答复(中途中止)则连 user 同删, 防有问无答; 插话同理;
      - 超长单条先截断(truncate_oversized_message), 截断副本带 _raw/_truncated 标记。
    """
    if not messages:
        return messages, False
    working = truncate_oversized_message(messages)
    system_count = count_system_prefix(working)
    protected_start = find_recent_rounds_start(working, keep_recent_rounds)
    protected = working[protected_start:]
    # 守卫(仅未溢窗): 头部+保护区已超出口时, 删光队列也到不了出口 → 不裁, 保留原历史。
    # 真溢窗(粗估已超预算基准)例外: 必须继续裁队列防 400, 队列整体让位保保护区。
    if (estimate_tokens(working[:system_count] + protected) > exit_budget
            and estimate_tokens(working) <= trim_base_limit):
        return messages, False
    did_trim = False
    if progressive:
        # 队列 = system 之后至保护区之前; 三级都只动队列, 头部不动、保护区不动 — 小欧-2026-12-16
        q = working[system_count:len(working) - len(protected)]
        head_tokens = estimate_tokens(working[:system_count])   # 头部计入判定, 保护区不计入
        rel2 = 0
        # ① 切详情 + 截参数(都不丢轮)
        q1, rel1 = use_tool_observation(q)
        q1 = truncate_tool_call_args(q1)
        settled = False
        if head_tokens + estimate_tokens(q1) <= exit_budget:
            working, did_trim = working[:system_count] + q1 + protected, True
            settled = True   # ①达标即停, 不进④ — 小欧-2026-12-16
        else:
            # ② 压 content(in_place=False + 忽略①置的 _compressed)
            q2, rel2 = compress_long_tool_output(
                q1, min_release=0,
                protect_tokens=int((TOOL_SUMMARY_HEAD_CHARS + 20) / CHARS_PER_TOKEN),
                in_place=False, ignore_compressed=True)
            if head_tokens + estimate_tokens(q2) <= exit_budget:
                working, did_trim = working[:system_count] + q2 + protected, True
                settled = True   # ②达标即停, 不进④ — 小欧-2026-12-16
            else:
                # ③ 价值丢轮(budget=出口−头部, 保护区不计入, 统一尺)
                queue_budget = exit_budget - head_tokens
                if queue_budget > 0:
                    q3 = keep_valuable_messages(
                        q2, queue_budget, MessageBuilder._estimate_tokens)
                    if len(q3) < len(q2) or estimate_tokens(q3) < estimate_tokens(q2):
                        working, did_trim = working[:system_count] + q3 + protected, True   # 有进展才接受
        try:
            from app.logger import logger
            logger.info(f"[trim] 渐进: 切详情/截参数释放{rel1}tok, 压content释放{rel2}tok, "
                        f"头部{head_tokens}tok/出口{exit_budget}tok")
        except Exception:
            pass
        if settled:
            return working, did_trim
    # ④ 以下为现行最旧删除循环(原样保留, 作用对象为上面的 working)
    while True:
        queue = working[system_count:len(working) - len(protected)]
        # 一趟裁剪 = 删掉队列里最旧的一个工具轮(assistant(tool_calls)+其 tool 结果)。
        step_start = None
        for idx, m in enumerate(queue):
            if m.get("role") == "assistant" and m.get("tool_calls"):
                step_start = idx
                break
        if step_start is None:
            break  # 队列里没有工具轮可删。
        step_end = step_start + 1
        while step_end < len(queue) and queue[step_end].get("role") == "tool":
            step_end += 1
        # 工具轮删光后: 该任务有最终答复(无 tool_calls 的 assistant)则保留 user+答复成对;
        # 无最终答复(中途中止)则连 user 同删, 防有问无答; 其余 user 不碰 — 小欧-2026-12-12
        # 判定须扫整段任务(含保护区): 最终答复/后续工具轮落在保护区时, 队列内看似"删光"实为任务
        # 仍在继续, 此时删 user 会留下有答无问的悬空答复 — 小欧-2026-12-12
        task_start = step_start
        while task_start > 0 and queue[task_start].get("role") != "user":
            task_start -= 1
        if queue[task_start].get("role") == "user":
            seg_start_abs = system_count + step_start
            seg_end_abs = seg_start_abs + 1
            while seg_end_abs < len(working) and working[seg_end_abs].get("role") != "user":
                seg_end_abs += 1
            more_rounds = any(working[i].get("role") == "assistant" and working[i].get("tool_calls")
                              for i in range(seg_start_abs + 1, seg_end_abs))
            has_final = any(working[i].get("role") == "assistant" and not working[i].get("tool_calls")
                            for i in range(system_count + step_end, seg_end_abs))
            if not more_rounds and not has_final:
                step_start = task_start
        candidate = (working[:system_count + step_start]
                     + working[system_count + step_end:])
        candidate = remove_dangling_tool_calls(candidate)
        if len(candidate) < 2 or len(candidate) >= len(working):
            break  # 无进展: 停止, 防空转。
        working = candidate
        did_trim = True
        # 裁完才算剩余并比出口: 高于出口就回循环头再删一轮。
        if estimate_tokens(working) <= exit_budget:
            break
    return working, did_trim
