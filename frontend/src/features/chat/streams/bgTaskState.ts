// 编辑历史: 2026-12-12 小欧 - 新建: 后台任务状态→语义色/文案单一真源(供胶囊图标/浮层/工具行点共用), 收敛原三处各自编码; paused 纳入统一映射(已暂停/neutral 灰, 不再按运行中或原样上屏) — 小欧-2026-12-12
// 编辑历史: 2026-12-16 小欧 - 新增载荷条目读口(entryValue/entryText/entriesText/entriesRows): label/result/runtime 均为后端组装的条目表, 前端只按序渲染 name+value, 零映射零猜测 — 小欧-2026-12-16
// 编辑历史: 2026-12-16 小欧 - entriesEqual 改名+值深比判等(原只比值文本, name 变更与 1/"1" 型异值漏判); labelEntries 删字符串死分支(后端回放归一单源包表, 前端不再双读) — 小欧-2026-12-16
// 编辑历史: 2026-12-17 小欧 - 新增 bgTaskBadgeColor: 序号角标(白字小号)底色唯一真源, 用胶囊深档令牌保白字对比, 随状态分档不再恒蓝 — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 会审整改M2: bgTaskBadgeColor 内部终态/暂停优先于 stale(与 isEffectiveStale 同口径, 防调用方裸传 stale 误显失联色); 调用方失联口径统一收口 isEffectiveStale — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 新鲜度档位单源 freshTierOf + 锚点 bgTaskFreshAnchorMs(图标与序号角标同档); bgTaskBadgeColor 增 critical 档取 WARNING(白字 8.25:1), 消除迟滞蓝紫块配蓝号角标 — 小欧-2026-12-17
import { Colors } from '@/utils/stepStyles'; // 2026-12-17 小欧 - 修正相对路径错误(原 './stepStyles' 指向不存在的 streams/stepStyles, 构建必炸)
import type { BgTaskEntries, BgTaskField } from '@/services/api/task.api';
import { TONE_COLOR, type Tone } from '@/utils/tone';

/** 状态→tone 唯一映射: failed→error/completed→ok/stale→alert/paused 与 cancelled→neutral/running 与 started→info; stale 优先于运行态 — 小欧-2026-12-12 */
export function bgTaskTone(state: string, stale?: boolean): Tone {
  if (state === 'paused') return 'neutral'; // 已暂停优先: 暂停无心跳, 不因 stale 误报失联色(与 isEffectiveStale 同口径)
  if (stale) return 'alert';
  switch (state) {
    case 'failed':
      return 'error';
    case 'completed':
      return 'ok';
    case 'paused':
    case 'cancelled':
      return 'neutral';
    case 'running':
    case 'started':
      return 'info';
    default:
      return 'neutral';
  }
}

/** 状态→颜色唯一口径(经 tone 单源): 三个消费面同状态恒同色 — 小欧-2026-12-12 */
export function bgTaskColor(state: string, stale?: boolean): string {
  return TONE_COLOR[bgTaskTone(state, stale)];
}

/** 失联判定拍数(连续 N 拍无心跳判疑似失联): store sweep 判定与新鲜度迟滞阈值分母共用, 两处不再各自硬编码 — 小欧-2026-12-17 */
export const STALE_CYCLES = 3;

/** 新鲜度迟滞阈值: 距锚点时长 ≥ STALE_CYCLES×心跳间隔×0.85 进 critical(图标换 WARNING 蓝紫) — 小欧-2026-12-17 */
export const FRESH_CRITICAL_RATIO = 0.85;
export type BgFreshTier = 'fresh' | 'critical';

/** 新鲜度锚点 = lastBeatAt ?? startedAt(与 sweepStale 同口径) — 小欧-2026-12-17 */
export function bgTaskFreshAnchorMs(task: {
  startedAt?: string | null;
  lastBeatAt?: number | null;
}): number | null {
  if (typeof task.lastBeatAt === 'number' && Number.isFinite(task.lastBeatAt))
    return task.lastBeatAt;
  const started = task.startedAt ? Date.parse(task.startedAt) : NaN;
  return Number.isFinite(started) ? started : null;
}

/** 新鲜度档位唯一算术: 图标色块与序号角标共用, 防两处各自推导不同步 — 小欧-2026-12-17 */
export function freshTierOf(
  anchorMs: number | null,
  intervalS: number,
  nowMs: number = Date.now()
): BgFreshTier {
  if (anchorMs == null) return 'fresh';
  const ratio = Math.min(
    1,
    (nowMs - anchorMs) / (STALE_CYCLES * intervalS * 1000)
  );
  return ratio < FRESH_CRITICAL_RATIO ? 'fresh' : 'critical';
}

/** 序号角标底色(白字 10px 小号, 对比要求严于色块): 用胶囊深档令牌, 与图标色块同状态分档;
 *  stale 取 ACCENT_ORANGE 深橘红(白字 4.8:1), 不与浮层 alert 同值是刻意的——角标是文字不是图形 — 小欧-2026-12-17 */
export function bgTaskBadgeColor(
  state: string,
  stale?: boolean,
  critical?: boolean
): string {
  // 终态/暂停优先于 stale(与 isEffectiveStale 同口径): 终态残留 stale 或暂停无心跳都不算失联,
  // 函数内先按状态分档、最后才判失联, 调用方裸传 stale 也不会误显失联色(本文件不反向依赖 store, 故就地收口) — 小欧-2026-12-17
  switch (state) {
    case 'completed':
      return Colors.PILL_SUCCESS;
    case 'failed':
      return Colors.PILL_ERROR;
    case 'cancelled':
    case 'paused':
      return Colors.PILL_CANCELLED;
    default:
      break;
  }
  if (stale) return Colors.ACCENT_ORANGE;
  if (critical) return Colors.WARNING; // 迟滞档与图标色块同档(白字 8.25:1) — 小欧-2026-12-17
  return Colors.INFO; // running/started 及未知非终态
}

/** 状态→文案唯一映射(running 的命令/代理分化由消费方按 kind 保留): paused=已暂停, 未知态不臆造文案 — 小欧-2026-12-12 */
export const BG_STATE_LABEL: Record<string, string> = {
  running: '后台运行中',
  paused: '已暂停',
  completed: '已完成',
  failed: '已失败',
  cancelled: '已取消',
};

/** label 归一为条目表: 新帧条目表原样, 空值给空表(旧字符串由后端回放归一单源包表, 前端不再双读) */
export function labelEntries(label: unknown): BgTaskEntries {
  if (label != null && typeof label === 'object') return label as BgTaskEntries;
  return {};
}

/** 条目值(逻辑读取一律 value, name 只作显示标记) */
export function entryValue(
  entries: BgTaskEntries | null | undefined,
  key: string
): unknown {
  return entries?.[key]?.value;
}

/** 条目显示名(name 缺省用键名): 浮层行标签读后端条目单源, 前端零硬编码 — 小欧-2026-12-17 */
export function entryName(
  entries: BgTaskEntries | null | undefined,
  key: string
): string {
  return entries?.[key]?.name || key;
}

/** 单条目→显示文本: 字符串原样, 标量直转, 对象/数组走紧凑 JSON; 空值为空串 */
export function entryText(e?: BgTaskField | null): string {
  const v = e?.value;
  if (v == null) return '';
  if (typeof v === 'string') return v;
  if (typeof v === 'number' || typeof v === 'boolean') return String(v);
  try {
    return JSON.stringify(v);
  } catch {
    return '';
  }
}

/** 条目表→一行摘要(按后端下发顺序, 空值跳过): 图标无障碍/标题等单行场景用 */
export function entriesText(entries: BgTaskEntries | null | undefined): string {
  return Object.values(entries ?? {})
    .map((e) => entryText(e))
    .filter(Boolean)
    .join(' · ');
}

/** 条目表→浮层行(名称取条目 name, 缺省用键名; 按序; 空值跳过) */
export function entriesRows(
  entries: BgTaskEntries | null | undefined
): { label: string; value: string }[] {
  return Object.entries(entries ?? {})
    .map(([k, e]) => ({ label: e?.name || k, value: entryText(e) }))
    .filter((r) => r.value);
}

/** 读屏摘要上限(图标 aria 与浮层 dialog aria 共用): 长命令/长 prompt 不把读屏播报拖成整段, 全文由浮层承载 — 小欧-2026-12-17 */
export const ARIA_SUMMARY_MAX = 80;

/** 模块级共享 1s 秒拍: 全站一个 interval, 图标新鲜度档位与工具栏序号角标同拍同相订阅, 避免 N 消费方 N 定时器 — 小欧-2026-12-17 */
const tickListeners = new Set<() => void>();
let tickTimer: number | null = null;

/** 订阅共享秒拍(返回退订函数): 最后一个订阅者退订时停表 — 小欧-2026-12-17 */
export function subscribeFreshTick(fn: () => void): () => void {
  if (tickTimer === null)
    tickTimer = window.setInterval(() => {
      tickListeners.forEach((f) => f());
    }, 1000);
  tickListeners.add(fn);
  return () => {
    tickListeners.delete(fn);
    if (tickListeners.size === 0 && tickTimer !== null) {
      window.clearInterval(tickTimer);
      tickTimer = null;
    }
  };
}

/** 条目表判等(键集+name+值深比): sameViews 只据此判变, 不因对象重建而无谓重渲 */
export function entriesEqual(
  a: BgTaskEntries | null | undefined,
  b: BgTaskEntries | null | undefined
): boolean {
  if (a === b) return true;
  const ka = Object.keys(a ?? {});
  const kb = Object.keys(b ?? {});
  if (ka.length !== kb.length) return false;
  return ka.every(
    (k) =>
      k in (b ?? {}) &&
      a?.[k]?.name === b?.[k]?.name &&
      JSON.stringify(a?.[k]?.value ?? null) ===
        JSON.stringify(b?.[k]?.value ?? null)
  );
}
