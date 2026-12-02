// 编辑历史: 2026-11-30 小欧 - 新建: 记忆待确认队列(多选批量确认/拒绝 + 二次确认);
//   确认/拒绝结果以后端 changed 为准回显, 不用前端乐观状态替代真实结果。
// 2026-11-30 小沈 - 与条目表信息对齐: 补置信/重要迷你条、scope_ref 常显、详情入口;
//   尺寸收敛到 memoryTokens, 空态/总数用真实计数。

// 2026-12-02 小沈 - 术语统一: 候选→待确认记忆、通过→确认、已拒绝→已移除; 仅展示文案, 交互与批量契约不变。
// 2026-12-02 小沈 - 确认队列只收需人工判断的候选: 新增"需确认原因"列(风险分类+为何确认+确认错后果),
//   顶部说明系统自动处理的隐含偏好数; 避免把系统能自行收敛的东西混进人工队列。
// 2026-12-02 小欧 - auto_handled 文案标注"本批次", 避免被误读为全局累计。
// 2026-12-02 商量 - 列宽整改: 8 个 Column 套用 memoryLayout.columns 固定宽(内容列弹性),
//   根治窄屏下 antd 均分挤压导致的宽窄失衡(类型/来源等窄列占大块留白、需确认原因/操作被挤)。
// 2026-12-02 21:38:49 小欧 - 表格 size=small 收紧单元格横向内距(16→8), 消除列间过大留白。
// 2026-12-02 21:45:21 小欧 - 列精简: 删范围/来源/置信重要/记录时间四列(详情抽屉已完整覆盖),
//   只留内容/类型/需确认原因/操作, 确认决策依据仍在眼前; 表格降至 4 列, 无需横向滚动。
// 2026-12-02 22:02:38 小欧 - 内容列去重: 后端 title 缺省取 content[:40], 与正文为同一句,
//   表格只显示一次 content 并用主文本色, 消除黑/灰两行重影; title 仍作详情抽屉标题。
// 2026-12-02 22:04:32 小欧 - 内容列不再省略: 完整折行显示多行(内容不截断), 颜色提至 STRONG#333 加深可读性。
// 2026-12-02 22:08:35 小欧 - 需确认原因列只显示风险标签, 风险等级/原因/误判后果移入悬停提示, 列面不再堆长文。
// 2026-12-02 22:14:25 小欧 - 加回置信重要/记录时间两列直接可见: 原因列压缩腾出宽度, 总宽不变仍无横向滚动。
// 2026-12-02 22:24:46 小欧 - 内容列 span 与条目表完全重复, 抽 MemoryContentCell 公用组件(DRY)。

import React from 'react';
import { Button, Empty, Popconfirm, Space, Table, Tag, Tooltip } from 'antd';
import type { MemoryItem } from '@/services/api/memory.api';
import { formatTimestampSec } from '@/utils/time';
import { Colors, FontSize, Spacing } from '@/utils/stepStyles';
import {
  MEMORY_KIND_COLORS,
  MEMORY_KIND_LABELS,
  MEMORY_REVIEW_RISK_LABELS,
  memoryLabelOf,
  memoryReviewRiskColor,
} from '../constants/labels';
import { memoryLayout, memoryPagination } from '../constants/memoryTokens';
import { MemoryContentCell } from './MemoryContentCell';
import { MetricPair } from './MemoryMetrics';

interface Props {
  items: MemoryItem[];
  loading: boolean;
  busy: boolean;
  /** 系统自动处理(频次达标/超时作废)的隐含偏好数，无需人工操作。 */
  autoHandled?: number;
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
  autoHandled = 0,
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
          共 {items.length} 条需你确认
          {autoHandled > 0
            ? `；本批次另有 ${autoHandled} 条隐含偏好由系统自动处理，无需操作`
            : ''}
          ，已选 {selectedCount} 条
        </span>
        <Space size={Spacing.SM}>
          <Popconfirm
            title={`确认选中的 ${selectedCount} 条？`}
            description="确认后进入已生效记忆并参与后续注入；请先核对“需确认原因”再操作。"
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
        size="small"
        loading={loading}
        dataSource={items}
        scroll={{ x: memoryLayout.candidateTableMinWidth }}
        tableLayout="fixed"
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
            <Empty description="当前没有需要你确认的记忆；只有模型推断、外部导入或替换已有记忆的候选会在此列出" />
          ),
        }}
      >
        <Table.Column
          title="内容"
          width={memoryLayout.columns.candContent}
          render={(_, item: MemoryItem) => (
            <MemoryContentCell content={item.content} />
          )}
        />
        <Table.Column
          title="类型"
          width={memoryLayout.columns.candKind}
          render={(_, item: MemoryItem) => (
            <Tag color={MEMORY_KIND_COLORS[item.kind]}>
              {memoryLabelOf(MEMORY_KIND_LABELS, item.kind)}
            </Tag>
          )}
        />
        <Table.Column
          title="需确认原因"
          width={memoryLayout.columns.candReviewReason}
          render={(_, item: MemoryItem) => {
            const review = item.review;
            if (!review) return '—';
            return (
              <Tooltip
                title={
                  <div>
                    <div>
                      {memoryLabelOf(MEMORY_REVIEW_RISK_LABELS, review.risk)}
                      ：{review.reason}
                    </div>
                    <div>误判后果：{review.risk_if_wrong}</div>
                  </div>
                }
              >
                <Tag color={memoryReviewRiskColor(review.risk)}>
                  {review.label}
                </Tag>
              </Tooltip>
            );
          }}
        />
        <Table.Column
          title="置信 / 重要"
          width={memoryLayout.columns.candMetric}
          render={(_, item: MemoryItem) => (
            <MetricPair
              confidence={item.confidence}
              importance={item.importance}
            />
          )}
        />
        <Table.Column
          title="记录时间"
          width={memoryLayout.columns.candRecordedAt}
          render={(_, item: MemoryItem) =>
            formatTimestampSec(item.recorded_at) || '—'
          }
        />
        <Table.Column
          title="操作"
          width={memoryLayout.columns.candActions}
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
