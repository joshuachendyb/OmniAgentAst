# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 记忆工具三件套(search_memory/get_memory/create_memory);
#   search 走 retrieve.search 同一检索入口(DRY, 不另造检索逻辑), read 走 store.get_item,
#   write 走 write_gate.propose_candidate 门控候选制(不直写 active); 经 db.atxn 子线程取数,
#   统一 build_success/build_error 契约; 描述明确"历史参考, 与当前状态冲突时以当前为准"。
# 2026-11-30 小欧 - 整改: get_memory 返回双时态等全文字段(与描述一致); 工具写入只接受
#   agent_inferred/doc_imported 候选, 模型自证 tool_observed/user_stated 一律降级, 堵死经工具
#   自报来源绕过候选门控直写 active 的旁路。
# 2026-11-30 小欧 - 写入门控闭环: 写入绑定当前 task/session(来源记 task_id, 会话范围缺省填 session_id),
#   分派 task_id 使候选能按会话确认; 去 source_ref 入参(来源改由上下文决定, 消除不可达参数)。
# 2026-11-30 小欧 - 检索侧同样绑定当前 session(session 范围未给 ref 时), 避免跨会话召回;
#   危险内容被门控拒绝时改返 warning 契约, 不再把安全拒绝报成写入成功。
# 2026-11-30 小欧 - 写入参数白名单守卫: scope/kind 非法值就地回落(global/fact)并告警,
#   不再让脏值直达存储层、由检索侧静默按 0.5 兜底。
# 2026-11-30 小欧 - 按 Tool 编写规范补齐出口契约: 三工具入口取 t0 计真实 duration_ms,
#   llm_data 经私有 builder 三态复用(补 action/status 五字段/metrics, 去重复内联 dict),
#   错误码复用 tool_constants ERR_*; 修正 _VALID_KINDS 误含 profile(应为 procedure, 与 schema/模型一致),
#   枚举非法回落由静默 success 改走 warning 并回填 detail/hint。
# 2026-11-30 小欧 - 三工具描述文案整改: search 补"仅检索已生效记忆"与 procedure 类型、点明 search→read 配合;
#   read 术语"双时态"改可读表述并注明 mem_handle 来源; 与 schema 参数描述口径一致。
# 2026-11-30 小欧 - 三工具描述补分工与使用顺序: search=查已生效(返回 id), read=按 id 看任意单条
#   (id 来自 search 或 write 返回, 非必须先 search), write=记新候选(返回 mem_handle 可 read 核对);
#   各写清"何时用谁", 消除 read 必须 search 的误解。
# 2026-11-30 小欧 - 三工具描述迁至 agent_register.AGENT_TOOL_DESCRIPTIONS(遵循全仓"描述入 register 字典"惯例);
#   本模块仅保留工具实现与 llm_data 出口文案, 不再持有工具描述常量。
# 2026-11-30 小欧 - 入参对齐业界命名: read.mem_handle→mem_handle, write.kind→entity_type/subject→tags(单值主题),
#   title 降为可选(content 必填, 空则截 content 开头片段), 去 source_type 入参(固定 agent_inferred);
#   返回条目契约 _item_brief 同步为 mem_handle/entity_type/tags, 与入参同一命名口径。
# 2026-11-30 小欧 - 写入范围与检索引用整改: project 缺 scope_ref 时回落 global 并告警
#   (否则写入后按项目检索永不命中); scope_ref 统一 strip, 检索侧保留 None=不限定语义、无会话 id 绑空串防跨会话;
#   global 的 scope_ref 清空收敛到 write_gate 唯一分派, 工具侧不再重复设置。
# 2026-11-30 小欧 - 工具扩为五件套: 新增 update_memory(候选制修正, 确认后替换原记忆)与
#   delete_memory(软遗忘, 不物理删); update 不直改 active, 修正候选经 confirm 的 revises 链接 supersede 旧条目。
# 2026-11-30 小欧 - update_memory 结果如实分流: 标注就地更新返回 amended, 正文/类型与他条重合返回 conflict 警告,
#   正文清空返回参数错误; 修正"纯标注改动静默成功却未落地、修正被并入别的 id"两类静默错误。
# 2026-11-30 小欧 - llm_data 出口文案整改: 五工具成功态补 status.hint(下一步可 read/update/forget 或待用户确认),
#   summary 只留结论不塞建议; write/update 补 metrics(content_chars/change_type)与 write.data 条目字段;
#   按记忆状态/落地状态给精准建议; 配合 formatter 让 success 的 hint 也进入 LLM 观察。
# 2026-11-30 小欧 - data/llm_data 整改: 按"data=结果主体、summary=结论、metrics=量"再分派:
#   get_memory 结果去掉内部 content_hash 与 structured 原始 JSON(对 LLM/前端均为噪音), 保留可判别状态/溯源字段;
#   update_memory 的变更类型从 metrics 移入 data.change_type(amended/unchanged/revised/conflict),
#   改正"改动结果散在 metrics 且 data 靠 amended 布尔孤例区分"的不一致, data 成为自洽结果主体, metrics 归零;
#   search_memory 成功 hint 订正(结果已含正文, 说明并非"如需全文", 而是"如需来源/时态等完整字段用 read")。
# 2026-11-30 小欧 - 整改: update_memory auto_superseded 同时落入 data 结果主体,
#   与 change_type 一致, 不只放 llm_data; delete_memory 移除物理删除提示, 仅保留移除态。
# 2026-11-30 小欧 - 复核修复: 修正内容命中危险门控时返回 rejected 警告, 与写入侧安全口径一致。
# 2026-12-01 opencode - 写入 subject 未给时由标题自动生成(实体+属性主题), 不再默认 None,
#   使冲突消解/同主题扩召回/实体索引基于 subject 真正生效; 工具契约同步为"留空按标题生成"。
# 2026-12-01 opencode - forget NOT_FOUND 文案精确化: 删除对已移除条目返回 false(store 侧补状态守卫),
#   工具侧据实提示"不存在或已移除", 避免把已移除误报为不存在。
# 2026-12-01 opencode - create_memory 组装改走 kind 策略单口(build_candidate), 与 ingest/consolidate 同口径。
# 2026-12-01 opencode - 写入引导文案整改: search 0 命中 hint 说明候选不进检索域(写前查重由写入口去重内建),
#   write/update 危险拒绝 hint 精确到"涉路径或commit的运维叙述改写为不含路径的说明性文字", 对齐门控拒绝场景。
# 2026-12-01 opencode - 工具统一动词前置命名: search_memory/get_memory/create_memory/update_memory/delete_memory,
#   全仓同步函数名、注册名、Schema、描述、llm_data action.tool/tool_zh、__all__、observation_formatter 分支与测试引用。
# 2026-12-01 opencode - 五个记忆工具 docstring 详化: 逐个补齐「功能说明 / 入口参数精要 / 返回信息精要」,
#   与实现契约(_item_brief/_item_detail/data 结果主体/llm_data 三态)逐字段对齐, 供模型调用前准确理解入口与落地。

# 2026-12-01 opencode - create_memory/update_memory docstring 的 entity_type 名称对照与 agent_schema 标准串一致:
#   fact=事实, preference=偏好, episode=情景事件, procedure=操作步骤。
# 2026-12-01 opencode - kind 标识符对齐业界四分: fact→semantic, episode→episodic, procedure→procedural
#   (preference 不变); 标准串更新为 semantic=语义事实, preference=用户偏好, episodic=情景事件, procedural=操作步骤。
# 2026-12-01 opencode - 五工具接入语义句柄自纠错: get/update/delete 入参非精确 id 时先经 store.resolve_mem_handle
#   归一化/语义片段匹配, 唯一命中自动纠正并回告、多命中告候选、零命中给最近似; update_memory 纠正信息落 data.resolved_from。
# 2026-12-01 opencode - get/update/delete/create 工具合并为单 atxn 闭包: 解析(resolve_mem_handle)与读写同事务原子完成,
#   消除原"解析一次事务 + 操作再一次事务"的两次往返与非原子窗口; 删除透传 _resolve_mem_handle(直接调 store.resolve_mem_handle)。
# 2026-12-02 opencode - 撤回 12-01「未给 tags 由标题自动生成 subject」的错误决策并根治:
#   subject 是 supersede/同主题扩召回/graph 的破坏性语义键, 标题前缀不是主题; 臆造会把前缀相同、实为不同事实
#   的条目误判同主题而被 supersede 静默丢一条。改为只认显式 tags, 未给即 None(仅参与全文归一去重), 契约/文案同步。
# 2026-12-02 opencode - 术语与错误码对齐: 软废弃/候选→移除/待确认记忆, 危险提示"拒绝写入"→"拦截写入";
#   错误码随工具动词改 ERR_MEMORY_READ/WRITE/FORGET→ERR_MEMORY_GET/CREATE/DELETE, 仅命名与文案, 逻辑不变。
# 2026-12-02 老杨 - 复核整改: delete_memory 的 tool_zh 与 summary 动词"遗忘记忆"改"删除记忆",
#   与工具名 delete_memory、其余四工具 tool_zh 直译规律及 summary 动词取 tool_zh 的契约一致; 逻辑不变。
"""记忆工具（二期）：模型主动检索/读取/创建记忆（待确认门控）。"""
import logging
import time as _time_mod
from typing import Any, Dict, List, Optional

from app.services.memory.models import MemoryItem
from app.tools.tool_constants import (
    ERR_MEMORY_CREATE,
    ERR_MEMORY_DELETE,
    ERR_MEMORY_GET,
    ERR_MEMORY_NOT_FOUND,
    ERR_MEMORY_SEARCH,
    ERR_MEMORY_UPDATE,
    ERR_PARAMETER_EMPTY,
    ERR_PARAMETER_INVALID,
)
from app.tools.tool_response import build_error, build_success, build_warning

logger = logging.getLogger(__name__)

_CAVEAT = "记忆是历史参考，与当前状态冲突时以当前为准。"


def _read_hint(status: str) -> str:
    """按记忆状态给出读取后的下一步建议（让 LLM 知道该条能否直接引用）。"""
    if status == "candidate":
        return "该记忆为待确认，尚未生效、不参与检索；需用户确认后才可引用"
    if status == "active":
        return f"该记忆已生效，可直接引用；如需修改用 update_memory，如需移除用 delete_memory。{_CAVEAT}"
    if status == "rejected":
        return "该记忆已移除，不再召回，仅供审计查看"
    if status == "superseded":
        return "该记忆已被新版本取代，请改用 superseded_by 指向的最新条目"
    return _CAVEAT


def _write_hint(status: str, mem_handle: str) -> str:
    """按写入落地状态给出下一步建议（待确认 / 已生效可引用）。"""
    if status == "candidate":
        return (f"待用户确认后生效，待确认记忆不参与检索；可稍后 get_memory({mem_handle}) 核对，"
                f"或提示用户确认。{_CAVEAT}")
    if status == "active":
        return f"已生效并参与检索；如需修改用 update_memory，如需移除用 delete_memory。{_CAVEAT}"
    return _CAVEAT


# 工具写入来源固定 agent_inferred：不接受模型自证，避免绕过确认直写 active。
# 与 agent_schema 的 Literal 及 models.MemoryItem.kind 保持一致；工具可能被直接调用而绕过 Pydantic，故此处再兜一道。
_VALID_SCOPES = ("global", "project", "session")
_VALID_KINDS = ("semantic", "preference")

# 工具级描述统一在 agent_register.AGENT_TOOL_DESCRIPTIONS(遵循全仓 register 描述字典惯例)。


def _item_brief(item: MemoryItem) -> Dict[str, Any]:
    return {
        "mem_handle": item.mem_handle, "scope": item.scope, "entity_type": item.kind,
        "title": item.title, "content": item.content, "tags": item.subject,
        "confidence": item.confidence, "importance": item.importance,
        "source_ref": item.source_ref, "status": item.status,
    }


def _item_detail(item: MemoryItem) -> Dict[str, Any]:
    """单条全文契约：在简要字段上补齐源类型、双时态与使用统计（get_memory 用）。

    不暴露 content_hash 与 structured：前者是内部去重 hash、后者是原始 JSON 记账，
    对 LLM 判断与前端展示均无意义，属 data 噪音；取代关系已由 superseded_by 表达。
    """
    detail = _item_brief(item)
    detail.update({
        "source_type": item.source_type,
        "valid_from": item.valid_from,
        "valid_to": item.valid_to,
        "recorded_at": item.recorded_at,
        "superseded_by": item.superseded_by,
        "last_used_at": item.last_used_at,
        "use_count": item.use_count,
    })
    return detail


def _elapsed_ms(t0: float) -> int:
    return int((_time_mod.perf_counter() - t0) * 1000)


def _build_search_memory_llm_data(exec_code: str, duration_ms: int, query: str = "",
                                  scope: str = "", scope_ref: str = "",
                                  hit_count: int = 0, code: str = ERR_MEMORY_SEARCH,
                                  detail: str = "", hint: str = "") -> Dict[str, Any]:
    """search_memory 的 llm_data 三态构建（helper 只返 raw dict）。"""
    params: Dict[str, Any] = {"query": query}
    if scope:
        params["scope"] = scope
    if scope_ref:
        params["scope_ref"] = scope_ref
    if exec_code == "error":
        status = {"exec_code": "error", "message": "失败", "code": code,
                  "detail": detail, "hint": hint or "请提供检索关键词后重试"}
        summary = f"检索记忆，失败：{detail}"
        metrics: Dict[str, Any] = {}
    else:
        status = {"exec_code": "success", "message": "成功", "code": "",
                  "detail": "", "hint": hint}
        summary = f"检索记忆，成功：命中 {hit_count} 条"
        metrics = {"hit_count": {"value": hit_count, "text": f"{hit_count} 条"}}
    return {
        "summary": summary,
        "action": {"tool": "search_memory", "tool_zh": "检索记忆", "params": params},
        "status": status,
        "duration_ms": duration_ms,
        "metrics": metrics,
    }


def _build_get_memory_llm_data(exec_code: str, duration_ms: int, mem_handle: str = "",
                                title: str = "", content_chars: int = 0,
                                code: str = ERR_MEMORY_GET, detail: str = "",
                                hint: str = "") -> Dict[str, Any]:
    """get_memory 的 llm_data 三态构建（helper 只返 raw dict）。"""
    if exec_code == "error":
        status = {"exec_code": "error", "message": "失败", "code": code,
                  "detail": detail,
                  "hint": hint or "请确认 mem_handle 来自 search_memory 或 create_memory 结果"}
        summary = f"获取记忆，失败：{detail}"
        metrics: Dict[str, Any] = {}
    else:
        status = {"exec_code": "success", "message": "成功", "code": "",
                  "detail": "", "hint": hint}
        label = f"{mem_handle}「{title}」" if title else mem_handle
        summary = f"获取记忆，成功：条目 {label}"
        metrics = {"content_chars": {"value": content_chars, "text": f"{content_chars} 字符"}}
    return {
        "summary": summary,
        "action": {"tool": "get_memory", "tool_zh": "获取记忆",
                   "params": {"mem_handle": mem_handle}},
        "status": status,
        "duration_ms": duration_ms,
        "metrics": metrics,
    }


def _build_create_memory_llm_data(exec_code: str, duration_ms: int, title: str = "",
                                 entity_type: str = "", scope: str = "",
                                 tags: Optional[str] = None,
                                 importance: Optional[float] = None,
                                 item_status: str = "", content_chars: int = 0,
                                 code: str = ERR_MEMORY_CREATE, detail: str = "",
                                 hint: str = "") -> Dict[str, Any]:
    """create_memory 的 llm_data 三态构建（helper 只返 raw dict）。"""
    params: Dict[str, Any] = {"title": title}
    if entity_type:
        params["entity_type"] = entity_type
    if scope:
        params["scope"] = scope
    if tags:
        params["tags"] = tags
    if importance is not None:
        params["importance"] = importance
    if exec_code == "error":
        status = {"exec_code": "error", "message": "失败", "code": code,
                  "detail": detail, "hint": hint or "请检查 content 后重试"}
        summary = f"创建记忆，失败：{detail}"
    elif exec_code == "warning":
        status = {"exec_code": "warning", "message": "完成但有警告", "code": code,
                  "detail": detail, "hint": hint}
        summary = f"创建记忆，警告：{detail}"
    else:
        status = {"exec_code": "success", "message": "成功", "code": "",
                  "detail": "", "hint": hint}
        if item_status == "candidate":
            summary = f"创建记忆，成功：已保存为待确认记忆「{title}」"
        elif item_status == "active":
            summary = f"创建记忆，成功：已保存并生效「{title}」（同内容已存在，未重复写入）"
        else:
            summary = f"创建记忆，成功：已保存为 {item_status or '待确认'}「{title}」"
    metrics = {} if exec_code == "error" else {
        "content_chars": {"value": content_chars, "text": f"{content_chars} 字符"}}
    return {
        "summary": summary,
        "action": {"tool": "create_memory", "tool_zh": "创建记忆", "params": params},
        "status": status,
        "duration_ms": duration_ms,
        "metrics": metrics,
    }


def _build_update_memory_llm_data(exec_code: str, duration_ms: int, mem_handle: str = "",
                                  revised_from: str = "", item_status: str = "",
                                  auto_superseded: bool = False,
                                  unchanged: bool = False, amended: bool = False,
                                  code: str = ERR_MEMORY_UPDATE,
                                  detail: str = "", hint: str = "") -> Dict[str, Any]:
    """update_memory 的 llm_data 三态构建（helper 只返 raw dict）。

    变更类型（amended/unchanged/revised/conflict/rejected）是结果主体，落在调用方 data.change_type；
    本层不重复，metrics 只留量（update 无量，恒空）。
    """
    params: Dict[str, Any] = {"mem_handle": mem_handle}
    if revised_from and revised_from != mem_handle:
        params["revised_from"] = revised_from
    if exec_code == "error":
        status = {"exec_code": "error", "message": "失败", "code": code,
                  "detail": detail, "hint": hint or "请确认 mem_handle 与待修改字段后重试"}
        summary = f"更新记忆，失败：{detail}"
    elif exec_code == "warning":
        status = {"exec_code": "warning", "message": "完成但有警告", "code": code,
                  "detail": detail, "hint": hint}
        summary = f"更新记忆，警告：{detail}"
    else:
        status = {"exec_code": "success", "message": "成功", "code": "",
                  "detail": "", "hint": hint}
        if unchanged:
            summary = "更新记忆，成功：内容与标注均与原条目一致，未产生变更"
        elif amended:
            summary = ("更新记忆，成功：已就地更新标注（标题/标签/重要性），记忆内容未变；"
                       "改动已留审计可回滚")
        elif auto_superseded:
            summary = (f"更新记忆，成功：已用修正版本替换原待确认记忆（{item_status or '待确认'}），"
                       f"旧待确认记忆已作废，新待确认记忆待用户确认后生效")
        else:
            summary = (f"更新记忆，成功：已生成修正待确认记忆（{item_status or '待确认'}），"
                       f"待用户确认后替换原条目 {revised_from}")
    return {
        "summary": summary,
        "action": {"tool": "update_memory", "tool_zh": "更新记忆", "params": params},
        "status": status,
        "duration_ms": duration_ms,
        "metrics": {},
    }


def _build_delete_memory_llm_data(exec_code: str, duration_ms: int, mem_handle: str = "",
                                  code: str = ERR_MEMORY_DELETE, detail: str = "",
                                  hint: str = "") -> Dict[str, Any]:
    """delete_memory 的 llm_data 三态构建（helper 只返 raw dict）。"""
    if exec_code == "error":
        status = {"exec_code": "error", "message": "失败", "code": code,
                  "detail": detail, "hint": hint or "请确认 mem_handle 后重试"}
        summary = f"删除记忆，失败：{detail}"
    else:
        status = {"exec_code": "success", "message": "成功", "code": "",
                  "detail": "", "hint": hint}
        summary = f"删除记忆，成功：记忆条目 {mem_handle} 已移除，不再召回"
    return {
        "summary": summary,
        "action": {"tool": "delete_memory", "tool_zh": "删除记忆",
                   "params": {"mem_handle": mem_handle}},
        "status": status,
        "duration_ms": duration_ms,
        "metrics": {},
    }


async def search_memory(query: str, scope: Optional[str] = None,
                        scope_ref: Optional[str] = None,
                        top_k: Optional[int] = None) -> Dict[str, Any]:
    """检索记忆：与注入层同一 retrieve.search 入口，不另造检索逻辑。

    功能：
        按关键词在已生效记忆（status=active、双时态有效）中做双 FTS 混合检索 + LIKE 兜底 +
        同 subject 扩召回 + 配置化打分取 top_k。待确认（candidate）不进检索域，写入查重由写入口
        去重内建，故 0 命中不代表内容可重复写入由本工具判断。记忆是历史参考，与当前状态冲突时以当前为准。

    入口参数：
        query：必填，非空检索关键词（用户偏好/历史事实/操作流程等）；空白直接返回 ERR_PARAMETER_EMPTY。
        scope：可选，global/project/session 限定检索范围；为空不限定。
        scope_ref：可选，project 传项目根路径、session 传会话 id；session 未传时自动绑定当前会话
            （无会话 id 绑空串，避免退化为跨会话检索）。
        top_k：可选，命中上限；缺省由 retrieve 配置决定。

    返回信息：
        成功：data.results 为条目摘要列表，每条含 mem_handle/scope/entity_type/title/content/tags/
            confidence/importance/source_ref/status；llm_data 带 summary/action/status/duration_ms/
            metrics.hit_count。结果已含正文可直接参考，需来源类型/双时态/取代链等完整字段转 get_memory。
        失败：build_error，query 空取 ERR_PARAMETER_EMPTY、检索异常取 ERR_MEMORY_SEARCH（降级不抛任务失败）。
    """
    t0 = _time_mod.perf_counter()
    query = (query or "").strip()
    if not query:
        return build_error(
            data={},
            llm_data=_build_search_memory_llm_data(
                "error", _elapsed_ms(t0), code=ERR_PARAMETER_EMPTY,
                detail="query 不能为空",
                hint="请提供检索关键词（如用户偏好/历史事实/操作流程）后重试"),
        )
    _scope = (scope or "").strip() or None
    # 引用去空白并归一(None=不限定范围引用)；会话范围未给引用时绑定当前会话，防止串到其它会话。
    #   无会话 id 时绑空串(而非 None)，避免退化为全范围跨会话检索。
    scope_ref = (scope_ref or "").strip() or None
    if _scope == "session" and scope_ref is None:
        from app.tools.context import get_current_session_id
        scope_ref = get_current_session_id() or ""
    try:
        from app.db.database import db
        from app.services.memory import retrieve

        def _run(conn):
            return retrieve.search(conn, query, scope=_scope, scope_ref=scope_ref, top_k=top_k)

        items = await db.atxn("chat", _run)
    except Exception as e:  # noqa: BLE001 - 检索失败降级为错误契约, 不让任务失败
        logger.warning(f"[memory] search_memory 失败: {type(e).__name__}: {e!r}")
        return build_error(
            data={},
            llm_data=_build_search_memory_llm_data(
                "error", _elapsed_ms(t0), query=query, scope=_scope or "",
                code=ERR_MEMORY_SEARCH, detail=f"记忆检索失败: {type(e).__name__}",
                hint="可稍后重试；持续失败请检查数据库与检索索引状态"),
        )
    results = [_item_brief(i) for i in items]
    return build_success(
        data={"results": results},
        llm_data=_build_search_memory_llm_data(
            "success", _elapsed_ms(t0), query=query, scope=_scope or "",
            scope_ref=scope_ref or "", hit_count=len(results),
            hint=("结果已含正文可直接参考；如需来源类型、有效时态、取代链等完整字段用 get_memory 查看；"
                  f"{_CAVEAT}"
                  if results else
                  "未命中相关记忆(仅检索已生效记忆, 待确认不进检索域, 写入查重由写入口去重内建)；"
                  "可换关键词或放宽 scope 后重试，或直接按当前信息处理")),
    )


async def get_memory(mem_handle: str) -> Dict[str, Any]:
    """读单条记忆全文（含来源溯源字段）。

    功能：
        按 mem_handle 取单条记忆完整字段，含来源类型、双时态、取代链与使用统计，可查看任意状态
        （candidate/active/rejected/superseded 等）。id 来自 search_memory/create_memory/update_memory
        返回，非必须先 search。记忆是历史参考，与当前状态冲突时以当前为准。

    入口参数：
        mem_handle：必填，目标条目 id；空白直接返回 ERR_PARAMETER_EMPTY。

    返回信息：
        成功：data.item 为条目详情 = 摘要字段（mem_handle/scope/entity_type/title/content/tags/
            confidence/importance/source_ref/status）+ source_type/valid_from/valid_to/recorded_at/
            superseded_by/last_used_at/use_count；不含 content_hash 与 structured 原始 JSON（内部噪音）。
            llm_data 带 status.hint（按 status 给出能否直接引用/如何转 update/delete）。
        失败：build_error，条目不存在取 ERR_MEMORY_NOT_FOUND、读取异常取 ERR_MEMORY_GET。
    """
    t0 = _time_mod.perf_counter()
    _id = (mem_handle or "").strip()
    if not _id:
        return build_error(
            data={},
            llm_data=_build_get_memory_llm_data(
                "error", _elapsed_ms(t0), code=ERR_PARAMETER_EMPTY,
                detail="mem_handle 不能为空",
                hint="请提供 mem_handle（可由 search_memory 或 create_memory 返回获得）"),
        )
    try:
        from app.db.database import db
        from app.services.memory import store

        def _run(conn):
            meta = store.resolve_mem_handle(conn, _id)
            if meta["mem_handle"] is None:
                return meta, None
            return meta, store.get_item(conn, meta["mem_handle"])

        meta, item = await db.atxn("chat", _run)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[memory] get_memory 失败: {type(e).__name__}: {e!r}")
        return build_error(
            data={},
            llm_data=_build_get_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=_id, code=ERR_MEMORY_GET,
                detail=f"记忆读取失败: {type(e).__name__}",
                hint="可稍后重试；持续失败请检查数据库状态"),
        )
    if item is None:
        candidates = meta.get("candidates") or []
        hint = "请用 search_memory 获取有效 mem_handle 后重试"
        if candidates:
            hint = (f"未找到「{_id}」；最相近的记忆条目：{'、'.join(candidates)}，"
                    "请确认后用其中 id 重试")
        return build_error(
            data={},
            llm_data=_build_get_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=_id, code=ERR_MEMORY_NOT_FOUND,
                detail=f"记忆条目不存在或无法唯一定位: {_id}", hint=hint),
        )
    hint = _read_hint(item.status)
    if not meta["exact"]:
        hint = f"已将「{_id}」自动匹配到 {item.mem_handle}；{hint}"
    return build_success(
        data={"item": _item_detail(item)},
        llm_data=_build_get_memory_llm_data(
            "success", _elapsed_ms(t0), mem_handle=item.mem_handle, title=item.title,
            content_chars=len(item.content or ""), hint=hint),
    )


async def create_memory(content: str, title: Optional[str] = None, entity_type: str = "semantic",
                       tags: Optional[str] = None, scope: str = "global", scope_ref: str = "",
                       importance: float = 0.5) -> Dict[str, Any]:
    """写记忆（生成待确认）：走 write_gate 门控，绝不绕过确认直写 active。

    功能：
        新建一条记忆，经 build_candidate 归一化 + write_gate.propose_candidate 门控落库，来源固定
        agent_inferred（模型不可自证），按 (scope, scope_ref, kind, content_hash) 去重。涉路径/凭据/
        破坏性操作被门控一票否决，只留脱敏审计壳。普通写入落地为 candidate 待用户确认后生效、
        不参与检索；确认由用户侧 confirm_items 完成。

    入口参数：
        content：必填，记忆正文；空白直接返回 ERR_PARAMETER_EMPTY。
        title：可选，标题；缺省取 content 前 40 字符。
        entity_type：可选，缺省 semantic，非法值回落 semantic 并告警；类型仅 semantic=语义事实, preference=用户偏好（情景事件/操作步骤由系统实时派生，不可手写）。
        tags：可选，单个主题标签（建议显式提供「实体+属性」）；系统仅以此字段作 subject，
            留空则该条不参与同主题冲突消解/扩召回，只按正文归一去重（不臆造主题）。
        scope：可选枚举 global/project/session，缺省 global；非法回落 global；project 缺 scope_ref 回落
            global 并告警；session 缺 scope_ref 取当前会话 id。
        scope_ref：可选，project 传项目根路径、session 传会话 id。
        importance：可选，重要性 0~1，缺省 0.5。

    返回信息：
        成功：data = mem_handle/status/title/entity_type/tags/importance；status 通常为 candidate，
            llm_data 带 _write_hint 说明待确认及后续 read/update/delete 用法。
        警告：门控判 rejected（危险内容）或枚举回落时走 build_warning（data 带同类字段，
            详情区分「敏感内容拒绝」与「非法枚举已回落」）。
        失败：build_error，内容空取 ERR_PARAMETER_EMPTY、写入异常取 ERR_MEMORY_CREATE。
    """
    t0 = _time_mod.perf_counter()
    _content = (content or "").strip()
    if not _content:
        return build_error(
            data={},
            llm_data=_build_create_memory_llm_data(
                "error", _elapsed_ms(t0), title=(title or "").strip(), scope=scope,
                code=ERR_PARAMETER_EMPTY, detail="content 不能为空",
                hint="请提供非空的 content 后重试"),
        )
    # 标题缺省由正文开头片段生成：存储层 title 非空，同时不强制模型额外填写。
    _title = (title or "").strip() or _content[:40].replace("\n", " ")
    # 枚举白名单守卫：工具可被直接调用绕过 Pydantic，非法值在此归位并汇总为 warning。
    warnings: List[str] = []
    kind = (entity_type or "semantic").strip()
    if kind not in _VALID_KINDS:
        warnings.append(f"entity_type={kind!r} 非法，已回落为 semantic")
        kind = "semantic"
    # subject 是破坏性操作的唯一语义键(冲突消解 supersede / 同主题扩召回 / graph 连边), 只认显式 tags,
    # 严禁从正文/标题臆造: 标题前缀不是主题, 拿它当 subject 会把"开头相同、实为不同事实"的条目误判同主题
    # 并被 supersede 静默丢掉一条。未给 tags 即 None, 该条只参与全文归一去重、不做同主题收敛。
    subject = (tags or "").strip() or None
    # 工具写入来源固定 agent_inferred：不接受模型自证，杜绝经工具直写 active。
    source_type = "agent_inferred"
    scope = (scope or "global").strip()
    if scope not in _VALID_SCOPES:
        warnings.append(f"scope={scope!r} 非法，已回落为 global")
        scope = "global"
    # 范围与来源绑定当前任务上下文：session 缺省用会话 id；project 缺引用则写入后无法按项目检索命中，
    #   回落 global 并告警；global 的 scope_ref 清空由 write_gate.propose_candidate 唯一分派，此处不重复。
    #   来源记为当前 task_id 供候选确认闭环按会话归属检索。
    from app.tools.context import get_current_session_id, get_current_task_id
    task_id = get_current_task_id() or ""
    scope_ref = (scope_ref or "").strip()
    if scope == "session" and not scope_ref:
        scope_ref = get_current_session_id() or ""
    elif scope == "project" and not scope_ref:
        warnings.append("scope=project 缺少 scope_ref，已回落为 global（否则写入后无法按项目检索命中）")
        scope = "global"
    try:
        from app.db.database import db
        from app.services.memory import candidate as kind_policy
        from app.services.memory import store, write_gate

        def _run(conn):
            mem_handle = write_gate.propose_candidate(
                conn, kind_policy.build_candidate(
                    kind, content=_content, source_type=source_type,
                    scope=scope, scope_ref=scope_ref, title=_title, subject=subject,
                    importance=importance, source_ref=task_id or "tool:create_memory"),
                actor="agent", task_id=task_id or None)
            return mem_handle, store.get_item(conn, mem_handle)

        mem_handle, item = await db.atxn("chat", _run)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[memory] create_memory 失败: {type(e).__name__}: {e!r}")
        return build_error(
            data={},
            llm_data=_build_create_memory_llm_data(
                "error", _elapsed_ms(t0), title=_title, entity_type=kind, scope=scope,
                tags=subject, importance=importance, content_chars=len(_content),
                code=ERR_MEMORY_CREATE, detail=f"记忆写入失败: {type(e).__name__}",
                hint="可稍后重试；持续失败请检查数据库状态"),
        )
    status = item.status if item else "candidate"
    data = {
        "mem_handle": mem_handle,
        "status": status,
        "title": item.title if item else _title,
        "entity_type": item.kind if item else kind,
        "tags": item.subject if item else subject,
        "importance": item.importance if item else importance,
    }
    if status == "rejected":
        detail = "；".join(
            warnings + ["内容涉及路径、凭据或破坏性操作，已拦截写入原文，仅保留脱敏审计壳"])
        return build_warning(
            data=data,
            llm_data=_build_create_memory_llm_data(
                "warning", _elapsed_ms(t0), title=_title, entity_type=kind, scope=scope,
                tags=subject, importance=importance, item_status=status,
                content_chars=len(_content), code="", detail=detail,
                hint="请勿在记忆中写入凭据/敏感路径/破坏性指令；涉路径或commit的运维叙述请改写为不含路径的说明性文字后重试"),
        )
    if warnings:
        return build_warning(
            data=data,
            llm_data=_build_create_memory_llm_data(
                "warning", _elapsed_ms(t0), title=_title, entity_type=kind, scope=scope,
                tags=subject, importance=importance, item_status=status,
                content_chars=len(_content), code=ERR_PARAMETER_INVALID,
                detail="；".join(warnings),
                hint="已按合法默认值落地；如需精确控制请使用 schema 允许的枚举值"),
        )
    return build_success(
        data=data,
        llm_data=_build_create_memory_llm_data(
            "success", _elapsed_ms(t0), title=_title, entity_type=kind, scope=scope,
            tags=subject, importance=importance, item_status=status,
            content_chars=len(_content), hint=_write_hint(status, mem_handle)),
    )


async def update_memory(mem_handle: str, content: Optional[str] = None,
                        title: Optional[str] = None, entity_type: Optional[str] = None,
                        tags: Optional[str] = None,
                        importance: Optional[float] = None) -> Dict[str, Any]:
    """修正已存在记忆：走 write_gate.revise_item 生成待确认记忆，绝不直改 active。

    功能：
        对指定 mem_handle 提出修正，按记忆身份 (kind, content_hash) 分流：
        - 身份变更（content 或 entity_type 改变）：生成修正待确认记忆（structured.revises 链旧条目），
          旧待确认记忆自动 supersede，旧 active 待用户确认后由 revises 链接 supersede；
          新身份与其它活条目完全重合时返回 conflict 警告，不改动原条目。
        - 纯标注变更（title/tags/importance）：_revise_annotations 就地更新并写 amend 审计（可回滚）。
        危险内容只校验本次新引入字段，命中即拒绝。

    入口参数：
        mem_handle：必填，待修正条目 id（可由 search_memory 获得）；空白取 ERR_PARAMETER_EMPTY。
        content：可选，新正文；提供且变化即触发身份变更，不得为空。
        title：可选，新标题。
        entity_type：可选，提供且变化即触发身份变更，非法值忽略并告警；类型仅 semantic=语义事实, preference=用户偏好（情景事件/操作步骤由系统实时派生，不可改为此类）。
        tags：可选，新主题标签。
        importance：可选，新重要性。
        以上 content/title/entity_type/tags/importance 至少提供一个，否则 ERR_PARAMETER_EMPTY。

    返回信息：
        成功：data = mem_handle（可能为新待确认 id）/status/revised_from/change_type；
            change_type ∈ amended（就地改标注）/unchanged（无变化）/revised（生成修正待确认），
            身份变更修正另带 auto_superseded（旧待确认是否已自动作废）。
        警告：change_type = conflict（与他条重合，带 conflict_with）或 rejected（危险内容），data 仍带识别字段。
        失败：build_error，条目不存在取 ERR_MEMORY_NOT_FOUND、正文被清空取 ERR_PARAMETER_EMPTY、
            更新异常取 ERR_MEMORY_UPDATE。
    """
    t0 = _time_mod.perf_counter()
    _id = (mem_handle or "").strip()
    if not _id:
        return build_error(
            data={},
            llm_data=_build_update_memory_llm_data(
                "error", _elapsed_ms(t0), code=ERR_PARAMETER_EMPTY,
                detail="mem_handle 不能为空",
                hint="请提供要修正的 mem_handle（可由 search_memory 获得）"),
        )
    # 只收集显式传入的字段，避免用缺省值覆盖原条目未提及的内容。
    changes: Dict[str, Any] = {}
    if content is not None:
        changes["content"] = content
    if title is not None:
        changes["title"] = title
    warnings: List[str] = []
    if entity_type is not None:
        kind = entity_type.strip()
        if kind not in _VALID_KINDS:
            warnings.append(f"entity_type={kind!r} 非法，已忽略该字段")
        else:
            changes["kind"] = kind
    if tags is not None:
        changes["subject"] = tags.strip() or None
    if importance is not None:
        changes["importance"] = importance
    if not changes:
        return build_error(
            data={},
            llm_data=_build_update_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=_id, code=ERR_PARAMETER_EMPTY,
                detail="至少提供一个待修改字段（content/title/entity_type/tags/importance）",
                hint="请传入需要修改的字段；无需修改请勿调用本工具"),
        )
    from app.tools.context import get_current_task_id
    task_id = get_current_task_id() or ""
    orig_handle = _id
    try:
        from app.db.database import db
        from app.services.memory import store, write_gate

        def _run(conn):
            meta = store.resolve_mem_handle(conn, _id)
            if meta["mem_handle"] is None:
                return meta, None
            return meta, write_gate.revise_item(
                conn, meta["mem_handle"], changes, actor="agent", task_id=task_id or None)

        meta, result = await db.atxn("chat", _run)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[memory] update_memory 失败: {type(e).__name__}: {e!r}")
        return build_error(
            data={},
            llm_data=_build_update_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=orig_handle, code=ERR_MEMORY_UPDATE,
                detail=f"记忆更新失败: {type(e).__name__}",
                hint="可稍后重试；持续失败请检查数据库状态"),
        )
    if meta["mem_handle"] is None:
        candidates = meta.get("candidates") or []
        hint = "请用 search_memory 获取有效 mem_handle 后重试"
        if candidates:
            hint = (f"未找到「{orig_handle}」；最相近的记忆条目：{'、'.join(candidates)}，"
                    "请确认后用其中 id 重试")
        return build_error(
            data={},
            llm_data=_build_update_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=orig_handle, code=ERR_MEMORY_NOT_FOUND,
                detail=f"记忆条目不存在或无法唯一定位: {orig_handle}", hint=hint),
        )
    _id = meta["mem_handle"]
    if result is None:
        return build_error(
            data={},
            llm_data=_build_update_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=_id, code=ERR_MEMORY_NOT_FOUND,
                detail=f"记忆条目不存在: {_id}",
                hint="请用 search_memory 获取有效 mem_handle 后重试"),
        )
    if result.get("error") == "empty_content":
        return build_error(
            data={},
            llm_data=_build_update_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=_id, code=ERR_PARAMETER_EMPTY,
                detail="修正后的 content 为空，无法定位原内容",
                hint="修正需提供非空 content；如需移除整条记忆请用 delete_memory"),
        )
    if result.get("error") == "dangerous_content":
        return build_warning(
            data={"mem_handle": _id, "revised_from": _id, "change_type": "rejected"},
            llm_data=_build_update_memory_llm_data(
                "warning", _elapsed_ms(t0), mem_handle=_id, revised_from=_id,
                detail="修正内容涉及路径、凭据或破坏性操作，已拦截写入",
                hint="请勿在记忆中写入凭据/敏感路径/破坏性指令；涉路径或commit的运维叙述请改写为不含路径的说明性文字后重试"),
        )
    revised_from = result["revised_from"]
    if "conflict_with" in result:
        other_id = result["conflict_with"]
        return build_warning(
            data={"mem_handle": _id, "revised_from": revised_from,
                  "change_type": "conflict", "conflict_with": other_id},
            llm_data=_build_update_memory_llm_data(
                "warning", _elapsed_ms(t0), mem_handle=_id, revised_from=revised_from,
                detail=f"修正后的正文/类型与另一条记忆（{other_id}）完全重合，未修改原记忆",
                hint="如需合并重复记忆，请先 delete_memory 其中一条后重新 create_memory；或调整修正内容"),
        )
    new_handle = result["mem_handle"]
    new_status = result["status"]
    data = {"mem_handle": new_handle, "status": new_status,
            "revised_from": revised_from, "change_type": "revised"}
    if not meta["exact"]:
        data["resolved_from"] = orig_handle
    if result.get("amended"):
        data["change_type"] = "amended"
        if warnings:
            return build_warning(
                data=data,
                llm_data=_build_update_memory_llm_data(
                    "warning", _elapsed_ms(t0), mem_handle=_id, revised_from=revised_from,
                    amended=True, code=ERR_PARAMETER_INVALID,
                    detail="；".join(warnings),
                    hint="标注已就地更新并留审计；非法实体类型已忽略，其余改动已生效"),
            )
        return build_success(
            data=data,
            llm_data=_build_update_memory_llm_data(
                "success", _elapsed_ms(t0), mem_handle=_id, revised_from=revised_from,
                amended=True,
                hint="标注已就地更新并留审计，内容未变；如需撤销可按审计记录恢复"),
        )
    if result.get("unchanged"):
        data["change_type"] = "unchanged"
        if warnings:
            return build_warning(
                data=data,
                llm_data=_build_update_memory_llm_data(
                    "warning", _elapsed_ms(t0), mem_handle=_id,
                    unchanged=True, code=ERR_PARAMETER_INVALID, detail="；".join(warnings),
                    hint="内容与标注均无变化（非法实体类型已忽略），无需重复调用"),
            )
        return build_success(
            data=data,
            llm_data=_build_update_memory_llm_data(
                "success", _elapsed_ms(t0), mem_handle=_id,
                unchanged=True, hint="内容与标注均未变化，无需重复调用"),
        )
    if new_status == "rejected":
        detail = "；".join(
            warnings + ["修正内容涉及路径、凭据或破坏性操作，已拦截写入原文"])
        return build_warning(
            data=data,
            llm_data=_build_update_memory_llm_data(
                "warning", _elapsed_ms(t0), mem_handle=new_handle, revised_from=revised_from,
                item_status=new_status, code="", detail=detail,
                hint="请勿在记忆中写入凭据/敏感路径/破坏性指令；涉路径或commit的运维叙述请改写为不含路径的说明性文字后重试"),
        )
    if warnings:
        return build_warning(
            data=data,
            llm_data=_build_update_memory_llm_data(
                "warning", _elapsed_ms(t0), mem_handle=new_handle, revised_from=revised_from,
                item_status=new_status, code=ERR_PARAMETER_INVALID,
                detail="；".join(warnings),
                hint="已忽略非法实体类型；其余字段已按修正待确认记忆落地"),
        )
    _auto_sup = bool(result.get("auto_superseded"))
    data["auto_superseded"] = _auto_sup
    _revised_hint = ("已用修正版本替换原待确认记忆（旧待确认记忆自动作废），新待确认记忆待用户确认后生效"
                     if _auto_sup else
                     f"待用户确认后替换原条目 {revised_from} 生效。{_CAVEAT}")
    return build_success(
        data=data,
        llm_data=_build_update_memory_llm_data(
            "success", _elapsed_ms(t0), mem_handle=new_handle,
            revised_from=revised_from, item_status=new_status,
            auto_superseded=_auto_sup, hint=_revised_hint),
    )


async def delete_memory(mem_handle: str) -> Dict[str, Any]:
    """遗忘一条记忆：移除（status→rejected），不再召回，保留审计可恢复。

    功能：
        调 write_gate.forget_item → store.delete_item(action="forget")，把条目状态置 rejected，
        检索与注入不再召回；不物理删除，memory_audit 留链可经管理页 restore_item 恢复为 candidate。
        对已移除/不存在条目返回 false。

    入口参数：
        mem_handle：必填，要遗忘的条目 id（可由 search_memory/get_memory 获得）；空白取 ERR_PARAMETER_EMPTY。

    返回信息：
        成功：data = {mem_handle, status="rejected"}，llm_data 说明已移除、保留审计、不提供物理删除。
        失败：build_error，条目不存在或已移除取 ERR_MEMORY_NOT_FOUND、遗忘异常取 ERR_MEMORY_DELETE。
    """
    t0 = _time_mod.perf_counter()
    _id = (mem_handle or "").strip()
    if not _id:
        return build_error(
            data={},
            llm_data=_build_delete_memory_llm_data(
                "error", _elapsed_ms(t0), code=ERR_PARAMETER_EMPTY,
                detail="mem_handle 不能为空",
                hint="请提供要遗忘的 mem_handle（可由 search_memory 或 get_memory 获得）"),
        )
    from app.tools.context import get_current_task_id
    task_id = get_current_task_id() or ""
    orig_handle = _id
    try:
        from app.db.database import db
        from app.services.memory import store, write_gate

        def _run(conn):
            meta = store.resolve_mem_handle(conn, _id)
            if meta["mem_handle"] is None:
                return meta, None
            return meta, write_gate.forget_item(
                conn, meta["mem_handle"], actor="agent", task_id=task_id or None)

        meta, ok = await db.atxn("chat", _run)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[memory] delete_memory 失败: {type(e).__name__}: {e!r}")
        return build_error(
            data={},
            llm_data=_build_delete_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=orig_handle, code=ERR_MEMORY_DELETE,
                detail=f"记忆遗忘失败: {type(e).__name__}",
                hint="可稍后重试；持续失败请检查数据库状态"),
        )
    if meta["mem_handle"] is None:
        candidates = meta.get("candidates") or []
        hint = "请用 search_memory 获取仍有效的 mem_handle 后重试"
        if candidates:
            hint = (f"未找到「{orig_handle}」；最相近的记忆条目：{'、'.join(candidates)}，"
                    "请确认后用其中 id 重试")
        return build_error(
            data={},
            llm_data=_build_delete_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=orig_handle, code=ERR_MEMORY_NOT_FOUND,
                detail=f"记忆条目不存在或无法唯一定位: {orig_handle}", hint=hint),
        )
    _id = meta["mem_handle"]
    if not ok:
        return build_error(
            data={},
            llm_data=_build_delete_memory_llm_data(
                "error", _elapsed_ms(t0), mem_handle=_id, code=ERR_MEMORY_NOT_FOUND,
                detail=f"记忆条目不存在或已移除: {_id}",
                hint="请用 search_memory 获取仍有效的 mem_handle 后重试"),
        )
    hint = "已移除并保留审计，可从审计恢复；不提供物理删除"
    if not meta["exact"]:
        hint = f"已将「{orig_handle}」自动匹配到 {_id}；{hint}"
    return build_success(
        data={"mem_handle": _id, "status": "rejected"},
        llm_data=_build_delete_memory_llm_data(
            "success", _elapsed_ms(t0), mem_handle=_id, hint=hint),
    )


__all__ = ["search_memory", "get_memory", "create_memory", "update_memory", "delete_memory"]
