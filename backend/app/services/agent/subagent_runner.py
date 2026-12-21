# -*- coding: utf-8 -*-
"""subagent_runner — 子智能体创建与运行

职责：
  1. 查 SubagentRegistry 获取 SubagentConfig
  2. 创建子 UniversalAgent（独立 task_id、工具子集）
  3. 组装子智能体的任务描述（任务描述段落 + prompt 执行规范 + context 附加上下文 + 输出要求）
  4. 在私有事件总线 + 克隆上下文中跑有界 run_react_cycle
  5. 从 FinalStep.response 提取结果 + accumulated_usage，组装返回值

事件总线（关键设计）：
  run_react_cycle 入口强制 get_stream_buffer(task_id) 非空，否则抛 RuntimeError。
  子智能体在 _delegate_scope 内用 create_task_stream_buffer(sub_task_id, "", journal_sink=...)
  领一张私有通行证: 不进父 SSE, 步骤经落库桥按子任务ID写持久化存储, 终态回收内存后仍可按子任务ID查回。
  上下文副本使 clear_temp_auth（以及 task_id 等 set/reset 类操作）只作用于子作用域，父零污染。
  不用走 run_agent_in_background：那是用户任务语义（台账/取消/重连/统计），
  子过程是同步计算，套完整 runner 属类别错误。

递归防护（fail-closed，三层）：
  1. 配置层：子智能体分类先扣拒绝分类（AGENT/SYSTEM/MEDIA/宿主副作用），看不到 subagent 委托工具
  2. 运行层：子作用域内 set_current_delegate_callback(None) → 工具即使被动态灌回也拿不到回调
  3. 深度层：_current_delegate_depth 硬顶（基础值取设置项 agent.subagent_max_delegate_depth，缺省 1 层；
     精确 allow_delegate 放宽到 2 层，硬顶仍 2），run_delegate 入口校验 — 小欧 2026-12-02
  注：第 1 层单独不够 —— auto_inject_from_search 会按 searchtool 结果 load_category 把 AGENT
  整类灌回子智能体，而 ToolRetryEngine 持有同一个 _tools_dict 引用。

编辑历史:
  2026-11-28 - 小欧 - 按参考设计落码：同步委托 + 私有 buffer + 上下文副本 +
    递归三层 fail-closed + 墙钟超时 + 父取消轮询 + 有界收口 + model 分支复用父池 +
    构造失败 _close_quietly（共享池 close 为 no-op）
  2026-11-28 - 小欧 - 异步委托落地：background=True 立即返回 delegate_id 并后台执行，完成后经既有 inbox 注入通知父任务；父取消联动复用 _run_child_guarded 的既有轮询
2026-11-28 小欧 - 整改：track_task 透传；精确 allow_delegate 真正放行嵌套委托且深度≤2；只读白名单 fail-closed 但不过度误拒 read 工具；provider/api_base 合并进 model: ModelRef；支持可选 api_key；异步委托 usage 合并父账
2026-11-28 小欧 - 异步路径改调公开的 merge_delegate_usage；
  allow_delegate 与 system_prompt 前缀改走 UniversalAgent 显式形参（消除实例猴子补丁）；
  新增委托链根任务ID ContextVar，嵌套场景的取消轮询/入口判定/异步通知统一查根任务
  （"sub-" 前缀子任务ID在 running_tasks 无登记，原嵌套取消轮询恒 False 为死代码）；
  独立子 client 构造期判空 api_key 给可读错误；只读全集快照改走注册表缓存（注册/注销自动失效）
2026-11-28 小欧 - 重命名 subagent_runner 后恢复丢失的 api_key 构造期判空
2026-11-28 小欧 - 修正独立 client 跨端点判据: api_base 经模型决议补齐后恒非空, 原以非空判跨端点致永不复用父池; 改为与父端点比较, 同 provider 同端点复用父 httpx 池（同上行契约，防退化为请求期才炸）
2026-11-28 小欧 - 跨端点判据提取 _endpoint_differs 去重(_needs_child_client 与 _cross_endpoint 共用), 移除未用的 ModelRef 导入与行尾空白
2026-11-28 小欧 - 凭据与端点同口径(_resolve_child_env): 跨 provider 取目标 provider 配置的 key, 不再回落父 key(实测 agnes key 打 sensenova 端点 401), 父无 key 时不再误报"独立凭据为空";
  空白 key 按无鉴权端点不发 Authorization 头(与 is_blank_secret/auth_headers/resolver 同一约定); 复用父池判据收敛为单次计算(仅同 provider 同端点未自带凭据且换 model 才复用)
2026-11-28 小欧 - 子智能体快照补齐目标模型参数: 原只解析端点+凭据, 不解析 model_params, 跨 provider 子智能体把全局 chat_template_kwargs 发给拒收它的上游(实测 opencli/beam-free 400 unsupported_parameter,
  其摘除声明本就在 config 的 model_params 里); 现与 resolver 会话快照同一解析口径(parse_model_params/_resolve_max_tokens, inherit_missing=False)
2026-11-29 小欧 - 两路消息组装收口到 subagent_config.build_subagent_messages；子智能体改用 SubagentAgent 子类(自身 prompt 不拼主 Agent 通用)
2026-11-29 小欧 - 后台文案整改：启动摘要改 LLM 视角，inbox 结果按 status 区分完成/失败且硬截留痕，术语统一为委派subagent
2026-11-29 小欧 - 声明式 ruleset：deny 工具名并入排除清单、allow 并入白名单（构造期）；带通配的路径规则未实现
 2026-11-29 小欧 - 澄清两层边界：构造期只处理纯工具名规则，通配路径规则在 tool_executor 调用期判定
 2026-12-02 12:05:29 小欧 - 修正 build_subagent_messages 组装注释(输出要求在 system 而非 user); 仅注释不改逻辑
 2026-12-02 小欧 - 对齐 opencode 2.2.5: 模型校验简化为仅判断有无(有直接用/无回落config/父模型); 后台通知按delegate_id去重; 基础深度可配置; 委托前权限断言
 2026-12-02 小欧 - 时间墙改缺省1小时(3600s,校验上限7200); 取消/超时时对独立client用cancel()强关在飞LLM请求补中断缺口(复用父client绝不cancel, 防误杀父请求及_cancelled终态污染)
 2026-12-02 小欧 - 墙钟超时生效值改读设置项 agent.subagent_timeout_s(最高优先级统一覆盖, 缺省/非法回落类型配置); 三处配置同步; 深度键统一 agent.subagent_max_delegate_depth 与超时同段相邻
 2026-12-02 小欧 - _run_child_guarded docstring 补取消场景与作用域说明(超时/用户取消两条路径, 中断只作用于子智能体), 仅注释不改逻辑
2026-12-02 小欧 - 模型不可用容错: 工具model/config.model 提供方未配置或参数非法时按未传回落父会话/全局模型, 只告警不返回错误体; 跨provider配置解析失败不再拒绝委托; 移除后台通知去重集合(delegate_id 唯一无需去重)
2026-12-05 小欧 - 后台委托接入治理台账: 先占配额再建协程, 句柄交台账; 删父取消轮询改由台账级联; 独立状态变量区分完成/失败/取消, 取消收敛走看护; 清账删过渡强引用表(update见下条)
 2026-12-05 23:26 小欧 - 失败回传保真: 终态提取返回 (带 error_type 前缀的正文, error_type, 无前缀原文), 返回体按语义拆 content/error_message/message; 失败 response 固定文案不再吞掉真实原因
 2026-12-05 23:53 小欧 - running 启动提示文案精简为两句(已启动+通知机制/禁令与出路), 去掉重复标识与元话语
 2026-12-06 07:19 小欧 - 后台启动 message 去重复 delegate_id(已由独立字段给); 工具出口三态不变, message 交由工具层归 status.hint 渲染成「建议:」行
 2026-12-06 07:40 小欧 - 执行层按 background 分流(对齐 shell): 后台段(配额/台账/后台协程/返回running)抽成独立函数 _execute_background_delegate, run_delegate 主函数 if background 提前 return, 主体只走前台; _execute_delegate 基础执行体前后台仍共用, 逻辑零改动
 2026-12-06 07:48 小欧 - 命名整改: 内层 _background→_background_task (与外层入口区分)
 2026-12-06 07:57 小欧 - 后台完成回灌整改: ①结论全文进 inbox(去掉 _text[:300] 硬截, 父LLM只见片段会臆测补全; 超长由 _absorb_inbox 50000 保尾兜底), Hub 台账 result_ref 仍留 200 摘要; ②失败 reason 优先取 error_type(终态真实类型)再 reason, 修 _reason 恒为 error 的退化
 2026-12-06 08:00 小欧 - 命名对称整改: _start_background_delegate→_execute_background_delegate, 与前台 _execute_delegate 对称; docstring 与编辑历史旧名同步订正
 2026-12-06 08:47 小欧 - 后台配额文案去空格: "后台子智能体 数已达上限"→"后台子智能体数已达上限"(术语替换副作用)
 2026-12-06 08:52 小欧 - 5处error返回补结构化 error_type(unknown_agent/agent_denied/delegate_depth_exceeded/parent_cancelled/background_quota_exceeded), 供工具层按类型分派而非匹配文案
 2026-12-06 08:57 小欧 - 术语残留空格(子智能体+空格)清理; 修 register 竞态——先登记台账再 create_task, register 失败不建协程(原 create_task 早于 register, 失败时协程已启动无处取消); 用单元素 list 桥接 cancel 回调
 2026-12-06 11:27 小欧 - 前台执行流程整改: 删 _execute_delegate 中 _resolve_child_env 死分支(该函数恒返回 None 错误位); 前台4处error补结构化 error_type(construct_failed/blocked_tools/timeout/execution_error), 与后台对称可细分
 2026-12-06 11:48 小欧 - 后台两种完成场景整改: 无会话归属降级前台(不启动无法通知的后台); 父终态/通知失败时结果落库到会话保证可追溯; 保护inbox通知不被取消传播中断; session_id改由run_delegate传参不再重复查
 2026-12-06 12:10 小欧 - 修复双投递: asyncio.shield只保内部coroutine外层仍抛CancelledError, 导致兜底与被保护通知双投递(实测证实); 改为取消传播期直接跳过通知与兜底(父主动取消不需被告知, Hub看护已收敛), 去掉shield
 2026-12-06 13:15 小欧 - 会话归属统一: subagent session_id 改从DB反查(get_task_session_id, 与shell bg_shell_notifier同款), DB是权威任务清理后仍可查; 删死import get_task_field
 2026-12-06 13:40 小欧 - 后台完成通知改走统一路由 route_background_notice(shell/subagent共用): 会话活跃投inbox/空闲唤醒新轮次(wake-on-idle, 对齐opencode/Claude业界模式), 失败才B落库兜底; 删死import inject_system_notice
 2026-12-06 13:47 小欧 - 全系统一致性: 统一路由已适配 inject_system_notice 结构化返回(delivered/persisted), inbox 满已落库不再触发 B 兜底重复落库
 2026-12-06 13:58 小欧 - 命名整改(与shell对称): 后台完成投递内联段抽成独立函数 handle_delegate_completion, 与 shell handle_shell_completion 对称; 通用投递函数改名 deliver_background_result
 2026-12-06 14:03 小欧 - 清理: 删 handle_delegate_completion 死参数 cancel_requested(从未传入恒False, 取消已由 except CancelledError 覆盖, YAGNI)
  2026-12-06 16:52 小欧 - 语义整改: _execute_delegate 返回键 steps→llm_call_count(值本就是LLM调用轮数, 非业务步数 step_count); 消除工具层把轮数渲染成"N步"的失实
  2026-12-06 17:53 小欧 - 结束端 base 齐备: 失败 reason 归一到 Hub 白名单(timeout/error), 细分 error_type 经 hub.finish(event_extra) 送前端; 原 error_type 原样传被白名单归一为空致失败原因丢失
  2026-12-07 小欧 - 子任务步骤持久化: 子作用域挂落库桥, 步骤按子任务ID落库, 终态回收内存后仍可查;
    执行体返回体补子任务ID/工具链/产出物; 后台登记采样回调, 终态二级三样经台账事件附加字段送出。

 2026-12-07 小欧 - 二级正确性整改: ①落库桥只收业务步(丢 SSE-only 与预览 action), 消除逐 token
   落库并让持久化工具链只含实际执行集; ②失败/超时返回体补 sub_task_id 与 artifacts, 后台终态在
   结果缺链时从已持久化业务步补齐, 失败也有二级调用链。

 2026-12-07 小欧 - 结果入口对齐设计 6.3: Hub 终态改 result{ref, summary}, delegate 的 200 字摘要落
   summary(ref 留空), 取代扁平 result_ref。
  2026-12-12 小欧 - 子代理工具判定全局复盘: _delegate_allowed_tool 分类禁令绝对、具名禁令可被类型 allow_tools 显式覆盖(confirm 类工具不再整类否决); _delegate_blocking_tool 删除 confirm_fn 单独触发(仅文案供给, 判定权在执行层三线门); brief 不可用清单改为扣除本类型已授权项与判定同源 — 小欧-2026-12-12
  2026-12-12 小欧 - 排除集公式收口: _excluded 改为 (deny_tools − allow_tools) ∪ (注册 − 可用集), 与判定函数及 brief 扣除口径同源(原并集式抵消显式授权覆盖) — 小欧-2026-12-12
  2026-12-12 小欧 - 子智能体超时/深度两键改名 tuning.agent.subagent_* 并迁调优组智能体行为小节(旧键 agent.subagent_* 废弃); 两处读取同步改键 — 小欧-2026-12-12
  2026-12-13 小欧 - 生命周期事件统一信封: event_fields 只保留开始事件(label+delegate_id 进 payload), 状态/终态专属字段删改 Hub 统一构造(无内容=null, 二级经 event_extra 进 payload); 未用事件常量导入一并删除 — 小欧-2026-12-13
  2026-12-13 小欧 - 事件名与 delegate kind 收口至 task_constant 单源, 本模块改导入复用(委托登记逻辑不变)
  2026-12-14 小欧 - delegate label 改条目表(类型/描述/说明); 终态事实只进 result 条目(摘要/错误类型), 运行期计数与工具链归 runtime 采样, 不再经 event_extra 重复下发
 2026-12-16 小欧 - 终态 result 去掉 ref(delegate 无输出文件, 白名单不含 ref, 原空 ref 每次被剔除并记 error)
 2026-12-16 小欧 - _delegate_label 的 config 补 SubagentConfig 类型标注(与同文件执行入口同型) — 小欧-2026-12-16
  2026-12-18 小欧 - 订正后台委托三处过期注释(event_extra 已删、result 变量用途; 现行 error_type 进 result 条目; 仅注释, 逻辑不变) — 小欧-2026-12-18

  2026-12-20 小欧 - _delegate_label 类型条目值中文化(BUILTIN_AGENT_NAMES 单源, 未知类型回落 agent_id 原样): 消浮层标题/类型行英文 slug 双显
  2026-12-20 小欧 - 三堂会审整改: 执行体finally不再清holder桥(桥生命周期改由Hub在finish/_converge断sample时收口; 先清使取消收敛读不到agent致终态artifacts恒空), 桥注释同步 — 小欧-2026-12-20
  2026-12-21 小欧 - 三级ref出生即定: 后台入口预生成sub_task_id传入执行体(登记started.payload.tertiary.ref与快照投影同源), 前台内部生成不变 — 小欧-2026-12-21
  2026-12-21 小欧 - 落库审查整改: 子步session_id贯通(后台/前台降级两路均传入)使保留清理可按会话回收; sink改以共用谓词过滤+atxn重试3次+失败上抛缓冲层(不再吞没其重试与降级标记); sub_task_id熵6位→12位hex(两生成点同式)防碰撞串扰 — 小欧-2026-12-21
  2026-12-21 小欧 - 后台委托客户端生命周期修复(实测 delegate 因父任务收尾关池而 "client has been closed" 失败): 新增 _needs_own_llm_client 所有权判定单源, 后台消费者恒独占自有LLMClient与连接池(不与父跨生命周期借池), 由自身finally关闭; 未来后台模式同法复用 _child_llm_client(share_parent_pool=False) — 小欧-2026-12-21

"""
# TODO(对齐 opencode 2.2.5, 2026-12-02 小欧, 暂不实施):
#   子智能体会话续聊: 用 sessionID 对运行/已完成的委托追加指令, 需子智能体会话持久化(现用完即回收, 无持久会话)
import asyncio
import contextvars
import threading
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional, Tuple

from app.logger import logger
from app.services.agent.universal_agent import UniversalAgent
from app.services.task.task_constant import (  # 2026-12-13 小欧 - 收口至 task_constant 单源
    EVENT_TASK_STARTED,
    KIND_DELEGATE,
    TERTIARY_REF_PROVIDERS,
)
from app.services.task.task_hub import (  # 2026-12-05 小欧: 后台任务治理
    TaskRecord,
    hub,
)
from app.services.task.task_payload import field
from app.services.task.task_state import (
    create_task_stream_buffer,
    is_cancel_requested,
    reclaim_memory_buffer,
)
from app.tools.agent.subagent_baseline import load_baseline, load_deny_agents
from app.tools.agent.subagent_config import (
    BUILTIN_AGENT_NAMES,
    SubagentConfig,
    build_subagent_messages,
    get_subagent_registry,
)
from app.tools.context import (
    _current_delegate_depth,
    get_delegate_root_task,
    reset_current_delegate_callback,
    reset_delegate_root_task,
    set_current_delegate_callback,
    set_delegate_root_task,
)
from app.tools.registry import tool_registry
from app.tools.tool_types import ToolCategory


class SubagentAgent(UniversalAgent):
    """子智能体：system prompt 只用自身 brief，不拼主 Agent 通用 prompt — 小欧 2026-11-29
    只在子类覆盖，主 Agent 的 UniversalAgent._get_system_prompt 不改
    """
    def _get_system_prompt(self) -> str:
        return getattr(self, "_system_prompt_prefix", "") or "System: 通用助手"


def _effective_timeout(config) -> float:
    """墙钟超时生效值：设置项 tuning.agent.subagent_timeout_s 为唯一真源，缺键/非法回落 config.timeout_s（类型默认 3600 / 插件可自定义）— 小欧 2026-12-02，改键同步 — 小欧-2026-12-12"""
    from app.config import get_config
    v = get_config().get("tuning.agent.subagent_timeout_s", None)  # 2026-12-12 小欧 - 旧键 agent.subagent_timeout_s 废弃 — 小欧-2026-12-12
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 5 <= v <= 7200:
        return float(v)
    return float(config.timeout_s)


MAX_DELEGATE_DEPTH = 1        # 默认 1 层委托；精确 allow_delegate=True 时放宽到 2 层，仍不超过 2
_POLL_S = 1.0                 # 取消/超时轮询步长（异步等待，不阻塞事件循环）
_CANCEL_GRACE_S = 5.0         # 取消后等待子任务真正退出的上限；超时即放弃等待并留错误日志

# 2026-12-05 小欧 - 清账(8.1 步骤6): 删 _background_delegates 过渡强引用表。
#   在跑句柄由 Hub 台账持强引用(record.handle), 终态由 hub.finish 释放, 不再需要第二份登记。

async def _persist_sub_step_sink(task_id: str, session_id: str, seq: int,
                                 event_type: str, payload_dict: Dict[str, Any]) -> None:
    """子任务步骤落库桥: 经缓冲区的落库扩展位接入, 步骤按子任务ID写持久化存储。

    落库失败上抛缓冲层: 本函数记一次日志后重新抛出, 由缓冲层统一重试与降级标记(不阻断子任务执行); 此前在此吞没使缓冲层重试/降级永不触发, 已改正 — 小欧-2026-12-21。
    只落「业务步」与 rejected: 与主链同口径丢弃 SSE-only(chunk/usage/notice 等)与预览 action,
    避免逐 token 落库拖垮吞吐; 但 rejected(被拦截/拒绝/超时)必须落库——终态 build_tool_chain
    读库拼"尝试集"时靠它补齐被拦截项, 否则全拦截轮漏计、部分拦截丢项, 与运行期采样不同口径。
    — 小欧 2026-12-08
    """
    from app.monitoring.agent_telemetry import is_persisted_step_type

    if payload_dict.get("_live_only"):
        return
    if not is_persisted_step_type(event_type, allow_rejected=True):
        return
    try:
        from app.db import db
        from app.services.chat.storage import append_execution_step

        def _write(conn):
            append_execution_step(conn, 0, session_id or "", int(seq),
                                  dict(payload_dict or {}), task_id=task_id)

        await db.atxn("chat", _write, retry_locked=3)
    except Exception as exc:
        logger.warning(f"[subagent_runner] 子任务步骤落库失败 {task_id} seq={seq}: {exc!r}")
        raise


@asynccontextmanager
async def _delegate_scope(sub_task_id: str, session_id: str = ""):
    """私有事件总线 + 克隆上下文：子智能体的框架准入与全局状态隔离收口于此

    约束：返回的 ctx 只能交给一个 asyncio.create_task 使用 —— 同一个 Context 不能被两个
    任务同时进入（否则 RuntimeError: cannot enter context）。
    """
    create_task_stream_buffer(sub_task_id, session_id, journal_sink=_persist_sub_step_sink)
    ctx = contextvars.copy_context()
    try:
        yield ctx
    finally:
        # 走到这里时子任务必须已结束（成功/异常/取消都在 _run_child_guarded 收口），
        # 否则回收后子任务仍会往空 buffer 写 → publish/ask_question 抛 RuntimeError。
        reclaim_memory_buffer(sub_task_id)


async def _run_child_guarded(sub_agent, sub_task: str, scope_ctx,
                             *, parent_task_id: str, timeout_s: float,
                             cancel_llm: bool = False) -> None:
    """在子作用域内跑子智能体：递归 fail-closed + 墙钟超时 + 父取消联动，收口在一处

    cancel_llm: 子智能体是否持有独立 llm_client（仅独立 client 才允许 cancel；
      复用父 client 时 cancel 会误杀父请求并污染其 _cancelled 终态）— 小欧 2026-12-02

    取消场景与作用域（中断只作用于子智能体，父 Agent 不因此被废）：
      1. 墙钟超时：子智能体到时被强制终止并回收，父 Agent 收到失败观察结果后自行决策继续；
      2. 用户取消父任务：父先停，本收口保证子也真正停下（否则子空跑并往已回收 buffer 写而报错）。
    两条路径都只在此收口子智能体，不反向影响父；cancel_llm 仅子持独立 client 时为真，
    共用父 client 时 cancel 会置 _cancelled 终态（reset_cancel 不清）并把父后续调用全废。

    为什么不用 `await asyncio.create_task(...)` 直等：父任务被取消时，等的一方抛
    CancelledError 但**不会**取消被等的任务，子任务会继续跑；而 _delegate_scope 的
    finally 已经回收了 buffer → 子任务下一次 publish/ask_question 直接 RuntimeError。
    所以必须显式持有句柄：取消 → cancel() → 有界等待它真的结束 → 才允许回收
    （宽限期 `_CANCEL_GRACE_S` 内未退出则放弃等待并留错误日志，见 finally）。

    收口顺序（见 finally）：仅独立 client 时先 cancel 子 LLM 连接打断了 TTFB 等待 →
    再 cancel 子协程 → 有界等待收尾 → 由上层回收 buffer。 — 小欧 2026-12-02
    """
    async def _child():
        # 运行层 fail-closed：子作用域先清空委托回调；若子智能体精确放行嵌套委托，
        # 入口层在子智能体实际调用委托工具时重新注入，仍受深度硬顶约束。
        _cb_token = set_current_delegate_callback(None)
        _d_token = _current_delegate_depth.set(_current_delegate_depth.get() + 1)
        try:
            await sub_agent.run_react_cycle(task=sub_task)   # 不设步数上限，靠 timeout_s 墙钟兜底 — 小欧 2026-11-29
        finally:
            _current_delegate_depth.reset(_d_token)
            reset_current_delegate_callback(_cb_token)

    task = asyncio.create_task(_child(), context=scope_ctx, name=f"delegate:{sub_agent.task_id}")
    deadline = time.monotonic() + float(timeout_s)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=_POLL_S)
            if task in done:
                task.result()                    # 子智能体的异常原样抛出（含 CancelledError）
                return
            # 2026-12-05 小欧: 父取消轮询已删 —— 父任务取消会打断本 await, 由 finally cancel 子任务;
            #   取消唯一路径 cancel_task 必然 cancel agent 句柄。
            if time.monotonic() >= deadline:
                raise asyncio.TimeoutError(f"子智能体超时({timeout_s}s)已强制终止")
    finally:
        if not task.done():
            # 中断收口见本函数 docstring：仅独立 client 先 cancel 子 LLM 连接打断 TTFB，再 cancel 子协程 — 小欧 2026-12-02
            if cancel_llm:
                _child_llm = getattr(sub_agent, "llm_client", None)
                if _child_llm is not None:
                    try:
                        await _child_llm.cancel()
                        logger.info(f"[subagent_runner] 子智能体{sub_agent.task_id} 独立client在飞LLM请求已强制中断")
                    except Exception as e:
                        logger.warning(f"[subagent_runner] 子智能体{sub_agent.task_id} 中断LLM请求失败: {e}")
            task.cancel()
            # 有界等待：cancel() 只是"请求取消"，子任务若正卡在同步工具里，取消要等工具返回才生效。
            # 无界 await 会把父任务的超时/取消一起拖长（违背"耗时有界"），故设二次上限。
            _done, _ = await asyncio.wait({task}, timeout=_CANCEL_GRACE_S)
            if task not in _done:
                # 放弃等待：buffer 会被上层回收，子任务后续 publish 会抛 RuntimeError 并被任务自身吞进
                # "Task exception was never retrieved" 日志。这是"宁可留日志也不挂死父任务"的取舍。
                logger.error(
                    f"[subagent_runner] 子智能体{sub_agent.task_id} 取消后 {_CANCEL_GRACE_S}s 仍未退出，"
                    f"放弃等待（其后续输出将因 buffer 已回收而报错）"
                )


def _delegate_allowed_tool(name: str, meta, deny_categories, deny_tools, allow_tools) -> bool:
    """子智能体工具放行判定：三份清单来自 load_baseline（正常源自 SubagentTools.md，加载失败时 deny 为硬编码最小禁令）— 小欧 2026-11-29 / 2026-12-12
    2026-12-12 全局复盘: 分类禁令绝对(deny_categories 不可被任何类型覆盖); 具名禁令(deny_tools)
    可被该类型 allow_tools 显式授权覆盖(如 bash), 确认语义交执行层逐命令三线门(HIGH拦/MEDIUM走确认/路径线),
    不再以工具级 confirm_fn 一票否决整类工具 — 小欧-2026-12-12"""
    if meta is None or not meta.visible_to_llm:
        return False
    if meta.category in deny_categories:
        return False
    if name in allow_tools:
        return True
    if name in deny_tools:
        return False
    if meta.needs_confirmation or meta.confirm_fn is not None:
        return False
    return meta.action_kind == "read"


def _delegate_blocking_tool(sub_agent, *, allow_delegate: bool = False) -> Optional[str]:
    """剩余工具里出现"需人工确认/交互"者即返回其名 — 子智能体没有前端出口，宁可拒绝委托

    覆盖面：AGENT 分类 + needs_confirmation(恒需确认者)；confirm_fn 仅文案供给不阻断；不可见工具跳过；精确 allow_delegate 只放行 subagent 委托工具。
    放行集另由 _delegate_allowed_tool 与 _excluded 同源过滤；写/未知工具默认拒绝。
    """
    for name in list(sub_agent._tools_dict.keys()):
        meta = tool_registry.get_tool(name)
        if meta is None:
            return f"{name}(未注册)"
        # 小欧 2026-11-28：对 LLM 不可见的工具（缺依赖/expose=False）不应触发拒绝
        if not meta.visible_to_llm:
            continue
        # 精确多层委托只放行 subagent 委托工具；AGENT 下的 question/schedule 等仍拒
        if name == "subagent" and allow_delegate:
            continue
        # confirm_fn 仅供确认弹窗文案供给(判定权在执行层三线门, bash 即此形态), 不构成阻断;
        # 真正无人值守不可达者 = AGENT 分类交互工具 + needs_confirmation 恒需确认的工具 — 小欧 2026-12-11
        if meta.category is ToolCategory.AGENT or meta.needs_confirmation:
            return name
    return None


async def _close_quietly(client) -> None:
    if client is None:
        return
    try:
        await client.close()
    except Exception as e:
        logger.warning(f"[subagent_runner] 关闭子 client 失败: {e}")


def _usage_of(sub_agent) -> Dict[str, int]:
    return dict(getattr(sub_agent, "accumulated_usage", {}) or {})


def _parent_http_client(parent_llm):
    """取父 Agent 的底层 httpx 连接池（供 model 分支子 client 复用）。

    小欧 2026-11-28 - 生产父 agent.llm_client 是 BaseAIService（无 .client，池在
    _shared_client，惰性建池走 ensure_client_pool）；设计参考代码按裸 LLMClient
    写的 .client。两处同源，按可用属性取，避免跨层摸私有。
    """
    direct = getattr(parent_llm, "client", None)
    if direct is not None:
        return direct
    ensure = getattr(parent_llm, "ensure_client_pool", None)
    if callable(ensure):
        return ensure()
    return getattr(parent_llm, "_shared_client", None)


def _resolve_subagent_model(model: Optional[Dict[str, Any]], config_model: Optional[Any],
                            parent_model: Any, agent_id: str) -> Any:
    """模型决议单一真源：优先级 工具model > config.model > 父模型；返回 ModelRef。
    传了就用（不做白名单/类型/variant 校验）；参数非法或提供方未配置视为不可用，按未传回落
    下一档，只告警不报错 —— 子智能体不得因指定模型不可用而启动失败 — 小欧 2026-12-02"""
    from app.db.models.chat_models import ModelRef
    from app.services.model.resolver import get_ai_config_resolver
    resolver = get_ai_config_resolver()

    def _usable(candidate: Any, source: str) -> Optional[Any]:
        """只探测提供方是否可解析（不做白名单校验）；不可用返回 None 由调用方回落下一档。"""
        try:
            provider, name = candidate.provider, candidate.model
        except AttributeError as e:
            logger.warning(f"[subagent_runner] 子智能体{agent_id} {source}模型格式非法，按未传回落: {e}")
            return None
        try:
            resolver.get_service_config(provider, name)
            return candidate
        except Exception as e:
            logger.warning(f"[subagent_runner] 子智能体{agent_id} {source}模型 "
                           f"{provider}/{name} 不可用，按未传回落: {e}")
            return None

    chosen: Optional[Any] = None
    if model:
        # 传了就用：只按 provider+model 构造，格式非法视为不可用回落 — 小欧 2026-12-02
        try:
            chosen = ModelRef(provider=model["provider"], model=model["model"])
        except Exception as e:
            logger.warning(f"[subagent_runner] 子智能体{agent_id} 模型参数非法（需 provider+model），按未传回落: {e}")
        if chosen is not None:
            chosen = _usable(chosen, "工具指定")
    if chosen is None and config_model is not None:
        chosen = _usable(config_model, "配置")
    if chosen is None:
        chosen = parent_model

    # api_base：显式值优先，否则按 provider 从 config 查，最后回退父端点
    if not chosen.api_base:
        try:
            chosen = chosen.model_copy(update={"api_base": resolver.get_service_config(
                chosen.provider, chosen.model).get("api_base") or parent_model.api_base})
        except Exception:
            chosen = chosen.model_copy(update={"api_base": parent_model.api_base})
    return chosen


def _resolve_child_env(config: SubagentConfig, model_ref: Any, provider_differs: bool,
                       agent: Any, agent_id: str) -> tuple:
    """子 client 的构造环境：凭据 + 目标模型参数，与端点同口径都按目标 provider+model 从 config 解析。

    凭据：目标 provider 配置 > 父凭据（仅同 provider 才可沿用）— 小欧 2026-11-29 删 config.api_key 死字段。
      跨 provider 绝不回落父凭据：父 key 属另一个 provider，发到目标端点必 401（实测 agnes key
      打 sensenova 端点 403/401）。目标 provider 配置留空 = 不带 Authorization 头，这是本机无鉴权
      端点（Ollama/vLLM）的既有约定，与 resolver.resolve_session_client、ProviderAdapter.auth_headers、
      is_blank_secret 三处口径一致。
    参数：目标 model 的 model_params（窗口 + 摘除声明 + 输出上限）。不解析就会把全局默认键
      （chat_template_kwargs 等）发给不支持的上游——实测 opencli/beam-free 400 unsupported_parameter，
      而其摘除声明就在 config 的 model_params 里（摘除契约见 parse_model_params / FUNCTIONS.md）。
      与 resolver 会话快照同一解析口径（inherit_missing=False：未配回落默认，绝不沿用旧模型）。
    返回 (快照 kwargs 字典, 错误体或 None) — 小欧 2026-11-28
    """
    from app.services.lifecycle.service import _resolve_max_tokens, parse_model_params
    from app.services.model.resolver import get_ai_config_resolver
    from app.utils.secret_utils import is_blank_secret
    try:
        pcfg = get_ai_config_resolver().get_service_config(model_ref.provider, model_ref.model)
    except Exception as e:
        # 配置解析失败不阻断委托：按空配置继续（无鉴权端点既有约定）；模型不可用已在决议阶段回落 — 小欧 2026-12-02
        logger.warning(f"[subagent_runner] 子智能体{agent_id} provider {model_ref.provider} 配置解析失败，按空配置继续: {e}")
        pcfg = {}
    if provider_differs:
        api_key = "" if is_blank_secret(pcfg.get("api_key")) else str(pcfg["api_key"]).strip()
        if not api_key:
            logger.warning(f"[subagent_runner] 子智能体{agent_id} 目标 provider {model_ref.provider} "
                           f"未配置 api_key，按无鉴权端点处理（不带 Authorization 头）")
    else:
        api_key = agent.llm_client.api_key
    extra_body, context_length, user_max_tokens = parse_model_params(pcfg, model_ref.model)
    return {
        "api_key": api_key,
        "extra_body_params": extra_body,
        "context_length": context_length,
        "max_tokens": _resolve_max_tokens(pcfg, model_ref.model, user_max_tokens),
        "max_retries": pcfg.get("max_retries"),
        "timeout": pcfg.get("timeout"),
        "temperature": pcfg.get("temperature"),
        "top_p": pcfg.get("top_p"),
        "frequency_penalty": pcfg.get("frequency_penalty"),
        "presence_penalty": pcfg.get("presence_penalty"),
        "seed": pcfg.get("seed"),
    }, None


def _needs_own_llm_client(*, background: bool, cross_endpoint: bool,
                          model_differs: bool) -> bool:
    """客户端所有权判定单一真源: 生命周期可长于父的后台消费者恒独占, 前台跨端点/换模型亦独占, 否则共享父客户端。

    background(后台桥在)= 执行体可能在父任务收尾后才继续跑, 复用父 LLMClient 会被父的无条件 close 关死
    (实测 2026-12-21 delegate 因 "client has been closed" 失败); 未来任何后台模式(定时委托/后台工作流)
    同法传 background=True 即获得独立生命周期, 不重复踩坑。前台子任务在父回合内运行, 共享父客户端是安全的。
    """
    return background or cross_endpoint or model_differs


def _child_llm_client(parent_llm, model_ref: Any, env: dict, *, share_parent_pool: bool):
    """子智能体的 llm_client 构造：优先父 BaseAIService.snapshot()。

    子智能体的 llm_call 按 StreamChunk 消费（llm_call.py 直读 chunk.stream_error），裸 LLMClient
    产原始 SSE 字符串，驱动 Agent 必崩（'str' object has no attribute 'stream_error'）——实测
    同 provider 换 model 即失败。snapshot 保 StreamChunk 语义、参数继承与 close 三分支（共享池
    close 为 no-op），与会话模型覆盖(resolver.resolve_session_client)同一路径。
    share_parent_pool: True 复用父连接池(生命周期同父); False 独占新池(生命周期自持, 由调用方
    finally close 归还) —— 判据见 _needs_own_llm_client, 后台消费者必须 False。
    父为裸 LLMClient（探针场景）时才退回 create_llm_client — 小欧 2026-11-28
    """
    shared_client = _parent_http_client(parent_llm) if share_parent_pool else None
    snapshot = getattr(parent_llm, "snapshot", None)
    if callable(snapshot):
        return snapshot(model_ref, shared_client=shared_client, inherit_missing=False, **env)
    from app.llm.client_sdk import create_llm_client
    return create_llm_client(llm_model=model_ref, api_key=env["api_key"], shared_client=shared_client)


async def handle_delegate_completion(
    *, delegate_id: str, session_id: Optional[str], parent_task_id: str,
    outcome: str,
) -> None:
    """后台委托完成后的业务编排(与 shell handle_shell_completion 对称) — 小欧 2026-12-06

    会话有活跃任务→投 inbox / 无→唤醒新轮次(通用投递); 投递失败才落库兜底。
    取消传播期由本函数内 except CancelledError 与外层 finally 的捕获覆盖, 不另设开关 — 小欧 2026-12-06
    """
    if not session_id:
        logger.warning(f"[subagent_runner] 异步委托 {delegate_id} 无父会话归属，跳过结果投递")
        return
    from app.services.chat.background_notifier import deliver_background_result
    _delivered = False
    try:
        _delivered = await deliver_background_result(
            session_id, parent_task_id, f"delegate:{delegate_id}", outcome,
            log_tag="subagent")
    except asyncio.CancelledError:
        return  # 取消传播期: 父主动取消不需被告知, Hub 看护已收敛
    except Exception as route_error:
        logger.warning(f"[subagent_runner] 异步委托 {delegate_id} 结果投递异常: {route_error}")
    # 投递失败才落库兜底(保证可追溯); 已落库(如 inbox 满)不再重复 — 小欧 2026-12-06
    if not _delivered and outcome:
        try:
            from app.db import db
            from app.services.chat.storage import insert_user_message

            def _save_result(c):
                return insert_user_message(
                    c, session_id=session_id, content=outcome,
                    msg_kind="system_notice")

            await db.atxn("chat", _save_result, retry_locked=3)
        except Exception as save_error:
            logger.warning(
                f"[subagent_runner] 异步委托 {delegate_id} 结果落库兜底失败: {save_error}")


def _delegate_label(config: "SubagentConfig", description: str, prompt: str) -> Dict[str, Any]:
    """委托 started 的 label 条目表: 类型/描述/说明, 顺序由后端定, 前端零映射."""
    _agent_id = str(getattr(config, "agent_id", "") or "")
    return {
        # 类型值中文化(内置单源 BUILTIN_AGENT_NAMES, 未知/自定义类型回落 agent_id 原样) — 小欧-2026-12-20
        "agent": field("类型", BUILTIN_AGENT_NAMES.get(_agent_id, _agent_id)),
        "description": field("描述", description),
        "prompt": field("说明", prompt),
    }


async def _execute_background_delegate(
    parent_agent, config: "SubagentConfig", prompt: str, description: str,
    context: Optional[Dict[str, Any]], model: Optional[Dict[str, Any]],
    AgentStatus, root_task_id: str, session_id: str,
) -> Dict[str, Any]:
    """后台委托执行分支(与 shell 同构: 主函数按 background 提前 return 到本函数) — 小欧 2026-12-06
    占配额→建 delegate_id→后台协程(跑同一 _execute_delegate 基础执行体)→句柄交 Hub 台账→立即返回 running;
    完成经 inbox 回灌、usage 并父账、Hub 落终态。前台零成本, 后台全部逻辑收在本函数。
    命名: 与前台 _execute_delegate 对称, 后台入口名 _execute_background_delegate; 后台协程在 _background_task — 小欧 2026-12-06
    """
    delegate_id = "d-" + uuid.uuid4().hex[:12]
    # 三级定位符出生即定: 后台入口预生成 sub_task_id 供 started.ref 与快照投影(格式与执行体内生成同式) — 小欧-2026-12-21
    sub_task_id = f"sub-{root_task_id}-{config.agent_id}-{uuid.uuid4().hex[:12]}"
    parent_task_id = root_task_id
    # session_id 由 run_delegate 分流前查得并传入(C: 无会话归属已降级前台), 此处不再重复查 — 小欧 2026-12-06
    if not hub.acquire_slot(KIND_DELEGATE):
        return {"status": "error", "error_type": "background_quota_exceeded",
                "error_message": "后台子智能体数已达上限，请稍后重试（可改为前台执行）"}

    _hub_ok = False
    _result_summary = ""
    _agent_holder: list = []              # 子智能体桥: 采样回调/取消收敛terminal_result经它读agent; 桥生命周期由Hub断sample收口, 执行体finally不清(见_execute_delegate) — 小欧-2026-12-20

    async def _background_task():
        nonlocal _result_summary
        # 2026-12-18 小欧订正 - 结束端: reason 只落 Hub 白名单词表, 细分 error_type 经 finish 的 result 条目送前端(event_extra 已于 2026-12-14 整改删除) — 小欧-2026-12-18
        _error_type = ""
        _outcome_kind = "success"
        _reason = ""
        outcome = ""
        result: Dict[str, Any] = {}       # _execute_delegate 返回值(正文/错误字段/终态 artifacts): 供下方组装 summary/error_type 与二级 result; 运行期计数与工具链走 sample 回调采样, 不经此变量
        try:
            result = await _execute_delegate(parent_agent, config, prompt, context, AgentStatus,
                                             description=description, model=model,
                                             root_task_id=parent_task_id,
                                             holder=_agent_holder,
                                             preset_sub_task_id=sub_task_id,
                                             preset_session_id=session_id)
            # 按 runner 实际状态区分「完成/失败」，此前 failed 也报「完成」误导 LLM — 小欧 2026-11-29
            _state = "完成" if result.get("status") == "success" else "失败"
            if result.get("status") == "success":
                _text = str(result.get("content", "") or "")
            else:
                _text = str(result.get("content", "") or result.get("error_message", "") or result.get("message", "") or "")
            # 结论全文进 inbox(父LLM只见片段会臆测补全); 超长由 _absorb_inbox 的 temp_history_char_limit=50000 保尾兜底 — 小欧 2026-12-06
            _result_summary = _text  # Hub 台账摘要与 inbox 同源全文(不截断; 前端折叠显示)
            outcome = f"委派subagent[{description}] {delegate_id} {_state}: {_text}"
            if result.get("status") == "success":
                _outcome_kind = "success"
            else:
                _outcome_kind = "failed"
                # 2026-12-18 小欧订正 - 细分 error_type 进 result 条目保真送前端(result.error_type), 不让业务错误类型污染 Hub 治理字段 reason — 小欧-2026-12-18
                _error_type = str(result.get("error_type") or result.get("reason") or "error")
                _reason = "timeout" if _error_type == "timeout" else "error"
            # 异步委托完成后同样记父账；记账失败不阻断 inbox 通知
            try:
                from app.services.agent.tool_executor import merge_delegate_usage

                await merge_delegate_usage(parent_agent, result.get("usage") or {})
            except Exception as merge_error:
                logger.warning(f"[subagent_runner] 异步委托 {delegate_id} usage 合并失败: {merge_error}")
        except asyncio.CancelledError:
            _outcome_kind = "cancelled"
            outcome = f"委派subagent {delegate_id} 因任务取消而终止"
            raise
        except Exception as e:
            _outcome_kind = "failed"
            _reason = "error"
            _error_type = type(e).__name__
            outcome = f"委派subagent {delegate_id} 失败（{type(e).__name__}）: {e}"
        finally:
            # 2026-12-05 小欧 - 清账: 句柄强引用归 Hub 台账, 此处不再维护第二份登记
            # 取消由看护收敛(cancelled 唯一入口, 4.4); 其余在此落终态, 业务通知仍由 adapter 自己发
            if _hub_ok and _outcome_kind != "cancelled":
                # 终态事实只进 result 条目: 运行期计数/工具链已在 runtime 采样, 此处不重复;
                #   artifacts 按 schema slot 归二级 result(同一事实只留一处), 由 Hub 分流, 为空则不加键;
                #   delegate 无 ref(不产出文件), error_type 仅失败时有值, 成功不造假。
                _finish_result: Dict[str, Any] = {
                    "summary": field("摘要", _result_summary),
                }
                if _error_type:
                    _finish_result["error_type"] = field("错误类型", _error_type)
                _arts = result.get("artifacts") if isinstance(result, dict) else None
                if _arts:
                    _finish_result["artifacts"] = field("产出物", _arts)
                hub.finish(f"delegate:{delegate_id}",
                           "completed" if _outcome_kind == "success" else "failed",
                           reason=_reason, result=_finish_result)
            if _hub_ok:
                # 结果投递抽独立函数(与 shell handle_shell_completion 对称) — 小欧 2026-12-06
                try:
                    await handle_delegate_completion(
                        delegate_id=delegate_id, session_id=session_id,
                        parent_task_id=parent_task_id, outcome=outcome)
                except asyncio.CancelledError:
                    pass  # 取消传播期: 父主动取消不需被告知, Hub 看护已收敛


    # 先登记台账再建协程: register 失败则不创建后台任务, 杜绝执行体已启动却无处取消 — 小欧 2026-12-06
    _task_box: list = []                         # 单元素容器桥接: register 时尚无 task
    _label = _delegate_label(config, description, prompt)  # 单次构造双处复用(2026-12-20 小欧)
    _rec = TaskRecord(
        task_key=f"delegate:{delegate_id}", kind=KIND_DELEGATE,
        owner_task_id=parent_task_id, session_id=session_id,
        label=_label,
        deadline=time.monotonic() + _effective_timeout(config),
        handle=None)
    _rec.cancel = lambda: _task_box[0].cancel() if _task_box else None   # 看护回调: task 建好后可用
    # 三级定位符登记时即落台账: started 帧与快照 items[].tertiary.ref 同源下发(机读身份非遥测条目) — 小欧-2026-12-21
    _rec.tertiary_ref = {"provider": TERTIARY_REF_PROVIDERS.get(KIND_DELEGATE, "execution_steps"), "id": sub_task_id}
    _rec.event_fields = {
        # 开始事件内容放 label 条目表与 tertiary.ref 进 payload; 状态事件无内容=null; 终态字段一律进 result 条目
        EVENT_TASK_STARTED: {"label": _label,
                             "tertiary": {"ref": dict(_rec.tertiary_ref)}},
    }
    from app.services.task.subagent_step_reader import artifacts_paths, sample_delegate_runtime
    _sample_cursor: Dict[str, Any] = {}
    _sample_lock = threading.Lock()

    def _sample() -> Optional[Dict[str, Any]]:
        agent = _agent_holder[0] if _agent_holder else None
        if agent is None:
            return None
        with _sample_lock:
            return sample_delegate_runtime(agent, _sample_cursor)

    _rec.sample = _sample

    def _terminal_result() -> Dict[str, Any]:
        # 取消收敛不经 finish: 从桥中以当前子智能体遥测补 artifacts(二级 result), 空则不造假
        agent = _agent_holder[0] if _agent_holder else None
        arts = artifacts_paths(agent) if agent is not None else []
        return {"artifacts": field("产出物", arts)} if arts else {}

    _rec.terminal_result = _terminal_result
    if not hub.register(_rec):
        hub.release_slot(KIND_DELEGATE)
        return {"status": "error", "error_type": "background_quota_exceeded",
                "error_message": "后台子智能体数已达上限，请稍后重试（可改为前台执行）"}
    _task = asyncio.create_task(_background_task(), name=f"delegate-bg:{delegate_id}")
    _task_box.append(_task)
    _rec.handle = _task
    _hub_ok = True
    if is_cancel_requested(parent_task_id):      # 取消先于登记: 登记后立即补取消, 保证看护存在
        hub.cancel(task_key=f"delegate:{delegate_id}")
    # message 只写行为约束, 不重复 delegate_id(已单独字段给) — 小欧 2026-12-06
    return {
        "status": "running", "delegate_id": delegate_id,
        "message": (
            "后台任务已启动，完成后自动通知。"
            "不要轮询或重复执行；继续不重叠工作，或告知用户后结束本轮。"
        ),
    }


async def run_delegate(
    parent_agent,        # 父 Agent 实例（提供 llm_client / task_id）
    agent: str,          # 目标子智能体类型（取自注册表）
    prompt: str,
    description: str = "",  # 本次委托简述，用于日志与 inbox 通知文案（父Agent快速识别）
    context: Optional[Dict[str, Any]] = None,
    background: bool = False,  # False 同步等待结果；True 后台运行 + inbox 回灌
    model: Optional[Dict[str, Any]] = None,  # 本次委托模型覆盖 {provider, model}（端点/凭据按 provider 从 config 查；None=用配置或父模型）
) -> Dict[str, Any]:
    """执行一次子智能体委托；background=True 立即返回 delegate_id，完成后经 inbox 通知父任务"""
    from app.services.agent.status_table import AgentStatus

    registry = get_subagent_registry()
    config = registry.get(agent)
    if config is None:
        available = registry.list_available()
        return {
            "status": "error", "error_type": "unknown_agent",
            "error_message": f"未知 agent '{agent}'，可用: {available}",
        }

    # 委托前权限断言: 独立 deny_agents 清单(SubagentTools.md defaults), 与工具权限 ruleset 解耦 — 小欧 2026-12-02
    if agent in load_deny_agents():
        return {"status": "error", "error_type": "agent_denied",
                "error_message": f"agent={agent} 已被配置为禁止委托"}

    # 深度硬顶：基础深度可配置(tuning.agent.subagent_max_delegate_depth)，默认 1 层；
    # 精确 allow_delegate 的 Agent 放宽到 2 层，仍不超过 2 层 — 小欧 2026-12-02
    depth = _current_delegate_depth.get()
    source_allows_delegate = bool(getattr(parent_agent, "allow_delegate", False))
    from app.config import get_config
    _cfg_depth = get_config().get("tuning.agent.subagent_max_delegate_depth", MAX_DELEGATE_DEPTH)  # 2026-12-12 小欧 - 旧键 agent.subagent_max_delegate_depth 废弃 — 小欧-2026-12-12
    _base_depth = _cfg_depth if isinstance(_cfg_depth, int) and not isinstance(_cfg_depth, bool) else MAX_DELEGATE_DEPTH
    max_depth = 2 if (config.allow_delegate or source_allows_delegate) else _base_depth
    if depth >= max_depth:
        return {"status": "error", "error_type": "delegate_depth_exceeded",
                "error_message": f"委托深度超限(当前 {depth}，上限 {max_depth})，子智能体不可再委托"}

    # 根任务ID：首层委托记录主任务行ID，嵌套层沿克隆上下文继承；
    # 取消轮询/入口取消判定必须查根任务（running_tasks 只登记主任务行，"sub-" 子任务ID查不到）
    _root_token = (
        set_delegate_root_task(parent_agent.task_id)
        if depth == 0 and get_delegate_root_task() is None
        else None
    )
    try:
        root_task_id = get_delegate_root_task() or parent_agent.task_id
        # 父任务已取消 → 不启动子智能体（运行中的子智能体由 _run_child_guarded 轮询联动）
        if is_cancel_requested(root_task_id):
            return {"status": "error", "error_type": "parent_cancelled",
                    "error_message": "父任务已取消，跳过委托"}

        # 后台分支: 与 shell 同构 —— if background 整段提前 return 到独立函数, 主函数主体只走前台 — 小欧 2026-12-06
        # C: 无会话归属时后台结果无处通知(工具层已承诺"完成后通知"), 降级前台当场给结果, 不启动无法兑现的后台 — 小欧 2026-12-06
        # 会话归属从 DB 反查(与 shell background_notifier 同款): DB 是权威, 内存台账清理后仍能查到 — 小欧 2026-12-06
        if background:
            try:
                from app.db import db
                from app.services.chat.storage import get_task_session_id
                _session_id = await db.atxn("chat", lambda c: get_task_session_id(c, root_task_id))
            except Exception as _sid_error:
                logger.warning(f"[subagent_runner] 任务 {root_task_id} 会话反查异常, 降级前台: {_sid_error}")
                _session_id = None
            if _session_id:
                return await _execute_background_delegate(parent_agent, config, prompt, description, context,
                                                          model, AgentStatus, root_task_id, _session_id)
            logger.warning(f"[subagent_runner] 任务 {root_task_id} 无会话归属, 后台降级前台执行以保证结果可达")
        return await _execute_delegate(parent_agent, config, prompt, context, AgentStatus,
                                       description=description, model=model, root_task_id=root_task_id,
                                       preset_session_id=_session_id if background else None)
    finally:
        if _root_token is not None:
            reset_delegate_root_task(_root_token)


async def _execute_delegate(agent, config: SubagentConfig, task: str,
                            context: Optional[Dict[str, Any]], AgentStatus,
                            *, description: str = "", model: Optional[Dict[str, Any]] = None,
                            root_task_id: str,
                            holder: Optional[list] = None,
                            preset_sub_task_id: Optional[str] = None,
                            preset_session_id: Optional[str] = None) -> Dict[str, Any]:
    """同步执行体（原 run_delegate 主体），同步/异步两条入口共用，零逻辑分叉"""
    agent_id = config.agent_id       # 日志与 sub_task_id 的单一取名源，与注册表键同源
    # 二级聚合函数提前导入: 失败/超时返回体也要带 artifacts(执行体仍在), 无需延后 — 小欧 2026-12-07
    from app.services.task.subagent_step_reader import artifacts_paths, build_tool_chain

    # 分类层：配置的 categories 再扣一遍拒绝分类（配置可能来自 manifest，不可信）。
    # 显式传集合：空集就是零工具；不可写 `or None` —— 那会回落到
    # UniversalAgent._INITIAL_CATEGORIES（含 AGENT），把刚剔除的分类工具又装回来。
    sub_categories = config.effective_categories()
    _allow_nested = bool(config.allow_delegate)

    # 放行判定求差：边界来自 promptassets/SubagentTools.md（每次委托重读，改文件免重启）— 小欧 2026-11-29
    # 分类禁令绝对，allow_tools 显式授权可覆盖具名禁令，其余 read 元数据放行，未放行一律 fail-closed — 小欧 2026-12-12
    _deny_cats, _deny_tools, _allow_map = load_baseline()
    _allow_tools = _allow_map.get(agent_id, set())   # 按子智能体类型取各自的放行清单 — 小欧 2026-11-29
    _registered: set = set(tool_registry.get_all_implementations())
    _allowed_registered_tools = {
        _name
        for _name in _registered
        if _delegate_allowed_tool(_name, tool_registry.get_tool(_name), _deny_cats, _deny_tools, _allow_tools)
    }
    _excluded = (_deny_tools - _allow_tools) | (_registered - _allowed_registered_tools)  # 2026-12-12 小欧 - allow 显式授权可覆盖 deny_tools, 与判定函数及 brief 的 _eff_deny 同口径

    # 声明式 ruleset（构造期层）：deny 的工具名并入排除清单，allow 的工具名并入白名单 — 小欧 2026-11-29
    #   本层只处理 resource 为纯工具名的规则；带通配(如 *.env)的路径规则由 tool_executor 在调用期层判定（已实现，见下注）
    _names = set(config.tool_names)
    for _rule in config.permissions:
        _res = str(_rule.get("resource", ""))
        _effect = str(_rule.get("effect", ""))
        # resource 精确匹配已注册工具名才生效；带通配的路径规则不在此层，由 tool_executor 调用期判定（已实现）
        if _res in _registered:
            if _effect == "deny":
                _excluded = _excluded | {_res}
            elif _effect == "allow":
                _names.add(_res)

    # 精确多层委托：只放行 subagent 委托工具；question/schedule 等 AGENT 工具仍被拒绝清单挡住
    if _allow_nested:
        sub_categories = set(sub_categories) | {ToolCategory.AGENT}
        _excluded = _excluded - {"subagent"}

    # 创建子智能体（独立 task_id；默认继承父 llm_client，零新建池）
    sub_task_id = preset_sub_task_id or f"sub-{agent.task_id}-{agent_id}-{uuid.uuid4().hex[:12]}"   # 后台预生成供started.ref出生即定; 前台内部生成不变 — 小欧-2026-12-21
    _sub_client = None
    # 模型决议单一函数：优先级 工具 model > config.model > 父模型；ModelRef 是唯一载体（provider+model，端点按 provider 查或回退父端点）— 小欧 2026-11-28
    _model_ref = _resolve_subagent_model(model, config.model, agent.llm_client.llm_model, agent_id)
    # 注意：同一 provider 从 config 查出的 api_base 与父相同，不能据此误判为自定义端点
    _parent_model = agent.llm_client.llm_model
    _provider_differs = _model_ref.provider != _parent_model.provider
    _endpoint_differs = bool(_model_ref.api_base and _model_ref.api_base != _parent_model.api_base)
    # 跨 provider / 跨端点：httpx 池与 base_url、凭据绑定，复用父池会错配到父端点 — 小欧 2026-11-29 删自带凭据判据
    _cross_endpoint = bool(_provider_differs or _endpoint_differs)
    # 后台桥在 = 生命周期可长于父(判定单源见 _needs_own_llm_client); 仅"同回合内 + 同 provider + 同端点 + 同模型"可共享父客户端
    _background_owned = holder is not None
    _own_client = _needs_own_llm_client(
        background=_background_owned, cross_endpoint=_cross_endpoint,
        model_differs=_model_ref.model != _parent_model.model)
    if _own_client:
        # OCP 扩展位：新建 client（端点、凭据、模型参数都按目标 provider+model 解析）
        # _resolve_child_env 永远返回 (env, None): 配置解析失败已改为按空配置告警继续, 无错误路径 — 小欧 2026-12-06
        _env, _ = _resolve_child_env(config, _model_ref, _provider_differs, agent, agent_id)
        _sub_client = _child_llm_client(
            agent.llm_client, _model_ref, _env,
            share_parent_pool=not _background_owned and not _cross_endpoint)
        _llm_client = _sub_client
        if _background_owned:
            logger.info(f"[subagent_runner] 后台子智能体{agent_id}独占LLM客户端(生命周期与父解耦)")
    else:
        _llm_client = agent.llm_client

    # 两路消息统一由 subagent_config.build_subagent_messages 组装(system=brief+prompt参数+输出要求, user=description+context) — 小欧 2026-11-29
    _system_prompt, sub_task = build_subagent_messages(config, task, description, context)
    # 不可用工具明示: 与拒绝名单同一真源(_deny_tools 含别名展开), 类型显式授权的具名工具从清单扣除(与 _delegate_allowed_tool 同口径) — 小欧 2026-12-11
    from app.tools.tools_alias_mapper import TOOL_NAME_ALIASES as _TNA
    _eff_deny = {d for d in _deny_tools if d not in _allow_tools}
    _deny_all = sorted(set(_eff_deny) | {a for a, c in _TNA.items() if c in _eff_deny})
    if _deny_all:
        _system_prompt += ("\n\n## 不可用工具\n下列工具(含别名) 在本子智能体中被禁用, 不要调用: "
                           + ", ".join(_deny_all) + "。")
        if "bash" in _deny_all:
            _system_prompt += "需要查看文件与代码时直接读取文件内容, 不要执行 git/shell 命令。"
    try:
        sub_agent = SubagentAgent(
            llm_client=_llm_client,
            task_id=sub_task_id,
            initial_categories=sub_categories,
            excluded_tools=_excluded,   # 拒绝∪(已注册全集 - 放行集)，未放行工具默认拒绝
            tool_names=_names,  # 名粒度放行：config.tool_names + ruleset allow，构造前生效；不能扩大放行面
            own_task_record=config.own_task_record,   # 与设计一致：子过程默认不落 tasks 台账；仅显式配置才建行
            allow_delegate=_allow_nested,   # 嵌套委托许可走构造期显式形参，运行器按 agent.allow_delegate 读取
            system_prompt_prefix=_system_prompt,  # 子智能体brief + prompt 参数，整条作 system 消息
        )
        # 声明式权限 ruleset 挂到 agent，tool_executor 执行工具前读它判定（含通配路径规则）— 小欧 2026-11-29
        sub_agent._permissions = config.permissions
        if holder is not None:
            holder.clear()
            holder.append(sub_agent)
    except Exception as e:
        # 构造失败（task_id 非法/依赖缺失等）必须在这里收口：下面的 try/finally 还没开始，
        # 独立 client 否则永远不关（共享 client 时 close 是 no-op，但独立池会漏）。
        await _close_quietly(_sub_client)
        logger.warning(f"[subagent_runner] 子智能体{agent_id} 构造失败: {e}")
        return {"status": "error", "error_type": "construct_failed",
                "error_message": f"子智能体构造失败: {e}"}

    # 配置层已扣分类，这里按工具元数据兜底：剩余工具若有需确认/交互者，直接拒绝委托
    _blocked = _delegate_blocking_tool(sub_agent, allow_delegate=_allow_nested)
    if _blocked:
        await _close_quietly(_sub_client)
        return {"status": "error", "error_type": "blocked_tools",
                "error_message": f"agent={agent_id} 的工具集含需人工确认/交互工具 {_blocked}，"
                           f"子智能体无交互出口，已拒绝委托"}

    # 同步执行体：同步入口直接等结果；异步入口在后台任务里跑同一段，零逻辑分叉。
    # 私有事件总线 + 克隆上下文：子智能体的终态清理（clear_temp_auth 等）与工具回调
    # set/reset 全落在副本，父作用域零污染。
    try:
        async with _delegate_scope(sub_task_id, preset_session_id or "") as scope_ctx:
            await _run_child_guarded(
                sub_agent, sub_task, scope_ctx,
                parent_task_id=root_task_id, timeout_s=_effective_timeout(config),
                cancel_llm=(_sub_client is not None),  # 仅独立 client 可安全 cancel，复用父 client 绝不碰 — 小欧 2026-12-02
            )
    except asyncio.TimeoutError as e:
        logger.warning(f"[subagent_runner] 子智能体{agent_id} 超时: {e}")
        return {"status": "error", "error_type": "timeout", "error_message": str(e),
                "usage": _usage_of(sub_agent),
                "llm_call_count": sub_agent.llm_call_count, "reason": "timeout",
                "sub_task_id": sub_task_id, "artifacts": artifacts_paths(sub_agent)}
    except asyncio.CancelledError:
        raise                                   # 父任务取消：继续向上取消，终态由父侧收口
    except Exception as e:
        logger.warning(f"[subagent_runner] 子智能体{agent_id} 异常: {e}")
        return {"status": "error", "error_type": "execution_error",
                "error_message": f"子智能体执行异常: {e}",
                "usage": _usage_of(sub_agent), "llm_call_count": sub_agent.llm_call_count,
                "reason": "error",
                "sub_task_id": sub_task_id, "artifacts": artifacts_paths(sub_agent)}
    finally:
        # 桥(holder)不在此清: background的采样回调与取消收敛(看护在任务done后才读terminal_result)
        #   需在执行体unwind后仍能读到agent; 桥的生命周期由Hub在finish/_converge断sample时收口,
        #   此处先清会使取消终态的产出物恒空 — 小欧-2026-12-20
        await _close_quietly(_sub_client)       # 独立 client 归还（异常/取消路径同样清理）

    success = getattr(sub_agent, "status", None) == AgentStatus.COMPLETED
    content, error_type, error_message = _extract_terminal(sub_agent)
    usage = dict(sub_agent.accumulated_usage)  # 由 tool_executor 合并进父 Agent
    # 二级三样: 轮数已有; 链从持久化步骤按序抽, 产出物从遥测取。
    _tool_chain: List[str] = []
    try:
        from app.db import db

        def _read_chain(conn):
            return build_tool_chain(conn, sub_task_id)

        _tool_chain = await db.atxn("chat", _read_chain)
    except Exception as exc:
        logger.warning(f"[subagent_runner] 工具链聚合失败 {sub_task_id}: {exc!r}")
    _artifacts = artifacts_paths(sub_agent)

    logger.info(
        f"[subagent_runner] sub_task_id={sub_task_id} 子智能体{agent_id} 完成: "
        f"status={'success' if success else 'failed'}, steps={sub_agent.llm_call_count}, "
        f"usage={usage}"
    )

    return {
        "status": "success" if success else "failed",
        "content": content,
        "error_type": error_type,
        "error_message": error_message,
        "usage": usage,
        "llm_call_count": sub_agent.llm_call_count,
        "sub_task_id": sub_task_id,
        "tool_chain": _tool_chain,
        "artifacts": _artifacts,
    }


def _extract_terminal(sub_agent) -> Tuple[str, str, str]:
    """从终态提取 (回传正文, error_type, error_message) — 小欧 2026-12-05
    失败终态 response 是固定文案("任务执行失败"), 真实原因在 error_message;
    正文带 error_type 前缀, 父 Agent 据此区分限流/参数等失败类型, 不再盲目重试。
    """
    steps = getattr(sub_agent, "steps", []) or []
    for step in reversed(steps):
        if getattr(step, "TYPE", "") == "final":
            _type = str(getattr(step, "error_type", "") or "")
            _msg = str(getattr(step, "error_message", "") or "")
            if getattr(step, "outcome", "") == "failed":
                _text = _msg or str(getattr(step, "response", "") or "")
                return (f"[{_type}] {_text}" if _type else _text), _type, _msg
            return (str(getattr(step, "response", "") or "") or _msg
                    or str(getattr(step, "reasoning", "") or "") or ""), "", ""
    return (steps[-1].get_content() if steps else ""), "", ""
