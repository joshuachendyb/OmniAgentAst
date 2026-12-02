// 编辑历史: 2026-11-30 小欧 - 新建: 记忆条目表(状态/类型/范围筛选 + 删除 + 采纳/纠正);
//   筛选参数原样下传后端, 前端不复制检索与打分逻辑。
// 2026-11-30 opencode - 操作按状态分流: 候选=通过/拒绝, 生效=采纳/纠正/删除, 已移除=恢复, 各类均可查审计;
//   新增「置信/重要」列暴露治理信号; 计数提示 500 条上限, 避免误以为全量。
// 2026-11-30 opencode - 重写为服务端分页表格: 真实 total 分页、行级 pending、多选批量(删除/恢复/采纳/纠正)、
//   置信重要改迷你条、异常信号列 + 行底色、scope_ref 常显、魔法数字收敛到 memoryTokens、操作抽公共组件。
// 2026-11-30 opencode - 修复: 所选行存在 pending 时禁用批量按钮, 防重复提交。

// 2026-12-02 opencode - 术语统一: 软删除→删除、已拒绝→已移除; 仅展示文案, 分页与批量契约不变。

import React, { useMemo } from 'react';
import {
  Button,
  Empty,
  Popconfirm,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
} from 'antd';
import type { MemoryItem } from '@/services/api/memory.api';
import { formatTimestampSec } from '@/utils/time';
import {
  Colors,
  FontSize,
  FontWeight,
  Radius,
  Spacing,
} from '@/utils/stepStyles';
import {
  MEMORY_KIND_COLORS,
  MEMORY_KIND_LABELS,
  MEMORY_SCOPE_LABELS,
  MEMORY_SOURCE_LABELS,
  MEMORY_STATUS_LABELS,
  memoryLabelOf,
  memoryStatusColor,
} from '../constants/labels';
import { memoryLayout, memoryPagination } from '../constants/memoryTokens';
import { MemoryItemActions } from './MemoryItemActions';
import { MetricPair } from './MemoryMetrics';
import { isAnomalous, memorySignals } from '../utils';

interface Props {
  items: MemoryItem[];
  loading: boolean;
  total: number;
  page: number;
  pageSize: number;
  pendingHandles: string[];
  selectedHandles: string[];
  onPageChange: (page: number, pageSize: number) => void;
  onSelect: (ids: string[]) => void;
  onConfirm: (ids: string[]) => void;
  onReject: (ids: string[]) => void;
  onDelete: (memHandle: string) => void;
  onRestore: (memHandle: string) => void;
  onFeedback: (memHandle: string, accepted: boolean) => void;
  onBatchDelete: (ids: string[]) => void;
  onBatchRestore: (ids: string[]) => void;
  onBatchFeedback: (ids: string[], accepted: boolean) => void;
  onDetail: (item: MemoryItem) => void;
}

export const MemoryItemTable: React.FC<Props> = ({
  items,
  loading,
  total,
  page,
  pageSize,
  pendingHandles,
  selectedHandles,
  onPageChange,
  onSelect,
  onConfirm,
  onReject,
  onDelete,
  onRestore,
  onFeedback,
  onBatchDelete,
  onBatchRestore,
  onBatchFeedback,
  onDetail,
}) => {
  const pendingSet = useMemo(() => new Set(pendingHandles), [pendingHandles]);
  const selectedItems = useMemo(
    () => items.filter((item) => selectedHandles.includes(item.mem_handle)),
    [items, selectedHandles]
  );
  const allRejected =
    selectedItems.length > 0 &&
    selectedItems.every((item) => item.status === 'rejected');
  const allActive =
    selectedItems.length > 0 &&
    selectedItems.every((item) => item.status === 'active');
  const selectedCount = selectedHandles.length;
  const batchPending = selectedHandles.some((id) => pendingSet.has(id));

  return (
    <div>
      {selectedCount > 0 && (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: Spacing.SM,
            flexWrap: 'wrap',
            padding: `${Spacing.SM}px ${Spacing.MD}px`,
            marginBottom: Spacing.SM,
            background: Colors.BG.SELECTED,
            borderRadius: Radius.SM,
          }}
        >
          <span
            style={{ color: Colors.TEXT.PRIMARY, fontSize: FontSize.SECONDARY }}
          >
            已选 {selectedCount} 条
          </span>
          <Popconfirm
            title={`删除选中的 ${selectedCount} 条？`}
            description="保留审计链，可在「已移除」筛选中恢复。"
            okText="确认删除"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            onConfirm={() => onBatchDelete(selectedHandles)}
          >
            <Button size="small" danger disabled={batchPending}>
              批量删除
            </Button>
          </Popconfirm>
          <Button
            size="small"
            disabled={batchPending || !allActive}
            onClick={() => onBatchFeedback(selectedHandles, true)}
          >
            批量采纳
          </Button>
          <Button
            size="small"
            danger
            disabled={batchPending || !allActive}
            onClick={() => onBatchFeedback(selectedHandles, false)}
          >
            批量纠正
          </Button>
          <Button
            size="small"
            disabled={batchPending || !allRejected}
            onClick={() => onBatchRestore(selectedHandles)}
          >
            批量恢复
          </Button>
          <Button size="small" type="link" onClick={() => onSelect([])}>
            取消选择
          </Button>
        </div>
      )}

      <Table<MemoryItem>
        rowKey="mem_handle"
        loading={loading}
        dataSource={items}
        scroll={{ x: memoryLayout.tableMinWidth }}
        rowSelection={{
          selectedRowKeys: selectedHandles,
          onChange: (keys) => onSelect(keys.map((key) => String(key))),
        }}
        onRow={(item) =>
          isAnomalous(item)
            ? { style: { background: Colors.BG.WARNING_LIGHT } }
            : {}
        }
        pagination={{
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          pageSizeOptions: memoryPagination.pageSizeOptions,
          showTotal: (value) => `共 ${value} 条`,
          onChange: onPageChange,
        }}
        locale={{
          emptyText: (
            <Empty description="无匹配记忆条目（试试重置筛选或更换搜索关键词）" />
          ),
        }}
      >
        <Table.Column
          title="内容"
          render={(_, item: MemoryItem) => (
            <Space
              direction="vertical"
              size={0}
              style={{ maxWidth: memoryLayout.contentMaxWidth }}
            >
              <span
                style={{
                  color: Colors.TEXT.STRONG,
                  fontWeight: FontWeight.MEDIUM,
                }}
              >
                {item.title}
              </span>
              <Typography.Text
                type="secondary"
                ellipsis={{ tooltip: item.content }}
                style={{
                  maxWidth: memoryLayout.contentMaxWidth,
                  fontSize: FontSize.SECONDARY,
                }}
              >
                {item.content}
              </Typography.Text>
            </Space>
          )}
        />
        <Table.Column
          title="状态"
          render={(_, item: MemoryItem) => (
            <Tag color={memoryStatusColor(item.status)}>
              {memoryLabelOf(MEMORY_STATUS_LABELS, item.status)}
            </Tag>
          )}
        />
        <Table.Column
          title="类型"
          render={(_, item: MemoryItem) => (
            <Tag color={MEMORY_KIND_COLORS[item.kind]}>
              {memoryLabelOf(MEMORY_KIND_LABELS, item.kind)}
            </Tag>
          )}
        />
        <Table.Column
          title="范围"
          render={(_, item: MemoryItem) => (
            <Space direction="vertical" size={0}>
              <span>{memoryLabelOf(MEMORY_SCOPE_LABELS, item.scope)}</span>
              {item.scope_ref && (
                <Typography.Text
                  type="secondary"
                  ellipsis={{ tooltip: item.scope_ref }}
                  style={{
                    maxWidth: memoryLayout.scopeRefMaxWidth,
                    fontSize: FontSize.SMALL,
                  }}
                >
                  {item.scope_ref}
                </Typography.Text>
              )}
            </Space>
          )}
        />
        <Table.Column
          title="来源"
          render={(_, item: MemoryItem) =>
            memoryLabelOf(MEMORY_SOURCE_LABELS, item.source_type)
          }
        />
        <Table.Column
          title="信号"
          render={(_, item: MemoryItem) => {
            const signals = memorySignals(item);
            if (signals.length === 0) return '—';
            return (
              <Space size={Spacing.XS} wrap>
                {signals.map((signal) => (
                  <Tag key={signal.key} color={signal.color}>
                    {signal.label}
                  </Tag>
                ))}
              </Space>
            );
          }}
        />
        <Table.Column
          title="置信 / 重要"
          render={(_, item: MemoryItem) => (
            <MetricPair
              confidence={item.confidence}
              importance={item.importance}
            />
          )}
        />
        <Table.Column
          title="使用"
          align="right"
          render={(_, item: MemoryItem) => (
            <Tooltip
              title={
                item.last_used_at
                  ? `最近使用：${formatTimestampSec(item.last_used_at) || item.last_used_at}`
                  : '尚未被使用'
              }
            >
              <span>{item.use_count}</span>
            </Tooltip>
          )}
        />
        <Table.Column
          title="记录时间"
          render={(_, item: MemoryItem) =>
            formatTimestampSec(item.recorded_at) || '—'
          }
        />
        <Table.Column
          title="操作"
          render={(_, item: MemoryItem) => (
            <MemoryItemActions
              item={item}
              busy={pendingSet.has(item.mem_handle)}
              onConfirm={(id) => onConfirm([id])}
              onReject={(id) => onReject([id])}
              onFeedback={onFeedback}
              onDelete={onDelete}
              onRestore={onRestore}
              onDetail={onDetail}
            />
          )}
        />
      </Table>
    </div>
  );
};
