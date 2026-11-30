// 编辑历史: 2026-11-30 小欧 - 新建: 记忆管理页容器(候选队列/条目筛选/反馈/软删除);
//   业务全部经 memory.api 走后端唯一入口, 前端只做视图态与批量选择, 不复制门控/打分/去冗余。
// 2026-11-30 小欧 - 状态条读开关改走 getGroup('memory'), 不再拉全量设置组, 缩小数据面。
import React, { useCallback, useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Space, Tabs, Tag } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { memoryApi } from '@/services/api/memory.api';
import type {
  MemoryBatchResult,
  MemoryItem,
  MemoryListParams,
} from '@/services/api/memory.api';
import { settingsApi } from '@/services/api/settings.api';
import {
  showOperationSuccess,
  showSaveError,
  showWarning,
} from '@/utils/chatMessages';
import { Colors, FontSize, Spacing } from '@/utils/stepStyles';
import { CandidateQueue } from './CandidateQueue';
import { MemoryItemTable } from './MemoryItemTable';

type TabKey = 'candidates' | 'items';

export const MemoryAdminPage: React.FC = () => {
  const navigate = useNavigate();
  const [tab, setTab] = useState<TabKey>('candidates');
  const [candidates, setCandidates] = useState<MemoryItem[]>([]);
  const [items, setItems] = useState<MemoryItem[]>([]);
  const [filters, setFilters] = useState<MemoryListParams>({});
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [itemsLoading, setItemsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [memoryEnabled, setMemoryEnabled] = useState<boolean | null>(null);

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
    setCandidates(data);
    setSelectedIds((prev) =>
      prev.filter((id) => data.some((c) => c.id === id))
    );
  }, []);

  const loadItems = useCallback(async () => {
    const data = await memoryApi.listItems({ ...filters, limit: 500 });
    setItems(data);
  }, [filters]);

  const loadMeta = useCallback(async () => {
    await Promise.all([loadCandidates(), loadMemoryEnabled()]);
  }, [loadCandidates, loadMemoryEnabled]);

  const refresh = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      await Promise.all([loadMeta(), loadItems()]);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : String(error));
    } finally {
      setLoading(false);
    }
  }, [loadMeta, loadItems]);

  // 初次进入只拉候选队列与开关；条目由下方筛选效应独立加载。
  useEffect(() => {
    setLoadError(null);
    loadMeta()
      .catch((error) =>
        setLoadError(error instanceof Error ? error.message : String(error))
      )
      .finally(() => setLoading(false));
  }, [loadMeta]);

  // 筛选变化（含首次）只重载条目，不牵连候选队列与开关，避免一次筛选触发整页刷新。
  useEffect(() => {
    let alive = true;
    setItemsLoading(true);
    loadItems()
      .catch((error) => {
        if (alive) {
          setLoadError(error instanceof Error ? error.message : String(error));
        }
      })
      .finally(() => {
        if (alive) setItemsLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [loadItems]);

  const changeFilter = (patch: Partial<MemoryListParams>) => {
    setFilters((prev) => ({ ...prev, ...patch }));
  };

  const runBatch = async (
    selected: string[],
    run: () => Promise<MemoryBatchResult>,
    verb: string
  ) => {
    setBusy(true);
    try {
      const result = await run();
      const skipped = selected.length - result.changed;
      if (skipped > 0) {
        showWarning(
          `${verb} ${result.changed} 条；${skipped} 条状态已变化，未处理`
        );
      } else {
        showOperationSuccess(`${verb} ${result.changed} 条`);
      }
      setSelectedIds([]);
      await refresh();
    } catch (error) {
      showSaveError(
        error instanceof Error ? `${verb}失败：${error.message}` : `${verb}失败`
      );
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = (ids: string[]) =>
    void runBatch(
      ids,
      () => memoryApi.confirmCandidates({ item_ids: ids }),
      '通过'
    );

  const handleReject = (ids: string[]) =>
    void runBatch(
      ids,
      () => memoryApi.rejectCandidates({ item_ids: ids }),
      '拒绝'
    );

  const handleDelete = async (itemId: string) => {
    setBusy(true);
    try {
      const result = await memoryApi.deleteItem(itemId);
      if (result.ok) showOperationSuccess('已软删除');
      else showWarning('未删除：条目可能已不存在');
      await refresh();
    } catch (error) {
      showSaveError(
        error instanceof Error ? `删除失败：${error.message}` : '删除失败'
      );
    } finally {
      setBusy(false);
    }
  };

  const handleFeedback = async (itemId: string, accepted: boolean) => {
    setBusy(true);
    try {
      const result = await memoryApi.submitFeedback({
        item_ids: [itemId],
        accepted,
      });
      if (result.ok) {
        showOperationSuccess(accepted ? '已标记采纳' : '已标记纠正');
      }
      await refresh();
    } catch (error) {
      showSaveError(
        error instanceof Error ? `反馈失败：${error.message}` : '反馈失败'
      );
    } finally {
      setBusy(false);
    }
  };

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
              fontWeight: 600,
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
            onClick={() => void refresh()}
          >
            刷新
          </Button>
          <Button
            type="link"
            size="small"
            onClick={() => navigate('/settings2')}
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
            <Button size="small" onClick={() => void refresh()}>
              重试
            </Button>
          }
        />
      )}

      <Tabs
        activeKey={tab}
        onChange={(key) => setTab(key as TabKey)}
        items={[
          {
            key: 'candidates',
            label: (
              <span>
                候选队列{' '}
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
                busy={busy}
                selectedIds={selectedIds}
                onSelect={setSelectedIds}
                onConfirm={handleConfirm}
                onReject={handleReject}
              />
            ),
          },
          {
            key: 'items',
            label: '记忆条目',
            children: (
              <MemoryItemTable
                items={items}
                loading={loading || itemsLoading}
                busy={busy}
                filters={filters}
                onFilterChange={changeFilter}
                onDelete={(itemId) => void handleDelete(itemId)}
                onFeedback={(itemId, accepted) =>
                  void handleFeedback(itemId, accepted)
                }
              />
            ),
          },
        ]}
      />
    </Card>
  );
};
