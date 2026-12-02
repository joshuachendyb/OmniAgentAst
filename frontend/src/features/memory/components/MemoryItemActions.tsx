// 编辑历史: 2026-11-30 opencode - 新建: 记忆条目操作组(按状态分流 + 危险操作二次确认),
//   表格与详情抽屉共用同一交互语义, 消除两处各写一套按钮; 详情入口对所有状态开放。

// 2026-12-02 opencode - 术语统一: 通过→确认、软删除→删除、候选→待确认记忆、已拒绝→已移除; 仅文案, 分流逻辑不变。

import React from 'react';
import { Button, Popconfirm, Space } from 'antd';
import type { MemoryItem } from '@/services/api/memory.api';
import { Spacing } from '@/utils/stepStyles';

export interface MemoryItemActionsProps {
  item: MemoryItem;
  busy?: boolean;
  variant?: 'link' | 'button';
  showDetail?: boolean;
  onConfirm: (memHandle: string) => void;
  onReject: (memHandle: string) => void;
  onFeedback: (memHandle: string, accepted: boolean) => void;
  onDelete: (memHandle: string) => void;
  onRestore: (memHandle: string) => void;
  onDetail: (item: MemoryItem) => void;
}

export const MemoryItemActions: React.FC<MemoryItemActionsProps> = ({
  item,
  busy = false,
  variant = 'link',
  showDetail = true,
  onConfirm,
  onReject,
  onFeedback,
  onDelete,
  onRestore,
  onDetail,
}) => {
  const buttonProps =
    variant === 'link'
      ? { type: 'link' as const, size: 'small' as const }
      : { size: 'small' as const };
  const confirmButton = (
    <Button
      key="confirm"
      {...buttonProps}
      disabled={busy}
      onClick={() => onConfirm(item.mem_handle)}
    >
      确认
    </Button>
  );
  const rejectButton = (
    <Popconfirm
      key="reject"
      title="拒绝该待确认记忆？"
      description="拒绝后置为已移除，不再参与注入，可在「已移除」中恢复。"
      okText="确认拒绝"
      cancelText="取消"
      okButtonProps={{ danger: true }}
      disabled={busy}
      onConfirm={() => onReject(item.mem_handle)}
    >
      <Button {...buttonProps} danger disabled={busy}>
        拒绝
      </Button>
    </Popconfirm>
  );
  const adoptButton = (
    <Button
      key="adopt"
      {...buttonProps}
      disabled={busy}
      onClick={() => onFeedback(item.mem_handle, true)}
    >
      采纳
    </Button>
  );
  const correctButton = (
    <Popconfirm
      key="correct"
      title="标记为纠正？"
      description="会降低该条重要性；连续被纠正两次以上降为待确认待复核。"
      okText="确认纠正"
      cancelText="取消"
      disabled={busy}
      onConfirm={() => onFeedback(item.mem_handle, false)}
    >
      <Button {...buttonProps} danger disabled={busy}>
        纠正
      </Button>
    </Popconfirm>
  );
  const deleteButton = (
    <Popconfirm
      key="delete"
      title="删除该记忆条目？"
      description="保留审计链，可在「已移除」筛选中恢复。"
      okText="确认删除"
      cancelText="取消"
      okButtonProps={{ danger: true }}
      disabled={busy}
      onConfirm={() => onDelete(item.mem_handle)}
    >
      <Button {...buttonProps} danger disabled={busy}>
        删除
      </Button>
    </Popconfirm>
  );
  const restoreButton = (
    <Popconfirm
      key="restore"
      title="恢复该记忆条目？"
      description="恢复到待确认队列，需再次确认才会生效；安全拒绝的脱敏壳不可恢复。"
      okText="确认恢复"
      cancelText="取消"
      disabled={busy}
      onConfirm={() => onRestore(item.mem_handle)}
    >
      <Button {...buttonProps} disabled={busy}>
        恢复
      </Button>
    </Popconfirm>
  );

  const actions: React.ReactNode[] = [];
  if (item.status === 'candidate') actions.push(confirmButton, rejectButton);
  if (item.status === 'active')
    actions.push(adoptButton, correctButton, deleteButton);
  if (item.status === 'rejected') actions.push(restoreButton);
  actions.push(
    ...(showDetail
      ? [
          <Button key="detail" {...buttonProps} onClick={() => onDetail(item)}>
            详情
          </Button>,
        ]
      : [])
  );

  return (
    <Space size={Spacing.XS} wrap>
      {actions}
    </Space>
  );
};
