// 编辑历史: 2026-12-19 小欧 - 新建: 设置页浮层/说明气泡尺寸常量, 散落裸数字按页面归拢一处(值保持现状不改行为)
/**
 * 设置页浮层/说明气泡尺寸常量 —— 本页 popover/tip 宽高集中于此。
 * 弹窗主尺寸仍走 theme/settingsTokens.ts 的 settingsModalWidth(已成型规范, 不重复定义)。
 */
export const SETTINGS_POPOVER = {
  /** 说明气泡默认最大宽(原 Hint.tsx maxWidth=440) */
  HINT_MAX_W: 440,
  /** 输入探针说明气泡最大宽(原 ModelTabInputProbe maxWidth=380) */
  INPUT_PROBE_MAX_W: 380,
} as const;
