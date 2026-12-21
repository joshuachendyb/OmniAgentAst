// 编辑历史: 2026-11-30 小沈 - 新建: 记忆条目详情抽屉(概览/结构化/溯源/有效性/使用/审计六区),
//   把此前只躺在数据里的 source_ref/validity/superseded_by/last_used_at/content_hash 显式呈现;
//   操作复用 MemoryItemActions, 审计复用后端 listItemAudit, 抽屉不另造状态。
// 2026-12-02 21:45:21 小欧 - 溯源区补范围引用(scope_ref): 表格范围列只留 scope 标签, 会话ID 在此完整可见。
// 2026-12-03 小欧 - 接入编辑: 新增 onEdit 透传 MemoryItemActions, 详情抽屉可直接编辑正文/标题/主题。
// 2026-12-03 opencode - 接入彻底删除: 新增 onPurge 透传 MemoryItemActions, 详情抽屉可直接物理删除(不可恢复)。
// 2026-12-21 小欧 - 补登近10天变更条目: 近10天同批浮层常量收口波及(值零变化), 仅补登历史条目, 行为不变 — 小欧-2026-12-21

import React, { useEffect, useState } from 'react';
import { Alert, Drawer, Spin, Tag, Timeline, Typography } from 'antd';
import type { MemoryAuditEntry, MemoryItem } from '@/services/api/memory.api';
import { memoryApi } from '@/services/api/memory.api';
import { formatTimestampSec } from '@/utils/time';
import {
  Colors,
  FontFamily,
  FontSize,
  FontWeight,
  Radius,
  Size,
  Spacing,
} from '@/utils/stepStyles';
import {
  MEMORY_AUDIT_ACTION_LABELS,
  MEMORY_KIND_COLORS,
  MEMORY_KIND_LABELS,
  MEMORY_SCOPE_COLORS,
  MEMORY_SCOPE_LABELS,
  MEMORY_SOURCE_COLORS,
  MEMORY_SOURCE_LABELS,
  MEMORY_STATUS_LABELS,
  memoryAuditColor,
  memoryAuditTagColor,
  memoryLabelOf,
  memoryStatusColor,
} from '../constants/labels';
import { memoryLayout } from '../constants/memoryTokens';
import { MemoryItemActions } from './MemoryItemActions';
import { MetricPair } from './MemoryMetrics';
import { memorySignals, prettyStructured } from '../utils';

interface Props {
  item: MemoryItem | null;
  open: boolean;
  busy: boolean;
  onClose: () => void;
  onConfirm: (memHandle: string) => void;
  onReject: (memHandle: string) => void;
  onFeedback: (memHandle: string, accepted: boolean) => void;
  onEdit?: (item: MemoryItem) => void;
  onDelete: (memHandle: string) => void;
  onPurge: (memHandle: string) => void;
  onRestore: (memHandle: string) => void;
}

const Section: React.FC<{ title: string; children: React.ReactNode }> = ({
  title,
  children,
}) => (
  <div style={{ marginTop: Spacing.XL }}>
    <div
      style={{
        fontSize: FontSize.PRIMARY,
        fontWeight: FontWeight.BOLD,
        color: Colors.TEXT.STRONG,
        marginBottom: Spacing.SM,
      }}
    >
      {title}
    </div>
    {children}
  </div>
);

const Field: React.FC<{ label: string; children: React.ReactNode }> = ({
  label,
  children,
}) => (
  <div
    style={{
      display: 'grid',
      gridTemplateColumns: `${memoryLayout.detailLabelWidth}px 1fr`,
      gap: Spacing.SM,
      padding: `${Spacing.XS}px 0`,
      alignItems: 'start',
    }}
  >
    <span
      style={{ fontSize: FontSize.SECONDARY, color: Colors.TEXT.SECONDARY }}
    >
      {label}
    </span>
    <span
      style={{
        fontSize: FontSize.SECONDARY,
        color: Colors.TEXT.PRIMARY,
        wordBreak: 'break-all',
      }}
    >
      {children}
    </span>
  </div>
);

const summarizeAudit = (raw: string | null): string => {
  if (!raw) return '';
  try {
    const obj = JSON.parse(raw) as Record<string, unknown>;
    const keys = [
      'status',
      'confidence',
      'importance',
      'accepted',
      'use_count',
    ];
    const parts = keys
      .filter((key) => obj[key] !== undefined && obj[key] !== null)
      .map((key) => `${key}=${String(obj[key])}`);
    return parts.join(' · ');
  } catch {
    return raw;
  }
};

export const MemoryItemDetailDrawer: React.FC<Props> = ({
  item,
  open,
  busy,
  onClose,
  onConfirm,
  onReject,
  onFeedback,
  onEdit,
  onDelete,
  onPurge,
  onRestore,
}) => {
  const memHandle = item?.mem_handle;
  const [entries, setEntries] = useState<MemoryAuditEntry[]>([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !memHandle) {
      setEntries([]);
      setAuditError(null);
      return;
    }
    let alive = true;
    setAuditLoading(true);
    setAuditError(null);
    memoryApi
      .listItemAudit(memHandle)
      .then((rows) => {
        if (alive) setEntries(rows);
      })
      .catch((error) => {
        if (alive) {
          setAuditError(error instanceof Error ? error.message : String(error));
          setEntries([]);
        }
      })
      .finally(() => {
        if (alive) setAuditLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [open, memHandle]);

  const structured = prettyStructured(item?.structured);

  return (
    <Drawer
      open={open}
      onClose={onClose}
      width={memoryLayout.detailDrawerWidth}
      title={item ? item.title : '记忆条目详情'}
      footer={
        item ? (
          <MemoryItemActions
            item={item}
            busy={busy}
            variant="button"
            showDetail={false}
            onConfirm={onConfirm}
            onReject={onReject}
            onFeedback={onFeedback}
            onEdit={onEdit}
            onDelete={onDelete}
            onPurge={onPurge}
            onRestore={onRestore}
            onDetail={() => undefined}
          />
        ) : null
      }
    >
      {!item ? null : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: Spacing.XS }}>
            <Tag color={memoryStatusColor(item.status)}>
              {memoryLabelOf(MEMORY_STATUS_LABELS, item.status)}
            </Tag>
            <Tag color={MEMORY_KIND_COLORS[item.kind]}>
              {memoryLabelOf(MEMORY_KIND_LABELS, item.kind)}
            </Tag>
            <Tag color={MEMORY_SCOPE_COLORS[item.scope]}>
              {memoryLabelOf(MEMORY_SCOPE_LABELS, item.scope)}
            </Tag>
            <Tag color={MEMORY_SOURCE_COLORS[item.source_type]}>
              {memoryLabelOf(MEMORY_SOURCE_LABELS, item.source_type)}
            </Tag>
            {memorySignals(item).map((signal) => (
              <Tag key={signal.key} color={signal.color}>
                {signal.label}
              </Tag>
            ))}
          </div>

          <Section title="概览">
            <MetricPair
              confidence={item.confidence}
              importance={item.importance}
            />
            <Typography.Paragraph
              style={{
                marginTop: Spacing.MD,
                marginBottom: 0,
                color: Colors.TEXT.PRIMARY,
                whiteSpace: 'pre-wrap',
              }}
              copyable={{ text: item.content }}
            >
              {item.content}
            </Typography.Paragraph>
          </Section>

          <Section title="结构化事实">
            {structured ? (
              <pre
                className="panel-scroll"
                style={{
                  margin: 0,
                  padding: Spacing.MD,
                  maxHeight: Size.PARAMS_PANEL_MAX_H,
                  overflow: 'auto',
                  background: Colors.BG.SECONDARY,
                  border: `1px solid ${Colors.BORDER.LIGHT}`,
                  borderRadius: Radius.SM,
                  fontFamily: FontFamily.MONO,
                  fontSize: FontSize.CODE,
                  whiteSpace: 'pre-wrap',
                }}
              >
                {structured}
              </pre>
            ) : (
              <Alert type="info" showIcon message="该条无结构化字段" />
            )}
          </Section>

          <Section title="溯源">
            <Field label="来源类型">
              {memoryLabelOf(MEMORY_SOURCE_LABELS, item.source_type)}
            </Field>
            <Field label="来源引用">{item.source_ref || '—'}</Field>
            <Field label="范围引用">{item.scope_ref || '—'}</Field>
            <Field label="主题">{item.subject || '—'}</Field>
            <Field label="内容指纹">
              <span style={{ fontFamily: FontFamily.MONO }}>
                {item.content_hash || '—'}
              </span>
            </Field>
            <Field label="记录时间">
              {formatTimestampSec(item.recorded_at) || item.recorded_at}
            </Field>
          </Section>

          <Section title="有效性">
            <Field label="生效起始">{item.valid_from || '—'}</Field>
            <Field label="生效截止">{item.valid_to || '长期有效'}</Field>
            <Field label="被谁取代">{item.superseded_by || '—'}</Field>
          </Section>

          <Section title="使用情况">
            <Field label="使用次数">{item.use_count}</Field>
            <Field label="最近使用">
              {item.last_used_at
                ? formatTimestampSec(item.last_used_at) || item.last_used_at
                : '从未使用'}
            </Field>
          </Section>

          <Section title="审计链">
            {auditLoading ? (
              <Spin />
            ) : auditError ? (
              <Alert
                type="error"
                showIcon
                message="审计加载失败"
                description={auditError}
              />
            ) : entries.length === 0 ? (
              <Alert type="info" showIcon message="暂无审计记录" />
            ) : (
              <Timeline
                items={entries.map((entry) => {
                  const summary = summarizeAudit(entry.after_json);
                  return {
                    color: memoryAuditColor(entry.action),
                    children: (
                      <div>
                        <div
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            flexWrap: 'wrap',
                            gap: Spacing.XS,
                          }}
                        >
                          <Tag color={memoryAuditTagColor(entry.action)}>
                            {MEMORY_AUDIT_ACTION_LABELS[entry.action] ??
                              entry.action}
                          </Tag>
                          <span style={{ color: Colors.TEXT.STRONG }}>
                            {entry.actor}
                          </span>
                          <span
                            style={{
                              color: Colors.TEXT.SECONDARY,
                              fontSize: FontSize.SECONDARY,
                            }}
                          >
                            {formatTimestampSec(entry.created_at) ||
                              entry.created_at}
                          </span>
                        </div>
                        <div
                          style={{
                            color: Colors.TEXT.SECONDARY,
                            fontSize: FontSize.SECONDARY,
                            marginTop: Spacing.XS,
                          }}
                        >
                          {summary || '—'}
                        </div>
                      </div>
                    ),
                  };
                })}
              />
            )}
          </Section>
        </>
      )}
    </Drawer>
  );
};
