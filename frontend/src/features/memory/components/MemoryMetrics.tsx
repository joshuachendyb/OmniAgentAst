// 编辑历史: 2026-11-30 opencode - 新建: 置信/重要度迷你条形指标(表格/候选/详情共用),
//   把 0~1 连续量从裸文本升级为可扫视的视觉刻度; 尺寸取 memoryTokens, 色取功能色令牌。
import React from 'react';
import { Colors, FontSize, Spacing } from '@/utils/stepStyles';
import { memoryLayout } from '../constants/memoryTokens';
import { HIGH_CONFIDENCE_THRESHOLD, LOW_CONFIDENCE_THRESHOLD } from '../utils';

const clamp01 = (value: number): number =>
  Math.max(0, Math.min(1, Number.isFinite(value) ? value : 0));

const toneOf = (value: number): string => {
  if (value >= HIGH_CONFIDENCE_THRESHOLD) return Colors.SUCCESS;
  if (value >= LOW_CONFIDENCE_THRESHOLD) return Colors.WAIT_ACTION;
  return Colors.ERROR;
};

export const MetricBar: React.FC<{
  value: number;
  label?: string;
  showValue?: boolean;
}> = ({ value, label, showValue = true }) => {
  const ratio = clamp01(value);
  const percent = Math.round(ratio * 100);
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: Spacing.XS,
      }}
      title={`${label ? `${label} ` : ''}${percent}%`}
    >
      {label && (
        <span
          style={{ fontSize: FontSize.SMALL, color: Colors.TEXT.SECONDARY }}
        >
          {label}
        </span>
      )}
      <div
        style={{
          width: memoryLayout.metricBarWidth,
          height: memoryLayout.metricBarHeight,
          borderRadius: memoryLayout.metricBarRadius,
          background: Colors.BG.TERTIARY,
          border: `${memoryLayout.metricBarBorder}px solid ${Colors.BORDER.LIGHT}`,
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            width: `${percent}%`,
            height: '100%',
            background: toneOf(ratio),
          }}
        />
      </div>
      {showValue && (
        <span
          style={{
            fontSize: FontSize.SMALL,
            color: Colors.TEXT.PRIMARY,
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          {percent}
        </span>
      )}
    </div>
  );
};

/** 置信在上、重要在下：两行同一刻度，避免并排挤压表格列宽。 */
export const MetricPair: React.FC<{
  confidence: number;
  importance: number;
}> = ({ confidence, importance }) => (
  <div style={{ display: 'flex', flexDirection: 'column', gap: Spacing.XS }}>
    <MetricBar value={confidence} label="置信" />
    <MetricBar value={importance} label="重要" />
  </div>
);
