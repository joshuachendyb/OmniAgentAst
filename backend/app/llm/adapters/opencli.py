# -*- coding: utf-8 -*-
"""opencli 网关适配器 — Responses 原生模型全量走 Responses 端点 — 小欧 2026-12-10

承载 opencli(本地 opencode2api 网关: 127.0.0.1:8080/v1)相对通用基类的差异,
形态与 OpencodeZenAdapter 同构(provider 专属钩子全在本 adapter, 引擎/client 零感知):
  Responses 原生模型(muse-*、subq-savant-* 同类全系)全量改走
  /responses —— 文本/图片/文件/音频/视频内容块、system/developer、
  工具定义与 tool_choice、assistant 工具调用与 tool 结果全部完整转换成 Responses
  input; 文件以 input_file.file_data 内联数据发送, 绝不携带 file_id
  (上游见 file_id 即按"已上传文件"处理并拒绝, 数据本身却无处可取);
  其余模型保持 /chat/completions 原样, 既有链路零行为变化 — 小欧 2026-12-10
  2026-12-10 增补: system 改首条 developer 项(对齐 opencode lowerConversation)、历史 reasoning sidecar 回放为 reasoning 项并带 store:false+include 无状态头、parallel_tool_calls 仅显式禁用时透传、temperature/top_p/effort 全局缺省停发 — 小欧 2026-12-10
  2026-12-11 小欧 - 个性透传恢复与缺省哨兵: 请求体中出现的 temperature/top_p/reasoning_effort 视为显式个性值透传(全局缺省已在合并层停发、不再到达此处), 值="default" 或 reasoning.effort="default" 时不发该字段(不选变体、不覆盖, 对齐 opencode variant="default"→undefined) — 小欧 2026-12-11
  2026-12-11 小欧 - 档位大小写归一兜底: 直达调用方(探针等绕过合并层)传来的 reasoning_effort/reasoning.effort 做 strip+lower 后发出, temperature/top_p 的 default 哨兵判定大小写不敏感(主归一在 base_service 合并层, 此处防旁路大写值吃上游 400) — 小欧 2026-12-11
  2026-12-11 小欧 - reasoning 回放保真: sidecar 携带 reasoning_text 明文(subq)时回放 reasoning.content(与 summary 并存), 无该字段的旧 sidecar 行为不变 — 小欧 2026-12-11
"""
import json
from typing import Any, Dict, List, Optional

from app.llm.adapters.base import ProviderAdapter

# Responses 原生模型前缀通配(opencli 已配置且网关 catalog native_protocol=responses 的同类模型;
# muse- 全系与 subq-savant- 后续版本自动覆盖, 新增异名 Responses 模型须在此显式补前缀) — 小欧 2026-12-10
_RESPONSES_NATIVE_PREFIXES = ("muse-", "subq-savant-")


def _is_responses_native(model: str) -> bool:
    """Responses 原生模型判定: 模型名前缀通配命中即走 Responses(同类新版本免改表, 精确全称仅命中单个版本)。"""
    return (model or "").startswith(_RESPONSES_NATIVE_PREFIXES)


def _text_part(text: Any, role: str) -> Dict[str, Any]:
    """Responses 文本块: assistant 历史用 output_text, 其余角色用 input_text。"""
    return {"type": "output_text" if role == "assistant" else "input_text",
            "text": str(text or "")}


def _convert_part(part: Dict[str, Any], role: str) -> Optional[Dict[str, Any]]:
    """单个 Chat 内容块 → Responses 内容块; 无对应标准块的扩展块退文本说明, 不猜形状硬发。"""
    ptype = str(part.get("type") or "")
    if ptype in ("text", "input_text", "output_text"):
        return _text_part(part.get("text"), role)
    if ptype in ("image_url", "input_image"):
        url = part.get("image_url")
        if isinstance(url, dict):
            url = url.get("url")
        url = url or part.get("url") or ""
        return {"type": "input_image", "image_url": str(url)} if url else None
    if ptype in ("file", "input_file"):
        file_obj = part.get("file") if isinstance(part.get("file"), dict) else {}
        data = part.get("file_data") or file_obj.get("file_data") or ""
        filename = str(part.get("filename") or file_obj.get("filename") or "")
        if data:
            # file_data 内联直发; 绝不写 file_id —— 上游见 file_id 键即判已上传文件并拒绝
            item: Dict[str, Any] = {"type": "input_file", "file_data": str(data)}
            if filename:
                item["filename"] = filename
            return item
        url = part.get("file_url") or file_obj.get("file_url") or part.get("url") or file_obj.get("url") or ""
        if url:
            item = {"type": "input_file", "file_url": str(url)}
            if filename:
                item["filename"] = filename
            return item
        # 只有 file_id 的块在上游无数据可取: 退文本点名, 不让单个坏块毁掉整请求
        return _text_part(f"[附件文件无法内联发送：{filename or 'file'}]", role)
    if ptype == "input_audio":
        audio = part.get("input_audio") if isinstance(part.get("input_audio"), dict) else {}
        data = part.get("data") or audio.get("data") or ""
        fmt = str(part.get("format") or audio.get("format") or "")
        if data and fmt:
            return {"type": "input_audio", "input_audio": {"data": str(data), "format": fmt}}
        return _text_part("[音频附件无法内联发送]", role)
    if ptype in ("video_url", "input_video"):
        # Chat 的 video_url{url} 对象形 → Responses 的 input_video + video_url 字符串(data URI 直发)
        vurl = part.get("video_url")
        if isinstance(vurl, dict):
            vurl = vurl.get("url")
        vurl = vurl or part.get("url") or ""
        if vurl:
            return {"type": "input_video", "video_url": str(vurl)}
        return _text_part("[视频附件无法内联发送]", role)
    # audio_url 等其余厂商扩展块在 Responses 无标准对应块: 退文本点名不断轮
    return _text_part(f"[{ptype or '附件'} 附件不支持 Responses 内联发送]", role)


def _convert_content(content: Any, role: str) -> List[Dict[str, Any]]:
    """Chat content(str/单块/列表) → Responses 内容块列表; 空内容返回空列表。"""
    if content is None:
        return []
    if isinstance(content, str):
        return [_text_part(content, role)] if content else []
    if isinstance(content, dict):
        item = _convert_part(content, role)
        return [item] if item else []
    if isinstance(content, list):
        out: List[Dict[str, Any]] = []
        for part in content:
            if isinstance(part, dict):
                item = _convert_part(part, role)
                if item:
                    out.append(item)
            elif part is not None:
                out.append(_text_part(str(part), role))
        return out
    return [_text_part(str(content), role)]


def _blocks_text(parts: List[Dict[str, Any]]) -> str:
    """Responses 内容块 → 纯文本拼接(system 折叠进 instructions 用)。"""
    return "".join(str(p.get("text") or "") for p in parts if p.get("type") in ("input_text", "output_text"))


def _convert_messages(messages: List[Any]) -> List[Dict[str, Any]]:
    """Chat messages → Responses input 条目列表（system 折叠为首条 developer 项，对齐 opencode lowerConversation）。

    system 文本折叠进首条 developer message, developer/user/assistant 成 message 条目,
    tool_calls 拆 function_call 条目, tool 结果成 function_call_output 条目;
    历史 _reasoning_items sidecar 在该轮之前回放为 reasoning 项（2026-12-10 推理闭环）,
    reasoning_content 等 chat 侧附加字段不带出(无服务端凭据的 reasoning 上游必拒)。
    """
    instructions: List[str] = []
    items: List[Dict[str, Any]] = []
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "user")
        content = msg.get("content")
        if role == "system":
            text = _blocks_text(_convert_content(content, "user"))
            if text:
                instructions.append(text)
            continue
        if role == "tool":
            if isinstance(content, str):
                output: Any = content
            else:
                converted = _convert_content(content, "user")
                output = converted if converted else str(content or "")
            items.append({"type": "function_call_output",
                          "call_id": str(msg.get("tool_call_id") or ""), "output": output})
            continue
        if role not in ("user", "assistant", "developer"):
            role = "user"
        # 2026-12-10 小欧 推理回放：sidecar 服务端项在本轮消息/工具调用之前发出（无 id/encrypted 的条目不发，同 opencode lowerReasoning 口径）
        for _ri in msg.get("_reasoning_items") or []:
            if not isinstance(_ri, dict) or not (_ri.get("id") or _ri.get("encrypted_content")):
                continue
            _ritem: Dict[str, Any] = {"type": "reasoning"}
            if _ri.get("id"):
                _ritem["id"] = _ri["id"]
            _ritem["summary"] = [{"type": "summary_text", "text": str(_t)} for _t in (_ri.get("summary") or [])]
            if _ri.get("content"):
                _ritem["content"] = [{"type": "reasoning_text", "text": str(_t)} for _t in _ri["content"]]
            if _ri.get("encrypted_content"):
                _ritem["encrypted_content"] = _ri["encrypted_content"]
            items.append(_ritem)
        parts = _convert_content(content, role)
        if parts:
            items.append({"type": "message", "role": role, "content": parts})
        for call in msg.get("tool_calls") or []:
            if not isinstance(call, dict):
                continue
            fn = call.get("function") if isinstance(call.get("function"), dict) else {}
            args = fn.get("arguments")
            if isinstance(args, (dict, list)):
                args = json.dumps(args, ensure_ascii=False)
            items.append({"type": "function_call",
                          "call_id": str(call.get("id") or ""),
                          "name": str(fn.get("name") or ""),
                          "arguments": str(args or "{}")})
    if instructions:
        items.insert(0, {"type": "message", "role": "developer",
                         "content": [{"type": "input_text", "text": "\n\n".join(instructions)}]})  # 对齐 opencode lowerConversation：system 为首条 developer 项而非顶层 instructions — 小欧 2026-12-10
    return items


def _convert_tools(tools: List[Any]) -> List[Dict[str, Any]]:
    """Chat 双层 tools → Responses flat tools(缺 parameters 补空对象 schema, 不猜字段)。"""
    flat: List[Dict[str, Any]] = []
    for tool in tools or []:
        if not isinstance(tool, dict) or tool.get("type") != "function":
            continue
        fn = tool.get("function") if isinstance(tool.get("function"), dict) else {}
        name = str(fn.get("name") or tool.get("name") or "")
        if not name:
            continue
        entry: Dict[str, Any] = {"type": "function", "name": name,
                                 "description": str(fn.get("description") or tool.get("description") or ""),
                                 "parameters": fn.get("parameters") or tool.get("parameters")
                                 or {"type": "object", "properties": {}}}
        if isinstance(fn.get("strict"), bool):
            entry["strict"] = fn["strict"]
        flat.append(entry)
    return flat


def _convert_tool_choice(choice: Any) -> Optional[Any]:
    """Chat tool_choice → Responses 形态: 字符串原样, {function:{name}} 转 {type,name}。"""
    if isinstance(choice, str):
        return choice
    if isinstance(choice, dict):
        fn = choice.get("function") if isinstance(choice.get("function"), dict) else {}
        name = fn.get("name") or choice.get("name")
        if name:
            return {"type": "function", "name": str(name)}
        if choice.get("type") in ("auto", "none", "required"):
            return choice["type"]
    return None


class OpenCliAdapter(ProviderAdapter):
    """opencli 网关适配器 — 小欧 2026-12-10(与 OpencodeZenAdapter 同构的 provider 钩子模式)"""

    @staticmethod
    def endpoint_for(model: str) -> str:
        """按模型选端点: 前缀命中的 Responses 原生模型走 Responses, 其余走 Chat 基线。"""
        return "/responses" if _is_responses_native(model) else "/chat/completions"

    @staticmethod
    def to_responses_body(chat_body: Dict, model: str) -> Dict:
        """Chat 请求体 → Responses 请求体(完整消息转换, 非 Zen 的纯文本压平)。

        文件块以 input_file.file_data 内联发送且不带 file_id 键; 采样参数仅保留
        max_output_tokens 与显式个性参数(temperature/top_p/reasoning_effort/reasoning,
        全局缺省已在请求构建合并层停发不入请求体, 到达此处即显式值; 值="default" 不发字段),
        Chat 专属字段(frequency/presence penalty、seed 等)不带出 — 小欧 2026-12-10
        """
        items = _convert_messages(chat_body.get("messages") or [])
        body: Dict[str, Any] = {"model": model, "input": items, "stream": True,
                                "store": False, "include": ["reasoning.encrypted_content"]}  # 无状态头：对齐 opencode statelessResponses（推理靠加密项回传，不依赖服务端存储）— 小欧 2026-12-10
        tools = _convert_tools(chat_body.get("tools") or [])
        if tools:
            body["tools"] = tools
            choice = _convert_tool_choice(chat_body.get("tool_choice"))
            if choice is not None:
                body["tool_choice"] = choice
            if chat_body.get("parallel_tool_calls") is False:
                body["parallel_tool_calls"] = False  # 2026-12-10 小欧 只透传显式禁用并行（true 用上游默认，与 opencode resolveParallelToolCalls 同口径）
        resp_fmt = chat_body.get("response_format")
        if isinstance(resp_fmt, dict) and resp_fmt.get("type") == "json_schema":
            # Chat 的 json_schema{json_schema:{name,schema}} → Responses text.format 的平铺形
            inner = resp_fmt.get("json_schema") if isinstance(resp_fmt.get("json_schema"), dict) else {}
            fmt: Dict[str, Any] = {"type": "json_schema", "name": str(inner.get("name") or "response"),
                                   "schema": inner.get("schema") or {}}
            if isinstance(inner.get("strict"), bool):
                fmt["strict"] = inner["strict"]
            body["text"] = {"format": fmt}
        elif isinstance(resp_fmt, dict) and resp_fmt.get("type"):
            body["text"] = {"format": resp_fmt}
        max_tokens = chat_body.get("max_tokens") or chat_body.get("max_completion_tokens")
        if max_tokens:
            body["max_output_tokens"] = max_tokens
        # 2026-12-11 小欧 个性透传恢复: 全局缺省已在合并层停发(base_service), 请求体中出现的采样参数即显式个性值, 原样透传; 值="default" 为缺省哨兵不发字段(不选变体不覆盖, 对齐 opencode variant="default"→undefined) — 小欧 2026-12-11
        # 2026-12-11 小欧 档位大小写归一兜底: eff 档位字符串 strip+lower 后发出(上游枚举严格小写), temperature/top_p 的 default 判定大小写不敏感 — 小欧 2026-12-11
        _temp = chat_body.get("temperature")
        if _temp is not None and not (isinstance(_temp, str) and _temp.strip().lower() == "default"):
            body["temperature"] = _temp
        _top_p = chat_body.get("top_p")
        if _top_p is not None and not (isinstance(_top_p, str) and _top_p.strip().lower() == "default"):
            body["top_p"] = _top_p
        _rsn = chat_body.get("reasoning")
        if isinstance(_rsn, dict):
            _eff = _rsn.get("effort")
            if isinstance(_eff, str) and _eff.strip().lower() == "default":
                pass  # 缺省哨兵: 整 reasoning 对象不发(不选变体不覆盖) — 小欧 2026-12-11
            elif isinstance(_eff, str):
                body["reasoning"] = {**_rsn, "effort": _eff.strip().lower()}
            else:
                body["reasoning"] = _rsn
        elif chat_body.get("reasoning_effort"):
            _eff2 = chat_body["reasoning_effort"]
            if not (isinstance(_eff2, str) and _eff2.strip().lower() == "default"):
                body["reasoning"] = {"effort": _eff2.strip().lower() if isinstance(_eff2, str) else str(_eff2)}
        return body
