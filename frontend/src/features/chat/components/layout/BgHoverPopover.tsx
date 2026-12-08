// 编辑历史: 2026-12-07 小欧 - 新建: 单条浮层(base 全显 + delegate 二级分区 + 耗时本地重算 + 定位)。
// 编辑历史: 2026-12-07 小欧 - 状态文案加疑似失联: 通道健康下心跳缺失 K 拍时报"疑似失联", 不误报运行中。
/**
 * BgHoverPopover - 单条后台任务浮层(不是同类清单)
 *
 * 只显示这一条活: 一级 base 分区 + delegate 二级分区; shell 无二级(此区不渲染);
 * 耗时由开始/结束时间本地计算, 浮层打开期间每秒重算(不进 store、不发请求);
 * 术语统一用「代理任务」。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useMemo, useState } from 'react';

import {
  PillTip,
  type PillTipRow,
  type PillTipSection,
} from '@/components/Layout/PillTip';
import { BgOutputPanel } from './BgOutputPanel';
import type { BgTaskView } from '@/features/chat/streams/bgTasksStore';

const TERMINAL = new Set(['completed', 'failed', 'cancelled']);

const STATE_TEXT: Record<string, string> = {
  running: '后台运行中',
  completed: '已完成',
  failed: '失败',
  cancelled: '已取消',
};
const REASON_TEXT: Record<string, string> = {
  timeout: '超时',
  oversize: '输出超限',
  error: '失败',
  killed: '已取消',
};

/** 耗时格式化(不校验毫秒, 差不多有即可) */
function formatElapsed(
  startIso: string,
  endIso: string | null,
  nowMs: number
): string {
  const start = Date.parse(startIso);
  if (!Number.isFinite(start)) return '';
  const end = endIso ? Date.parse(endIso) : nowMs;
  if (!Number.isFinite(end) || end < start) return '';
  const s = Math.floor((end - start) / 1000);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (h > 0) return `${h}h${m}m${sec}s`;
  if (m > 0) return `${m}m${sec}s`;
  return `${sec}s`;
}

interface BgHoverPopoverProps {
  task: BgTaskView;
  /** 浮层开合(与图标同源; 控制输出面板是否拉取) */
  open: boolean;
  onLocate?: (taskKey: string) => void;
}

export const BgHoverPopover: React.FC<BgHoverPopoverProps> = ({
  task,
  open,
  onLocate,
}) => {
  const isTerminal = TERMINAL.has(task.state);
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (isTerminal || !task.startedAt) return;
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [isTerminal, task.startedAt]);

  // 心跳缺失(通道健康下 K 拍)优先报疑似失联, 不把静止标记当运行中
  const stateText =
    !isTerminal && task.stale
      ? '疑似失联（心跳超时）'
      : (STATE_TEXT[task.state] ?? (task.state === 'paused' ? '已暂停' : '未知'));
  const reasonText = task.reason
    ? (REASON_TEXT[task.reason] ?? task.reason)
    : '';

  const baseRows = useMemo<PillTipRow[]>(() => {
    const rows: PillTipRow[] = [
      {
        label: task.kind === 'delegate' ? '任务' : '命令',
        value: task.label || '（无摘要）',
        mono: true,
      },
      {
        label: '状态',
        value: reasonText ? `${stateText} · ${reasonText}` : stateText,
      },
      { label: '发起任务', value: task.ownerTaskId || '—', mono: true },
    ];
    const elapsed = formatElapsed(task.startedAt, task.finishedAt, nowMs);
    const resultText = task.result.summary || task.result.ref;
    if (elapsed) rows.push({ label: '耗时', value: elapsed });
    rows.push({
      label: '结果',
      value:
        resultText || (isTerminal ? '（无结果摘要）' : '（运行中为空）'),
      mono: !task.result.summary && !!task.result.ref,
    });
    return rows;
  }, [task, stateText, reasonText, isTerminal, nowMs]);

  const sections = useMemo<PillTipSection[] | undefined>(() => {
    if (task.kind !== 'delegate') return undefined;
    const rows: PillTipRow[] = [];
    if (typeof task.llmCallCount === 'number')
      rows.push({ label: '轮数', value: `${task.llmCallCount} 轮` });
    if (task.toolChain?.length)
      rows.push({
        label: '调用链',
        value: task.toolChain.join(' → '),
        mono: true,
      });
    if (task.artifacts?.length)
      rows.push({
        label: '产出物',
        value: task.artifacts.join('、'),
        mono: true,
      });
    return rows.length ? [{ title: '代理明细', rows }] : undefined;
  }, [task.kind, task.llmCallCount, task.toolChain, task.artifacts]);

  return (
    <div style={{ maxWidth: 'min(320px, calc(100vw - 32px))' }}>
      <PillTip
        tone={isTerminal ? 'neutral' : 'ok'}
        title={task.kind === 'delegate' ? '代理任务' : '命令任务'}
        rows={baseRows}
        sections={sections}
        action={
          onLocate
            ? { label: '定位', onAction: () => onLocate(task.taskKey) }
            : undefined
        }
      />
      <BgOutputPanel taskKey={task.taskKey} open={open} />
    </div>
  );
};
