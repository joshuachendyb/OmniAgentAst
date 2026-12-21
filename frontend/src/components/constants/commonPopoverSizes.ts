// 编辑历史: 2026-12-19 小欧 - 新建: 全局组件浮层尺寸常量, 散落裸数字按组件归拢一处(值保持现状不改行为)
/**
 * 全局组件(跨页)浮层/面板尺寸常量。各业务页面的浮层尺寸在各自目录的 *PopoverSizes.ts。
 * 顶栏胶囊 Tip 仍走 PillCard.tsx 已有令牌(PILL_CARD_MAX_W), 不重复。
 */
export const COMMON_POPOVER = {
  /** 快捷指令弹窗宽(原 ShortcutPanel width=600) */
  SHORTCUT_PANEL_W: 600,
  /** 通知设置 Popover 宽(原 PushToggleButton width=240) */
  PUSH_TOGGLE_W: 240,
} as const;
