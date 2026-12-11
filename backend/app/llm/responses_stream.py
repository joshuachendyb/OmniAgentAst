# -*- coding: utf-8 -*-
# 模块说明: muse /responses 端点 SSE 流式归一(events → chat 形 choices[0].delta 行) — 小欧 2026-09-24
#   v3.7.1 模块化搬迁: 由 client_sdk.py v3.7.1 整体迁出, 与 OpenAI 兼容 chat 直通通道物理隔离。
#   归属: responses 协议专属处理(事件归一/折叠状态机/工具帧/completed 终帧), 非通用层;
#   client_sdk 主循环仅在 _is_responses 时逐帧落地本模块产物。第三种异构协议(如 Anthropic
#   /v1/messages)届时新增同级兄弟模块并按 protocol 能力位分派, 禁止 provider 化(归属边界)。
# 编辑历史: 2026-09-24 小欧 新建(client_sdk v3.7.1 八个成员整体搬迁, 依赖仅 json/typing, 零行为变更)
# 编辑历史: 2026-12-10 小欧 推理状态闭环捕获侧: reasoning 项 done/completed 提取 sidecar(id/encrypted_content/summary) 透传帧层供回放; usage 键名归一(input/output→prompt/completion)
#   2026-12-11 小欧 补 reasoning_text.delta 归一: 明文推理增量(subq 实测)入推理通道, done 整段快照不取防与增量重复 — 小欧 2026-12-11
#   2026-12-11 小欧 reasoning done 兜底对齐 opencode onReasoningDone: reasoning_text.done/reasoning_summary_text.done/reasoning.done 整段仅全程无推理增量时入推理通道, 补 reasoning.delta 别名增量 — 小欧 2026-12-11
#   2026-12-11 小欧 逐 item 去重(Bug A/B/C/D/E 整治): 文本/推理增量与整段标记改按 item_id 分桶(原全局布尔致 done-only 三连发、多 message 后段丢失、completed 只取首条), 多 part 文本全段拼接 — 小欧 2026-12-11
#   2026-12-11 小欧 终态与保真补齐: refusal 归一为正文、message phase 帧透传(回放仍不带 phase 防 muse 拒)、sidecar 带 reasoning_text 内容并用流式摘要补全、usage 保留 cached/reasoning 明细、failed 状态 meta.error_message 供消费侧抛错 — 小欧 2026-12-11
#   2026-12-11 小欧 三堂会审整改: 分桶键升级 item+output/content/summary 索引并增整段对账后缀补发(多 part/缺 id 混合形态不丢不重)、删无消费的 phase 透传与帧内 phase 字段、非字符串文本守卫、usage 明细非 dict 守卫、失败错误三要素(code/type)透传供分类器判可重试 — 小欧 2026-12-11
#   2026-12-11 小欧 提交后复审: 推理整段有索引对账候选取同 item 同 part 全部 kind 累积, 修 delta/done kind 漂移致整段重发(探针 S1/S2 实测复现, summary/text 内容相同即已送达) — 小欧 2026-12-11

import json
from typing import Any, Dict, Optional, Set


def _output_text_of(content: Any) -> Optional[str]:
    """message.content 兼容 str(整体文本)/list(output_text 块), 全部文本段按序拼接 — 小欧 2026-09-24 v3.7(修复 str 快照识别失效); 2026-12-11 改全段拼接(原只取首段, 多 part 时后续段丢失)
    v3.7.1(小欧 2026-09-24) 已查 FUNCTIONS.md 无同能公用函数(text_utils 仅 XML 提取), 复用优先合规。"""
    if isinstance(content, str):
        return content or None
    if not isinstance(content, (list, tuple)):
        return None
    _parts = [str(cp["text"]) for cp in content
              if isinstance(cp, dict) and cp.get("type") == "output_text" and cp.get("text") is not None]
    return "".join(_parts) or None


def _tool_meta(name, call_id, item_id, arguments, *, full=False, is_new=False) -> Dict:
    """工具归一元数据 dict 统一构造 — 小欧 2026-09-24 v3.7.1 函数化(DRY: _norm 三处 tool dict 重复)
    id 恒取 call_id(仅 added/item.done 帧携带, 权威); item_id 供折叠层做稳定 index 分配, 不作 id 兜底
    (v3.7.1 已回滚 item_id 兜底: 会让 done 帧覆盖建档帧的权威 call_id, C15/C17/C20 回归实证)。"""
    m = {"name": name or "", "id": call_id, "item_id": item_id,
         "arguments": arguments or "", "full": full}
    if is_new:
        m["is_new"] = True
    return m


def _reasoning_item_of(item: Any) -> Optional[Dict[str, Any]]:
    """Responses reasoning 项 → 回放 sidecar（id/encrypted_content/summary/reasoning_text 纯文本列表）— 小欧 2026-12-10 对齐 opencode lowerReasoning 捕获口径：只认服务端项（带 id 或 encrypted），无凭据纯文本不回放；2026-12-11 补 content 型 reasoning_text（subq 明文）原样携带，回放保真"""
    if not isinstance(item, dict) or item.get("type") != "reasoning":
        return None
    _id = item.get("id") or ""
    _enc = item.get("encrypted_content")
    if not _id and not _enc:
        return None
    _summary = [str(_sp["text"]) for _sp in item.get("summary") or []
                if isinstance(_sp, dict) and _sp.get("text")]
    _content = [str(_cp["text"]) for _cp in item.get("content") or []
                if isinstance(_cp, dict) and _cp.get("type") == "reasoning_text" and _cp.get("text")]
    _sidecar: Dict[str, Any] = {"id": _id, "encrypted_content": _enc, "summary": _summary}
    if _content:
        _sidecar["content"] = _content
    return _sidecar


def _normalize_usage(usage) -> Optional[Dict]:
    """Responses usage 键名归一到内部 chat 口径（input→prompt、output→completion）— 小欧 2026-12-10"""
    if not isinstance(usage, dict) or not usage:
        return usage if isinstance(usage, dict) and usage else None
    _p = usage.get("input_tokens", usage.get("prompt_tokens"))
    _c = usage.get("output_tokens", usage.get("completion_tokens"))
    _t = usage.get("total_tokens")
    if _t is None and isinstance(_p, int) and isinstance(_c, int):
        _t = _p + _c
    _out = {}
    if _p is not None:
        _out["prompt_tokens"] = _p
    if _c is not None:
        _out["completion_tokens"] = _c
    if _t is not None:
        _out["total_tokens"] = _t
    # 明细保留(缓存命中/推理 tokens): 仅透传不改主口径, 下游按需读; 明细非 dict 时忽略不崩 — 小欧 2026-12-11
    _idet = usage.get("input_tokens_details")
    _cached = _idet.get("cached_tokens") if isinstance(_idet, dict) else None
    if isinstance(_cached, int):
        _out["prompt_tokens_details"] = {"cached_tokens": _cached}
    _odet = usage.get("output_tokens_details")
    _rtok = _odet.get("reasoning_tokens") if isinstance(_odet, dict) else None
    if isinstance(_rtok, int):
        _out["completion_tokens_details"] = {"reasoning_tokens": _rtok}
    return _out or usage


def _responses_error_info(data: Any) -> tuple:
    """失败终态事件(response.failed/error) → (message, code, type) 三要素 — 小欧 2026-12-11
    code/type 供消费侧写入异常 details 交错误分类器判定可重试性(策略拒绝/无效模型等确定性失败不重试)。"""
    _msg = "upstream responses stream failed"
    _code = _typ = ""
    if not isinstance(data, dict):
        return _msg, _code, _typ
    for _src in (data.get("response") or {}, data):
        if not isinstance(_src, dict):
            continue
        _err = _src.get("error")
        if isinstance(_err, dict):
            if _err.get("message"):
                _msg = str(_err["message"])
            _code = str(_err.get("code") or _code or "")
            _typ = str(_err.get("type") or _typ or "")
        elif isinstance(_err, str) and _err:
            _msg = _err
        elif _src is data:  # 顶层 error 事件平铺字段({"type":"error","code":..,"message":..}) — 小欧 2026-12-11
            if _err is None and _src.get("message"):
                _msg = str(_src["message"])
            _code = str(_src.get("code") or _code or "")
    return _msg, _code, _typ


def _chat_frame(delta: Dict, *, finish_reason: Optional[str] = None,
                usage: Optional[Dict] = None) -> str:
    """chat 形 SSE 行(choices[0].delta + 可选 finish_reason/usage) — 小欧 2026-09-24 v3.7.1
    函数化(DRY+SLAP: 主循环所有落地统一, 4 处 json.dumps 收敛为单点)。"""
    frame = {"choices": [{"index": 0, "delta": delta}]}
    if finish_reason is not None:
        frame["choices"][0]["finish_reason"] = finish_reason
    if usage:
        frame["usage"] = usage
    return json.dumps(frame, ensure_ascii=False)


def _unsent_suffix(full: str, candidates) -> str:
    """整段快照相对已送达累积文本的未送达后缀: 快照以某累积为前缀→补差段; 快照已被累积包含→""(已送达); 否则整段 — 小欧 2026-12-11 三堂会审"""
    _best = ""
    for _c in candidates:
        if _c and full.startswith(_c) and len(_c) > len(_best):
            _best = _c
    if _best:
        return full[len(_best):]
    for _c in candidates:
        if _c and (full in _c or _c.startswith(full)):
            return ""
    return full


class _DeltaFoldState:
    """responses 流 chat delta 折叠状态(逐 part 文本/推理去重表/工具建档表/参数去重集) — 小欧 2026-09-24 v3.7.1
    函数化(主循环瘦身): 集中承载逐帧 emit 的去重状态, 供 _fold_emit_delta 单点读写。
    2026-12-11 改逐 item 分桶: 原全局布尔标记跨 message 污染(后一 message done 整段被误丢)且整段发出不置位致三连发, 改按 item_id 分桶对齐 opencode 逐 item 去重。
    2026-12-11 三堂会审再升级: 分桶键改 (item 桶, part_index); part_index 缺失时回落 item 桶、item 亦缺失时回落匿名桶 "" 并以累积文本对账兜底 id 缺失混合形态; text_joined/reasoning_joined 供整段快照只补未送达后缀 — 小欧 2026-12-11"""

    __slots__ = ("text_delta_parts", "text_full_parts", "text_acc", "text_joined",
                 "reasoning_delta_parts", "reasoning_full_parts", "reasoning_acc",
                 "reasoning_joined", "reasoning_summary_acc", "reasoning_text_acc",
                 "tool_idx", "saw_tool_args_idx")

    def __init__(self):
        self.text_delta_parts: Set[tuple] = set()       # 已 emit 过文本增量的 part 键 (item 桶, part_index) 集
        self.text_full_parts: Set[tuple] = set()        # 已 emit 过文本整段的 part 键集(防同 part 多帧快照连发)
        self.text_acc: Dict[tuple, str] = {}            # part 键 → 已送达增量累积(整段对账源)
        self.text_joined: Dict[str, str] = {}           # item 桶 → 已送达文本拼接(整段对账/completed 后缀判定)
        self.reasoning_delta_parts: Set[tuple] = set()  # 已 emit 过推理增量的 part 键 (item 桶, part_index, kind) 集
        self.reasoning_full_parts: Set[tuple] = set()   # 已 emit 过推理整段的 part 键集
        self.reasoning_acc: Dict[tuple, str] = {}       # 推理 part 键 → 已送达增量累积
        self.reasoning_joined: Dict[str, str] = {}      # item 桶 → 已送达推理拼接(无索引整段抑制判定)
        self.reasoning_summary_acc: Dict[str, str] = {}  # item 桶 → summary 增量累积(回放补源) — 小欧 2026-12-11
        self.reasoning_text_acc: Dict[str, str] = {}     # item 桶 → reasoning_text 增量累积(回放补源) — 小欧 2026-12-11
        self.tool_idx: Dict[str, int] = {}            # 工具 item_id→稳定 index(并行工具不串槽)
        self.saw_tool_args_idx: Set[int] = set()      # 已 emit 参数增量的 index 集(按工具分开, 防误弃其余工具快照)

    def completed_text_suffix(self, item_id, full: str) -> str:
        """completed 快照未送达部分的后缀(逐 part 对账, 取代二值抑制): item 缺 id 时用匿名桶累积对账 — 小欧 2026-12-11"""
        if not full:
            return ""
        _k = item_id or ""
        _cands = [self.text_joined.get(_k, "")] + [_v for (_b, _s), _v in self.text_acc.items() if _b == _k]
        if _k:
            _cands += [self.text_joined.get("", "")] + [_v for (_b, _s), _v in self.text_acc.items() if _b == ""]
        else:
            _cands += list(self.text_acc.values()) + list(self.text_joined.values())
        return _unsent_suffix(full, _cands)


def _part_index(data: Dict) -> str:
    """事件 part 定位键(output_index:content_index:summary_index, 三者皆缺 → "") — 小欧 2026-12-11 三堂会审: 同 item 多 part 靠它分桶, 全缺时回落 item 桶由累积对账兜底。"""
    if not any(_k in data for _k in ("output_index", "content_index", "summary_index")):
        return ""
    return ":".join(str(data.get(_k, "")) for _k in ("output_index", "content_index", "summary_index"))


def _norm_responses_delta(data: Dict) -> Dict:
    """responses 端点事件 → 归一片段(实测事件形态收敛) — 小欧 2026-09-24 v3.5 取证修正; v3.6 补快照保底; v3.7 补信令/并行/推理
    实测(2026-09-24 muse-spark-1.3 真实 SSE): 文本增量事件 output_text.delta;
    done/content_part.done/output_item.done 为整段快照, 若也提取
    同一文本会拼 4 次(重复 bug)——故快照标记为 content_full(保底源, 由消费侧
    仅在"全程无增量"时当唯一来源, 支持只发整段快照的 provider；有增量则丢弃防重复)。
    v3.7 新增: ①推理增量 reasoning_summary_text.delta / reasoning_text.delta / reasoning.delta → {"reasoning"}, 三 done 整段 → {"reasoning_full"} 兜底(2026-12-11 对齐 opencode);
    ②tool 片段带 item_id(流唯一标识)与 is_new(建档标记), 供消费侧按工具分配稳定 index(并行不串槽);
    ③message 快照兼容 content 为 str(整体文本)与 list(output_text 块)两种形态。
    工具链: output_item.added{function_call} 建档 + function_call_arguments.delta 增量 +
    function_call_arguments.done/output_item.done 整段覆盖(full=True)。completed 事件(终帧信令:
    文本快照+finish_reason 推断+usage)由消费侧 _responses_completed_eval 单遍处理, 不经本函数。"""
    et = data.get("type")
    if et == "response.output_text.delta":
        d = data.get("delta")
        return {"content": d, "item_id": data.get("item_id"), "part_index": _part_index(data)} if isinstance(d, str) and d else {}
    if et in ("response.reasoning_summary_text.delta", "response.reasoning_text.delta", "response.reasoning.delta"):
        # 推理三增量别名同走推理通道(对齐 opencode) — 小欧 2026-12-11
        d = data.get("delta")
        _kind = "summary" if et.startswith("response.reasoning_summary") else "text"
        return {"reasoning": d, "item_id": data.get("item_id"), "part_index": _part_index(data), "reasoning_kind": _kind} if isinstance(d, str) and d else {}
    if et in ("response.reasoning_text.done", "response.reasoning_summary_text.done", "response.reasoning.done"):
        # 推理整段收尾: 仅作该 item 无增量时的兜底源(同 opencode onReasoningDone) — 小欧 2026-12-11
        t = data.get("text")
        return {"reasoning_full": t, "item_id": data.get("item_id"), "part_index": _part_index(data),
                "reasoning_kind": "summary" if et.startswith("response.reasoning_summary") else "text"} if isinstance(t, str) and t else {}
    if et == "response.refusal.delta":
        d = data.get("delta")
        return {"content": d, "item_id": data.get("item_id"), "part_index": _part_index(data)} if isinstance(d, str) and d else {}
    if et == "response.refusal.done":
        t = data.get("refusal")
        return {"content_full": t, "item_id": data.get("item_id"), "part_index": _part_index(data)} if isinstance(t, str) and t else {}
    # v3.6 文本整段快照保底识别(仅流全程无 delta 增量时由消费侧作唯一来源) — 小欧 2026-09-24
    if et == "response.output_text.done":
        t = data.get("text")
        return {"content_full": t, "item_id": data.get("item_id"), "part_index": _part_index(data)} if isinstance(t, str) and t else {}
    if et == "response.content_part.done":
        part = data.get("part") or {}
        if part.get("type") == "output_text":
            t = part.get("text")
            return {"content_full": t, "item_id": data.get("item_id"), "part_index": _part_index(data)} if isinstance(t, str) and t else {}
    if et == "response.output_item.added":
        item = data.get("item") or {}
        if item.get("type") == "function_call":
            return {"tool": _tool_meta(item.get("name") or "", item.get("call_id"),
                                       item.get("id") or item.get("call_id"), "", is_new=True)}
    if et == "response.function_call_arguments.delta":
        d = data.get("delta")
        return {"tool": {"arguments": d, "item_id": data.get("item_id"),
                         "full": False}} if isinstance(d, str) and d else {}
    if et == "response.function_call_arguments.done":
        return {"tool": _tool_meta(data.get("name") or "", None, data.get("item_id"),
                                   data.get("arguments") or "", full=True)} \
            if data.get("arguments") else {}
    if et == "response.output_item.done":
        item = data.get("item") or {}
        if item.get("type") == "reasoning":
            _ri = _reasoning_item_of(item)
            return {"reasoning_item": _ri} if _ri else {}
        if item.get("type") == "function_call":
            return {"tool": _tool_meta(item.get("name") or "", item.get("call_id"),
                                       item.get("id") or item.get("call_id"),
                                       item.get("arguments") or "", full=True)}
        if item.get("type") == "message":   # v3.6 文本快照保底; v3.7 兼容 str/list content — 小欧 2026-09-24
            t = _output_text_of(item.get("content"))
            return {"content_full": t, "item_id": item.get("id")} if t else {}
    return {}


def _tool_delta_frame(idx: int, tool: Dict, with_args: bool) -> Dict:
    """chat 形 tool_calls delta 帧(携带稳定 index) — 小欧 2026-09-24 v3.7
    with_args=False 用于建档帧: 只带 id/name, 参数一律由增量/快照帧供(防 provider added 携全参数 → 与增量重复拼接)。
    分析结论(小欧 2026-09-24 v3.7.1): id 恒取 call_id(仅 added/item.done 帧携带), 不用 item_id 兜底——
    一旦"满 id 兜底"会让 done 帧携带 item_id, 累加器用后帧覆盖已建档的权威 call_id(C15/C17/C20 回归实证);
    真实 responses 协议恒先 output_item.added(从建档帧), 纯 args.delta/done 无 call_id 属假想边界不作处理。"""
    fn = {}
    if tool.get("name"):
        fn["name"] = tool["name"]
    if with_args and tool.get("arguments"):
        fn["arguments"] = tool["arguments"]
    tc = {"index": idx}
    if tool.get("id"):
        tc["id"] = tool["id"]
    tc["function"] = fn
    return tc


def _responses_completed_eval(ev: Dict) -> tuple:
    """response.completed → (文本快照, meta(finish_reason/usage)) 单遍扫描 output — 小欧 2026-09-24 v3.7.1
    函数化(DRY: 原 _norm completed 分支与 _responses_completed_meta 对同一 output 遍历两遍 → 收敛单遍):
    responses 无 stop_reason 字段(实测): 出现 function_call → tool_calls, incomplete_details 非空 → length,
    否则 stop; 同时顺路提取 message 文本快照(content_full, 兼容 str/list); usage 取 response.usage(实证位置)。"""
    resp = ev.get("response") or {}
    content_full = None
    content_item_id = None
    fr = "stop"
    reasoning_items = []  # 2026-12-10 小欧 completed 回放兜底收集（done 事件未捕获时的补来源）
    if resp.get("incomplete_details"):
        fr = "length"
    else:
        for oi in resp.get("output") or []:
            if not isinstance(oi, dict):
                continue
            if oi.get("type") == "function_call":
                fr = "tool_calls"
            elif oi.get("type") == "reasoning":
                _ri = _reasoning_item_of(oi)
                if _ri:
                    reasoning_items.append(_ri)
            elif oi.get("type") == "message":
                # 取最后一条有文本的 message(多 message 时 final 在后; 原只取首条会把 commentary 当全文) — 小欧 2026-12-11
                _mt = _output_text_of(oi.get("content"))
                if _mt:
                    content_full = _mt
                    content_item_id = oi.get("id") or ""
    usage = resp.get("usage")
    meta: Dict = {"finish_reason": fr}
    if usage:
        meta["usage"] = _normalize_usage(usage)
    if reasoning_items:
        meta["reasoning_items"] = reasoning_items
    if content_item_id is not None:
        meta["content_item_id"] = content_item_id
    if resp.get("status") == "failed":
        _emsg, _ecode, _etype = _responses_error_info(ev)
        meta["error_message"] = _emsg
        if _ecode:
            meta["error_code"] = _ecode
        if _etype:
            meta["error_type"] = _etype
    return content_full, meta


def _fold_emit_delta(norm: Dict, st: _DeltaFoldState) -> Optional[Dict]:
    """归一片段 → 待 emit 的 chat delta(None=本帧丢弃) — 小欧 2026-09-24 v3.7.1
    函数化(主循环瘦身): 文本增量→快照保底→推理增量→工具(建档/增量/整段按 index 去重)的
    emit 决策与状态读写收敛为单点, 主循环只剩"解析+落底 _chat_frame"两行。"""
    if norm.get("content"):
        _b = norm.get("item_id") or ""
        _key = (_b, norm.get("part_index") or "")
        _txt = str(norm["content"])
        st.text_delta_parts.add(_key)
        st.text_acc[_key] = st.text_acc.get(_key, "") + _txt
        st.text_joined[_b] = st.text_joined.get(_b, "") + _txt
        return {"content": _txt}
    if norm.get("content_full"):
        # 整段文本快照对账: 同 part 未发过整段才处理, 且仅补相对已送达累积的未送达后缀(多 part 只发首段增量后整段补得齐、缺 id 混合形态不重发) — 小欧 2026-12-11
        _b = norm.get("item_id") or ""
        _key = (_b, norm.get("part_index") or "")
        if _key in st.text_full_parts:
            return None
        st.text_full_parts.add(_key)
        _full = str(norm["content_full"])
        _cands = [st.text_joined.get(_b, "")] + [_v for (_bb, _s), _v in st.text_acc.items() if _bb == _b]
        if _b:
            _cands += [st.text_joined.get("", "")] + [_v for (_bb, _s), _v in st.text_acc.items() if _bb == ""]
        else:
            _cands += list(st.text_acc.values()) + list(st.text_joined.values())
        _suffix = _unsent_suffix(_full, _cands)
        if not _suffix:
            return None
        st.text_acc[_key] = st.text_acc.get(_key, "") + _suffix
        st.text_joined[_b] = st.text_joined.get(_b, "") + _suffix
        return {"content": _suffix}
    if norm.get("reasoning_full"):
        # 推理整段兜底(逐 part 分桶+对账): 有索引按 part 补后缀; 无索引且该 item 已有推理送达时仅同类累积真延伸才补后缀(summary/text 互替表示整段抑制) — 小欧 2026-12-11
        _b = norm.get("item_id") or ""
        _sub = norm.get("part_index") or ""
        _kind = norm.get("reasoning_kind") or "text"
        _key = (_b, _sub, _kind)
        if _key in st.reasoning_full_parts:
            return None
        _had = bool(st.reasoning_joined.get(_b)) or any(_p[0] == _b for _p in st.reasoning_delta_parts) or any(_p[0] == _b for _p in st.reasoning_full_parts)
        st.reasoning_full_parts.add(_key)
        _full = str(norm["reasoning_full"])
        _part_acc = st.reasoning_acc.get(_key, "")
        if _sub:
            # 有索引: 对账候选取同 item 同 part 全部 kind 的累积(summary/text 互为别名时内容相同即已送达, 防 kind 漂移重发) — 小欧 2026-12-11 复审
            _cands = [_v for (_bb, _ss, _kk), _v in st.reasoning_acc.items() if _bb == _b and _ss == _sub]
            _suffix = _unsent_suffix(_full, _cands)
        elif _had:
            _suffix = _full[len(_part_acc):] if _part_acc and _full.startswith(_part_acc) else ""
        else:
            _suffix = _full
        if not _suffix:
            return None
        st.reasoning_acc[_key] = _part_acc + _suffix
        st.reasoning_joined[_b] = st.reasoning_joined.get(_b, "") + _suffix
        _side = st.reasoning_summary_acc if _kind == "summary" else st.reasoning_text_acc
        _side[_b] = _side.get(_b, "") + _suffix
        return {"reasoning_content": _suffix}
    if norm.get("reasoning"):
        # v3.7 reasoning 增量: 独立通道, 与正文 content 互不干扰, 消费侧走 is_reasoning; 同步按 kind 累积供 sidecar 补全 — 小欧 2026-12-11
        _b = norm.get("item_id") or ""
        _kind = norm.get("reasoning_kind") or "text"
        _key = (_b, norm.get("part_index") or "", _kind)
        _txt = str(norm["reasoning"])
        st.reasoning_delta_parts.add(_key)
        st.reasoning_acc[_key] = st.reasoning_acc.get(_key, "") + _txt
        st.reasoning_joined[_b] = st.reasoning_joined.get(_b, "") + _txt
        _acc = st.reasoning_summary_acc if _kind == "summary" else st.reasoning_text_acc
        _acc[_b] = _acc.get(_b, "") + _txt
        return {"reasoning_content": _txt}
    if norm.get("reasoning_item"):
        # 推理状态闭环捕获：done 项 sidecar 直透帧层（不进显示通道）; 项内缺摘要/明文时用流式累积补全 — 小欧 2026-12-11
        _ri = norm["reasoning_item"]
        _k = str(_ri.get("id") or "")
        _sacc = st.reasoning_summary_acc.get(_k) or st.reasoning_summary_acc.get("")
        _tacc = st.reasoning_text_acc.get(_k) or st.reasoning_text_acc.get("")
        if not _ri.get("summary") and _sacc:
            _ri = {**_ri, "summary": [_sacc]}
        if not _ri.get("content") and _tacc:
            _ri = {**_ri, "content": [_tacc]}
        return {"reasoning_item": _ri}
    tool = norm.get("tool")
    if not tool:
        return None
    _tid = tool.get("item_id") or tool.get("id") or ""
    if tool.get("is_new"):
        # 建档帧: 按 item_id 分配稳定 index, 仅带 id/name; 无 item_id → 落 0 不占槽不登记(状态一致) — 小欧 2026-09-24 v3.7.1
        idx = len(st.tool_idx) if _tid else 0
        if _tid:
            st.tool_idx[_tid] = idx
        return {"tool_calls": [_tool_delta_frame(idx, tool, with_args=False)]}
    idx = st.tool_idx.get(_tid, 0) if _tid else 0
    if tool.get("full"):
        # 整段参数快照: 该 index 未 emit 过参数增量→保底 emit 完整参数; 已单向过→丢弃防重复
        if idx in st.saw_tool_args_idx:
            return None
        st.saw_tool_args_idx.add(idx)
        return {"tool_calls": [_tool_delta_frame(idx, tool, with_args=True)]}
    _has_args = bool(tool.get("arguments"))   # 单取防双判 — 小欧 2026-09-24 v3.7.1
    if _has_args:
        st.saw_tool_args_idx.add(idx)
    return {"tool_calls": [_tool_delta_frame(idx, tool, with_args=_has_args)]}
