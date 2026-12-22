/**
 * sessionCompletionStore - 跨会话「任务已结束」提示索引(顶栏角标) — 小欧-2026-12-22
 *
 * 解决的问题: 会话任务在别的会话结束时, 用户不在那个页面就毫无感知(本页完成提示只在
 *   当前会话可见时弹)。本 store 汇集"非当前会话"的终态, 顶栏角标显性化, 点击直达。
 *
 * 分工(与 hitlPendingStore 同构):
 *   - 入: 生命周期信封 task_ended(kind=chat) 经 noteChatTaskEnded 记入, 按会话去重留最新;
 *   - 出: 打开会话即 ack 清除(看过即已读, 与 HITL 需处理才消失不同);
 *   - 前台判定: 完成时正在显示的会话不记(本页已有完成提示, 不重复暗示)。
 *
 * 纯内存态: 只是"去看看"的提示, 刷新丢失可接受(未读历史仍在会话页); 无对账口,
 *   断线期间丢的信封不补(连接 ready 清历史丢弃界, 与 HITL 的权威对账不同)。
 * 编辑历史: 2026-12-22 小欧 - 入口自卫(非 task_ended/非 chat 直返, kind 缺省按 chat 与壳层同口径); state 不猜缺省(缺失原样空串, 显示层中性灰)
 */
import { useSyncExternalStore } from 'react';

import { getForegroundSession } from '../services/foregroundSessionStore';
import { entryText } from './bgTaskState';
import type { LifecycleEvent } from './sessionEventsStore';

export interface SessionCompletionItem {
  session_id: string;
  /** 终态: completed | failed | cancelled(未知值原样保留, 显示层回退"已结束") */
  state: string;
  task_id: string;
  /** 终态一句话摘要(payload.result.summary 条目值, 可空) */
  summary: string;
  /** 记入时刻(本地秒), 仅用于排序 */
  finished_at: number;
}

const items = new Map<string, SessionCompletionItem>();
const listeners = new Set<() => void>();
/** 快照引用缓存: 内容不变必须返回同一引用, 否则 useSyncExternalStore 每次重渲 */
let snapshot: SessionCompletionItem[] = [];

/** 显示相关字段的稳定键(引用比较替代): 任一项变化都必须触发订阅者重渲 */
function displayKey(x: SessionCompletionItem): string {
  return [x.session_id, x.state, x.task_id, x.summary, x.finished_at].join(
    '\u0000'
  );
}

function rebuild(): void {
  const next = [...items.values()].sort(
    (a, b) => b.finished_at - a.finished_at
  );
  const same =
    next.length === snapshot.length &&
    next.every((x, i) => displayKey(x) === displayKey(snapshot[i]));
  if (same) return;
  snapshot = next;
  listeners.forEach((fn) => fn());
}

function str(v: unknown): string {
  return typeof v === 'string' ? v : '';
}

/** 终态 result 槽是条目表: 取 summary 条目显示文本, 坏形状给空串 */
function summaryOf(payload: unknown): string {
  if (!payload || typeof payload !== 'object') return '';
  const result = (payload as { result?: unknown }).result;
  if (!result || typeof result !== 'object') return '';
  const entry = (result as Record<string, unknown>).summary;
  if (!entry || typeof entry !== 'object') return '';
  return entryText(entry as Parameters<typeof entryText>[0]);
}

/**
 * 收到 chat 任务终态信封: 非当前显示的会话才记入(前台会话已有本页完成提示)。
 * 同一会话多次结束只留最新一条(覆盖), 角标规模受会话数限制。
 * 入口自卫: 类型/kind 不符直返(不依赖调用点前置过滤); kind 缺省按 chat
 *   (与壳层 useLayoutLifecycle 的 `?? 'chat'` 同口径); state 缺失不猜 completed,
 *   原样空串由显示层回退中性(后端正常帧恒带 state, 空串仅坏帧)。
 */
export function noteChatTaskEnded(ev: LifecycleEvent): void {
  if (ev.type !== 'task_ended') return;
  const sid = ev.session_id;
  if (!sid) return;
  const d = (ev.data ?? {}) as {
    kind?: unknown;
    state?: unknown;
    owner_task_id?: unknown;
    payload?: unknown;
  };
  if ((d.kind ?? 'chat') !== 'chat') return;
  const fg = getForegroundSession();
  if (fg.mounted && fg.sessionId === sid) return;
  items.set(sid, {
    session_id: sid,
    state: str(d.state),
    task_id: str(d.owner_task_id),
    summary: summaryOf(d.payload),
    finished_at: Date.now() / 1000,
  });
  rebuild();
}

/** 打开会话即视为已读清除(看过即已读; 与 HITL 需处理才消失不同) */
export function ackSession(sessionId: string | null | undefined): void {
  if (sessionId && items.delete(sessionId)) rebuild();
}

/** 全站终态列表快照(引用稳定, 最新在前, 供 useSyncExternalStore) */
export function getSessionCompletionSnapshot(): SessionCompletionItem[] {
  return snapshot;
}

const subscribe = (fn: () => void): (() => void) => {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
};

/** 组件订阅: 非当前会话的终态列表(最新在前) */
export function useSessionCompletions(): SessionCompletionItem[] {
  return useSyncExternalStore(
    subscribe,
    getSessionCompletionSnapshot,
    getSessionCompletionSnapshot
  );
}
