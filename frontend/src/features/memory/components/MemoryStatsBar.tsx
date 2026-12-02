// 编辑历史: 2026-11-30 opencode - 新建: 记忆健康度概览条(待确认/生效/拒绝/取代/临期/低置信),
//   卡片即筛选入口, 与工具栏快捷视图共享 QuickFilterKey; 用原生 button 承载可键盘操作,
//   不再把「概览」做成纯装饰数字。

// 2026-12-02 opencode - 标签术语统一: 条目→记忆条目、生效中→已生效、已拒绝→已移除; 仅卡片文案。

import React from 'react';
import type { MemoryStats } from '@/services/api/memory.api';
import {
  Colors,
  FontSize,
  FontWeight,
  Radius,
  Spacing,
} from '@/utils/stepStyles';
import { LineHeight } from '@/theme/spacing';
import { memoryLayout } from '../constants/memoryTokens';
import type { QuickFilterKey } from '../types';

interface Props {
  stats: MemoryStats | null;
  active: QuickFilterKey;
  loading: boolean;
  onPick: (key: QuickFilterKey) => void;
}

interface StatCard {
  key: QuickFilterKey;
  label: string;
  value: number;
  tone: string;
}

const buildCards = (stats: MemoryStats | null): StatCard[] => {
  const byStatus = stats?.by_status ?? {};
  return [
    {
      key: 'all',
      label: '全部记忆条目',
      value: stats?.total ?? 0,
      tone: Colors.TEXT.STRONG,
    },
    {
      key: 'candidate',
      label: '待确认',
      value: byStatus.candidate ?? 0,
      tone: Colors.WAIT_ACTION,
    },
    {
      key: 'active',
      label: '已生效',
      value: byStatus.active ?? 0,
      tone: Colors.SUCCESS,
    },
    {
      key: 'rejected',
      label: '已移除',
      value: byStatus.rejected ?? 0,
      tone: Colors.ERROR,
    },
    {
      key: 'superseded',
      label: '已被取代',
      value: byStatus.superseded ?? 0,
      tone: Colors.TEXT.MUTED,
    },
    {
      key: 'expiring',
      label: '临期(7天)',
      value: stats?.expiring_soon ?? 0,
      tone: Colors.ORANGE_RED,
    },
    {
      key: 'low_confidence',
      label: '低置信',
      value: stats?.low_confidence ?? 0,
      tone: Colors.WARNING_BRIGHT,
    },
  ];
};

export const MemoryStatsBar: React.FC<Props> = ({
  stats,
  active,
  loading,
  onPick,
}) => {
  const cards = buildCards(stats);
  return (
    <div
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        gap: Spacing.MD,
        marginBottom: Spacing.MD,
      }}
    >
      {cards.map((card) => {
        const selected = card.key === active;
        return (
          <button
            key={card.key}
            type="button"
            aria-pressed={selected}
            onClick={() => onPick(card.key)}
            style={{
              flex: `1 1 ${memoryLayout.statCardMinWidth}px`,
              minWidth: memoryLayout.statCardMinWidth,
              padding: `${Spacing.MD}px ${Spacing.LG}px`,
              textAlign: 'left',
              cursor: 'pointer',
              borderRadius: Radius.LG,
              border: `1px solid ${selected ? Colors.PRIMARY : Colors.BORDER.LIGHT}`,
              background: selected ? Colors.BG.SELECTED : Colors.BG.PRIMARY,
            }}
          >
            <div
              style={{
                fontSize: FontSize.SECONDARY,
                color: Colors.TEXT.SECONDARY,
                lineHeight: LineHeight.BODY,
              }}
            >
              {card.label}
            </div>
            <div
              style={{
                fontSize: FontSize.TITLE,
                fontWeight: FontWeight.BOLD,
                color: card.tone,
                lineHeight: LineHeight.DENSE,
                fontVariantNumeric: 'tabular-nums',
              }}
            >
              {loading && !stats ? '—' : card.value}
            </div>
          </button>
        );
      })}
    </div>
  );
};
