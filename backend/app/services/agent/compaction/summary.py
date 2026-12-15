# -*- coding: utf-8 -*-
# 编辑历史:
#   2026-08-16 小欧 新增: C4 锚定摘要引擎(一次 LLM, 喂截断输出, 原库完整)
#   2026-08-17 小健 修正: 原伪代码 `call_llm_with_fallback(agent=llm_client,...)` 参数错、`str(getattr(data,...))`
#                       取不到文本。真实协议(llm_stream.py:265)为 async generator 产 ("response", resp) tuple,
#                       文本在 resp["content"]; 首参是 agent 对象(含 .llm_client)。按真实协议重写。
#   2026-08-17 小健 新增: generate_chunked_summary + _extract_response_content(C4 降本变体, 复用统一提取)
#   2026-08-17 小健 补全: 各函数 docstring 补全适用场景/使用方法/前置条件/输入输出(043ed9c54)
#   2026-08-17 小健 常量归属迁移(北京老陈驱动): 压缩/裁剪常量权威迁至 agent 层根 compaction_constants.py, 本模块导入路径由 compaction.compaction_constants 改为 app.services.agent.compaction_constants
#   2026-08-17 小健 注释纠偏(北京老陈 2026-08-17): 前置条件去掉「须放开 R4(COMPACTION_ENABLED=True)」表述——开关仅限 start 超窗判定使用, 本摘要函数由 react_cycle._compact_injected_history 在超窗判定后 await 调用
#   2026-09-06 小欧 路径2-5E(文档落码): _extract_response_content 判别由 ("response",dict) tuple 改
#                 StreamChunk.payload 单协议(与 react_step 同款); docstring 同步"真实协议"描述 — 小欧-2026-09-06
# 2026-09-23 小欧 compaction配置化: 两摘要函数 tool 截断读 tuning.compaction.summary_feed_max_chars 兜底 SUMMARY_FEED_MAX_CHARS
# 2026-10-07 北京老陈 新增 _SUMMARY_TAIL_USER 收尾指令: 注入历史末条是 assistant, 摘要 feed 以 assistant
#   收尾构成半截对话 → 模型按对话补全续写而非汇总(实测六段命中率 16%); 末条补 user 请求后 6/6=100%。
#   两摘要函数均适用(generate_chunked_summary 同理)。
# 2026-10-10 小欧 摘要只取 type=="answer": error 的 content 是错误文案, 收下会让上层拿它顶替历史注入、历史全丢。
# 2026-10-12 小欧 新增 _valid_summary_or_empty 单函数校验(北京老陈令): 长度下限+六段齐全+拒绝开头+压缩比,
#   任一不过返空串走零退化; 两摘要函数共用, 不改流程 — 小欧-2026-10-12
# 2026-10-20 15:45 小欧 北京老陈令: 私有 _extract_response_content 升格为公用函数 call_llm_text_task(纯改名不改逻辑),
#   供 fetchpage prompt 提取等工具场景复用 — 通道(callTextForTask 适配钩子 + call_llm_with_fallback 兜底)不变,
#   任何 provider/model 通用; 两摘要函数调用点同步更名, 零行为变化
# 2026-10-20 16:2x 小欧 北京老陈裁定: 通用纯文本调用寄宿压缩摘要引擎不合SRP, call_llm_text_task 函数体
#   原样迁至 app/services/agent/llm_call.py(全系统"发起LLM调用"唯一入口层), 本模块改顶部薄引用,
#   两摘要函数调用点代码零变化(名字同名直用); 文档: FUNCTIONS.md 登记同步迁移
# 2026-10-25 小欧 段标记校验放宽(北京老陈令): Agents-A1 用 ## 段名 格式(无冒号), 原 "段名:" 子串匹配
#   失败致摘要被误弃→零退化回退原历史超窗→上游400; 改双重校验: ①段名去冒号子串匹配 ②正则容忍 ##/段名:/**段名:**
#   三种形式; 六段全中即过 — 小欧-2026-10-25
# 2026-10-26 小沈 - _SUMMARY_SECTIONS 段名同步(与 summary_prompt.py 模板同源): Critical Context→Important Details, 删 Next Steps, 增 Summary, Progress 保留; 段名变更必同步此处, 否则校验恒判"缺段标记"→摘要被弃→压缩失效 — 小沈-2026-10-26
# 2026-10-27 小欧 - 方案B: 往次摘要改为 assistant 消息注入(去 system 拼接); previousSummary 标签废弃, 与 summary_prompt.py 文案统一
# 2026-10-27 小欧 - _SUMMARY_TAIL_USER 文案润色: "以上"改"以下"并收紧表述, 与历史数据实际位置一致
# 2026-10-31 小欧 - 新增 _build_feed + estimate_feed_tokens: 原截断循环在两个摘要函数各写一份,
#   收口为单一截断口径; 门限判定改用它估"实际喂进去的体积"(tool content 按 feed_max 截断后),
#   治"拿未截断原文估→tool-heavy 历史虚报→误触发白裁旧轮" — 小欧-2026-10-31
# 2026-10-31 小欧 - estimate_feed_tokens docstring 声明"不含 SUMMARY_TEMPLATE/_SUMMARY_TAIL_USER 固定开销", 算法未动。— 小欧-2026-10-31
# 2026-11-01 小欧 - 七段重构(北京老陈亲定, 与 summary_prompt.py 同源): _SUMMARY_SECTIONS 改七段
#   (Goal→Previous Task Goal, Key Decisions→Task Plan and Decisions, 新增 Important Context 段, 顺序随模板定音);
#   _SUMMARY_TAIL_USER 文案「六段」→「七段」(语言保持中文不动, 10-07 实测背景在案) — 小欧-2026-11-01
# 2026-11-03 小欧 - log_and_print 增 level 参数: 摘要结构校验未过(丢弃用原历史)显式传 level="WARNING" — 小欧-2026-11-03
# 2026-12-01 opencode - 两摘要函数调用 call_llm_text_task 显式传 notice_kind="summarizing": 重试通知解耦后仅摘要需可见重试
# 2026-12-11 小欧 - 模板外置接入: 尾句/段清单/段正则改由 summary_prompt 加载结果驱动(_SUMMARY_SECTIONS 降为兜底),
#   加尾条角色断言; 旧摘要不重校验, 只管新生成摘要 — 小欧-2026-12-11
# 2026-12-11 小欧 - 整改: 收尾指令改用 summary_prompt.SUMMARY_TAIL_USER 单源, 删除本模块重复常量
#   与死 fallback(spec.tail_user 恒非空) — 小欧-2026-12-11
# 2026-12-11 小欧 - 整改: 删除恒真 _assert_tail_role; 同次生成校验透传同一 spec 快照(防中途改文件新旧清单错位) — 小欧-2026-12-11
# 2026-12-12 小欧 - _sections_complete 的 spec 改必填(删默认重载分支): 类型层锁死与模板同一快照比较, 禁双快照漂移 — 小欧-2026-12-12
# 2026-12-12 小欧 - loop 模板配置/打包已备但运行时未接入: 双入口仍共用 start 模板取数, loop 接入待后续指令 — 小欧-2026-12-12
# 2026-12-14 小欧 - 公开化改名: generate_anchored_summary→generate_summary_from_entire_history, generate_chunked_summary→generate_merged_incremental_summary, estimate_feed_tokens→estimate_summary_fed_messages_tokens
# 2026-12-14 小欧 - 公开化改名续: _valid_summary_or_empty→validate_summary_or_return_empty, _build_feed→_build_summary_request_messages, _sections_complete→_summary_has_all_sections, 变量改名 (逻辑不变, 调用方同步改)
# 2026-12-14 小欧 - remove_leading_summary_source_labels 自 assembler 迁入 (摘要文本归一归本引擎域, 逻辑不变, 调用方同步改)
# 2026-12-14 小欧 - 三审整改: validate 的 template_spec 改必填关键字参(删 None 缺省陷阱, 与 _summary_has_all_sections 必填同源, 调用方同步改名参); 往次摘要注入改走 SUMMARY_PREFIX_PREVIOUS 常量(原硬编码字面量); 两生成函数 docstring 旧域 react_cycle 改现行 start_step — 小欧-2026-12-14
# 2026-12-15 小欧 - spec链整改: template_spec 补类型注解, 两生成函数共用 feed 公共构造, 校验留痕改标准 logger, 空段清单判不齐全 — 小欧-2026-12-15
# 2026-12-15 小欧 - 注释准确性整改: 段标记收口注释改可变段数表述(原写死七段), 校验只按一级段名清单的口径在 _summary_has_all_sections docstring 写明 — 小欧-2026-12-15
# 2026-12-15 小欧 - feed 出口剥离内部键: _build_summary_request_messages 剔除下划线前缀键后构造请求, 原消息不改 — 小欧-2026-12-15
# 2026-12-15 小欧 - 段落回退改行首约束、content 空值归一空串、source_char_count 计入工具参数长度 (三处单点修正, 两生成路共用同受益)
"""compaction.summary — 整段历史摘要生成 + 增量消息并入旧摘要生成 — 小欧 2026-08-16 / 小健 2026-08-17

职责(单一职责): 本文件仅承载「摘要生成与校验」(调 LLM, 产出摘要文本, 不破坏原库)。
         触发/剪枝/装配/切分分别在 trigger.py / prune.py / assembler.py / split_turn.py。
"""
import re
from typing import Dict, List, Optional

from app.config import (
    get_config,  # 小欧 2026-09-23 compaction配置化读 tuning.compaction.summary_feed_max_chars
)
from app.logger import (
    logger,  # 标准 logger 留痕(与 final 全链路同一出口, 禁 log_print) — 小欧-2026-12-15
)
from app.services.agent.compaction.summary_prompt import (
    SummaryTemplateSpec,  # 类型单源(模板快照 dataclass) — 小欧-2026-12-15
)
from app.services.agent.compaction_constants import (
    SUMMARY_MIN_CHARS,
    SUMMARY_PREFIX_CURRENT,
    SUMMARY_PREFIX_PREVIOUS,
    SUMMARY_TOOL_CONTENT_MAX_CHARS,
)
from app.services.agent.llm_call import (
    call_llm_text_task,  # 2026-10-20 16:2x 小欧 通用纯文本调用迁至 llm_call(SRP归位, 北京老陈裁定), 本模块改薄引用
)

# 收尾指令单源: template_spec.tail_user(来自 summary_prompt 模板 %%TAIL%% 之下, 缺省为内建同值) — 小欧-2026-12-11


# 段标记已收口到 summary_prompt: 段清单/段正则由模板加载结果(template_spec)运行时提供(段数由模板定义, 本模块不写死), 本模块不持有副本 — 小欧-2026-12-15
# 2026-10-12~2026-11-01 的段名演进史见 summary_prompt.py 头部; 2026-12-11 小欧 删本地 _SUMMARY_SECTIONS 死副本(单源) — 小欧-2026-12-11
_REFUSAL_PREFIXES = ("抱歉", "对不起", "很抱歉")


def _summary_has_all_sections(text: str, template_spec: SummaryTemplateSpec) -> bool:
    """摘要一级段标记是否齐全(段清单/正则来自模板加载结果) — 2026-10-25 小欧 双重校验; 只核一级段名, 二级子项不参与校验

    方法1(正则): 精确匹配段名, 容忍 ## 段名 / 段名: / **段名:** 三种形式;
    方法2(行首): 正则未全中时退化为段名行首出现校验(可带 #/-/行首前缀), 段名须在行首齐全才算过; 正文散文内罗列段名不算齐全。
    任一方法找全段名清单即通过。"""
    sections = template_spec.sections
    if not sections:
        return False  # 空段清单永不判齐全(防空清单的 all() 恒真放行任意文本) — 小欧-2026-12-15
    found = {m.group(1).lower() for m in template_spec.section_re.finditer(text)}
    if found == {s.lower() for s in sections}:
        return True
    return all(re.search(rf"(?m)^[\s#*>\-]*{re.escape(s)}\b", text, re.I) for s in sections)


def remove_leading_summary_source_labels(text: str) -> str:
    """删掉摘要正文开头的来源标签(可多层), 返回纯正文 — 自 start_step 迁入, 2026-12-14 改名公开并迁入本模块

    摘要落库时带来源标签("[本次摘要]: "), 读回锚点后再标"[往次摘要]: "就成了双层标签
    (实测 "[往次摘要]: [本次摘要]: 正文"), 且该串还作为"已有摘要"喂给下一次压缩的 LLM。
    标签是给人和日志看的装饰, 不属于正文, 故读写两侧统一过本函数归一。
    """
    if not text:
        return text
    changed = True
    while changed:
        changed = False
        for prefix_text in (SUMMARY_PREFIX_PREVIOUS, SUMMARY_PREFIX_CURRENT):
            if text.startswith(prefix_text):
                text = text[len(prefix_text):]
                changed = True
    return text


def validate_summary_or_return_empty(text: str, source_char_count: int = 0, *, template_spec: SummaryTemplateSpec) -> str:
    """摘要结构校验（单函数，两摘要函数共用）— 小欧 2026-10-12; 2026-12-14 公开化改名(原 _valid_summary_or_empty)

    任一不过返空串，调用方走现有零退化路径（装配原历史），不改流程：
    ①长度下限（太短必是垃圾）；②段标记齐全（正则+行首双重, 容忍 ##/段名:/**段名:** 变体）；
    ③拒绝话术开头（只认开头，避正文误伤）；④不比原文长（没压反而胀）。
    """
    stripped_text = (text or "").strip()
    reason = ""
    minimum_chars = int(get_config().get('tuning.compaction.summary_min_chars', SUMMARY_MIN_CHARS))
    if not stripped_text:
        reason = "空响应"
    elif len(stripped_text) < minimum_chars:
        reason = f"过短({len(stripped_text)}字<{minimum_chars}字)"
    elif not _summary_has_all_sections(stripped_text, template_spec):
        reason = "缺段标记"
    elif stripped_text.startswith(_REFUSAL_PREFIXES):
        reason = "拒绝话术开头"
    elif source_char_count > 0 and len(stripped_text) >= source_char_count:
        reason = f"未压缩({len(stripped_text)}字>=原文{source_char_count}字)"
    if reason:
        logger.warning(f"[compaction.summary] 摘要结构校验未过({reason})，丢弃用原历史")
        return ""
    return stripped_text


def _build_summary_request_messages(messages: List[Dict], tool_content_max_chars: int) -> List[Dict]:
    """按「喂摘要 LLM」的截断口径复制消息: 仅 tool 的 content 截到 tool_content_max_chars — 小欧 2026-10-31; 2026-12-14 改名(原 _build_feed)

    适用场景: 两个摘要函数构造请求消息 + estimate_summary_fed_messages_tokens 估请求体积, 三处同一截断口径。
    使用方法: 传消息列表 + 单条 tool 截断上限, 返回新列表(元素浅拷贝, 不改入参)。
    输入: messages 消息列表; tool_content_max_chars 单条 tool content 的字符上限。
    输出: List[Dict] —— tool 的 content 截断, 其余角色 content 归一为 str(空值→空串); 内部标记键(下划线前缀)一律剥离不进 feed, 原消息不改。
    关联逻辑: 原截断循环在两个摘要函数各写一份(同规则),
      现收口此处(DRY); 门限判定必须同口径, 否则原文估大→误判超窗→白裁早段轮次。
      剥离口径与运行时 prepare_messages_for_llm 一致(_raw/_compressed 等只留内部列表, 不上 wire) — 小欧 2026-12-15
    """
    out: List[Dict] = []
    for msg in messages:
        _raw_content = msg.get("content", "")
        content_text = "" if _raw_content is None else str(_raw_content)
        if msg.get("role") == "tool":
            content_text = content_text[:tool_content_max_chars]
        out.append({k: v for k, v in msg.items() if not k.startswith("_")})
        out[-1]["content"] = content_text
    return out


def estimate_summary_fed_messages_tokens(messages: List[Dict],
                                         tool_content_max_chars: Optional[int] = None) -> int:
    """摘要请求中喂入消息部分的 token 估算: 按喂 LLM 的截断口径估算 — 小欧 2026-10-31; 2026-12-14 改名(原 estimate_feed_tokens)

    适用场景: start 两条压缩路径进入阶梯裁剪前的门限判定(替代"拿未截断原文估"的旧口径)。
    使用方法: 传消息列表, 返回该列表喂给摘要 LLM 时的 token 估算。
    输入: messages 消息列表; tool_content_max_chars 缺省读 tuning.compaction.summary_feed_max_chars。
    输出: int —— _build_summary_request_messages 后的 token 估算(复用 MessageBuilder._estimate_tokens 单点)。
    前置条件: 无。
    口径边界: 只估喂入消息部分, 不含模板正文/尾指令固定开销(保守偏差, 判定略偏低→略晚触发)。 — 小欧-2026-10-31
    关联逻辑: 与 generate_* 的构造口径同源; tool 输出占历史体积九成以上(实测 93.86%),
      原文估会远超喂入体积, 用原文做门限必虚报 → 误触发 → 白丢早段轮次。
    """
    from app.services.agent.message_builder import MessageBuilder  # 局部 import 防循环
    if tool_content_max_chars is None:
        tool_content_max_chars = int(get_config().get('tuning.compaction.summary_feed_max_chars',
                                                      SUMMARY_TOOL_CONTENT_MAX_CHARS))
    return MessageBuilder._estimate_tokens(_build_summary_request_messages(messages, tool_content_max_chars))


def _build_summary_feed(messages: List[Dict], previous_summary: Optional[str], *, template_spec: SummaryTemplateSpec):
    """摘要请求公共构造(两生成函数共用): system 模板 + 往次摘要(有才加) + 截断后消息 + user 尾句, 返回 (feed, 源文本总长)"""
    tool_content_max_chars = int(get_config().get('tuning.compaction.summary_feed_max_chars', SUMMARY_TOOL_CONTENT_MAX_CHARS))
    feed: List[Dict] = [{"role": "system", "content": template_spec.template}]
    source_char_count = sum(
        len(str(m.get("content") or ""))
        + sum(len(str((tc.get("function") or {}).get("arguments") or "")) for tc in (m.get("tool_calls") or []) if isinstance(tc, dict))
        for m in messages
    )
    if previous_summary:
        feed.append({"role": "assistant", "content": f"{SUMMARY_PREFIX_PREVIOUS}{previous_summary}"})
        source_char_count += len(previous_summary)
    feed += _build_summary_request_messages(messages, tool_content_max_chars)
    feed.append({"role": "user", "content": template_spec.tail_user})
    return feed, source_char_count


async def generate_summary_from_entire_history(llm_agent, messages: List[Dict], *, template_spec: SummaryTemplateSpec) -> str:
    """一次 LLM 调用产出整段历史摘要 — 小欧 2026-08-16

    适用场景: 整段历史一次压缩成摘要(当前唯一接入主链路); 长任务跨多轮/续聊需保决策链, 且已放开 R4 零 LLM 原则。
    使用方法: 由 start_step._compact_injected_history await 调用(传 agent + 对话历史); 也可独立对任意消息列表调用。 — 小欧-2026-12-14 三审整改订正旧域称
    输入: llm_agent Agent 对象(须含 .llm_client, 用于发起流式调用); messages 对话消息列表。
    输出: str 摘要文本(模板段落 Markdown); 为空表示未产出(上层原样保留历史, 零退化)。
    前置条件: 由 start_step._compact_injected_history await 调用(仅在 start 超窗判定后), 不放宽安全门; — 小欧-2026-12-14 三审整改订正旧域称
              tools=None 走 Text 模式不触发工具; 首参必须是 agent 对象而非 llm_client
    """
    summary_request_messages, source_char_count = _build_summary_feed(messages, None, template_spec=template_spec)
    return validate_summary_or_return_empty(await call_llm_text_task(llm_agent, summary_request_messages, notice_kind="summarizing"), source_char_count, template_spec=template_spec)


async def generate_merged_incremental_summary(llm_agent, delta_messages: List[Dict],
                                              previous_summary: Optional[str] = None, *, template_spec: SummaryTemplateSpec) -> str:
    """只把增量消息喂 LLM, 与 [往次摘要] 合并成新摘要 — 小欧 2026-08-16; 2026-12-14 改名(原 generate_chunked_summary, 实际不分块)

    适用场景: 降本变体(备选); 长任务且会多次压缩时, 只摘要"增量消息"避免全量重算, 成本随压缩次数线性。
    使用方法: 传 llm_agent + 增量消息列表 + 可选上一轮摘要, await 返回摘要文本。
    输入: llm_agent Agent 对象(含 .llm_client); delta_messages 增量消息列表(锚点之后的新轮次);
          previous_summary 可选上一轮摘要。
    输出: str 增量合并后的摘要文本。
    前置条件: 同 generate_summary_from_entire_history(须放开 R4、首参 agent 对象); 与全量摘要区别仅在不重喂全量历史,
          只喂 delta_messages(tool 输出截断 2000) + [往次摘要]。
    """
    summary_request_messages, source_char_count = _build_summary_feed(delta_messages, previous_summary, template_spec=template_spec)
    return validate_summary_or_return_empty(await call_llm_text_task(llm_agent, summary_request_messages, notice_kind="summarizing"), source_char_count, template_spec=template_spec)
