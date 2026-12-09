# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-09-05 小健 新建: check_safety_and_confirm 自 action_handler.py 整搬(逐字复制不重写), 随迁 import(trust/safety/hitl/sandbox/status/steps/constants), 函数内延迟 import 原样保留; 本文件=安全检查+HITL确认门禁(安全+HITL+沙箱三合一), 与 sandbox_gate 同族目录。
# 2026-09-06 小欧 落盘(测试红→绿): 真HITL区/bypass区"等待源头"全收 hitl_gateway, 改 ConfirmSpec+hitl_confirm 唯一暂停源头; 函数保持 async generator 其余 yield 不动; 三处汇合点 run_sandbox_gate 加 main_confirmed 透传; StreamBuffer 缺失显式失败不静默; 仅凭 auth_path 授权不设 trust_session 门
# 2026-09-06 小欧 落盘(清单纯函数半补): 收list→签名->list, blocked/超时/拒绝错误与三处sandbox汇合事件全部并入 _events 列表(单一出口return), 删sandbox resumed旁路判定与事件透传plumbing; 函数由 async generator 收敛纯函数(返回事件列表), 零并发副作用; 等待/resolve/计时/暂停/恢复仍归网关; grant异常不阻断try/except三处保留, _out/_denied_out回传语义不变, handle_action消费点改 await 收列表
# 2026-09-06 小欧 优化: grant_temp_auth 同函数内3处重复import合并上提模块顶层一次(temp_auth仅标准库依赖, 依赖图核实无环); 三处try/except保留, warning文案逐处保留, import失败改启动fail-fast
# 2026-09-06 小欧 拒绝不是 error 事件: 真HITL拒绝分支由 MetaStep(type="error", error_type="user_rejected") 改独立 type="user_rejected"(无 error_type/severity, 不占 error 通道/liveErrorText); 前端 onDenied 独立回调聚合 deniedStepSet 停齿轮; 配套 react_dispatch 状态推断适配、agent_runner 仅SSE集合补入(不落库) — 小欧-2026-09-06
# 2026-09-06 小欧 修复: 拒绝计数记错工具修复(react_dispatch 死胡同机制): user_rejected 事件未传 tool_name → 回退取主工具名计数, 被拒工具读不完防呆的3次FAILED阈值; user_rejected 事件补 tool_name=_cn(被拒工具名) — 小欧-2026-09-06
# 2026-09-06 小欧 修复: 拒绝计数错键修复补全: 与 user_rejected 同根 — blocked/timeout 事件亦未带 tool_name, _deny_counts 同键跨拦截/超时累计漂移; blocked/timeout 事件均补 tool_name=_cn — 小欧-2026-09-06
# 2026-09-17 小欧 - 统一拒绝事件 type="rejected": 三处 type="error"/"user_rejected" 归一, 新增 reject_type 区分(safety/timeout/user) - 小欧-2026-09-17
# 2026-09-18 小欧 TDD过宽收敛(分类归属细化): 只读短路: requires_confirmation 前判 shell 只读白名单(含新增五项), 命中不进网关落site3沙箱只读直通; site3 run_sandbox_gate 传 trusted=_skip(会话信任豁免能力缺口直放, risky仍弹); 同批合并: 循环外_confirm_cache按(tool, auth/trust_path)组键, 组内首call弹窗其余复用verdict, grant_temp_auth组内仅首call授齐, content追加"另有N-1个同类调用同批一并裁决" - 小欧-2026-09-18
# 2026-09-18 小欧 - safety_level→severity: getattr读取字符串+ConfirmSpec字段同步重命名 — 小欧-2026-09-18
# 2026-09-18 小欧 - 归属分类实施: ConfirmSpec构造前按SafetyResult.message关键词分类safety_level(未注册→unregistered/系统禁区→forbidden_zone/受保护区域/超出允许范围→path_auth/高风险Shell/系统保护进程→command_block/中风险Shell→shellparam/删除需确认/禁止删除→tool_delete/数据保护→data_guard/安全检查异常→command_block/其余tool_execute); content改载_message原样, bypass改"安全开关已绕过，自动确认执行" - 小欧-2026-09-18
# 2026-09-18 小欧 - 精确化(9类全量核查): keyword链尾部补 `elif not _msg` 按工具名二次归属 — 无message确认类(needs_confirmation=True且无风险文案)原全落tool_execute: shell确认→shellparam、create_task/write/edit/writetool→tool_write、delete_task→tool_delete; execute_sql/registry_write/registry_delete保持tool_execute — 小欧-2026-09-18
# 2026-09-18 小欧 - 弹窗过宽核查: 同批合并组键 (tool, auth/trust_path) 对 shell 恒退化 ("shell", None)(shell 不在 trust 两集合, extract_trust_path 恒 None), 同批高低风险命令共用一次确认; 组键改按 command 全文分组: 同命令合并, 不同命令各弹 — 小欧-2026-09-18
# 2026-09-18 小欧 - 弹窗过宽核查: 用户拒绝记忆 — _confirm_cache 每轮重建, 用户拒绝后 LLM 换参重试同一工具每轮重弹, (tool, reject_type) 计 3 次才 FAILED; 新增任务级 agent._user_rejected_cache {(tool, ref): content}(refusal_key() 供 sandbox_gate 复用): requires 检查点 A 命中不再弹直接复用拒绝, sandbox 检查点 B 覆盖豁免直通; 信任清除记忆, bypass 全自动不受约束, 主路刚确认不受历史约束; 复用仍走 denied 计数(3 次 FAILED 死胡同保护保留) — 小欧-2026-09-18
# 2026-09-18 小欧 - 去bypass写死content: content恒载真实_message, 删三元f"安全开关已绕过，自动确认执行: {_cn}", bypass识别改用_bypass布尔直传 auto_confirm=_bypass(与hitl_gateway去mode同批), content不再被bypass改写 — 小欧-2026-09-18
# 2026-09-18 小欧 - 去mode字段(KISS-DIRECT, 与hitl_gateway同批): ConfirmSpec删mode="bypass" if _bypass else "hitl", 改auto_confirm=_bypass布尔单源, 避免"布尔→字符串→布尔"无意义往返 — 小欧-2026-09-18
# 2026-09-19 小欧 - bypass恢复_bypass_confirmed透传: 误删run_sandbox_gate的_bypass_confirmed参数(main_confirmed), 恢复透传避免bypass下sandbox走110s+超时拒绝; sandbox_gate同步修复auto_confirm读safety_result
# 2026-10-02 - 小欧 - 注册名收敛: 写操作确认集合 write/edit
# 2026-10-02 - 小欧 - 注册名归位: shell 确认门与合并组键 4 处 shell→bash
# 2026-10-11 小欧 - 超时分支文案去歧义: rejected.content 原写"工具执行确认超时"→LLM 误判为工具慢/文件大而重复改用 write; 改直指"未获授权+路径受保护+换策略", _denied 原因同步改"未获授权"; reject_type 仍为 "timeout"(前端 deniedStepSet 停齿轮控制信号不变) - 小欧-2026-10-11
# 2026-10-11 小欧 - 未获授权报错补路径: content 与 _denied 原因均带上具体路径(call 参数 path 优先, 回落 auth_path/trust_path) - 小欧-2026-10-11
# 2026-10-11 小欧 - rejected 补 confirm_id: 原不带该字段, 前端靠它精确匹配才关窗, 缺字段则确认作废后弹窗永留屏幕 - 小欧-2026-10-11
# 2026-10-14 - 小欧 - 权限信任框架标注: 本文件=框架入口(check_safety_and_confirm, 执行第1步)+HITL确认(hitl_confirm+确认后grant_temp_auth写入, 执行第6步); 信任预查resolve_skip→总闸check_before_execute→沙箱run_sandbox_gate
# 2026-10-14 - 小欧 - import 连带整改: trust 改 app.safety.trust, temp_auth 改 app.safety.temp_auth
# 2026-10-14 - 小欧 - bypass 分支补守卫: bypass 分支补 _bypass_confirmed 守卫(在 grant 之前); 原网关拒了仍授权且下方 continue 吞掉 rejected
# 2026-10-15 - 小欧 - 组键同源: 抽 _group_ref 与组大小同源; ConfirmSpec 透传 auth_path; 拒绝记忆加 bypass 守卫; shell 判定补 execute_command
# 2026-10-15 - 小欧 - 门前初查: check_safety_and_confirm 循环入口加初查(第1层格式+第2层存在性, 进门即拦省信任预查/总闸/弹窗); 实现下沉 path_check_entry.precheck_path_legality; 失败按既有 denied 口径发 rejected 事件 + _denied + continue(不弹窗, 直接进 LLM 重试)。执行期工具内 validate_path 全保留(第2层复查防 TOCTOU + 第3层警告)。
# 2026-10-16 - 小欧 - tool去检查化: 唯一合法性检查点, 执行期工具不再复查(只执行+业务警告); 上条"全保留"作废。
# 2026-10-17 - 小欧 - 整改: (1)删本层未注册复判段(认领已上提 L2, 只按 _normal_name 查 PATH_TOOLS) (2)信任预查 resolve_skip 移入确认层(requires_confirmation 块内), 删 skip_confirmation 传递与 _rej_cache 死 pop, 恒取 trusted=False (3)删 check_safety_and_confirm 的 fc_context 死参 (4)删 _classify_safety_level "未注册"不可达分支。
# 2026-10-17 - 小欧 - 拒绝回传修复: _denied_out 回传由「切片替换」改「extend 追加」, 否则调用方 pre-seed 的认领拒绝项(_denied_pre)被抹掉, 未注册 call 无 tool 反馈 → LLM 历史孤儿 tool_call。
# 2026-10-18 - 小欧 - 归一化前置: 循环内 _cn 改取 call["_normal_name"](解析层已归一), 参数亦为已归一; 本层不再重复 normalize_params。
# 2026-10-18 - 小欧 - 随契约调整同步(三处): 只读短路与确认入口两处判读改 needs_confirm safety_level 改为"字段优先、文本兜底" — 各判定分支已直给分类, 本层优先直读, 仅在为空时退回关键词分类; 关键词分类函数保留不删, 因工具元数据确认策略触发的确认(execute_sql/create_task 等)不经路径安全检查、本就没有文案可依据 新增 _resolve_trust_impact: 按 temp_auth 实际生效的 recursive 给出授权影响面 high/low, 取代原透传的严重度; 与"是否需确认"正交、互不推导。确认分支顺序与放行条件零变更。
# 2026-10-18 - 小欧 - SafetyResult 契约回迁系统层: import 改 app.safety.safety_result(安全层单源), 消费逻辑零改动。
# 2026-10-18 - 小欧 - 删关键词反查 _classify_safety_level(约 20 行 if/elif 链一并退场): 病根是"标签取决于文案怎么写" ——
#   改一个提示字就换一个分类, 标签与分支永远对不上, 且该链无法独立验证。产地已归位到各判定分支直给, 本层只读 safety_level。
#   _confirm_payload 签名随之去 tool_name(不再需要按工具名回填)。
# 2026-10-18 - 小欧 - _resolve_trust_impact 入参由 auth_path 改 safety_result, 取档由两档改三档:
#   删 DELETE_RECURSIVE/DELETE_OUT_OF_SCOPE → high; 写 WRITE_PROTECTED/WRITE_OUT_OF_SCOPE → medium; 其余 → low。
#   旧口径只看 auth_path 是否目录, "删一个文件"与"写一个文件"同为 low, 删的高危性没体现。SafetyLevel 是 StrEnum 与裸 str
#   直接可比, 故删掉 str() 归一(多一层无意义转换)。确认分支顺序与放行条件零变更。
# 2026-10-18 小欧 - 注释订正: 只读短路处补旁路对照, 说明两条"免确认"路径的差别。
#   只读白名单=根本不需要问故不进网关; security.hitl.enabled=false 的旁路=要问但自动答
#   (auto_confirm=True), 仍进网关走一遍再转沙箱。两者最终都到沙箱, 区别只在是否经过网关;
#   原注释只写只读一条, 看代码无法推断旁路走哪条, 易误判为二者同路径。
# 2026-10-18 小欧 - 五处文案统一(路径不合法/blocked/拒绝记忆/用户拒绝/超时), 消三处不一致:
#   超时文案按 auth_path 分流 —— 为空时原文案仍称"路径属受保护区域", 与路径层放行结果矛盾, LLM 会换路径重试。
#   用户拒绝附被拒操作摘要(取自 tool_meta.op_param), 原只说拒了哪个工具, LLM 改参数重试仍被拒。
# 2026-10-18 小欧 - 新增 _summarize_reject_target: 标识参数由工具自声明(op_param), 安全层不再硬编码工具名。
# 2026-10-19 小欧 - 超时拒绝反馈修复: _denied 原记 f"未获授权({_tp})" 引用了作用域内未定义的 _tp(超时分支触发即 NameError),
#   改记本分支已构造的 _reason, 与 rejected 事件 content 同源(auth_path 非空述路径, 否则述待确认操作摘要),
#   LLM 历史反馈与实际拒绝原因一致 - 小欧-2026-10-19
# 2026-10-20 小欧 - 拒绝记忆信任让位恢复: 10-17 删 _rej_cache 死 pop 时把信任分支的清记忆一并删了,
#   信任后同组拒绝记忆仍存续(信任一旦过期即吃旧拒死弹不出); _skip 分支按 refusal_key 同键 pop 恢复让位语义。
# 2026-10-20 小欧 - 范围门删除: 删循环入口 `if _cn not in PATH_TOOLS: continue` 及其 import。
#   范围门下沉 PathToolSafetyChecker._check_before_execute(注册判定之后自守), 归线判定收口单一层,
#   避免 gate 与 checker 两处名单各判一遍而漂移; 非路径工具照常进检查器后立即放行, 不再有双层判断。
# 2026-10-25 小欧 - taskinfo 文案压缩(≤15汉字): rejected content 去工具名(前端已拼_label·工具名), 去详情err — 小欧-2026-10-25
# 2026-11-19 小欧 - hitl_confirm 删 publish 传参: 授权事件经 emit_interact 内部 publish(与 question_gateway 同构);
#   _buf 保留仅作 buffer 存在守卫(授权事件发不出则显式失败), 第345行调用同步 — 小欧-2026-11-19
# 2026-11-27 11:15:24 小欧 - 目录级授权彻底整改: 四处 grant 改 grant_temp_auth_scoped(auth_path 收敛到目录);
#   resolve_skip 透传 auth_path 并认本任务 temp_auth(修 shell 无 path 键致会话信任永不命中);
#   _group_ref 收敛到目录 + _group_size 同源计数(同目录不同文件不再各弹一次) — 小欧-2026-11-27
# 2026-11-27 12:00:19 小欧 - 多目标一次点击全授: 四处 grant 改 _grant_all_auth_paths 循环授齐 auth_paths,
#   不再逐个弹窗; 单路径仍由 auth_path 兜底 — 小欧-2026-11-27
# 2026-12-09 小欧 - multi_edit 三堂会审整改: (1)循环入口注入 _current_call_id(call_id 分键登记防同批串扰);
#   (2)_drop_pending 先 peek 不消费 pending, 匹配为空不丢 pending; (3)部分剔除后免沙箱直通(剩余项已全放行,
#   沙箱不支持 multi_edit 类型会二次弹窗破坏隔离); (4)信任豁免后清 pending 防残留。
# 2026-11-27 小欧 - 二次收敛真 bug 修复(探针实证 E:\dir.v1 → E:\): 授权根只在安全层产出点收敛一次,
#   _group_ref 不再对 auth_path 再收敛(分组改按参数路径, 与授权根解耦), 组大小同源改造(原实测组大小=0,
#   文案"另有 -1 个同类调用"); grant 去 _group_lead 前置, 组内每个调用各授自己的精确目标
#   (删除线改精确授权后, 仅首调用授齐会让后续调用"确认过却没授权") — 小欧-2026-11-27
"""safety_gate — 安全检查+HITL确认门禁 — 小健 2026-09-05

自 action_handler 拆出: check_safety_and_confirm 整函数, 门禁=安全+HITL+沙箱三合一。
"""
from typing import Dict, List, Optional

from app.logger import logger
from app.safety.path_dir_lists import (
    directory_lists_scope,  # 2026-10-19 小欧 - 目录名单作用域(生成即落库)
)
from app.safety.safety_result import SafetyLevel, SafetyResult
from app.safety.temp_auth import (
    grant_temp_auth_scoped,  # 四处授权统一走目录级收敛口 — 小欧-2026-11-27
)
from app.safety.trust_db import (
    trust_scope_path,  # 组键目录级收敛(与授权落库同口径) — 小欧-2026-11-27
)
from app.services.agent.handlers.sandbox_gate import run_sandbox_gate
from app.services.agent.steps import MetaStep

__all__ = ["check_safety_and_confirm"]


def _drop_pending_multi_edit_items(_cp: dict, _reason: str) -> bool:
    """multi_edit 确认子集未获批时只剔除该子集文件项并登记 excluded, 其余项继续执行(逐项隔离特殊原则)。
    返回是否发生剔除; 无待确认子集返回 False 走原整call拒绝分支。延迟导入防环(同本文件惯例)。— 小欧 2026-12-08
    2026-12-09: 先 peek pending 不消费, 匹配为空不丢 pending(原 take 后匹配为空 pending 已消费丢失转整拒);
    匹配非空才 take 消费并按索引删除 — 小欧 2026-12-09"""
    from app.safety.path_precheck import extract_multi_edit_paths
    from app.tools.context import _multi_edit_pending, add_multi_edit_excluded, take_multi_edit_pending, _call_key
    _d = dict(_multi_edit_pending.get() or {})
    _pending = set(_d.get(_call_key()) or [])
    if not _pending:
        return False
    _drop_idx = [_i for _i, _v in extract_multi_edit_paths(_cp) if _v in _pending]
    if not _drop_idx:
        return False
    take_multi_edit_pending()   # 匹配非空才消费, 防空匹配丢失 pending
    _removed = [_v for _i, _v in extract_multi_edit_paths(_cp) if _v in _pending]
    for _i in sorted(_drop_idx, reverse=True):
        del _cp["files"][_i]
    add_multi_edit_excluded([{"path": _v, "edit_index": None, "reason": _reason} for _v in _removed])
    return True


async def _continue_after_partial_drop(agent, step, call, _cn, _cp, safety_result, _denied, _reason: str):
    """multi_edit 确认子集未获批: 剔除子集后其余项继续执行; 非 multi_edit/无子集返回 None 走原整call分支。
    三分支(缓存拒/超时/用户拒)共用, 消除重复调用序列(DRY)。— 小欧 2026-12-08
    2026-12-09: 部分剔除后免沙箱直通——剩余项已全放行, 沙箱执行器不支持 multi_edit 类型
    (needs_ruling/unsupported)会迫使剩余安全项二次 HITL 弹窗, 用户拒绝即整余集被拒, 破坏逐项隔离;
    剩余为空时工具层自会报全部失败, 不进沙箱 — 小欧 2026-12-09"""
    if _cn != "multi_edit" or not _drop_pending_multi_edit_items(_cp, _reason):
        return None
    return []


def _group_ref(tool_name: str, params: dict, safety_result: Optional[SafetyResult] = None) -> Optional[str]:
    """同批分组身份: 只由调用参数决定, 与授权根 auth_path 解耦 — 小欧 2026-10-14 / 2026-11-27

    抽出独立纯函数的理由: refusal_key 与 _group_size 两处都要这个表达式, 此前各写一遍,
    一处漏改即出现「弹窗按 auth 分组、组大小按 trust 数」的口径分裂(DRY)。

    2026-11-27 小欧 - 不再读 auth_path: 安全层产出的 auth_path 已是授权根(目录或精确目标),
      对此再调一次 trust_scope_path 会把「尚不存在的带点目录」E:\\dir.v1 收成盘根 E:\\
      (探针实证), 组键与组大小随之口径分裂(组大小算成 0, 弹窗文案出现"另有 -1 个同类调用")。
      分组只按参数路径收敛到目录: 同目录不同文件(写)、同目录不同删除目标都能并成一弹窗,
      授权范围仍由 auth_path 精确表达, 两件事互不干扰。
    safety_result 形参保留: 调用点(refusal_key/sandbox_gate)按既有签名传参, 分组不再消费它。
    """
    from app.safety.trust import extract_trust_path  # 延迟导入(与本模块既有模式一致)
    _p = extract_trust_path(tool_name, params or {})
    return trust_scope_path(_p, tool_name) if _p else _p


def _grant_all_auth_paths(safety_result, tool_name: str) -> None:
    """一次确认把全部目标目录授齐(用户只点一次, 不逐个弹) — 小欧-2026-11-27

    auth_paths 由安全层收集全部需确认目标; 单路径场景仓库旧字段 auth_path 兜底。
    """
    for _p in safety_result.all_auth_paths():
        grant_temp_auth_scoped(_p, tool_name, recursive=True)


def refusal_key(tool_name: str, params: dict, safety_result=None):
    """用户拒绝记忆键 (tool, auth/trust_path/shell-command) — 与同批合并组键同口径(小欧-2026-09-18)。
    shell 无 path 主键(trust 两集合皆无)时按 command 全文分组, 同命令合并、不同命令各弹。
    sandbox_gate 函数内延迟导入复用(防 handlers→safety_gate→sandbox_gate 环)。

    2026-10-14 小欧: 引用表达式改调 _group_ref 与组大小同源;
      shell 判定改 `normalize_tool_name(tool_name) in ("bash","execute_command")` — 与
      path_tool_safety_checker 同源; 原单写 == "bash" 漏 execute_command(它非别名而是独立注册名,
      normalize_tool_name 不归一到 bash), 致同一命令经两入口调用被拆成两组各弹一次。
      组键 tool_name 侧存归一名(防跨别名对不上)。"""
    from app.tools.tools_alias_mapper import normalize_tool_name
    _canon = normalize_tool_name(tool_name)
    _ref = _group_ref(_canon, params or {}, safety_result)
    if _ref is None and _canon in ("bash", "execute_command"):
        _ref = "cmd:" + str((params or {}).get("command") or "")
    return (_canon, _ref)


def _rejection_cache_of(agent) -> dict:
    """取任务级用户拒绝记忆 dict(不存在即建, 存 agent 属性随任务消亡) — 小欧-2026-09-18"""
    _c = getattr(agent, "_user_rejected_cache", None)
    if _c is None or not isinstance(_c, dict):
        _c = {}
        try:
            agent._user_rejected_cache = _c
        except Exception:
            pass
    return _c if isinstance(_c, dict) else {}


def _resolve_trust_impact(safety_result) -> str:
    """授权/信任影响面 — 小欧 2026-10-18

    取值 high / medium / low, 表示**这次授权一旦同意, 后果有多大**(用户据此判断勾不勾"信任"):
      high   = 删除类: 抹除不可撤销(递归删根集内目录 / 删允许根集外路径)
      medium = 写入类: 可覆写原内容, 后果居中(写代码目录或允许根集自身 / 写白名单外路径)
      low    = 其余: 命令级/任务级/注册表级/SQL 级确认, 不直接改文件内容

    取档真值源是 safety_level —— 12 个确认标签已一一对应"为什么需要确认",
    直接按标签归类是单一口径; 早期实现只看 auth_path 是否目录, 结果"删一个文件"与
    "写一个文件"影响面同为 low, 删的高危性完全没体现出来。

    与"是否需要确认"正交: 弹不弹窗与同意后后果多大是两回事, 互不推导。
    与"授权范围大小"(目录树/单文件)也正交: 范围由 trust_path 单独展示, 不在本字段编码。

    blocked 项永不进 HITL(实测 blocked 与 needs_confirm 无并存), 故只有三值, 无需第四档。

    SafetyLevel 是 StrEnum, 与裸 str 直接可比, 故此处无需再做 str() 归一(多一层无意义转换)。
    """
    level = getattr(safety_result, "safety_level", "")
    if level == SafetyLevel.DELETE_OUTSIDE_WHITELIST:
        return "high"
    if level in (SafetyLevel.WRITE_FORBIDDEN, SafetyLevel.WRITE_OUTSIDE_WHITELIST):
        return "medium"
    return "low"


def _confirm_payload(safety_result, group_size: int):
    """组装确认弹窗所需的原因句 / 分类 / 授权影响面 — 小欧 2026-10-18

    三者同源于同一个 SafetyResult, 放一起取避免编排层重复拆解。

    safety_level: 产地已归位到各判定分支直给(SafetyLevel 枚举), 本层只读不再反查。
    content: 恒载真实 message, bypass 亦然(2026-09-18 起 bypass 只由 auto_confirm 区分);
      同批多调用时追加"另有 N 个同类调用"提示。
    trust_impact: 授权影响面, 按 safety_level 归类(删=high / 写=medium / 其余=low)。
    """
    msg = getattr(safety_result, "message", "")
    level = getattr(safety_result, "safety_level", "")
    content = (msg or "") + (f"（另有 {group_size - 1} 个同类调用同批一并裁决）"
                             if group_size > 1 else "")
    return msg, level, _resolve_trust_impact(safety_result), content

def _summarize_reject_target(tool_name: str, params: dict) -> str:
    """被拒操作的一句话摘要 — 小欧 2026-10-18

    取值顺序: 工具自声明的 op_param(标识操作本身) → path/dest(标识操作对象)。
    取不到如实说"未提供可标识参数", 不编造。
    """
    p = params or {}
    from app.tools.registry import tool_registry
    meta = tool_registry.get_tool(tool_name)
    val = ""
    if meta is not None and getattr(meta, "op_param", None):
        val = str(p.get(meta.op_param) or "").strip()
    if not val:
        val = str(p.get("path") or p.get("dest") or "").strip()
    if not val:
        return "未提供可标识参数"
    return val if len(val) <= 80 else val[:80] + "…"


async def check_safety_and_confirm(agent, all_calls: List[Dict], step: int, _out: list = None, _denied_out: list = None) -> list:
        """安全检查+HITL确认 — 纯函数返回事件列表(MetaStep dict/replay) — 小欧 2026-09-06
        编排段序: 处理范围门 → 合法性初查 → 危险+权限总闸 → 确认(信任豁免/HITL弹窗);
        通过后交沙箱 run_sandbox_gate。(认领·未注册识别在解析层, 本层不再复判) — 小欧-2026-10-14

        拒绝/拦截是可恢复的(符合人类认知: 拒绝≠失败), 不置终态FAILED:
        - 把"工具被拒绝/拦截"作为 observation 写进LLM历史(_add_denial_feedback), 让LLM换方案;
        - 循环回 THINKING 由主循环 EXECUTING→THINKING 处理;
        - 仅当同类拒绝累计>=3次才由 _dispatch_handler 置 FAILED。 — 小欧 2026-07-13
        # 2026-07-18 小欧 修复: 超时/拒绝分流; 拒绝不终止整批, 收集_denied后继续检查剩余工具,
        #   最终只执行通过的call(通过_out返回过滤后的call列表)
        # 2026-08-11 小欧 修复: _denied从2元组(tool_name,reason)扩展为3元组(tool_name,reason,call),
        #   _out过滤从按tool_name改按id(call)对象精确标识(同批同名工具1个被拒不再误杀);
        #   反馈推迟到调用方build_observation之后(_denied_out回传), 由_add_denial_feedback精确到call写,
        #   消除"会执行的同名工具被误标被拦截"与"assistant双重写入"的矛盾
        # 2026-09-06 小欧: 事件只经 _events 单一列表路径返回(纯函数零并发副作用),
        #   删sandbox resumed旁路判定与事件透传plumbing; blocked/超时/拒绝错误并入列表, 签名落->list
        """
        from app.safety.path_tool_safety_checker import get_path_tool_safety_checker
        from app.safety.shell_readonly import (
            is_shell_readonly_whitelisted,  # 只读短路判定(延迟导入防环, 与sandbox_gate同款写法) — 小欧-2026-09-18; 2026-10-18 SRP 拆分后改指 shell_readonly
        )
        from app.safety.shell_tool_classify import is_shell_tool
        from app.safety.trust import (
            resolve_skip,  # 信任预查(同组路径归一已随分组收口到 _group_ref) — 小欧-2026-11-27
        )
        safety_checker = get_path_tool_safety_checker()

        _denied = []
        _events = []
        _confirm_cache = {}      # 同批合并: 组键(tool, auth_path或trust_path)→首call裁决, 组内其余复用 — 小欧-2026-09-18
        for call in all_calls:
            # 2026-10-18 小欧 - 归一化前置后, 直接用解析层写好的规范名 + 已归一参数(安全层不再重复归一)
            _cn = call.get("_normal_name") or call.get("tool_name", "?")
            _cp = call.get("tool_params", {})
            # 2026-12-09 小欧 - 注入本 call 的 call_id 供 multi_edit 登记分键(同批双调用互不清空/串扰);
            #   无 _tool_call_id 时回落 "" 单槽(直调兼容), 循环内每 call 重置防残留 — 小欧 2026-12-09
            from app.tools.context import _current_call_id
            _current_call_id.set(call.get("_tool_call_id") or "")

            # 范围门(2026-10-20 已下沉) — 未注册已在解析层认领(_registered), 本层不再复判 — 小欧 2026-10-20
            #   名单门统一收口 PathToolSafetyChecker(注册判定之后自守): 本层不再提前 continue,
            #   直调入口与 Agent 入口共用同一处归线判定, 避免两处名单各判一遍而漂移。

            # 门前合法性初查: 仅第1层格式(空值/盘符/保留字符/保留名), 进门即拦, 省信任预查/总闸/弹窗。
            #   存在性不在此判(本层处于全部执行之前, 同批兄弟产出尚未落地, 早判必误拦), 交各工具执行时刻自检。
            #   实现下沉 path_precheck.precheck_path_legality; 第3层警告门前不跑(参数不全且要贴执行)。
            from app.safety.path_precheck import precheck_path_legality
            _pre_err = precheck_path_legality(_cn, _cp)
            if _pre_err is not None:
                _events.append(agent._step_emitter.emit(MetaStep(
                    step=step, type="rejected",
                    content=f"工具 {_cn}路径{_pre_err}不合法",
                    reject_type="safety", tool_name=_cn
                )))
                _denied.append((_cn, f"工具 {_cn} 路径不合法: {_pre_err}", call))
                continue

            # 危险+权限 总闸: 池快照现取现递（PID 可被 OS 重用，不得缓存复用）— 小欧 2026-10-16
            from app.tools.fundamental.shell_engine import get_pool_pids_snapshot
            # 2026-10-19 小欧 - 目录数组归一化: 目录名单作用域由编排层开 —— 作用域在**生成的那一刻**
            #   就把名单原样落库(审计: 事后核查"这条路径当时按哪份名单判的"), 调用方无须另行落库,
            #   也不可能漏记。check_before_execute 内部再开一层时因可嵌套而复用, 仍只构建一次。
            # 2026-10-20 小欧 - fail-closed: 目录名单构建/判定异常就地转 blocked, 不放行也不让异常
            #   冒泡成任务崩溃。
            try:
                with directory_lists_scope(task_id=agent.task_id):
                    safety_result = safety_checker.check_before_execute(_cn, _cp, pool_pids=get_pool_pids_snapshot())
            except Exception as e:
                logger.error(f"[action] step={step} 目录名单构建/判定异常(硬拦 fail-closed): "
                             f"tool={_cn}, {e!r}")
                safety_result = SafetyResult(blocked=True, safety_level=SafetyLevel.BLOCK_COMMAND,
                                             message=f"目录名单构建失败, 拒绝执行: {e}")

            # 沙箱预检闸门 — 逻辑已拆分至 sandbox_gate.sandbox_precheck/sandbox_resolve
            # (2026-08-25 重构: 去嵌套闭包隐式耦合, Agent编排层落点, 三处汇合点共用, 每 call 恰好预检一次不重复)

            if safety_result.blocked:
                # 2026-08-28 小欧 决策日志审计: 拦截决策日志(SRP); blocked错误并入列表 — 小欧 2026-09-06
                logger.warning(f"[action] step={step} blocked: tool={_cn} reason={safety_result.message}")
                _events.append(agent._step_emitter.emit(MetaStep(
                    step=step, type="rejected",
                    content=f"工具 {_cn}拦截:{safety_result.message}",
                    reject_type="safety",
                    tool_name=_cn
                )))
                _denied.append((_cn, f"被安全策略拦截: {safety_result.message}", call))
                continue  # was: return  — 小欧 2026-07-18 修复

            # 只读短路: shell 只读白名单的 needs_confirm 不进网关, 仍落沙箱只读直通 — 小欧-2026-09-18
            #   读线处处放行(shell_path_check 只拦畸形路径与系统源外泄), 不产 auth_path, 无需按路径分流。
            #   与旁路(hitl.enabled=false)不同: 本条根本不问, 旁路是问了但自动答。
            _readonly = (safety_result.needs_confirm
                         and is_shell_tool(_cn)
                         and is_shell_readonly_whitelisted(str(_cp.get("command") or "")))
            if safety_result.needs_confirm and not _readonly:
                # 确认 — 信任预查移入本层(与"是否免确认"同层, SRP)。
                # 2026-11-27 小欧 - bash 参数无 path 键, extract_trust_path 恒 None 使目录信任永不命中;
                #   透传安全层已算出的 auth_path 作查询键(无则原逻辑不变) — 小欧-2026-11-27
                _skip = await resolve_skip(
                    agent.task_id, _cn, _cp,
                    path_override=getattr(safety_result, "auth_path", None),
                )
                if _skip:
                    # 信任让位: 清同组拒绝记忆, 信任后不吃旧拒 — 小欧 2026-10-20
                    _rej_cache = _rejection_cache_of(agent)
                    _rej_cache.pop(refusal_key(_cn, _cp, safety_result), None)
                    # 2026-12-09 小欧 - multi_edit 信任豁免后清 pending(全集已授权, 防残留被后续拒分支误消费) — 小欧 2026-12-09
                    if _cn == "multi_edit":
                        from app.tools.context import take_multi_edit_pending as _take_pend
                        _take_pend()
                    # 会话信任豁免: 免弹窗, 仍 grant auth_path 收口授权, 直通沙箱(trusted=True)
                    if safety_result.all_auth_paths():
                        try:
                            _grant_all_auth_paths(safety_result, _cn)
                        except Exception as e:
                            logger.warning(f"[action] 信任豁免grant_temp_auth失败不阻断: {e!r}")
                    _ok, _steps = await run_sandbox_gate(agent, step, call, _cn, _cp, safety_result, _denied, True)
                    _events.extend(_steps)
                    if not _ok:
                        continue
                    continue
                # 等待源头全收 hitl_gateway — create/wait/窗口/三处独立计时/trust_path/引用信组装 全部删,
                #   paused/resumed 由网关 publish(事件唯一入口); 本函数纯函数化收list — 小欧 2026-09-06
                from app.services.agent.handlers.hitl_gateway import (  # 同层调用(hitl→task单向, 无环) — 小欧 2026-09-06
                    ConfirmSpec,
                    hitl_confirm,
                )
                from app.services.task.task_state import (
                    get_stream_buffer,  # 延迟import防环 — 小欧 2026-09-06
                )
                _buf = get_stream_buffer(agent.task_id)
                if _buf is None:  # buffer仅编排层建(stream_orchestrator.py:273); 直调无缓冲即显式失败, 不静默 — 小健 2026-09-05
                    raise RuntimeError(f"[safety] StreamBuffer缺失(task={agent.task_id})")
                # 同批合并: 组键(tool, auth_path或trust_path)归一; 组内首call弹窗, 其余复用裁决(拒绝整组/确认同放) — 小欧-2026-09-18
                # shell 无 path 主键时 refusal_key 按 command 全文分组(同命令合并, 不同命令各弹) — 小欧-2026-09-18
                _group_key = refusal_key(_cn, _cp, safety_result)
                _gref = _group_key[1]   # 组键路径部分(改名避免与模块级 _group_ref() 同名遮蔽) — 小欧-2026-11-27
                _group_lead = _group_key not in _confirm_cache
                _bypass = bool(getattr(safety_result, "auto_confirm", False))  # 上移: 原在组首分支内, 复用分支 else 取不到(隐含未定义) — 小欧-2026-09-18
                # 用户拒绝记忆(2026-09-18 小欧): 同 (tool, path) 本任务内被用户拒绝过, 不再弹直接复用拒绝;
                #   信任清除记忆(用户已显式信任, 拒绝让位); bypass 全自动语义不受记忆约束
                _rej_cache = _rejection_cache_of(agent)
                if _group_key in _rej_cache and not _bypass:
                    # multi_edit: 缓存拒=待确认子集此前未获批, 只剔除该子集继续其余项, 不整call拒绝 — 小欧 2026-12-08
                    _steps = await _continue_after_partial_drop(agent, step, call, _cn, _cp, safety_result, _denied, "待确认路径此前已被拒绝, 本轮跳过执行")
                    if _steps is not None:
                        _events.extend(_steps)
                        continue
                    _rej_content = _rej_cache[_group_key]
                    logger.warning(f"[action] step={step} rejected-cached: tool={_cn} (本任务内已有拒绝记录, 不再重复确认)")
                    _events.append(agent._step_emitter.emit(MetaStep(
                        step=step, type="rejected", content=_rej_content, reject_type="user",
                        tool_name=_cn
                    )))
                    _denied.append((_cn, _rej_content, call))
                    continue
                if _group_lead:
                    if _cn == "bash":
                        _group_size = sum(
                            1 for c in all_calls
                            if c.get("tool_name") == "bash"
                            and str((c.get("tool_params") or {}).get("command") or "") == str(_cp.get("command") or ""))
                    else:
                        # 与组键同一表达式(DRY): 组大小恒按 _group_ref() 计数, 不再另写一份收敛逻辑
                        _group_size = sum(
                            1 for c in all_calls
                            if c.get("tool_name") == _cn
                            and _group_ref(c.get("tool_name", ""), c.get("tool_params") or {}) == _gref)
                    # 网关内统一: SUSPENDED→wait→EXECUTING / 脱敏 / trust_path / confirm_id回传 / 单点resolve收口
                    _msg, _sl, _trust_impact, _content = _confirm_payload(safety_result, _group_size)

                    _verdict = await hitl_confirm(agent, ConfirmSpec(
                        auto_confirm=_bypass, tool_name=_cn, params=_cp,
                        content=_content,
                        trust_impact=_trust_impact,
                        safety_level=_sl,
                        # 2026-10-14 小欧 - 透传 auth_path。
                        #   auth 轨(白名单外临时授权)此前在 HITL 链丢失 — 下游 hitl_gateway
                        #   已按 spec.path 优先消费, 但此处不传则它恒 None, 授权路径无处可查。
                        path=getattr(safety_result, "auth_path", None),
                        paths=tuple(getattr(safety_result, "auth_paths", ()) or ())))  # 多目标一次确认全授 — 小欧-2026-11-27
                    _confirm_cache[_group_key] = _verdict
                else:
                    _verdict = _confirm_cache[_group_key]   # 组内复用首call裁决, 不发第二次弹窗 — 小欧-2026-09-18
                if _bypass:
                    _bypass_confirmed = _verdict["confirmed"] or _verdict["expired"]  # 超时bypass放行 — 小欧 2026-09-06
                    # 2026-10-14 小欧 - 守卫补在授权之前。网关拒了
                    #   (_bypass_confirmed False)仍往下走 grant + run_sandbox_gate, 而下方 continue 会把
                    #   rejected 吞掉 — 用户已拒, 流程却照走。防御性: bypass 下 auto_confirm=True 使网关
                    #   自动确认, 本守卫几乎恒不触发, 仅网关异常时可拦(与 sandbox_gate 检查点 B 同构)。
                    if not _bypass_confirmed:
                        _events.append({"step": step, "tool_name": _cn,
                                        "rejected": "user", "reason": "bypass未确认即终止"})
                        continue
                    if safety_result.all_auth_paths():    # 授权路径非空即授齐全部, 不设trust_session门; 每个调用各授自己的目标 — 小欧-2026-11-27
                        try:
                            _grant_all_auth_paths(safety_result, _cn)
                        except Exception as e:
                            logger.warning(f"[action] bypass grant_temp_auth失败仍放行: {e!r}")
                    # auto_confirm 汇合路径 — 沙箱预检最后闸门(统一入口) — 小健 2026-09-04/2026-09-06
                    # 2026-09-19 小欧 修复: 恢复 _bypass_confirmed 透传(main_confirmed), 误删导致bypass下sandbox走110s+超时拒绝
                    _ok, _steps = await run_sandbox_gate(agent, step, call, _cn, _cp, safety_result, _denied,
                                                         _bypass_confirmed)
                    _events.extend(_steps)  # 汇合事件并入返回列表(透传plumbing删除) — 小欧 2026-09-06
                    if not _ok:
                        continue
                    continue

                # 等待源头已收网关(上方needs_confirm入口统一调hitl_confirm), 此处按verdict分流 — 小欧 2026-09-06
                if not _verdict["confirmed"]:                     # verdict四键恒在, 直接下标安全 — 小欧 2026-09-06
                    if _verdict["expired"]:
                        # 修复: 超时与拒绝分流 — 小欧 2026-07-18
                        logger.warning(f"[action] step={step} timeout: tool={_cn}")
                        _steps = await _continue_after_partial_drop(agent, step, call, _cn, _cp, safety_result, _denied, "待确认路径确认窗口已关闭未获授权, 本轮跳过执行")
                        if _steps is not None:
                            _events.extend(_steps)
                            continue
                        # 2026-10-11 小欧 - 文案去歧义: 原写"工具执行确认超时: {_cn}"把
                        #   主语说成"执行"，LLM 读到即以为工具慢/文件大，改用 write 重写整个文件再试，
                        #   同一受保护路径连撞 3 次判死胡同。
                        #   真实语义=确认窗口关闭、没收到人工授权，与"执行耗时"无关。
                        #   现措辞直指"未获授权 + 路径受保护 + 换策略"，让 LLM 换工具/换路径而非死磕。
                        #   reject_type 仍为 "timeout"(前端 deniedStepSet 停齿轮的控制信号, 不变)。
                        # 2026-10-11 小欧 - 报错补路径: 原文案只说"该路径受保护"却不说哪个路径,
                        #   人工排查时无从判断该去授权哪一处。现取 call 参数 path 优先、
                        #   回落 auth_path/trust_path, 让报错自带定位信息。
                        # 2026-10-18 小欧 - 超时文案按确认来源分流: auth_path 非空=路径授权未批, 说路径;
                        #   为空=工具级确认未批, 路径本身合法, 说路径即失实(LLM 会换路径重试而非改内容)。
                        _auth_path = getattr(safety_result, "auth_path", None)
                        if _auth_path:
                            _reason = (f"路径 {_auth_path} 未获授权; "
                                       f"该路径不在允许操作范围内, 需人工授权后方可访问")
                        else:
                            _detail = str(_cp.get("sql") or "").strip()
                            _shown = (repr(_detail[:60]) + "…") if len(_detail) > 60 else repr(_detail)
                            _reason = ("工具级安全确认未获批准(路径校验已通过, 拦截原因在操作内容本身); "
                                       f"待确认内容 sql={_shown}")
                        _events.append(agent._step_emitter.emit(MetaStep(
                            step=step, type="rejected",
                            content=(f"工具 {_cn} 执行被拒: {_reason}; "
                                     f"确认窗口已关闭(未收到人工授权)。"),
                            reject_type="timeout",
                            tool_name=_cn,
                            confirm_id=_verdict.get("confirm_id")  # 2026-10-11 小欧 前端按id精确关窗(详见文件头)
                        )))
                        _denied.append((_cn, _reason, call))
                    else:
                        logger.warning(f"[action] step={step} rejected: tool={_cn}")
                        # 2026-09-06 小欧: 拒绝不是error事件, 独立 type="user_rejected" 单独发
                        #   (不挂 error_type/severity, 不占 error 通道); 仅 blocked(拦截)/timeout(超时) 走 error —
                        #   前端按独立事件聚合 deniedStepSet 停齿轮, error 通道不再承载 user_rejected
                        # 2026-09-06 小欧 根因修复: user_rejected 必须带被拒工具名 tool_name,
                        #   否则 react_dispatch 回退主工具名 → 多工具并行拒绝死胡同计数记错键 — 小欧-2026-09-06
                        # 2026-10-18 小欧 - 三处措辞归一 + 附被拒操作摘要(原三处各说一套, 且不说拒的是哪个操作)
                        _rej_text = (f"用户拒绝执行工具 {_cn}。"
                                     f"被拒操作: {_summarize_reject_target(_cn, _cp)}")
                        # 记用户拒绝记忆(键与组键同口径), 同 (tool, path) 本任务内再派发不再弹
                        _rejection_cache_of(agent)[_group_key] = _rej_text
                        # multi_edit: 未获批只剔除待确认子集, 其余项继续执行。此分支必须在 rejected 事件与
                        #   _denied 登记之前, 否则整 call 被 _out 过滤掉, "其余项继续"形同虚设
                        #   (缓存拒/超时两分支同理, 见上) — 小欧 2026-12-08 三堂会审修正
                        _steps = await _continue_after_partial_drop(agent, step, call, _cn, _cp, safety_result, _denied, "待确认路径未获用户确认, 本轮跳过执行")
                        if _steps is not None:
                            _events.extend(_steps)
                            continue
                        _events.append(agent._step_emitter.emit(MetaStep(
                            step=step, type="rejected", content=_rej_text, reject_type="user",
                            tool_name=_cn,
                            confirm_id=_verdict.get("confirm_id")  # 2026-10-11 小欧 同 timeout 分支
                        )))
                        _denied.append((_cn, _rej_text, call))
                    continue  # was: return  — 小欧 2026-07-18 修复

                # 用户已确认: 仅凭auth_path授权(不设trust_session门), 每个调用各授自己的目标(删除线为精确目标, 非首调用也要授) — 小欧 2026-09-06/2026-11-27
                if safety_result.all_auth_paths():
                    try:
                        _grant_all_auth_paths(safety_result, _cn)
                        # 2026-09-06 小欧: 保留授权日志(决策日志SRP, 语义沿用2026-08-28)
                        logger.info(f"[action] step={step} resumed+auth: tool={_cn} path={safety_result.auth_path}")
                    except Exception as e:
                        logger.warning(f"[action] 确认后grant_temp_auth失败不阻断: {e!r}")
                # 用户确认汇合路径 — 2026-09-04 小健 DRY: 统一入口 — 小欧 2026-09-06
                _ok, _steps = await run_sandbox_gate(agent, step, call, _cn, _cp, safety_result, _denied, True)
                _events.extend(_steps)  # 用户确认汇合事件并入返回列表(透传plumbing删除) — 小欧 2026-09-06
                if not _ok:
                    continue
                continue

            # 信任豁免/safe 直通汇合点统一授权收口(2026-09-02 小欧) —
            #   path_tool_safety_checker 豁免返回 needs_confirm=False 但保留 auth_path,
            #   此处补 grant_temp_auth 闭环, 防"豁免跳窗不放行"(工具内部 validate_path 拦截执行失败)
            try:
                # 2026-09-03 小欧 修复: 白名单外豁免直通亦包 try/except, grant_temp_auth 异常不阻断 sandbox 汇合
                if safety_result.all_auth_paths():
                    _grant_all_auth_paths(safety_result, _cn)
            except Exception as e:
                logger.warning(f"[action] 豁免直通grant_temp_auth失败不阻断: {e!r}")

            # 循环体末尾汇合(仅 safe 直通/会话信任豁免触达) — 2026-09-04 小健 DRY: 统一入口
            _ok, _steps = await run_sandbox_gate(agent, step, call, _cn, _cp, safety_result, _denied,
                                                 trusted=False)   # 2026-10-17 小欧 - 信任已移入确认层, 本处无信任豁免
            _events.extend(_steps)  # 汇合事件并入返回列表(透传plumbing删除) — 小欧 2026-09-06
            if not _ok:
                continue

        # 回传未被拒的call索引给调用方 — 小欧 2026-07-18 修复
        # 2026-08-11 小欧: 用call对象id标识被拒调用,而非tool_name;
        #   原按tool_name过滤→同批同名工具(如2×edit)1个被拒全部误杀
        if _out is not None:
            _denied_call_ids = {id(d[2]) for d in _denied}
            _out[:] = [c for c in all_calls if id(c) not in _denied_call_ids]
        # 2026-08-11 小欧: _denied 回传调用方, 由 _add_denial_feedback 在 build_observation 后精确补写
        #   改 extend 追加(切片替换会抹掉调用方 pre-seed 的认领拒绝项; _out 过滤集仍替换)
        if _denied_out is not None:
            _denied_out.extend(_denied)

        return _events  # 单一列表出口返回事件(纯函数零并发副作用) — 小欧 2026-09-06

