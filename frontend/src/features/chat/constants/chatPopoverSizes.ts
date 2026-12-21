// 编辑历史: 2026-12-19 小欧 - 新建: 会话页浮层/面板尺寸常量, 把散落各组件的裸数字按页面归拢一处(值保持现状不改行为)
// 编辑历史: 2026-12-19 小欧 - 宽度分档: 新增 CHAT_TIER 六档(280/360/460/560/640/720), 各字段改引用档位;
//   数值变化四处: 总结240→280、后台320→360、事件480→460、信任384→360, 问询520→560(500档)
// 编辑历史: 2026-12-19 小欧 - 新增 FILE_DRAWER_NAV_W(120): 附件抽屉左栏宽由 176 收窄(标签实际需 ~96px) — 小欧-2026-12-19
// 编辑历史: 2026-12-19 小欧 - 档位收口: 删 T600(五档在用)、QUESTION_CARD_W 直写 520 与 HITL 同宽脱档、删 PARAMS_PANEL_MIN_W/MAX_W 两字段(参数浮层宽改直读 CHAT_TIER.T400/T700) — 小欧-2026-12-19
// 编辑历史: 2026-12-19 小欧 - FILE_DRAWER_NAV_W 回退 189→120(维持上午收窄口径): 截断问题不靠加宽, 合集名/收藏行保留 title 全文兜底; 行结构改造(计数/下拉悬停显形)待定后再动 — 小欧-2026-12-19
// 编辑历史: 2026-12-21 小欧 - 高级UI整改: 删BG_TASK_MAX_W(浮层根宽改单源PILL_CARD_ROOT_MAX_W, 消360/346/320三源不一致) — 小欧-2026-12-21
/**
 * 会话页浮层/面板尺寸常量 —— 本页所有 popover/drawer/面板的宽高集中于此, 禁止各组件再写裸数字或局部常量。
 * 宽度按 CHAT_TIER 五档归拢(见下), 高度字段保持收集前原值; 最小宽下限(260)为例外不进档。
 * 源: ContextOverviewCard / QuestionDock / BgBasePopover / FileDrawer / PreviewDrawer / ModelPicker /
 *   InputHistoryPanel / ShortcutHelp / RoutingModePicker / GeneratedMediaView / TaskInfoBar / ScheduleCard / TrustPanel。
 */
import { Size } from '@/utils/stepStyles';

/**
 * 宽度档位(按百位命名, 值是该档代表宽; 五档在用) — 小欧 2026-12-19
 * 选档原则: 取成员上限不低于现状(除 ±40 以内可接受收敛); 400/700 档与全站 Size 参数令牌同源。
 * 200档=短Tooltip / 300档=清单键值行 / 400档=事件句与参数下限 / 500档=长文本与媒体 / 700档=抽屉与参数上限。
 */
export const CHAT_TIER = {
  T200: 280,
  T300: 360,
  T400: Size.PARAMS_PANEL_MIN_W, // 460, 实测下限与档位同值, 单源
  T500: 560,
  T700: Size.PARAMS_PANEL_MAX_W, // 720, 实测上限与档位同值, 单源
} as const;

export const CHAT_POPOVER = {
  /** 上下文概览浮层宽(500档) — 摘要 2048 字符需宽栏 */
  CONTEXT_CARD_W: CHAT_TIER.T500,
  /** 问询面板宽 520 直写(与 HITLModalShell.MODAL_WIDTH 同宽定案, 脱档例外, 改宽须双改) */
  QUESTION_CARD_W: 520,
  /** 后台任务详情浮层最大高(原 BgBasePopover min(70vh,520px)) */
  BG_TASK_MAX_H_VH: 70,
  BG_TASK_MAX_H_PX: 520,
  /** 附件抽屉宽(700档) */
  FILE_DRAWER_W: CHAT_TIER.T700,
  /** 附件抽屉左栏宽 120(按 NAV 五字标签+内边距定宽, 2026-12-19 收窄口径): 合集行/收藏行放不下时由省略号截断, 全名经 title 悬停兜底 */
  FILE_DRAWER_NAV_W: 120,
  /** 附件抽屉内容滚动区高(原 maxHeight:220/440) */
  FILE_DRAWER_SCROLL_H: 220,
  FILE_DRAWER_SCROLL_H_LG: 440,
  /** 文件预览抽屉宽(500档) */
  PREVIEW_DRAWER_W: CHAT_TIER.T500,
  /** 预览媒体高(原 PreviewDrawer 60vh) */
  PREVIEW_MEDIA_H_VH: 60,
  /** 模型元信息 Tooltip 最大宽(300档) */
  MODEL_TIP_MAX_W: CHAT_TIER.T300,
  /** 模型悬浮信息卡最小宽(原 ModelPicker TIP_CARD_MIN_W=260, 四行标签值不折行所需) — 小欧-2026-12-19 收口 */
  MODEL_TIP_MIN_W: 260,
  /** 总结状态 Tooltip 最大宽(200档; 原 240) */
  SUMMARY_TIP_MAX_W: CHAT_TIER.T200,
  /** 附件/路由说明 Tooltip 最大宽(200档) */
  TIP_MAX_W: CHAT_TIER.T200,
  /** 历史输入/快捷帮助面板宽(300档) */
  INPUT_HISTORY_PANEL_W: CHAT_TIER.T300,
  /** 历史输入/快捷帮助面板最大高(原 PANEL_MAX_H=360) */
  INPUT_HISTORY_PANEL_MAX_H: 360,
  /** 浮层内媒体最大高(原 GeneratedMediaView MEDIA_MAX_H=360) */
  MEDIA_MAX_H: 360,
  /** 事件序列浮层宽(400档; 原 40×字号≈480) */
  EVENT_CARD_W: CHAT_TIER.T400,
  /** 执行计划浮层宽(300档; 原 30×字号≈360) */
  SCHEDULE_CARD_W: CHAT_TIER.T300,
  /** 信任清单浮层宽(300档) */
  TRUST_CARD_W: CHAT_TIER.T300,
} as const;
