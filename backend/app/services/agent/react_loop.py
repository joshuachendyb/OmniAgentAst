
# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-09-05 小健 拆分(react_cycle.py拆四): 提取 run_react_cycle + _finalize_cycle,
#   逐字复制只改import — 薄调度主循环(循环调度+状态推进), 调用方经 react_loop 引用(老名react_cycle消亡不留垫片)
# 2026-09-06 小欧 事件发布改造: run_react_cycle 由 async generator 改普通
#   async(事件全走 publish 直写 event_log, 零 yield 残留); 10 处发射点位收口 publish;
#   主循环消费改 await _process_single_step 拿 list 逐条 publish;
#   done.set() 两处补置: max_steps<=0 分支(try 前 return 不进 finally, 原 done 仅 finally 置位→消费订阅永不退出挂死)
#   与 finally 各一次, 消费订阅 done.is_set() 退出 — 小欧-2026-09-06
# 2026-09-07 小欧 thought-start 首发射点(时序根治):
#   [问题] 旧 5 处 thought-start 发射点(handle_action×1 + handle_answer×4)均在 LLM 响应之后发(错),
#          前端 waiting 图标时序错乱(obs 到即收/收尾轮误亮); 本文件原无 thought-start 发射;
#   [改法] 新增进 loop 前(while 前)第 1 发射点, step=agent.llm_call_count or 1(首个 thought 步号, 避开 start 0);
#          与 handle_action 每工具轮 observation 后各 1 个合计=loop 内调工具次数+1(发射公式);
#          max_steps<=0 提前分支(main中该分支在本点之前 return)不发 — 无终态无害信号; 纯实时不落库 — 小欧-2026-09-07
# 2026-09-07 小欧 start/startinfo 双信号拆分(北京老陈批准):
#   start/startinfo 双信号拆分——startinfo 合并入 start(后端侧):
#   ② start 发布前装配 ai_message_id: emit 出 start dict 后, 顶层写 agent._ai_message_id
#       (agent_runner run_agent_in_background 入口透传的 eager 值)再 publish;
#       publish 做 dict 浅拷贝(task_state.py:49), 事后回填追不上实时流, 故 publish 前装配;
#       None 守卫(getattr)——eager 分配失败时按缺失处理, 与现状 startinfo 缺失行为一致 — 小欧-2026-09-07
# 2026-09-08 小欧 取消终态来源设计(北京老陈 2026-09-08):
#   D(循环顶取消)来源读 agent._cancel_source(A/B经cancel_task写回, D被动继承), 文案按来源出, FinalStep带source;
#   E(max_steps<=0)→source=config_limit文案"已达最大执行步数限制，任务结束"; F(循环结束无终态兜底)→source=status_inconsistency
#   文案"执行状态异常，任务已结束" — 取消终态区分来源落库/下发(A-G全覆盖)
# 2026-09-08 小欧 方案五修订2(三堂会审3轮, 北京老陈核准): E/F 路径终态文案由硬编码字面量改为
#   cancel_terminal_text("config_limit"/"status_inconsistency") — DRY 单一文案源(与 task_runtime CANCEL_SOURCE_TERMINAL_TEXT 同值),
#   E/F 日志补 source 便于问题跟踪; cancel_terminal_text 顶层 import(D 路径局部 import 同函数去重, 已验证无循环依赖)
#   — 小欧-2026-09-08
# 2026-09-08 小欧 循环依赖回归修复(9-08 TDD实施期发现): react_loop 顶层 import task_runtime 使
#   task包冷启动(如pytest直接import task模块)踩 load-time 循环: task/__init__→registry→agent.steps→
#   base_agent→react_loop→task_runtime(partial)→registry(partial)ImportError。恢复 cancel_terminal_text
#   走 D 路径局部 import(下方同函数已局部 import task_runtime, 运行期无循环), 顶层依赖消除 — 小欧-2026-09-08
# 2026-09-08 小欧 北京老陈指令(console可见性): D路径循环顶检出取消 logger.info→log_and_print 双写,
#   后端命令行可见"检测到任务取消"(task_id/source) — 小欧-2026-09-08
# 2026-09-11 小欧 - final_stats 移出循环链: emit_final_with_stats 改返回一元组(final,), 5 处调用点删除
#   `await _publish(_fs[1].to_dict())`(由 runner 延后单发, 杜绝残缺组装即发) — 小欧-2026-09-11
# 2026-09-12 小欧 - 终态长短信号分离: run_react_cycle 体首(initialize_run_state 后)插入
#   终态判定上下文 _final_short_ctx + 长条缓存载体 _pending_final_db 初始化(每任务一次, 发射侧 react_step
#   _emit_publish 运行时读写); 上层顶层终态(cancelled/failed/start 等)零改动(非 completed 恒完整) — 小欧-2026-09-12
# 2026-09-12 小欧 - 竞态根因修复: 删除内部两处过早 `_buf.done.set()`——
#   max_steps<=0 分支 与 finally("否则消费订阅永不退出挂死"):
#   run_react_cycle 结束即置 done → stream_reader 排空后立即 return 关闭 SSE 流, 而 final_stats
#   已移出循环链由 runner 延后单发(_publish_final_stats, 在 done 之后才 publish)→ SSE 漏发 final_stats
#   (E2E 断言 assert fs_events 失败; DB 先落库不受影响)。修复后 done 权威置位收敛唯一:
#   agent_runner run_agent_in_background finally(所有事件含 final_stats 发布完成后), 本文件不再置位,
#   react_loop 各路径 return 后 runner finally 必执行(与守卫补发/取消/异常路径同受保护) — 小欧-2026-09-12
# 2026-09-12 小欧 - 追踪关键日志(北京老陈指令): max_steps<=0 早退分支补 logger.info 发布留痕,
#   供后续核对"早退终态是否已 publish、done 是否交 runner 置位"(竞态监控点延伸) — 小欧-2026-09-12
# 2026-10-02 小欧 - 轮次边界 flush(北京老陈定案): _buf.flush_sink 取为 _flush, 每轮迭代顶(取消/暂停
#   检测之后、本轮 LLM 请求之前) await 一次, 等上一轮全部事件落库。被打断最多丢本轮, 无工具副作用。
# 2026-10-07 北京老陈 判定+摘要下沉: _maybe_compact_injected_history/_compact_injected_history 的调用
#   从本文件移入 start_step.assemble_start_step(契约之前); _assemble_start_step 调用加 await(该函数改 async)。
# 2026-10-07 北京老陈 装配段前移: init_history + inject_history 从 emit start 之后移到之前,
#   使 history_context 首帧能读到压缩后的真实水位(压缩与未压缩两种路径都发)。
# 2026-10-07 北京老陈 history_context 首帧提前: 新增 emit history_context(step=0) 于 emit start 之前;
#   原第1轮 LLM 响应后那次由 react_step 移除(裁剪轮/每5轮的水位更新不变)。
# 2026-10-14 小欧 - linked 增量摘要: 有摘要时补注入 delta 原文 + 摘要落库到覆盖上界任务行(下次锚点), 写回失败仅告警 — 小欧-2026-10-14
# 2026-10-14 小欧 - clear_temp_auth 改从 app.safety.temp_auth 导入
# 2026-10-25 小欧 - 增量注入顺序修复(北京老陈令): 原两次 inject_history 把 delta 插到 summary 前面, 顺序错(应为 summary 在前 delta 在后); 合并为一次调用 — 小欧-2026-10-25
# 2026-10-26 小沈 - 首帧 content 的 userinput 预览: 发 history_context 首帧前设 agent._user_input_preview=(task or "")[:10], 供 telemetry 读构造 content(截断10字符) — 小沈-2026-10-26
# 2026-10-29 小欧 - 新摘要注入件升级(北京老陈令, 唯一触发条件=本轮新摘要成功, 信号 _pending_chain_summary_cover is True):
#   注入件由"纯摘要"升级为「最后任务usermessage + 摘要 + 产生摘要素材conv数组倒数5轮」;
#   复用锚点摘要(信号为 None)维持现状(summary+delta), 无摘要维持全量注入 — 小欧-2026-10-29
# 2026-10-30 小欧 - 三堂会审收尾(北京老陈令): 摘要落库三态判定默认值 False→None, 与注入日志分支的
#   `is True` 同口径——未设置态不等于"明确否", 两处对同一信号用两种默认值属自相矛盾 — 小欧-2026-10-30
# 2026-10-30 小欧 - start阶段摘要压缩取消严重事故修复(北京老陈实测): 摘要LLM调用前/响应后检出取消仅跳过摘要
#   继续装配不发终态帧, 任务卡"压缩进行中"无取消反馈。修复: _assemble_start_step 返回后立即检取消, 命中即
#   产final+cancelled终态帧终止(不发start帧不进while); 循环顶取消终止收敛 _terminate_cancelled 统一收口(DRY)。
#   compliance: KISS-DIRECT/DRY/SRP/禁止backward — 小欧-2026-10-30
# 2026-10-31 小欧 - init_history 补传 ws_text(编排层渲染的目录块), 本层不再取快照 — 小欧-2026-10-31
# 2026-11-03 小欧 - _terminate_cancelled 取消终态 log_and_print 显式传 level="WARNING"(取消必须可见) — 小欧-2026-11-03
#   同轮 [start_summary] 3 处注入/落库日志一并传 level="WARNING"(控制台默认档即可见摘要动作) — 小欧-2026-11-03
# 2026-11-07 小欧 - 单步异常重试改用 notice 通道(有 done 终态清除): 原 MetaStep(retrying) 无 done,
#   重试成功后位置2 拼留; 改 emit_notice(retrying,start) + 下轮首 chunk emit_notice(retrying,done) 清除 — 小欧-2026-11-07
# 2026-11-08 小欧 - 接视觉通道: 按 supports_image_input 分流, 视觉模型把图片 ref 摘出正文走 wire image_url parts,
#   非视觉模型原样全走文本档案卡 — 小欧-2026-11-08
# 2026-11-11 小欧 计划器接线: refs→to_input_items→plan_refs→init_history(plans=), 删除图片能力 if 分流 — 小欧-2026-11-11
# 2026-11-24 商量 - 收尾任务追踪去二值化: _finalize_cycle 改调 complete_task() 无参(原传 success=(status==COMPLETED)),
#   取消由 step_emitter 经 status_table.tracker_terminal_status 落 cancelled, 修 task_tracker 把取消记 failed — 商量-2026-11-24
# 2026-12-09 小欧 - 重试双限计数拆分: _retry_count 改统计总计(落库保真不清零) + 新增 _consecutive_retry_errors 连续门禁(上限3, 进展轮归零), 累计上限10 — 小欧-2026-12-09
# 2026-12-10 小欧 - 三堂P2整改: 连续门禁归零改为任何成功步即清零(原仅工具轮清零, 纯推理/正常答复成功步不打断连续链条); 异常路径补工具已执行时的先归零后计错 — 小欧-2026-12-10
# 2026-12-15 小欧 - final 压缩登记移出本模块收尾: _finalize_cycle 时终态尚未落库, 异步拼装查 DB 会缺末步与最终答复; 改由 agent_runner 终态落库成功后登记(终态已落定口径) — 小欧-2026-12-15
# 2026-12-21 小欧 - 存量 lint 清理: import 排序(I001), 无逻辑变更

"""react_loop — ReAct 循环核心(薄调度)

职责: 循环调度 + 状态推进，业务逻辑在 handlers/(action_handler/answer_handler)

拆分自 react_cycle.py(老名消亡) — 小健 2026-09-05
"""

import time  # 2026-09-08 小欧: 双写console带时间戳 — 小欧-2026-09-08
from typing import Any, Dict, Optional

# 2026-11-11 小欧: 引用计划统一分流(refs→InputItem→plan_refs), 能力判定不再在本层做 if
from app.attachments.contract import plan_refs
from app.config import get_config
from app.db import db
from app.logger import (  # 2026-09-08 小欧: log_and_print 双写(console可见取消检出) — 小欧-2026-09-08
    log_and_print,
    logger,
)
from app.services.agent.capability import profile
from app.services.agent.initialize_run_state import initialize_run_state
from app.services.agent.react_inference import _is_recoverable_error, handle_react_error
from app.services.agent.react_step import _process_single_step
from app.services.agent.start_step import (
    _build_injected_msgs,  # 2026-10-29 北京老陈令: 装配段注入件决策唯一真源(start_step 共用, DRY) — 小欧-2026-10-29
)
from app.services.agent.start_step import (
    assemble_start_step as _assemble_start_step,
)
from app.services.agent.status_table import AgentStatus, set_cancelled, set_failed, set_status
from app.services.agent.steps import (  # ThoughtStartStep 首发射点已于 2026-10-07 前移 agent_runner
    FinalStep,
    MetaStep,
)
from app.services.chat import storage
from app.services.task.task_state import (  # 商量 2026-11-24: 同步取消标记(收尾补终态用)
    get_stream_buffer,
    is_cancel_requested,
)


def to_input_items(refs: list | None) -> list:
    """编排层 refs DTO → InputItem(浅拷贝补默认来源, 不引入第二份持久化)。"""
    return [{**r, "kind": r.get("kind") or "file"} for r in (refs or [])]


# 2026-09-08 小欧 循环依赖回归修复: cancel_terminal_text 移除顶层 import(改D路径局部import),
#   否则 task包冷启动(import task_runtime/task_registry)踩 load-time 循环 — 小欧-2026-09-08
# 2026-10-25 小欧 - taskinfo 文案压缩(≤15汉字): retrying content 去冗余词(请求LLM重试) — 小欧-2026-10-25

def _finalize_cycle(agent):
    """循环后收尾: 状态回调+任务追踪 — 小健 2026-06-17 从finally提取
    商量 2026-11-24: ①任务追踪不再传 success 布尔(取消曾被压成 failed), 由 emitter 按 agent 终态翻译落库;
    ②收尾前按取消标记补终态——取消打断在 await 点, 本 finally 先于 agent_runner 的 CancelledError 分支执行,
    此刻 agent.status 仍为 EXECUTING/THINKING, 直接映射会把取消记成失败; set_cancelled 幂等
    (终态不可变, 已完成/已失败不受影响), 故命中标记即补。"""
    if getattr(agent, "task_id", None) and is_cancel_requested(agent.task_id):
        set_cancelled(agent)
    agent.message_builder.pop_temp_messages()  # 小欧 2026-07-19 安全网: 清除残留标记推理再持久化
    agent._on_after_loop()
    agent._step_emitter.complete_task()


async def _terminate_cancelled(agent, task_id, _publish) -> bool:
    """取消终止统一收口(DRY) — 小欧 2026-10-30: 检测到取消→产 final+cancelled 终态帧→置 CANCELLED, 返回 True=已终止。
    start 装配后与循环顶两处共用(KISS-DIRECT: 单一取消终止逻辑, 消除重复)。取消来源读 agent._cancel_source
    (A/B 经 cancel_task 写回, 循环顶 D 被动继承), 文案按来源出, FinalStep 带 source 落库。"""
    from app.services.task.task_runtime import (  # 局部 import(防 task包冷启动 load-time 循环) — 小欧-2026-10-30
        cancel_terminal_text,
        check_cancelled,
    )
    if not await check_cancelled(task_id):
        return False
    cancel_source = getattr(agent, "_cancel_source", None) or "user_requested"
    log_and_print(f"{time.strftime('%H:%M:%S')} [run_react_cycle] 检测到任务取消(task_id={task_id}, source={cancel_source}), 终止为 cancelled", level="WARNING")  # 双写(console可见) — 小欧-2026-10-30
    _fs = agent._step_emitter.emit_final_with_stats(FinalStep(
        # 首轮前取消(llm_call_count 尚未+1=0)时, step=0 与 start(step=0)双 step0(与"start占0,业务从1起"矛盾); or 1 接续唯一步号 — 小健 2026-08-17
        step=agent.llm_call_count or 1,
        response=cancel_terminal_text(cancel_source), outcome="cancelled",
        cancel_source=cancel_source,
    ))
    await _publish(_fs[0].to_dict())
    set_cancelled(agent)
    return True


async def run_react_cycle(
    agent,
    task: str,
    context: Optional[Dict[str, Any]] = None,
    max_steps: Optional[int] = None,
    task_id: Optional[str] = None,
    start_time: Optional[float] = None,   # 同源起点（stream_orchestrator → agent_runner → 此处）— 小欧 2026-08-20
):
    """ReAct循环:调用LLM→解析→分派handler→产出Step — chendyg 2026-07-01 状态集中管理重构v2
    事件发布改造: 普通 async(零 yield), 事件 publish 直写 event_log 由 agent_runner 订阅消费 — 小欧 2026-09-06"""
    if max_steps is None:
        max_steps = get_config().get_max_steps()

    # StreamBuffer 绑定 + publish 本地别名(loop级事件收发; react_step 内部同对象绑定) — 小欧-2026-09-06
    _buf = get_stream_buffer(task_id or getattr(agent, "task_id", ""))
    if _buf is None:
        raise RuntimeError(f"[react_loop] StreamBuffer缺失(task={task_id or getattr(agent, 'task_id', '')})")
    _publish = _buf.publish
    # 2026-10-02 小欧 - 轮次边界 flush: 与 _publish 同源别名, 排在取消/暂停检测之后。
    #   等上一轮全部落库再发本轮 LLM 请求; None 时零开销跳过。
    _flush = _buf.flush_sink
    # 2026-09-08 小欧 循环依赖回归修复: cancel_terminal_text 由顶层import迁至运行期局部import
    #   (E/F/D 三路径共用; task包冷启动 load-time 循环治理, 见编辑历史) — 小欧-2026-09-08
    from app.services.task.task_runtime import cancel_terminal_text

    chunk_buffer = initialize_run_state(agent, task, task_id, context)

    # 2026-09-12 小欧: 终态长短判定上下文初始化(发射侧维护, 替代 agent_runner 扫描累积) — 小欧 2026-09-12
    agent._final_short_ctx = {"chunk_steps": set(), "action_steps": set()}
    # 终态长条缓存载体初始化(emit 侧写入, 扫描消费落库) — 小欧 2026-09-12
    agent._pending_final_db = None

    # 监控采集器（独立模块 app/monitoring/agent_telemetry.py）— 小欧 2026-08-20
    from app.monitoring.agent_telemetry import TaskTelemetry
    _start_meta = getattr(agent, "_start_meta", None) or {}
    _agent_tele = TaskTelemetry(
        task_id=task_id or getattr(agent, "task_id", ""),
        session_id=_start_meta.get("session_id", "") or "",
        agent=agent,
    )
    _agent_tele.on_start(start_time)
    agent.telemetry = _agent_tele

    # 11.1 token 四层同构：会话级/链级累计基线(任务开始前历史累计)读 DB 一次并缓存到 agent,
    #   任务内恒定; 同步初始化 session/chain 累计=基线(无 LLM 调用时也正确反映历史累计, 杜绝日志/前端误显 0) — 小欧 2026-08-20
    if getattr(agent, "_start_meta", None):
        try:
            _chain_root = agent._start_meta.get("context_root_task_id") or agent.task_id
            # 落库 offload 出事件循环(后端卡死修复 小欧 2026-08-24)
            _session_acc_base, _chain_acc_base = await db.atxn("chat", lambda conn: (
                storage.query_session_accumulation(conn, session_id=agent._start_meta.get("session_id")),
                storage.query_chain_accumulation(conn, context_root_task_id=_chain_root, current_task_id=agent.task_id)))
            agent._session_acc_base = _session_acc_base
            agent._chain_acc_base = _chain_acc_base
            agent.session_accumulated_tokens = {k: agent._session_acc_base[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
            agent.chain_accumulated_tokens = {k: agent._chain_acc_base[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
        except Exception as _e:
            logger.warning(f"[run_react_cycle] 初始化 token 累计基线失败(降级为零基线): {_e}")
            agent._session_acc_base = None
            agent._chain_acc_base = None

    # S4/S5(10.1.7④⑤/10.1.8): start 装配进 agent.steps(占 step 0) — 任务输入装配完整过程收拢为一个模块。
    #   运行元数据由 orchestrator 注入 agent._start_meta(chat 层纯数据捕获), assemble_start_step 读齐装配。
    #   落库: start 作为首个事件 yield → agent_runner 事件流分配 ai_message_id 并 append_step。 — 小欧/小健 2026-08-17
    _start_step = await _assemble_start_step(agent, context)  # 构建→判定→摘要→契约

    # 2026-10-30 小欧 严重事故修复(北京老陈实测): start 阶段摘要压缩 LLM 调用前/响应后检测到取消时,
    #   旧实现仅跳过摘要继续装配(不发终态帧), 任务卡"压缩进行中"无任何取消反馈 —— 取消后必须立即终止。
    #   _assemble_start_step 返回后立即查取消, 命中即产终态帧终止(不发 start 帧、不进 while, 走 _finalize_cycle),
    #   覆盖增量(_assemble_anchor_delta)与全量(_compact_injected_history)两路摘要的"调用前/调用后取消"。
    #   摘要 LLM 调用进行中的取消仍按"请求中不中断"既有语义(摘要自然结束, 响应后此处检出)。— 小欧-2026-10-30
    if task_id:
        if await _terminate_cancelled(agent, task_id, _publish):
            _finalize_cycle(agent)
            return

    # 装配 conv → 发 history_context 首帧 → 再发 start(压缩与未压缩都发首帧)
    # 2026-10-13 小欧 - refs 取自 agent._start_meta(orchestrator 透传),
    #   在 message_builder 内拼为 user 消息前置区块。
    # 2026-10-30 小欧 更正: 此处只覆盖**首发**。插话不走 init_history——其 refs 由
    #   orchestrator 插话分支解析并渲染进注入正文(经 drain_inbox 并入), 原"覆盖两处"不实。
    # 视觉模型把图片 ref 摘出正文, 改走 wire image_url parts(init_history 组装占位);
    #   非视觉模型原样全走文本(档案卡), 与未接入视觉通道前逐字节一致。
    _refs = (getattr(agent, "_start_meta", None) or {}).get("refs") or []
    _items = to_input_items(_refs)               # 编排层 refs DTO → InputItem
    _plans = plan_refs(_items, profile(getattr(agent, "_task_llm_model", None)))
    agent.message_builder.init_history(
        getattr(agent, "_sys_prompt", "") or "",
        task or "",
        refs=_refs,          # 降级文本块内容真源(resolver 已产出); plans 只定占位/文本块分流
        plans=_plans,
        # 2026-10-31 小欧 - 目录块由编排层渲染(ws_block)后透传,
        #   与日志/回执同一份文本, 本层不重复渲染 — 小欧-2026-10-31
        ws_text=(getattr(agent, "_start_meta", None) or {}).get("ws_block") or "",
    )
    # 摘要以 assistant 身份入列(顶在最前, 代表"之前发生的事"); 无摘要则注全量历史。— 小欧 2026-10-14
    # 2026-10-25 小欧 修复(北京老陈令): 合并为一次注入, summary 在前 delta 在后
    # 2026-10-29 北京老陈令(唯一触发条件=本轮新摘要成功): 注入件决策收口 start_step._build_injected_msgs
    #   (新摘要=usermessage+摘要+源数组尾部 N 轮; 复用=摘要+delta; 无摘要=全量), 本处只做注入与日志。— 小欧-2026-10-29
    _summary = getattr(agent, "_start_summary", "") or ""
    _injected = _build_injected_msgs(agent)
    agent.message_builder.inject_history(_injected)
    if _summary:
        if getattr(agent, "_pending_chain_summary_cover", None) is True:
            log_and_print(f"[start_summary] 新摘要注入: usermessage+摘要+尾部轮次 共{len(_injected)}条", level="WARNING")
        else:
            log_and_print(f"[start_summary] 增量路径注入: 摘要1条 + delta {max(len(_injected) - 1, 0)}条", level="WARNING")
    _tele_hc = getattr(agent, "telemetry", None)
    if _tele_hc is not None:
        # 2026-10-26 小沈: 首帧 content 的 userinput 预览(截断10字符), 供 history_context 首帧读取
        agent._user_input_preview = (task or "")[:10]
        _hc_first = _tele_hc.build_history_context_step(step=0)
        if _hc_first is not None:
            await _publish(_hc_first.to_dict())

    # 摘要落库到"上一个任务行"(=下次锚点); 失败仅告警, 下次走老路。— 小欧 2026-10-14
    # 2026-10-30 小欧: 三态判定默认值 False→None 与上方注入日志分支的 `is True` 对齐(未设置态不得等同"明确否")
    if getattr(agent, "_pending_chain_summary_cover", None) is True and _summary:
        _cover_root = (getattr(agent, "_start_meta", None) or {}).get("context_root_task_id") or ""
        if _cover_root:
            try:
                _cover_id = await db.atxn("chat", lambda c: storage.save_chain_cover_summary(
                    c, context_root_task_id=_cover_root, current_task_id=agent.task_id, summary=_summary))
                if _cover_id:
                    log_and_print(f"[start_summary] 摘要已落库(锚点任务={_cover_id}, len={len(_summary)})", level="WARNING")
                else:
                    logger.warning("[start_summary] 摘要未落库(链内无覆盖上界任务行或写入失败), 下次走老路")
            except Exception as _e:
                logger.warning(f"[start_summary] 摘要写回失败(不影响本次运行): {type(_e).__name__}: {_e!r}")

    if _start_step is not None:
        # 4.4.3(2026-09-07 小欧): start 携带 ai_message_id 发布, startinfo 合并入 start;
        #   publish 前装配(publish 做 dict 浅拷贝, 事后回填追不上实时流, 见 task_state.py:49)
        _start_dict = agent._step_emitter.emit(_start_step).to_dict()
        _start_dict["ai_message_id"] = getattr(agent, "_ai_message_id", None)
        await _publish(_start_dict)

    if max_steps <= 0:
        logger.warning(f"[run_react_cycle] max_steps={max_steps}, 直接终止 source=config_limit")
        _fs = agent._step_emitter.emit_final_with_stats(FinalStep(
            # 2026-09-08 小欧 方案五 E路径: 文案/来源按 6.6.2 config_limit 口径, source 独立落库 — 北京老陈 2026-09-08
            step=len(agent.steps),  # S4: start 已 emit(step=0), 终态接续步号, 避免同消息下双 step=0 — 小欧 2026-08-16
            response=cancel_terminal_text("config_limit"),  # 2026-09-08 小欧 修订: 文案走 cancel_terminal_text 单一源(DRY, 三堂会审)
            outcome="cancelled", cancel_source="config_limit",  # 小欧 2026-07-18: MetaStep→FinalStep, max_steps=0终态统一
        ))
        await _publish(_fs[0].to_dict())
        set_cancelled(agent)
        # 2026-09-12 小欧 - E2E-X2-01 竞态根因修复 + 追踪关键点: 本分支(早退路径)终态已 publish, done 不再在此置位,
        #   统一交由 run_agent_in_background finally(L708-713, 所有事件含 final_stats 发布完成后)权威置位——否则
        #   stream_reader 见 done 即排空退出, 漏掉 runner 延后单发的 final_stats。早退终态发布留 trace 于下行:
        #   — 小欧-2026-09-12
        logger.info(f"[run_react_cycle] max_steps<=0 早退终态已发布(task={task_id or ''}, status=cancelled)")
        _finalize_cycle(agent)
        return

    try:
        while agent.llm_call_count < max_steps:
            # ── 用户取消检测(循环粒度, 方案 B) ──
            # 小沈 2026-07-13: 本处采用"循环粒度取消"(方案 B), 不采用"流式中途打断"(方案 A)。
            # 选 B 不选 A 的原因(利弊权衡, 见 doc-7月优化/流式LLM中途取消方案取舍分析-小沈-2026-07-13.md):
    #   1) 正确性已满足: B 在每轮 LLM 调用前检测 check_cancelled, 取消即干净终止为
    #      FinalStep(outcome="cancelled")(2026-07-18 重构: 原 MetaStep(cancelled)→FinalStep),
    #      DB status 列落 cancelled, 终态语义 100% 正确, 绝不再误判 failed。
            #   2) 零回归风险: A 需给 LLMClient 加 set_stop_check 并在 httpx 流式热路径逐 chunk 轮询,
            #      涉及 client_sdk/llm_stream/call_llm_with_fallback 重试链路, 改动面大、易引入连接泄漏/
            #      异常语义混淆(CancelledError 是 BaseException 会绕过 except Exception), 必须配真实 LLM E2E。
            #   3) 体验代价可接受: B 的缺点是"长生成任务需等本轮 LLM 结束才停"; 多数 LLM 调用仅秒级,
            #      属可接受体验, 非语义缺陷。
            #   4) A 留作后续独立增强项, 待补单测+E2E 后单独排期, 不阻塞本次上线。
            # 注: 原 react_cycle 场景B 依赖 llm_client._cancelled, 该属性全局从未赋值(死代码),
            # 曾导致用户取消误走 empty_response→ErrorStep(failed)。 — 小沈 2026-07-13
            if task_id:
                from app.services.task.task_runtime import wait_for_resume
                # 2026-10-30 小欧 DRY: 取消终止统一收敛 _terminate_cancelled(与 start 装配后同口径, 消除重复) — 小欧-2026-10-30
                if await _terminate_cancelled(agent, task_id, _publish):
                    break
                # 用户暂停检测(循环粒度, 阻塞等待恢复) — 小欧 2026-07-13
                # 符合人类认知: 你喊暂停, 助手原地等(真BLOCK), 不空转、不误判为取消/完成。
                # 阻塞点在 wait_for_resume 内 pause_event.wait(); 恢复后回 THINKING 继续。
                # 注意: 此处只查暂停不查取消(取消已在上方处理); 暂停不再经 LLMClient._stop_check
                # 中断流式(已在 agent_runner 改为仅查取消), 故暂停在"下一轮循环顶"干净生效。
                # 2026-08-09 - 小欧 - 拆分: 原 task_pause_check 在此产出 SSE 字符串被 agent_runner
                #   以"跳过非Step事件"丢弃(死路), 改纯阻塞 wait_for_resume(不产 SSE);
                #   暂停/恢复 SSE 统一由前端消费路径 openai._stream_with_control 的
                #   task_pause_check_and_yield 下发, 职责单一无死路。
                await wait_for_resume(task_id)
            # 轮次边界 flush: 上一轮事件已全部入队, 等落库完成再进本轮 LLM 请求 — 小欧 2026-10-02
            if _flush is not None:
                await _flush()
            try:
                # 4C(5.8.3/5.8.2): _process_single_step 普通 async 返 list, 逐条 publish(事件直写 event_log, 订阅端消费) — 小欧-2026-09-06
                for event in await _process_single_step(agent, chunk_buffer):
                    await _publish(event.to_dict())
                # 2026-12-10 小欧 三堂P2整改：任何成功步（工具轮/纯推理/正常答复）都打断"连续异常"链；
                #   统计总计数 _retry_count 不清（落库保真）。原只在工具轮归零，成功非工具轮不打断链条。
                agent._consecutive_retry_errors = 0
            except Exception as _step_err:
                if _is_recoverable_error(_step_err):
                    agent._retry_count = getattr(agent, '_retry_count', 0) + 1  # 统计总计（永不清零，落库读数）— 小欧 2026-12-09 与连续门禁拆分
                    agent._consecutive_retry_errors = getattr(agent, '_consecutive_retry_errors', 0) + 1  # 连续门禁（成功步上方归零）
                    if agent._consecutive_retry_errors > 3 or agent._retry_count > 10:
                        logger.error(f"[run_react_cycle] 可恢复错误重试超限: {_step_err}")
                        _limit_text = "连续可恢复错误重试已达上限(3次)" if agent._consecutive_retry_errors > 3 else "累计可恢复错误重试已达上限(10次)"  # 2026-12-09 小欧：文案区分双限触发源
                        _fs = agent._step_emitter.emit_final_with_stats(FinalStep(
                            step=agent.llm_call_count,
                            response=f"{_limit_text}: {_step_err}",
                            outcome="failed",
                            error_type="recoverable_retry_exhausted",
                            error_message=f"{_limit_text}: {_step_err}",
                        ))
                        await _publish(_fs[0].to_dict())
                        set_failed(agent, f"{_limit_text}: {_step_err}")  # 明确上限值 — 小欧 2026-07-23
                        break
                    logger.warning(f"[run_react_cycle] 可恢复异常, 第{agent._retry_count}次重试: {_step_err}")
                    # 2026-11-07 小欧 改用 notice 通道(有 done 终态清除): 原 MetaStep(retrying) 无 done,
                    #   重试成功后位置2 残留; 改 emit_notice(retrying, start) + 下轮首 chunk 发 done 清除
                    await agent._step_emitter.emit_notice("retrying", "start", f"请求LLM重试: {_step_err}")
                    agent._retrying_notice_active = True
                    # 2026-08-13 - 小欧 - 重试计数去双计: 此处不再 set RETRYING(计数已在上方+1),
                    #   直接 continue 回循环顶重试; 否则主循环 RETRYING 处理再+1 → 一次异常计2次,
                    #   上限3实际第2次异常即FAILED。来源B(_dispatch_handler 的 retrying 分支)仍走
                    #   set RETRYING + 主循环计数, 两来源各自单计互不干扰。
                    continue
                raise
            if agent.status in (AgentStatus.COMPLETED, AgentStatus.FAILED, AgentStatus.CANCELLED):
                break

            # ======== RETRYING 处理（react循环重试）========
            # 说明：本态是"可恢复错误后的重试中间态"。llm_call_count 已+1，
            # react循环回 THINKING 重新调用LLM（即第N次重试），并非原地重跑当前step。
            # 与 tool_retry_engine 的"工具级重试"（同工具重执行）及 base_service 的
            # HTTP请求重试是两套独立机制，勿混淆。 — 小欧 2026-07-12 修正矛盾注释
            if agent.status == AgentStatus.RETRYING:
                agent._retry_count = getattr(agent, '_retry_count', 0) + 1  # 仅统计总计（小欧 2026-12-09）：空响应行为门禁归 reasoning_guard 的 no_progress、传输异常归上方连续门禁，本路径不重复设门禁
                if agent._retry_count > 10:
                    _fs = agent._step_emitter.emit_final_with_stats(FinalStep(
                        step=agent.llm_call_count,
                        response="累计可恢复错误重试已达上限(10次)",
                        outcome="failed",
                        error_type="recoverable_retry_exhausted",
                        error_message="累计可恢复错误重试已达上限(10次)",
                    ))
                    await _publish(_fs[0].to_dict())
                    set_failed(agent, "累计可恢复错误重试已达上限(10次)")  # 明确上限值 — 小欧 2026-07-23
                    break
                set_status(agent, AgentStatus.THINKING, f"第{agent._retry_count}次重试")
            elif agent.status == AgentStatus.EXECUTING:
                set_status(agent, AgentStatus.THINKING)

            if chunk_buffer.should_force_stop():
                logger.warning(f"[run_react_cycle] chunk累积超时({agent.llm_call_count}步),强制停止")
                set_failed(agent, f"chunk累积超时({agent.llm_call_count}步)")
                await _publish(agent._step_emitter.emit(MetaStep(step=agent.llm_call_count, type="error", content="响应累积超时，任务强制终止", error_type="chunk_buffer_timeout", severity="warn")).to_dict())  # error全仅SSE+severity — 小欧 2026-08-18
                break

        if agent.status not in (
            AgentStatus.COMPLETED,
            AgentStatus.FAILED,
            AgentStatus.CANCELLED,
        ):
            logger.warning(f"[run_react_cycle] 循环结束无终态(status={agent.status}), 终止 source=status_inconsistency")
            _fs = agent._step_emitter.emit_final_with_stats(FinalStep(
                step=agent.llm_call_count,
                response=cancel_terminal_text("status_inconsistency"),  # 2026-09-08 小欧 修订: 文案走 cancel_terminal_text 单一源(DRY, 三堂会审)
                outcome="cancelled", cancel_source="status_inconsistency",  # 小欧 2026-07-18: MetaStep→FinalStep, 循环结束无终态兜底统一
            ))
            await _publish(_fs[0].to_dict())
            set_cancelled(agent)

    except Exception as e:
        logger.error(f"[run_react_cycle] 不可恢复异常: {e}", exc_info=True)
        error_step = handle_react_error(agent, e, agent.llm_call_count)
        await _publish(agent._step_emitter.emit(error_step).to_dict())
        set_failed(agent, f"循环异常: {e}"[:200])

    finally:
        _finalize_cycle(agent)
        # 2026-09-12 小欧 - E2E-X2-01 竞态根因修复: 原 `_buf.done.set()` 在此置位过早——run_react_cycle 结束即置 done,
        #   stream_reader 排空后立即 return 关闭 SSE 流, 而 runner 收尾 _publish_final_stats 延后单发的 final_stats
        #   在 done.set() 之后才写入 event_log, 无消费者转发 → SSE 漏发(X2 E2E 断言失败/D B 先落库不受影响)。
        #   done 权威置位收敛唯一: agent_runner run_agent_in_background finally(L708-713, 所有事件含 final_stats 发布完成)
        #   — 小欧-2026-09-12
        _tele = getattr(agent, "telemetry", None)   # 11.2-C 监控落库（独立模块，非阻塞降级）— 小欧 2026-08-20
        if _tele is not None:
            _tele.finalize_and_persist()
        # R1 (v1.43): task 级清零点 — clear_temp_auth 在 finally 收口, 使授权后所有提前 break/异常/循环自然退出
        #   均走 finally; 注意 max_steps<=0 提前 return 在 try 之前(修正: 该分支 I2 尚未运行,
        #   无任何授权产生, 故不经过 finally 也无泄漏; 注释已修正不再声称其走 finally)
        from app.safety.temp_auth import clear_temp_auth
        clear_temp_auth()
        # 2026-08-13 小欧 任务结束对称清 task_id(设置在 action_handler),
        #   防长连接/复用context时跨请求泄漏(当前独立asyncio.Task场景无泄漏, 属潜伏修复)
        from app.tools.context import reset_current_task_id
        reset_current_task_id()

