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
 *   对账后清理非本会话终态项(防 byKey 长期缓慢增长) — 小欧-2026-12-05
 * 编辑历史: 2026-12-06 小欧 - 字段名统一: applyEvent 读事件 state(原 status), 与 TaskRecord/快照同名;
 *   事件载荷已无 status, 不再做 status→state 转换
 */
import { useSyncExternalStore } from 'react';

import { bgTaskApi, type BgTaskItem } from '@/services/api/task.api';
import type { LifecycleEvent } from './sessionEventsStore';

/** 一条后台任务的前端口径视图（胶囊消费） */
export interface BgTaskView {
  taskKey: string;
  kind: 'shell' | 'delegate';
  state: string;
  label: string;
  startedAt: string;
  sessionId: string | null;
}

const TERMINAL = new Set(['completed', 'failed', 'cancelled']);
const EMPTY: BgTaskView[] = [];

const byKey = new Map<string, BgTaskView>();
let current: BgTaskView[] = EMPTY;
const listeners = new Set<() => void>();
/** 按会话分槽单飞: 不同会话的对账互不吞并（'' = 全量口） */
const inflight = new Map<string, Promise<void>>();

/** 已处理事件去重（双订阅/重连重放都只算一次）；有界，防长期运行的无界增长 */
const seen = new Set<string>();
const seenOrder: string[] = [];
const SEEN_MAX = 512;

const isTerminal = (state: string): boolean => TERMINAL.has(state);

const sameViews = (a: BgTaskView[], b: BgTaskView[]): boolean =>
  a.length === b.length &&
  a.every(
    (v, i) =>
      v.taskKey === b[i].taskKey &&
      v.kind === b[i].kind &&
      v.state === b[i].state &&
      v.label === b[i].label &&
      v.startedAt === b[i].startedAt &&
      v.sessionId === b[i].sessionId
  );

/** 活跃视图 = 非终态项；内容不变返回旧引用（useSyncExternalStore 不无谓重渲） */
function recompute(): void {
  const next = [...byKey.values()]
    .filter((v) => !isTerminal(v.state))
    .sort((a, b) =>
      a.startedAt === b.startedAt ? 0 : a.startedAt < b.startedAt ? 1 : -1
    );
  if (sameViews(current, next)) return;
  current = next;
  listeners.forEach((fn) => fn());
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

/** 事件增量（幂等）。非后台任务事件一律忽略；kind 缺失按 chat 处理（旧信封兜底）。 */
export function applyEvent(ev: LifecycleEvent): void {
  if (
    ev.type !== 'task_started' &&
    ev.type !== 'task_status_changed' &&
    ev.type !== 'task_ended'
  ) {
    return;
  }
  const d = ev.data as {
    task_key?: unknown;
    kind?: unknown;
    state?: unknown;
    command?: unknown;
    prompt?: unknown;
    started_at_iso?: unknown;
  };
  const taskKey = typeof d.task_key === 'string' ? d.task_key : '';
  const kind = d.kind === 'shell' || d.kind === 'delegate' ? d.kind : null;
  if (!taskKey || kind === null) return;
  if (!remember(`${taskKey}:${ev.event_id}`)) return;

  const state = typeof d.state === 'string' ? d.state : 'running';
  const existing = byKey.get(taskKey);
  if (ev.type === 'task_started') {
    const label =
      typeof d.command === 'string'
        ? d.command
        : typeof d.prompt === 'string'
          ? d.prompt
          : '';
    byKey.set(taskKey, {
      taskKey,
      kind,
      state,
      label,
      startedAt: typeof d.started_at_iso === 'string' ? d.started_at_iso : '',
      sessionId: ev.session_id,
    });
  } else if (existing) {
    existing.state = state;
  } else {
    // 增量先于 started 到达/断线缺口：先占位，随后由 reconcile 补全字段
    byKey.set(taskKey, {
      taskKey,
      kind,
      state,
      label: '',
      startedAt: '',
      sessionId: ev.session_id,
    });
  }
  recompute();
}

/**
 * 快照对账（整体替换，不是累加）。
 * 传 sessionId 时只替换该会话范围（其他会话的增量项保留），不传则全量替换。
 * 单飞按会话分槽：不同会话并发对账互不吞并。 — 小欧-2026-12-05
 */
export function reconcile(sessionId?: string): Promise<void> {
  const scope = sessionId ?? '';
  const running = inflight.get(scope);
  if (running) return running;
  const task = bgTaskApi
    .getBgTasks(sessionId, true)
    .then((r) => {
      if (!sessionId) {
        byKey.clear();
      } else {
        for (const [k, v] of byKey) {
          if (v.sessionId === sessionId) byKey.delete(k);
        }
      }
      for (const it of (r.items ?? []) as BgTaskItem[]) {
        if (it.kind !== 'shell' && it.kind !== 'delegate') continue;
        byKey.set(it.task_key, {
          taskKey: it.task_key,
          kind: it.kind,
          state: it.state,
          label: it.label ?? '',
          startedAt: it.started_at_iso ?? '',
          sessionId: it.session_id ?? null,
        });
      }
      // 终态项只保留本次对账范围（本会话）的；其他会话/全量口一律清掉，防 byKey 缓慢增长 — 小欧-2026-12-05
      for (const [k, v] of byKey) {
        if (!isTerminal(v.state)) continue;
        if (sessionId === undefined || v.sessionId !== sessionId) byKey.delete(k);
      }
      recompute();
    })
    .catch((e) => {
      // 快照失败保留增量结果（对账是兜底，不是唯一真相）
      console.warn('[bgTasks] 快照对账失败(保留增量):', e);
    })
    .finally(() => {
      inflight.delete(scope);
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

/** 命名空间出口：调用点按 store 语义使用（与 bgTasksStore.applyEvent 对齐） — 小欧-2026-12-05 */
export const bgTasksStore = { applyEvent, reconcile, useBgTasks };
