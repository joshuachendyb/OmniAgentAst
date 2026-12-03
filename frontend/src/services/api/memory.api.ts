// 编辑历史: 2026-11-30 小欧 - 新建: 记忆管理页 API 层(候选队列/条目列表/批量确认/批量拒绝/
//   删除/反馈回写), 契约对齐 api/v1/memory_routes.py, 前端只做薄壳不再判定门控与打分。
// 2026-11-30 小欧 - 整改: 删除只置 rejected 状态, 移除 soft 参数与物理删除通道。
// 2026-11-30 小沈 - 补齐治理契约: 新增 restoreItem(rejected→候选)与 listItemAudit(单条目审计链),
//   对接 store.restore_item / store.list_item_audit, 前端仍只回显后端真实结果。
// 2026-11-30 小沈 - 条目列表升级为多条件分页(关键字/来源/时间窗/置信下探/临期/使用次数/排序/
//   offset, 返回 items+total), 新增 getStats 健康度聚合, 契约对齐内存管理概览与下钻。
// 2026-11-30 小沈 - 新增 getRuntime 运行时只读视图(情景四场景 + 程序同类任务步骤),
//   契约对齐 GET /memory/runtime, 前端只回显后端实时派生结果, 不自算签名与情景。

// 2026-12-02 小沈 - 术语统一: 软删除→删除、安全拒绝→安全拦截; 仅注释与 docstring, 接口契约不变。
// 2026-12-02 小沈 - 待确认队列收紧: 候选仅返回需人工判断的条目, 每条附 review 风险说明,
//   并返回 auto_handled(系统自动处理的隐含偏好数); MemoryItem 增可选 review 字段。
// 2026-12-02 22:35:13 小欧 - 删 MemoryStats.expired/expiring_soon: 后端 stats 同步去此二恒零字段。
// 2026-12-02 22:58:17 小欧 - 删 MemoryListParams.expiring_days 死字段, getStats 注释去过期/临期措辞。
// 2026-12-03 小欧 - 新增 editItem: 人工编辑走 write_gate.revise_item 候选制修正(正文/类型变更生成修正
//   候选待确认、纯标注就地更新、撞活条目报 conflict), 返回 change_type/reason 供前端如实提示。
// 2026-12-03 opencode - 三堂会审落实: 反馈降权文案统一"有误"; 删 auto_superseded 字段, 修正候选一律
//   确认后经 revises 链替换旧条目; reason 契约补 invalid_status(非 active/candidate 不可编辑)。
// 2026-12-03 opencode - 管理端彻底删除: 新增 purgeItem(POST .../purge, 物理移除条目+审计+向量, 不可恢复),
//   与 deleteItem(丢弃=软删可恢复)并存; deleteItem 注释改"丢弃"。
// 2026-12-03 opencode - 术语精简: purgeItem 注释"彻底删除"→"删除"(物理移除语义/接口不变)。
// 2026-12-03 opencode - 三堂会审核实整改: 后端编辑契约已收敛为标题/正文/主题(删 kind/importance), 历史条目中
//   "类型变更"措辞为当时设计记录不删; 当前契约以 MemoryEditBody 三字段为准。

import api from './client';

/** 待确认风险说明：为何需要人工确认、分类与确认出错的风险（后端 review_plan 产出）。 */
export interface MemoryReview {
  /** model_inference | overwrite_active | low_authority */
  category: string;
  label: string;
  /** high | medium */
  risk: string;
  reason: string;
  risk_if_wrong: string;
}

/** 与 memory_items 表字段一一对应的只读视图；状态/类型/范围保留后端原值，前端只做标签映射。 */
export interface MemoryItem {
  mem_handle: string;
  scope: string;
  scope_ref: string;
  kind: string;
  subject: string | null;
  title: string;
  content: string;
  structured: string;
  source_type: string;
  source_ref: string;
  confidence: number;
  importance: number;
  valid_from: string | null;
  valid_to: string | null;
  recorded_at: string;
  superseded_by: string | null;
  status: string;
  last_used_at: string | null;
  use_count: number;
  content_hash: string;
  /** 仅待确认队列携带：需人工确认的风险说明；其它列表为 undefined。 */
  review?: MemoryReview | null;
}

export interface MemoryCandidateResult {
  items: MemoryItem[];
  /** 系统自动处理（频次达标/超时作废）的隐含偏好数，无需人工操作。 */
  auto_handled: number;
}

export interface MemoryMemHandlesBody {
  mem_handles: string[];
  /** 关联任务 id，可选：仅用于审计与观测回填。 */
  task_id?: string;
}

export interface MemoryFeedbackBody extends MemoryMemHandlesBody {
  /** true=加分，false=减分（质量评价/升降权）。 */
  accepted: boolean;
}

/** 人工编辑入参：仅传需改动的字段；标题/主题留空表示不改，正文清空会被后端拒绝。 */
export interface MemoryEditBody {
  title?: string;
  content?: string;
  subject?: string | null;
}

/** 人工编辑结果：change_type 区分修正候选/标注就地更新/无变化；reason 用于失败提示。 */
export interface MemoryEditResult {
  ok: boolean;
  change_type?: 'revised' | 'amended' | 'unchanged';
  mem_handle?: string;
  status?: string;
  revised_from?: string;
  /** revised 时回带原状态(active/candidate)：均需到待确认队列确认后替换旧条目。 */
  prev_status?: string;
  /** ok=false 时：conflict | dangerous | empty_content | not_found | empty_changes | invalid_status | internal_error */
  reason?: string;
  conflict_with?: string;
}

export interface MemoryListParams {
  status?: string;
  kind?: string;
  scope?: string;
  source_type?: string;
  /** 标题/主题/内容关键字。 */
  q?: string;
  recorded_from?: string;
  recorded_to?: string;
  /** 置信度下探阈值（严格小于）。 */
  confidence_below?: number;
  max_use_count?: number;
  sort?: string;
  limit?: number;
  offset?: number;
}

export interface MemoryItemListResult {
  items: MemoryItem[];
  total: number;
}

/** 记忆健康度聚合（GET /memory/stats）。 */
export interface MemoryStats {
  total: number;
  by_status: Record<string, number>;
  by_kind: Record<string, number>;
  by_scope: Record<string, number>;
  low_confidence: number;
}

export interface MemoryBatchResult {
  ok: boolean;
  changed: number;
}

/** 单条目审计链记录（memory_audit 只读视图）；before/after 为后端落库的 JSON 串。 */
export interface MemoryAuditEntry {
  id: number;
  mem_handle: string;
  action: string;
  actor: string;
  task_id: string | null;
  before_json: string | null;
  after_json: string | null;
  created_at: string;
}

/** 运行时情景记忆（只读派生，不落库）；scenario 为后端中文场景名。 */
export interface MemoryRuntimeEpisode {
  scenario: string;
  task_id: string;
  summary: string;
  status: string;
  last_step: number | null;
  last_tool: string;
  error_message: string;
  user_input: string;
  created_at: string;
  detail: string;
}

/** 运行时程序记忆：同签名历史任务的工具步骤快照。 */
export interface MemoryRuntimeProcedure {
  task_id: string;
  user_input: string;
  created_at: string;
  tool_steps: string[];
}

/** 运行时记忆只读快照（GET /memory/runtime）。 */
export interface MemoryRuntimeView {
  session_id: string;
  task_id: string | null;
  notice: string;
  episodes: MemoryRuntimeEpisode[];
  procedures: MemoryRuntimeProcedure[];
}

const readItems = (data: { items?: MemoryItem[] }): MemoryItem[] =>
  data.items ?? [];

export const memoryApi = {
  /** 待确认队列：仅需人工判断的候选，附风险说明；隐含偏好由系统自动处理不占队列。 */
  listCandidates: async (limit = 200): Promise<MemoryCandidateResult> => {
    const response = await api.get('/memory/candidates', { params: { limit } });
    return {
      items: readItems(response.data),
      auto_handled:
        typeof response.data?.auto_handled === 'number'
          ? response.data.auto_handled
          : 0,
    };
  },

  /** 记忆条目：多条件分页查询，返回当前页与同口径总数。 */
  listItems: async (
    params: MemoryListParams = {}
  ): Promise<MemoryItemListResult> => {
    const response = await api.get('/memory/items', { params });
    const items = readItems(response.data);
    const total =
      typeof response.data?.total === 'number'
        ? response.data.total
        : items.length;
    return { items, total };
  },

  /** 健康度聚合：状态/类型/范围计数与低置信。 */
  getStats: async (): Promise<MemoryStats> => {
    const response = await api.get('/memory/stats');
    return response.data as MemoryStats;
  },

  /** 批量通过候选，走 write_gate.confirm_items 同一入口。 */
  confirmCandidates: async (
    body: MemoryMemHandlesBody
  ): Promise<MemoryBatchResult> => {
    const response = await api.post('/memory/candidates/confirm', body);
    return response.data;
  },

  /** 批量拒绝候选，走 write_gate.reject_items 同一入口。 */
  rejectCandidates: async (
    body: MemoryMemHandlesBody
  ): Promise<MemoryBatchResult> => {
    const response = await api.post('/memory/candidates/reject', body);
    return response.data;
  },

  /** 丢弃条目（软删、可恢复：置 rejected），保留审计链。 */
  deleteItem: async (
    memHandle: string,
    taskId?: string
  ): Promise<{ ok: boolean }> => {
    const response = await api.delete(
      `/memory/items/${encodeURIComponent(memHandle)}`,
      { params: { task_id: taskId } }
    );
    return response.data;
  },

  /** 删除条目（物理移除、不可恢复）：区别于丢弃，后端 ok 为准。 */
  purgeItem: async (
    memHandle: string,
    taskId?: string
  ): Promise<{ ok: boolean }> => {
    const response = await api.post(
      `/memory/items/${encodeURIComponent(memHandle)}/purge`,
      undefined,
      { params: { task_id: taskId } }
    );
    return response.data;
  },

  /** 人工编辑正文/标题/主题：走 write_gate.revise_item 候选制修正，返回 change_type 供提示。 */
  editItem: async (
    memHandle: string,
    body: MemoryEditBody,
    taskId?: string
  ): Promise<MemoryEditResult> => {
    const response = await api.post(
      `/memory/items/${encodeURIComponent(memHandle)}/edit`,
      body,
      { params: { task_id: taskId } }
    );
    return response.data as MemoryEditResult;
  },

  /** 加分/减分回写，走 feedback.apply 同一入口。 */
  submitFeedback: async (
    body: MemoryFeedbackBody
  ): Promise<MemoryBatchResult> => {
    const response = await api.post('/memory/feedback', body);
    return response.data;
  },

  /** 恢复删除条目：rejected→候选（仍需确认才生效）；ok=false 表示不可恢复（如安全拦截壳）。 */
  restoreItem: async (
    memHandle: string,
    taskId?: string
  ): Promise<{ ok: boolean }> => {
    const response = await api.post(
      `/memory/items/${encodeURIComponent(memHandle)}/restore`,
      undefined,
      { params: { task_id: taskId } }
    );
    return response.data;
  },

  /** 单条目审计链（最新在前）。 */
  listItemAudit: async (
    memHandle: string,
    limit = 50
  ): Promise<MemoryAuditEntry[]> => {
    const response = await api.get(
      `/memory/items/${encodeURIComponent(memHandle)}/audit`,
      { params: { limit } }
    );
    return (response.data?.items ?? []) as MemoryAuditEntry[];
  },

  /** 运行时记忆只读视图：按会话/任务实时派生情景与程序记忆，不落库。 */
  getRuntime: async (
    sessionId: string,
    taskId?: string,
    userInput?: string
  ): Promise<MemoryRuntimeView> => {
    const response = await api.get('/memory/runtime', {
      params: { session_id: sessionId, task_id: taskId, user_input: userInput },
    });
    return response.data as MemoryRuntimeView;
  },
};
