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
// 2026-12-03 09:52 小欧 - 列按"决策收件箱"归位: 删除「类型」(分类是记忆库浏览维度), 改用「范围」列暴露
//   确认的注入影响面(全局/项目/会话); 需确认原因前置到内容后, 决策顺序=内容→为何确认→影响面→置信→时效→详情。
//   列宽不变(230/90/72/124/140/68, 合计724), 无横向滚动; 概率/时间/详情交互不动。
// 2026-12-03 小欧 - 操作列补决策主场: 每行渲染 确认/拒绝/详情(复用 MemoryItemActions), 与顶部批量确认/拒绝呼应,
//   决策不再只能"勾选→批量"; 操作列 68→120, 由内容/原因/指标/时间让宽(200/80/72/116/136), 合计仍 724 无横滚。
// 2026-12-03 opencode - 决策收件箱补编辑/彻底删除: 每行接 onEdit(候选制修正)+onPurge(物理不可恢复),
//   与记忆条目表共用 MemoryItemActions; 操作列 120→156 容纳 5 按钮, 总宽 724→760 仍无横滚。
// 2026-12-03 opencode - 列间留白压到最小+正文加宽: 内容列去固定宽改唯一弹性列吃满容器剩余空间,
//   窄列(需确认原因/范围/置信/时间)压到内容贴合最小宽; scroll.x 仅作窄屏横滚兜底阈值, 列宽取值全取 memoryLayout.columns。

import React from 'react';
import { Button, Empty, Popconfirm, Space, Table, Tag, Tooltip } from 'antd';
import type { MemoryItem } from '@/services/api/memory.api';
import { formatTimestampSec } from '@/utils/time';
import { Colors, FontSize, Spacing } from '@/utils/stepStyles';
import {
  MEMORY_REVIEW_RISK_LABELS,
  MEMORY_SCOPE_LABELS,
  memoryLabelOf,
  memoryReviewRiskColor,
} from '../constants/labels';
import { memoryLayout, memoryPagination } from '../constants/memoryTokens';
import { MemoryContentCell } from './MemoryContentCell';
import { MemoryItemActions } from './MemoryItemActions';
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
  /** 逐行编辑(走 revise 候选制); 与记忆条目表共用。 */
  onEdit: (item: MemoryItem) => void;
  /** 逐行彻底删除(物理、不可恢复)。 */
  onPurge: (memHandle: string) => void;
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
  onEdit,
  onPurge,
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
          // 唯一弹性列: 不设固定宽, 吃满容器剩余空间(正文加宽、列间留白压到最小); 窄列取 memoryLayout.columns 收紧到最小。
          render={(_, item: MemoryItem) => (
            <MemoryContentCell content={item.content} />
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
                      {memoryLabelOf(MEMORY_REVIEW_RISK_LABELS, review.risk)}：
                      {review.reason}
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
          title="范围"
          width={memoryLayout.columns.candScope}
          render={(_, item: MemoryItem) =>
            memoryLabelOf(MEMORY_SCOPE_LABELS, item.scope)
          }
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
            <MemoryItemActions
              item={item}
              busy={busy}
              onConfirm={(id) => onConfirm([id])}
              onReject={(id) => onReject([id])}
              onEdit={onEdit}
              onPurge={onPurge}
              onDetail={onDetail}
            />
          )}
        />
      </Table>
    </div>
  );
};
