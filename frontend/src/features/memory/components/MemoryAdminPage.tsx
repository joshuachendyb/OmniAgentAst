// 编辑历史: 2026-11-30 小欧 - 新建: 记忆管理页容器(候选队列/条目筛选/反馈/删除);
//   业务全部经 memory.api 走后端唯一入口, 前端只做视图态与批量选择, 不复制门控/打分/去冗余。
// 2026-11-30 小欧 - 状态条读开关改走 getGroup('memory'), 不再拉全量设置组, 缩小数据面。
// 2026-11-30 小沈 - 补齐治理交互: 单条通过/拒绝、恢复删除、审计抽屉; 反馈与删除以真实 changed 判定
//   结果; 加载成功清错误横幅; 「去设置页配置」直达 /settings2?tab=memory。
// 2026-11-30 小沈 - 体验重构: 健康度概览条(可下钻) + 工具栏搜索/快捷视图/排序 + 服务端分页;
//   全局 busy 改为行级 pending; 条目多选批量(删除/恢复/采纳/纠正) + 删除撤销; 详情抽屉承载六区与审计。
// 2026-11-30 小沈 - 新增「运行时记忆」只读 Tab, 复用 MemoryRuntimePanel, 不改既有候选/条目逻辑。
// 2026-11-30 小沈 - 修复: 条目请求加序号, 丢弃过期响应, 避免快速翻页/改筛选时旧结果覆盖新页。
// 2026-12-01 小沈 - 记忆开关关闭时给出「记忆未启用」引导条, 一键直达设置页开启,
//   纯前端提示, 不改后端契约与管理页既有业务。

// 2026-12-02 小沈 - 术语统一: 候选队列→待确认队列、通过→确认、软删除→删除、已拒绝→已移除; 仅改名文案。
// 2026-12-02 小沈 - 待确认队列收紧: listCandidates 现返回 {items, auto_handled}, 队列只含需人工判断的
//   候选, auto_handled(系统自动处理的隐含偏好)透传给 CandidateQueue 说明, 不占人工操作面。
// 2026-12-02 22:22:23 小欧 - 对换两个 Tab 的标题文字: 待确认队列↔记忆条目; 内容与默认页不变。
// 2026-12-02 22:30:00 小欧 - 修概览卡片"点了没反应": pickQuick 切到承载筛选的条目表 Tab(items);
//   工具栏 chips 同调 pickQuick, 已在表内时 setTab 幂等无副作用。
// 2026-12-02 22:35:13 小欧 - 删临期相关: pickQuick 不再清 expiring_days(该筛选已无入口)。
// 2026-12-02 22:47:13 小欧 - 第三个 Tab 标题「运行时记忆」改「注入的记忆」: 名副其实(展示实际注入的派生记忆); key 与内容不变。
// 2026-12-02 22:49:16 小欧 - 第三个 Tab 标题再精确化为「情景与步骤注入预览」: 点明内容是情景事件+操作步骤且为现场演算; key 与内容不变。
// 2026-12-02 22:52:48 小欧 - 第三个 Tab 标题定为「情景与步骤」(简洁), 详见面板内标题; key 与内容不变。
// 2026-12-03 08:10 小欧 - 修复条目加载态竞态: itemsLoading 改由 loadItems 按请求序号自管,
//   仅最后发起的请求收起加载态; 原由过滤 effect 的 alive 控制, 与 refreshAll 并发时重复请求/加载态错位。
// 2026-12-03 09:35 小欧 - 修复 Tab 标题与内容错位: candidates(首Tab)渲染待确认队列却标"记忆条目"、
//   items(Tab2)渲染条目表却标"待确认队列"; 恢复为 candidates→待确认队列(带未确认Badge)、items→记忆条目,
//   标题与内容及设计一致; 内容/默认Tab/pickQuick 切 items 逻辑均不变。
// 2026-12-03 小欧 - 接入编辑弹窗: MemoryEditModal 走 revise 候选制修正, 成功后刷新并按 change_type 提示;
//   正文变更生成修正候选待确认、仅改标注就地更新、撞活条目报冲突, 结果全按后端返回如实提示。
// 2026-12-03 opencode - 三堂会审落实: 编辑结果统一"确认后替换"提示(候选/生效同口径); 补 invalid_status
//   提示(仅 active/candidate 可编辑); 批量降权提示文案由"纠正"改"标记有误"。
// 2026-12-03 opencode - 删除→丢弃 + 彻底删除: 新增 purgeIds(逐条 memoryApi.purgeItem 物理不可恢复, 无撤销,
//   成功后刷新并关闭被删条目详情抽屉), 接 onPurge 到条目表/确认队列/详情抽屉; 丢弃 undo toast 文案改"已丢弃"。
// 2026-12-03 opencode - 术语精简: purgeIds 成功/失败提示"彻底删除"→"删除"(物理不可恢复语义不变)。
// 2026-12-03 opencode - 术语定型: 批量反馈提示→"否决"(动作词), 降权语义不变。
// 2026-12-03 opencode - 术语再定型: 批量反馈提示"采纳/否决"→"加分/减分"(评分语义); 行为不变。

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, Badge, Button, Card, Space, Tabs, Tag, message } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { memoryApi } from '@/services/api/memory.api';
import type {
  MemoryBatchResult,
  MemoryItem,
  MemoryStats,
} from '@/services/api/memory.api';
import { settingsApi } from '@/services/api/settings.api';
import {
  showInfo,
  showOperationSuccess,
  showSaveError,
  showWarning,
} from '@/utils/chatMessages';
import { Colors, FontSize, FontWeight, Spacing } from '@/utils/stepStyles';
import { CandidateQueue } from './CandidateQueue';
import { MemoryEditModal } from './MemoryEditModal';
import type { MemoryEditValues } from './MemoryEditModal';
import { MemoryItemDetailDrawer } from './MemoryItemDetailDrawer';
import { MemoryItemTable } from './MemoryItemTable';
import { MemoryStatsBar } from './MemoryStatsBar';
import { MemoryToolbar } from './MemoryToolbar';
import { MemoryRuntimePanel } from './MemoryRuntimePanel';
import { memoryPagination } from '../constants/memoryTokens';
import {
  DEFAULT_MEMORY_FILTERS,
  activeQuickFilter,
  quickFilterParams,
  toListParams,
} from '../types';
import type { MemoryFilters, MemoryTabKey, QuickFilterKey } from '../types';

const unionIds = (prev: string[], ids: string[]): string[] =>
  Array.from(new Set([...prev, ...ids]));

export const MemoryAdminPage: React.FC = () => {
  const navigate = useNavigate();
  const [tab, setTab] = useState<MemoryTabKey>('candidates');
  const [candidates, setCandidates] = useState<MemoryItem[]>([]);
  const [autoHandled, setAutoHandled] = useState(0);
  const [items, setItems] = useState<MemoryItem[]>([]);
  const [stats, setStats] = useState<MemoryStats | null>(null);
  const [filters, setFilters] = useState<MemoryFilters>(DEFAULT_MEMORY_FILTERS);
  const [searchText, setSearchText] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(memoryPagination.defaultPageSize);
  const [total, setTotal] = useState(0);
  const [selectedCandidateHandles, setSelectedCandidateHandles] = useState<
    string[]
  >([]);
  const [selectedMemHandles, setSelectedMemHandles] = useState<string[]>([]);
  const [pendingHandles, setPendingHandles] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [itemsLoading, setItemsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [memoryEnabled, setMemoryEnabled] = useState<boolean | null>(null);
  const [detailItem, setDetailItem] = useState<MemoryItem | null>(null);
  const [editingItem, setEditingItem] = useState<MemoryItem | null>(null);
  const [editSubmitting, setEditSubmitting] = useState(false);
  const itemsReqSeq = useRef(0);

  const loadMemoryEnabled = useCallback(async () => {
    try {
      const group = await settingsApi.getGroup('memory');
      const raw = group.data?.['memory.enabled'];
      setMemoryEnabled(typeof raw === 'boolean' ? raw : null);
    } catch {
      // 只读状态条：读取失败不影响管理操作，显示"未知"即可。
      setMemoryEnabled(null);
    }
  }, []);

  const loadCandidates = useCallback(async () => {
    const data = await memoryApi.listCandidates();
    setCandidates(data.items);
    setAutoHandled(data.auto_handled);
    setSelectedCandidateHandles((prev) =>
      prev.filter((id) => data.items.some((item) => item.mem_handle === id))
    );
    setDetailItem((prev) =>
      prev
        ? (data.items.find((item) => item.mem_handle === prev.mem_handle) ??
          prev)
        : prev
    );
  }, []);

  const loadItems = useCallback(async () => {
    const seq = ++itemsReqSeq.current;
    setItemsLoading(true);
    try {
      const result = await memoryApi.listItems(
        toListParams(filters, page, pageSize)
      );
      if (seq !== itemsReqSeq.current) return;
      setItems(result.items);
      setTotal(result.total);
      if (result.items.length === 0 && result.total > 0 && page > 1) {
        // 末页被删空/筛选后越界：回退一页，避免停留在空页。
        setPage((prev) => Math.max(1, prev - 1));
      }
      setDetailItem((prev) =>
        prev
          ? (result.items.find((item) => item.mem_handle === prev.mem_handle) ??
            prev)
          : prev
      );
    } finally {
      // 仅最后发起的请求收起加载态，避免并发请求互相提前清态。
      if (seq === itemsReqSeq.current) setItemsLoading(false);
    }
  }, [filters, page, pageSize]);

  const loadStats = useCallback(async () => {
    setStats(await memoryApi.getStats());
  }, []);

  // 元数据（候选/概览/开关）与条目列表分离加载，筛选只触发条目重载。
  useEffect(() => {
    setLoadError(null);
    Promise.all([loadCandidates(), loadStats(), loadMemoryEnabled()])
      .catch((error) =>
        setLoadError(error instanceof Error ? error.message : String(error))
      )
      .finally(() => setLoading(false));
  }, [loadCandidates, loadStats, loadMemoryEnabled]);

  useEffect(() => {
    let alive = true;
    loadItems()
      .then(() => {
        if (alive) setLoadError(null);
      })
      .catch((error) => {
        if (alive) {
          setLoadError(error instanceof Error ? error.message : String(error));
        }
      });
    return () => {
      alive = false;
    };
  }, [loadItems]);

  // 搜索输入防抖落到筛选，避免逐字请求；清空即回到无关键字。
  useEffect(() => {
    const timer = window.setTimeout(() => {
      const next = searchText.trim() || undefined;
      setFilters((prev) => (prev.q === next ? prev : { ...prev, q: next }));
      setPage(1);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchText]);

  const refreshAll = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      await Promise.all([
        loadCandidates(),
        loadStats(),
        loadItems(),
        loadMemoryEnabled(),
      ]);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : String(error));
    } finally {
      setLoading(false);
    }
  }, [loadCandidates, loadStats, loadItems, loadMemoryEnabled]);

  const applyFilters = (patch: Partial<MemoryFilters>) => {
    setFilters((prev) => ({ ...prev, ...patch }));
    setPage(1);
    setSelectedMemHandles([]);
  };

  const pickQuick = (key: QuickFilterKey) => {
    setTab('items');
    applyFilters({
      status: undefined,
      confidence_below: undefined,
      max_use_count: undefined,
      ...quickFilterParams(key),
    });
  };

  const resetFilters = () => {
    setFilters({ ...DEFAULT_MEMORY_FILTERS });
    setSearchText('');
    setPage(1);
    setSelectedMemHandles([]);
  };

  const handlePageChange = (nextPage: number, nextSize: number) => {
    setPage(nextPage);
    setPageSize(nextSize);
    setSelectedMemHandles([]);
  };

  const addPending = (ids: string[]) =>
    setPendingHandles((prev) => unionIds(prev, ids));
  const removePending = (ids: string[]) =>
    setPendingHandles((prev) => prev.filter((id) => !ids.includes(id)));

  const restoreIds = async (ids: string[]) => {
    if (ids.length === 0) return;
    addPending(ids);
    try {
      const results = await Promise.allSettled(
        ids.map((id) => memoryApi.restoreItem(id))
      );
      let restored = 0;
      results.forEach((result) => {
        if (result.status === 'fulfilled' && result.value.ok) restored += 1;
      });
      if (restored > 0) showOperationSuccess(`已恢复 ${restored} 条为待确认`);
      const failed = ids.length - restored;
      if (failed > 0) {
        showWarning(`${failed} 条不可恢复（安全拒绝的脱敏壳或状态已变化）`);
      }
      setSelectedMemHandles([]);
      await refreshAll();
      // 状态已变的条目关闭详情，避免抽屉停留在旧状态。
      setDetailItem((prev) =>
        prev && ids.includes(prev.mem_handle) ? null : prev
      );
    } catch (error) {
      showSaveError(
        error instanceof Error ? `恢复失败：${error.message}` : '恢复失败'
      );
    } finally {
      removePending(ids);
    }
  };

  const showUndoToast = (ids: string[]) => {
    const key = `memory-delete-${Date.now()}`;
    message.open({
      key,
      type: 'success',
      duration: 6,
      content: (
        <Space size={Spacing.SM}>
          <span>{`已丢弃 ${ids.length} 条记忆条目`}</span>
          <Button
            type="link"
            size="small"
            onClick={() => {
              message.destroy(key);
              void restoreIds(ids);
            }}
          >
            撤销
          </Button>
        </Space>
      ),
    });
  };

  const deleteIds = async (ids: string[]) => {
    if (ids.length === 0) return;
    addPending(ids);
    try {
      const results = await Promise.allSettled(
        ids.map((id) => memoryApi.deleteItem(id))
      );
      const deletedIds: string[] = [];
      results.forEach((result, index) => {
        if (result.status === 'fulfilled' && result.value.ok) {
          deletedIds.push(ids[index]);
        }
      });
      if (deletedIds.length > 0) showUndoToast(deletedIds);
      const failed = ids.length - deletedIds.length;
      if (failed > 0) showWarning(`${failed} 条未丢弃（可能已不存在）`);
      setSelectedMemHandles([]);
      await refreshAll();
      setDetailItem((prev) =>
        prev && ids.includes(prev.mem_handle) ? null : prev
      );
    } catch (error) {
      showSaveError(
        error instanceof Error ? `丢弃失败：${error.message}` : '丢弃失败'
      );
    } finally {
      removePending(ids);
    }
  };

  const purgeIds = async (ids: string[]) => {
    if (ids.length === 0) return;
    addPending(ids);
    try {
      const results = await Promise.allSettled(
        ids.map((id) => memoryApi.purgeItem(id))
      );
      let purged = 0;
      results.forEach((result) => {
        if (result.status === 'fulfilled' && result.value.ok) purged += 1;
      });
      if (purged > 0) {
        showOperationSuccess(`已删除 ${purged} 条记忆（不可恢复）`);
      }
      const failed = ids.length - purged;
      if (failed > 0) showWarning(`${failed} 条未删除（可能已不存在）`);
      setSelectedMemHandles([]);
      await refreshAll();
      // 删除不可恢复：命中被删条目的详情抽屉直接关闭。
      setDetailItem((prev) =>
        prev && ids.includes(prev.mem_handle) ? null : prev
      );
    } catch (error) {
      showSaveError(
        error instanceof Error ? `删除失败：${error.message}` : '删除失败'
      );
    } finally {
      removePending(ids);
    }
  };

  const runBatch = async (
    ids: string[],
    run: () => Promise<MemoryBatchResult>,
    verb: string
  ) => {
    if (ids.length === 0) return;
    addPending(ids);
    try {
      const result = await run();
      const skipped = ids.length - result.changed;
      if (skipped > 0) {
        showWarning(
          `${verb} ${result.changed} 条；${skipped} 条状态已变化，未处理`
        );
      } else {
        showOperationSuccess(`${verb} ${result.changed} 条`);
      }
      setSelectedCandidateHandles([]);
      setSelectedMemHandles([]);
      await refreshAll();
      setDetailItem((prev) =>
        prev && ids.includes(prev.mem_handle) ? null : prev
      );
    } catch (error) {
      showSaveError(
        error instanceof Error ? `${verb}失败：${error.message}` : `${verb}失败`
      );
    } finally {
      removePending(ids);
    }
  };

  const handleConfirm = (ids: string[]) =>
    void runBatch(
      ids,
      () => memoryApi.confirmCandidates({ mem_handles: ids }),
      '确认'
    );

  const handleReject = (ids: string[]) =>
    void runBatch(
      ids,
      () => memoryApi.rejectCandidates({ mem_handles: ids }),
      '拒绝'
    );

  const handleFeedback = (ids: string[], accepted: boolean) =>
    void runBatch(
      ids,
      () => memoryApi.submitFeedback({ mem_handles: ids, accepted }),
      accepted ? '加分' : '减分'
    );

  const handleEditSubmit = async (values: MemoryEditValues) => {
    if (!editingItem) return;
    const handle = editingItem.mem_handle;
    setEditSubmitting(true);
    addPending([handle]);
    try {
      const result = await memoryApi.editItem(handle, values);
      if (result.ok) {
        if (result.change_type === 'revised') {
          showOperationSuccess(
            '已生成修正候选，请到「待确认队列」确认后替换原记忆'
          );
        } else if (result.change_type === 'amended') {
          showOperationSuccess('已更新标题/主题等标注，正文未变');
        } else {
          showInfo('内容无变化');
        }
        setEditingItem(null);
        setDetailItem((prev) =>
          prev && prev.mem_handle === handle ? null : prev
        );
        await refreshAll();
      } else {
        switch (result.reason) {
          case 'conflict':
            showWarning(
              `新内容与已有记忆（${result.conflict_with ?? '其它条目'}）重复，未合并；请先处理该重复条目或调整内容`
            );
            break;
          case 'dangerous':
            showSaveError('内容涉及路径/凭据/破坏性操作，已拒绝保存');
            break;
          case 'empty_content':
            showSaveError('正文不能为空');
            break;
          case 'not_found':
            showWarning('该记忆已不存在，请刷新');
            break;
          case 'invalid_status':
            showWarning('该记忆当前状态不可编辑，请刷新后重试');
            break;
          default:
            showSaveError('保存失败，请重试');
        }
      }
    } catch (error) {
      showSaveError(
        error instanceof Error ? `保存失败：${error.message}` : '保存失败'
      );
    } finally {
      setEditSubmitting(false);
      removePending([handle]);
    }
  };

  const batchBusy = pendingHandles.length > 0;

  const switchTag = () => {
    if (memoryEnabled === true) return <Tag color="green">记忆注入已开启</Tag>;
    if (memoryEnabled === false) return <Tag>记忆注入已关闭</Tag>;
    return <Tag color="gold">记忆开关未知</Tag>;
  };

  return (
    <Card size="small">
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: Spacing.SM,
          marginBottom: Spacing.MD,
          flexWrap: 'wrap',
        }}
      >
        <Space size={Spacing.SM}>
          <span
            style={{
              color: Colors.TEXT.STRONG,
              fontSize: FontSize.SUBHEAD,
              fontWeight: FontWeight.BOLD,
            }}
          >
            记忆管理
          </span>
          {switchTag()}
        </Space>
        <Space size={Spacing.SM}>
          <Button
            size="small"
            icon={<ReloadOutlined />}
            loading={loading}
            onClick={() => void refreshAll()}
          >
            刷新
          </Button>
          <Button
            type="link"
            size="small"
            onClick={() => navigate('/settings2?tab=memory')}
          >
            去设置页配置
          </Button>
        </Space>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          message="记忆数据加载失败"
          description={loadError}
          style={{ marginBottom: Spacing.SM }}
          action={
            <Button size="small" onClick={() => void refreshAll()}>
              重试
            </Button>
          }
        />
      )}

      {memoryEnabled === false && (
        <Alert
          type="info"
          showIcon
          message="记忆能力当前未启用"
          description="记忆注入与自动摄取均已关闭，任务不会自动写入或召回记忆。开启后记忆才能在任务收尾自动沉淀并在后续任务中注入。"
          style={{ marginBottom: Spacing.SM }}
          action={
            <Button
              size="small"
              type="primary"
              onClick={() => navigate('/settings2?tab=memory')}
            >
              去开启
            </Button>
          }
        />
      )}

      <MemoryStatsBar
        stats={stats}
        active={activeQuickFilter(filters)}
        loading={loading}
        onPick={pickQuick}
      />

      <Tabs
        activeKey={tab}
        onChange={(key) => setTab(key as MemoryTabKey)}
        items={[
          {
            key: 'candidates',
            label: (
              <span>
                待确认队列{' '}
                <Badge
                  count={candidates.length}
                  size="small"
                  showZero={false}
                />
              </span>
            ),
            children: (
              <CandidateQueue
                items={candidates}
                loading={loading}
                autoHandled={autoHandled}
                busy={batchBusy}
                selectedHandles={selectedCandidateHandles}
                onSelect={setSelectedCandidateHandles}
                onConfirm={handleConfirm}
                onReject={handleReject}
                onDetail={setDetailItem}
                onEdit={setEditingItem}
                onPurge={(id) => void purgeIds([id])}
              />
            ),
          },
          {
            key: 'items',
            label: '记忆条目',
            children: (
              <Space
                direction="vertical"
                size={Spacing.SM}
                style={{ width: '100%' }}
              >
                <MemoryToolbar
                  filters={filters}
                  active={activeQuickFilter(filters)}
                  searchText={searchText}
                  total={total}
                  loading={itemsLoading}
                  onSearchTextChange={setSearchText}
                  onFiltersChange={applyFilters}
                  onQuickPick={pickQuick}
                  onReset={resetFilters}
                />
                <MemoryItemTable
                  items={items}
                  loading={loading || itemsLoading}
                  total={total}
                  page={page}
                  pageSize={pageSize}
                  pendingHandles={pendingHandles}
                  selectedHandles={selectedMemHandles}
                  onPageChange={handlePageChange}
                  onSelect={setSelectedMemHandles}
                  onDelete={(memHandle) => void deleteIds([memHandle])}
                  onPurge={(memHandle) => void purgeIds([memHandle])}
                  onRestore={(memHandle) => void restoreIds([memHandle])}
                  onFeedback={(memHandle, accepted) =>
                    handleFeedback([memHandle], accepted)
                  }
                  onEdit={(item) => setEditingItem(item)}
                  onBatchDelete={(ids) => void deleteIds(ids)}
                  onBatchRestore={(ids) => void restoreIds(ids)}
                  onBatchFeedback={(ids, accepted) =>
                    handleFeedback(ids, accepted)
                  }
                  onDetail={setDetailItem}
                />
              </Space>
            ),
          },
          {
            key: 'runtime',
            label: '情景与步骤',
            children: <MemoryRuntimePanel />,
          },
        ]}
      />

      <MemoryItemDetailDrawer
        item={detailItem}
        open={detailItem !== null}
        busy={
          detailItem ? pendingHandles.includes(detailItem.mem_handle) : false
        }
        onClose={() => setDetailItem(null)}
        onConfirm={(memHandle) => handleConfirm([memHandle])}
        onReject={(memHandle) => handleReject([memHandle])}
        onFeedback={(memHandle, accepted) =>
          handleFeedback([memHandle], accepted)
        }
        onEdit={setEditingItem}
        onDelete={(memHandle) => void deleteIds([memHandle])}
        onPurge={(memHandle) => void purgeIds([memHandle])}
        onRestore={(memHandle) => void restoreIds([memHandle])}
      />

      <MemoryEditModal
        item={editingItem}
        open={editingItem !== null}
        submitting={editSubmitting}
        onCancel={() => setEditingItem(null)}
        onSubmit={(values) => void handleEditSubmit(values)}
      />
    </Card>
  );
};
