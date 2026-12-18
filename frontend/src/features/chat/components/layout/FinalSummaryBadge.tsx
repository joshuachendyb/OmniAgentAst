// 编辑历史: 2026-12-15 小欧 - 新建位置一终步摘要状态徽标: 纯内联 SVG 图标 + Tooltip, 宽窄屏统一只显图标; pending 旋转/系统减少动态时静态, done/failed 无动效 — 小欧-2026-12-15
// 编辑历史: 2026-12-16 小欧 - status prop 空值由 null 收口为空串(与后端默认 '' 单源, 修 task.api 类型变更后的 TS2322) — 小欧-2026-12-16
// 编辑历史: 2026-12-19 小欧 - Tooltip 浮层两处裸字号 12 归 FontSize.SECONDARY 令牌(浮层字体规范收口, 值不变) — 小欧-2026-12-19
import React from 'react';
import { Tooltip } from 'antd';
import { CHAT_POPOVER } from '@/features/chat/constants/chatPopoverSizes';
import { Colors, FontSize } from '@/utils/stepStyles';
import type { FinalSummaryStatus } from '@/services/api/task.api';

interface FinalSummaryBadgeProps {
  status?: FinalSummaryStatus | '';
  /** 失败归因(可选, 来自 chat_tasks.final_summary_error, Tooltip 内展示) */
  errorMessage?: string | null;
}

interface BadgeSpec {
  label: string;
  detail?: string;
  color: string;
  icon: React.ReactNode;
}

const SVG_PROPS = {
  width: 14,
  height: 14,
  viewBox: '0 0 16 16',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.5,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
  focusable: false,
};

const BADGE_SPEC: Record<'pending' | 'done' | 'failed', BadgeSpec> = {
  pending: {
    label: '终步摘要生成中',
    color: Colors.INFO,
    icon: (
      <svg {...SVG_PROPS}>
        <circle
          className="final-summary-badge__ring"
          cx="8"
          cy="8"
          r="6"
          strokeDasharray="28 10"
        />
      </svg>
    ),
  },
  done: {
    label: '终步摘要保存成功',
    detail: '下次对话可直接复用',
    color: Colors.SUCCESS,
    icon: (
      <svg {...SVG_PROPS}>
        <circle cx="8" cy="8" r="6" />
        <path d="M5 8.2 L7.2 10.4 L11 6.2" />
      </svg>
    ),
  },
  failed: {
    label: '终步摘要生成失败',
    detail: '下次对话将使用原有摘要兜底',
    color: Colors.ERROR,
    icon: (
      <svg {...SVG_PROPS}>
        <circle cx="8" cy="8" r="6" />
        <path d="M8 5.2 L8 8.8" />
        <path d="M8 11.2 L8.01 11.2" />
      </svg>
    ),
  },
};

export function FinalSummaryBadge({
  status,
  errorMessage,
}: FinalSummaryBadgeProps) {
  if (status !== 'pending' && status !== 'done' && status !== 'failed')
    return null;
  const spec = BADGE_SPEC[status];
  const reason = status === 'failed' ? (errorMessage ?? '').trim() : '';
  const tooltip = (
    <div>
      <div>{spec.label}</div>
      {spec.detail ? (
        <div style={{ fontSize: FontSize.SECONDARY, opacity: 0.85 }}>
          {spec.detail}
        </div>
      ) : null}
      {reason ? (
        <div
          style={{
            fontSize: FontSize.SECONDARY,
            opacity: 0.85,
            marginTop: 2,
            maxWidth: CHAT_POPOVER.SUMMARY_TIP_MAX_W,
            wordBreak: 'break-word',
          }}
        >
          原因：{reason}
        </div>
      ) : null}
    </div>
  );
  return (
    <Tooltip title={tooltip} mouseEnterDelay={0.2} trigger={['hover', 'focus']}>
      <span
        role="img"
        aria-label={spec.label}
        tabIndex={0}
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: spec.color,
          backgroundColor: Colors.PANEL_BG,
          padding: '1px 4px',
          borderRadius: 3,
          lineHeight: 1,
          flexShrink: 0,
          cursor: 'default',
          outlineOffset: 2,
          transition: 'color 0.2s',
        }}
      >
        {spec.icon}
      </span>
    </Tooltip>
  );
}
