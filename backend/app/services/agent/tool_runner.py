# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-09-04 小健 拆分: 从 action_handler 完整复制 execute_tools
#   [背景] execute_tools 是工具三分支(单/并行分组串行/顺序)执行调度, 应属工具执行层, 非 action 编排本身
#   [改法] 先复制后修改: 本文件保留原名完整复制(逻辑零改动), 仅迁移存放位置
#   [效果] action_handler 920→~596行纯编排调度层; 本文件与 tool_executor 同层(工具执行调度), 是 execute_tool 的上一层
# 2026-09-22 小欧 - constants.py 配置化迁移：import ACTION_LOG_RESULT_MAX_CHARS 改别名 + 使用点改读 tuning 配置
# 2026-10-19 小欧 - 修复单工具分支执行错对象: 原用入参 tool_name/tool_params(原始主调用), 安全门过滤后
#   _exec_calls 可能只剩后续调用, 主调用被拒时仍会执行被拒工具; 改取 all_calls[0]。同时日志参数经
#   redact_sensitive_params 脱敏敏感键。
# 2026-11-03 小欧 - log_and_print 增 level 参数: 4 处 [action_handler] 调度日志(单工具/并行/分组明细/顺序)
#   显式传 level="WARNING", 控制台默认 WARNING 档即可见步骤 — 小欧-2026-11-03
# 2026-11-28 小欧 - 单轮委托并行上限: 计数前归一并写回委托主名, 超出部分结构化拒绝;
#   三分支改读活跃调用集, 取号与结果回填统一按原始下标映射, 防文件落盘串号
# 2026-11-28 小欧 - 超限拒绝帧补 action 字段(tool/tool_zh/params): 与既有 build_error 契约一致,
#   观察帧格式化/前端步骤流不再读到空工具名
import asyncio
import time
from typing import Any, Dict, List

from app.config import get_config
from app.constants import ACTION_LOG_RESULT_MAX_CHARS as _D_LOG_CHARS
from app.logger import log_and_print, logger
from app.services.agent.tool_executor import execute_tool
from app.tools.conflict_detector import _has_conflict, _partition_calls
from app.tools.file_tool_utils import _auto_correct_file_tool
from app.tools.tool_constants import MAX_PARALLEL_SUB_AGENTS
from app.tools.tool_response import build_error
from app.tools.tools_alias_mapper import normalize_tool_name
from app.utils.secret_utils import redact_sensitive_params


async def execute_tools(agent, all_calls: List[Dict], is_parallel: bool,
                        on_retry_started=None, on_attempt_recorded=None) -> List[Any]:
        """工具执行调度 — 三分支策略（遵守SLAP：本层只做决策不分派执行细节）
         
        三分支说明：
          A: 单工具（活跃调用集 len==1）→ execute_tool(on_retry_started=...)
             单个工具执行，注入重试回调。引擎层自动处理重试+通知。
          B: 多工具无冲突 → execute_tool(parallel=True, 无on_retry_started)
             各工具并行执行，用try_once一次执行不重试。
             设计理由（YAGNI）：并行工具的瞬态失败概率低，不需要引擎自动重试。
             LLM从observation看到失败后可自行决定重试。同时避免asyncio.gather内
             多重试的复杂性。
          C: 多工具有冲突/非并行模式 → 顺序执行，每个调execute_tool(on_retry_started=...)
             文件路径冲突（一写多读）→降级顺序避免并发竞态。
             非并行模式→依次执行不并发。
         
        参数变化历史：
        北京老陈 2026-07-04: 初版，三分支+文件冲突检测
        小欧 2026-07-09: 
          - 并行分支B改用parallel=True（→try_once），删除手动重试循环（解决SRP/DRY违规）
          - 新增on_retry_started参数，透传给单工具/顺序分支（解决重试无前端通知问题）
        2026-10-19 小欧:
          - 单工具分支改取 all_calls[0](安全门过滤后的真实执行集), 删除 tool_name/tool_params 入参
        """
        start_time = time.time()

        # #4 自动纠正: 文件工具扩展名预检 — 小欧 2026-07-21
        _correction_map = {}
        for i, c in enumerate(all_calls):
            _orig = c.get("tool_name", "")
            _corrected, _raw = _auto_correct_file_tool(_orig, c.get("tool_params", {}))
            if _raw:
                logger.info(f"[action_handler] 自动纠正: {_raw}→{_corrected}")
                c["tool_name"] = _corrected
                _correction_map[i] = _raw
        # 2026-10-19 小欧 - 删除原始主调用的二次自动纠正: 上方循环已逐 call 纠正并登记 _correction_map,
        #   单工具分支改取 all_calls[0] 后再按 tool_name/tool_params 补写会把纠正来源错记到实际执行的 call 上。

        # 2026-11-28 小欧 - 单轮委托上限: 计数前归一, 命中委托写回主名(执行层按裸名查表),
        #   超出部分结构化拒绝且保留原索引, 活跃调用集供三分支使用。
        for _c in all_calls:
            if normalize_tool_name(_c.get("tool_name", "")) == "delegateagent":
                _c["tool_name"] = "delegateagent"
        _delegate_idx = [i for i, _c in enumerate(all_calls)
                         if _c.get("tool_name") == "delegateagent"]
        _over = set(_delegate_idx[MAX_PARALLEL_SUB_AGENTS:])
        _rejected: Dict[int, Any] = {}
        if _over:
            for _i in _over:
                _rejected[_i] = build_error(llm_data={
                    "summary": f"delegateagent，失败：单轮并行子Agent上限 {MAX_PARALLEL_SUB_AGENTS}",
                    "action": {"tool": "delegateagent", "tool_zh": "委托子Agent",
                               "params": {"agent_id": (_cp(all_calls[_i]) or {}).get("agent_id", "")}},
                    "status": {"exec_code": "error", "message": "失败",
                               "detail": f"本轮共 {len(_delegate_idx)} 个委托，超出部分未执行",
                               "hint": "请分批委托：本轮先处理这些，下一轮再发其余"},
                })
            _active_indices = [i for i in range(len(all_calls)) if i not in _over]
            _active_calls = [all_calls[i] for i in _active_indices]
        else:
            _active_indices = list(range(len(all_calls)))
            _active_calls = all_calls

        def _cn(c):
            return c.get("tool_name", "") if isinstance(c, dict) else ""
        def _cp(c):
            return c.get("tool_params", {}) if isinstance(c, dict) else {}

        if len(_active_calls) == 1:
            # A: 单工具 — 2026-10-19 小欧: 取 _active_calls[0](安全门过滤后的真实执行集);
            #   原用入参 tool_name/tool_params(原始主调用)会在主调用被拒、后续调用存活时执行被拒工具
            _only = _active_calls[0]
            log_and_print(f"{time.strftime('%H:%M:%S')} [action_handler] 单工具执行: tool={_cn(_only)}", level="WARNING")
            # #18(2026-08-23): 按【原始全局序号】取号, 不能用活跃集局部下标 — 小欧 2026-11-28
            _cb = on_attempt_recorded(_active_indices[0] + 1) if on_attempt_recorded else None
            result = await execute_tool(agent, _cn(_only), _cp(_only), agent._retry_engine,
                                        on_retry_started=on_retry_started, on_attempt_recorded=_cb)
            _active_results = [result]

        elif is_parallel:
            # B': 并行分组调度 — 冲突组内串行, 无冲突组并行("该并行就并行") — 小欧 2026-08-09
            _names = [_cn(c) for c in _active_calls]
            log_and_print(f"{time.strftime('%H:%M:%S')} [action_handler] 分组并行执行: tools={_names}", level="WARNING")
            groups = _partition_calls(_active_calls)
            # DRY(规范6): 每组冲突判定只算一次, 监控(_gmode)与执行(_run_group)共用,
            # 消除二次 _has_conflict 冗余调用; 纯函数确定性保证监控与实际执行必然一致(无失真) — 小欧 2026-08-09
            _gd = []
            _gconf = []  # 每组冲突判定结果, 按 groups 顺序对齐
            for _g in groups:
                _gt = [_cn(_active_calls[i]) for i in _g]
                _conflicted = len(_g) > 1 and _has_conflict([_active_calls[i] for i in _g])
                _gconf.append(_conflicted)
                _gmode = "单工具" if len(_g) == 1 else ("并行" if not _conflicted else "串行")
                _gd.append(f"[{'/'.join(_gt)}:{_gmode}]")
            log_and_print(f"{time.strftime('%H:%M:%S')} [action_handler] 分组明细({len(groups)}组): {' '.join(_gd)}", level="WARNING")

            async def _run_group(indices: List[int], conflicted: bool):
                group = [_active_calls[i] for i in indices]
                _g_start = time.time()  # 监控: 每组执行耗时起点 — 小欧 2026-08-09
                if len(group) == 1:  # 单工具, 语义同原A
                    # 工厂实参=原始全局序号, 活跃集局部下标须经 _active_indices 还原 — 小欧 2026-11-28
                    _cb = on_attempt_recorded(_active_indices[indices[0]] + 1) if on_attempt_recorded else None
                    _res = [await execute_tool(agent, _cn(group[0]), _cp(group[0]), agent._retry_engine,
                                               on_retry_started=on_retry_started, on_attempt_recorded=_cb)]
                    _gmode = "单工具"
                elif not conflicted:  # 组内无冲突→并行(try_once), 语义同原B
                    # zip(indices, group) 的局部下标须映射回原始全局序号 — 小欧 2026-11-28
                    tasks = [execute_tool(agent, _cn(c), _cp(c), agent._retry_engine, parallel=True,
                                          on_attempt_recorded=(on_attempt_recorded(_active_indices[_gi] + 1) if on_attempt_recorded else None))
                             for _gi, c in zip(indices, group)]
                    _res = await asyncio.gather(*tasks, return_exceptions=True)
                    _gmode = "并行"
                else:  # 组内冲突→串行(带重试), 语义同原C
                    _res = []
                    for _gi, call in zip(indices, group):
                        try:
                            _cb = on_attempt_recorded(_active_indices[_gi] + 1) if on_attempt_recorded else None
                            _res.append(await execute_tool(agent, _cn(call), _cp(call), agent._retry_engine,
                                                           on_retry_started=on_retry_started, on_attempt_recorded=_cb))
                        except Exception as e:
                            logger.warning(f"[action_handler] 工具{_cn(call)}组内顺序执行失败: {e}")
                            _res.append(e)
                    _gmode = "串行"
                logger.info(f"[action_handler] 分组执行完成: tools={[_cn(c) for c in group]}, 模式={_gmode}, 耗时={time.time()-_g_start:.2f}s")
                return _res

            _grouped = await asyncio.gather(*[_run_group(g, _gconf[i]) for i, g in enumerate(groups)],
                                            return_exceptions=True)  # 组间失败隔离: 单组异常不取消其他组
            _active_results = [None] * len(_active_calls)  # 活跃集局部顺序, 末尾再映射回原索引
            for _indices, _res in zip(groups, _grouped):
                if isinstance(_res, Exception):  # 整组失败: 组内全部标记为该异常(与原C分支单工具异常append语义一致)
                    for _i in _indices:
                        _active_results[_i] = _res
                    continue
                for _i, _r in zip(_indices, _res):
                    _active_results[_i] = _r
        else:
            # C: 非并行模式 → 顺序执行（活跃调用一个不丢）
            _names = [_cn(c) for c in _active_calls]
            _reason = "非并行模式"
            log_and_print(f"{time.strftime('%H:%M:%S')} [action_handler] 顺序执行({_reason}): tools={_names}", level="WARNING")
            _active_results = []
            for _pos, call in enumerate(_active_calls):
                try:
                    # 原始全局序号取号, 不从活跃集局部下标算 — 小欧 2026-11-28
                    _cb = on_attempt_recorded(_active_indices[_pos] + 1) if on_attempt_recorded else None
                    result = await execute_tool(agent, _cn(call), _cp(call), agent._retry_engine,
                                                on_retry_started=on_retry_started, on_attempt_recorded=_cb)
                    _active_results.append(result)
                except Exception as e:
                    logger.warning(f"[action_handler] 工具{_cn(call)}顺序执行失败: {e}")
                    _active_results.append(e)

        # 活跃集结果按原始索引回填, 被拒位填结构化错误, 保证长度与调用序一致 — 小欧 2026-11-28
        results = [None] * len(all_calls)
        for _pos, _i in enumerate(_active_indices):
            results[_i] = _active_results[_pos]
        for _i, _err in _rejected.items():
            results[_i] = _err

        elapsed = time.time() - start_time
        tool_names = [_cn(c) for c in all_calls]
        logger.info(f"[action_handler] 工具执行完成: tools={tool_names}, 耗时={elapsed:.2f}s")

        for i, (call, result) in enumerate(zip(all_calls, results)):
            _safe_params = redact_sensitive_params(_cp(call))   # 出口统一脱敏一次(两分支共用)
            if isinstance(result, Exception):
                logger.info(f"[action_handler] 工具原始结果: tool={_cn(call)}, params={_safe_params}, result=ERROR({result})")
            else:
                _r_str = str(result)
                _log_max = get_config().get("tuning.content.action_log_result_max_chars", _D_LOG_CHARS)
                if len(_r_str) > _log_max:
                    _r_str = _r_str[:_log_max] + f"...(截断{len(_r_str)}字符)"
                logger.info(f"[action_handler] 工具原始结果: tool={_cn(call)}, params={_safe_params}, result={_r_str}")
            _orig_tool = _correction_map.get(i)
            if _orig_tool and isinstance(result, dict):
                _llm = result.get("llm_data")
                if isinstance(_llm, dict) and isinstance(_llm.get("summary"), str):
                    _llm["summary"] += f"（工具自动纠正自:{_orig_tool}）"

        # 工具遥测回调（修复：on_tool_call 未调用 → tool_execution_seconds 恒 0）— 小欧 2026-08-20; 2026-09-04 小健 拆分: 批量聚合下沉 agent_telemetry.collect_and_report
        _tele = getattr(agent, "telemetry", None)
        if _tele is not None:
            _tele.collect_and_report(all_calls, results)

        return results
