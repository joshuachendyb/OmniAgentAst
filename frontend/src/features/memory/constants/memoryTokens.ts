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
// 2026-12-03 opencode - 内容列改唯一弹性列(不设固定宽)吃满容器剩余空间: 正文加宽、窄列间留白压到最小;
//   窄列(状态/类型/范围/需确认原因)压到内容贴合的最小宽, 内容 floor+选择列 仅作文本横滚阈值。
// 2026-12-03 opencode - 术语精简: 列宽注释内按钮名"彻底删除"→"删除"(宽度值不变)。
// 2026-12-03 opencode - 术语定型: 注释内按钮名→"否决"(宽度值不变)。
// 2026-12-03 opencode - 术语再定型: 注释内按钮名"采纳/否决"→"加分/减分"(宽度值不变)。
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
   * 条目表/候选队列表列宽（单位 px）。
   * 内容列不设固定宽、作唯一弹性列吃满容器剩余空间(正文加宽、列间留白压到最小)；
   * 窄列按实际内容收紧到最小宽, 省下的宽度全转给弹性内容列；scroll.x 仅作窄屏横向滚动兜底阈值。
   */
  columns: {
    /** 行选择(勾选)列宽。 */
    rowSelectionWidth: 40,
    // 条目表（MemoryItemTable）窄列压到内容贴合的最小宽, 省下的宽度全转给弹性内容列
    itemStatus: 84, // 状态 Tag：待确认/已生效/已移除(3字)/已被取代(4字)
    itemKind: 84, // 类型 Tag：用户偏好/语义事实(4字)
    itemScope: 56, // 范围 纯文本：全局/项目/会话(2字)，压到最小
    itemActions: 184, // 最多 6 按钮 wrap(编辑/加分/减分/丢弃/删除/详情)
    // 候选队列表（CandidateQueue）窄列同样压到最小, 让弹性内容列吃满剩余空间
    candReviewReason: 80, // 需确认原因 单风险 Tag(4字)，等级/原因/后果在悬停提示
    candScope: 56, // 范围 纯文本(2字)——确认的注入影响面，压到最小
    candMetric: 116, // 置信/重要 双行刻度(标签+64 条+数值)
    candRecordedAt: 136, // 完整时间戳 YYYY-MM-DD HH:MM:SS
    candActions: 156, // 行内决策：确认/拒绝/编辑/删除/详情
    // 内容列弹性下限(floor)：内容列不设固定宽、作唯一弹性列吃满容器剩余空间(正文加宽、列间留白压到最小)；
    //   实际宽度=容器宽-窄列合计-选择列, 仅当容器 < scroll.x(窄列+此 floor+选择列) 才横向滚动且内容列收至 floor。
    itemContentFloor: 200,
    candContentFloor: 180,
  },
  /** 表格横向滚动阈值=窄列合计+内容 floor+选择列；内容列弹性吃满容器剩余空间, 此值仅作窄屏横滚兜底。 */
  tableMinWidth: 84 + 84 + 56 + 184 + 200 + 40, // = 648, 条目表
  candidateTableMinWidth: 80 + 56 + 116 + 136 + 156 + 180 + 40, // = 764, 候选表
} as const;

export const memoryPagination: {
  defaultPageSize: number;
  pageSizeOptions: number[];
} = {
  defaultPageSize: 20,
  pageSizeOptions: [20, 50, 100],
};
