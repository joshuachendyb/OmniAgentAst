// 编辑历史: 2026-11-30 小欧 - 新建: 记忆管理页标签映射; 状态/类型/范围原值来自后端,
//   未知值显式回退原值, 禁止静默显示为空(YAGNI: 只做展示映射, 不做业务判定)。
export const MEMORY_KIND_LABELS: Record<string, string> = {
  fact: '事实',
  preference: '偏好',
  episode: '情景',
  procedure: '程序',
};

export const MEMORY_SCOPE_LABELS: Record<string, string> = {
  global: '全局',
  project: '项目',
  session: '会话',
};

export const MEMORY_STATUS_LABELS: Record<string, string> = {
  candidate: '候选',
  active: '生效',
  superseded: '已取代',
  archived: '已归档',
  rejected: '已拒绝',
};

export const MEMORY_SOURCE_LABELS: Record<string, string> = {
  user_stated: '用户明说',
  user_implicit: '用户隐含',
  agent_inferred: '模型推断',
  tool_observed: '工具观测',
  doc_imported: '文档导入',
};

/** 未知值回退原值，让新状态立即可见而不是渲染成空白。 */
export const memoryLabelOf = (
  labels: Record<string, string>,
  value: string | null | undefined
): string => (value ? (labels[value] ?? value) : '—');

const MEMORY_STATUS_COLORS: Record<string, string> = {
  candidate: 'gold',
  active: 'green',
  superseded: 'default',
  archived: 'default',
  rejected: 'red',
};

export const memoryStatusColor = (status: string): string =>
  MEMORY_STATUS_COLORS[status] ?? 'default';
