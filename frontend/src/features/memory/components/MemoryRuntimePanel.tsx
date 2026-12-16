// 编辑历史: 2026-11-30 小沈 - 新建: 运行时记忆只读面板(会话/任务选择 → 情景四场景 + 程序同类任务步骤),
//   数据全走后端 GET /memory/runtime 实时派生; 前端不落库、不改状态、不自算签名与情景。
//   情景/程序均由后端按真实会话任务计算, 前端只做标签映射与只读回显。
// 2026-11-30 小沈 - 修复: 清空/切换会话时清除残留错误并同步清空任务, 避免中间态越界请求。

// 2026-12-02 小沈 - 术语统一: 情景记忆→情景事件、程序记忆→操作步骤; 仅展示文案, 数据契约不变。
// 2026-12-02 22:52:48 小欧 - 面板标题改「运行时注入信息预览（只读）」: 与 Tab「情景与步骤」分工, 明确是注入预览且只读。
// 2026-12-02 22:58:17 小欧 - 读取失败兜底文案改「情景与步骤预览读取失败」, 与面板标题一致。
// 2026-12-16 小欧 - 会话任务集合键对齐后端 items(原 tasks)。

import React, { useEffect, useMemo, useState } from 'react';
import { Alert, Card, Empty, Select, Space, Spin, Tag } from 'antd';
import { memoryApi } from '@/services/api/memory.api';
import type { MemoryRuntimeView } from '@/services/api/memory.api';
import { sessionApi } from '@/services/api/session.api';
import type { Session } from '@/services/api/session.api';
import { sessionTaskApi } from '@/services/api/task.api';
import type { SessionTaskItem } from '@/services/api/task.api';
import { formatTimestampSec } from '@/utils/time';
import {
  Colors,
  FontFamily,
  FontSize,
  FontWeight,
  Radius,
  Spacing,
} from '@/utils/stepStyles';
import { LineHeight } from '@/theme/spacing';
import { memoryEpisodeScenarioColor } from '../constants/labels';
import { memoryLayout } from '../constants/memoryTokens';

const shorten = (text: string, limit = 100): string => {
  const compact = (text || '').replace(/\s+/g, ' ').trim();
  return compact.length <= limit ? compact : `${compact.slice(0, limit - 1)}…`;
};

const SectionTitle: React.FC<{ text: string; count: number }> = ({
  text,
  count,
}) => (
  <div
    style={{
      display: 'flex',
      alignItems: 'center',
      gap: Spacing.SM,
      margin: `${Spacing.LG}px 0 ${Spacing.SM}px`,
    }}
  >
    <span
      style={{
        fontSize: FontSize.SUBHEAD,
        fontWeight: FontWeight.BOLD,
        color: Colors.TEXT.PRIMARY,
      }}
    >
      {text}
    </span>
    <span style={{ fontSize: FontSize.SMALL, color: Colors.TEXT.SECONDARY }}>
      共 {count} 条
    </span>
  </div>
);

const blockStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: Spacing.XS,
  padding: `${Spacing.SM}px ${Spacing.MD}px`,
  borderRadius: Radius.DEFAULT,
  border: `1px solid ${Colors.BORDER.LIGHT}`,
  background: Colors.BG.PRIMARY,
};

const metaStyle: React.CSSProperties = {
  fontSize: FontSize.SMALL,
  color: Colors.TEXT.SECONDARY,
  lineHeight: LineHeight.DENSE,
};

export const MemoryRuntimePanel: React.FC = () => {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [tasks, setTasks] = useState<SessionTaskItem[]>([]);
  const [sessionId, setSessionId] = useState<string>();
  const [taskId, setTaskId] = useState<string>();
  const [view, setView] = useState<MemoryRuntimeView | null>(null);
  const [tasksLoading, setTasksLoading] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    sessionApi
      .listSessions(1, 50)
      .then((res) => {
        if (alive) setSessions(res.sessions ?? []);
      })
      .catch(() => {
        if (alive) setSessions([]);
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    setTaskId(undefined);
    setView(null);
    if (!sessionId) {
      setTasks([]);
      return;
    }
    let alive = true;
    setTasksLoading(true);
    sessionTaskApi
      .listTasks(sessionId)
      .then((res) => {
        if (alive) setTasks(res.items ?? []);
      })
      .catch(() => {
        if (alive) setTasks([]);
      })
      .finally(() => {
        if (alive) setTasksLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId) {
      setView(null);
      setError(null);
      return;
    }
    let alive = true;
    setLoading(true);
    setError(null);
    memoryApi
      .getRuntime(sessionId, taskId)
      .then((res) => {
        if (alive) setView(res);
      })
      .catch((err) => {
        if (!alive) return;
        setView(null);
        setError(err instanceof Error ? err.message : '情景与步骤预览读取失败');
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [sessionId, taskId]);

  const sessionOptions = useMemo(
    () =>
      sessions.map((item) => ({
        value: item.session_id,
        label: `${item.title || '未命名会话'} · ${item.session_id.slice(0, 8)}`,
      })),
    [sessions]
  );

  const taskOptions = useMemo(
    () =>
      tasks.map((item) => ({
        value: item.task_id,
        label: `${shorten(item.user_input, 36)} · ${item.status}`,
      })),
    [tasks]
  );

  const episodes = view?.episodes ?? [];
  const procedures = view?.procedures ?? [];

  return (
    <Card
      size="small"
      title="运行时注入信息预览（只读）"
      extra={
        <span
          style={{ fontSize: FontSize.SECONDARY, color: Colors.TEXT.SECONDARY }}
        >
          按会话/任务实时派生，不落库
        </span>
      }
    >
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: Spacing.LG,
          marginBottom: Spacing.MD,
        }}
      >
        <Select
          showSearch
          allowClear
          optionFilterProp="label"
          placeholder="选择会话（必选）"
          style={{ width: memoryLayout.searchWidth + 120 }}
          options={sessionOptions}
          value={sessionId}
          onChange={(value) => {
            setTaskId(undefined);
            setSessionId(value);
          }}
        />
        <Select
          showSearch
          allowClear
          optionFilterProp="label"
          loading={tasksLoading}
          disabled={!sessionId}
          placeholder={
            sessionId
              ? '选择任务（可选，看断点续跑/决策溯源/操作步骤）'
              : '请先选择会话'
          }
          style={{ width: memoryLayout.searchWidth + 200 }}
          options={taskOptions}
          value={taskId}
          onChange={(value) => setTaskId(value)}
        />
      </div>

      {error && (
        <Alert
          type="error"
          showIcon
          message={error}
          style={{ marginBottom: Spacing.MD }}
        />
      )}

      {!sessionId ? (
        <Empty description="选择会话后，查看该会话实时派生的情景事件与操作步骤" />
      ) : (
        <Spin spinning={loading}>
          {view?.notice && (
            <Alert
              type="warning"
              showIcon
              message={view.notice}
              style={{ marginBottom: Spacing.MD }}
            />
          )}

          <SectionTitle text="情景事件" count={episodes.length} />
          {episodes.length === 0 ? (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description="该会话暂无可派生情景（需存在暂停/失败/唤醒等历史任务）"
            />
          ) : (
            <div
              style={{
                display: 'flex',
                flexDirection: 'column',
                gap: Spacing.SM,
              }}
            >
              {episodes.map((episode, index) => (
                <div
                  key={`${episode.scenario}-${episode.task_id}-${index}`}
                  style={blockStyle}
                >
                  <Space size={Spacing.SM} wrap>
                    <Tag color={memoryEpisodeScenarioColor(episode.scenario)}>
                      {episode.scenario}
                    </Tag>
                    <span
                      style={{
                        fontSize: FontSize.SECONDARY,
                        color: Colors.TEXT.PRIMARY,
                      }}
                    >
                      {shorten(
                        episode.summary ||
                          episode.detail ||
                          episode.user_input ||
                          episode.task_id,
                        140
                      )}
                    </span>
                  </Space>
                  <div style={metaStyle}>
                    {[
                      episode.status && `状态：${episode.status}`,
                      episode.last_tool && `最后工具：${episode.last_tool}`,
                      episode.last_step !== null &&
                      episode.last_step !== undefined
                        ? `最后步骤序号：${episode.last_step}`
                        : '',
                      episode.error_message &&
                        `错误：${shorten(episode.error_message, 80)}`,
                      episode.created_at &&
                        `时间：${formatTimestampSec(episode.created_at)}`,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </div>
                </div>
              ))}
            </div>
          )}

          <SectionTitle
            text="操作步骤（同类历史任务）"
            count={procedures.length}
          />
          {procedures.length === 0 ? (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description={
                taskId
                  ? '该任务暂无同签名已完成历史任务可参照'
                  : '选择具体任务后，按任务签名匹配同类历史步骤'
              }
            />
          ) : (
            <div
              style={{
                display: 'flex',
                flexDirection: 'column',
                gap: Spacing.SM,
              }}
            >
              {procedures.map((procedure) => (
                <div key={procedure.task_id} style={blockStyle}>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      gap: Spacing.SM,
                      fontSize: FontSize.SECONDARY,
                      color: Colors.TEXT.PRIMARY,
                    }}
                  >
                    <span>{shorten(procedure.user_input, 120)}</span>
                    <span
                      style={{
                        color: Colors.TEXT.SECONDARY,
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {formatTimestampSec(procedure.created_at)}
                    </span>
                  </div>
                  {procedure.tool_steps.length === 0 ? (
                    <span style={metaStyle}>该任务无可提取工具步骤</span>
                  ) : (
                    <ol
                      style={{
                        margin: 0,
                        paddingLeft: Spacing.XL,
                        fontFamily: FontFamily.MONO,
                        fontSize: FontSize.CODE,
                        lineHeight: LineHeight.BODY,
                        color: Colors.TEXT.PRIMARY,
                      }}
                    >
                      {procedure.tool_steps.map((step, index) => (
                        <li key={index}>{step}</li>
                      ))}
                    </ol>
                  )}
                </div>
              ))}
            </div>
          )}
        </Spin>
      )}
    </Card>
  );
};
