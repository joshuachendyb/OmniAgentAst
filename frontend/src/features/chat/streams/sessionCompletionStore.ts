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
 * 持久化: 单一 localStorage 命名空间(STATE_KEY)存 {items,watermarkMs,acked}, 统一 loadState/saveState 读写; 刷新保留。
 * 两套进度职责: watermarkMs 是拉取时间下界(只推进不回退), acked 是已读 task_id 集合(防复活), 口径不同不可互相替代。
 * 差量对账: reconcileCompletions 以水位线+已读 task_id 集合向后端拉取离开期间终态补记
 *   (断线丢信封/整页关闭后重开), 首次无水位线只建基线不回填历史, 24h 新鲜度上限。
 * 编辑历史: 2026-12-22 小欧 - 入口自卫(非 task_ended/非 chat 直返, kind 缺省按 chat 与壳层同口径); state 不猜缺省(缺失原样空串, 显示层中性灰)
 * 编辑历史: 2026-12-22 小欧 - sessionStorage 持久化(刷新不丢) + 50 条容量上限 + ackAllSessions 全部已读口, 未读提示不再随刷新消失
 * 编辑历史: 2026-12-22 小欧 - 会审整改: 快照初值由持久化项排序派生(刷新后角标即恢复); 恢复裁剪至容量上限且时间戳须有限
 * 编辑历史: 2026-12-22 小欧 - 会审整改: 新增 reconcileCompletions 权威差量对账(localStorage 水位线+已读 task_id 持久跳过, 防复活) — 小欧-2026-12-22
 * 编辑历史: 2026-12-22 小欧 - 会审整改: 实时 noteChatTaskEnded 补 acked 检查(与对账同承诺, 已读不被迟到信封复活) — 小欧-2026-12-22
 * 编辑历史: 2026-12-22 小欧 - M3可靠性: 水位/对账改 epoch ms 数值真源(兼容旧秒/ISO), 修复本地ISO与UTC/秒截断混用导致的漏记误判 — 小欧-2026-12-22
 * 编辑历史: 2026-12-22 小欧 - 三套key合并为单一STATE_KEY+loadState/saveState; 对账计算抽纯函数computeReconcile(与IO分离,便于单测)
 * 编辑历史: 2026-12-22 小欧 - 三堂会审整改: saveState写前合并磁盘(水位取大/acked并集/items同会话留新, 已读项不复活); 对账改ASC分批拉尽+水位钳now+结构坏行不推进; 无task_id项以sid@fin记已读 — 小欧-2026-12-22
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
  /** 记入时刻(epoch ms), 仅用于排序/对账 */
  finished_at: number;
}

const STATE_KEY = 'omniagent_session_completions_v2';
/** 容量上限: 防长期运行无限增长, 超出丢最旧的(未读历史仍在会话页) — 小欧-2026-12-22 */
const MAX_ITEMS = 50;
const MAX_ACKED = 200;
const RECONCILE_LIMIT = 50;
const RECONCILE_MAX_BATCHES = 20;
const RECONCILE_MAX_AGE_MS = 24 * 60 * 60 * 1000;
let reconcileInflight: Promise<void> | null = null;

interface PersistedState {
  items: SessionCompletionItem[];
  watermarkMs: number;
  acked: string[];
}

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
  const m = s.match(
    /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?$/
  );
  if (!m) return null;
  const milli = m[7] ? Number((m[7] + '000').slice(0, 3)) : 0;
  return new Date(
    Number(m[1]),
    Number(m[2]) - 1,
    Number(m[3]),
    Number(m[4]),
    Number(m[5]),
    Number(m[6]),
    milli
  ).getTime();
}

function nowMs(): number {
  return Date.now();
}

function normalizeItem(x: unknown): SessionCompletionItem | null {
  const it = x as Partial<SessionCompletionItem> | null;
  if (!it || typeof it.session_id !== 'string' || it.session_id === '')
    return null;
  if (typeof it.state !== 'string') return null;
  const finMs = parseTimeMs(it.finished_at);
  if (finMs == null) return null;
  return {
    session_id: it.session_id,
    state: it.state,
    task_id: typeof it.task_id === 'string' ? it.task_id : '',
    summary: typeof it.summary === 'string' ? it.summary : '',
    finished_at: finMs,
  };
}

function trimItems(list: SessionCompletionItem[]): SessionCompletionItem[] {
  const sorted = [...list].sort((a, b) => b.finished_at - a.finished_at);
  return sorted.slice(0, MAX_ITEMS);
}

function loadState(): PersistedState {
  const empty: PersistedState = { items: [], watermarkMs: 0, acked: [] };
  try {
    if (typeof localStorage === 'undefined') return empty;
    const raw = localStorage.getItem(STATE_KEY);
    if (!raw) return empty;
    const parsed = JSON.parse(raw) as Partial<PersistedState> | null;
    if (!parsed || typeof parsed !== 'object') return empty;
    const items = Array.isArray(parsed.items)
      ? trimItems(
          parsed.items
            .map(normalizeItem)
            .filter((x): x is SessionCompletionItem => x !== null)
        )
      : [];
    const wm = parseTimeMs(parsed.watermarkMs);
    const acked = Array.isArray(parsed.acked)
      ? parsed.acked
          .filter((x): x is string => typeof x === 'string' && x !== '')
          .slice(-MAX_ACKED)
      : [];
    return { items, watermarkMs: wm && wm > 0 ? wm : 0, acked };
  } catch {
    return empty;
  }
}

const _state = loadState();
const items = new Map<string, SessionCompletionItem>(
  _state.items.map((x) => [x.session_id, x])
);
let watermarkMs = _state.watermarkMs;
const acked = new Set<string>(_state.acked);

function applySnapshot(list: SessionCompletionItem[]): void {
  const next = trimItems(list);
  const same =
    next.length === snapshot.length &&
    next.every((x, i) => displayKey(x) === displayKey(snapshot[i]));
  items.clear();
  next.forEach((x) => items.set(x.session_id, x));
  if (same) return;
  snapshot = next;
  listeners.forEach((fn) => fn());
}

function saveState(): void {
  try {
    if (typeof localStorage === 'undefined') return;
    // 多标签只进不退: 写前重读磁盘状态并合并, 水位取大/acked 取并集/items 同会话留较新 — 小欧-2026-12-22
    const disk = loadState();
    const mergedItems = new Map<string, SessionCompletionItem>();
    disk.items.forEach((it) => mergedItems.set(it.session_id, it));
    items.forEach((it) => {
      const prev = mergedItems.get(it.session_id);
      if (!prev || it.finished_at >= prev.finished_at) {
        mergedItems.set(it.session_id, it);
      }
    });
    const mergedAcked = new Set<string>(disk.acked);
    acked.forEach((id) => mergedAcked.add(id));
    mergedItems.forEach((it, sid) => {
      if (mergedAcked.has(ackKeyOf(it))) mergedItems.delete(sid);
    });
    acked.clear();
    [...mergedAcked].slice(-MAX_ACKED).forEach((id) => acked.add(id));
    watermarkMs = Math.max(disk.watermarkMs, watermarkMs);
    applySnapshot([...mergedItems.values()]);
    const payload: PersistedState = {
      items: snapshot,
      watermarkMs,
      acked: [...acked],
    };
    localStorage.setItem(STATE_KEY, JSON.stringify(payload));
  } catch {
    // 持久化失败降级为纯内存态, 角标提示照常工作
  }
}

/** 已读键: 正常取 task_id; 缺 task_id 的坏帧退化为 sid@finished_at 防复活 — 小欧-2026-12-22 */
function ackKeyOf(item: SessionCompletionItem): string {
  return item.task_id || `${item.session_id}@${item.finished_at}`;
}

function markAcked(taskId: string): void {
  if (!taskId || acked.has(taskId)) return;
  acked.add(taskId);
  if (acked.size > MAX_ACKED) {
    const keep = [...acked].slice(-MAX_ACKED);
    acked.clear();
    keep.forEach((id) => acked.add(id));
  }
}

const listeners = new Set<() => void>();
/** 快照引用缓存: 内容不变必须返回同一引用, 否则 useSyncExternalStore 每次重渲 */
let snapshot: SessionCompletionItem[] = trimItems([...items.values()]);

/** 显示相关字段的稳定键(引用比较替代): 任一项变化都必须触发订阅者重渲 */
function displayKey(x: SessionCompletionItem): string {
  return [x.session_id, x.state, x.task_id, x.summary, x.finished_at].join(
    '\u0000'
  );
}

function rebuild(): void {
  applySnapshot([...items.values()]);
  saveState();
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

export interface RecentEndedRow {
  session_id?: string;
  task_id?: string;
  state?: string;
  finished_at?: unknown;
  finished_at_ms?: unknown;
}

export interface ReconcileInput {
  rows: RecentEndedRow[];
  now: number;
  watermarkMs: number;
  acked: Set<string>;
  foregroundSessionId: string | null;
  foregroundMounted: boolean;
  current: Map<string, SessionCompletionItem>;
  maxAgeMs: number;
}

export interface ReconcileResult {
  next: Map<string, SessionCompletionItem>;
  nextWatermarkMs: number;
  changed: boolean;
}

/** 纯函数: 计算对账结果(不做IO/不写存储), 便于单测 — 小欧-2026-12-22 */
export function computeReconcile(input: ReconcileInput): ReconcileResult {
  const next = new Map(input.current);
  let maxFinished = input.watermarkMs;
  let changed = false;
  for (const r of input.rows) {
    const fin = parseTimeMs(r.finished_at_ms ?? r.finished_at);
    if (fin == null) continue;
    const sid = typeof r.session_id === 'string' ? r.session_id : '';
    const taskId = typeof r.task_id === 'string' ? r.task_id : '';
    // 结构坏行不记账也不推进水位, 避免跳过却永久越过该会话 — 小欧-2026-12-22
    if (!sid || !taskId) continue;
    if (fin > maxFinished) maxFinished = fin;
    if (fin < input.watermarkMs) continue;
    if (input.now - fin > input.maxAgeMs) continue;
    if (input.acked.has(taskId) || input.acked.has(`${sid}@${fin}`)) continue;
    if (input.foregroundMounted && input.foregroundSessionId === sid) continue;
    const prev = next.get(sid);
    const prevFin = parseTimeMs(prev?.finished_at);
    if (prev && prevFin != null && prevFin >= fin) continue;
    next.set(sid, {
      session_id: sid,
      state: typeof r.state === 'string' ? r.state : '',
      task_id: taskId,
      summary: '',
      finished_at: fin,
    });
    changed = true;
  }
  const trimmed = trimItems([...next.values()]);
  const result =
    trimmed.length < next.size
      ? new Map(trimmed.map((x) => [x.session_id, x]))
      : next;
  return {
    next: result,
    nextWatermarkMs: Math.min(
      Math.max(input.watermarkMs, maxFinished),
      input.now
    ),
    changed,
  };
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
    saveState();
    return Promise.resolve();
  }
  reconcileInflight = (async () => {
    try {
      let wm = watermarkMs;
      let working = new Map(items);
      let changed = false;
      let cursor = Math.max(wm, now - RECONCILE_MAX_AGE_MS);
      for (let batch = 0; batch < RECONCILE_MAX_BATCHES; batch++) {
        const rows = await sessionApi.listRecentEndedTasks(
          cursor,
          RECONCILE_LIMIT
        );
        if (rows.length === 0) break;
        const fg = getForegroundSession();
        const result = computeReconcile({
          rows: rows as RecentEndedRow[],
          now,
          watermarkMs: wm,
          acked,
          foregroundSessionId: fg.sessionId,
          foregroundMounted: fg.mounted,
          current: working,
          maxAgeMs: RECONCILE_MAX_AGE_MS,
        });
        if (result.changed) {
          working = result.next;
          changed = true;
        }
        const nextWm = Math.min(result.nextWatermarkMs, now);
        const progressed = nextWm > wm;
        if (progressed) wm = nextWm;
        if (rows.length < RECONCILE_LIMIT) break; // 本批不足 limit, 积压已拉尽
        if (!progressed) break; // 同毫秒满载防死循环
        cursor = wm + 1; // ASC 分批: 跨过本批最大结束时刻, 防重复拉边界行
      }
      const wmChanged = wm > watermarkMs;
      watermarkMs = wm;
      if (changed) {
        items.clear();
        working.forEach((v, k) => items.set(k, v));
        rebuild();
      } else if (wmChanged) {
        saveState();
      }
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
  markAcked(ackKeyOf(item));
  items.delete(sessionId);
  rebuild();
}

/** 全部已读: 浮层入口显式清空, 与单项 ack 同一重建路径 — 小欧-2026-12-22 */
export function ackAllSessions(): void {
  if (items.size === 0) return;
  for (const it of items.values()) markAcked(ackKeyOf(it));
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
