# -*- coding: utf-8 -*-
# 编辑历史:
#   2026-08-16 小欧 新增: compaction 模块统一导出(按目录树规划)
#   2026-08-17 小健 落地: 补齐全量函数导出(触发/剪枝/摘要/切分/装配/冷却/修剪), 对齐目录树
#   2026-08-17 小健 改名: 8 函数名符其实全量同步(import 块 + __all__ + 模块能力集描述)
#   2026-08-17 小健 注释同步(常量归属迁移): "专属常量 constants.py + re-export" 描述改为指向 agent 层根 compaction_constants.py 权威定义(迁出载体避免 __init__ 重链)
#   2026-10-25 23:29 小欧 删 CompactionTrigger 导出(should_compact 死代码, 详见 trigger.py 编辑历史); __all__ 同步去 "CompactionTrigger"
#   2026-10-31 小欧 导出 shrink_to_budget(阶梯循环收缩到 token 预算, 原 start_step 内联四段迁入 assembler) — 小欧-2026-10-31
#   2026-10-31 小欧 导出 truncate_tool_call_args(shrink_to_budget 第3级: 截 assistant 工具参数保首) — 小欧-2026-10-31
#   2026-10-31 小欧 整改: truncate_tool_call_args 导入源由 assembler 改为 split_turn(迁至原语所在模块),
#     导出名/__all__ 不变, 消费方零改动 — 小欧-2026-10-31
#   2026-12-12 小欧 删除 SUMMARY_TEMPLATE 再导出(无消费方, 模板真源在 summary_prompt)
#   2026-12-12 小欧 整改: 六个【备用函数】取消统一导出(本体保留在各子模块, 按子模块路径备用, 防误当公共 API 接线) — 小欧-2026-12-12
#   2026-12-14 小欧 - 摘要函数公开化改名同步: generate_anchored_summary→generate_summary_from_entire_history, generate_chunked_summary→generate_merged_incremental_summary; 新增导出 validate_summary_or_return_empty/estimate_summary_fed_messages_tokens (名副其实, 逻辑不变)
#   2026-12-14 小欧 - 撤销上行新增的 validate/estimate 统一导出 (全仓零包级消费者, 按子模块路径调用即可, 与六备用件取消统一导出收紧口径一致; 函数本体仍公开于 summary 子模块)
#   2026-12-14 小欧 - 剪枝函数改名同步: use_tool_observation→truncate_tool_results_to_observation_segment (备用件仍不导出, 不改入参浅拷贝与末标记截断另见 prune 头)
#   2026-12-14 小欧 - 函数名改回 use_tool_observation (北京老陈定, 备用件仍不导出, 行为不变)
#   2026-12-14 小欧 - 三审整改: 模块能力集补列 normalize_persisted_messages 与 summary 三个子模块路径函数(validate/estimate/remove_leading 不统一导出口径不变, 仅清单对齐实际落点) — 小欧-2026-12-14
#   2026-12-15 小欧 - 新增统一导出 register_final_compaction(final 压缩登记入口, final_summary 子模块; 判定/拼装仍按子模块路径)
#   2026-12-15 小欧 - 补导出 execute_final_compaction; 登记入口调用方改 react_loop._finalize_cycle — 小欧-2026-12-15
#   2026-12-15 小欧 - 二次核查: 登记调用方改回 agent_runner 终态落库成功后单点(收尾登记异步拼装缺末步与最终答复); prune 两函数已接 final 两级 feed 不再是备用 — 小欧-2026-12-15
#   2026-12-15 小欧 - 整改: __all__ 内 register_final_compaction 注释订正为终态落库成功后单点(原误指 react_loop 收尾) — 小欧-2026-12-15
#   2026-12-15 小欧 - 注释清理: 删除编辑历史与注释中的文档号/章节号/问题编号/会审标记, 保留全部技术事实与历史条目, 最新一条置于板块最下 — 小欧-2026-12-15
#   2026-12-15 小欧 - 新增同步前置 prepare_final_compaction_outcome(按子模块路径调用不统一导出, 调用方唯一为 agent_runner 落库后登记前); 登记签名收前置结果, execute 只剩生成与写回
#   2026-12-16 小欧 - 清理 5 个零生产调用备用函数(should_compact_now/use_tool_summary/split_history_window/get_new_messages_since/inject_compressed_summary), 模块能力集现行描述同步; distill_fc_rounds 作为 final 选型否决但留用的轮级蒸馏能力保留 — 小欧-2026-12-16
"""compaction 压缩/裁剪模块 — 统一导出 — 小欧 2026-08-16 / 小健 2026-08-17

模块能力集(目录树 + 归并总览):
  - 触发判定: trigger.py      CompactionCooldown(动态窗口触发判定在 message_builder._trim_signal, 本模块只管冷却)
  - 剪枝压缩: prune.py        clear_tool_outputs / compress_long_tool_output / prune_tool_output_keeping_tail(摘要降本, 已接入)(use_tool_observation / keep_valuable_messages 已接 final 三步 feed 经 final_summary 子模块路径调用, 不统一导出; distill_fc_rounds 轮级蒸馏为 final 选型否决的保留能力, 未接线不导出)
  - 语义摘要: summary.py      generate_summary_from_entire_history(整段历史一次压缩, 唯一接入主链路) / generate_merged_incremental_summary(增量并入旧摘要, 降本变体) / validate_summary_or_return_empty / estimate_summary_fed_messages_tokens / remove_leading_summary_source_labels(后三者子模块路径调用, 不统一导出)
  - Final压缩: final_summary.py register_final_compaction / execute_final_compaction(final 后异步压增量写回本任务行成锚点, 已接入 agent_runner 终态落库成功后登记; prepare_final_compaction_outcome / should_final_compact / assemble_final_delta 按子模块路径调用不统一导出) — 小欧-2026-12-15
  - 固定模板: summary_prompt  不再统一导出(模板真源在 summary_prompt 子模块, 2026-12-12 小欧订正) — 小欧-2026-12-12
  - 保尾切分: split_turn.py   preserve_recent_budget / find_tail_start / truncate_oversized_message
                              / truncate_tool_call_args(第3级: 截工具参数保首)
  - 装配修剪: assembler.py    remove_dangling_tool_calls / shrink_to_budget(阶梯循环收缩到预算) / normalize_persisted_messages(持久化归一, 子模块路径调用不统一导出)
  - 专属常量: 见 ../compaction_constants.py(agent 层根, 压缩裁剪核心阈值权威定义; 迁出载体避免 __init__ 重链) — 小健 2026-08-17
"""
from app.services.agent.compaction.assembler import (
    remove_dangling_tool_calls,
    shrink_to_budget,
)
from app.services.agent.compaction.final_summary import (
    execute_final_compaction,  # 2026-12-15 小欧 - final 编排执行主口
    register_final_compaction,  # 2026-12-15 小欧 - final 压缩登记入口
)
from app.services.agent.compaction.prune import (
    clear_tool_outputs,
    compress_long_tool_output,
    prune_tool_output_keeping_tail,
)
from app.services.agent.compaction.split_turn import (
    find_tail_start,
    preserve_recent_budget,
    truncate_oversized_message,
    truncate_tool_call_args,
)
from app.services.agent.compaction.summary import (
    generate_merged_incremental_summary,
    generate_summary_from_entire_history,
)
from app.services.agent.compaction.trigger import (  # 2026-12-12 小欧 - 删除 SUMMARY_TEMPLATE 再导出(无消费方, 模板真源在 summary_prompt)
    CompactionCooldown,
)

__all__ = [
    # 触发判定
    "CompactionCooldown",
    # 剪枝压缩
    "clear_tool_outputs",
    "compress_long_tool_output",
    "prune_tool_output_keeping_tail",  # 2026-10-07 小欧 - 摘要降本策略(保尾保留+旧轮清零), 已接入 start_step — 小欧-2026-10-07
    # 语义摘要
    "generate_summary_from_entire_history",
    "generate_merged_incremental_summary",
    "register_final_compaction",  # 2026-12-15 小欧 - final 压缩登记入口(agent_runner 终态落库成功后单点)
    "execute_final_compaction",  # 2026-12-15 小欧 - final 编排执行主口
    # 保尾切分
    "preserve_recent_budget",
    "find_tail_start",
    "truncate_oversized_message",
    # 装配修剪
    "remove_dangling_tool_calls",
    "shrink_to_budget",   # 2026-10-31 小欧 - 阶梯循环收缩到 token 预算(start 压缩前清洗), 已接入 start_step
    "truncate_tool_call_args",  # 2026-10-31 小欧 - 第3级: 截 assistant 工具参数保首(单轮巨参数)
]
