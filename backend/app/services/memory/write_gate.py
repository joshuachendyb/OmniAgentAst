# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-30 小欧 - 新建: 写入门控 classify/apply_gate;
#   按 source_type 分派 status/confidence: user_stated=active/1.0, agent_inferred=candidate/0.5,
#   tool_observed=active/0.8(短 TTL), doc_imported=candidate/0.4 禁自动提升;
#   涉路径/凭据/破坏性操作一律 rejected(安全收紧); 外部内容永不自动变高置信。
# 2026-11-30 小欧 - 候选确认闭环: propose_candidate(过门控落库)/confirm_items(显式提升 active/1.0)/
#   reject_items(批量拒绝)/expire_stale_candidates(30 天超时作废), 状态转换唯一入口, 均写审计。
# 2026-11-30 小欧 - 整改: 危险内容拒绝仅作用于外部导入类来源;
#   user_stated/tool_observed 属可信来源不做该过滤; 工具侧已禁止模型自证这两类来源。
# 2026-11-30 小欧 - 补齐隐含表达来源(user_implicit candidate/0.7)与频次提升;
#   拒绝条目落库前脱敏, 只保留可审计壳; 新增候选队列读取/会话确认/收尾提示, 打通候选确认闭环。
# 2026-11-30 小欧 - 收紧路径识别: 只认盘符/UNC/多段绝对路径, 普通斜杠(CI/CD、A/B)不再误拒外部文档。
# 2026-11-30 小欧 - 审计对齐实际落库状态: propose 审计读取库内 status/confidence/source_type,
#   冲突续期后不再把本次门控输入误记成落库状态。
# 2026-11-30 小欧 - 轻确认编排下沉 confirm_phrase_in_session: 短语判定+开关+确认提升收口
#   本层单一入口, start_step 装配层不再内联领域细节(SLAP)。
# 2026-11-30 小欧 - 记忆工具来源固定 agent_inferred 后, 危险内容拒绝由仅 doc_imported 扩到
#   agent_inferred(模型经工具写入的凭据/路径/破坏性指令仍一票否决), 可信来源口径不变。
# 2026-11-30 小欧 - 新增 revise_item(候选制修正)/forget_item(软遗忘); confirm 扩展 revises 链接:
#   修正候选确认时把 structured.revises 指向的旧条目 superseded, 修正不直改 active, 双时态留链。
# 2026-11-30 小欧 - revise 按身份/标注分流: 正文或类型变更(改变 memory 身份)走候选新版本, 仅标注
#   (title/subject/importance)就地更新并写 amend 审计; 新身份与其它条目重合时返回 conflict_with, 不并入
#   他人条目, 消除"纯标注改动静默成功却未落地""修正被并入别的 id"两类静默错误。
# 2026-11-30 小欧 - revise 身份变更分支回带 prev_status/auto_superseded, 供工具层区分"候选已自动替换"
#   与"待确认替换"给出准确结果文案, 不改状态机。
# 2026-11-30 小欧 - 整改: 确认短语匹配剥离「」『』引号, 修复收尾提示「记住」不可确认;
#   confirm_items 推进 last_used_at, 老候选确认后重新进入 TTL 检索窗口(KISS-DIRECT, 不另造状态机)。
# 2026-11-30 小欧 - 来源可达性说明: 工具写入固定 agent_inferred, 严禁模型自证来源(否则绕过候选门控直写 active);
#   user_stated/user_implicit/tool_observed 由任务收尾摄取(ingest)产出, doc_imported 仍为受信摄取预留(暂无入口),
#   对应分支保留为受信摄取通道，非死代码。

# 2026-11-30 小欧 - 三期: 两处 supersede 内联链改复用 store.supersede_item 统一写口(含 valid_to/审计),
#   消除第三条 UPDATE 链, 行为边界(orig=candidate)不变。
# 2026-11-30 小欧 - 复核修复: 修正只校验本次新引入字段的危险内容, 堵住标注变更绕过安全门控;
#   冲突查重只认 active/candidate, 同身份墓碑复用 store.revive_item 复活为候选, 消除修正静默失败。
# 2026-11-30 opencode - 复核修复: reject_items 补 status='candidate' 守卫, 与 confirm_items 对称,
#   避免批量拒绝/超时作废误伤并发已确认成 active 的条目; 非候选一律跳过并计入真实 changed。
# 2026-12-01 opencode - 危险内容拦截由 doc_imported/agent_inferred 扩到全部来源
#   (user_stated/user_implicit/tool_observed 同样一票否决), confirm_items 提升前二次校验,
#   防敏感原文经可信来源或确认链路绕过写入。
# 2026-12-01 opencode - 配套 redact_dangerous: 供系统提炼/摄取产物先脱敏
#   路径/凭据(保留结构)再入库, 脱敏后仍走 classify 全来源拦截, 不放行敏感原文。
# 2026-12-01 opencode - 补业务有效期写入通道: apply_gate 从正文解析"有效期至某日/自某日起"
#   写入 valid_to/valid_from; 与工具观测短 TTL 同源兜底, 显式有效期优先, 缺省不设。
# 2026-12-01 opencode - 10大规范整改: memory_audit 写口统一走 store.audit_log(删除本模块 _audit 重复写口);
#   revise_item 按 SLAP 拆为编排 + _plan_revision/_revise_identity/_revise_annotations 三个单一职责函数(逻辑不变);
#   _BARE_TOKEN_HINT 常量前移消除函数前向引用; 更正来源可达性失实注释(user_stated/user_implicit/tool_observed 经 ingest 可达)。
# 2026-12-01 opencode - 短 TTL 兜底改按 kind 策略(ttl_is_short)分派, 与分类/scope 同表同源;
#   实质所有 kind 均 long 不再设 valid_to, 避免 future-dated 噪声且不误清稳定知识。
# 2026-12-01 opencode - 有效期注释同步: 落库仅 semantic/preference 两类(ttl=long)。
# 2026-12-01 opencode - 记忆工具改名同步: 审计 source_ref 口径已统一为 update_memory, 与工具注册键一致。
# 2026-12-01 opencode - 命名统一: 记忆句柄参数/局部 item_id/memory_id→mem_handle, item_ids→mem_handles,
#   返回体键 memory_id→mem_handle, memory_items.id 列引用与 memory_audit.item_id 联接同步改 mem_handle;
#   局部 new_id→new_handle。行为与状态机不变。
# 2026-12-02 opencode - 术语统一: 超时"降级"→"作废"、软遗忘→遗忘, 仅措辞与日志文案, 状态机与写口不变。
# 2026-12-02 opencode - 确认范围收紧与风险分类: 新增 review_plan, 只有系统无法自行判断真实性的候选
#   才交给人工(模型推断/外部导入/修正覆盖), user_implicit 交由频次与超时自动处理, 不进人工队列;
#   每类附确认原因与确认错的风险说明。状态机与门控落点不变, 仅收敛人工确认面。
# 2026-12-02 老杨 - 复核整改: 安全门控拦截壳标题改"[安全拦截]", 与用户删除条目的"[已移除]"区分,
#   避免不可恢复的安全壳被误认为可恢复删除项; 仅展示文案, 门控与状态机不变。
# 2026-12-02 小欧 - 三堂会审整改: 删除无调用方的 revise_item/forget_item 及三个专属 helper(YAGNI);
#   保留 confirm_items 仍用的 _supersede_revised_target 与 review_plan 的覆写风险分支(处理存量 revises 数据)。
# 2026-12-03 小欧 - 找回 revise_item/_plan_revision/_revise_identity/_revise_annotations(2026-12-02 因无
#   调用方按 YAGNI 删除), 供管理页人工修正: 正文/类型变更走候选新版本+revises 链, 撞活条目报 conflict_with
#   不静默合并, 标注就地 amend; 术语正名: 反馈降权由"纠正"改称"有误"(质量反馈非内容修正), 门控落点不变。
# 2026-12-03 opencode - 三堂会审落实: revise_item 加原状态白名单(仅 active/candidate 可编辑,
#   rejected/superseded/archived 不再可借编辑复活或改标注绕过治理); 候选编辑取消 auto-supersede,
#   与 active 统一为确认时经 revises 链替换旧条目, 修复新候选被拒后旧候选卡 superseded 不可恢复的死链。
# 2026-12-03 opencode - 三堂会审修正: (1) 编辑契约收敛为标题/正文/主题, 移除路由不可达的 kind/importance
#   分支(importance 唯一写口为 feedback 加减分, kind 重分类非编辑职责, 消除半截未接线能力);
#   (2) 修正候选再编辑时继承原 revises 目标并作废中间候选, 杜绝确认后原活条目与修正版双生效的断链。

"""记忆二期写入门控：来源分级与候选制判定（唯一分派口径）。"""
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from app.services.memory import candidate as kind_policy
from app.services.memory import config_keys, store
from app.services.memory.models import MemoryItem
from app.utils.time_utils import get_local_iso_timestamp as _now_iso

logger = logging.getLogger(__name__)

# 危险主题词表（路径、凭据、破坏性操作）——命中一律拒绝，不进入记忆。
# 路径只认盘符/UNC/多段绝对路径，避免把 "CI/CD" "A/B 测试" 这类普通斜杠误判为路径。
_PATH_HINT = re.compile(
    r"(?:[a-z]:[\\/][^\s]*|\\\\[^\s]+|(?<![\w/])/(?:[^\s/]+/)+[^\s/]*)",
    re.IGNORECASE,
)
_CREDENTIAL_HINTS = ("密码", "凭据", "口令", "secret", "password", "token", "apikey", "api_key", "私钥")
# 破坏性操作只认命令式/带宾语的动词，避免"如何删除文件"这类叙述性正文被整条误杀。
_DESTRUCTIVE_PATTERN = re.compile(
    r"(?:rm\s+-rf|drop\s+table|truncate\s+table|destroy|wipe|format\s+[a-z]:)"
    r"|(?<!如何)(?<!怎么)(?<!怎样)(?<!为何)(?<!为什么)"
    r"(?:删除|清空|格式化|销毁)\s*(?:掉|除|所有|全部|整个|这个|该|其|文件|目录|文件夹|数据|数据库|表|磁盘|硬盘|分区|库|系统|内容)",
    re.IGNORECASE,
)

# 业务有效期：正文显式写"有效期至某日 / 某日前有效 / 至某日止 / 自某日起"时落到双时态字段。
_DATE_TOKEN = r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?"
_VALID_TO_PATTERNS = (
    re.compile(r"有效期\s*(?:至|到|截止)\s*" + _DATE_TOKEN),
    re.compile(_DATE_TOKEN + r"\s*(?:之前|以前|前)\s*有效"),
    re.compile(r"至\s*" + _DATE_TOKEN + r"\s*(?:止|为止)"),
)
_VALID_FROM_PATTERNS = (
    re.compile(r"(?:自|从)\s*" + _DATE_TOKEN + r"\s*(?:起|开始)"),
)


def _match_date(patterns: Tuple["re.Pattern", ...], text: str) -> Optional[datetime]:
    """按给定模式解析首个合法日期；非法日期直接跳过，不抛异常。"""
    for pattern in patterns:
        match = pattern.search(text or "")
        if not match:
            continue
        try:
            year, month, day = (int(g) for g in match.groups())
            return datetime(year, month, day)
        except ValueError:
            continue
    return None


# 敏感 token 形态（裸凭据，无提示词前缀也必须拦截）：常见 API key / 令牌前缀 + 长随机串。
# 与 _looks_dangerous 同级 fail-closed：裸 token 既不脱敏也无法靠词表识别时，仍须整条拒绝。
_BARE_TOKEN_HINT = re.compile(
    r"(?i)\b(?:gh[pousr]_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{16,}|AKIA[A-Z0-9]{16}|xox[baprs]-[A-Za-z0-9-]{10,})\b")


def _looks_dangerous(candidate: Dict[str, Any]) -> bool:
    text = " ".join(str(candidate.get(k) or "") for k in ("subject", "title", "content")).lower()
    if _PATH_HINT.search(text):
        return True
    if any(h in text for h in _CREDENTIAL_HINTS):
        return True
    if _BARE_TOKEN_HINT.search(text):
        return True
    return bool(_DESTRUCTIVE_PATTERN.search(text))


def redact_dangerous(text: str) -> str:
    """把路径/凭据类敏感片段替换为占位，保留结构与工具序列，供系统提炼/摄取产物安全入库。

    与 _looks_dangerous 同一识别口径（凭据词表的分隔符含全角：：=，覆盖了裸 token 形态）；
    只脱敏不放行——脱敏后仍走 classify 全来源拦截。
    """
    if not text:
        return text
    redacted = _PATH_HINT.sub("<path>", str(text))
    # 凭据词表：分隔符兼容半角/全角冒号与等号；值可为非空白串或带空格的短串。
    credential_alt = "|".join(re.escape(h) for h in _CREDENTIAL_HINTS)
    redacted = re.sub(rf"(?i)({credential_alt})(\s*[:：=]\s*)[^\s；;，,]+", r"\1\2<redacted>", redacted)
    # 裸 token（无提示词前缀）：整段替换为占位，避免原文入库。
    redacted = _BARE_TOKEN_HINT.sub("<redacted>", redacted)
    return redacted


def classify(candidate: Dict[str, Any]) -> Tuple[str, float]:
    """按来源分派（status, confidence）；纯函数，不读库。

    - user_stated    → active / 1.0（用户明说或显式记住）
    - user_implicit  → candidate / 0.7（纠正、偏好等隐含表达，出现次数达标或确认后提升）
    - agent_inferred → candidate / 0.5（模型推断，不得直接 active；涉路径/凭据/破坏一律 rejected）
    - tool_observed  → active / 0.8（工具观测，短 TTL，由 apply_gate 附加）
    - doc_imported   → candidate / 0.4（外部内容，禁止自动提升；涉路径/凭据/破坏一律 rejected）
    """
    source_type = str(candidate.get("source_type") or "").strip()
    # 危险内容（路径/凭据/破坏性操作）对全部来源一票否决：可信来源（用户明说/工具观测）也不得
    # 把敏感原文写入记忆；确认链路 confirm_items 提升时同样校验，形成纵深防线。
    if _looks_dangerous(candidate):
        return "rejected", 0.0
    if source_type == "user_stated":
        return "active", 1.0
    if source_type == "user_implicit":
        return "candidate", 0.7
    if source_type == "tool_observed":
        return "active", 0.8
    if source_type == "doc_imported":
        return "candidate", 0.4
    # 未知来源按最严口径降级为候选低置信，绝不直通 active（fail-closed）。
    if source_type != "agent_inferred":
        logger.warning(f"[memory] 未知 source_type={source_type!r}, 按最低候选置信降级")
    return "candidate", 0.5


def apply_gate(candidate: Dict[str, Any]) -> Dict[str, Any]:
    """在候选 dict 上落门控结果：status/confidence，并补齐业务有效期双时态字段。

    有效期优先级：候选显式传入 > 正文显式声明（"有效期至…/自…起"）> kind 策略短 TTL 兜底。
    落库种类 semantic/preference 策略 ttl=long，不设 valid_to，保持长期有效，避免稳定知识被短 TTL 静默清除。
    """
    status, confidence = classify(candidate)
    gated = dict(candidate)
    gated["status"] = status
    gated["confidence"] = confidence
    content = str(gated.get("content") or "")
    if not gated.get("valid_from"):
        start = _match_date(_VALID_FROM_PATTERNS, content)
        if start:
            gated["valid_from"] = start.isoformat()
    if not gated.get("valid_to"):
        end = _match_date(_VALID_TO_PATTERNS, content)
        if end:
            gated["valid_to"] = end.replace(hour=23, minute=59, second=59).isoformat()
        elif status == "active" and kind_policy.ttl_is_short(gated.get("kind")):
            gated["valid_to"] = (
                datetime.now() + timedelta(days=config_keys.tool_observed_ttl_days())
            ).isoformat()
    return gated


# ---- 确认范围与风险分类：只把系统无法自行判断真实性的候选交人工 ----
#
# 候选制保证低权威内容不直写生效，但不等于"所有候选都该打扰用户"。人工确认的价值在于
# 判断系统判断不了的东西——内容真假、覆盖已生效记忆是否有把握；用户自己表达的隐含偏好
# 由频次/超时机制自动收敛，不该再让人工复核一遍。故按风险分三类，user_implicit 交系统处理。

_REVIEW_MODEL_INFERENCE = "model_inference"
_REVIEW_LOW_AUTHORITY = "low_authority"
_REVIEW_OVERWRITE_ACTIVE = "overwrite_active"

_REVIEW_META: Dict[str, Dict[str, str]] = {
    _REVIEW_MODEL_INFERENCE: {
        "category": _REVIEW_MODEL_INFERENCE,
        "label": "模型推断",
        "risk": "high",
        "reason": "内容由模型推断得出，无法追溯到你的原话，系统无法替你判断真假。",
        "risk_if_wrong": "确认后会被当作事实参与后续所有任务的检索与注入；若为臆造或偏差，会持续误导后续回答。",
    },
    _REVIEW_OVERWRITE_ACTIVE: {
        "category": _REVIEW_OVERWRITE_ACTIVE,
        "label": "替换已有记忆",
        "risk": "high",
        "reason": "这是对一条已有记忆的修正，确认后会用新内容替换原条目。",
        "risk_if_wrong": "若新内容有误，原条目会被标记为已取代，可能丢失原先正确的记忆。",
    },
    _REVIEW_LOW_AUTHORITY: {
        "category": _REVIEW_LOW_AUTHORITY,
        "label": "外部导入",
        "risk": "medium",
        "reason": "内容来自外部文档导入，来源未经你核实。",
        "risk_if_wrong": "错误信息会被长期保留并参与检索，污染后续判断。",
    },
}


def _field(item: Any, key: str, default: Any = None) -> Any:
    """兼容 dataclass / sqlite3.Row / dict 的字段读取。"""
    if isinstance(item, dict):
        return item.get(key, default)
    try:
        return item[key]
    except (KeyError, IndexError, TypeError):
        return getattr(item, key, default)


def _revises_target(item: Any) -> bool:
    """候选是否为修正版本（structured.revises 指向被替换的旧条目）。"""
    structured = _field(item, "structured") or "{}"
    try:
        data = json.loads(structured) if isinstance(structured, str) else structured
    except (ValueError, TypeError):
        return False
    return isinstance(data, dict) and bool(data.get("revises"))


def review_plan(item: Any) -> Optional[Dict[str, Any]]:
    """判定候选是否需要人工确认；None 表示系统自动处理，不进人工队列。

    - 模型推断(agent_inferred / 未知来源 fail-closed) → model_inference：真实性系统无从判断；
    - 修正版本(revises 存在) → overwrite_active：会替换已有记忆，破坏性；
    - 外部导入(doc_imported) → low_authority：来源未核实；
    - 用户隐含(user_implicit) → None：交频次达标自动确认与超时作废自动收敛，不再人工复核。
    仅对 status=candidate 生效；已生效/已移除等非候选不进入确认判定。
    """
    if _field(item, "status") != "candidate":
        return None
    source_type = str(_field(item, "source_type") or "")
    if source_type == "user_implicit":
        return None
    if _revises_target(item):
        return dict(_REVIEW_META[_REVIEW_OVERWRITE_ACTIVE])
    if source_type == "doc_imported":
        return dict(_REVIEW_META[_REVIEW_LOW_AUTHORITY])
    # agent_inferred 及未知来源(fail-closed)：模型推断，必须人工确认。
    return dict(_REVIEW_META[_REVIEW_MODEL_INFERENCE])


# ---- 候选确认闭环：状态转换唯一入口（对话内确认与管理页批量共用）----

_CANDIDATE_STALE_DAYS = 30


def propose_candidate(conn, candidate: Dict[str, Any], *, actor: str,
                      task_id: Optional[str] = None) -> str:
    """任务收尾产出候选：过门控后落库，写 memory_audit(action='propose')。

    唯一候选写入路径——任何来源的候选都必须经此，禁止旁路直写 active 绕过门控。
    拒绝条目落库前脱敏，只保留可审计壳；隐含偏好达到频次门槛时经 confirm_items 提升。
    """
    original_hash = store.compute_content_hash(str(candidate.get("content") or ""))
    gated = apply_gate(candidate)
    if str(gated.get("scope") or "") == "global":
        gated["scope_ref"] = ""
    payload = {k: v for k, v in gated.items() if k in MemoryItem.__dataclass_fields__}
    if gated.get("status") == "rejected":
        # 拒绝也必须留一行供审计与不召回校验，但原文属敏感/高风险内容，禁止落库与进 FTS。
        payload.update({"title": "[安全拦截] 敏感或高风险内容", "subject": None,
                        "content": "该候选涉及路径、凭据或破坏性操作，原始内容未入库。",
                        "structured": "{}"})
    payload["content_hash"] = original_hash
    item = MemoryItem(**payload)
    mem_handle = store.upsert_item(conn, item)
    row = conn.execute(
        "SELECT status, confidence, use_count, source_type FROM memory_items WHERE mem_handle=?",
        (mem_handle,)).fetchone()
    status = row["status"] if row else gated.get("status")
    # 隐含偏好：累计出现（含当次）达到门槛后走同一确认入口提升，不新造状态机。
    if (row and row["source_type"] == "user_implicit" and row["status"] == "candidate"
            and int(row["use_count"] or 0) + 1 >= config_keys.write_gate_min_hits()):
        confirm_items(conn, [mem_handle], actor=actor, task_id=task_id)
        status = "active"
        row = conn.execute(
            "SELECT status, confidence, source_type FROM memory_items WHERE mem_handle=?",
            (mem_handle,)).fetchone()
    after = ({"status": row["status"], "confidence": row["confidence"],
              "source_type": row["source_type"]} if row else
             {"status": status, "confidence": gated.get("confidence"),
              "source_type": gated.get("source_type")})
    store.audit_log(conn, mem_handle, "propose", actor=actor, task_id=task_id, after=after)
    return mem_handle


def confirm_items(conn, mem_handles: List[str], *, actor: str,
                  task_id: Optional[str] = None) -> int:
    """显式确认（用户「记住」/管理页通过）：候选提升为 active/1.0，写审计。

    唯一提升路径——候选制下不经确认永不出现 active 的推断条目。
    """
    changed = 0
    for mem_handle in mem_handles or []:
        row = conn.execute(
            "SELECT * FROM memory_items WHERE mem_handle=? AND status='candidate'", (mem_handle,)).fetchone()
        if not row:
            continue
        # 提升前二次校验（纵深防御）：防入队后篡改或历史遗留裸条突破门控写入敏感原文。
        # 拒绝走 reject_items 唯一入口，不手写 UPDATE+审计第二套链（状态转换单一真源）。
        if _looks_dangerous(dict(row)):
            reject_items(conn, [mem_handle], actor=actor, task_id=task_id)
            continue
        confirmed_at = _now_iso()
        conn.execute(
            "UPDATE memory_items SET status='active', confidence=1.0, last_used_at=? WHERE mem_handle=?",
            (confirmed_at, mem_handle))
        store.audit_log(conn, mem_handle, "confirm", actor=actor, task_id=task_id,
                        before=dict(row),
                        after={"status": "active", "confidence": 1.0, "last_used_at": confirmed_at})
        _supersede_revised_target(conn, row, mem_handle, actor, task_id)
        changed += 1
    if changed:
        logger.info(f"[memory] 候选确认提升 {changed} 条(actor={actor})")
    return changed


def reject_items(conn, mem_handles: List[str], *, actor: str,
                 task_id: Optional[str] = None) -> int:
    """批量拒绝（管理页/超时作废共用）：仅把仍为候选的条目置 rejected，写审计。

    带 status='candidate' 守卫，与 confirm_items 对称：并发已被确认成 active 的条目不再被
    本入口误拒；非候选/不存在一律跳过，返回真实变更数供调用方比对。
    """
    changed = 0
    for mem_handle in mem_handles or []:
        row = conn.execute(
            "SELECT * FROM memory_items WHERE mem_handle=? AND status='candidate'",
            (mem_handle,)).fetchone()
        if not row:
            continue
        conn.execute("UPDATE memory_items SET status='rejected' WHERE mem_handle=?", (mem_handle,))
        store.audit_log(conn, mem_handle, "reject", actor=actor, task_id=task_id,
                        before=dict(row), after={"status": "rejected"})
        changed += 1
    return changed


def _supersede_revised_target(conn, row, new_handle: str, actor: str,
                              task_id: Optional[str]) -> None:
    """确认修正候选时，把其 structured.revises 指向的旧条目置 superseded（双时态留链）。

    仅当旧条目仍 active/candidate 时替换；已 rejected/superseded/不存在则跳过，避免覆盖治理动作。
    """
    try:
        structured = json.loads(row["structured"] or "{}")
    except (ValueError, TypeError):
        return
    target = structured.get("revises") if isinstance(structured, dict) else None
    if not target or target == new_handle:
        return
    store.supersede_item(conn, target, new_handle, actor=actor, task_id=task_id)


def expire_stale_candidates(conn, *, now: Optional[str] = None) -> int:
    """候选超时作废：候选超 30 天未确认且未再触发（last_used_at 亦陈旧）→ rejected。

    是"逾期未确认则作废"的清理，不是降级（降级=回退到弱模式，如 FTS 失效走 subject 兜底）。
    不无限堆积；走与手动拒绝同一 reject_items 入口，不产生第二套状态机。
    """
    now = now or _now_iso()
    threshold = (datetime.fromisoformat(now) - timedelta(days=_CANDIDATE_STALE_DAYS)).isoformat()
    rows = conn.execute(
        "SELECT mem_handle FROM memory_items WHERE status='candidate' AND recorded_at < ?"
        " AND (last_used_at IS NULL OR last_used_at < ?)",
        (threshold, threshold)).fetchall()
    return reject_items(conn, [r["mem_handle"] for r in rows], actor="system") if rows else 0


# ---- 对话内轻确认：严格短语匹配，避免把含"记住"的正常指令误当确认 ----

_CONFIRM_PHRASES = frozenset({
    "记住", "记住了", "记下", "记下来", "记住吧", "记住这个", "记住它",
    "要记住", "确认记住", "确认记忆", "保存记忆", "记住这条",
})


def is_confirm_phrase(text: str) -> bool:
    """判断用户输入是否为纯确认短语（去除空白与常见标点后完全相等）。"""
    normalized = re.sub(r"[\s,，。.!！?？~～、「」『』“”‘’'\"]+", "", (text or "")).lower()
    return bool(normalized) and normalized in _CONFIRM_PHRASES


def pending_candidates_for_session(conn, session_id: str, *, limit: int = 20) -> List[Dict[str, Any]]:
    """本会话任务产出的候选队列（按提出时间倒序）。"""
    if not session_id:
        return []
    rows = conn.execute(
        "SELECT DISTINCT m.mem_handle AS mem_handle, m.title AS title, m.kind AS kind"
        " FROM memory_items m"
        " JOIN memory_audit a ON a.mem_handle = m.mem_handle AND a.action = 'propose'"
        " JOIN chat_tasks t ON t.task_id = a.task_id"
        " WHERE m.status = 'candidate' AND t.session_id = ?"
        " ORDER BY m.recorded_at DESC LIMIT ?",
        (session_id, max(1, min(int(limit), 100)))).fetchall()
    return [dict(r) for r in rows]


def confirm_pending_for_session(conn, session_id: str, *, actor: str,
                                task_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """用户在本会话回复「记住」时，把该会话待确认候选经同一确认入口提升。

    返回被提升条目（空列表表示无待确认候选，调用方据此决定是否提示）。
    """
    pending = pending_candidates_for_session(conn, session_id)
    if not pending:
        return []
    ids = [item["mem_handle"] for item in pending]
    confirm_items(conn, ids, actor=actor, task_id=task_id)
    return pending


def proposal_hint(conn, task_id: Optional[str], *, limit: int = 5) -> Optional[str]:
    """任务收尾提示：本任务产生且仍未确认的候选，供响应末尾附一句轻量确认。"""
    if not task_id:
        return None
    rows = conn.execute(
        "SELECT DISTINCT m.title AS title FROM memory_items m"
        " JOIN memory_audit a ON a.mem_handle = m.mem_handle AND a.action = 'propose'"
        " WHERE a.task_id = ? AND m.status = 'candidate'"
        " AND m.source_type != 'user_implicit' LIMIT ?",
        (task_id, max(1, min(int(limit), 20)))).fetchall()
    if not rows:
        return None
    titles = "、".join(str(r["title"]) for r in rows)
    return f"我注意到可能有值得记住的信息：{titles}。要记住请回复「记住」。"


async def confirm_phrase_in_session(user_input: str, session_id: str,
                                    task_id: Optional[str]) -> List[Dict[str, Any]]:
    """对话内轻确认编排入口：用户纯回复「记住」时提升本会话候选，返回被提升条目。

    开关关闭/非确认短语/无会话一律返回空，不触库（start_step 只调这一个函数，
    短语判定与确认提升不再散落在装配层）。取数走 db.atxn 子线程，不占事件循环。
    """
    if not session_id or not is_confirm_phrase(user_input):
        return []
    if not config_keys.memory_enabled():
        return []
    from app.db.database import db
    return await db.atxn(
        "chat", lambda c: confirm_pending_for_session(
            c, session_id, actor="user", task_id=task_id))


# ---- 人工修正（管理页编辑入口）：找回按 YAGNI 删除的 revise 能力 ----

def revise_item(conn, mem_handle: str, changes: Dict[str, Any], *, actor: str,
                task_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """对已存在记忆提出修正（按身份/标注两类分流，均留审计，绝不静默丢弃）。

    编辑契约仅标题/正文/主题（kind 重分类与 importance 调分不属本入口：前者改变记忆身份、
    后者唯一写口为 feedback 加减分）。
    记忆身份 = (kind, content_hash)，正文变化即身份变更：
      - 身份变更：走候选制生成新版本，旧条目(active/candidate)待用户确认后由 confirm 的 revises 链接
        superseded；若新身份已归属其它活条目（active/candidate）返回 conflict_with，不合并、不改动原条目。
      - 标注变更（title/subject，身份不变）：就地更新并写 amend 审计，可追溯可回滚。
    返回 None=条目不存在；{'error':'empty_content'|'invalid_status'}=正文清空/状态不可编辑；其余见各分支 dict。
    """
    row = conn.execute("SELECT * FROM memory_items WHERE mem_handle=?", (mem_handle,)).fetchone()
    if not row:
        return None
    # 仅 active/candidate 可编辑：rejected/superseded/archived 属治理终结态，禁止借编辑复活内容或
    # 改写标注而绕过删除/拒绝/替换动作，保持状态迁移单一真源。
    if row["status"] not in ("active", "candidate"):
        return {"error": "invalid_status", "mem_handle": mem_handle, "status": row["status"]}
    orig = dict(row)
    plan = _plan_revision(orig, changes)
    if "error" in plan:
        return plan
    if not plan["identity_changed"] and not plan["annotations_changed"]:
        return {"mem_handle": mem_handle, "status": orig["status"],
                "revised_from": mem_handle, "unchanged": True}

    # 危险内容只校验本次新引入的字段：不改动原有可信内容，只堵住借修正写入的路径/凭据/
    # 破坏性指令；命中即整条拒绝，不落脱敏壳占位，避免同身份槽位被垃圾墓碑长期占用。
    introduced: Dict[str, Any] = {}
    if plan["new_hash"] != (orig["content_hash"] or ""):
        introduced["content"] = plan["new_content"]
    if plan["new_title"] != orig["title"]:
        introduced["title"] = plan["new_title"]
    if plan["new_subject"] != orig["subject"]:
        introduced["subject"] = plan["new_subject"]
    if introduced and _looks_dangerous(introduced):
        return {"error": "dangerous_content", "mem_handle": mem_handle}

    if plan["identity_changed"]:
        return _revise_identity(conn, mem_handle, orig, plan, actor=actor, task_id=task_id)
    return _revise_annotations(conn, mem_handle, orig, plan, actor=actor, task_id=task_id)


def _plan_revision(orig: Dict[str, Any], changes: Dict[str, Any]) -> Dict[str, Any]:
    """计算修正后的字段与身份/标注变更标记；正文清空返回 {'error':'empty_content'}。

    只接受标题/正文/主题三个可编辑字段；kind 与 importance 不在此受理（见 revise_item）。
    """
    new_content = str(changes["content"] if changes.get("content") is not None
                      else orig["content"]).strip()
    if not new_content:
        return {"error": "empty_content"}
    new_title = str(changes["title"] if changes.get("title") is not None
                    else orig["title"]).strip() or new_content[:40].replace("\n", " ")
    new_subject = changes["subject"] if "subject" in changes else orig["subject"]
    if new_subject is not None:
        new_subject = str(new_subject).strip() or None
    # 身份以 (kind, content_hash) 为准；kind 不可经此编辑，正文仅空白差异归一为同 hash 视为未改内容。
    new_hash = store.compute_content_hash(new_content)
    identity_changed = new_hash != (orig["content_hash"] or "")
    annotations_changed = (new_title != orig["title"]
                           or new_subject != orig["subject"])
    return {
        "new_content": new_content, "new_title": new_title,
        "new_subject": new_subject, "new_hash": new_hash,
        "identity_changed": identity_changed, "annotations_changed": annotations_changed,
    }


def _revise_identity(conn, mem_handle: str, orig: Dict[str, Any], plan: Dict[str, Any],
                     *, actor: str, task_id: Optional[str]) -> Dict[str, Any]:
    """身份变更分支：冲突查重→同身份墓碑复活或新建候选；返回结果 dict。

    修正只生成候选并写 structured.revises。旧条目为 active 时待确认由 confirm 的 revises 链
    supersede；旧条目本身是候选（对某条活记忆的未确认提案）时，新提案继承原 revises 目标并
    立即作废该中间候选，避免确认后原活条目与修正版双生效的断链。
    """
    new_kind, new_hash = orig["kind"], plan["new_hash"]
    new_title, new_content = plan["new_title"], plan["new_content"]
    new_subject, new_importance = plan["new_subject"], orig["importance"]
    # 冲突只认仍有效的同身份条目；archived/rejected/superseded 是同身份墓碑，不构成活冲突。
    other = conn.execute(
        "SELECT mem_handle FROM memory_items WHERE scope=? AND scope_ref=? AND kind=?"
        " AND content_hash=? AND mem_handle<>? AND status IN ('active','candidate')",
        (orig["scope"], orig["scope_ref"], new_kind, new_hash, mem_handle)).fetchone()
    if other:
        return {"conflict_with": other["mem_handle"], "mem_handle": mem_handle,
                "revised_from": mem_handle}
    try:
        structured = json.loads(orig["structured"] or "{}")
        if not isinstance(structured, dict):
            structured = {}
    except (ValueError, TypeError):
        structured = {}
    # 候选若是某条活记忆的修正提案（revises 指向原条），再编辑应继续指向原条而非中间候选；
    # 否则确认只会取代中间候选，原活条目仍生效，出现双生效。
    revise_target = mem_handle
    if orig["status"] == "candidate":
        inherited = structured.get("revises")
        if isinstance(inherited, str) and inherited and inherited != mem_handle:
            revise_target = inherited
    structured["revises"] = revise_target
    candidate = {
        "title": new_title, "content": new_content, "kind": new_kind,
        "scope": orig["scope"], "scope_ref": orig["scope_ref"],
        "subject": new_subject, "importance": new_importance,
        "structured": json.dumps(structured, ensure_ascii=False),
        "source_type": "agent_inferred",
        "source_ref": task_id or "admin:edit_memory",
    }
    # 同身份墓碑占位时复用该行复活为候选；否则 UNIQUE 约束会让 upsert 只续期墓碑、生成不了候选。
    tomb = conn.execute(
        "SELECT mem_handle FROM memory_items WHERE scope=? AND scope_ref=? AND kind=?"
        " AND content_hash=? AND mem_handle<>?",
        (orig["scope"], orig["scope_ref"], new_kind, new_hash, mem_handle)).fetchone()
    if tomb:
        gated = apply_gate(candidate)
        # 门控判拒绝时绝不写回墓碑正文（拒绝态只能留脱敏壳），直接返回可识别错误。
        if gated["status"] == "rejected":
            return {"error": "dangerous_content", "mem_handle": mem_handle}
        payload = {k: v for k, v in gated.items() if k in MemoryItem.__dataclass_fields__}
        payload["content_hash"] = new_hash
        new_handle = tomb["mem_handle"]
        store.revive_item(conn, new_handle, MemoryItem(**payload),
                          actor=actor, task_id=task_id)
        store.audit_log(conn, new_handle, "propose", actor=actor, task_id=task_id,
                        after={"status": gated["status"], "confidence": gated["confidence"],
                               "source_type": gated.get("source_type")})
    else:
        new_handle = propose_candidate(conn, candidate, actor=actor, task_id=task_id)
    new_row = conn.execute("SELECT status FROM memory_items WHERE mem_handle=?", (new_handle,)).fetchone()
    new_status = new_row["status"] if new_row else "candidate"
    # 旧条目为独立候选(revises 指向自身)时保留, 令新候选被拒后仍可确认, 不产生无活条目的死链;
    # 旧条目是中间修正提案(revise_target 指向原活条)时立即作废, 消除队列并列并防确认后双生效。
    if orig["status"] == "candidate" and revise_target != mem_handle:
        store.supersede_item(conn, mem_handle, new_handle, actor=actor, task_id=task_id)
    return {"mem_handle": new_handle, "status": new_status, "revised_from": mem_handle,
            "prev_status": orig["status"]}


def _revise_annotations(conn, mem_handle: str, orig: Dict[str, Any], plan: Dict[str, Any],
                        *, actor: str, task_id: Optional[str]) -> Dict[str, Any]:
    """标注变更分支（身份不变）：就地更新 title/subject 并写 amend 审计（可回滚）。"""
    conn.execute(
        "UPDATE memory_items SET title=?, subject=? WHERE mem_handle=?",
        (plan["new_title"], plan["new_subject"], mem_handle))
    store.audit_log(conn, mem_handle, "amend", actor=actor, task_id=task_id,
                    before={"title": orig["title"], "subject": orig["subject"]},
                    after={"title": plan["new_title"], "subject": plan["new_subject"]})
    return {"mem_handle": mem_handle, "status": orig["status"],
            "revised_from": mem_handle, "amended": True}
