// 编辑历史: 2026-11-30 小欧 - 新建: 记忆条目表(状态/类型/范围筛选 + 软删除 + 采纳/纠正);
//   筛选参数原样下传后端, 前端不复制检索与打分逻辑。
// 2026-11-30 opencode - 操作按状态分流: 候选=通过/拒绝, 生效=采纳/纠正/删除, 已拒绝=恢复, 各类均可查审计;
//   新增「置信/重要」列暴露治理信号; 计数提示 500 条上限, 避免误以为全量。
import React from 'react';
import {
  Button,
  Empty,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
} from 'antd';
import type { MemoryItem, MemoryListParams } from '@/services/api/memory.api';
import { formatTimestampSec } from '@/utils/time';
import { Colors, FontSize, Spacing } from '@/utils/stepStyles';
import {
  MEMORY_KIND_LABELS,
  MEMORY_SCOPE_LABELS,
  MEMORY_SOURCE_LABELS,
  MEMORY_STATUS_LABELS,
  memoryLabelOf,
  memoryStatusColor,
} from '../constants/labels';

/** 条目列表单次拉取上限，与后端 memory_routes.list_items 的 limit 上限保持一致。 */
const LIST_LIMIT = 500;

interface Props {
  items: MemoryItem[];
  loading: boolean;
  busy: boolean;
  filters: MemoryListParams;
  onFilterChange: (patch: Partial<MemoryListParams>) => void;
  onConfirm: (itemIds: string[]) => void;
  onReject: (itemIds: string[]) => void;
  onDelete: (itemId: string) => void;
  onRestore: (itemId: string) => void;
  onFeedback: (itemId: string, accepted: boolean) => void;
  onViewAudit: (itemId: string) => void;
}

const toOptions = (labels: Record<string, string>) =>
  Object.entries(labels).map(([value, label]) => ({ value, label }));

const STATUS_OPTIONS = toOptions(MEMORY_STATUS_LABELS);
const KIND_OPTIONS = toOptions(MEMORY_KIND_LABELS);
const SCOPE_OPTIONS = toOptions(MEMORY_SCOPE_LABELS);

export const MemoryItemTable: React.FC<Props> = ({
  items,
  loading,
  busy,
  filters,
  onFilterChange,
  onConfirm,
  onReject,
  onDelete,
  onRestore,
  onFeedback,
  onViewAudit,
}) => {
  const hasFilter = Boolean(filters.status || filters.kind || filters.scope);
  const reachedLimit = items.length >= LIST_LIMIT;

  const renderActions = (item: MemoryItem) => {
    const auditButton = (
      <Button
        type="link"
        size="small"
        onClick={() => onViewAudit(item.id)}
      >
        审计
      </Button>
    );
    if (item.status === 'candidate') {
      return (
        <Space size={Spacing.XS}>
          <Popconfirm
            title="通过该候选？"
            description="通过后进入生效记忆，参与后续注入。"
            okText="确认通过"
            cancelText="取消"
            disabled={busy}
            onConfirm={() => onConfirm([item.id])}
          >
            <Button type="link" size="small" disabled={busy}>
              通过
            </Button>
          </Popconfirm>
          <Popconfirm
            title="拒绝该候选？"
            description="拒绝后置为已拒绝，不再参与注入，可在「已拒绝」中恢复。"
            okText="确认拒绝"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            disabled={busy}
            onConfirm={() => onReject([item.id])}
          >
            <Button type="link" size="small" danger disabled={busy}>
              拒绝
            </Button>
          </Popconfirm>
          {auditButton}
        </Space>
      );
    }
    if (item.status === 'active') {
      return (
        <Space size={Spacing.XS}>
          <Button
            type="link"
            size="small"
            disabled={busy}
            onClick={() => onFeedback(item.id, true)}
          >
            采纳
          </Button>
          <Popconfirm
            title="标记为纠正？"
            description="会降低该条重要性；连续被纠正两次以上降为候选待复核。"
            okText="确认纠正"
            cancelText="取消"
            disabled={busy}
            onConfirm={() => onFeedback(item.id, false)}
          >
            <Button type="link" size="small" danger disabled={busy}>
              纠正
            </Button>
          </Popconfirm>
          <Popconfirm
            title="软删除该条记忆？"
            description="保留审计链，可在「已拒绝」筛选中恢复。"
            okText="确认删除"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            disabled={busy}
            onConfirm={() => onDelete(item.id)}
          >
            <Button type="link" size="small" danger disabled={busy}>
              删除
            </Button>
          </Popconfirm>
          {auditButton}
        </Space>
      );
    }
    if (item.status === 'rejected') {
      return (
        <Space size={Spacing.XS}>
          <Popconfirm
            title="恢复该条记忆？"
            description="恢复到候选队列，需再次通过才会生效；安全拒绝的脱敏壳不可恢复。"
            okText="确认恢复"
            cancelText="取消"
            disabled={busy}
            onConfirm={() => onRestore(item.id)}
          >
            <Button type="link" size="small" disabled={busy}>
              恢复
            </Button>
          </Popconfirm>
          {auditButton}
        </Space>
      );
    }
    return <Space size={Spacing.XS}>{auditButton}</Space>;
  };
  return (
    <div>
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: Spacing.SM,
          marginBottom: Spacing.SM,
          flexWrap: 'wrap',
        }}
      >
        <Select
          allowClear
          size="small"
          placeholder="状态"
          style={{ width: 110 }}
          value={filters.status}
          options={STATUS_OPTIONS}
          onChange={(status) => onFilterChange({ status })}
        />
        <Select
          allowClear
          size="small"
          placeholder="类型"
          style={{ width: 110 }}
          value={filters.kind}
          options={KIND_OPTIONS}
          onChange={(kind) => onFilterChange({ kind })}
        />
        <Select
          allowClear
          size="small"
          placeholder="范围"
          style={{ width: 110 }}
          value={filters.scope}
          options={SCOPE_OPTIONS}
          onChange={(scope) => onFilterChange({ scope })}
        />
        {hasFilter && (
          <Button
            type="link"
            size="small"
            onClick={() =>
              onFilterChange({
                status: undefined,
                kind: undefined,
                scope: undefined,
              })
            }
          >
            清空筛选
          </Button>
        )}
        <span
          style={{
            marginLeft: 'auto',
            color: Colors.TEXT.SECONDARY,
            fontSize: FontSize.SECONDARY,
          }}
        >
          {reachedLimit
            ? `已显示 ${items.length} 条（已达 ${LIST_LIMIT} 上限，请用筛选缩小范围）`
            : `共 ${items.length} 条`}
        </span>
      </div>
      <Table<MemoryItem>
        rowKey="id"
        size="small"
        loading={loading}
        dataSource={items}
        scroll={{ x: 1180 }}
        pagination={{ pageSize: 20, size: 'small', showSizeChanger: true }}
        locale={{ emptyText: <Empty description="无匹配记忆条目" /> }}
      >
        <Table.Column
          title="主题"
          width={130}
          render={(_, item: MemoryItem) => item.subject || '—'}
        />
        <Table.Column
          title="内容"
          render={(_, item: MemoryItem) => (
            <Space direction="vertical" size={0} style={{ maxWidth: 420 }}>
              <span style={{ color: Colors.TEXT.STRONG, fontWeight: 500 }}>
                {item.title}
              </span>
              <Typography.Text
                type="secondary"
                ellipsis={{ tooltip: item.content }}
                style={{ maxWidth: 420, fontSize: FontSize.SECONDARY }}
              >
                {item.content}
              </Typography.Text>
            </Space>
          )}
        />
        <Table.Column
          title="状态"
          width={88}
          render={(_, item: MemoryItem) => (
            <Tag color={memoryStatusColor(item.status)}>
              {memoryLabelOf(MEMORY_STATUS_LABELS, item.status)}
            </Tag>
          )}
        />
        <Table.Column
          title="类型"
          width={80}
          render={(_, item: MemoryItem) => (
            <Tag>{memoryLabelOf(MEMORY_KIND_LABELS, item.kind)}</Tag>
          )}
        />
        <Table.Column
          title="范围"
          width={80}
          render={(_, item: MemoryItem) => (
            <Tooltip title={item.scope_ref || undefined}>
              <span>{memoryLabelOf(MEMORY_SCOPE_LABELS, item.scope)}</span>
            </Tooltip>
          )}
        />
        <Table.Column
          title="来源"
          width={92}
          render={(_, item: MemoryItem) =>
            memoryLabelOf(MEMORY_SOURCE_LABELS, item.source_type)
          }
        />
        <Table.Column
          title="使用"
          width={64}
          align="right"
          render={(_, item: MemoryItem) => item.use_count}
        />
        <Table.Column
          title="置信/重要"
          width={104}
          render={(_, item: MemoryItem) => (
            <Tooltip title="置信度(可信程度) / 重要性(注入权重)，取值 0~1，由后端打分与反馈更新">
              <span>
                {item.confidence.toFixed(2)} / {item.importance.toFixed(2)}
              </span>
            </Tooltip>
          )}
        />
        <Table.Column
          title="记录时间"
          width={150}
          render={(_, item: MemoryItem) =>
            formatTimestampSec(item.recorded_at) || '—'
          }
        />
        <Table.Column
          title="操作"
          width={180}
          render={(_, item: MemoryItem) => renderActions(item)}
        />
      </Table>
    </div>
  );
};
