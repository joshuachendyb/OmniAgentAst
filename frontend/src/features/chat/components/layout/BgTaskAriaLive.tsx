// 编辑历史: 2026-12-07 小欧 - 新建: 独立常驻 aria-live 播报(启动/终态, 不逐秒)。
// 编辑历史: 2026-12-12 小欧 - 终态判定改用 bgTasksStore 单源 BG_TERMINAL(删本地副本) — 小欧-2026-12-12
// 编辑历史: 2026-12-16 小欧 - label 条目表经 entriesText 拼一行播报
/**
 * BgTaskAriaLive - 后台任务读屏播报节点(常驻、视觉隐藏)
 *
 * 只播报启动与进入终态两类跃迁: 比对上一轮 taskKey→state 映射;
 * 新增活项播报启动、由非终态转终态播报完成/失败/取消; 不逐秒、不随心跳刷新。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useRef, useState } from 'react';

import {
  BG_TERMINAL,
  useBgTasks,
  useTerminalTasks,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore'; // 2026-12-12 小欧 - 终态集单源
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
  const prev = useRef<Map<string, string>>(new Map());
  const [message, setMessage] = useState('');

  useEffect(() => {
    const next = new Map<string, string>();
    const announces: string[] = [];
    for (const t of [...active, ...terminal]) {
      next.set(t.taskKey, t.state);
      const before = prev.current.get(t.taskKey);
      if (before === undefined && !BG_TERMINAL.has(t.state)) {
        announces.push(`${startText(t)}：${entriesText(t.label)}`);
      } else if (
        before !== undefined &&
        !BG_TERMINAL.has(before) &&
        BG_TERMINAL.has(t.state)
      ) {
        announces.push(`${endText(t)}：${entriesText(t.label)}`);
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
