# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-20 - 小欧 - 新建: 自 agent_runner 内嵌落库管线逐字迁入(队列/单消费者/通道路由/
#   step-token-正文三类写/排空与收尾), 归位为独立子系统; 逻辑与日志文案不变, 仅归属变化。
#   调用方 agent_runner 只负责构造、attach 与 flush/shutdown。
# 2026-12-20 - 小欧 - 正文回填改经 db_ops.update_user_message_final 注入(删 chat.storage 直连, 依赖方向 chat→agent 单向)
# 2026-12-20 - 小欧 - 整改: 日志前缀 [Runner]→[StepPersister](迁移后归属已变, 消除误导),
#   仅日志文案, 逻辑零变化。
"""
step_persister — 运行期逐步落库子系统

职责(SRP): 把 StreamBuffer.publish 收口的事件, 经单消费者 FIFO 队列顺序写入
chat_task_steps / token_usage / chat_user_message 正文。
  - 投递 O(1): persist_sink 只入队, 不 await 事务, 事件产生零阻塞;
  - 单消费者: SQLite 单写者, 串行消费回避自锁;
  - 业务步权威集合: 落库路由同时维护调用方共享的 steps 列表(下游统计/终态取数同源);
  - 排空/收尾: flush 等队列排空, shutdown 先排空再投哨兵。

2026-12-20 小欧: 自 agent_runner 迁入(纯搬移), runner 不再内嵌队列与重试细节。
"""
import asyncio
import itertools
from typing import Dict, List, Optional

from app.db import db
from app.logger import logger
from app.logger.prompt_logger import get_prompt_logger
from app.monitoring.agent_telemetry import is_persisted_step_type
from app.utils.background_tasks import await_shielded
from app.utils.json_utils import safe_json_dumps
from app.utils.text_utils import normalize_blank_lines

# 落库队列排空超时上限(秒)
#   单帧落库实测 0.6~1.1s, 百步任务约 1~2 分钟, 留足余量;
#   仅为"消费者不可用"时的挂死兜底, 正常路径远达不到。
_FLUSH_TIMEOUT_SEC = 120.0


class StepPersister:
    """运行期逐步落库: publish 收口 → 单消费者 FIFO → 三类写

    构造参数均为运行期身份/能力, 由 agent_runner 注入:
      agent: 提供 _usage_events / llm_call_count / _pending_final_db / message_builder;
      db_ops: 持久化回调命名空间(append_step / insert_token / user_msg_id);
      steps: 与 runner 共享的"已落库业务步"列表(本类 append, runner 读)。
    """

    def __init__(self, *, agent, db_ops, task_id: str, session_id: str,
                 ai_message_id: Optional[int], steps: List[Dict], can_persist: bool):
        self._agent = agent
        self._db_ops = db_ops
        self._task_id = task_id
        self._session_id = session_id
        self._ai_message_id = ai_message_id
        self._steps = steps
        self._can_persist = can_persist
        self._queue: asyncio.Queue = asyncio.Queue()
        self._seq = itertools.count()   # 独立步序号, 不依赖 steps 长度
        # usage 按 step 号索引缓存:
        #   原逐条扫 _usage_events 为 O(n²): 实时落库后每事件都调, 长任务浪费显著。
        #   只在命中时缓存, 未命中不写 — 允许"该步落库时 usage 尚未到达"的情形后续补取。
        self._usage_by_step: Dict[int, Dict] = {}
        self._drain_task: Optional[asyncio.Task] = None

    def attach(self, buffer) -> None:
        """挂接事件缓冲: 注入 persist_sink/flush_sink 并启动消费者"""
        if not self._can_persist:
            logger.error(
                f"[StepPersister] 落库能力缺失(db_ops.append_step 未注入), step 仅在内存/SSE 不入库: task={self._task_id}"
            )
        else:
            buffer.persist_sink = self.persist_sink
        self._drain_task = asyncio.create_task(self._drain())
        buffer.flush_sink = self.flush

    async def persist_sink(self, ed: Dict) -> None:
        """StreamBuffer.publish 落库回调(persist_sink)

        挂 buffer 而非调用点: 事件有三条发布路径(_emit_publish / handle_action 直连
        _buf.publish / _events 批量), 挂调用点必漏。仅 O(1) 投递, 不 await 事务。"""
        if not ed.get("_live_only"):
            # round_number 语义是 LLM 调用轮次, 取 agent.llm_call_count,
            # 与 llm_response_builder._log_llm_response 同源, 消除两处口径分叉
            get_prompt_logger().log_step_yield(
                ed, round_number=getattr(self._agent, "llm_call_count", 0) or 0)
        self._route(ed)

    def _route(self, ed: Dict) -> None:
        """通道路由 → 落库投递

        落库的步(含 preview 过滤与 final 长短分流决策)即"业务步"权威集合 —— 统计口径亦取自此,
        保证 chat_tasks.total_steps 与 final_stats.step_count 同源等值。"""
        _t = ed.get("type", "")
        if not is_persisted_step_type(_t):
            if _t == "usage":
                self._queue.put_nowait(("token", int(ed.get("step") or 0), ed))   # 明细实时落库
            return                                    # 仅 SSE 不落 chat_task_steps
        if _t == "action" and ed.get("_live_only"):
            return                                    # 预览 action 不落库(齿轮先行, DB/Prompt 对账 2x 误报防线)
        if _t == "final":
            ed = getattr(self._agent, "_pending_final_db", None) or ed   # 取长条(短条已剥 response)
            self._agent._pending_final_db = None                         # 消费即清(防重复落库)
            # final 到达即回填 chat_user_message 正文, 不待 finally(收尾链含 update_task 事务、
            #   token 对账、文件 footer, 耗时可观)。走队列而非直接 await:
            #   保持 publish 路径 O(1) 不阻塞(与 step 落库同一串行消费者)。
            self._enqueue_user_final(str(ed.get("response") or ""), str(ed.get("reasoning") or ""))
        if _t == "thought":                           # 落库收口: 仅规约三字段, 其它类型/字段绝不触碰
            for _k in ("content", "thought", "reasoning"):
                _v = ed.get(_k)
                if isinstance(_v, str):
                    ed[_k] = normalize_blank_lines(_v)
        self._steps.append(ed)                        # 与落库同源(下游 total_steps/error/末条final 取数)
        # 挂落库权威给遥测统计: final_stats.step_count 据此与 chat_tasks.total_steps 同源等值
        # 两者共用本列表, preview action 已在上面 return 处剔除, 故天然一致。
        self._agent._persisted_steps = self._steps
        if not self._can_persist:
            return                                    # 落库能力缺失, 已在 attach 一次性留痕
        if self._ai_message_id is None:                # 任务行未建立时 append_step 必撞 NOT NULL, 记 ERROR 跳过
            logger.error(f"[StepPersister] 步骤落库跳过(ai_message_id 缺失): task={self._task_id}, type={_t}")
            return
        self._enqueue_step(ed, self._step_usage_json(ed))

    def _step_usage_json(self, ed: Dict) -> Optional[str]:
        """按 step 号取所属 LLM 轮 usage 明细

        usage 事件本身仅 SSE 不落 chat_task_steps, 本列承载同轮副本, 与 token_usage 同口径。
        时序保障: react_step 在 usage SSE 发布前已 append(_usage_events), 故实时落库必能取到。"""
        no = int(ed.get("step") or 0)
        hit = self._usage_by_step.get(no)
        if hit is None:
            for u in (getattr(self._agent, "_usage_events", None) or []):
                if int(u.get("step") or 0) == no:
                    self._usage_by_step[no] = hit = u
                    break
        if hit is None:
            return None
        return safe_json_dumps({
            "prompt_tokens": hit.get("prompt_tokens"),
            "completion_tokens": hit.get("completion_tokens"),
            "total_tokens": hit.get("total_tokens"),
        })

    async def _write_step(self, idx: int, ed: Dict, usage_json: Optional[str]) -> None:
        """单步落库: 有限重试 + 失败只记不抛

        绝不向上抛: 抛穿会打断 finally 后续终态链(update_task/done.set)致 SSE 挂死,
        亦会杀死消费者致 flush 永久挂起。"""
        try:
            await db.atxn("chat", lambda conn: self._db_ops.append_step(
                conn, self._ai_message_id, self._session_id, idx, ed, usage=usage_json), retry_locked=3)
        except Exception as _se:
            logger.error(f"[StepPersister] 步骤落库失败(task={self._task_id}, idx={idx}): {_se}")

    async def _write_token(self, step_no: int, ed: Dict) -> None:
        """token_usage 明细实时落库

        原为 finally 批量插, 进程被杀则全丢; 与累计列(react_step 每轮已写)口径对齐到"运行中可见"。"""
        try:
            await db.atxn("chat", lambda conn: self._db_ops.insert_token(
                conn,
                llm_call_count=step_no,   # 记录时步号, 非任务终值
                prompt_tokens=int(ed.get("prompt_tokens") or 0),
                completion_tokens=int(ed.get("completion_tokens") or 0),
                total_tokens=int(ed.get("total_tokens") or 0)), retry_locked=3)
        except Exception as _te:
            logger.error(f"[StepPersister] token_usage 落库失败(task={self._task_id}, step={step_no}): {_te}")

    async def _write_user_message_final(self, response: str, reasoning: str) -> None:
        """chat_user_message 正文实时回填

        原为 finally 终态回填, 致任务执行中刷新页面该行 response 全 NULL。
        本项只写 response/reasoning; outcome/chat_model/accumulated_usage 属终态量, 仍由 finally 补,
        二者幂等互补(同 SET、不同字段集)。"""
        _active_uid = getattr(getattr(self._agent, "message_builder", None), "current_user_msg_id", None)
        # 锚守卫: 仅正整数真 uid 作回填目标; None/0/合成负 id 一律回落任务登记首条(与 finally 同款)
        uid = _active_uid if (_active_uid or 0) > 0 else self._db_ops.user_msg_id
        if not uid or uid <= 0:
            return
        try:
            await db.atxn("chat", lambda conn: self._db_ops.update_user_message_final(
                conn, user_message_id=uid, task_id=self._task_id,
                response=response or "", reasoning=reasoning or ""), retry_locked=3)
        except Exception as _ue:
            logger.warning(f"[StepPersister] chat_user_message 实时回填失败(task={self._task_id}): {_ue}")

    def _enqueue_step(self, ed: Dict, usage_json: Optional[str]) -> None:
        """分配步序号并投递(O(1), 不阻塞事件产生)"""
        self._queue.put_nowait(("step", next(self._seq), ed, usage_json))

    def _enqueue_user_final(self, response: str, reasoning: str) -> None:
        """投递 chat_user_message 正文回填

        与 step 落库共用同一串行消费者, 故 final 的 step 行先于本项入队, 回放读到的步骤与正文同源。"""
        if not self._can_persist:
            return
        self._queue.put_nowait(("um_final", response, reasoning))

    async def _drain(self) -> None:
        """单消费者 FIFO 顺序落库

        step 与 token 两类共用一个消费者: SQLite 单写者, 单消费者串行可回避自锁。
        铁律: 绝不允许因异常退出。消费者一旦死亡, flush 的 join 永久挂起,
        finally 永不完成 → done 不置位 → SSE 挂死。故异常一律捕获记日志后继续消费。"""
        while True:
            item = await self._queue.get()
            try:
                if item is None:
                    return
                if item[0] == "token":
                    await self._write_token(item[1], item[2])
                elif item[0] == "um_final":
                    await self._write_user_message_final(item[1], item[2])
                else:
                    await self._write_step(item[1], item[2], item[3])
            except asyncio.CancelledError:
                raise                      # 停机取消必须透传, 不吞
            except Exception as _de:
                logger.error(f"[StepPersister] 落库消费者异常(继续消费, task={self._task_id}): {_de!r}")
            finally:
                self._queue.task_done()

    async def flush(self) -> None:
        """等待队列排空 — 终态写前必调, 保证 DB 与内存统计同源

        超时兜底: 万一消费者不可用(已被 _drain 异常护栏排除), 宁可带未落库帧进入终态,
        也不得让 finally 永久挂起致 done 不置位、SSE 挂死。"""
        try:
            # 消费者死亡即时止损: wait(join_t, drain_task) 任一完成即返回,
            #   消费者先退即立即报残留帧而非干等超时。
            _join_t = asyncio.ensure_future(self._queue.join())
            try:
                _done, _pending = await asyncio.wait(
                    {_join_t, self._drain_task}, return_when=asyncio.FIRST_COMPLETED,
                    timeout=_FLUSH_TIMEOUT_SEC)
                if not _done:
                    raise asyncio.TimeoutError()
                if not _join_t.done() and self._drain_task.done():
                    logger.error(
                        f"[StepPersister] 落库消费者已退出(task={self._task_id}, 残留 {self._queue.qsize()} 帧), 终态继续"
                    )
            finally:
                if not _join_t.done():
                    _join_t.cancel()
        except asyncio.TimeoutError:
            logger.error(
                f"[StepPersister] 落库队列排空超时(task={self._task_id}, 残留 {self._queue.qsize()} 帧), 继续终态"
            )

    async def shutdown(self) -> None:
        """收尾: 先排空再投哨兵等消费者退出(顺序不可颠倒, 关键写防二次 cancel)"""
        await await_shielded(self.flush())
        self._queue.put_nowait(None)      # 哨兵: 消费者收尾退出
        await await_shielded(self._drain_task)
