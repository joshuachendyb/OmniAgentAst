# -*- coding: utf-8 -*-
# 编辑历史:
#   2026-08-17 小健 新建: 装配线 + 配对修剪 trim_orphan_pairs_proactive
#   2026-08-17 小健 补全: 各函数 docstring 补全适用场景/使用方法/前置条件/输入输出
#   2026-08-17 小健 改名: extract_new_block→get_new_messages_since, trim_orphan_pairs_proactive→remove_dangling_tool_calls;
#                        模块职责/函数引用/与 prune 协同描述同步(编辑历史保留原名)
#   2026-10-08 小欧 - remove_dangling_tool_calls 双向剪孤儿: 原 tool 侧判据恒真(seen_ids 由同一份 messages 的
#     tool 收集, "该 id 在 seen_ids"永远成立)→ tool 侧从未真被剪过, 连缺 tool_call_id 的也因 None in seen_ids 留下,
#     与函数名/文档承诺不符; 现 tool 侧改比对调用方 id 集合(assistant.tool_calls), 双向各剪一次, 不改结构与入参。 — 小欧-2026-10-08
#   2026-10-31 小欧 - 新增 shrink_to_budget(北京老陈令): 阶梯循环收缩到 token 预算(截单条→清远段 tool→丢远轮次
#     保60%→只保25%), 每级后复检、达标即停、纯本地零 LLM; 原 start_step._compact_injected_history 内联四段
#     迁入本模块, 调用方只给目标预算。— 小欧-2026-10-31
#   2026-10-31 小欧 - shrink_to_budget 两项升级(北京老陈令): ①第2级由"远段全清零"改为"保首+清零"——
#     长 tool 输出留 TOOL_SUMMARY_HEAD_CHARS(=SPLIT_TURN_MAX_ASSISTANT_CHARS/8, 500) 首段, 短条仍清零
#     (保首对短条几乎零释放且模板撑大); ②新增 estimator 形参(缺省原文口径)让"门限判定"与"裁剪"共用一把尺,
#     摘要路径传 estimate_feed_tokens, 治"按 feed 判该裁、按原文裁到 0.755ctx"的过裁。— 小欧-2026-10-31
#   2026-10-31 小欧 - 新增 truncate_tool_call_args + 阶梯补到五级(北京老陈令): 实测 write 90 万字参数(484,992 tok)
#     旧四级跑完一点未减——参数不在 content、单轮无轮可丢, 阶梯对它全空转, 该场景必 400; 现截 assistant
#     tool_calls.arguments(旧轮 TOOL_SUMMARY_HEAD_CHARS=500 字 / 当前轮 SPLIT_TURN_MAX_ASSISTANT_CHARS=4000 字,
#     全部复用既有门限, 不新增常量), 原文存 _raw, id/name/tool 结果不动保 FC 配对; 该级排在"丢远轮"之前
#     (截参数保全部轮次, 丢轮丢整段对话, 前者破坏性小得多; 且早/中轮巨参数若不先截, 丢轮会把那一整轮丢掉)。— 小欧-2026-10-31
#   2026-10-31 小欧 - 整改(北京老陈令): ①truncate_tool_call_args 迁出至 split_turn(与 truncate_oversized
#     _message 同为单条超长截断原语), 本模块只做装配编排; ②第2/4/5级 find_tail_start 一律传 estimator —— 保尾边界
#     与超预算判定必须同一把尺(feed 口径下预算 8000 可保 14 条/6981 tok, 原文口径只保 6 条/2648 tok, 白丢 8 条)。— 小欧-2026-10-31
#   2026-10-31 小欧 - 补 _args_raw 字段口径注记; 第2级日志分列压缩/清零释放; 第4/5级判据改 start>prefix。— 小欧-2026-10-31
#   2026-12-14 小欧 - remove_dangling 半残对同删: 调用方集合改认存活 assistant 的调用, 原按原表全集比对致
#     半残对已有结果留成孤儿直达 provider(组装过程测试揪出, 北京老陈令)。
#   2026-12-14 小欧 - 新增 strip_history_msgs(自 start_step 迁入, start/final 两路共用同一归一实现), 逻辑原样。
#   2026-12-14 小欧 - remove_dangling 空 id 收口: id/tool_call_id 判据由「is not None」改 bool 非空(None 与 "" 同判畸形剪除), 与 _calls_complete「id 非空」docstring 同口径; strip 以 "" 作缺省 id 的配对不再直达 provider(case 坐实后整改)。
#   2026-12-14 小欧 - 公开化改名: strip_history_msgs→normalize_persisted_messages (参数 prev→persisted_messages), 自 start_step 迁入 remove_leading_summary_source_labels 并公开 (名副其实, 逻辑不变, 调用方同步改)
#   2026-12-14 小欧 - remove_leading_summary_source_labels 迁出至 compaction.summary (摘要文本归一归摘要引擎域, 本模块只留消息归一与配对修剪, 调用方同步改)
#   2026-12-14 小欧 - 畸形收口补齐: remove_dangling 顶层非 dict 跳过、不可哈希 id 判畸形、合法调用中剥离畸形元素保 content 与完整调用, 半残同删不变; normalize 顶层非 dict 跳过; 头部职责与 docstring 补 normalize、final 共用改如实表述 — 小欧-2026-12-14
#   2026-12-15 小欧 - drop_last_user 说明补 final 形态: final 段含本任务整轮, 本任务首条 user 同样必须保留, 与 start 同参数同理由 — 小欧-2026-12-15
#   2026-12-15 小欧 - normalize 保留 assistant reasoning 字段 (loader 还原的决策轨迹不再被归一丢弃, 两分支同口径, 校验与剪孤儿不变)
"""compaction.assembler — 装配适配(保尾区保留 + 压缩消息注入 + 配对修剪) — 小健 2026-08-17

职责(SRP): 仅承载「装配」四步:
  - split_history_window: 按 tail_start 切出 {old_head, tail_part, absolute_tail_start}
  - inject_compressed_summary: 用摘要 assistant 消息替换 old_head, 保 system + 摘要 + tail + 最新 task
  - remove_dangling_tool_calls: FC 配对前置修剪
    + shrink_to_budget: 阶梯循环收缩到 token 预算(每级后复检, 达标即停, 全程零 LLM)
  - normalize_persisted_messages: 持久化消息归一(畸形 tool_calls 剥离 + 末尾剪孤儿, start 全量/增量与 final 共用) — 小欧-2026-12-14
装配语义: tail_start 之后原样保留、之前被摘要覆盖; FC 配对修剪保完整。

装配只编排注入/保留, 摘要生成归 summary; K3 复用既有 _trim_fc_pairs 思路(不重造);
old_head 原样保留(不破坏原库), 摘要仅运行时回填(list 组合新列表, 不改入参);
remove_dangling_tool_calls 与 keep_valuable_messages(C3 prune 删 tool)协同闭环保配对。

2026-10-31 小欧 增 shrink_to_budget: 把"缩到预算"的阶梯循环收口为本模块公用函数(start 压缩前清洗的
  编排逻辑), 复用 split_turn/prune 原语, 不新增切分算法; 调用方只给目标 token 预算。第2级为
  「长 tool 输出保首段 + 短条清零」, 并支持自定义体积估算函数(摘要路径按实际 feed 口径估)。— 小欧-2026-10-31
2026-10-31 小欧 增 truncate_tool_call_args: 第3级, 截 assistant tool_calls.arguments 保首段(旧轮 500 /
  当前轮 4000), 专治单轮巨型参数对第1/2级免疫的场景 — 小欧-2026-10-31
2026-10-31 小欧 整改: truncate_tool_call_args 迁至 split_turn(单条超长截断原语与 content 截断同域),
  本模块只留装配编排; 保尾边界统一按调用方 estimator 计(见 shrink_to_budget)。— 小欧-2026-10-31

字段名口径(以代码为准): tool_calls 参数原文存 `_args_raw`(编辑历史早期写作 `_raw`, 系迁移前旧名)。
"""
# id 合法判据(可哈希且非空)用 — 小欧-2026-12-14
from collections.abc import Hashable
from typing import Dict, List, Tuple

from app.logger import logger
from app.services.agent.agent_utils import (
    CHARS_PER_TOKEN,  # 2026-10-31 小欧: 系数唯一真源(与估算函数同址)
)
from app.services.agent.compaction.split_turn import (
    count_system_prefix,
    find_tail_start,
    preserve_recent_budget,
    truncate_oversized_message,
    truncate_tool_call_args,
)
from app.services.agent.compaction_constants import (
    TOOL_SUMMARY_HEAD_CHARS,
)


# 【备用函数】未接线（用途/概要逻辑/启用条件见 docstring 首段）— 小欧-2026-12-12
def split_history_window(messages: List[Dict], context_length: int,
                         reserve: int) -> Tuple[List[Dict], List[Dict], int]:
    """把历史切为 {old_head(待压缩), tail_part(保尾原样保留), absolute_tail_start} — 小健 2026-08-17

    【备用件说明】用途：摘要压缩前按保尾预算切分“待压缩旧段＋保尾原文段”。概要逻辑：budget＝preserve_recent_budget(窗口−预留) → find_tail_start 定尾起点 → 返回 (旧段, 尾段, 起点)。当前状态：无接线——现行 start 压缩走全量/增量取数、loop 裁剪直用 find_tail_start；启用须先把旧预算口径与现行 trim_budget_base 对齐，防双口径（2026-12-12 小欧补注，保留备用）。

    适用场景: 摘要压缩前, 把对话历史切成"待压缩旧段 + 保尾新区"。
    使用方法: 对消息列表 + 模型上下文/预留调用, 返回三要素供后续注入摘要。
    输入: messages 消息列表; context_length 模型上下文上限; reserve 输出预留 buffer。
    输出: (old_head 待压缩段, tail_part 保尾段, absolute_tail_start 保尾起点下标)。
    前置条件: context_length > reserve; messages 非空。
    切分语义: 返回旧段与保尾起点 (tail_start 之后原样保留)。
    2026-11-01 小欧 - 形参键名统一 context_limit → context_length — 小欧-2026-11-01
    """
    budget = preserve_recent_budget(max(1, context_length - reserve))
    tail_start = find_tail_start(messages, budget)
    old_head = messages[:tail_start]
    tail_part = messages[tail_start:]
    return old_head, tail_part, tail_start


# 【备用函数】未接线（用途/概要逻辑见 docstring 首段）— 小欧-2026-12-12
def get_new_messages_since(messages: List[Dict], last_tail_start: int) -> List[Dict]:
    """提取 tail_start 之后的增量块(供 generate_merged_incremental_summary) — 小健 2026-08-17

    【备用件说明】用途：增量摘要取数，取上次保尾起点之后的新增对话段喂 LLM。概要逻辑：单行切片 messages[last_tail_start:]，无独立逻辑。当前状态：无接线——现行 delta 取数在 DB 层按 uid 下界（history_loader 双边界取数）比内存下标切片更准；仅内存列表场景备用（2026-12-12 小欧补注，保留备用）。

    适用场景: 增量摘要合并生成时, 取上次压缩之后新增的对话段喂 LLM(降本)。
    使用方法: 传完整消息列表 + 上次保尾起点, 返回其后增量段。
    输入: messages 消息列表; last_tail_start 上次保尾起点下标。
    输出: messages[last_tail_start:] 增量块列表。
    前置条件: 0 <= last_tail_start <= len(messages)。
    增量切分: tail_start 之后的增量由 assembler 切分。
    """
    return messages[last_tail_start:]


# 【备用函数】未接线（用途/概要逻辑/启用条件见 docstring 首段）— 小欧-2026-12-12
def inject_compressed_summary(messages: List[Dict], summary_text: str,
                              tail_start: int, keep_tail: int = 1) -> List[Dict]:
    """用摘要 assistant 消息替换 old_head, 保 system + 摘要 + tail + 最新 task — 小健 2026-08-17

    【备用件说明】用途：摘要生成后的回填装配，端到端完成“压旧段→摘要顶替”。概要逻辑：system 段 + 摘要 assistant 消息 + 保尾最新 keep_tail 条（默认 1）；空摘要原样返回、不改动入参。当前状态：无接线——现行等价实现为 start_step._build_summary_injection（带尾部附件与 telemetry 同源，覆盖更全）；保留备用（2026-12-12 小欧补注）。

    适用场景: 摘要生成后, 把待压缩旧段替换为摘要消息, 端到端完成压缩回填。
    使用方法: 传原消息 + 摘要文本 + 保尾起点, 返回新列表(不改动入参 messages)。
    输入: messages 消息列表; summary_text 摘要文本; tail_start 保尾起点; keep_tail 保尾最新条数(默认1)。
    输出: 新列表 = system 段 + 摘要 assistant 消息 + 保尾最新 keep_tail 条。
    前置条件: summary_text 非空(为空则原样返回 messages, 零退化)。
    装配语义: tail_start 之后原样保留, 之前被摘要覆盖; 保留 system 段与最新任务消息。
    不改动入参(messages)(不破坏原库)。
    """
    if not summary_text:
        return messages
    system_msgs = [m for m in messages[:tail_start] if m.get("role") == "system"]
    tail_msgs = messages[tail_start:]
    # 保最新 tail 条(通常为用户最新 task), 避免摘要顶掉最新输入
    if len(tail_msgs) > keep_tail:
        tail_msgs = tail_msgs[-keep_tail:]
    return system_msgs + [{"role": "assistant", "content": summary_text}] + tail_msgs


def remove_dangling_tool_calls(messages: List[Dict]) -> List[Dict]:
    """双向剪孤儿: 无结果的 assistant(tool_calls) + 无调用方的 tool — 小健 2026-08-17

    适用场景: 凡做删除式裁剪(C3 prune 删 tool / keep_valuable_messages)必须随后调用, 保 FC 配对。
    使用方法: 对裁剪后的消息列表调用, 返回清理孤儿后的新列表。
    输入: messages 消息列表。
    输出: 过滤后的新列表——assistant 的 tool_calls 全部拿到对应 tool 结果才留;
          tool 的 tool_call_id 确有调用方(某 assistant 的 tool_calls 引用了它)才留; 其余角色原样透传。
    前置条件: 无; 双向剪除孤儿, 防 (a) assistant 带 tool_calls 无 tool 结果 (b) tool 无调用方,
              两者回传 provider 均 400。
    判据: 调用方集合只认全部拿到结果的 assistant 调用。
    2026-10-08 小欧 修判据空转: 原 seen_ids 由同一份 messages 的 tool 收集 → "该 id 在 seen_ids"恒真
      (自己也在集合里) → tool 侧从未真被剪过, 连缺 tool_call_id 的也因 None in seen_ids 留下, 与函数名不符;
      现 tool 侧改比对"调用方 id 集合"(assistant.tool_calls), 双向各剪一次。仅改判据不改结构与入参。 — 小欧-2026-10-08
    """
    # 2026-12-14 小欧: 畸形元素收口 — id/tool_call_id 为空(None 或 "") 不得在集合中互等放行(原畸形对直达
    #   provider); 非 dict 调用元素同判畸形(直接调用本函数时未经 strip 预过滤); 判据用 bool 与
    #   _calls_complete docstring「id 非空」同口径, strip 以 "" 作缺省 id 时在此一并被剪 — 小欧-2026-12-14
    # 2026-12-14 小欧 畸形收口: 顶层非 dict 元素跳过(原 .get 直崩)、不可哈希 id 判畸形(原入集合 TypeError);
    #   合法调用集内剥离畸形元素只删坏元素(保 content 与完整调用), 全部畸形则回退 content;
    #   半残(合法调用缺结果)整条同删不变。 — 小欧-2026-12-14
    if not isinstance(messages, list):
        return []
    messages = [m for m in messages if isinstance(m, dict)]

    def _valid_id(value) -> bool:
        """id 合法判据: 可哈希且非空(空串/None/list/dict 等畸形同判)。"""
        return isinstance(value, Hashable) and bool(value)

    def _clean_calls(msg: Dict) -> List[Dict]:
        """该条 tool_calls 中的合法调用元素(dict 且 id 合法), 非 list 形状恒空。"""
        calls = msg.get("tool_calls")
        if isinstance(calls, dict):
            calls = [calls]  # dict 单调用形与 normalize 同口径包为单元素表(直调与归一路径一致) — 小欧-2026-12-14
        if not isinstance(calls, list):
            return []
        return [tc for tc in calls if isinstance(tc, dict) and _valid_id(tc.get("id"))]

    tool_ids = {m.get("tool_call_id") for m in messages
                if m.get("role") == "tool" and _valid_id(m.get("tool_call_id"))}

    def _calls_complete(msg: Dict) -> bool:
        """合法调用元素全部拿到结果, 该决策才判存活(畸形元素不参与, 由主循环剥离)。"""
        cleaned = _clean_calls(msg)
        return bool(cleaned) and all(tc.get("id") in tool_ids for tc in cleaned)

    # 2026-12-14 小欧: 调用方集合只认「全部拿到结果而存活」的 assistant — 原按原表全集比对致半残对
    #   (部分调用无结果、已有结果) 的已有结果被留成孤儿; 改为与下方存活判据同源 — 小欧-2026-12-14
    called_ids = {
        tc.get("id")
        for m in messages if m.get("role") == "assistant" and _calls_complete(m)
        for tc in _clean_calls(m)
    }
    result: List[Dict] = []
    for m in messages:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            # 只留"合法 tool_calls 都拿到结果"的决策, 防留一个指向不存在结果的调用;
            #   畸形元素混入时剥离坏元素保整条(content 与合法调用不陪绑), 半残整条同删
            if _calls_complete(m):
                cleaned = _clean_calls(m)
                if not isinstance(m.get("tool_calls"), list) or len(cleaned) != len(m["tool_calls"]):
                    m = {**m, "tool_calls": cleaned}
                result.append(m)
            elif not _clean_calls(m) and m.get("content"):
                result.append({k: v for k, v in m.items() if k != "tool_calls"})
            continue
        if m.get("role") == "tool":
            # 只留"确有调用方"的 tool 结果, 防留一条无对应 tool_calls 的孤立结果
            if _valid_id(m.get("tool_call_id")) and m.get("tool_call_id") in called_ids:
                result.append(m)
            continue
        result.append(m)
    return result


def normalize_persisted_messages(persisted_messages: List[Dict], drop_last_user: bool = True) -> List[Dict]:
    """把持久化原始消息归一成可喂 LLM 的规范消息(校验+剔除畸形+剪孤儿) — 小欧 2026-10-14; 2026-12-14 改名(原 strip_history_msgs, 名副其实)

    适用场景: ① 全量注入历史构建; ② 增量摘要的 delta 段(drop_last_user=False);
              ③ final 压缩增量拼装的归一落点(final_summary 已落码复用本实现, 防两处漂移)。
    使用方法: 传持久化原始消息列表(+是否丢末条 user), 返回规范消息列表。
    规则: tool_calls 逐元素 isinstance 校验(非 dict 剥离, 防 provider 400); assistant 的 reasoning 字段原样保留; 末尾统一剪孤儿。

    drop_last_user 语义:
      - True(全量路径): 丢末条 user。原设计意图=防与本轮 task 重复, 全量加载上界已排除本轮
        提问, 故末条 user 实为"上一轮提问", 沿用丢弃以保持与改造前 100% 一致。
      - False(delta 路径): **必须保留**。start 的 delta 不含本轮提问(上界在本任务 uid),
        其末条 user 是链内真实提问; final 的 delta 含本任务整轮(上界已越过本任务首条),
        本任务首条 user 同样必须保留, 两者同一参数同一理由。 — 小欧 2026-12-15 补 final 形态说明
    """
    if not persisted_messages or not isinstance(persisted_messages, list):
        return []
    skip_idx = -1
    if drop_last_user:
        for i in range(len(persisted_messages) - 1, -1, -1):
            if isinstance(persisted_messages[i], dict) and persisted_messages[i].get("role") == "user":
                skip_idx = i
                break
    history_msgs = []
    for i, msg in enumerate(persisted_messages):
        if i == skip_idx:
            continue
        # 2026-12-14 小欧 畸形收口: 顶层非 dict 元素跳过(原 .get 直崩, 与 remove_dangling 同口径) — 小欧-2026-12-14
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        if role == "tool":
            entry = {"role": "tool", "tool_call_id": msg.get("tool_call_id", ""), "content": msg.get("content", "")}
            # FC协议需要name字段 — 小欧 2026-07-10
            name = msg.get("name")
            if name:
                entry["name"] = name
            history_msgs.append(entry)
        elif role == "assistant":
            tc_raw = msg.get("tool_calls")
            # 历史重载边界校验: 持久化 assistant.tool_calls 若含非dict元素(截断/畸形LLM响应落库),
            #   原样回传致 provider 400("Can only get item pairs from a mapping")并触发FC降级。
            #   仅保留dict元素, 非dict一律剥离; 剥离后为空则回退content分支(无退化)。
            if isinstance(tc_raw, list):
                tc = [t for t in tc_raw if isinstance(t, dict)]
            elif isinstance(tc_raw, dict):
                tc = [tc_raw]
            else:
                tc = []
            if tc:
                _entry = {
                    "role": "assistant",
                    "tool_calls": tc,
                    "content": msg.get("content"),
                }
                if msg.get("reasoning"):
                    _entry["reasoning"] = msg["reasoning"]
                history_msgs.append(_entry)
            elif msg.get("content"):
                _entry = {"role": "assistant", "content": msg["content"]}
                if msg.get("reasoning"):
                    _entry["reasoning"] = msg["reasoning"]
                history_msgs.append(_entry)
        elif role == "user" and msg.get("content"):
            history_msgs.append({"role": "user", "content": msg["content"]})
        elif role == "system" and msg.get("content"):
            history_msgs.append({"role": "system", "content": msg["content"]})
    # 上方剥离畸形 tool_calls 后, 其 tool 结果失去调用方成孤儿; 全链路(全量/增量/final)
    #   统一在本函数末尾剪孤儿(全路径同源), 顺带剪掉"有调用无结果"的残缺决策。
    return remove_dangling_tool_calls(history_msgs)


def shrink_to_budget(messages: List[Dict], limit_tokens: int,
                     allow_prune: bool = True, estimator=None) -> List[Dict]:
    """阶梯循环收缩: 逐级收紧, 直到估算 <= limit_tokens — 小欧 2026-10-31

    适用场景: 「要送进 LLM 的消息列表本身超窗」的入口(如 start 压缩前清洗)——先裁到预算内再调 LLM,
      否则压缩请求自己就会撞窗 400。
    使用方法: 传消息列表 + 目标 token 预算, 返回收缩后的列表; 已达标则原样返回同一对象(零拷贝)。
    输入: messages 消息列表; limit_tokens 目标 token 上限(如 get_loop_trim_trigger_threshold(context_window_tokens));
          allow_prune 是否允许第2级动远段 tool 输出(对应 tuning.compaction.summary_prune_tool_output);
          estimator 体积估算函数, 缺省 MessageBuilder._estimate_tokens(原文口径)。
          摘要路径必须传 estimate_summary_fed_messages_tokens —— 判断与裁剪要用同一把尺, 否则"按喂入体积判该裁、
          按原文裁到 0.755ctx"会过裁; loop 裁剪不传即维持原行为。
    输出: List[Dict] —— 收缩后的消息列表(各级均为新列表, 不修改入参元素内容以外的结构)。
    前置条件: limit_tokens > 0; messages 元素为 dict。
    阶梯(每级动作不同、结果单调变小, 每级后复检, 达标立即返回):
      1. truncate_oversized_message                       单条 content >4000 字符截断(原文存 _raw)
      2. 保首 + 清零                                        保尾不动; 更早的"长" tool 输出保留首段
        (TOOL_SUMMARY_HEAD_CHARS=500, 4000 的 1/8), 短的(<520 字)清零
      3. truncate_tool_call_args                          截 assistant tool_calls.arguments(旧轮 500 字 /
        当前轮 4000 字); 排在丢轮之前——截参数保全部轮次, 丢轮丢整段对话, 前者破坏性小得多;
        也是"单轮巨型参数"的唯一出路(第1/2级不碰参数, 第4/5级对单轮空转)
      4. find_tail_start(align_turn=True)                 丢远轮次, 只保 60% 预算
      5. find_tail_start(align_turn=True)                 只保 25% 预算(最近 1~2 轮)
        (第2/4/5级的保尾边界一律传 estimator —— 按什么尺判超预算就按什么尺算能保多少,
         否则 feed 口径下本可容纳的尾部消息会被原文口径白丢。)
      五级后仍超: 记 ERROR 并返回当前结果(调用方放行, 不阻塞主链)。
    边界: 头部连续 system 恒保留(各级切轮次都不动头部); find_tail_start 返回 <=prefix 表示无可再丢,
      该级空转; 五级动作互不相同, 不会死循环。
    设计边界: 只负责「缩到预算」, 不判断「要不要缩」(门限判定归调用方), 全程零 LLM 调用。
    2026-10-31 小欧 第2级由"全清零"升级为"保首+清零"(北京老陈令): 原 clear_tool_outputs 把远段 tool
      全抹成空串, 摘要 LLM 只看得到空白; 改为超长条留可读首段、短条仍清零(短条保首几乎零释放反撑大)。— 小欧-2026-10-31
    2026-10-31 小欧 补参数截断层(北京老陈令): 实测 write 90 万字参数(484,992 tok)旧四级跑完一点未减,
      日志"四级后仍超 ... 放行并留证"——参数全链路无截断路径, 该场景必 400; 复用 500/4000 两个既有门限。— 小欧-2026-10-31
    2026-10-31 小欧 第3级为何不受 allow_prune 支配(整改): allow_prune 是"摘要质量 vs 成本"的偏好开关
      (用户可关掉远段 tool 清零, 宁可多花 token), 而第3级是"不截就 400"的硬防线 —— 走到这一级说明前面几级
      已全部空转, 再尊重偏好就是拿整个请求换开关, 故无视 allow_prune 无条件执行。 — 小欧-2026-10-31
    """
    from app.services.agent.compaction.prune import (
        compress_long_tool_output,
        prune_tool_output_keeping_tail,
    )
    from app.services.agent.message_builder import (
        MessageBuilder,  # 局部 import 防循环(compaction ↔ message_builder)
    )

    if not messages:
        return list(messages)
    limit_tokens = int(limit_tokens)
    if limit_tokens <= 0:
        return list(messages)
    est = estimator or MessageBuilder._estimate_tokens
    cur = est(messages)
    if cur <= limit_tokens:
        return messages
    prefix = count_system_prefix(messages)
    for level in range(1, 6):
        if level == 1:
            messages = truncate_oversized_message(messages)
        elif level == 2:
            if allow_prune:
                tail = find_tail_start(messages, preserve_recent_budget(limit_tokens),
                                       estimator=est)
                far = [dict(m) for m in messages[:tail]]   # compress 原地改 dict, 先拷一层防污染入参
                rest = [dict(m) for m in messages[tail:]]
                _before = est(far)
                # protect_tokens: 只压"比保首还长"的(≈520 字), 短条保首几乎零释放且模板反撑大
                far, _rel_compress = compress_long_tool_output(
                    far, min_release=0,
                    protect_tokens=int((TOOL_SUMMARY_HEAD_CHARS + 20) / CHARS_PER_TOKEN))
                far, _rel_prune = prune_tool_output_keeping_tail(far, len(far))  # 短条清零(已压条靠 _compressed 守卫跳过)
                messages = far + rest
                # 分列两块释放量(压缩/清零), 原只报合并总数 — 小欧-2026-10-31
                logger.info(f"[shrink] 第2级保首{TOOL_SUMMARY_HEAD_CHARS}字+清零: "
                            f"压缩释放 {_rel_compress} tok / 清零释放 {_rel_prune} tok / "
                            f"本级共释放 {_before - est(far)} tok, 保尾 {len(rest)} 条")
        elif level == 3:
            # 2026-10-31 小欧 排在"丢轮"之前(北京老陈令): 截参数保留全部轮次, 丢轮丢整段对话, 前者破坏性小得多;
            #   且早/中轮的巨参数若不先截, 第4/5级会把那一整轮直接丢掉 — 小欧-2026-10-31
            # 2026-10-31 小欧 本级不受 allow_prune 支配(整改): allow_prune 只是"摘要质量 vs 成本"的偏好,
            #   本级是"不截就 400"的硬防线, 走到这里说明前面各级已空转, 再尊重偏好等于拿整个请求换开关。— 小欧-2026-10-31
            messages = truncate_tool_call_args(messages)
        else:
            ratio = 0.6 if level == 4 else 0.25
            start = find_tail_start(messages, int(limit_tokens * ratio), align_turn=True, estimator=est)
            # 判据用 >prefix: 切点落回 system 区时本轮未丢条目, 免白跑一次剪孤儿 — 小欧-2026-10-31
            if start > prefix:
                messages = remove_dangling_tool_calls(messages[:prefix] + messages[start:])
        cur = est(messages)
        logger.info(f"[shrink] 第{level}级后: {cur} tok / 目标 {limit_tokens}")
        if cur <= limit_tokens:
            return messages
    logger.error(f"[shrink] 五级后仍超 {cur} > {limit_tokens}, 放行并留证")
    return messages
