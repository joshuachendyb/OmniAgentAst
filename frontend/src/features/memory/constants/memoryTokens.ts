// 编辑历史: 2026-11-30 小沈 - 新建: 记忆管理页局部布局令牌(列宽/工具栏/抽屉/指标条/分页)。
//   全站控件高/圆角仍取 theme/controlScale 唯一真源, 间距取 Spacing; 本文件仅收敛记忆页专属尺寸,
//   杜绝业务组件散落魔法数字, 与 settingsTokens 的「页面级派生量」定位一致。
// 2026-11-30 小沈 - 清理: 删除未被引用的 pageMaxWidth/accentWidth, 消除死令牌。
// 2026-12-02 商量 - 列宽整改: 新增 columns 列宽令牌(条目表/候选队列各列固定宽),
//   「内容」列不设 width 作弹性列吃剩余空间; 调 tableMinWidth 1120→1188、candidateTableMinWidth 980→1044
//   容纳固定列合计。根因: 两表 10/8 个 Column 此前均无 width, antd 窄屏均分挤压致宽窄失衡。
// 2026-12-02 21:38:49 小欧 - 列宽再平衡: 截图实测内容列 196/300 过窄致标题换行, 范围/来源/信号/操作列内容少却留白过大;
//   内容列 196→300、300→340, 窄列压缩, 总宽 1260→1220、1304→1248; contentMaxWidth 420→270、
//   scopeRefMaxWidth 160→80 与列宽对齐, 根治内容溢出相邻列; 修正上条"内容列不设 width"的过期注释。
// 2026-12-02 21:45:21 小欧 - 按重要性精简列: 来源/信号/置信重要/使用/记录时间移入详情抽屉,
//   条目表留内容/状态/类型/范围/操作, 候选表留内容/类型/需确认原因/操作; scope_ref 补入详情, 删 scopeRefMaxWidth 死令牌。
// 2026-12-02 21:53:56 小欧 - 候选表列宽微调: 实测容器 752px 而 4 列合计 800px 致「操作」列横向裁切,
//   内容/类型/原因/操作改为 300/76/272/76(合计 724, 含选择列 752), 与容器等宽, 核心「操作」列始终可见。
// 2026-12-02 22:08:35 小欧 - 删 contentMaxWidth 死令牌: 内容列改完整折行、原因列改悬停提示后已无引用。
// 2026-12-02 22:14:25 小欧 - 候选表加回置信重要/记录时间: 原因列只剩标签可压至 90, 腾出的宽度容纳两列且不横向滚动;
//   各列改为 230/72/90/124/140/68, 合计仍 724(含选择列 752)。
// 2026-12-02 22:24:46 小欧 - 修正"标题+摘要双行/保证标题可读"过期注释: 内容列现只显示 content 全文折行。
// 2026-12-03 09:52 小欧 - 候选列按"决策收件箱"归位: candKind→candScope(均72, 合计仍724),
//   类型归记忆库、范围(影响面)进候选; 仅列语义调整, 宽度与总宽不变。
// 2026-12-03 opencode - 彻底删除/编辑入操作列: itemActions 160→184(6 按钮)、candActions 120→156(5 按钮),
//   tableMinWidth 716→740、candidateTableMinWidth 724→760, 仍无横滚。
import { BorderWidth, Radius } from '@/utils/stepStyles';

export const memoryLayout = {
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
  /**
   * 条目表/候选队列表各列固定宽度（单位 px）。
   * 内容列给足宽度容纳折行全文，不省略；窄列按实际内容收紧，把省下的宽度转给内容列。
   * 全列都有 width 才触发 antd fixed 布局锁定列宽，避免窄屏被均分挤压。
   */
  columns: {
    // 条目表（MemoryItemTable）：来源/信号/置信重要/使用/记录时间已移入详情
    itemContent: 300, // 完整折行显示 content 全文，不截断
    itemStatus: 80, // 单 Tag：已生效/待确认/已移除
    itemKind: 80, // 单 Tag：偏好/语义事实
    itemScope: 96, // 仅 scope 标签；scope_ref 移入详情
    itemActions: 184, // 最多 6 按钮 wrap(编辑/采纳/标记有误/丢弃/彻底删除/详情)
    // 候选队列表（CandidateQueue）：决策收件箱，服务"判定"
    //   内容/需确认原因/范围(影响面)/置信重要/记录时间直接可见；类型归记忆库、范围外的分类走详情
    candContent: 200, // 完整折行，窄了也能读
    candReviewReason: 80, // 仅风险标签，等级/原因/后果在悬停提示
    candScope: 72, // 全局/项目/会话——确认的注入影响面
    candMetric: 116, // MetricPair 双行刻度(标签+64 条+数值)
    candRecordedAt: 136, // 完整时间戳 YYYY-MM-DD HH:MM:SS
    candActions: 156, // 行内决策：确认/拒绝/编辑/彻底删除/详情
  },
  /** 表格横向滚动总宽=全列 width 之和；全列有 width 触发 fixed 布局锁定列宽。 */
  tableMinWidth: 740,
  candidateTableMinWidth: 760,
} as const;

export const memoryPagination: {
  defaultPageSize: number;
  pageSizeOptions: number[];
} = {
  defaultPageSize: 20,
  pageSizeOptions: [20, 50, 100],
};
