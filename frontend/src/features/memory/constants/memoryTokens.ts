// 编辑历史: 2026-11-30 opencode - 新建: 记忆管理页局部布局令牌(列宽/工具栏/抽屉/指标条/分页)。
//   全站控件高/圆角仍取 theme/controlScale 唯一真源, 间距取 Spacing; 本文件仅收敛记忆页专属尺寸,
//   杜绝业务组件散落魔法数字, 与 settingsTokens 的「页面级派生量」定位一致。
import { BorderWidth, Radius } from '@/utils/stepStyles';

export const memoryLayout = {
  pageMaxWidth: 1440,
  /** 工具栏主搜索：需覆盖标题/主题/内容全字段，宽于设置页顶栏 180。 */
  searchWidth: 260,
  filterWidth: 128,
  sortWidth: 176,
  /** 置信/重要迷你条宽度与高度。 */
  metricBarWidth: 64,
  metricBarHeight: 4,
  metricBarRadius: Radius.SM / 2,
  metricBarBorder: BorderWidth.THIN,
  /** 详情抽屉：六区分段阅读所需宽度。 */
  detailDrawerWidth: 640,
  /** 详情字段标签列宽（label▸value 两列对齐）。 */
  detailLabelWidth: 96,
  statCardMinWidth: 148,
  /** 概览卡片竖线强调宽度（异常信号）。 */
  accentWidth: BorderWidth.THICK,
  /** 表格内容列标题/摘要最大宽，防止长正文把行高与列宽撑爆。 */
  contentMaxWidth: 420,
  /** 范围引用（scope_ref）列内最大宽，超出省略但悬停可见全文。 */
  scopeRefMaxWidth: 160,
  /** 表格横向滚动总宽；窄屏由列优先级降级配合。 */
  tableMinWidth: 1120,
  candidateTableMinWidth: 980,
} as const;

export const memoryPagination: {
  defaultPageSize: number;
  pageSizeOptions: number[];
} = {
  defaultPageSize: 20,
  pageSizeOptions: [20, 50, 100],
};
