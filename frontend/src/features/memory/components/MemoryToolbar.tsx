// 编辑历史: 2026-11-30 小沈 - 新建: 记忆条目工具栏(关键字搜索 + 快捷视图 chips + 类型/范围/来源/
//   排序 + 真实总数)。搜索输入与筛选解耦由容器防抖, 工具栏只负责呈现与回调, 不持有请求逻辑。

// 2026-12-02 小沈 - 快捷视图标签术语统一: 生效中→已生效、已拒绝→已移除; 仅文案。

// 2026-12-02 小沈 - 类型筛选收窄: 选项改用 MEMORY_FILTER_KIND_LABELS(semantic/preference), 与后端落库两类对齐,
//   情景事件/操作步骤仅存在于运行时面板, 不再作为条目表筛选条件。
// 2026-12-02 22:35:13 小欧 - 删「临期」快捷 chip: 与概览卡片同步, 当前策略下该筛选恒空。

import React from 'react';
import { Button, Input, Select, Space } from 'antd';
import { Colors, FontSize, Spacing } from '@/utils/stepStyles';
import {
  MEMORY_FILTER_KIND_LABELS,
  MEMORY_SCOPE_LABELS,
  MEMORY_SORT_LABELS,
  MEMORY_SOURCE_LABELS,
} from '../constants/labels';
import { memoryLayout } from '../constants/memoryTokens';
import type { MemoryFilters, QuickFilterKey } from '../types';

interface Props {
  filters: MemoryFilters;
  active: QuickFilterKey;
  searchText: string;
  total: number;
  loading: boolean;
  onSearchTextChange: (value: string) => void;
  onFiltersChange: (patch: Partial<MemoryFilters>) => void;
  onQuickPick: (key: QuickFilterKey) => void;
  onReset: () => void;
}

const QUICK_LABELS: Array<{ key: QuickFilterKey; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'candidate', label: '待确认' },
  { key: 'active', label: '已生效' },
  { key: 'superseded', label: '已被取代' },
  { key: 'archived', label: '已归档' },
  { key: 'rejected', label: '已移除' },
  { key: 'low_confidence', label: '低置信' },
];

const toOptions = (labels: Record<string, string>) =>
  Object.entries(labels).map(([value, label]) => ({ value, label }));

const KIND_OPTIONS = toOptions(MEMORY_FILTER_KIND_LABELS);
const SCOPE_OPTIONS = toOptions(MEMORY_SCOPE_LABELS);
const SOURCE_OPTIONS = toOptions(MEMORY_SOURCE_LABELS);
const SORT_OPTIONS = Object.entries(MEMORY_SORT_LABELS).map(
  ([value, label]) => ({
    value,
    label,
  })
);

export const MemoryToolbar: React.FC<Props> = ({
  filters,
  active,
  searchText,
  total,
  loading,
  onSearchTextChange,
  onFiltersChange,
  onQuickPick,
  onReset,
}) => (
  <div style={{ display: 'flex', flexDirection: 'column', gap: Spacing.SM }}>
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: Spacing.SM,
        flexWrap: 'wrap',
      }}
    >
      <Input.Search
        allowClear
        placeholder="搜索标题 / 主题 / 内容"
        style={{ width: memoryLayout.searchWidth }}
        value={searchText}
        onChange={(e) => onSearchTextChange(e.target.value)}
      />
      <Space size={Spacing.XS} wrap>
        {QUICK_LABELS.map((item) => (
          <Button
            key={item.key}
            size="small"
            type={active === item.key ? 'primary' : 'default'}
            onClick={() => onQuickPick(item.key)}
          >
            {item.label}
          </Button>
        ))}
      </Space>
      <span
        style={{
          marginLeft: 'auto',
          color: Colors.TEXT.SECONDARY,
          fontSize: FontSize.SECONDARY,
        }}
      >
        {loading ? '加载中…' : `共 ${total} 条`}
      </span>
    </div>

    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: Spacing.SM,
        flexWrap: 'wrap',
      }}
    >
      <Select
        allowClear
        placeholder="类型"
        style={{ width: memoryLayout.filterWidth }}
        value={filters.kind}
        options={KIND_OPTIONS}
        onChange={(kind) => onFiltersChange({ kind })}
      />
      <Select
        allowClear
        placeholder="范围"
        style={{ width: memoryLayout.filterWidth }}
        value={filters.scope}
        options={SCOPE_OPTIONS}
        onChange={(scope) => onFiltersChange({ scope })}
      />
      <Select
        allowClear
        placeholder="来源"
        style={{ width: memoryLayout.filterWidth }}
        value={filters.source_type}
        options={SOURCE_OPTIONS}
        onChange={(source_type) => onFiltersChange({ source_type })}
      />
      <Select
        style={{ width: memoryLayout.sortWidth }}
        value={filters.sort}
        options={SORT_OPTIONS}
        onChange={(sort) => onFiltersChange({ sort })}
      />
      <Button size="small" type="link" onClick={onReset}>
        重置筛选
      </Button>
    </div>
  </div>
);
