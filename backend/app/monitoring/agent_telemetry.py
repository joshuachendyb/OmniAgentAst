# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-08-20 - 小欧 - 新建: 任务级遥测采集独立模块(11.2-B/C + 11.3)。
#   设计定位(北京老陈 2026-08-20 指示: 监控代码独立放 app/monitoring/)：本模块不依赖 agent 内部实现细节,
#   仅读取 agent 公开属性与 message_builder 既有能力; 全部"新增状态 + stats/context_overview 计算 + 落库聚合"
#   都在本文件, 核心 agent 文件仅薄钩子调用。
# 2026-08-20 - 小欧 - 修复: on_llm_call 补 model/provider 参数并在 _llm_calls dict 写入,
#   防 persist_llm_calls 读 r["model"] KeyError(三堂会审修复)。
#   修复: build_context_overview 的 injected_ratio clamp 到 min(injected, estimated)/max(estimated,1),
#   防 trim 后 estimated_tokens < injected_tokens 时 ratio 超 1.0 与 11.2-C "0~1" 矛盾。
# 2026-08-20 - 小欧 - 真实缺陷复核三遍修复: ①B1: finalize 的 context_truncated 改任务级判定(self._trim_count>0),
#   原读 _overview["truncated"]=末轮瞬时标志, 裁剪早于末轮漏报(现场 event 的 truncated 仍按 11.3 每轮语义不变);
#   ②C1: finalize 新增输出 trim_count/trim_tokens, 原 on_trim 采集数据不进 finalize 成死链路。
# 2026-08-21 - 小欧 - 11.6.3: _artifacts内存态收集+on_tool_call扩展artifacts参数+_merge_artifacts去重上限+build_final_stats_step真值
# 2026-08-21 - 小欧 - 差异设计落地: 新增 checkpoint_llm_calls() 运行中每轮
#   增量持久化 llm_calls(整表重写+唯一索引幂等去重), 中途崩溃监控数据最多丢最后一轮不再全丢;
#   ②Q2-D5 finalize_and_persist 落库失败 warning→error 提级留痕(保持降级不阻塞主链路)。
# 2026-08-22 - 小欧 - _merge_artifacts去重改为 tool_name+path 组合去重（设计补充：同路径不同工具应分别收集）
# 2026-08-22 - 小欧 - model结构化归一报告v1.25/v1.26 6.7: on_llm_call 形参 (model, provider) → tele_model: ModelRef
#   结构(dict 内保留 model/provider 单值派生键, 落库由 persist 层序列化); finalize 的 model/provider 两键 →
#   task_model=llm_model.model_dump_json()(F1 补 task_metrics 写入源); import 补 ModelRef
# 2026-08-23 - 小欧 - 三轮三堂会审修复: finalize 的 task_model 改任务快照优先(_agent._task_llm_model,
#   回退 llm_client.llm_model)——防共享单例被并发任务还原后记录到他人模型(既有竞态一并根治)
# 2026-09-04 - 小健 - 新增 collect_and_report(第2阶段拆分): 工具执行批后批量聚合从 action_handler.execute_tools 下沉,
#   收敛到 telemetry 模块, action_handler 不再持有 duration/artifacts 收集细节; 函数体完整复制不改逻辑
# 2026-09-04 - 小健 - SLAP修复: build_final_stats_step 加 outcome 参数(默认空串), 优先用传入的 outcome,
#   为空时 fallback 到 agent.status.value; 消除监控层隐式依赖核心状态 — 小健-2026-09-04
# 2026-09-05 - 小健 - 8.6 一拆三: _log_task_end 自 stream_reader.py 整份搬入(任务收尾日志+统计属遥测同类,
#   仅改 import 归属零逻辑改动, 禁backward无垫片); 追加 log_and_print import(TASK_END console 打印)
# 2026-09-05 - 小欧 - 防御加固(三堂会审): finalize 的 task_model 改走 _model_to_json 单向容错——原直呼
#   _tm.model_dump_json(), 非Pydantic模型(SimpleNamespace等) AttributeError 致整表遥测落库失败(一行序列化拖垮
#   全部指标, 与"降级不阻塞"声明相悖)。生产链路恒 ModelRef(Pydantic) 行为不变; 未来插件/轻量client出非Pydantic
#   模型时该字段保全降级, 不再拖垮整表。来源线索: 回归测试以 SimpleNamespace 伪装模型触发 ERROR 日志 4 次。
# 2026-09-11 - 小欧 - 方案: build_final_stats_step 补全统计 7 键(tool_stats/llm_call_count/retry_count/step_count),
#   删 content=""、severity="info" 冗余键; 每键 getattr 默认值兜底结构上永不产 None 键 — 小欧-2026-09-11
# 2026-09-11 - 小欧 - 设计缺陷修复: _log_task_end 的步骤剔除集由硬编码3种改为复用 _M_SKIP(单一来源),
#   消除同文件同目的两套维护, 防后续加类型时漏改导致 total_steps 不一致 — 小欧-2026-09-11
# 2026-09-11 - 小欧 - BUG-D修复: build_stats_step 的 _agent.steps 改为 getattr(_agent, "steps", []),
#   与 build_final_stats_step L219 对齐防御风格, 防 agent 无 steps 属性时崩溃 — 小欧-2026-09-11
# 2026-10-01 - 小欧 - 解 [1] E1/E2/4-1: ①_M_SKIP 提为公开常量 M_SKIP 并由 agent_runner 复用(原 agent_runner 另有一份硬编码 3 项子集, 两处口径不一致致两统计源不等), 补齐 chunk/thought-start/error/rejected 四类仅 SSE 不落库步; ②新增 count_business_steps() 作业务步计数单一真源, 兼容 dict(落库 step_json)与 Step 对象(运行期)两种形态统一取键, 原各写一份只认对象形态的列表推导在改读落库权威后会计成全量; ③三处 step_count 改走该函数且优先取落库权威源 _persisted_steps(原按 agent.steps 计会多计 preview action, 该标记 _emit_publish 才登记, 实测每轮多 1)
# 2026-10-03 小欧 - M_SKIP 内部按语义二分 SSE_ONLY_TYPES + PERSISTED_NON_BIZ_TYPES, 加断言保二分完备; agent_runner._SSE_ONLY_TYPES 改 import 消除重复定义(DRY), 内容与行为零变化 — 文档[5] 5.2 D4
# 2026-10-07 北京老陈 injected_ratio 语义纠正: 去掉 2026-08-20 加的 min() clamp, 改为注入量/装入量
#   (压缩比)。原式分子取 min 后, 只要注入≥装入比值恒为 1.0, 压缩前后无区别(无信息量);
#   现压缩成功显示 56.5×(226023/4000)、未压缩 1.1×、无注入 0.0×。前端 ContextOverviewCard 同步改倍数显示。
# 2026-10-07 北京老陈 summary 去截断: 原取最后一条 user/assistant content 的前 120 字,
#   半句切断且与前端已改的完整显示(TaskInfoBar 2026-09-09 移除 slice)不一致; 现取完整文本。
# 2026-10-07 北京老陈 新增 build_history_context_step(): history_context 帧构造单一出口,
#   react_loop 首帧(emit start 前)与 react_step 裁剪轮/每5轮共用(DRY); telemetry 只造帧, emit/publish 归调用方。
# 2026-10-08 北京老陈 裁定"不能误导用户" — 上下文卡片误导修正(小欧): ①删 injected_ratio(该值=注入量/装入量,
#   >1 才代表压缩生效但标签叫"压缩比"方向相反, 且未压缩时也不等于1.0 —— 实测 step=0 压缩后 1.056×、step=5 未压缩
#   0.921×, 同一字段两种场景语义相反), 改 compressed(_start_summary 非空权威判定)+compress_saved_pct(省%,夹逼≥0);
#   ②summary 改取注入源最后一条 user(set_injected_context 增 last_user_text 传入, 原取 conv 末条=用户本轮提问,
#     标签"最近"等于回显自己, 实测四条帧全是用户原话);
#   ③落库列 context_injected_ratio → context_compressed + context_compress_saved_pct(禁backward 不留旧列)。
# 2026-10-10 - 小欧  ①finalize 的 total_steps 漏走落库权威源(preview
#   action 多计致 task_metrics 与 chat_tasks 对不上账) → 三处重复取数收敛为 business_step_count(DRY);
#   ②compress_saved_pct 原用终态快照被夹逼成 0.0、与前端对不上账 → 改用首帧 conv token;
#   ③前缀「第N个link任务,」归 content 且前置拼接, compressed 只留情况文字, 并删冗余三元。
# 2026-10-10 - 小欧 补 _inject_frame 防御: 槽位由 None 改为预填空模板 —— 原为 None 时若未发首帧
#   就发后续帧(telemetry 中途挂载/首帧被跳过), dict(None) 抛 TypeError 整帧崩; 预填后返回同"无注入"
#   形态的空串键集, 前端按缺字段读出空 UI 如实显示。补单测 tests/test_history_context_frame.py(19 例)。
# 2026-10-10 - 小欧 _inject_frame 空模板四键→五键(增 content_link_mode): 该键随双字段拆分一并入库,
#   保持"未发首帧就发后续帧"时返回形状与"无注入"同形, 不靠调用方分支(DRY)。

# 2026-10-26 小欧 三堂会审 DRY: _injected_count/_injected_tokens 抽取为 _get_injected_facts 方法(原两处重复 getattr+or 链)

# 2026-10-26 小沈 - build_history_context_step 增顶层 content 构造(北京老陈令): 首帧算 content=userinput[10]+压缩情况
#   (无历史/直接注入/压缩模型[provider/model] 三态), 存槽 _first_frame_content, 后续帧从槽读保持不变; 槽位随 telemetry 实例每任务新建(天然隔离)。 — 小沈-2026-10-26
# 2026-11-03 小欧 - log_and_print 增 level 参数: _log_task_end 任务结束汇总显式传 level="WARNING"
#   (任务起止必须可见), 文件通道仍固定 INFO 落盘 — 小欧-2026-11-03
# 2026-11-19 小欧 - question_required/question_resolved 升格为 interact: 通用双向交互事件仅 SSE 不落库, 不计业务步
# 2026-11-21 小欧 - 产物收集改造: 来源由 llm_data.action.artifacts 改 other_data["artifacts"](职责归位);
#   只在 exec_code ∈ {success,warning} 时收集; 注入 tool_name 改为拷贝条目, 不再原地改写工具返回体;
#   去重键/上限/规范化统一走 app/utils/artifacts.merge_artifacts(超限保留最新并告警), 删 _merge_artifacts。
# 2026-11-21 20:27 小欧 - 修收集端 tool_name 过滤: 原推导式 `if not _a.get("tool_name")` 会把带非空
#   tool_name 的条目整条丢弃(与"拷贝后注入"语义矛盾, dict() 覆盖本已足够); 删过滤, 无条件覆盖注入。
# 2026-12-16 21:21 小欧 - 历史上下文情况文案二选一(北京老陈令): content_link_mode 只留「第N个link任务, 连续任务」;
#   compressed 改成品句——本轮新摘要(_pending_chain_summary_cover=True)显压缩成功(压缩前/压缩后/压缩率三数同源实际注入量),
#   其余(未触发/失败回退/复用往次摘要)显无压缩直接注入+实际注入tok; 落库 compress_saved_pct 同步改实际注入量作分子,
#   删首帧整轮conv快照槽(原分子含系统提示冒充压缩后量, 复用路径分母为0必显0.0%);
#   顶部行「* 压缩模型」标记同步只在本轮新摘要时加(关联修正, 原复用往次摘要也冒充本轮压缩);
#   tok 数值改折算显示(北京老陈令): 复用 agent_utils.fmt_tok(≥1M折M/≥1K折K一位, <1000原值), 禁原始数字直显;
#   变量命名三审归一(北京老陈令): 压缩前源量改 _before_compress_tokens(原名含compressed与压缩后量混淆)、
#   压缩后量别名 _after_tokens 与 _before_tokens 配对、情况句字符串改 _situation_text、注入量统一全称 _injected_count/_injected_tokens, 名实对齐。
# 2026-12-20 - 小欧 - 新增 FINAL_STATS_REQUIRED_KEYS/build_final_stats_fallback: final_stats 7 键门禁集与兜底帧结构单源(自 agent_runner._publish_final_stats 迁入), 接线方不再复制 schema; 同轮 import 排序修正(artifacts 多行/局部 import 顺序), 逻辑零变化
# 2026-12-21 - 小欧 - 新增 is_persisted_step_type 落库谓词单源(主Persister/子sink共用, rejected仅子链例外), 两链过滤逻辑收敛防漂移 — 小欧-2026-12-21
# 2026-12-21 16:16:03 小欧 - 北京老陈令: 「对话上下文」标题右侧两行文案合并为一行, 时间留前端渲染,
#   时间后文案全由后端组装——身份句(简化「第N轮对话」)+ 上下文条数 + 估算token + 占窗率(后端取
#   MAX_CONTEXT_TOKENS, 与 usage 帧 context_window 同源), 前端零拼接; 历史上下文段不动
# 2026-12-21 19:51:02 小欧 - 三堂会审修复: 占窗率取整改 int(x+0.5) 对齐前端 Math.round(half up),
#   原 Python round 为 half to even(22.5→22, 前端 23), 消除 x.5 边界差 1 个百分点
"""任务级遥测采集（独立模块，收敛全部监控状态/计算/产出）—— 小欧 2026-08-20

设计定位（北京老陈 2026-08-20 指示：监控代码独立放 app/monitoring/）：
- 本模块不依赖 agent 内部实现细节，仅读取 agent 的公开属性与 message_builder 既有能力；
- 全部"新增状态 + stats/context_overview 计算 + 落库聚合"都在本文件，核心 agent 文件仅薄钩子调用。
"""
import json  # _model_to_json 单向容错序列化(vars 兜底) — 小欧 2026-09-05
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.db.models.chat_models import ModelRef  # 归一: 模型身份唯一结构 — 小欧 2026-08-22
from app.logger import (  # log_and_print: TASK_END console 打印 — 小健 2026-09-05
    log_and_print,
    logger,
)
from app.monitoring import storage  # 落库层（独立，storage 内部惰性导入 database 防环）
from app.utils.artifacts import (  # 产物契约唯一实现 — 小欧 2026-11-21
    merge_artifacts,
    read_declared_artifacts,
)
from app.utils.time_utils import get_local_iso_timestamp  # final_stats 兜底帧时间戳同源

# 统计 step_count 时剔除的全部非业务 MetaStep type（与 11.2-B / 12.17 完全一致，单一来源）
# 2026-10-01 小欧: 提为公开常量 M_SKIP 并由 agent_runner 复用(解 [1] E1/E2)——
#   原 agent_runner 另有一份硬编码 3 项子集, 两处口径不一致致两统计源不等。
#   补齐 chunk/thought-start/error/rejected 四类仅 SSE 步(与 agent_runner._SSE_ONLY_TYPES 对齐):
#   它们自 2026-09 起不落 chat_task_steps, 故落库口径天然不含, 不补则两源恒不等。
#   剔除后仅剩业务步: action / observation / thought / final。
# 非业务步剔除集: 落库侧(不落 chat_task_steps) + 统计侧(落库但不计业务步) 两个维度之和。
# 2026-10-03 小欧 - 原为 14 字面量字面量块, 其内"仅SSE不落库类=3项"分组注释与真实路由矛盾
#   (实为 9 项不落库), 且与 agent_runner._SSE_ONLY_TYPES 重复定义; 改为按语义二分后由并集得出。
#   业务步 = 全部 − 本集合 = action / observation / thought / final。
# 2026-10-03 小欧 - agent_runner._SSE_ONLY_TYPES 改 import 本模块 SSE_ONLY_TYPES(DRY) — 文档[5] 5.2 D4
SSE_ONLY_TYPES = frozenset({          # 维度1: 仅 SSE 下发, 不落 chat_task_steps
    "chunk", "thought-start", "error", "usage", "paused",
    "resumed", "retrying", "cancelled", "rejected",
    "notice",  # 2026-10-25 小欧: 通知信封(事前/事后), 仅SSE不落库
    "interact",  # 2026-11-19 小欧: 通用双向交互事件(question 等), 仅SSE不落库
})
PERSISTED_NON_BIZ_TYPES = frozenset({ # 维度2: 落库(需回放)但不计业务步
    "start", "stats", "history_context", "final_stats", "authorization_required",  # 2026-10-04 小欧: context_overview 改名 history_context
})
M_SKIP = SSE_ONLY_TYPES | PERSISTED_NON_BIZ_TYPES
assert not (SSE_ONLY_TYPES & PERSISTED_NON_BIZ_TYPES), "两维度互斥, 同一类型不可同时归属"
_M_SKIP = M_SKIP  # 本模块内原名保持, 零改动既有引用


def is_persisted_step_type(event_type: str, *, allow_rejected: bool = False) -> bool:
    """落库步类型谓词单源(主/子两链共用): SSE-only类不落库, rejected仅子链以 allow_rejected=True 落库(尝试集统计需要); 预览帧由调用方先行剔除 — 小欧-2026-12-21。"""
    if allow_rejected and event_type == "rejected":
        return True
    return bool(event_type) and event_type not in SSE_ONLY_TYPES  # 空类型步恒非落库步(守卫收口谓词内, 全链受益) — 小欧-2026-12-21

# final_stats 帧 7 统计键(与 FinalStatsStep 构造门禁同集) — 发布侧门禁单源
FINAL_STATS_REQUIRED_KEYS = ("duration", "artifacts", "final_status", "tool_stats",
                             "llm_call_count", "retry_count", "step_count")


def build_final_stats_fallback(step: int, outcome: str) -> Dict[str, Any]:
    """telemetry 缺失/构建失败时的 7 键兜底帧

    结构单源在本模块: 折叠必达(始终有帧)且每键有值;
    step 由接线方决定(沿用 agent.llm_call_count, 与正常帧对齐)。
    """
    return {
        "type": "final_stats", "step": step, "timestamp": get_local_iso_timestamp(),
        "duration": 0.0, "artifacts": [], "final_status": outcome,
        "tool_stats": {}, "llm_call_count": 0, "retry_count": 0, "step_count": 0,
    }


def _model_to_json(_m):
    """模型身份结构→JSON串(单向容错): Pydantic 直调 model_dump_json; 其余取 vars 兜底;
    不可序列化降 None——绝不因一行序列化拖垮整表遥测落库 — 小欧 2026-09-05
    生产链路恒 ModelRef(Pydantic) 行为与原 `_tm.model_dump_json() if _tm else None` 逐字节等价。"""
    if _m is None:
        return None
    _mjd = getattr(_m, "model_dump_json", None)
    if callable(_mjd):
        try:
            return _mjd()
        except Exception:
            pass
    _d = vars(_m) if hasattr(_m, "__dict__") else None
    if _d:
        return json.dumps({k: v for k, v in _d.items() if not k.startswith("_")},
                          ensure_ascii=False, default=str)
    return None


def count_business_steps(steps) -> int:
    """业务步计数(单一真源) — 小欧 2026-10-01 解 [1] E1/E2/4-1

    口径: 剔除 M_SKIP 的全部非业务步后计数, 余下即 action/observation/thought/final。
    元素兼容 dict(落库后的 step_json 形态) 与 Step 对象(运行期 agent.steps 形态):
    两者取键方式不同(dict 走 ["type"], 对象走 .TYPE), 在此统一收口——
    原先各写一份只认对象形态的列表推导, 换读落库权威(dict 列表)后会取不到 type 而计成全量。
    调用方: agent_runner 的 chat_tasks.total_steps 与本模块两处 step_count。
    """
    n = 0
    for s in steps:
        t = s.get("type") if isinstance(s, dict) else getattr(s, "TYPE", "")
        if t not in M_SKIP:
            n += 1
    return n


def business_step_count(agent) -> int:
    """业务步计数(落库权威源优先) —— 单一真源 2026-10-10 小欧[20] 审计 B1

    病根: 落库权威源优先的取数逻辑曾逐字重复三处(build_stats_step / build_final_stats_step /
      finalize), 2026-10-01 改两处漏一处 —— finalize 仍按 agent.steps 计, 含 preview action
      (齿轮先行, _live_only 不落库) 时多计, 致 task_metrics.total_steps 比 chat_tasks.total_steps
      大, 监控面板与任务列表对不上账(违反"不能误导")。
    DRY: 三处收敛到本函数, 口径只有一处, 后续变更无处可漏。
    回落 agent.steps: 直调 telemetry 未跑 runner 时无 _persisted_steps。
    """
    db_steps = getattr(agent, "_persisted_steps", None)
    return count_business_steps(
        db_steps if db_steps is not None else getattr(agent, "steps", [])
    )


class TaskTelemetry:
    """单任务遥测采集器：状态 + 计算 + 产出（独立，不污染核心 agent）"""

    def __init__(self, task_id: str, session_id: str, agent):
        self.task_id = task_id
        self.session_id = session_id
        self.agent = agent
        self._run_start_ts: Optional[float] = None          # 任务真实起点（同源 stream_orchestrator:198）
        self._first_token_ts: Optional[float] = None        # 首 chunk 时延基准
        self._llm_calls: List[Dict[str, Any]] = []          # 逐次 LLM 调用明细（落 llm_calls）
        self._tool_stats: Dict[str, Dict[str, float]] = {}  # 工具聚合（落 task_tool_metrics）
        self._injected_context: Optional[Dict[str, Any]] = None  # 跨任务注入基线（固定快照）
        # 首帧 inject 定稿存此槽, 第2帧起复用(§3.1.1.6)
        # 2026-10-10 小欧: 预填四键空模板而非 None —— 原为 None 时若未发首帧就发后续帧
        #   (telemetry 中途挂载/首帧被跳过), dict(None) 抛 TypeError 整帧崩。预填后返回空模板,
        #   与"无注入"同形, 前端 contextFrame 按缺字段读出空 UI 如实显示。— 小欧-2026-10-10
        self._inject_frame: Dict[str, Any] = {
            "injected_message_count": "", "injected_estimated_tokens": "",
            "compressed": "", "summary": "", "content_link_mode": "",
        }
        # 2026-10-26 小沈: 首帧 content 存槽(userinput[10]+压缩情况), 后续帧从槽读保持不变
        self._first_frame_content: Optional[str] = None
        self._trim_count = 0
        self._trim_tokens = 0
        self._artifacts: List[Dict[str, str]] = []   # 任务产出物收集（内存态，终态随 final_stats / update_task 下发）— 小欧 2026-08-21

    # ── 生命周期钩子（由核心薄钩子调用）─────────────────────
    def on_start(self, start_time: Optional[float]) -> None:
        self._run_start_ts = start_time if start_time else time.time()

    def set_injected_context(self, snapshot: Dict[str, Any]) -> None:
        """跨任务注入上下文基线快照（start_step 注入后一次性写入，固定不随裁剪变）

        2026-10-09 北京老陈裁定[20]: 删 last_user_text(死字段, 串味见 [20] §2.6)
        """
        self._injected_context = {
            "message_count": int(snapshot.get("message_count", 0) or 0),
            "estimated_tokens": int(snapshot.get("estimated_tokens", 0) or 0),
        }

    def mark_first_token(self) -> None:
        if self._first_token_ts is None:
            self._first_token_ts = time.time()

    def on_llm_call(self, usage: Optional[Dict[str, Any]], duration: float = 0.0,
                    tele_model: Optional[ModelRef] = None,
                    error_type: Optional[str] = None, finish_reason: Optional[str] = None) -> None:
        """2026-08-22 小欧 归一报告v1.25 6.7: (model, provider) 分离形参 → tele_model: ModelRef 结构;
        dict 内保留 model/provider 单值派生键(设计 diff 明示), 落库由 persist 层序列化 tele_model"""
        _idx = len(self._llm_calls) + 1
        _u = usage or {}
        self._llm_calls.append({
            "task_id": self.task_id,
            "session_id": self.session_id,
            "call_index": _idx,
            "tele_model": tele_model,
            "model": tele_model.model if tele_model else None,
            "provider": tele_model.provider if tele_model else None,
            "duration_seconds": round(duration, 3),
            "prompt_tokens": int(_u.get("prompt_tokens") or 0),
            "completion_tokens": int(_u.get("completion_tokens") or 0),
            "total_tokens": int(_u.get("total_tokens") or 0),
            "error_type": error_type,
            "finish_reason": finish_reason,
            "timestamp": datetime.now().isoformat(sep=" "),
        })

    def on_trim(self, trimmed: bool, trimmed_tokens: int = 0) -> None:
        if trimmed:
            self._trim_count += 1
            self._trim_tokens += int(trimmed_tokens or 0)

    def on_tool_call(self, tool_name: str, success: bool, duration_seconds: float = 0.0,
                     artifacts: Optional[List[Dict[str, str]]] = None) -> None:
        """action 工具执行后聚合（权威数据源 = execution_result.llm_data.duration_ms/1000）"""
        _t = self._tool_stats.setdefault(tool_name, {"call_count": 0, "error_count": 0, "latency": 0.0})
        _t["call_count"] += 1
        if not success:
            _t["error_count"] += 1
        _t["latency"] += float(duration_seconds or 0)
        if artifacts and isinstance(artifacts, list):
            self._artifacts = merge_artifacts(self._artifacts, artifacts)

    def collect_and_report(self, all_calls: List[Any], results: List[Any]) -> None:
        """工具执行批后批量聚合遥测（从 action_handler.execute_tools 下沉）— 小健 2026-09-04

        遍历 all_calls+results 配对, 逐条调用 on_tool_call(tool_name, success, duration, artifacts)。
        产物来源唯一 = 工具返回体 other_data["artifacts"]（契约见 app/utils/artifacts.py）。
        """
        for _call, _res in zip(all_calls, results):
            _tname = _call.get("tool_name", "") if isinstance(_call, dict) else ""
            _ok = not isinstance(_res, Exception)
            _dur = 0.0
            _arts: List[Dict[str, str]] = []
            if _ok and isinstance(_res, dict):
                _llm_d = _res.get("llm_data") or {}
                _dur = float(_llm_d.get("duration_ms", 0) or 0) / 1000.0
                # 只有成功/警告才收产物: 失败态即便误声明也不能进清单 — 小欧 2026-11-21
                _st = _llm_d.get("status")
                _exec = _st.get("exec_code", "") if isinstance(_st, dict) else ""
                if _exec in ("success", "warning"):
                    # 拷贝后注入 tool_name, 绝不改写工具返回体里的原条目(SRP: 收集器不改生产者数据)
                    _arts = [dict(_a, tool_name=_tname)
                             for _a in read_declared_artifacts(_res)]
            self.on_tool_call(_tname, _ok, _dur, artifacts=_arts)


    # ── 产出（SSE 事件，独立计算）─────────────────────────
    def build_stats_step(self):
        """产出 MetaStep(type="stats") —— 与 11.2-B 字段口径一致"""
        from app.services.agent.steps.base import MetaStep  # 局部导入防环
        _agent = self.agent
        # 2026-10-01 小欧 解 [1] 4-1: 落库权威源优先, 与 chat_tasks.total_steps 同源等值;
        #   2026-10-10 小欧[20] 审计 B1: 取数收敛到 business_step_count(DRY, 三处一处口径)
        _step_count = business_step_count(_agent)
        _duration = round(time.time() - self._run_start_ts, 1) if self._run_start_ts else 0.0
        return MetaStep(
            step=getattr(_agent, "llm_call_count", 0),
            type="stats",
            content="",
            step_count=_step_count,
            llm_call_count=getattr(_agent, "llm_call_count", 0),
            retry_count=getattr(_agent, "_retry_count", 0),
            duration=_duration,
            severity="info",
        )

    def build_final_stats_step(self, outcome: str = ""):
        """产出 FinalStatsStep(type="final_stats") —— 终态统计独立事件（final 后单发；duration 与流式 stats 同 _run_start_ts 同源）— 小欧 2026-08-20
        outcome参数: 调用方显式传入终态(completed/failed/cancelled), 优先使用; 为空时fallback到agent.status — 小健 2026-09-04
        v1.4 2026-09-11 北京老陈定案: MetaStep → FinalStatsStep 独立子类(接线②) — 小欧 2026-09-11;
          steps/final_stats_step.py FinalStatsStep(7统计键强类型+构造门禁+TYPE="final_stats"+IS_DONE=True),
          本 build 产出该子类 —— 7 统计键逐键等价 MetaStep 时代(零 backward), type 键由 TYPE 类常量承载(删键),
          step 键怪癖(塞 llm_call_count)照单全收(零 backward, 前端逐键等价) — 小欧 2026-09-11
        """
        from app.services.agent.steps.final_stats_step import (
            FinalStatsStep,  # 局部导入防环 — 小欧 2026-09-11
        )
        _agent = self.agent
        _duration = round(time.time() - self._run_start_ts, 1) if self._run_start_ts else 0.0
        # 2026-09-03 小沈 修复: 增发final_status字段, 从agent.status.value派生,
        #   前端frames.finalStats.final_status据此兜底badge=failed, 防executionSteps中final step丢失时badge卡running — 小沈-2026-09-03
        # 2026-09-04 小健 SLAP修复: outcome显式传入优先, fallback到agent.status — 消除监控层隐式依赖核心状态
        _final_status = outcome if outcome else getattr(getattr(_agent, "status", None), "value", None)
        # 2026-09-11 小欧: step_count 算法同 build_stats_step(L188, _M_SKIP 过滤后计数) — 小欧-2026-09-11
        # 2026-10-01 小欧 解 [1] 4-1: 落库权威源优先, 与 chat_tasks.total_steps 同源等值;
        #   2026-10-10 小欧[20] 审计 B1: 取数收敛到 business_step_count(DRY)
        _step_count = business_step_count(_agent)
        return FinalStatsStep(
            step=getattr(_agent, "llm_call_count", 0),    #  llm_call_count 而非 step 序号 — 小欧 2026-08-20
            duration=_duration,                            # 同源：now - _run_start_ts（与 DB update_task 同一算式）— 小欧 2026-08-20
            artifacts=list(self._artifacts) or [],         # 任务产出物：action_handler 经 on_tool_call 收集（内存态，单一来源）— 小欧 2026-08-21; or []兜底空表=合法终值 — 小欧 2026-09-11
            step_count=_step_count or 0,                   # 算法同 build_stats_step L188（_M_SKIP 过滤后计数）— 小欧 2026-09-11
            llm_call_count=getattr(_agent, "llm_call_count", 0) or 0,  # 补全统计键 — 小欧 2026-09-11
            retry_count=getattr(_agent, "_retry_count", 0) or 0,      # 补全统计键 — 小欧 2026-09-11
            tool_stats=dict(self._tool_stats) or {},       # 权威源 _tool_stats（空表=合法终值，照发）— 小欧 2026-09-11
            final_status=_final_status or outcome,         # outcome 显式传入兜底，永不 None — 小欧 2026-09-11
        )

    @staticmethod
    def _compress_pct(after_tokens: int, before_tokens: int) -> float:
        """压缩率 —— (1 - 压缩后/压缩前)×100, 夹逼 ≥0, 1位小数

        2026-10-09 小欧: 帧内与落库两处共用, 单一真源防分叉(DRY); 分母为0返0.0。
        2026-12-16 小欧: 分子定案实际注入估算(压缩后量), 分母压缩前源量; 禁再用整轮 conv 量冒充压缩后。
        """
        return max(0.0, round((1 - after_tokens / before_tokens) * 100, 1)) if before_tokens else 0.0

    def _get_injected_facts(self) -> tuple:
        """注入事实数(条数+token) —— 锚点路径优先读 start_step 算好的事实数, 老路 fallback 到 set_injected_context

        2026-10-26 小欧 三堂会审 DRY: 原在 _build_history_context_frame 与 finalize 各写一遍 getattr+or 链,
          收敛为本方法, 单一真源防分叉。
        """
        _inj = self._injected_context or {}
        _count = int(getattr(self.agent, "_injected_effective_count", 0) or _inj.get("message_count", 0) or 0)
        _tokens = int(getattr(self.agent, "_injected_effective_tokens", 0) or _inj.get("estimated_tokens", 0) or 0)
        return _count, _tokens

    def _get_before_compress_tokens(self) -> int:
        """压缩率分母(原始内容 token) —— 仅压缩成功路径使用, 与显示用 _injected_effective_tokens 分离

        2026-10-26 小欧 三堂会审: BUG-6/BUG-7 语义拆分, 压缩率分母与前端展示/落库展示 token 不再共用字段。
        """
        _inj = self._injected_context or {}
        return int(getattr(self.agent, "_before_compress_tokens", 0) or _inj.get("estimated_tokens", 0) or 0)

    def _build_history_context_frame(self, step: int, meta: Dict[str, Any]) -> Dict[str, Any]:
        """组装 history_context 整帧 —— conv/inject 双分组一次成型([20] §3.1.1)

        2026-10-10 小欧: 顶层 content 拆进两个分组 —— conv.content / inject.content_link_mode,
          两段标题右侧各读各的(此前挤同一字段, 同一句在对话段与历史段显两遍); 顶层不再输出。
          禁 backward: 前端不做顶层回落读法。
        2026-10-09 小欧: conv 实数只取一次供帧内 conv 段(压缩率分子自 2026-12-16 改实际注入量); 两组互斥填充实(首帧 link 时 conv 全空);
          inject 首帧定稿存槽、第2帧起复用; summary 只在压缩成功时非空; link 判据内联。
        """
        # 2026-12-16 小欧: tok 折算复用 agent_utils.fmt_tok 单一真源(与前端 formatTokenK 同口径), 禁原始数字直显 — 北京老陈令
        from app.services.agent.agent_utils import fmt_tok
        from app.services.agent.message_builder import MessageBuilder
        _mb = self.agent.message_builder
        _conv_count = len(_mb.conversation_history)
        _conv_tokens = MessageBuilder._estimate_tokens(_mb.conversation_history)
        _conv_truncated = bool(getattr(_mb, "_trimmed_this_round", False))
        # link 判据: context_link_mode == "linked"。严禁取 context_root_task_id 非空
        #   (独立任务该字段=自身, 会误判; 见 stream_orchestrator)
        _linked = meta.get("context_link_mode") == "linked"

        if step > 0:
            _conv_identity = f"第{step}轮"
            # inject 组首帧已定稿存槽, 第2帧起直接复用, 此处不重算(YAGNI)
            _link_mode_content = ""
        elif _linked:
            # link 首帧 conv/inject 互斥: 本帧身份归 inject 组, conv 侧全空
            _conv_identity = ""
            # 2026-12-16 小欧: 身份文字只留「第N个link任务, 连续任务」(北京老陈令, 后接 compressed 成品句)
            _link_mode_content = (f"第{meta.get('context_link_index') or 1}个续聊任务.")
        else:
            _conv_identity = "独立任务,不注入历史上下文"
            _link_mode_content = ""
        # 2026-12-21 16:16:03 小欧 - 北京老陈令: 「对话上下文」标题右侧两行合并为一行, 时间留前端,
        #   时间后文案后端全组装(身份句 + 条数 + 估算token + 占窗率), 前端零拼接直显;
        #   窗口取 message_builder.MAX_CONTEXT_TOKENS(与 usage 帧 context_window 同源, react_step.py:574)。
        _conv_content: str = _conv_identity
        if _conv_identity:
            _conv_segments: List[str] = []
            if _conv_count:
                _conv_segments.append(f"上下文{_conv_count}条")
            if _conv_tokens:
                _conv_segments.append(f"估算约{fmt_tok(_conv_tokens).removesuffix('tok')}")
            _window = int(getattr(_mb, "MAX_CONTEXT_TOKENS", 0) or 0)
            if _window > 0 and _conv_tokens:
                # 2026-12-21 19:51:02 小欧 - 对齐前端 Math.round(half up): Python round 是 half to even(22.5→22 vs JS 23)
                _conv_segments.append(f"占窗率 {int((_conv_tokens / _window) * 100 + 0.5)}%")
            if _conv_segments:
                _conv_content += " · " + " · ".join(_conv_segments)
        # conv 实填当且仅当非"首帧link任务"(§3.1.1.1 总原则: 两组互斥)
        if step == 0 and _linked:
            _conv = {"content": "", "message_count": "", "estimated_tokens": "", "truncated": ""}
        else:
            _conv = {
                "content": _conv_content,
                "message_count": _conv_count,
                "estimated_tokens": _conv_tokens,
                "truncated": _conv_truncated,
            }

        if step == 0:
            if _linked:
                _injected_count, _injected_tokens = self._get_injected_facts()
                _summary = str(getattr(self.agent, "_start_summary", "") or "").strip()
                if not _injected_count:
                    _situation_text = "无历史上下文注入"
                elif _summary and getattr(self.agent, "_pending_chain_summary_cover", None) is True:
                    # 2026-12-16 小欧: 本轮真生成新摘要才标压缩成功(复用往次摘要时该信号为 None, 不冒充本轮压缩);
                    #   压缩前=_before_compress_tokens, 压缩后=实际注入估算, 两者同源算压缩率 — 北京老陈令
                    _before_tokens = self._get_before_compress_tokens()
                    # 2026-12-16 小欧: _injected_tokens 在此即压缩后量(实际注入的压缩结果), 别名 _after_tokens 与 _before_tokens 配对三审归一 — 北京老陈令
                    _after_tokens = _injected_tokens
                    _situation_text = (
                        f"历史上下文有压缩, 压缩前{fmt_tok(_before_tokens)}, "
                        f"压缩后{fmt_tok(_after_tokens)}, "
                        f"压缩率={self._compress_pct(_after_tokens, _before_tokens)}%"
                    )
                else:
                    # 2026-12-16 小欧: 未触发压缩/压缩失败回退/复用往次摘要 —— 本任务无压缩, 按实际注入量直报; tok=后接折算值(fmt_tok自带tok后缀, removesuffix 防叠词)
                    _situation_text = f"历史上下文无压缩;直接注入, 估算tok={fmt_tok(_injected_tokens).removesuffix('tok')}"
                self._inject_frame = {
                    # 2026-10-10 小欧 身份标识归本组(「历史上下文」段右侧); 前缀生成时即带, 不事后拼
                    "content_link_mode": _link_mode_content,
                    "injected_message_count": _injected_count,
                    "injected_estimated_tokens": _injected_tokens,
                    # 2026-12-16 小欧: compressed 只放上面三种互斥成品句(后端生成整句, 前端原样渲染) — 北京老陈令
                    "compressed": _situation_text,
                    "summary": _summary,
                }
            else:
                self._inject_frame = {
                    "injected_message_count": "", "injected_estimated_tokens": "",
                    "compressed": "", "summary": "", "content_link_mode": "",
                }
        return {
            "conv_context": _conv,
            # 浅拷贝出槽 —— MetaStep 存引用, 直接给槽会被调用方改写污染后续帧
            "inject_context": dict(self._inject_frame),
        }

    def build_history_context_step(self, step: int = 0):
        """构造 history_context MetaStep(单一出口, react_loop 首帧与 react_step 逐轮共用)

        适用场景: ① react_loop 装配完 conv 后、emit start 之前发首帧(压缩与不压缩都发);
                  ② react_step 裁剪轮/每5轮发水位更新。
        输出: MetaStep(type="history_context"); telemetry 未挂载时返回 None(调用方跳过)。
        2026-10-26 小沈: 首帧 content=userinput[10]+压缩情况(无历史/直接注入/压缩模型[provider/model] 三态), 后续帧从槽读保持不变。
        """
        _emitter = getattr(self.agent, "_step_emitter", None)
        if _emitter is None:
            return None
        from app.services.agent.steps import MetaStep
        _meta = getattr(self.agent, "_start_meta", None) or {}
        _frame = self._build_history_context_frame(step, _meta)
        # 2026-10-26 小沈: content 构造 — 首帧算好存槽, 后续帧从槽读
        if step == 0 or self._first_frame_content is None:
            _user_preview = getattr(self.agent, "_user_input_preview", "") or ""
            _content = _user_preview
            _summary = getattr(self.agent, "_start_summary", "") or ""
            # 2026-12-16 小欧: 「压缩模型」标记只认本轮新摘要(复用往次摘要无 _pending 信号, 不冒充本轮压缩) — 关联修正
            if _summary and getattr(self.agent, "_pending_chain_summary_cover", None) is True:
                _m = getattr(self.agent, "_task_llm_model", None) or getattr(getattr(self.agent, "llm_client", None), "llm_model", None)
                _provider = getattr(_m, "provider", "") or ""
                _model = getattr(_m, "model", "") or ""
                _content += f"* 压缩模型[{_provider}/{_model}]"
            else:
                # 有历史注入但无摘要 = 直接注入; 无注入则不追加 — 小沈-2026-10-26
                _inj = getattr(self.agent, "_injected_history_msgs", None) or []
                if _inj:
                    _content += "* 直接注入"
            self._first_frame_content = _content
        else:
            _content = self._first_frame_content
        return _emitter.emit(MetaStep(
            step=step, type="history_context", severity="info", content=_content, **_frame,
        ))

    # ── 终态聚合 + 落库 ─────────────────────────────────
    def finalize(self) -> Dict[str, Any]:
        """聚合 task_metrics 一行（字段名与 11.2-C task_metrics 列一致）"""
        _agent = self.agent
        _status = getattr(_agent, "status", None)
        _outcome = "completed"
        if _status is not None:
            _n = str(getattr(_status, "name", _status)).upper()
            if _n == "FAILED":
                _outcome = "failed"
            elif _n in ("CANCELLED", "CANCELED"):
                _outcome = "cancelled"
        # error_type 聚合：取首个非 None 的 llm_calls.error_type；否则按 outcome 推导
        _app_err = next((r["error_type"] for r in self._llm_calls if r.get("error_type")), None)
        if _app_err:
            _error_type = _app_err
        elif _outcome == "cancelled":
            _error_type = "user_cancel"
        elif _outcome == "failed":
            _error_type = "unknown"
        else:
            _error_type = None
        _duration = round(time.time() - self._run_start_ts, 1) if self._run_start_ts else 0.0
        _first_token_latency = (
            round(self._first_token_ts - self._run_start_ts, 3)
            if self._first_token_ts and self._run_start_ts else None
        )
        _llm_latency = round(sum(r["duration_seconds"] for r in self._llm_calls), 3)
        _tool_exec = round(sum(t["latency"] for t in self._tool_stats.values()), 3)
        _tokens = getattr(_agent, "task_accumulated_tokens", {}) or {}
        from app.services.agent.message_builder import MessageBuilder
        _mb = getattr(_agent, "message_builder", None)
        # 2026-10-10 小欧[20]: 落库快照自取数字(不再调 build_context_overview, 该函数已随双分组改造删除)
        _snap_count = len(_mb.conversation_history) if _mb is not None else 0
        _snap_tokens = MessageBuilder._estimate_tokens(_mb.conversation_history) if _mb is not None else 0
        _injected_count, _injected_tokens = self._get_injected_facts()
        _snap_summary = str(getattr(_agent, "_start_summary", "") or "").strip()
        _llm_client = getattr(_agent, "llm_client", None)
        _meta = getattr(_agent, "_start_meta", None)
        # 三堂会审修复: 任务快照优先——防单例被并发还原后 finalize 记录到他人模型 — 小欧 2026-08-22
        _tm = getattr(_agent, "_task_llm_model", None) or getattr(_llm_client, "llm_model", None)
        return {
            "task_id": self.task_id,
            "session_id": self.session_id,
            "context_root_task_id": (_meta or {}).get("context_root_task_id"),
            "context_link_mode": (_meta or {}).get("context_link_mode"),
            "outcome": _outcome,
            "error_type": _error_type,
            # 归一(小欧 2026-08-22 报告v1.25 6.7): model/provider 两键 → task_model JSON 串(F1 补写入源)
            "task_model": _model_to_json(_tm),
            # 2026-10-10 小欧[20] 审计 B1: 原 count_business_steps(_agent.steps) 用错源(preview action 多计),
            #   致 task_metrics.total_steps 比 chat_tasks.total_steps 大。改走落库权威(同源等值)
            "total_steps": business_step_count(_agent),
            "llm_call_count": getattr(_agent, "llm_call_count", 0),
            "retry_count": getattr(_agent, "_retry_count", 0),
            "tool_call_count": int(sum(t["call_count"] for t in self._tool_stats.values())),
            "tool_error_count": int(sum(t["error_count"] for t in self._tool_stats.values())),
            "duration_seconds": _duration,
            "llm_latency_seconds": _llm_latency,
            "tool_execution_seconds": _tool_exec,
            "first_token_latency_seconds": _first_token_latency,
            "prompt_tokens": int(_tokens.get("prompt_tokens", 0) or 0),
            "completion_tokens": int(_tokens.get("completion_tokens", 0) or 0),
            "total_tokens": int(_tokens.get("total_tokens", 0) or 0),
            "context_message_count": _snap_count,
            "context_estimated_tokens": _snap_tokens,
            "context_truncated": 1 if self._trim_count > 0 else 0,   # B1修复(复核确认): 任务级裁剪判定, 原读末轮瞬时标志致"裁剪早于末轮则漏报" — 小欧 2026-08-20
            "context_injected_message_count": _injected_count,
            "context_injected_estimated_tokens": _injected_tokens,
            # 2026-10-08 小欧 context_injected_ratio → 拆两个语义明确的列(禁 backward 不留旧列别名)。
            #   落库列名须与 storage._cols 同步, 且老库须走 PRAGMA 幂等补列(见 storage.init_monitoring_db)。
            "context_compressed": 1 if _snap_summary else 0,
            # 2026-10-09 小欧[20]: DB 列仍要 float(表结构不可变)
            # 2026-12-16 小欧: 分子改实际注入估算(_injected_tokens) —— 与帧内 compressed 成品句同源可对账;
            #   原首帧整轮 conv 量含系统提示冒充压缩后量, 本轮新摘要场景压缩率被系统性低估。
            "context_compress_saved_pct": (
                self._compress_pct(
                    _injected_tokens,
                    self._get_before_compress_tokens(),
                ) if _snap_summary else 0.0),
            "trim_count": self._trim_count,     # C1修复(复核确认): 原 on_trim 采集数据不进 finalize, 裁剪遥测死链路 — 小欧 2026-08-20
            "trim_tokens": self._trim_tokens,
            "created_at": datetime.now().isoformat(sep=" "),
        }

    def checkpoint_llm_calls(self) -> None:
        """运行中每轮增量持久化 llm_calls(整表重写+唯一索引幂等去重;中途崩溃最多丢最后一轮,不再全丢) — 12.2-Q5 小欧 2026-08-21"""
        try:
            storage.persist_llm_calls(self._llm_calls)
        except Exception as _e:
            logger.warning(f"[TaskTelemetry] llm_calls checkpoint 失败(降级): {_e!r}")

    def finalize_and_persist(self) -> None:
        """任务结束：task_metrics / task_tool_metrics / llm_calls 落 monitoring.db（非阻塞降级）"""
        try:
            _summary = self.finalize()
            storage.persist_task_metrics(_summary)
            storage.persist_tool_metrics(self.task_id, [
                {"task_id": self.task_id, "tool_name": _name,
                 "call_count": int(_v["call_count"]), "error_count": int(_v["error_count"]),
                 "total_latency_seconds": round(_v["latency"], 3)}
                for _name, _v in self._tool_stats.items()
            ])
            storage.persist_llm_calls(self._llm_calls)
        except Exception as _e:
            logger.error(f"[TaskTelemetry] 落库 monitoring.db 失败(降级不阻塞主链路, 监控数据缺失可凭此日志追溯): {_e!r}")  # 12.2-Q2: warning→error提级留痕 — 小欧 2026-08-21


def _log_task_end(task_id: str, end_type: str, start_time: Optional[float] = None,
                  steps: Optional[list] = None, agent: Any = None) -> None:
    """输出 TASK_END 日志（结束方式+耗时+步骤统计+LLM调用次数+累计token消耗）— 一行完整
    小健 2026-09-05 自 stream_reader.py 整份搬入(8.6 一拆三, 统计杂务归遥测同类), 逐字复制零改动"""
    parts = [f"task_id={task_id}", f"end_type={end_type}"]
    if start_time is not None:
        elapsed = time.time() - start_time
        parts.append(f"duration={elapsed:.2f}s")
    if agent is not None:
        parts.append(f"llm_calls={getattr(agent, 'llm_call_count', 0)}")
        # 累计 token 消耗(真实用量) — 小欧 2026-08-09: 修正 steps 中 usage=N 仅为 step 计数而非 token
        _au = getattr(agent, "accumulated_usage", None)
        if _au and isinstance(_au, dict):
            parts.append("usage_tokens=" + ",".join(
                f"{k}={_au.get(k, 0)}" for k in ("prompt_tokens", "completion_tokens", "total_tokens")))
        # 11.1 token 四层同构：追加任务级/会话级/链级累计输出 — 小欧 2026-08-20
        _tau = getattr(agent, "task_accumulated_tokens", None)
        if _tau and isinstance(_tau, dict):
            parts.append("task_acc=" + ",".join(
                f"{k}={_tau.get(k, 0)}" for k in ("prompt_tokens", "completion_tokens", "total_tokens")))
        _sau = getattr(agent, "session_accumulated_tokens", None)
        if _sau and isinstance(_sau, dict):
            parts.append("session_acc=" + ",".join(
                f"{k}={_sau.get(k, 0)}" for k in ("prompt_tokens", "completion_tokens", "total_tokens")))
        _cau = getattr(agent, "chain_accumulated_tokens", None)
        if _cau and isinstance(_cau, dict):
            parts.append("chain_acc=" + ",".join(
                f"{k}={_cau.get(k, 0)}" for k in ("prompt_tokens", "completion_tokens", "total_tokens")))
    if steps:
        counter: Dict[str, int] = {}
        for s in steps:
            t = s.get("type", "?") if isinstance(s, dict) else "?"
            counter[t] = counter.get(t, 0) + 1
        # 2026-08-09 - 小欧 - 三审收尾: usage 为非业务 Meta 步骤, 真实消耗由 usage_tokens 承担, 不混入业务统计;
        #   同性质非业务 MetaStep(paused/resumed/retrying/cancelled/authorization_required/start) 一并剔除, 与
        #   "Meta 步骤非业务步骤"注释自洽; 业务步骤(action/thought/observation/final/error)不计入排除,
        #   不误伤。total 必须在 pop 之后计算, 否则 total_steps 含排除项与注释声明矛盾。
        # 2026-08-18 小欧: chunk/error/usage/paused/resumed/retrying/cancelled 均仅SSE不落库,
        #   不入 current_execution_steps, total_steps 自然剔除; cancelled 经 task_runtime.task_cancel_check_and_yield(:90) append 进内存 steps 须显式剔除,
        #   收敛剔除集={cancelled,authorization_required,start}与 agent_runner:388 口径一致(10.4.4 第0步) — 小欧 2026-08-18(修正)
        # 2026-09-11 小欧: 剔除集改为复用 _M_SKIP(单一来源, 与 build_stats_step/build_final_stats_step 同源)
        for _t in list(counter.keys()):
            if _t in _M_SKIP:
                counter.pop(_t)
        total = sum(counter.values())
        step_summary = ",".join(f"{k}={v}" for k, v in sorted(counter.items()))
        if step_summary:
            parts.append(f"steps=[{step_summary}]")
        parts.append(f"total_steps={total}")
    _msg = f"[TASK_END] {time.strftime('%H:%M:%S')} {' | '.join(parts)}"
    log_and_print(_msg, level="WARNING")
