// 编辑历史: 2026-11-30 小欧 - 新建: 记忆管理页 API 层(候选队列/条目列表/批量确认/批量拒绝/
//   软删除/反馈回写), 契约对齐 api/v1/memory_routes.py, 前端只做薄壳不再判定门控与打分。
// 2026-11-30 小欧 - 整改: 删除仅软删除, 移除 soft 参数与物理删除通道。
// 2026-11-30 opencode - 补齐治理契约: 新增 restoreItem(rejected→候选)与 listItemAudit(单条目审计链),
//   对接 store.restore_item / store.list_item_audit, 前端仍只回显后端真实结果。
import api from './client';

/** 与 memory_items 表字段一一对应的只读视图；状态/类型/范围保留后端原值，前端只做标签映射。 */
export interface MemoryItem {
  id: string;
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
}

export interface MemoryItemIdsBody {
  item_ids: string[];
  /** 关联任务 id，可选：仅用于审计与观测回填。 */
  task_id?: string;
}

export interface MemoryFeedbackBody extends MemoryItemIdsBody {
  /** true=采纳，false=纠正。 */
  accepted: boolean;
}

export interface MemoryListParams {
  status?: string;
  kind?: string;
  scope?: string;
  limit?: number;
}

export interface MemoryBatchResult {
  ok: boolean;
  changed: number;
}

/** 单条目审计链记录（memory_audit 只读视图）；before/after 为后端落库的 JSON 串。 */
export interface MemoryAuditEntry {
  id: number;
  item_id: string;
  action: string;
  actor: string;
  task_id: string | null;
  before_json: string | null;
  after_json: string | null;
  created_at: string;
}

const readItems = (data: { items?: MemoryItem[] }): MemoryItem[] =>
  data.items ?? [];

export const memoryApi = {
  /** 候选队列：管理页批量确认的数据源。 */
  listCandidates: async (limit = 200): Promise<MemoryItem[]> => {
    const response = await api.get('/memory/candidates', { params: { limit } });
    return readItems(response.data);
  },

  /** 记忆条目：按状态/类型/范围筛选。 */
  listItems: async (params: MemoryListParams = {}): Promise<MemoryItem[]> => {
    const response = await api.get('/memory/items', { params });
    return readItems(response.data);
  },

  /** 批量通过候选，走 write_gate.confirm_items 同一入口。 */
  confirmCandidates: async (
    body: MemoryItemIdsBody
  ): Promise<MemoryBatchResult> => {
    const response = await api.post('/memory/candidates/confirm', body);
    return response.data;
  },

  /** 批量拒绝候选，走 write_gate.reject_items 同一入口。 */
  rejectCandidates: async (
    body: MemoryItemIdsBody
  ): Promise<MemoryBatchResult> => {
    const response = await api.post('/memory/candidates/reject', body);
    return response.data;
  },

  /** 软删除条目（置 rejected），保留审计链。 */
  deleteItem: async (
    itemId: string,
    taskId?: string
  ): Promise<{ ok: boolean }> => {
    const response = await api.delete(
      `/memory/items/${encodeURIComponent(itemId)}`,
      { params: { task_id: taskId } }
    );
    return response.data;
  },

  /** 采纳/纠正回写，走 feedback.apply 同一入口。 */
  submitFeedback: async (
    body: MemoryFeedbackBody
  ): Promise<MemoryBatchResult> => {
    const response = await api.post('/memory/feedback', body);
    return response.data;
  },

  /** 恢复软删除条目：rejected→候选（仍需确认才生效）；ok=false 表示不可恢复（如安全拒绝壳）。 */
  restoreItem: async (itemId: string, taskId?: string): Promise<{ ok: boolean }> => {
    const response = await api.post(
      `/memory/items/${encodeURIComponent(itemId)}/restore`,
      undefined,
      { params: { task_id: taskId } }
    );
    return response.data;
  },

  /** 单条目审计链（最新在前）。 */
  listItemAudit: async (
    itemId: string,
    limit = 50
  ): Promise<MemoryAuditEntry[]> => {
    const response = await api.get(
      `/memory/items/${encodeURIComponent(itemId)}/audit`,
      { params: { limit } }
    );
    return (response.data?.items ?? []) as MemoryAuditEntry[];
  },
};
