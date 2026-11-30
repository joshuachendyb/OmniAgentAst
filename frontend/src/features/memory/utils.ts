// 编辑历史: 2026-11-30 opencode - 新建: 记忆治理信号派生(低置信/临期/过期)与结构化正文美化。
//   阈值集中在此单点, 概览统计、行内标记与详情抽屉共用, 避免三处各写一套判定。
import type { MemoryItem } from '@/services/api/memory.api';

export const LOW_CONFIDENCE_THRESHOLD = 0.5;
export const HIGH_CONFIDENCE_THRESHOLD = 0.8;
export const EXPIRING_WINDOW_DAYS = 7;

const DAY_MS = 24 * 60 * 60 * 1000;

export interface MemorySignal {
  key: 'expired' | 'expiring' | 'low_confidence';
  label: string;
  color: string;
}

/** 从条目派生需关注的治理信号；供行内标记与异常底色复用。 */
export const memorySignals = (
  item: MemoryItem,
  now: number = Date.now()
): MemorySignal[] => {
  const signals: MemorySignal[] = [];
  const validTo = item.valid_to ? Date.parse(item.valid_to) : NaN;
  const hasValidTo = Number.isFinite(validTo);
  if (item.status === 'active' && hasValidTo) {
    if (validTo <= now) {
      signals.push({ key: 'expired', label: '已过期', color: 'red' });
    } else if (validTo - now <= EXPIRING_WINDOW_DAYS * DAY_MS) {
      signals.push({ key: 'expiring', label: '临期', color: 'orange' });
    }
  }
  if (item.status === 'active' && item.confidence < LOW_CONFIDENCE_THRESHOLD) {
    signals.push({ key: 'low_confidence', label: '低置信', color: 'gold' });
  }
  return signals;
};

export const isAnomalous = (item: MemoryItem): boolean =>
  memorySignals(item).length > 0;

/** 结构化字段美化：合法 JSON 缩进展示，否则原样返回，绝不吞内容。 */
export const prettyStructured = (raw: string | null | undefined): string => {
  if (!raw || !raw.trim()) return '';
  try {
    return JSON.stringify(JSON.parse(raw), null, 2);
  } catch {
    return raw;
  }
};
