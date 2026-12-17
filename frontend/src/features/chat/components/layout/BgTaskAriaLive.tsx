// 编辑历史: 2026-12-07 小欧 - 新建: 独立常驻 aria-live 播报(启动/终态, 不逐秒)。
// 编辑历史: 2026-12-12 小欧 - 终态判定改用 bgTasksStore 单源 BG_TERMINAL(删本地副本) — 小欧-2026-12-12
// 编辑历史: 2026-12-16 小欧 - label 条目表经 entriesText 拼一行播报
// 编辑历史: 2026-12-17 小欧 - H4/M4 整改: 补失联置位/心跳恢复两向播报(读屏用户此前对失联全程无感); 启动播报加新鲜度门(刷新/重连回放旧台账不重播"已开始") — 小欧-2026-12-17
/**
 * BgTaskAriaLive - 后台任务读屏播报节点(常驻、视觉隐藏)
 *
 * 播报四类跃迁: 启动(新鲜度门内)、进入终态、失联置位、心跳恢复;
 * 比对上一轮 taskKey→state|stale 复合签名映射; 不逐秒、不随心跳刷新。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useRef, useState } from 'react';

import {
  BG_TERMINAL,
  isEffectiveStale,
  useBgTasks,
  useTerminalTasks,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore'; // 2026-12-12 小欧 - 终态集单源; 2026-12-17 - 有效失联口径单源
import { entriesText } from '@/features/chat/streams/bgTaskState'; // 2026-12-16 小欧 - label 条目表→单行文本

const VISUALLY_HIDDEN: React.CSSProperties = {
  position: 'absolute',
  width: 1,
  height: 1,
  padding: 0,
  margin: -1,
  overflow: 'hidden',
  clip: 'rect(0, 0, 0, 0)',
  whiteSpace: 'nowrap',
  border: 0,
};

/** 启动播报新鲜度门(ms): startedAt 距今超此值视为回放旧台账(刷新/重连), 不重播 — 小欧 2026-12-17 */
const START_FRESH_MS = 10_000;

function startText(t: BgTaskView): string {
  return t.kind === 'delegate' ? '后台委托已开始' : '后台命令已开始';
}

function endText(t: BgTaskView): string {
  if (t.state === 'completed') return '后台任务已完成';
  if (t.state === 'failed') return '后台任务失败';
  if (t.state === 'cancelled') return '后台任务已取消';
  return '后台任务已结束';
}

export const BgTaskAriaLive: React.FC = () => {
  const active = useBgTasks();
  const terminal = useTerminalTasks();
  // 复合签名 state|stale: 失联置位/恢复也是跃迁, 与状态切换同权重 — 小欧 2026-12-17
  const prev = useRef<Map<string, string>>(new Map());
  const [message, setMessage] = useState('');

  useEffect(() => {
    const next = new Map<string, string>();
    const announces: string[] = [];
    for (const t of [...active, ...terminal]) {
      const sig = `${t.state}|${t.stale ? '1' : '0'}`;
      next.set(t.taskKey, sig);
      const before = prev.current.get(t.taskKey);
      if (before === undefined) {
        // 新项播启动, 但仅当足够新鲜: 刷新页面/重连回放旧台账不重播"已开始" — 小欧 2026-12-17
        const startedMs = t.startedAt ? Date.parse(t.startedAt) : NaN;
        if (
          !BG_TERMINAL.has(t.state) &&
          Number.isFinite(startedMs) &&
          Date.now() - startedMs < START_FRESH_MS
        )
          announces.push(`${startText(t)}：${entriesText(t.label)}`);
        continue;
      }
      const [beforeState, beforeStale] = before.split('|');
      if (
        beforeState !== undefined &&
        !BG_TERMINAL.has(beforeState) &&
        BG_TERMINAL.has(t.state)
      ) {
        announces.push(`${endText(t)}：${entriesText(t.label)}`);
        continue;
      }
      // 失联两向播报(仅非终态; 暂停不算失联由 isEffectiveStale 单源口径保证) — 小欧 2026-12-17
      if (!BG_TERMINAL.has(t.state)) {
        const wasStale = beforeStale === '1';
        const nowStale = isEffectiveStale(t.state, t.stale);
        if (!wasStale && nowStale)
          announces.push(`后台任务疑似失联：${entriesText(t.label)}`);
        else if (wasStale && !nowStale)
          announces.push(`后台任务心跳恢复：${entriesText(t.label)}`);
      }
    }
    prev.current = next;
    if (announces.length > 0) setMessage(announces.join('；'));
  }, [active, terminal]);

  return (
    <span style={VISUALLY_HIDDEN} role="status" aria-live="polite">
      {message}
    </span>
  );
};
