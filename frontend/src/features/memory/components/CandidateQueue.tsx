// 编辑历史: 2026-11-30 小欧 - 新建: 记忆待确认队列(多选批量确认/拒绝 + 二次确认);
//   确认/拒绝结果以后端 changed 为准回显, 不用前端乐观状态替代真实结果。
// 2026-11-30 opencode - 与条目表信息对齐: 补置信/重要迷你条、scope_ref 常显、详情入口;
//   尺寸收敛到 memoryTokens, 空态/总数用真实计数。

// 2026-12-02 opencode - 术语统一: 候选→待确认记忆、通过→确认、已拒绝→已移除; 仅展示文案, 交互与批量契约不变。

import React from 'react';
import { Button, Empty, Popconfirm, Space, Table, Tag, Typography } from 'antd';
import type { MemoryItem } from '@/services/api/memory.api';
import { formatTimestampSec } from '@/utils/time';
import { Colors, FontSize, FontWeight, Spacing } from '@/utils/stepStyles';
import {
  MEMORY_KIND_COLORS,
  MEMORY_KIND_LABELS,
  MEMORY_SCOPE_LABELS,
  MEMORY_SOURCE_LABELS,
  memoryLabelOf,
} from '../constants/labels';
import { memoryLayout, memoryPagination } from '../constants/memoryTokens';
import { MetricPair } from './MemoryMetrics';

interface Props {
  items: MemoryItem[];
  loading: boolean;
  busy: boolean;
  selectedHandles: string[];
  onSelect: (ids: string[]) => void;
  onConfirm: (ids: string[]) => void;
  onReject: (ids: string[]) => void;
  onDetail: (item: MemoryItem) => void;
}

export const CandidateQueue: React.FC<Props> = ({
  items,
  loading,
  busy,
  selectedHandles,
  onSelect,
  onConfirm,
  onReject,
  onDetail,
}) => {
  const selectedCount = selectedHandles.length;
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
          共 {items.length} 条待确认，已选 {selectedCount} 条
        </span>
        <Space size={Spacing.SM}>
          <Popconfirm
            title={`确认选中的 ${selectedCount} 条？`}
            description="确认后进入已生效记忆，参与后续注入。"
            okText="确认"
            cancelText="取消"
            disabled={busy || selectedCount === 0}
            onConfirm={() => onConfirm(selectedHandles)}
          >
            <Button
              type="primary"
              size="small"
              loading={busy}
              disabled={selectedCount === 0}
            >
              批量确认
            </Button>
          </Popconfirm>
          <Popconfirm
            title={`拒绝选中的 ${selectedCount} 条？`}
            description="拒绝后置为已移除，不再参与注入。"
            okText="确认拒绝"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            disabled={busy || selectedCount === 0}
            onConfirm={() => onReject(selectedHandles)}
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
        rowKey="mem_handle"
        loading={loading}
        dataSource={items}
        scroll={{ x: memoryLayout.candidateTableMinWidth }}
        rowSelection={{
          selectedRowKeys: selectedHandles,
          onChange: (keys) => onSelect(keys.map((key) => String(key))),
        }}
        pagination={{
          pageSize: memoryPagination.defaultPageSize,
          showSizeChanger: true,
          pageSizeOptions: memoryPagination.pageSizeOptions,
          showTotal: (value) => `共 ${value} 条`,
        }}
        locale={{
          emptyText: (
            <Empty description="当前无待确认记忆；待确认记忆由记忆写入工具产生" />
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
          title="置信 / 重要"
          render={(_, item: MemoryItem) => (
            <MetricPair
              confidence={item.confidence}
              importance={item.importance}
            />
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
            <Button type="link" size="small" onClick={() => onDetail(item)}>
              详情
            </Button>
          )}
        />
      </Table>
    </div>
  );
};
