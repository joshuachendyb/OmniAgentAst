/**
 * bgTasksStore — 后台任务(shell / delegate)胶囊视图的增量入口与快照对账口
 *
 * 数据入口：
 *   - 增量：统一生命周期事件（task_started / task_status_changed / task_ended，均带 kind）
 *   - 全量：GET /chat/bg-tasks 快照（include_terminal=true），用于断线重连/终态缺口对账
 *
 * 幂等是硬要求：ChatPage 与 Layout 同时订阅同一条事件流，同一事件会被调用两次；
 *   applyEvent 按 (taskKey, event_id) 去重，reconcile 用快照替换（不是累加），否则胶囊会重复 -1。
 *
 * 编辑历史: 2026-12-05 小欧 - 新建: 统一事件/快照数据入口, 幂等增量 + 会话范围快照对账
 * 编辑历史: 2026-12-05 小欧 - reconcile 按会话分槽单飞(原全局单飞吞掉跨会话请求);
 *   对账后清理非本会话终态项(防 byKey 长期缓慢增长)
 * 编辑历史: 2026-12-06 小欧 - 字段名统一: applyEvent 读事件 state(原 status), 与 TaskRecord/快照同名;
 *   事件载荷已无 status, 不再做 status→state 转换
 * 编辑历史: 2026-12-07 小欧 - 视图补 base 显示字段与二级三样; 更新一律替换对象供单条订阅判变;
 *   reconcile 保留旧项二级; 新增单条订阅与终态项消费口
 * 编辑历史: 2026-12-07 小欧 - 未知任务的 status_changed/ended 不再新建占位项(原会伪造无 label 空壳图标):
 *   图标只在 task_started 诞生, 允许丢事件造成的缺口一律交给快照对账兜底
 * 编辑历史: 2026-12-07 小欧 - state 以事件事实为准: 开始事件已携带后端 state, 前端不再默认 'running' 猜;
 *   开始事件缺 state 视为契约违约不建视图, 其余事件缺则沿用旧值
 * 编辑历史: 2026-12-07 小欧 - 补运行期心跳消费: applyHeartbeat 落 hb_seq/elapsed_s/payload/最近心跳时刻,
 *   收到即清 stale; sweepStale 在通道健康时按 K 拍缺失标 stale(通道断不误标), reconcile 重建沿用旧视图 stale 标记;
 *   BgTaskView 增运行期字段供图标灰化与浮层读取
 * 编辑历史: 2026-12-07 小欧 - 失联阈值改用事件下发的 heartbeat_interval_s(start/心跳/current 均带),
 *   配置热更后随下一拍即时校正, 不再硬编码 20s
 * 编辑历史: 2026-12-08 小欧 - 终态清理改按 finishedAt 保留窗(60s): 原全量对账把重建的终态项全删, 现保留窗内保留、窗外清理, 终态图标/aria/淡出恢复正常且防增长
 * 编辑历史: 2026-12-11 小欧 - 对账防吞增量综合整改: 对账在途事件缓冲+落盘后重放(计数深度, 多会话并发不提前冲刷); 重建保留旧项遥测(hbSeq/elapsed/payload/心跳间隔)并以落地时刻补 lastBeatAt; 终态缺 finishedAt 时补戳避免永不清理; 快照失败 5s 后单次重试 + sweep 内 60s 周期对账自愈 — 小欧 2026-12-11
 * 编辑历史: 2026-12-11 小欧 - 对账入口再加固: 取数经 Promise.resolve().then 发起(同步抛错也进 catch/finally 回收缓冲深度) + 清表前校验 success 与 items 数组形状(坏形状保留增量不清空) — 小欧 2026-12-11
 * 编辑历史: 2026-12-12 小欧 - 新增并导出终态集合 BG_TERMINAL 单源(全前端共用, 禁组件自备副本) — 小欧-2026-12-12
 * 编辑历史: 2026-12-13 小欧 - 生命周期改按统一信封解包(payload.result/runtime 与二级三样进 payload, 外壳只留事实键); 遥测累积统一规则: payload/runtime 为 null 或缺失表示本拍无新采样, 保留已累积运行期遥测不覆盖(终态与心跳同口径, 防终态空 runtime 清掉心跳遥测) — 小欧-2026-12-13
 * 编辑历史: 2026-12-13 小欧 - 快照响应改统一 {success,message,data}: reconcile 只读 r.data.items/data.count, 坏形状仍保留增量 — 小欧-2026-12-13
 * 编辑历史: 2026-12-13 小欧 - reconcile 形状校验补 count 与 items 长度一致性(截断/错配快照保留增量不清空台账) — 小欧-2026-12-13
 * 编辑历史: 2026-12-13 小欧 - 新增 refreshCurrent(浮层打开拉 /current 补新鲜帧, hbSeq 水位防迟到覆盖, 单飞, 只合并 payload/state/elapsed 不整份替换); delegate 二级六项补 tool_calls/current/status 承接字段, 心跳/终态采样/拉取三路共用同一 payload 解包口; chat 心跳后端停发后删 chat 显式丢弃分支(无视图自然落空) — 小欧-2026-12-13
 * 编辑历史: 2026-12-13 小欧 - 全链路整改: 重复 started 不冲视图(已有视图直接忽略); 心跳 hb_seq 单调守卫+终态不消费心跳; refreshCurrent 新鲜帧补 lastBeatAt/清 stale; shell exit_code 承接至视图 exitCode(运行期 payload 与终态 payload 同口径); 未知 kind 事件记 warn 留痕不静默吞 — 小欧-2026-12-13
 * 编辑历史: 2026-12-14 小欧 - elapsedS 增加接收时刻 elapsedAt(心跳/拉取/对账三路同口径保留), 供浮层以后端 elapsed_s 为锚校准本地计时; 仅新增字段, 不改既有判变与解包逻辑 — 小欧-2026-12-14
 * 编辑历史: 2026-12-16 小欧 - 载荷两槽条目表: applyRuntimePayload 解包 runtime/result, 逻辑读取取条目 value; label/result 改条目表并参与判等
 * 编辑历史: 2026-12-17 小欧 - 失联锚点回落: 无心跳任务以 startedAt 为锚参与 sweep 判定(started 后进程崩溃且 ended 丢失不再恒显最新鲜, 最长 60s 内可判失联); 终态保留窗清理抽公用 purgeExpiredTerminal 并入 sweepStale(5s 精度, 不再等 60s 周期对账); 未知任务收到事件/心跳 = started 丢失信号, 10s 节流立即对账补齐 — 小欧-2026-12-17
 * 编辑历史: 2026-12-17 小欧 - 会审整改H1: recompute 通知条件扩展为"活跃变化||终态变化"(sameViews 双判)——原实现终态项增删(保留窗清理/对账重建)在活跃集合无变化时被 sameViews(current) 短路吞掉通知, useTerminalTasks/useBgTaskByKey 订阅者拿不到重取信号, 终态图标永久滞留、淡出退场失效; terminalCache 改 recompute 即时构建(不再 lazy 置 null) — 小欧-2026-12-17
 * 编辑历史: 2026-12-17 小欧 - 三堂会审整改 P5: STALE_CYCLES 失联拍数改引 bgTaskState 单源(与新鲜度迟滞阈值分母共用, 删本地硬编码副本) — 小欧-2026-12-17
 * 编辑历史: 2026-12-18 小欧 - 订正三处二级注释(六项三路同口径承接、二级随帧与 /current 给; 仅注释, 逻辑不变) — 小欧-2026-12-18
 * 编辑历史: 2026-12-20 小欧 - 二级主槽: 六项改由 payload.secondary.runtime/result 承接(一级 runtime 只剩 status), 条目整表另存 secondaryPayload 供行名优先取; 快照 secondary.result 作断线重建的 artifacts 兜底真源 — 小欧-2026-12-20
 * 编辑历史: 2026-12-20 小欧 - 三堂会审整改: delegateCurrent的null清空分支删除(current缺键/值null均保留旧值, 与GET子模型补缺省null条目同口径; 采样器last游标只增不重置的合法null仅首步前旧值本空) — 小欧-2026-12-20
 * 编辑历史: 2026-12-20 小欧 - 北京老陈裁定选A: current条目value为null恢复整项置null(合原定口径, 上行删除作废); 缺键仍保留旧值 — 小欧-2026-12-20
 * 编辑历史: 2026-12-20 小欧 - LLM轮数归一级(北京老陈定案): llm_call_count改由一级runtime承接供base行, 二级runtime解包收敛三键 — 小欧-2026-12-20
 * 编辑历史: 2026-12-21 小欧 - 三级承接落地: 解包口增tertiary.runtime进度/最新步与result终态小结, started帧与快照对账承接tertiary.ref(快照只带ref, 其余旧值留存) — 小欧-2026-12-21
 * 编辑历史: 2026-12-21 小欧 - 全链三堂会审整改: 空条目表=语义缺席不触发契约对账(消终态空tertiary.result误告警) — 小欧-2026-12-21
 */

import { useSyncExternalStore } from 'react';

import {
  bgTaskApi,
  type BgTaskEntries,
  type BgTaskItem,
} from '@/services/api/task.api';
import {
  checkRuntimePayload,
  checkSecondaryResult,
  checkSecondaryRuntime,
  checkTaskItem,
  checkTertiaryResult,
  checkTertiaryRuntime,
} from '@/services/api/bgTaskContract';
import {
  entriesEqual,
  entryValue,
  labelEntries,
  STALE_CYCLES,
} from './bgTaskState';
import { isChannelHealthy, type LifecycleEvent } from './sessionEventsStore';

/** 台账复合键: 后端事件/快照只给 task_id(本地 id)+kind, 前端按 kind+id 组内部键(与后端台账键同构) */
const taskKeyOf = (kind: string, taskId: string): string => `${kind}:${taskId}`;

/** 一条后台任务的前端口径视图（胶囊消费） */
export interface BgTaskView {
  taskKey: string;
  kind: 'shell' | 'delegate';
  state: string;
  /** 后端组装的展示名条目表(shell{command,shell_type?,cwd?} / delegate{agent,description,prompt}) */
  label: BgTaskEntries;
  startedAt: string;
  sessionId: string | null;
  ownerTaskId: string | null;
  reason: string;
  /** 结果条目表: ref 定位符(shell 输出文件) / summary 一句话摘要(delegate 结论) 等 */
  result: BgTaskEntries;
  finishedAt: string | null;
  /** 一级轮数承接(llmCallCount 由一级 runtime 解包供 base 行) + 二级承接字段(仅 delegate,
   *  其余字段由 payload.secondary.runtime/result 经 applyRuntimePayload 单一解包口承接;
   *  心跳 / /current / 终态帧三路同口径; 快照只投影 artifacts, 对账时旧值留存回填) — 小欧-2026-12-20 */
  llmCallCount?: number;
  toolChain?: string[];
  artifacts?: string[];
  toolCalls?: number;
  delegateCurrent?: { type: string; tool: string; summary: string } | null;
  delegateStatus?: string;
  /** 二级条目整表另存(条目 name 供行名优先取用): runtime 每拍合并、result 终态并入; 非承接字段判定源 */
  secondaryPayload?: BgTaskEntries;
  /** 三级承接(仅delegate): ref定位符(started/快照) + 步数进度/最新步(心跳/current每拍) + 终态小结(终态帧) — 小欧-2026-12-21 */
  tertiaryRef?: { provider: string; id: string };
  tertiaryStepCount?: number;
  tertiaryLatestStep?: {
    step: number;
    type: string;
    tool: string;
    summary: string;
  } | null;
  tertiaryFinalSummary?: string;
  /** 运行期遥测（心跳增量；快照不带，重连对账重建后清标） */
  hbSeq?: number;
  /** shell 退出码(运行期恒 null, 终态为真值; 仅 shell) — 小欧-2026-12-13 */
  exitCode?: number | null;
  elapsedS?: number;
  /** elapsedS 的接收时刻(本地 ms): 校准外推的锚点时刻, 不随视图上报。
   *  三路口径: 心跳/refreshCurrent 在有 elapsed_s 时刷新本值; reconcile 沿用旧视图值(不重算)。
   *  参与 sameViews 判等是有意的: 锚点变化意味着外推需校正, 必须通知订阅者重算;
   *  心跳本身另有 hbSeq 变化, 短路收益本就不由本字段决定 — 小欧-2026-12-14 */
  elapsedAt?: number;
  /** 运行期采样条目表(心跳/拉取/终态采样三路同口径, 判别键由 kind 决定) */
  runtimePayload?: BgTaskEntries;
  /** 后端心跳间隔(秒), 随 start/心跳下发; 用于失联阈值, 缺省回落 DEFAULT_HEARTBEAT_INTERVAL_S */
  heartbeatIntervalS?: number;
  /** 疑似失联：通道健康下连续 K 拍无心跳（本地判定，非后端字段） */
  stale?: boolean;
  /** 本地最近心跳到达时刻（ms），仅用于失联计时，不上报 */
  lastBeatAt?: number;
}

export const BG_TERMINAL = new Set(['completed', 'failed', 'cancelled']); // 2026-12-12 小欧 - 终态集合单源(全前端共用, 禁各组件自备副本)
const EMPTY: BgTaskView[] = [];

const byKey = new Map<string, BgTaskView>();
let current: BgTaskView[] = EMPTY;
const listeners = new Set<() => void>();
/** 按会话分槽单飞: 不同会话的对账互不吞并（'' = 全量口） */
const inflight = new Map<string, Promise<void>>();
/** /current 拉取单飞(按 taskKey): 浮层重复打开/切换不叠发同任务请求 — 小欧-2026-12-13 */
const currentInflight = new Map<string, Promise<void>>();
/** 对账在途事件缓冲: 快照落地前到达的增量先入缓冲, 对账完成后重放, 防清表重建吞掉窗口期新事件(计数深度: 多槽并发对账全部收口才冲刷) — 小欧 2026-12-11 */
let eventBuffer: LifecycleEvent[] | null = null;
let bufferDepth = 0;
/** 最近一次对账发起时刻(ms): sweepStale 内周期对账(60s)据此自愈(溢出丢帧/快照失败/started 丢失的统一兜底) — 小欧 2026-12-11 */
let lastReconcileAt = 0;
const PERIODIC_RECONCILE_MS = 60_000;
/** 快照失败重试已排队去重(按会话槽) */
const retryScheduled = new Set<string>();

/** started 丢失信号对账节流时刻(ms): 未知任务收到事件/心跳触发立即对账, 10s 节流防事件风暴打爆快照口 — 小欧-2026-12-17 */
let lastMissedStartReconcileAt = 0;
/** started 丢失信号: 不等 60s 周期对账, 立即拉快照补齐台账(图标/序号尽快收敛) — 小欧-2026-12-17 */
function reconcileForMissedStart(): void {
  const now = Date.now();
  if (now - lastMissedStartReconcileAt < 10_000) return;
  lastMissedStartReconcileAt = now;
  void reconcile();
}
function flushEventBufferIfIdle(): void {
  if (bufferDepth > 0 || inflight.size > 0 || !eventBuffer) return;
  const buffered = eventBuffer;
  eventBuffer = null;
  for (const ev of buffered) {
    if (ev.type === 'task_heartbeat') applyHeartbeat(ev);
    else applyEvent(ev);
  }
}
function scheduleReconcileRetry(scope: string, sessionId?: string): void {
  if (retryScheduled.has(scope)) return;
  retryScheduled.add(scope);
  window.setTimeout(() => {
    retryScheduled.delete(scope);
    void reconcile(sessionId);
  }, 5000);
}

/** 已处理事件去重（双订阅/重连重放都只算一次）；有界，防长期运行的无界增长 */
const seen = new Set<string>();
const seenOrder: string[] = [];
const SEEN_MAX = 512;

/** 疑似失联判定阈值 = 心跳间隔 × 容忍拍数。
 *  间隔改由事件下发的 heartbeat_interval_s 决定(start/心跳/current 均带, 后端配置唯一真源),
 *  前端据实校正并随配置热更即时生效; 事件未带时回落代码缺省 20s(与后端 _heartbeat_interval 一致)。
 *  连续 STALE_CYCLES(=3) 拍未收到心跳才判疑似失联(拍数单源 bgTaskState, 与新鲜度迟滞分母共用), 避免单拍丢失/网络抖动误报。 */
export const DEFAULT_HEARTBEAT_INTERVAL_S = 20; // 2026-12-11 小许 - 导出供 BgTaskIcon 复用(仅导出, 值/逻辑不变) - 小许-2026-12-11
/** 终态项在 store 的保留窗(ms): 覆盖图标 holding 窗(15s)与 aria 播报; 窗外由对账清理, 防 byKey 无界增长 — 小欧 2026-12-11 会审订正(原注 8s 淡出已随图标三阶段改版失效) */
const TERMINAL_RETENTION_MS = 60_000;

/** 校验事件下发的心跳间隔: 仅接受正的有限数值, 非法值视为未带(回落缺省) */
const parseIntervalS = (v: unknown): number | undefined =>
  typeof v === 'number' && Number.isFinite(v) && v > 0 ? v : undefined;

const isTerminal = (state: string): boolean => BG_TERMINAL.has(state);

/** 运行期 payload 单一解包口(心跳/终态采样/拉取三路共用): 载荷恒为 {runtime?, result?, secondary?},
 *  非对象或 null 表示本拍无新采样, 不动遥测绝不冲掉已累积值; 槽内值为条目表, 逻辑读取一律取 value。
 *  delegate 一级 runtime=status+llm_call_count, 二级三键/artifacts 从 secondary.runtime/result 承接(缺失项保留旧值不臆造) — 小欧-2026-12-20 */
function applyRuntimePayload(next: BgTaskView, payload: unknown): void {
  if (payload == null || typeof payload !== 'object') return;
  const wrapper = payload as {
    runtime?: unknown;
    result?: unknown;
    secondary?: { runtime?: unknown; result?: unknown } | null;
    tertiary?: { runtime?: unknown; result?: unknown } | null;
  };
  if (wrapper.result != null && typeof wrapper.result === 'object')
    next.result = wrapper.result as BgTaskEntries;
  // 二级主槽: runtime 每拍覆盖、result 仅终态; 条目整表另存, 供行名优先取用
  const sec = wrapper.secondary;
  if (sec != null && typeof sec === 'object') {
    const secRuntime =
      sec.runtime != null && typeof sec.runtime === 'object'
        ? (sec.runtime as BgTaskEntries)
        : null;
    const secResult =
      sec.result != null && typeof sec.result === 'object'
        ? (sec.result as BgTaskEntries)
        : null;
    if (secRuntime || secResult)
      next.secondaryPayload = {
        ...(next.secondaryPayload ?? {}),
        ...(secRuntime ?? {}),
        ...(secResult ?? {}),
      };
    // 空条目表=语义缺席(终态帧可带 secondary.result={}): 不触发契约对账与误告警 — 小欧-2026-12-21
    if (secRuntime && Object.keys(secRuntime).length)
      checkSecondaryRuntime(next.kind, secRuntime);
    if (secResult && Object.keys(secResult).length)
      checkSecondaryResult(next.kind, secResult);
    if (next.kind === 'delegate') {
      if (secRuntime) {
        const toolCalls = entryValue(secRuntime, 'tool_calls');
        if (typeof toolCalls === 'number') next.toolCalls = toolCalls;
        const toolChain = entryValue(secRuntime, 'tool_chain');
        if (Array.isArray(toolChain))
          next.toolChain = toolChain.filter(
            (t): t is string => typeof t === 'string'
          );
        // current缺键保留旧值; 条目在而value为null时整项置null(合法null仅首步前, 北京老陈裁定合原口径) — 小欧-2026-12-20
        const cur = secRuntime.current?.value;
        if (cur != null && typeof cur === 'object') {
          const c = cur as {
            type?: unknown;
            tool?: unknown;
            summary?: unknown;
          };
          next.delegateCurrent = {
            type: typeof c.type === 'string' ? c.type : '',
            tool: typeof c.tool === 'string' ? c.tool : '',
            summary: typeof c.summary === 'string' ? c.summary : '',
          };
        } else if (cur === null) {
          next.delegateCurrent = null;
        }
      }
      if (secResult) {
        const artifacts = entryValue(secResult, 'artifacts');
        if (Array.isArray(artifacts))
          next.artifacts = artifacts.filter(
            (t): t is string => typeof t === 'string'
          );
      }
    }
  }
  // 三级主槽: runtime每拍进度/最新步、result终态小结定稿; ref只随started/快照(见applyEvent/reconcile) — 小欧-2026-12-21
  const ter = wrapper.tertiary;
  if (ter != null && typeof ter === 'object') {
    const terRuntime =
      ter.runtime != null && typeof ter.runtime === 'object'
        ? (ter.runtime as BgTaskEntries)
        : null;
    const terResult =
      ter.result != null && typeof ter.result === 'object'
        ? (ter.result as BgTaskEntries)
        : null;
    // 空条目表=语义缺席(无采样取消收敛的终态帧带 tertiary.result={}): 不误报缺必键 — 小欧-2026-12-21
    if (terRuntime && Object.keys(terRuntime).length)
      checkTertiaryRuntime(next.kind, terRuntime);
    if (terResult && Object.keys(terResult).length)
      checkTertiaryResult(next.kind, terResult);
    if (next.kind === 'delegate') {
      if (terRuntime) {
        const sc = entryValue(terRuntime, 'step_count');
        if (typeof sc === 'number') next.tertiaryStepCount = sc;
        const latest = terRuntime.latest_step?.value;
        if (latest != null && typeof latest === 'object') {
          const l = latest as {
            step?: unknown;
            type?: unknown;
            tool?: unknown;
            summary?: unknown;
          };
          next.tertiaryLatestStep = {
            step: typeof l.step === 'number' ? l.step : 0,
            type: typeof l.type === 'string' ? l.type : '',
            tool: typeof l.tool === 'string' ? l.tool : '',
            summary: typeof l.summary === 'string' ? l.summary : '',
          };
        } else if (latest === null) {
          next.tertiaryLatestStep = null;
        }
      }
      if (terResult) {
        const sc = entryValue(terResult, 'step_count');
        if (typeof sc === 'number') next.tertiaryStepCount = sc;
        const fs = entryValue(terResult, 'final_summary');
        if (typeof fs === 'string' && fs) next.tertiaryFinalSummary = fs;
      }
    }
  }
  const rt = wrapper.runtime;
  if (rt == null || typeof rt !== 'object') return;
  const entries = rt as BgTaskEntries;
  next.runtimePayload = entries;
  checkRuntimePayload(next.kind, entries);
  if (next.kind === 'shell') {
    // shell 退出码同口径承接: 运行期恒 null 不覆盖, 终态真值落视图供浮层失败文案
    const ec = entryValue(entries, 'exit_code');
    if (typeof ec === 'number') next.exitCode = ec;
    else if (ec === null && next.exitCode == null) next.exitCode = null;
    return;
  }
  if (next.kind !== 'delegate') return;
  const status = entryValue(entries, 'status');
  if (typeof status === 'string') next.delegateStatus = status;
  // LLM轮数归一级runtime承接(base行用; 二级runtime只剩三键) — 小欧-2026-12-20
  const llmCount = entryValue(entries, 'llm_call_count');
  if (typeof llmCount === 'number') next.llmCallCount = llmCount;
}

const sameViews = (a: BgTaskView[], b: BgTaskView[]): boolean =>
  a.length === b.length &&
  a.every(
    (v, i) =>
      v.taskKey === b[i].taskKey &&
      v.kind === b[i].kind &&
      v.state === b[i].state &&
      entriesEqual(v.label, b[i].label) &&
      v.startedAt === b[i].startedAt &&
      v.sessionId === b[i].sessionId &&
      v.ownerTaskId === b[i].ownerTaskId &&
      v.reason === b[i].reason &&
      entriesEqual(v.result, b[i].result) &&
      v.finishedAt === b[i].finishedAt &&
      v.llmCallCount === b[i].llmCallCount &&
      v.toolChain === b[i].toolChain &&
      v.artifacts === b[i].artifacts &&
      v.toolCalls === b[i].toolCalls &&
      v.delegateStatus === b[i].delegateStatus &&
      entriesEqual(v.secondaryPayload, b[i].secondaryPayload) &&
      v.tertiaryRef?.provider === b[i].tertiaryRef?.provider &&
      v.tertiaryRef?.id === b[i].tertiaryRef?.id &&
      v.tertiaryStepCount === b[i].tertiaryStepCount &&
      v.tertiaryLatestStep?.step === b[i].tertiaryLatestStep?.step &&
      v.tertiaryLatestStep?.type === b[i].tertiaryLatestStep?.type &&
      v.tertiaryLatestStep?.tool === b[i].tertiaryLatestStep?.tool &&
      v.tertiaryLatestStep?.summary === b[i].tertiaryLatestStep?.summary &&
      v.tertiaryFinalSummary === b[i].tertiaryFinalSummary &&
      v.delegateCurrent?.type === b[i].delegateCurrent?.type &&
      v.delegateCurrent?.tool === b[i].delegateCurrent?.tool &&
      v.delegateCurrent?.summary === b[i].delegateCurrent?.summary &&
      v.hbSeq === b[i].hbSeq &&
      v.exitCode === b[i].exitCode &&
      v.elapsedS === b[i].elapsedS &&
      v.elapsedAt === b[i].elapsedAt &&
      v.heartbeatIntervalS === b[i].heartbeatIntervalS &&
      v.stale === b[i].stale
  );

/** 活跃视图 = 非终态项；终态视图同步构建。通知条件 = 活跃变化 || 终态变化(sameViews 双判):
 *  终态项增删(保留窗清理/对账重建)不改变活跃集合, 原实现被 sameViews(current) 短路吞掉通知,
 *  useTerminalTasks/useBgTaskByKey 订阅者拿不到重取信号(终态图标滞留、淡出退场失效) — 小欧-2026-12-17 */
function recompute(): void {
  const nextActive = [...byKey.values()]
    .filter((v) => !isTerminal(v.state))
    .sort((a, b) =>
      a.startedAt === b.startedAt ? 0 : a.startedAt < b.startedAt ? 1 : -1
    );
  const nextTerminal = [...byKey.values()].filter((v) => isTerminal(v.state));
  const activeChanged = !sameViews(current, nextActive);
  const terminalChanged = !sameViews(terminalCache ?? EMPTY, nextTerminal);
  if (activeChanged) current = nextActive;
  if (terminalChanged) terminalCache = nextTerminal;
  if (activeChanged || terminalChanged) listeners.forEach((fn) => fn());
}

function remember(id: string): boolean {
  if (seen.has(id)) return false;
  seen.add(id);
  seenOrder.push(id);
  if (seenOrder.length > SEEN_MAX) {
    const old = seenOrder.shift();
    if (old) seen.delete(old);
  }
  return true;
}

/** 事件增量（幂等）。非后台任务事件一律忽略；kind 缺失按 chat 处理（旧信封兜底）。
 *  更新一律替换对象(不原地改值) —— 单条订阅靠引用变化触发重渲。 */
export function applyEvent(ev: LifecycleEvent): void {
  if (eventBuffer) {
    eventBuffer.push(ev); // 对账在途: 先缓冲后重放(去重在重放时统一做), 防清表吞窗口期增量 — 小欧 2026-12-11
    return;
  }
  if (
    ev.type !== 'task_started' &&
    ev.type !== 'task_status_changed' &&
    ev.type !== 'task_ended'
  ) {
    return;
  }
  const d = ev.data as {
    task_id?: unknown;
    kind?: unknown;
    state?: unknown;
    started_at_iso?: unknown;
    owner_task_id?: unknown;
    reason?: unknown;
    finished_at_iso?: unknown;
    heartbeat_interval_s?: unknown;
    payload?: unknown;
  };
  const taskId = typeof d.task_id === 'string' ? d.task_id : '';
  const kind = d.kind === 'shell' || d.kind === 'delegate' ? d.kind : null;
  if (!taskId) return;
  if (kind === null) {
    // 未知 kind 不静默消失: 记 warn 留痕(新 kind 漏登记前端时可定位), 但不建视图 — 小欧-2026-12-13
    console.warn(
      `[bgTasksStore] 未知 kind 事件已忽略 type=${ev.type} kind=${String(d.kind)} task_id=${taskId}`
    );
    return;
  }
  const taskKey = taskKeyOf(kind, taskId);
  if (!remember(`${taskKey}:${ev.event_id}`)) return;

  // 状态一律取后端事实: 开始/状态变化/结束三类事件都带 state, 前端不再用默认值"猜"。
  // 开始事件缺 state 属契约违约, 不凭空造视图; 其余事件缺则沿用台账旧值(不乱写)。
  const incomingState = typeof d.state === 'string' ? d.state : null;
  const existing = byKey.get(taskKey);
  if (ev.type === 'task_started') {
    if (incomingState === null) return;
    // 重复 started(重放/重注册)绝不冲掉已有视图遥测: 已有台账直接忽略本帧 — 小欧-2026-12-13
    if (existing) return;
    const payload = (d.payload ?? {}) as {
      label?: unknown;
      tertiary?: { ref?: { provider?: unknown; id?: unknown } } | null;
    };
    const label = labelEntries(payload.label);
    // 三级定位符只随started出生下发: 双非空str才承接(机读身份, 缺失不臆造) — 小欧-2026-12-21
    const terRefRaw = payload.tertiary?.ref;
    const tertiaryRef =
      terRefRaw != null &&
      typeof terRefRaw.provider === 'string' &&
      terRefRaw.provider &&
      typeof terRefRaw.id === 'string' &&
      terRefRaw.id
        ? { provider: terRefRaw.provider, id: terRefRaw.id }
        : undefined;
    byKey.set(taskKey, {
      taskKey,
      kind,
      state: incomingState,
      label,
      startedAt: typeof d.started_at_iso === 'string' ? d.started_at_iso : '',
      sessionId: ev.session_id,
      ownerTaskId: typeof d.owner_task_id === 'string' ? d.owner_task_id : null,
      reason: '',
      result: {},
      finishedAt: null,
      heartbeatIntervalS: parseIntervalS(d.heartbeat_interval_s),
      tertiaryRef,
    });
  } else if (existing) {
    const next: BgTaskView = {
      ...existing,
      state: incomingState ?? existing.state,
    };
    if (ev.type === 'task_ended') {
      if (typeof d.reason === 'string') next.reason = d.reason;
      if (typeof d.finished_at_iso === 'string' && d.finished_at_iso)
        next.finishedAt = d.finished_at_iso;
      else if (!next.finishedAt) next.finishedAt = new Date().toISOString(); // 终态缺时间戳时以当前时刻补戳: 清理判据恒有限, 不永久驻留 — 小欧-2026-12-13
      // 终态载荷 {runtime?, result?} 走共用解包口: result 条目落视图, runtime 回填最终采样;
      //   runtime 为 null/缺失仅表示本拍无终态采样, 保留心跳累积遥测绝不冲掉(与心跳同口径, 三路共用解包口) — 小欧-2026-12-13
      applyRuntimePayload(next, d.payload);
    }
    byKey.set(taskKey, next);
  } else {
    // 图标只在 task_started 诞生(开始态是静态锚点)。status_changed/ended 落到未知任务,
    //   说明 task_started 在允许丢的事件通道里被丢了: 此处绝不新建占位——否则凭空冒出一个
    //   无 label 的幽灵图标, 违背"只改状态、不新建"。同时把未知事件视为 started 丢失信号
    //   立即触发对账(10s 节流), 台账尽快补齐, 不等 60s 周期兜底 — 小欧-2026-12-17
    reconcileForMissedStart();
    return;
  }
  recompute();
}

/** 心跳增量：只更新运行期字段，不新建视图（图标由 task_started 诞生）。
 *  双订阅会各调一次，按 (taskKey, hb_seq) 去重——心跳 event_id 恒为 0(不入库不占游标)，
 *  不能用 event_id 去重否则只认第一拍；收到新鲜心跳即清 stale。
 *  开始事件若丢 → 绝不凭空造图标，由生命周期 Journal 回放/快照对账补齐。 */
export function applyHeartbeat(ev: LifecycleEvent): void {
  if (eventBuffer) {
    eventBuffer.push(ev); // 对账在途缓冲同 applyEvent(重放时 lastBeatAt 取重放时刻, 不误判失联) — 小欧 2026-12-11
    return;
  }
  if (ev.type !== 'task_heartbeat') return;
  const d = ev.data as {
    task_id?: unknown;
    kind?: unknown;
    state?: unknown;
    hb_seq?: unknown;
    elapsed_s?: unknown;
    payload?: unknown;
    heartbeat_interval_s?: unknown;
  };
  const taskId = typeof d.task_id === 'string' ? d.task_id : '';
  const kindRaw = typeof d.kind === 'string' ? d.kind : '';
  if (!taskId || !kindRaw) return;
  const taskKey = taskKeyOf(kindRaw, taskId);
  // 心跳 event_id 恒为 0(可再生不入库), 去重必须用 hb_seq; 缺 hb_seq 视为契约违约不消费
  // chat 心跳后端已停发(R1), 此处不再设 chat 显式丢弃分支: chat 无对应视图, 下方 existing 落空自然返回
  const hbSeq = typeof d.hb_seq === 'number' ? d.hb_seq : null;
  if (hbSeq === null || !remember(`${taskKey}:hb:${hbSeq}`)) return;
  const existing = byKey.get(taskKey);
  if (!existing) {
    // shell/delegate 心跳落到未知任务 = started 丢失信号: 立即对账补齐(10s 节流), 图标尽快诞生 — 小欧-2026-12-17
    if (kindRaw === 'shell' || kindRaw === 'delegate')
      reconcileForMissedStart();
    return;
  }
  // 单调守卫: 迟到/乱序旧拍(hb_seq 不增)不回退遥测; 终态视图不再消费心跳 — 小欧-2026-12-13
  if (isTerminal(existing.state)) return;
  if (existing.hbSeq != null && hbSeq <= existing.hbSeq) return;
  const next: BgTaskView = {
    ...existing,
    state: typeof d.state === 'string' ? d.state : existing.state,
    hbSeq: typeof d.hb_seq === 'number' ? d.hb_seq : existing.hbSeq,
    elapsedS: typeof d.elapsed_s === 'number' ? d.elapsed_s : existing.elapsedS,
    elapsedAt:
      typeof d.elapsed_s === 'number' ? Date.now() : existing.elapsedAt,
    heartbeatIntervalS:
      parseIntervalS(d.heartbeat_interval_s) ?? existing.heartbeatIntervalS,
    stale: false,
    lastBeatAt: Date.now(),
  };
  // payload 为 null/缺失仅表示本拍无新采样, 保留已累积遥测不冲掉(与终态/拉取同口径, 共用解包口) — 小欧-2026-12-13
  applyRuntimePayload(next, d.payload);
  byKey.set(taskKey, next);
  recompute();
}

/** 浮层打开瞬间拉一次 /current 补新鲜帧(场景一): 只对 shell/delegate 非终态视图,
 *  只合并 state/elapsedS/heartbeatIntervalS/payload(经共用解包口), 不整份替换视图
 *  (data 无 label/startedAt/result, 整替必丢); hbSeq 水位: 拉取发起后若有新心跳到达,
 *  迟到响应丢弃防旧盖新; 关闭浮层不取消在途请求, 响应回来仍回写 store 供下次打开/图标用;
 *  失败静默降级保留旧遥测(打开期间靠心跳续刷), 不弹 toast(_silent 已置)。 — 小欧-2026-12-13 */
export function refreshCurrent(taskKey: string): Promise<void> {
  const sep = taskKey.indexOf(':');
  const kind = sep > 0 ? taskKey.slice(0, sep) : '';
  if (kind !== 'shell' && kind !== 'delegate') return Promise.resolve();
  const running = currentInflight.get(taskKey);
  if (running) return running;
  const atStart = byKey.get(taskKey);
  if (!atStart || isTerminal(atStart.state)) return Promise.resolve();
  const startHbSeq = atStart.hbSeq ?? null;
  const localId = taskKey.slice(sep + 1);
  const task = Promise.resolve()
    .then(() => bgTaskApi.getBgTaskCurrent(taskKey))
    .then((r) => {
      if (!r?.success || r.data == null) return;
      const data = r.data;
      if (data.task_id !== localId || data.kind !== kind) return;
      const cur = byKey.get(taskKey);
      if (!cur || isTerminal(cur.state)) return;
      if (cur.sessionId && data.session_id && data.session_id !== cur.sessionId)
        return;
      if (startHbSeq !== null && (cur.hbSeq ?? null) !== startHbSeq) return;
      if (startHbSeq === null && cur.hbSeq != null) return;
      const next: BgTaskView = {
        ...cur,
        state:
          typeof data.state === 'string' && data.state ? data.state : cur.state,
        elapsedS:
          typeof data.elapsed_s === 'number' ? data.elapsed_s : cur.elapsedS,
        elapsedAt:
          typeof data.elapsed_s === 'number' ? Date.now() : cur.elapsedAt,
        heartbeatIntervalS:
          parseIntervalS(data.heartbeat_interval_s) ?? cur.heartbeatIntervalS,
        // 新鲜帧四补: 后端能应答 /current 即存活证明, 刷新失联计时并清 stale(水位无 hb_seq 不推进, 仅时间戳) — 小欧-2026-12-13
        lastBeatAt: Date.now(),
        stale: false,
      };
      applyRuntimePayload(next, data.payload);
      byKey.set(taskKey, next);
      recompute();
    })
    .catch(() => {
      // 静默降级: 保留旧遥测, 打开期间心跳续刷; 不重试不告警(浮层下次打开再拉) — 小欧-2026-12-13
    })
    .finally(() => {
      currentInflight.delete(taskKey);
    });
  currentInflight.set(taskKey, task);
  return task;
}

/** 有效失联唯一口径: store 标记 stale 且非终态、非暂停(暂停任务无心跳, 不算失联) — 小欧 2026-12-12 */
export function isEffectiveStale(state: string, stale?: boolean): boolean {
  return stale === true && state !== 'paused' && !isTerminal(state);
}

/** 终态保留窗清理(唯一口径): 删除 finishedAt 超窗或不可用的终态项, 返回是否删过。
 *  reconcile 落地后与 sweepStale 巡检共用, 保留窗到期最迟 5s 内收敛(不再等 60s 周期对账) — 小欧-2026-12-17 */
function purgeExpiredTerminal(): boolean {
  const cutoff = Date.now() - TERMINAL_RETENTION_MS;
  let removed = false;
  for (const [k, v] of byKey) {
    if (!isTerminal(v.state)) continue;
    const end = v.finishedAt ? Date.parse(v.finishedAt) : NaN;
    // 无有限时间戳的终态项直接删(重建/事件路径均已补戳, 此处仅兜不可用项防永久驻留) — 小欧-2026-12-11
    if (!Number.isFinite(end) || end < cutoff) {
      byKey.delete(k);
      removed = true;
    }
  }
  return removed;
}

/** 失联 sweep（壳层定时驱动）：通道健康时，运行中且超过 K 拍无心跳 → stale；
 *  通道断时清所有 stale（不误标），真相交给重连对账。
 *  失联计时锚点 = lastBeatAt ?? startedAt(与 BgTaskIcon 新鲜度同口径): 从未收到首拍心跳的
 *  任务不再被视为"恒新鲜"——started 后超过 K 拍间隔同样判失联, 进程崩溃丢 ended 的场景最长 K拍×间隔内可被察觉 — 小欧-2026-12-17 */
export function sweepStale(): void {
  const healthy = isChannelHealthy();
  const now = Date.now();
  let changed = false;
  for (const [k, v] of byKey) {
    if (isTerminal(v.state)) continue;
    let stale = false;
    // 暂停任务无心跳, 不算失联, 同时清掉暂停前遗留的 stale — 小欧 2026-12-12
    if (v.state !== 'paused' && healthy) {
      const anchor =
        v.lastBeatAt ?? (v.startedAt ? Date.parse(v.startedAt) : NaN);
      if (Number.isFinite(anchor)) {
        const intervalS = v.heartbeatIntervalS ?? DEFAULT_HEARTBEAT_INTERVAL_S;
        stale = now - anchor > STALE_CYCLES * intervalS * 1000;
      }
    }
    if (stale !== !!v.stale) {
      byKey.set(k, { ...v, stale });
      changed = true;
    }
  }
  // 终态保留窗到点即刻清理(5s 精度), 图标淡出退场由工具栏承接, 不再等 60s 周期对账 — 小欧-2026-12-17
  if (purgeExpiredTerminal()) changed = true;
  if (changed) recompute();
  // 周期自愈对账(统一兜底): 溢出丢帧/started 丢失/快照失败在 60s 内由下一次周期快照收口, 不必等终态或重连 — 小欧 2026-12-11
  if (now - lastReconcileAt > PERIODIC_RECONCILE_MS) {
    lastReconcileAt = now;
    void reconcile();
  }
}

/**
 * 快照对账（按范围整体替换，不是累加）。
 * 传 sessionId 时只替换该会话范围（其他会话的增量项保留），不传则全量替换。
 * 单飞按会话分槽：不同会话并发对账互不吞并。
 * 替换时保留旧项二级(二级随心跳帧/终态帧与 /current 给, 快照没有)与运行期遥测；
 * 对账在途的增量事件先缓冲、落地后重放，不被清表吞掉 — 小欧 2026-12-11
 */
export function reconcile(sessionId?: string): Promise<void> {
  const scope = sessionId ?? '';
  const running = inflight.get(scope);
  if (running) return running;
  lastReconcileAt = Date.now();
  if (!eventBuffer) eventBuffer = [];
  bufferDepth += 1; // 在途事件先缓冲, 快照落地后重放(多槽并发计数深度, 全部收口才冲刷) — 小欧 2026-12-11
  // 先 Promise.resolve().then 再调取数: 同步抛错也走 catch/finally(缓冲深度必回收, 不会把后续增量永久关在缓冲里) — 小欧 2026-12-11
  const task = Promise.resolve()
    .then(() => bgTaskApi.getBgTasks(sessionId, true))
    .then((r) => {
      // 清表前先验形状: success=false 或 data.items 非数组或 count 与 items 长度不一致一律按失败抛错走保留增量(不当真空快照清台账) — 小欧 2026-12-11
      if (
        !r?.success ||
        !Array.isArray(r.data?.items) ||
        r.data.count !== r.data.items.length
      ) {
        throw new Error(
          '[bgTasks] 快照响应形状不合法, 已拒绝应用(保留现有增量)'
        );
      }
      // 先按内部复合键留存旧项二级(二级随帧与 /current 给, 快照没有), 再清会话范围;
      // 若先清后读, 旧项已被删除, 重连后浮层二级必丢。
      // 同批留存旧视图全量: 重建时保遥测(hbSeq/elapsed/payload/心跳间隔)并以落地时刻补 lastBeatAt, 防重连后巡检空窗 — 小欧 2026-12-11
      const oldViews = new Map(byKey);
      const oldLevel2 = new Map<
        string,
        Pick<
          BgTaskView,
          | 'llmCallCount'
          | 'toolChain'
          | 'artifacts'
          | 'toolCalls'
          | 'delegateCurrent'
          | 'delegateStatus'
          | 'secondaryPayload'
          | 'tertiaryRef'
          | 'tertiaryStepCount'
          | 'tertiaryLatestStep'
          | 'tertiaryFinalSummary'
        >
      >();
      for (const [k, v] of byKey) {
        if (sessionId === undefined || v.sessionId === sessionId) {
          oldLevel2.set(k, {
            llmCallCount: v.llmCallCount,
            toolChain: v.toolChain,
            artifacts: v.artifacts,
            toolCalls: v.toolCalls,
            delegateCurrent: v.delegateCurrent,
            delegateStatus: v.delegateStatus,
            secondaryPayload: v.secondaryPayload,
            tertiaryRef: v.tertiaryRef,
            tertiaryStepCount: v.tertiaryStepCount,
            tertiaryLatestStep: v.tertiaryLatestStep,
            tertiaryFinalSummary: v.tertiaryFinalSummary,
          });
        }
      }
      if (!sessionId) {
        byKey.clear();
      } else {
        for (const [k, v] of byKey) {
          if (v.sessionId === sessionId) byKey.delete(k);
        }
      }
      for (const it of (r.data?.items ?? []) as BgTaskItem[]) {
        if (it.kind !== 'shell' && it.kind !== 'delegate') continue;
        checkTaskItem(it);
        const key = taskKeyOf(it.kind, it.task_id);
        const old = oldLevel2.get(key);
        const oldView = oldViews.get(key);
        // 快照只投影二级 result(artifacts): 断线重建时作产出物兜底真源, 有旧视图仍以旧值优先
        const snapArtifactsRaw = it.secondary?.result
          ? entryValue(it.secondary.result, 'artifacts')
          : undefined;
        const snapArtifacts = Array.isArray(snapArtifactsRaw)
          ? snapArtifactsRaw.filter((t): t is string => typeof t === 'string')
          : undefined;
        // 快照只投影三级 ref: 旧视图无 ref 时由快照补齐(弹窗入口兜底), 双非空str才认 — 小欧-2026-12-21
        const snapRefRaw = it.tertiary?.ref;
        const snapRef =
          snapRefRaw != null &&
          typeof snapRefRaw.provider === 'string' &&
          snapRefRaw.provider &&
          typeof snapRefRaw.id === 'string' &&
          snapRefRaw.id
            ? { provider: snapRefRaw.provider, id: snapRefRaw.id }
            : undefined;
        byKey.set(key, {
          taskKey: key,
          kind: it.kind,
          state: it.state,
          label: labelEntries(it.label),
          startedAt: it.started_at_iso ?? '',
          sessionId: it.session_id ?? null,
          ownerTaskId: it.owner_task_id ?? null,
          reason: it.reason ?? '',
          result: it.result ?? {},
          // 终态缺 finished_at_iso 时以重建时刻补戳(保留窗从此刻起算, 不按开始时间提前删, 也不永久驻留) — 小欧 2026-12-11
          finishedAt:
            it.finished_at_iso ??
            oldView?.finishedAt ??
            (isTerminal(it.state) ? new Date().toISOString() : null),
          llmCallCount: old?.llmCallCount,
          toolChain: old?.toolChain,
          artifacts: old?.artifacts ?? snapArtifacts,
          toolCalls: old?.toolCalls,
          delegateCurrent: old?.delegateCurrent,
          delegateStatus: old?.delegateStatus,
          secondaryPayload:
            old?.secondaryPayload ?? it.secondary?.result ?? undefined,
          tertiaryRef: old?.tertiaryRef ?? snapRef,
          tertiaryStepCount: old?.tertiaryStepCount,
          tertiaryLatestStep: old?.tertiaryLatestStep,
          tertiaryFinalSummary: old?.tertiaryFinalSummary,
          hbSeq: oldView?.hbSeq,
          exitCode: oldView?.exitCode,
          elapsedS: oldView?.elapsedS,
          elapsedAt: oldView?.elapsedAt,
          runtimePayload: oldView?.runtimePayload,
          heartbeatIntervalS: oldView?.heartbeatIntervalS,
          stale: oldView?.stale,
          // 无旧视图不补今刻 lastBeatAt: 从未收到心跳的任务保持 undefined,
          // sweep 以 startedAt 为锚参与失联判定(不冒充存活也不永久免检) — 小欧-2026-12-17
          lastBeatAt: oldView?.lastBeatAt,
        });
      }
      // 终态保留窗清理(公用口径, 与 sweepStale 同源): 窗外终态项删除, 窗内保留(保图标/aria/淡出);
      // 语义与 2026-12-08 保留窗整改一致, 抽公用消双份 — 小欧-2026-12-17
      purgeExpiredTerminal();
      recompute();
    })
    .catch((e) => {
      console.warn('[bgTasks] 快照对账失败(保留增量):', e);
      scheduleReconcileRetry(scope, sessionId); // 失败不只告警: 5s 后单次重试(周期对账再兜底) — 小欧 2026-12-11
    })
    .finally(() => {
      inflight.delete(scope);
      bufferDepth -= 1;
      flushEventBufferIfIdle();
    });
  inflight.set(scope, task);
  return task;
}

const subscribe = (fn: () => void): (() => void) => {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
};

const read = (): BgTaskView[] => current;

/** 胶囊消费口：当前活跃后台任务（终态即时移出，计数 -1） */
export function useBgTasks(): BgTaskView[] {
  return useSyncExternalStore(subscribe, read, read);
}

/** 单条订阅口（含终态项）—— 工具行/浮层按 taskKey 消费,
 *  getSnapshot 做 Map 查找返回稳定引用; applyEvent 替换对象保证引用变化可判。 */
export function useBgTaskByKey(taskKey: string): BgTaskView | null {
  const getSnapshot = (): BgTaskView | null => byKey.get(taskKey) ?? null;
  return useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
}

/** 终态项消费口（非活动态灰化图标用, 只读）——
 *  快照由 recompute 即时构建并随"终态变化"通知刷新(保留窗外项由 purgeExpiredTerminal 清理) — 小欧-2026-12-17 */
let terminalCache: BgTaskView[] | null = null;
export function useTerminalTasks(): BgTaskView[] {
  const getSnapshot = (): BgTaskView[] => terminalCache ?? EMPTY;
  return useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
}

export const bgTasksStore = {
  applyEvent,
  applyHeartbeat,
  refreshCurrent,
  sweepStale,
  reconcile,
  useBgTasks,
  useBgTaskByKey,
  useTerminalTasks,
};
