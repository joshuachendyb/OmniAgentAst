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
 * 持久化: sessionStorage 同标签刷新保留(关标签即清), 未读提示不随刷新丢失; 无对账口,
 *   断线期间丢的信封不补(连接 ready 清历史丢弃界, 与 HITL 的权威对账不同)。
 * 编辑历史: 2026-12-22 小欧 - 入口自卫(非 task_ended/非 chat 直返, kind 缺省按 chat 与壳层同口径); state 不猜缺省(缺失原样空串, 显示层中性灰)
 * 编辑历史: 2026-12-22 小欧 - sessionStorage 持久化(刷新不丢) + 50 条容量上限 + ackAllSessions 全部已读口, 未读提示不再随刷新消失
 * 编辑历史: 2026-12-22 小欧 - 会审整改: 快照初值由持久化项排序派生(刷新后角标即恢复); 恢复裁剪至容量上限且时间戳须有限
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

const STORAGE_KEY = 'omniagent_session_completions';
/** 容量上限: 防长期运行无限增长, 超出丢最旧的(未读历史仍在会话页) — 小欧-2026-12-22 */
const MAX_ITEMS = 50;

/** 刷新不丢: 从 sessionStorage 恢复(同标签刷新保留, 关标签即清); 坏形状一律空, 不让脏数据致角标崩 — 小欧-2026-12-22 */
function loadPersisted(): Map<string, SessionCompletionItem> {
  try {
    if (typeof sessionStorage === 'undefined') return new Map();
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return new Map();
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return new Map();
    const restored = new Map<string, SessionCompletionItem>();
    for (const x of parsed) {
      const it = x as Partial<SessionCompletionItem> | null;
      if (
        it &&
        typeof it.session_id === 'string' &&
        it.session_id !== '' &&
        typeof it.state === 'string' &&
        typeof it.finished_at === 'number' &&
        Number.isFinite(it.finished_at)
      ) {
        restored.set(it.session_id, {
          session_id: it.session_id,
          state: it.state,
          task_id: str(it.task_id),
          summary: str(it.summary),
          finished_at: it.finished_at,
        });
      }
    }
    // 恢复即裁剪至容量上限(留最新), 防手工/旧版脏存储把角标撑爆 — 小欧-2026-12-22
    if (restored.size > MAX_ITEMS) {
      const newest = [...restored.values()]
        .sort((a, b) => b.finished_at - a.finished_at)
        .slice(0, MAX_ITEMS);
      return new Map(newest.map((x) => [x.session_id, x]));
    }
    return restored;
  } catch {
    return new Map();
  }
}

/** 写回 sessionStorage: 与 items 同源, rebuild 时同步; 配额/隐私模式下静默, 不影响本会话功能 — 小欧-2026-12-22 */
function persist(): void {
  try {
    if (typeof sessionStorage === 'undefined') return;
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify([...items.values()]));
  } catch {
    // 持久化失败降级为纯内存态, 角标提示照常工作
  }
}

const items = new Map<string, SessionCompletionItem>(loadPersisted());
const listeners = new Set<() => void>();
/** 快照引用缓存: 内容不变必须返回同一引用, 否则 useSyncExternalStore 每次重渲 */
let snapshot: SessionCompletionItem[] = [...items.values()].sort(
  (a, b) => b.finished_at - a.finished_at
); // 初值即恢复项排序结果: 模块初始化不经 rebuild, 否则刷新后快照恒空直至下一终态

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
  persist();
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
  // 容量上限: 超出丢最旧的(finished_at 最小), 防长期运行无限增长 — 小欧-2026-12-22
  if (items.size > MAX_ITEMS) {
    let oldestKey: string | null = null;
    let oldestAt = Infinity;
    for (const [key, item] of items) {
      if (item.finished_at < oldestAt) {
        oldestAt = item.finished_at;
        oldestKey = key;
      }
    }
    if (oldestKey) items.delete(oldestKey);
  }
  rebuild();
}

/** 打开会话即视为已读清除(看过即已读; 与 HITL 需处理才消失不同) */
export function ackSession(sessionId: string | null | undefined): void {
  if (sessionId && items.delete(sessionId)) rebuild();
}

/** 全部已读: 浮层入口显式清空, 与单项 ack 同一重建路径 — 小欧-2026-12-22 */
export function ackAllSessions(): void {
  if (items.size === 0) return;
  items.clear();
  rebuild();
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
