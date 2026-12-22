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
 * 持久化: sessionStorage 同标签刷新保留(关标签即清), 未读提示不随刷新丢失。
 * 差量对账: reconcileCompletions 以 localStorage 水位线+已读 task_id 集合向后端拉取离开期间终态补记
 *   (断线丢信封/整页关闭后重开), 首次无水位线只建基线不回填历史, 24h 新鲜度上限。
 * 编辑历史: 2026-12-22 小欧 - 入口自卫(非 task_ended/非 chat 直返, kind 缺省按 chat 与壳层同口径); state 不猜缺省(缺失原样空串, 显示层中性灰)
 * 编辑历史: 2026-12-22 小欧 - sessionStorage 持久化(刷新不丢) + 50 条容量上限 + ackAllSessions 全部已读口, 未读提示不再随刷新消失
 * 编辑历史: 2026-12-22 小欧 - 会审整改: 快照初值由持久化项排序派生(刷新后角标即恢复); 恢复裁剪至容量上限且时间戳须有限
 * 编辑历史: 2026-12-22 小欧 - 会审整改: 新增 reconcileCompletions 权威差量对账(localStorage 水位线+已读 task_id 持久跳过, 防复活) — 小欧-2026-12-22
 * 编辑历史: 2026-12-22 小欧 - 会审整改: 实时 noteChatTaskEnded 补 acked 检查(与对账同承诺, 已读不被迟到信封复活) — 小欧-2026-12-22
 * 编辑历史: 2026-12-22 小欧 - M3可靠性: 水位/对账改 epoch ms 数值真源(兼容旧秒/ISO), 修复本地ISO与UTC/秒截断混用导致的漏记误判 — 小欧-2026-12-22
 */
import { useSyncExternalStore } from 'react';

import { sessionApi } from '@/services/api/session.api';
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
const WATERMARK_KEY = 'omniagent_session_completions_watermark';
const ACKED_KEY = 'omniagent_session_completions_acked';
const MAX_ACKED = 200;
const RECONCILE_LIMIT = 50;
const RECONCILE_MAX_AGE_MS = 24 * 60 * 60 * 1000;
let reconcileInflight: Promise<void> | null = null;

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
        const finMs = parseTimeMs(it.finished_at);
        if (finMs == null) continue;
        restored.set(it.session_id, {
          session_id: it.session_id,
          state: it.state,
          task_id: str(it.task_id),
          summary: str(it.summary),
          finished_at: finMs,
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

// 2026-12-22 小欧 - M3可靠性: 水位/比较统一 epoch ms 数值真源, 兼容旧秒级/ISO 水位。 — 小欧-2026-12-22
function parseTimeMs(raw: unknown): number | null {
  if (typeof raw === 'number' && Number.isFinite(raw)) {
    return raw > 0 && raw < 1e12 ? Math.trunc(raw * 1000) : Math.trunc(raw);
  }
  if (typeof raw !== 'string') return null;
  const s = raw.trim();
  if (!s) return null;
  if (/^-?\d+(\.\d+)?$/.test(s)) {
    const n = Number(s);
    if (!Number.isFinite(n)) return null;
    return n > 0 && n < 1e12 ? Math.trunc(n * 1000) : Math.trunc(n);
  }
  const hasTz = /(?:Z|[+-]\d{2}:\d{2})$/i.test(s);
  if (hasTz) {
    const ms = Date.parse(s);
    return Number.isFinite(ms) ? ms : null;
  }
  // naive 本地 ISO: 禁止走 Date.parse(实现差异可能按 UTC), 统一按本地时区解析
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?$/);
  if (!m) return null;
  const milli = m[7] ? Number((m[7] + '000').slice(0, 3)) : 0;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5]), Number(m[6]), milli).getTime();
}

function nowMs(): number {
  return Date.now();
}

function readWatermarkMs(): number {
  try {
    if (typeof localStorage === 'undefined') return 0;
    const ms = parseTimeMs(localStorage.getItem(WATERMARK_KEY));
    return ms && ms > 0 ? ms : 0;
  } catch {
    return 0;
  }
}

function writeWatermarkMs(ms: number): void {
  try {
    if (typeof localStorage === 'undefined') return;
    localStorage.setItem(WATERMARK_KEY, String(Math.trunc(ms)));
  } catch {
    // 存储不可用降级为内存水位线
  }
}

let watermarkMs = readWatermarkMs();

const acked = new Set<string>();
function loadAcked(): void {
  try {
    if (typeof localStorage === 'undefined') return;
    const raw = localStorage.getItem(ACKED_KEY);
    if (!raw) return;
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return;
    for (const x of parsed) {
      if (typeof x === 'string' && x) acked.add(x);
    }
  } catch {
    // 坏存储按空集合处理
  }
}
loadAcked();

/** 记入已读 task_id(跨标签持久): 对账时跳过已读任务, 防实时记入并已读的会话被差量拉取复活 — 小欧-2026-12-22 */
function markAcked(taskId: string): void {
  if (!taskId || acked.has(taskId)) return;
  acked.add(taskId);
  if (acked.size > MAX_ACKED) {
    const keep = [...acked].slice(-MAX_ACKED);
    acked.clear();
    keep.forEach((id) => acked.add(id));
  }
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(ACKED_KEY, JSON.stringify([...acked]));
    }
  } catch {
    // 存储不可用降级为内存去重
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

function trimToCapacity(): void {
  // 容量上限: 超出丢最旧的(finished_at 最小), 防长期运行无限增长 — 小欧-2026-12-22
  while (items.size > MAX_ITEMS) {
    let oldestKey: string | null = null;
    let oldestAt = Infinity;
    for (const [key, item] of items) {
      if (item.finished_at < oldestAt) {
        oldestAt = item.finished_at;
        oldestKey = key;
      }
    }
    if (!oldestKey) return;
    items.delete(oldestKey);
  }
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
  const taskId = str(d.owner_task_id);
  // 已读不被迟到/重放信封复活: 与 reconcileCompletions 的 acked 跳过同一承诺 — 小欧-2026-12-22
  if (taskId && acked.has(taskId)) return;
  const fg = getForegroundSession();
  if (fg.mounted && fg.sessionId === sid) return;
  items.set(sid, {
    session_id: sid,
    state: str(d.state),
    task_id: taskId,
    summary: summaryOf(d.payload),
    finished_at: nowMs(),
  });
  trimToCapacity();
  rebuild();
}

/**
 * 权威差量对账: 补记断线/整页关闭期间错过的会话终态(信封不补, 权威快照才补)。
 * 水位线在 localStorage(跨标签存活), 只收 >= 水位线且 24h 内的终态;
 * 已读 task_id 持久跳过防复活; 前台会话跳过; 首次无水位线仅建基线不回填历史。
 */
export function reconcileCompletions(): Promise<void> {
  if (reconcileInflight) return reconcileInflight;
  const now = nowMs();
  if (watermarkMs <= 0) {
    watermarkMs = now;
    writeWatermarkMs(watermarkMs);
    return Promise.resolve();
  }
  reconcileInflight = (async () => {
    try {
      const rows = await sessionApi.listRecentEndedTasks(watermarkMs, RECONCILE_LIMIT);
      const fg = getForegroundSession();
      let maxFinished = watermarkMs;
      let changed = false;
      for (const r of rows) {
        const fin = parseTimeMs(r.finished_at_ms ?? r.finished_at);
        if (fin == null) continue;
        if (fin > maxFinished) maxFinished = fin;
        if (fin < watermarkMs) continue;
        if (now - fin > RECONCILE_MAX_AGE_MS) continue;
        if (!r.session_id || !r.task_id) continue;
        if (acked.has(r.task_id)) continue;
        if (fg.mounted && fg.sessionId === r.session_id) continue;
        const prev = items.get(r.session_id);
        const prevFin = parseTimeMs(prev?.finished_at);
        if (prev && prevFin != null && prevFin >= fin) continue;
        items.set(r.session_id, {
          session_id: r.session_id,
          state: str(r.state),
          task_id: r.task_id,
          summary: '',
          finished_at: fin,
        });
        trimToCapacity();
        changed = true;
      }
      if (maxFinished > watermarkMs) {
        watermarkMs = maxFinished;
        writeWatermarkMs(watermarkMs);
      }
      if (changed) rebuild();
    } catch (e) {
      console.warn('[completion] 终态对账失败', e);
    }
  })().finally(() => {
    reconcileInflight = null;
  });
  return reconcileInflight;
}

/** 打开会话即视为已读清除(看过即已读; 与 HITL 需处理才消失不同) */
export function ackSession(sessionId: string | null | undefined): void {
  if (!sessionId) return;
  const item = items.get(sessionId);
  if (!item) return;
  markAcked(item.task_id);
  items.delete(sessionId);
  rebuild();
}

/** 全部已读: 浮层入口显式清空, 与单项 ack 同一重建路径 — 小欧-2026-12-22 */
export function ackAllSessions(): void {
  if (items.size === 0) return;
  for (const it of items.values()) markAcked(it.task_id);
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
