// 编辑历史: 2026-11-30 小欧 - 新建: 记忆管理页标签映射; 状态/类型/范围原值来自后端,
//   未知值显式回退原值, 禁止静默显示为空(YAGNI: 只做展示映射, 不做业务判定)。
// 2026-11-30 小沈 - 补状态语义色(被取代紫/归档灰可辨)、类型/范围/来源色、排序白名单与审计动作映射,
//   派生色集中本文件, 组件不写死颜色。
// 2026-11-30 小沈 - 补情景四场景语义色, 供运行时记忆面板按场景分色展示。
// 2026-11-30 小沈 - 记忆类别标签对齐四类记忆正式术语: 事实→语义记忆、偏好→用户画像、
//   情景→情景记忆、程序→程序记忆(procedural, 注入块前缀沿用「[程序性记忆]」), 与设计文档四类口径一致。

// 2026-12-01 小沈 - MEMORY_KIND_COLORS 键随 kind 标识符改 semantic/episodic/procedural, 与标签同源;
//   标签文案以「语义事实/用户偏好/情景事件/操作步骤」为准, 修正旧注释「程序→程序记忆」与文案不一致的漂移。

// 2026-12-02 小沈 - 标题改口语化: 候选→待确认、生效→已生效、拒绝→已移除; 审计动作去冗余
//   (propose=写入、confirm=确认、reject=拒绝、delete=删除、forget=遗忘、restore=恢复); 情景记忆→情景事件。
// 2026-12-02 小沈 - 新增待确认风险等级标签与颜色(high 红/medium 橙), 供确认队列标注
//   "为何需确认"; 分类文案由后端 review.label 给出, 前端只映射风险等级色。

// 2026-12-02 小沈 - 类型筛选收窄: 新增 MEMORY_FILTER_KIND_LABELS 只留 semantic/preference(落库仅此两类),
//   条目表筛选不再出现情景事件/操作步骤; 展示映射 MEMORY_KIND_LABELS 仍保留四类兜底旧数据。
// 2026-12-03 opencode - 删除→丢弃 + 彻底删除: 审计动作 delete 标签改"丢弃"(软删可恢复, 色 orange), 新增
//   purge="彻底删除"(物理不可恢复, 色 red); 与后端 store.delete_item / store.purge_item 口径对齐。
// 2026-12-03 opencode - 术语精简: 审计动作 purge 标签"彻底删除"→"删除"(物理不可恢复语义/色 red 不变)。

export const MEMORY_KIND_LABELS: Record<string, string> = {
  semantic: '语义事实',
  preference: '用户偏好',
  episodic: '情景事件',
  procedural: '操作步骤',
};

/** 条目列表类型筛选：落库仅 semantic/preference 两类，情景/步骤为运行时实时派生不进条目表。 */
export const MEMORY_FILTER_KIND_LABELS: Record<string, string> = {
  semantic: '语义事实',
  preference: '用户偏好',
};

export const MEMORY_SCOPE_LABELS: Record<string, string> = {
  global: '全局',
  project: '项目',
  session: '会话',
};

export const MEMORY_STATUS_LABELS: Record<string, string> = {
  candidate: '待确认',
  active: '已生效',
  superseded: '已被取代',
  archived: '已归档',
  rejected: '已移除',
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
  // 被取代=历史变更态(紫), 归档=中性存量(灰): 原两者同 default 灰无法区分, 违反状态语义可辨。
  superseded: 'purple',
  archived: 'default',
  rejected: 'red',
};

export const memoryStatusColor = (status: string): string =>
  MEMORY_STATUS_COLORS[status] ?? 'default';

export const MEMORY_KIND_COLORS: Record<string, string> = {
  semantic: 'blue',
  preference: 'cyan',
  episodic: 'geekblue',
  procedural: 'orange',
};

export const MEMORY_SCOPE_COLORS: Record<string, string> = {
  global: 'purple',
  project: 'blue',
  session: 'default',
};

export const MEMORY_SOURCE_COLORS: Record<string, string> = {
  user_stated: 'green',
  user_implicit: 'cyan',
  agent_inferred: 'gold',
  tool_observed: 'blue',
  doc_imported: 'default',
};

/** 待确认风险等级文案；键与后端 review.risk 对应。 */
export const MEMORY_REVIEW_RISK_LABELS: Record<string, string> = {
  high: '高风险',
  medium: '中风险',
};

const MEMORY_REVIEW_RISK_COLORS: Record<string, string> = {
  high: 'red',
  medium: 'orange',
};

export const memoryReviewRiskColor = (risk: string): string =>
  MEMORY_REVIEW_RISK_COLORS[risk] ?? 'default';

/** 排序白名单中文名；键与后端 store._ITEM_SORT 一一对应。 */
export const MEMORY_SORT_LABELS: Record<string, string> = {
  recorded_desc: '记录时间 新→旧',
  recorded_asc: '记录时间 旧→新',
  used_desc: '使用次数 高→低',
  confidence_desc: '置信度 高→低',
  importance_desc: '重要性 高→低',
};

export const MEMORY_AUDIT_ACTION_LABELS: Record<string, string> = {
  propose: '写入',
  confirm: '确认',
  reject: '拒绝',
  delete: '丢弃',
  forget: '遗忘',
  purge: '删除',
  restore: '恢复',
  supersede: '被取代',
  archive: '归档',
  revive: '复活',
  renew: '续期',
  feedback: '反馈回写',
  amend: '标注修正',
};

const MEMORY_AUDIT_ACTION_COLORS: Record<string, string> = {
  propose: 'gray',
  confirm: 'green',
  reject: 'red',
  delete: 'orange',
  forget: 'volcano',
  purge: 'red',
  restore: 'blue',
  supersede: 'purple',
  archive: 'gray',
  revive: 'cyan',
  renew: 'blue',
  feedback: 'geekblue',
  amend: 'gold',
};

export const memoryAuditColor = (action: string): string =>
  MEMORY_AUDIT_ACTION_COLORS[action] ?? 'gray';

/** Tag 不识别 Timeline 的 gray 语义，中性动作回退为无底色标签。 */
export const memoryAuditTagColor = (action: string): string | undefined => {
  const color = memoryAuditColor(action);
  return color === 'gray' ? undefined : color;
};

/** 情景事件四场景（后端 scenario 为中文原值），未知值回退原值并给中性色。 */
export const MEMORY_EPISODE_SCENARIO_COLORS: Record<string, string> = {
  断点续跑: 'orange',
  失败教训: 'red',
  决策溯源: 'blue',
  唤醒续跑: 'cyan',
};

export const memoryEpisodeScenarioColor = (scenario: string): string =>
  MEMORY_EPISODE_SCENARIO_COLORS[scenario] ?? 'default';
