/**
 * sessionEventsStore — 全局生命周期事件流（SSE，全局仅 1 条连接）— 商量 2026-11-24
 *
 * 职责：订阅后端 GET /chat/events，接收"变更信封"（任务起停 / 状态变更 / HITL 待处理），
 *   驱动前端即时接流，替代 ChatPage 查库轮询发现"续跑新任务"。
 *
 * 与 chatStreamTransport 的分工（不可合并）：
 *   本文件        = 生命周期事件：不可再生者(task 起停/状态/HITL)已落库, 凭全局 id **精确续传、不丢**；
 *   chatStream*   = 任务内容：seq + Journal + after_seq 续传，不许丢。
 *   可靠性模型 = 落库为真源 + 断点续传（断线/重启后按 lastEventId 回放补齐）；
 *   重连对账保留为额外兜底, 不再是唯一可靠性来源。
 *   游标经 sessionStorage 持久化(刷新不丢); 无游标首连以 ready 帧 max_event_id 为历史丢弃界
 *   (id<=界的历史回放帧直接丢弃、不分发, 当前状态由 ready 后触发的对账快照负责),
 *   游标只在帧真正送达/明确丢弃后推进 — 小欧 2026-12-11
 *
 * 心跳(task_heartbeat)可再生、不入库, 后端给 event_id=0 不占游标, 故不推进续传游标。
 *
 * 编辑历史: 2026-11-24 商量 - 新建: 全局生命周期事件流 store, 订阅 SSE 信封 + 即时对账兜底
 * 编辑历史: 2026-12-04 小欧 - 新增 bg_shell_done: 后台完成无条件播报, 收到即触发对账
 * 编辑历史: 2026-12-05 小欧 - 事件统一: 删 bg_shell_done(后台终态并入 task_ended+kind),
 *   LifecycleEvent.data 增 kind(任务事件 chat|shell|delegate; HITL 为 question|confirm) — 小欧-2026-12-05
 * 编辑历史: 2026-12-11 小欧 - 游标诚实化三件套: ①lastEventId+discardUpTo 经 sessionStorage 持久化(刷新精确续传); ②ready 不再把游标播种到 maxId, 改记历史丢弃界(discardUpTo), 界内回放帧丢弃不分发、游标随送达推进, 断线中途不再跳帧; ③ready 到达即触发对账回调(首连/重连统一以快照收口当前状态, 历史事件不再逐帧消费防闪烁与对账风暴) — 小欧 2026-12-11
 * 编辑历史: 2026-12-11 小欧 - 水位源头去重: event_id<=已送达水位且非心跳的帧不再 emit(回放/实时重叠帧在源头拦掉, 下游消费者去重保留为二道防线); 活帧越过丢弃界时顺手清界并落盘 — 小欧 2026-12-11
 * 编辑历史: 2026-12-11 小欧 - epoch 纪元往返整套删除: 持久化连续 id 后 epoch 不参与任何判断(库重置归零由游标越界负责), 删存储字段/连接参数/ready 读取, 存储旧值多余 epoch 字段读时自然忽略 — 小欧 2026-12-11
 * 编辑历史: 2026-12-12 小欧 - 活帧水位落盘改至 emit 分发之后(与"送达后推进"承诺一致, 分发抛错时水位不落盘可重放) — 小欧-2026-12-12
 * 编辑历史: 2026-12-15 小欧 - 生命周期事件类型增 task_final_summary(终步摘要状态变更唤醒, 真源 chat_tasks.final_summary_status) — 小欧-2026-12-15
 */
import { API_BASE_URL, getAccessToken } from '@/services/api/client';
import { getDeviceId } from '@/services/deviceId';

/** 信封类型 —— 与后端 event_bus.py 的事件常量一一对应，改名须同步两端 */
export type LifecycleEventType =
  | 'ready'
  | 'ping'
  | 'task_started'
  | 'task_ended'
  | 'task_status_changed'
  | 'task_heartbeat'
  | 'task_final_summary'
  | 'hitl_pending'
  | 'hitl_settled';

export interface LifecycleEvent {
  event_id: number;
  type: LifecycleEventType;
  session_id: string | null;
  /** 任务事件: kind=chat|shell|delegate；HITL: kind=question|confirm */
  data: Record<string, unknown> & { kind?: string };
}

type Handler = (ev: LifecycleEvent) => void;

/** 后端心跳 20s；前端 45s 未收到任何帧即判"假死"（TCP 活着但不给数据）主动重连 */
const HEARTBEAT_TIMEOUT_MS = 45_000;
const WATCHDOG_TICK_MS = 5_000;
const RETRY_BASE_MS = 1_000;
const RETRY_MAX_MS = 15_000;
/** 建连后多久拿不到响应头视为失败（与 chatStreamTransport.HEADER_TIMEOUT 同量级但更短：
 *  事件流首帧应立刻到，不必等 AI 生成） */
const HEADER_TIMEOUT_MS = 15_000;

const handlers = new Set<Handler>();
/** 重连成功后的对账回调集合（接入方注册：拉权威快照比对锚点）。
 *  用集合而非单例：会话页与壳层可能各自需要不同粒度的对账，互不覆盖。 */
const reconcileHandlers = new Set<() => void>();

let controller: AbortController | null = null;
let running = false;
let attempt = 0;
/** 游标持久化键(sessionStorage): 刷新/重开页面后精确续传, 不因内存游标丢失整段重放 — 小欧 2026-12-11 */
const CURSOR_STORAGE_KEY = 'omni-lifecycle-cursor-v1';
interface StoredCursor {
  lastEventId: number;
  discardUpTo: number;
}
function loadStoredCursor(): StoredCursor {
  const fallback: StoredCursor = {
    lastEventId: 0,
    discardUpTo: 0,
  };
  try {
    if (typeof sessionStorage === 'undefined') return fallback;
    const raw = sessionStorage.getItem(CURSOR_STORAGE_KEY);
    if (!raw) return fallback;
    const p = JSON.parse(raw) as Partial<StoredCursor>;
    return {
      lastEventId:
        typeof p.lastEventId === 'number' && p.lastEventId > 0
          ? p.lastEventId
          : 0,
      discardUpTo:
        typeof p.discardUpTo === 'number' && p.discardUpTo > 0
          ? p.discardUpTo
          : 0,
    };
  } catch {
    return fallback;
  }
}
const _storedCursor = loadStoredCursor();
/** 已送达的最大 event_id（续传起点）；0 = 尚无已送达帧。只在帧真正分发/明确丢弃后推进并落盘,
 *  不再由 ready 一步播种到 maxId(那会让中途断线跳过未送达帧) — 小欧 2026-12-11 */
let lastEventId = _storedCursor.lastEventId;
/** 首连/库重置时的历史丢弃界: id<=此值的回放帧直接丢弃不分发(当前状态归对账快照), 随丢弃推进游标, 追上界即清除 */
let discardUpTo = _storedCursor.discardUpTo;
function persistCursor(): void {
  try {
    sessionStorage.setItem(
      CURSOR_STORAGE_KEY,
      JSON.stringify({ lastEventId, discardUpTo })
    );
  } catch {
    // sessionStorage 不可用(隐私模式等)仅内存游标, 功能降级为整段重放对账, 不抛
  }
}
/** 触发全部对账回调(ready/重连成功时以快照收口当前状态); 单个回调异常不影响其他 — 小欧 2026-12-11 */
function fireReconcileHandlers(): void {
  reconcileHandlers.forEach((fn) => {
    try {
      fn();
    } catch (e) {
      console.warn('[sessionEvents] 对账回调异常:', e);
    }
  });
}
let lastRecvAt = 0;
let watchdogTimer: number | null = null;
let retryTimer: number | null = null;
let headerTimer: number | null = null;

function authHeaders(): Record<string, string> {
  const token = getAccessToken();
  return {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    'X-Device-Id': getDeviceId(),
  };
}

function clearTimers(): void {
  if (watchdogTimer !== null) {
    window.clearInterval(watchdogTimer);
    watchdogTimer = null;
  }
  if (retryTimer !== null) {
    window.clearTimeout(retryTimer);
    retryTimer = null;
  }
  if (headerTimer !== null) {
    window.clearTimeout(headerTimer);
    headerTimer = null;
  }
}

function emit(ev: LifecycleEvent): void {
  handlers.forEach((h) => {
    try {
      h(ev);
    } catch (e) {
      // 单个消费者异常不得影响其他消费者与连接本身
      console.warn('[sessionEvents] handler 异常:', e);
    }
  });
}

function handleFrame(ev: LifecycleEvent): void {
  lastRecvAt = Date.now();
  if (ev.type === 'ready') {
    const maxId = Number(
      (ev.data as { max_event_id?: unknown }).max_event_id ?? 0
    );
    // id 持久化且跨重启连续: 正常保留 lastEventId 精确续传(不因进程重启清零、避免整段重放)。
    // 仅当手里游标越过后端最大 id(库被重置/清空)才归零, 否则下一次连接会跳过全部新事件。
    // 无游标(首连或库重置后)时不再把游标一步播种到 maxId(中途断线会跳过未送达帧), 改记历史丢弃界:
    // 界内回放帧直接丢弃不分发, 游标随每帧送达/丢弃诚实推进并落盘; 当前状态由下方对账快照负责。
    if (lastEventId > maxId) {
      lastEventId = 0;
      discardUpTo = maxId;
    } else if (lastEventId === 0) {
      discardUpTo = maxId;
    }
    persistCursor();
    fireReconcileHandlers(); // ready=连接就绪: 以快照为真源对账一次(首连/重连统一收口, 与下方丢弃界配合) — 小欧 2026-12-11
    return; // ready 不下发业务消费者
  }
  if (ev.type === 'ping') return; // 纯传输层保活
  // 历史丢弃界内回放帧: 不分发(快照已收口当前状态), lastEventId 仅内存推进、到界一次性落盘并清 discardUpTo;
  //   期间刷新因 discardUpTo 已随 ready 落盘仍会重新丢弃, 无副作用 — 小欧 2026-12-11
  if (ev.event_id > 0 && discardUpTo > 0 && ev.event_id <= discardUpTo) {
    if (ev.event_id > lastEventId) lastEventId = ev.event_id;
    if (lastEventId >= discardUpTo) {
      discardUpTo = 0;
      persistCursor();
    }
    return;
  }
  // 水位去重: 已送达水位以内的帧不重复分发(全序通道+服务端回放去重下, id<=水位必为重叠重发; 心跳 id=0 不受此限, 走 hb_seq 去重) — 小欧 2026-12-11
  if (ev.event_id > 0 && ev.event_id <= lastEventId) return;
  if (ev.event_id > lastEventId) {
    lastEventId = ev.event_id;
    if (discardUpTo > 0 && lastEventId >= discardUpTo) discardUpTo = 0; // 活帧越过丢弃界即追赶完成, 界值顺手清掉防陈旧界留存 — 小欧 2026-12-11
  }
  emit(ev); // 2026-12-12 小欧 - 先分发后落盘: 与"帧真正送达后推进"承诺一致, emit 抛错时水位不落盘可重放
  persistCursor();
}

/** 读流：按行拆 data: 帧（与 chatStreamTransport 的 processSSEData 同风格，但独立解析器：
 *  本流的 type 在 JSON 内而非 event: 行，故不复用其解析） */
async function pump(body: ReadableStream<Uint8Array>): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buf = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) {
      buf += decoder.decode();
      if (buf.trim()) {
        for (const line of buf.split('\n')) feedLine(line);
      }
      return;
    }
    buf += decoder.decode(value, { stream: true });
    const lines = buf.split('\n');
    buf = lines.pop() ?? '';
    for (const line of lines) feedLine(line);
  }
}

function feedLine(line: string): void {
  if (!line.startsWith('data:')) return;
  const raw = line.slice(5).trim();
  if (!raw) return;
  try {
    handleFrame(JSON.parse(raw) as LifecycleEvent);
  } catch {
    // 半帧/损坏帧丢弃即可（下一帧或对账会自愈）
  }
}

function scheduleReconnect(): void {
  if (!running) return;
  if (retryTimer !== null) return;
  attempt += 1;
  const delay = Math.min(RETRY_BASE_MS * 2 ** (attempt - 1), RETRY_MAX_MS);
  console.info(`[sessionEvents] ${delay}ms 后重连(第 ${attempt} 次)`);
  retryTimer = window.setTimeout(() => {
    retryTimer = null;
    void connect();
  }, delay);
}

async function connect(): Promise<void> {
  if (!running || controller) return;
  const ctl = new AbortController();
  controller = ctl;
  lastRecvAt = Date.now();

  const q = new URLSearchParams({ last_event_id: String(lastEventId) });

  headerTimer = window.setTimeout(() => {
    console.warn('[sessionEvents] 响应头超时，重连');
    ctl.abort();
  }, HEADER_TIMEOUT_MS);

  try {
    const res = await fetch(`${API_BASE_URL}/chat/events?${q.toString()}`, {
      signal: ctl.signal,
      headers: authHeaders(),
    });
    if (headerTimer !== null) {
      window.clearTimeout(headerTimer);
      headerTimer = null;
    }
    if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

    // 建连成功：重置退避计数并触发一次对账（补齐断线期间的事实，这是可靠性的真正来源）；
    // ready 帧到达时还会再触发一次, 两处由对账单飞去重 — 小欧 2026-12-11
    if (attempt > 0) {
      attempt = 0;
      fireReconcileHandlers();
    }
    await pump(res.body);
    // 正常 EOF（后端重启/网关 FIN）：不是"假死"，也要重连
    if (running) {
      console.info('[sessionEvents] 流结束，准备重连');
      controller = null;
      scheduleReconnect();
    }
  } catch (e) {
    if (headerTimer !== null) {
      window.clearTimeout(headerTimer);
      headerTimer = null;
    }
    if (!running) return;
    console.warn('[sessionEvents] 连接失败/中断:', e);
    controller = null;
    scheduleReconnect();
  }
}

/** 看门狗：超过 HEARTBEAT_TIMEOUT_MS 无任何帧即判假死，主动断开重连 */
function armWatchdog(): void {
  if (watchdogTimer !== null) return;
  watchdogTimer = window.setInterval(() => {
    if (!running) return;
    if (Date.now() - lastRecvAt > HEARTBEAT_TIMEOUT_MS) {
      console.warn('[sessionEvents] 心跳超时(假死)，主动重连');
      lastRecvAt = Date.now(); // 防止重连前重复触发
      controller?.abort();
      controller = null;
      scheduleReconnect();
    }
  }, WATCHDOG_TICK_MS);
}

/** 订阅信封；返回取消函数。首个订阅者启动连接，最后一个离开时关闭（引用计数） */
export function subscribeLifecycle(handler: Handler): () => void {
  handlers.add(handler);
  if (!running) {
    running = true;
    attempt = 0;
    armWatchdog();
    void connect();
  }
  return () => {
    handlers.delete(handler);
    if (handlers.size === 0) stopLifecycle();
  };
}

/** 注册重连对账回调（接入方：拉权威快照比对锚点，不一致则重新锚定）；返回注销函数 */
export function addReconcileHandler(fn: () => void): () => void {
  reconcileHandlers.add(fn);
  return () => {
    reconcileHandlers.delete(fn);
  };
}

/** 通道健康：仍在运行且最近超时窗口内收到过任何帧（含 ping）。
 *  失联判定的前置条件——通道断时不标任务失联，等重连对账。 */
export function isChannelHealthy(): boolean {
  return running && Date.now() - lastRecvAt <= HEARTBEAT_TIMEOUT_MS;
}

/** 页面从后台切回可见时调用：浏览器会节流后台定时器，切回后立即复核连接健康 */
export function pokeLifecycle(): void {
  if (!running) return;
  if (controller === null) {
    void connect();
    return;
  }
  if (Date.now() - lastRecvAt > HEARTBEAT_TIMEOUT_MS) {
    controller.abort();
    controller = null;
    scheduleReconnect();
  }
}

export function stopLifecycle(): void {
  running = false;
  attempt = 0;
  clearTimers();
  if (controller) {
    controller.abort();
    controller = null;
  }
}
