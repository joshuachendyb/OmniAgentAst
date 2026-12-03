// 编辑历史: 2026-11-30 小欧 - 新建: 记忆条目表(状态/类型/范围筛选 + 删除 + 采纳/纠正);
//   筛选参数原样下传后端, 前端不复制检索与打分逻辑。
// 2026-11-30 小沈 - 操作按状态分流: 候选=通过/拒绝, 生效=采纳/纠正/删除, 已移除=恢复, 各类均可查审计;
//   新增「置信/重要」列暴露治理信号; 计数提示 500 条上限, 避免误以为全量。
// 2026-11-30 小沈 - 重写为服务端分页表格: 真实 total 分页、行级 pending、多选批量(删除/恢复/采纳/纠正)、
//   置信重要改迷你条、异常信号列 + 行底色、scope_ref 常显、魔法数字收敛到 memoryTokens、操作抽公共组件。
// 2026-11-30 小沈 - 修复: 所选行存在 pending 时禁用批量按钮, 防重复提交。

// 2026-12-02 小沈 - 术语统一: 软删除→删除、已拒绝→已移除; 仅展示文案, 分页与批量契约不变。
// 2026-12-02 商量 - 列宽整改: 10 个 Column 套用 memoryLayout.columns 固定宽(内容列弹性),
//   根治窄屏下 antd 均分挤压导致的宽窄失衡(状态/类型/来源等窄列占大块留白、内容/操作被挤)。
// 2026-12-02 21:38:49 小欧 - 表格 size=small 收紧单元格横向内距(16→8), 消除列间过大留白。
// 2026-12-02 21:45:21 小欧 - 列精简: 删来源/信号/置信重要/使用/记录时间五列(详情抽屉已完整覆盖),
//   范围列只留 scope 标签、scope_ref 移入详情; 表格降至 5 列, 常规视口无需横向滚动。
// 2026-12-02 22:02:38 小欧 - 内容列去重: 后端 title 缺省取 content[:40], 与正文为同一句,
//   表格只显示一次 content 并用主文本色, 消除黑/灰两行重影; title 仍作详情抽屉标题。
// 2026-12-02 22:04:32 小欧 - 内容列不再省略: 完整折行显示多行(内容不截断), 颜色提至 STRONG#333 加深可读性。
// 2026-12-02 22:24:46 小欧 - 内容列 span 与候选队列完全重复, 抽 MemoryContentCell 公用组件(DRY)。
// 2026-12-03 小欧 - 职责收口: 记忆库表格不再重复待确认的确认/拒绝(决策属待确认队列), candidate 行只留详情;
//   移除本表 onConfirm/onReject, 由 MemoryItemActions 的 allowCandidateDecision=false 控制, 治理动作(采纳/纠正/删除/恢复)不变。
// 2026-12-03 小欧 - 语义澄清: 采纳/纠正补 title 说明其"质量反馈/调权"语义(非再次确认); 批量纠正补二次确认, 与单条一致。
// 2026-12-03 小欧 - 接入编辑: 新增 onEdit 透传 MemoryItemActions, active/candidate 可编辑(正文变更生成修正候选)。
// 2026-12-03 opencode - 三堂会审落实: 批量降权按钮/确认文案由"纠正"统一为"有误", 行为不变。
// 2026-12-03 opencode - 删除→丢弃 + 彻底删除: 批量删除文案改"批量丢弃"(软删可恢复); 接 onPurge 逐行彻底删除
//   (物理移除、不可恢复), 与 MemoryItemActions 共用。
// 2026-12-03 opencode - 列间留白压到最小+正文加宽: 内容列去固定宽改唯一弹性列吃满容器剩余空间,
//   窄列(状态/类型/范围)压到内容贴合最小宽; scroll.x 仅作窄屏横滚兜底阈值, 列宽取值全取 memoryLayout.columns。
// 2026-12-03 opencode - 术语精简: 批量丢弃弹窗说明"彻底删除"→"删除"(物理不可恢复, 仍限单条操作)。
// 2026-12-03 opencode - 术语定型: 批量反馈按钮/确认文案→"否决"(动作词); 降权语义不变。
// 2026-12-03 opencode - 术语再定型: 批量反馈按钮/确认文案"采纳/否决"→"加分/减分"(评分语义);
//   批量反馈接口与升降权行为不变, 仅改界面文案与提示。

import React, { useMemo } from 'react';
import { Button, Empty, Popconfirm, Table, Tag } from 'antd';
import type { MemoryItem } from '@/services/api/memory.api';
import { Colors, FontSize, Radius, Spacing } from '@/utils/stepStyles';
import {
  MEMORY_KIND_COLORS,
  MEMORY_KIND_LABELS,
  MEMORY_SCOPE_LABELS,
  MEMORY_STATUS_LABELS,
  memoryLabelOf,
  memoryStatusColor,
} from '../constants/labels';
import { memoryLayout, memoryPagination } from '../constants/memoryTokens';
import { MemoryContentCell } from './MemoryContentCell';
import { MemoryItemActions } from './MemoryItemActions';
import { isAnomalous } from '../utils';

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
  onDelete: (memHandle: string) => void;
  onPurge: (memHandle: string) => void;
  onRestore: (memHandle: string) => void;
  onFeedback: (memHandle: string, accepted: boolean) => void;
  onEdit?: (item: MemoryItem) => void;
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
  onDelete,
  onPurge,
  onRestore,
  onFeedback,
  onEdit,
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
            title={`丢弃选中的 ${selectedCount} 条？`}
            description="软删置「已移除」，可在筛选中恢复；不改动数据库。删除请在单条操作。"
            okText="确认丢弃"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            onConfirm={() => onBatchDelete(selectedHandles)}
          >
            <Button size="small" danger disabled={batchPending}>
              批量丢弃
            </Button>
          </Popconfirm>
          <Button
            size="small"
            disabled={batchPending || !allActive}
            title="给所选记忆加分（质量评价，非再次确认）：重要度上调并计一次使用。"
            onClick={() => onBatchFeedback(selectedHandles, true)}
          >
            批量加分
          </Button>
          <Popconfirm
            title={`确认减分选中的 ${selectedCount} 条记忆？`}
            description="质量评价而非再次确认：重要度下调，连续两次减分将退回待确认复核。"
            okText="减分"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            onConfirm={() => onBatchFeedback(selectedHandles, false)}
          >
            <Button
              size="small"
              danger
              disabled={batchPending || !allActive}
              title="给所选记忆减分（质量评价，非再次确认）：重要度下调，连续两次减分退回待确认。"
            >
              批量减分
            </Button>
          </Popconfirm>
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
        size="small"
        loading={loading}
        dataSource={items}
        scroll={{ x: memoryLayout.tableMinWidth }}
        tableLayout="fixed"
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
          // 唯一弹性列: 不设固定宽, 吃满容器剩余空间(正文加宽、列间留白压到最小); 窄列取 memoryLayout.columns 收紧到最小。
          render={(_, item: MemoryItem) => (
            <MemoryContentCell content={item.content} />
          )}
        />
        <Table.Column
          title="状态"
          width={memoryLayout.columns.itemStatus}
          render={(_, item: MemoryItem) => (
            <Tag color={memoryStatusColor(item.status)}>
              {memoryLabelOf(MEMORY_STATUS_LABELS, item.status)}
            </Tag>
          )}
        />
        <Table.Column
          title="类型"
          width={memoryLayout.columns.itemKind}
          render={(_, item: MemoryItem) => (
            <Tag color={MEMORY_KIND_COLORS[item.kind]}>
              {memoryLabelOf(MEMORY_KIND_LABELS, item.kind)}
            </Tag>
          )}
        />
        <Table.Column
          title="范围"
          width={memoryLayout.columns.itemScope}
          render={(_, item: MemoryItem) =>
            memoryLabelOf(MEMORY_SCOPE_LABELS, item.scope)
          }
        />
        <Table.Column
          title="操作"
          width={memoryLayout.columns.itemActions}
          render={(_, item: MemoryItem) => (
            <MemoryItemActions
              item={item}
              busy={pendingSet.has(item.mem_handle)}
              allowCandidateDecision={false}
              onFeedback={onFeedback}
              onEdit={onEdit}
              onDelete={onDelete}
              onPurge={onPurge}
              onRestore={onRestore}
              onDetail={onDetail}
            />
          )}
        />
      </Table>
    </div>
  );
};
