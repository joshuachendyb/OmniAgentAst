// 编辑历史: 2026-11-30 小沈 - 新建: 记忆治理信号派生(低置信/临期/过期)与结构化正文美化。
//   阈值集中在此单点, 概览统计、行内标记与详情抽屉共用, 避免三处各写一套判定。
// 2026-12-02 22:35:13 小欧 - 删已过期/临期信号: 落库 kind 全为 ttl=long 不写 valid_to, 二信号恒不出现;
//   仅保留低置信信号, 同步删 EXPIRING_WINDOW_DAYS/DAY_MS。
import type { MemoryItem } from '@/services/api/memory.api';

export const LOW_CONFIDENCE_THRESHOLD = 0.5;
export const HIGH_CONFIDENCE_THRESHOLD = 0.8;

export interface MemorySignal {
  key: 'low_confidence';
  label: string;
  color: string;
}

/** 从条目派生需关注的治理信号；供行内标记与异常底色复用。 */
export const memorySignals = (item: MemoryItem): MemorySignal[] => {
  const signals: MemorySignal[] = [];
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
