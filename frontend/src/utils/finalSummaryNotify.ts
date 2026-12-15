// 编辑历史: 2026-12-15 小欧 - 新建终步摘要失败提示判定: 本会话且页面可见同时满足才弹(跨会话/后台标签/无会话均不弹, 状态方案触发条件对齐)
export function shouldShowFinalSummaryFailed(
  eventSessionId: string | null | undefined,
  currentSessionId: string | null | undefined,
  visible: boolean,
): boolean {
  return Boolean(eventSessionId) && eventSessionId === currentSessionId && visible;
}
