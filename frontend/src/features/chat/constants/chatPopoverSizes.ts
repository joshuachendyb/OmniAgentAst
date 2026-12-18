// 编辑历史: 2026-12-19 小欧 - 新建: 会话页浮层/面板尺寸常量, 把散落各组件的裸数字按页面归拢一处(值保持现状不改行为)
/**
 * 会话页浮层/面板尺寸常量 —— 本页所有 popover/drawer/面板的宽高集中于此, 禁止各组件再写裸数字或局部常量。
 * 值保持收集前的原样(本次只归拢不调数值), 规范统一另作一步。
 * 源: ContextOverviewCard / QuestionDock / BgBasePopover / FileDrawer / PreviewDrawer / ModelPicker /
 *   InputHistoryPanel / ShortcutHelp / RoutingModePicker / GeneratedMediaView / TaskInfoBar / ScheduleCard / TrustPanel。
 */
import { FontSize, Size } from '@/utils/stepStyles';

export const CHAT_POPOVER = {
  /** 上下文概览浮层宽(原 ContextOverviewCard width:560) — 摘要 2048 字符需宽栏 */
  CONTEXT_CARD_W: 560,
  /** 问询面板宽(原 QuestionDock CARD_W:520, 与 HITL 授权弹窗同宽) */
  QUESTION_CARD_W: 520,
  /** 后台任务详情浮层最大宽(原 BgBasePopover min(320px,...)) */
  BG_TASK_MAX_W: 320,
  /** 后台任务详情浮层最大高(原 BgBasePopover min(70vh,520px)) */
  BG_TASK_MAX_H_VH: 70,
  BG_TASK_MAX_H_PX: 520,
  /** 附件抽屉宽(原 FileDrawer width:720) */
  FILE_DRAWER_W: 720,
  /** 附件抽屉内容滚动区高(原 maxHeight:220/440) */
  FILE_DRAWER_SCROLL_H: 220,
  FILE_DRAWER_SCROLL_H_LG: 440,
  /** 文件预览抽屉宽(原 PreviewDrawer width:560) */
  PREVIEW_DRAWER_W: 560,
  /** 预览媒体高(原 PreviewDrawer 60vh) */
  PREVIEW_MEDIA_H_VH: 60,
  /** 模型元信息 Tooltip 最大宽(原 ModelPicker 360) */
  MODEL_TIP_MAX_W: 360,
  /** 模型悬浮信息卡最小宽(原 ModelPicker TIP_CARD_MIN_W=260, 四行标签值不折行所需) — 小欧-2026-12-19 收口 */
  MODEL_TIP_MIN_W: 260,
  /** 总结状态 Tooltip 最大宽(原 FinalSummaryBadge 240) */
  SUMMARY_TIP_MAX_W: 240,
  /** 附件/路由说明 Tooltip 最大宽(原 AttachmentArea/RoutingModePicker 280) */
  TIP_MAX_W: 280,
  /** 历史输入/快捷帮助面板宽(原 InputHistoryPanel/ShortcutHelp PANEL_W=360) */
  INPUT_HISTORY_PANEL_W: 360,
  /** 历史输入/快捷帮助面板最大高(原 PANEL_MAX_H=360) */
  INPUT_HISTORY_PANEL_MAX_H: 360,
  /** 浮层内媒体最大高(原 GeneratedMediaView MEDIA_MAX_H=360) */
  MEDIA_MAX_H: 360,
  /** 事件序列浮层宽(原 TaskInfoBar EVENT_CARD_W=40×字号≈480) */
  EVENT_CARD_W: 40 * FontSize.SECONDARY,
  /** 执行计划浮层宽(原 ScheduleCard CARD_W=30×字号≈360) */
  SCHEDULE_CARD_W: 30 * FontSize.SECONDARY,
  /** 信任清单浮层宽(原 TrustPanel CARD_W=32×字号≈384) */
  TRUST_CARD_W: 32 * FontSize.SECONDARY,
  /** 参数浮层最小宽 — 别名指向全站令牌 Size.PARAMS_PANEL_MIN_W(460), 让本页宽度单入口可查 */
  PARAMS_PANEL_MIN_W: Size.PARAMS_PANEL_MIN_W,
  /** 参数浮层最大宽 — 别名指向全站令牌 Size.PARAMS_PANEL_MAX_W(720) */
  PARAMS_PANEL_MAX_W: Size.PARAMS_PANEL_MAX_W,
} as const;
