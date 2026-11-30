// 编辑历史: 2026-11-30 小欧 - 新建: 记忆候选队列(多选批量通过/拒绝 + 二次确认);
//   通过/拒绝结果以后端 changed 为准回显, 不用前端乐观状态替代真实结果。
import React from 'react';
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
import { Colors, FontSize, Spacing } from '@/utils/stepStyles';
import {
  MEMORY_KIND_LABELS,
  MEMORY_SCOPE_LABELS,
  MEMORY_SOURCE_LABELS,
  memoryLabelOf,
} from '../constants/labels';

interface Props {
  items: MemoryItem[];
  loading: boolean;
  busy: boolean;
  selectedIds: string[];
  onSelect: (ids: string[]) => void;
  onConfirm: (ids: string[]) => void;
  onReject: (ids: string[]) => void;
}

export const CandidateQueue: React.FC<Props> = ({
  items,
  loading,
  busy,
  selectedIds,
  onSelect,
  onConfirm,
  onReject,
}) => {
  const selectedCount = selectedIds.length;
  return (
    <div>
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: Spacing.SM,
          marginBottom: Spacing.SM,
          flexWrap: 'wrap',
        }}
      >
        <span
          style={{ color: Colors.TEXT.SECONDARY, fontSize: FontSize.SECONDARY }}
        >
          共 {items.length} 条候选，已选 {selectedCount} 条
        </span>
        <Space size={Spacing.SM}>
          <Popconfirm
            title={`通过选中的 ${selectedCount} 条候选？`}
            description="通过后进入生效记忆，参与后续注入。"
            okText="确认通过"
            cancelText="取消"
            disabled={busy || selectedCount === 0}
            onConfirm={() => onConfirm(selectedIds)}
          >
            <Button
              type="primary"
              size="small"
              loading={busy}
              disabled={selectedCount === 0}
            >
              批量通过
            </Button>
          </Popconfirm>
          <Popconfirm
            title={`拒绝选中的 ${selectedCount} 条候选？`}
            description="拒绝后置为 rejected，不再参与注入。"
            okText="确认拒绝"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            disabled={busy || selectedCount === 0}
            onConfirm={() => onReject(selectedIds)}
          >
            <Button
              danger
              size="small"
              loading={busy}
              disabled={selectedCount === 0}
            >
              批量拒绝
            </Button>
          </Popconfirm>
        </Space>
      </div>
      <Table<MemoryItem>
        rowKey="id"
        size="small"
        loading={loading}
        dataSource={items}
        scroll={{ x: 980 }}
        rowSelection={{
          selectedRowKeys: selectedIds,
          onChange: (keys) => onSelect(keys.map((key) => String(key))),
        }}
        pagination={{ pageSize: 20, size: 'small', showSizeChanger: true }}
        locale={{
          emptyText: (
            <Empty description="当前无待确认候选；候选由记忆写入工具产生" />
          ),
        }}
      >
        <Table.Column
          title="主题"
          width={140}
          render={(_, item: MemoryItem) => item.subject || '—'}
        />
        <Table.Column
          title="内容"
          render={(_, item: MemoryItem) => (
            <Space direction="vertical" size={0} style={{ maxWidth: 520 }}>
              <span style={{ color: Colors.TEXT.STRONG, fontWeight: 500 }}>
                {item.title}
              </span>
              <Typography.Text
                type="secondary"
                ellipsis={{ tooltip: item.content }}
                style={{ maxWidth: 520, fontSize: FontSize.SECONDARY }}
              >
                {item.content}
              </Typography.Text>
            </Space>
          )}
        />
        <Table.Column
          title="类型"
          width={84}
          render={(_, item: MemoryItem) => (
            <Tag>{memoryLabelOf(MEMORY_KIND_LABELS, item.kind)}</Tag>
          )}
        />
        <Table.Column
          title="范围"
          width={84}
          render={(_, item: MemoryItem) => (
            <Tooltip title={item.scope_ref || undefined}>
              <span>{memoryLabelOf(MEMORY_SCOPE_LABELS, item.scope)}</span>
            </Tooltip>
          )}
        />
        <Table.Column
          title="来源"
          width={96}
          render={(_, item: MemoryItem) =>
            memoryLabelOf(MEMORY_SOURCE_LABELS, item.source_type)
          }
        />
        <Table.Column
          title="记录时间"
          width={150}
          render={(_, item: MemoryItem) =>
            formatTimestampSec(item.recorded_at) || '—'
          }
        />
      </Table>
    </div>
  );
};
