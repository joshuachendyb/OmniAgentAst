// 编辑历史: 2026-12-07 小欧 - 新建: 一任务一图标胶囊(两态/兜底图标/键盘可达/终态淡出)。
// 编辑历史: 2026-12-07 小欧 - 加疑似失联态: stale 时灰化不呼吸, ariaLabel 报"疑似失联", 不当作活动态。
/**
 * BgTaskIcon - 会话顶部单条后台任务图标胶囊
 *
 * 纯图标无文字; 按 kind 选图标: shell ⚙ / delegate ⑂ / 未知兜底 ◈ 不崩溃;
 * 两态: 活动态主色呼吸 / 非活动态灰化静态(完成/失败/取消统一灰化, 不按成败分色);
 * hover/focus 出单条浮层(受控, 父层管理开合); click/Enter 激活(二期接抽屉, 一期不传);
 * 终态保留一段可见时间后淡出。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useRef, useState } from 'react';

import { PillShell } from '@/components/Layout/PillShell';
import { BgHoverPopover } from './BgHoverPopover';
import type { BgTaskView } from '@/features/chat/streams/bgTasksStore';
import { Colors, FontSize } from '@/utils/stepStyles';

const ACTIVE_COLOR = Colors.INFO;
const INACTIVE_COLOR = Colors.TEXT.WEAK;
const TERMINAL_FADE_MS = 8000;

const TERMINAL = new Set(['completed', 'failed', 'cancelled']);

const BREATH_STYLE = `
@keyframes bgIconBreath { 0%, 100% { opacity: 1; } 50% { opacity: 0.45; } }
.bg-icon-active { animation: bgIconBreath 2.4s ease-in-out infinite; }
@media (prefers-reduced-motion: reduce) { .bg-icon-active { animation: none; } }
`;

const ICON_BY_KIND: Record<string, string> = {
  shell: '⚙',
  delegate: '⑂',
};
const FALLBACK_ICON = '◈';

interface BgTaskIconProps {
  task: BgTaskView;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onLocate?: (taskKey: string) => void;
  onActivate?: (taskKey: string) => void;
}

export const BgTaskIcon: React.FC<BgTaskIconProps> = ({
  task,
  open,
  onOpenChange,
  onLocate,
  onActivate,
}) => {
  const isTerminal = TERMINAL.has(task.state);
  // 疑似失联: 通道健康下心跳缺失 K 拍(store 判定); 灰化不呼吸, 不当作活动态
  const stale = !isTerminal && task.stale === true;
  const [faded, setFaded] = useState(false);
  const fadeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!isTerminal) {
      setFaded(false);
      return;
    }
    fadeTimer.current = setTimeout(() => setFaded(true), TERMINAL_FADE_MS);
    return () => {
      if (fadeTimer.current) clearTimeout(fadeTimer.current);
    };
  }, [isTerminal, task.taskKey]);

  const icon = ICON_BY_KIND[task.kind] ?? FALLBACK_ICON;
  const kindLabel = task.kind === 'delegate' ? '代理任务' : '命令任务';

  return (
    <>
      <style>{BREATH_STYLE}</style>
      <PillShell
        role="button"
        ariaLabel={
          isTerminal
            ? `${kindLabel}已结束`
            : stale
              ? `${kindLabel}疑似失联：${task.label}`
              : `${kindLabel}运行中：${task.label}`
        }
        tooltip={<span />}
        ariaHaspopup
        popover={{
          open,
          onOpenChange,
          content: (
            <BgHoverPopover task={task} onLocate={onLocate} open={open} />
          ),
        }}
        tabIndex={0}
        onKeyDown={(e) => {
          if (onActivate && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault();
            onActivate(task.taskKey);
          }
        }}
        onClick={onActivate ? () => onActivate(task.taskKey) : undefined}
        className="bg-task-icon"
      >
        <span
          data-testid="bg-task-icon"
          data-task-key={task.taskKey}
          aria-hidden
          style={{
            fontSize: FontSize.PRIMARY,
            color: isTerminal || stale ? INACTIVE_COLOR : ACTIVE_COLOR,
            transition: 'opacity 0.6s',
            opacity: faded ? 0 : 1,
            pointerEvents: faded ? 'none' : undefined,
          }}
          className={isTerminal || stale ? undefined : 'bg-icon-active'}
        >
          {icon}
        </span>
      </PillShell>
    </>
  );
};
