// 编辑历史: 2026-12-07 小欧 - 新建: 单条浮层(base 全显 + delegate 二级分区 + 耗时本地重算 + 定位)。
// 编辑历史: 2026-12-07 小欧 - 状态文案加疑似失联: 通道健康下心跳缺失 K 拍时报"疑似失联", 不误报运行中。
// 编辑历史: 2026-12-11 小许 - UI 审查整改: tone 按状态精确映射(运行中蓝/失联 alert/完成 ok/失败 error/取消 neutral); 浮层整体限高单滚动; 调用链超 8 项折叠; shell 结果传 outputFile; 发起任务显示任务名; 浮层加 role=dialog - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - 终态判定改用 bgTasksStore 单源 BG_TERMINAL(删本地副本); paused 文案入 STATE_TEXT 统一映射(删行尾特判) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 状态文案与 tone 改用 streams/bgTaskState 单源(BG_STATE_LABEL/bgTaskTone, 与胶囊/工具行同口径): paused 取 neutral 灰不再走运行中蓝 — 小欧-2026-12-12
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
import {
  BG_TERMINAL,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore'; // 2026-12-12 小欧 - 终态集单源
import {
  BG_STATE_LABEL,
  bgTaskTone,
} from '@/features/chat/streams/bgTaskState'; // 2026-12-12 小欧 - 状态文案/tone 单源

const STATE_TEXT = BG_STATE_LABEL; // 2026-12-12 小欧 - 文案改引单源(含 paused=已暂停), 不再本地手写映射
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
  /** 发起任务名(由页面任务列表解析, 缺省只显 ID) */
  ownerTitle?: string;
}

export const BgHoverPopover: React.FC<BgHoverPopoverProps> = ({
  task,
  open,
  onLocate,
  ownerTitle,
}) => {
  const isTerminal = BG_TERMINAL.has(task.state);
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
      : (STATE_TEXT[task.state] ?? '未知'); // 2026-12-12 小欧 - paused 已入映射表, 兜底只剩未知态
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
      {
        label: '发起任务',
        value: task.ownerTaskId
          ? `${ownerTitle ?? '（未知任务）'} · ${task.ownerTaskId}`
          : '—',
      },
    ];
    const elapsed = formatElapsed(task.startedAt, task.finishedAt, nowMs);
    const resultText = task.result.summary || task.result.ref;
    if (elapsed) rows.push({ label: '耗时', value: elapsed });
    rows.push({
      label: '结果',
      value: resultText || (isTerminal ? '（无结果摘要）' : '（运行中为空）'),
      mono: !task.result.summary && !!task.result.ref,
    });
    return rows;
  }, [task, stateText, reasonText, isTerminal, nowMs, ownerTitle]);

  const sections = useMemo<PillTipSection[] | undefined>(() => {
    if (task.kind !== 'delegate') return undefined;
    const rows: PillTipRow[] = [];
    if (typeof task.llmCallCount === 'number')
      rows.push({ label: '轮数', value: `${task.llmCallCount} 轮` });
    if (task.toolChain?.length) {
      const CHAIN_MAX = 8;
      const chain = task.toolChain;
      const shown = chain.slice(0, CHAIN_MAX).join(' → ');
      const rest = chain.length - CHAIN_MAX;
      rows.push({
        label: '调用链',
        value: rest > 0 ? `${shown} → …还有 ${rest} 项` : shown,
        mono: true,
      });
    }
    if (task.artifacts?.length)
      rows.push({
        label: '产出物',
        value: task.artifacts.join('、'),
        mono: true,
      });
    return rows.length ? [{ title: '代理明细', rows }] : undefined;
  }, [task.kind, task.llmCallCount, task.toolChain, task.artifacts]);

  return (
    <div
      role="dialog"
      aria-label={`后台任务详情：${task.label}`}
      style={{
        maxWidth: 'min(320px, calc(100vw - 32px))',
        maxHeight: 'min(70vh, 520px)',
        overflowY: 'auto',
      }}
    >
      <PillTip
        tone={bgTaskTone(task.state, !isTerminal && task.stale)} // 2026-12-12 小欧 - tone 走 bgTaskState 单源(paused=neutral)
        title={task.kind === 'delegate' ? '代理任务' : '命令任务'}
        rows={baseRows}
        sections={sections}
        action={
          onLocate
            ? { label: '定位', onAction: () => onLocate(task.taskKey) }
            : undefined
        }
      />
      <BgOutputPanel
        taskKey={task.taskKey}
        open={open}
        outputFile={task.kind === 'shell' ? task.result.ref : undefined}
      />
    </div>
  );
};
