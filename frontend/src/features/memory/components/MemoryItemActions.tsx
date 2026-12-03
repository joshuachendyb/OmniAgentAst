// 编辑历史: 2026-11-30 小沈 - 新建: 记忆条目操作组(按状态分流 + 危险操作二次确认),
//   表格与详情抽屉共用同一交互语义, 消除两处各写一套按钮; 详情入口对所有状态开放。

// 2026-12-02 小沈 - 术语统一: 通过→确认、软删除→删除、候选→待确认记忆、已拒绝→已移除; 仅文案, 分流逻辑不变。

// 2026-12-03 小欧 - 决策收口: 新增 allowCandidateDecision(默认 true), 待确认的确认/拒绝仅在决策场景出现,
//   记忆条目表置 false, 避免与待确认队列重复; 回调改可选, 组件在对应场景才渲染动作, 消除无意义 no-op 传入。
// 2026-12-03 小欧 - 语义澄清: 采纳/纠正是对已生效记忆的"质量反馈/调权"(非再次确认), 补 Tooltip 讲清后果
//   (采纳=重要度↑并计一次使用; 否决=重要度↓, 连续两次否决降回待确认复核), 消除"确认了为何还采纳"的困惑。
// 2026-12-03 小欧 - 新增 onEdit: 编辑入口(active/candidate 可编辑), 正文变更生成修正候选待确认、
//   仅改标注就地更新, 复用 revise 候选制; 编辑按钮在记忆条目表与详情抽屉共用。
// 2026-12-03 opencode - 三堂会审落实: 降权反馈按钮/确认文案由"纠正"统一为"有误", 行为不变。
// 2026-12-03 opencode - 删除→丢弃(软删可恢复, 原 onDelete 按钮改标签) + 新增 onPurge 彻底删除(物理不可恢复,
//   强二次确认); 全状态暴露, 与 onEdit 一起在记忆条目表/确认列表/详情抽屉共用。
// 2026-12-03 opencode - 术语精简: 界面按钮/确认文案"彻底删除"→"删除"(2字), 与"丢弃"并排更简洁;
//   物理不可恢复语义保留在确认弹窗描述与提示中, onPurge 接口与行为不变。
// 2026-12-03 opencode - 术语定型: 反馈按钮/确认文案→"否决"(动作词, 与"采纳"对仗); accepted=false 语义不变。
// 2026-12-03 opencode - 术语再定型: 反馈按钮/确认文案"采纳/否决"→"加分/减分"(评分语义, 比二元裁决更贴切);
//   accepted 语义与升降权行为不变, 仅改界面文案与提示。

import React from 'react';
import { Button, Popconfirm, Space, Tooltip } from 'antd';
import type { MemoryItem } from '@/services/api/memory.api';
import { Spacing } from '@/utils/stepStyles';

export interface MemoryItemActionsProps {
  item: MemoryItem;
  busy?: boolean;
  variant?: 'link' | 'button';
  showDetail?: boolean;
  /** 待确认的确认/拒绝是否在行内暴露; 记忆库表格置 false, 决策统一收口到待确认队列。 */
  allowCandidateDecision?: boolean;
  onConfirm?: (memHandle: string) => void;
  onReject?: (memHandle: string) => void;
  onFeedback?: (memHandle: string, accepted: boolean) => void;
  /** 编辑标题/正文/主题：正文变更生成修正候选待确认，仅改标注则就地更新。 */
  onEdit?: (item: MemoryItem) => void;
  /** 丢弃（软删、可恢复）：置 rejected 保留审计链，可在「已移除」恢复，不改动数据库。 */
  onDelete?: (memHandle: string) => void;
  /** 删除（物理、不可恢复）：从数据库物理移除该条目及审计/向量行；界面按钮简称"删除"。 */
  onPurge?: (memHandle: string) => void;
  onRestore?: (memHandle: string) => void;
  onDetail: (item: MemoryItem) => void;
}

export const MemoryItemActions: React.FC<MemoryItemActionsProps> = ({
  item,
  busy = false,
  variant = 'link',
  showDetail = true,
  allowCandidateDecision = true,
  onConfirm,
  onReject,
  onFeedback,
  onEdit,
  onDelete,
  onPurge,
  onRestore,
  onDetail,
}) => {
  const buttonProps =
    variant === 'link'
      ? { type: 'link' as const, size: 'small' as const }
      : { size: 'small' as const };

  const confirmButton = onConfirm ? (
    <Button
      key="confirm"
      {...buttonProps}
      disabled={busy}
      onClick={() => onConfirm(item.mem_handle)}
    >
      确认
    </Button>
  ) : null;

  const rejectButton = onReject ? (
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
  ) : null;

  const adoptButton = onFeedback ? (
    <Tooltip
      key="adopt"
      title="给这条记忆加分：重要度上调并计一次使用；它是对已生效记忆的质量评价，不是再次确认。"
    >
      <Button
        {...buttonProps}
        disabled={busy}
        onClick={() => onFeedback(item.mem_handle, true)}
      >
        加分
      </Button>
    </Tooltip>
  ) : null;

  const correctButton = onFeedback ? (
    <Popconfirm
      key="correct"
      title="确认减分这条记忆？"
      description="质量评价而非再次确认：重要度下调，连续两次减分将退回待确认复核。"
      okText="减分"
      cancelText="取消"
      disabled={busy}
      onConfirm={() => onFeedback(item.mem_handle, false)}
    >
      <Button {...buttonProps} danger disabled={busy}>
        减分
      </Button>
    </Popconfirm>
  ) : null;

  const editButton = onEdit ? (
    <Tooltip
      key="edit"
      title="编辑标题/正文/主题：正文变更会生成修正候选，确认后替换原记忆；仅改标题/主题则就地更新。"
    >
      <Button {...buttonProps} disabled={busy} onClick={() => onEdit(item)}>
        编辑
      </Button>
    </Tooltip>
  ) : null;

  const discardButton = onDelete ? (
    <Popconfirm
      key="discard"
      title="丢弃该记忆条目？"
      description="软删置「已移除」，不再参与注入，可在「已移除」筛选中恢复；不改动数据库。"
      okText="确认丢弃"
      cancelText="取消"
      okButtonProps={{ danger: true }}
      disabled={busy}
      onConfirm={() => onDelete(item.mem_handle)}
    >
      <Button {...buttonProps} danger disabled={busy}>
        丢弃
      </Button>
    </Popconfirm>
  ) : null;

  const purgeButton = onPurge ? (
    <Popconfirm
      key="purge"
      title="删除该记忆条目？"
      description="将从数据库中物理删除该条目及其审计记录，不可恢复。"
      okText="删除"
      cancelText="取消"
      okButtonProps={{ danger: true }}
      disabled={busy}
      onConfirm={() => onPurge(item.mem_handle)}
    >
      <Button {...buttonProps} danger disabled={busy}>
        删除
      </Button>
    </Popconfirm>
  ) : null;

  const restoreButton = onRestore ? (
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
  ) : null;

  const actions: React.ReactNode[] = [];
  if (item.status === 'candidate') {
    if (allowCandidateDecision) {
      if (confirmButton) actions.push(confirmButton);
      if (rejectButton) actions.push(rejectButton);
    }
    if (editButton) actions.push(editButton);
    if (purgeButton) actions.push(purgeButton);
  }
  if (item.status === 'active') {
    if (editButton) actions.push(editButton);
    if (adoptButton) actions.push(adoptButton);
    if (correctButton) actions.push(correctButton);
    if (discardButton) actions.push(discardButton);
    if (purgeButton) actions.push(purgeButton);
  }
  if (item.status === 'rejected') {
    if (restoreButton) actions.push(restoreButton);
    if (purgeButton) actions.push(purgeButton);
  }
  if (showDetail) {
    actions.push(
      <Button key="detail" {...buttonProps} onClick={() => onDetail(item)}>
        详情
      </Button>
    );
  }

  return (
    <Space size={Spacing.XS} wrap>
      {actions}
    </Space>
  );
};
