// 编辑历史: 2026-11-30 opencode - 新建: 记忆管理页共享类型(筛选态/快捷视图/分页参数换算),
//   供概览/工具栏/明细/容器复用, 避免各组件各立一套筛选字段。
import type { MemoryListParams } from '@/services/api/memory.api';

export type MemoryTabKey = 'candidates' | 'items' | 'runtime';

/** 快捷视图键：概览卡片与工具栏 chips 共用同一语义。 */
export type QuickFilterKey =
  | 'all'
  | 'candidate'
  | 'active'
  | 'rejected'
  | 'superseded'
  | 'archived'
  | 'expiring'
  | 'low_confidence';

export interface MemoryFilters {
  status?: string;
  kind?: string;
  scope?: string;
  source_type?: string;
  q?: string;
  confidence_below?: number;
  expiring_days?: number;
  max_use_count?: number;
  sort: string;
}

export const DEFAULT_MEMORY_FILTERS: MemoryFilters = {
  sort: 'recorded_desc',
};

/** 快捷视图 → 后端筛选参数；只声明与默认态不同的字段，清除时整组重置。 */
export const quickFilterParams = (
  key: QuickFilterKey
): Partial<MemoryFilters> => {
  switch (key) {
    case 'candidate':
      return { status: 'candidate' };
    case 'active':
      return { status: 'active' };
    case 'rejected':
      return { status: 'rejected' };
    case 'superseded':
      return { status: 'superseded' };
    case 'archived':
      return { status: 'archived' };
    case 'expiring':
      return { status: 'active', expiring_days: 7 };
    case 'low_confidence':
      return { status: 'active', confidence_below: 0.5 };
    default:
      return {};
  }
};

/** 由快捷视图反推当前应高亮的键（高级筛选改动后回落到 all）。 */
export const activeQuickFilter = (filters: MemoryFilters): QuickFilterKey => {
  if (filters.expiring_days !== undefined) return 'expiring';
  if (filters.confidence_below !== undefined) return 'low_confidence';
  switch (filters.status) {
    case 'candidate':
      return 'candidate';
    case 'active':
      return 'active';
    case 'rejected':
      return 'rejected';
    case 'superseded':
      return 'superseded';
    case 'archived':
      return 'archived';
    default:
      return 'all';
  }
};

export const toListParams = (
  filters: MemoryFilters,
  page: number,
  pageSize: number
): MemoryListParams => ({
  ...filters,
  limit: pageSize,
  offset: (page - 1) * pageSize,
});
