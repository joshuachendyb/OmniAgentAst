// 编辑历史: 2026-12-07 小欧 - 新建: 一任务一图标胶囊(两态/兜底图标/键盘可达/终态淡出)。
// 编辑历史: 2026-12-07 小欧 - 加疑似失联态: stale 时灰化不呼吸, ariaLabel 报"疑似失联", 不当作活动态。
// 编辑历史: 2026-12-11 小许 - 胶囊视觉升级(2026-12-10 定案): Unicode 字符换 antd 矢量图标; 固定呼吸换心跳驱动脉冲+新鲜度渐变; 终态 holding 按成败分色高亮 15 秒后转灰化保留(取消 8s 淡出幽灵占位); stale 琥珀橙+感叹号角标; 1s 秒拍全站共享 - 小许-2026-12-11
// 编辑历史: 2026-12-11 小许 - 图标改 24 满格实心(E 组定案): 细线 antd 字形换自绘 24×24 色块(圆角 8 + 45% 白内框), 白字形画在色块上; 胶囊去内边距对齐输入框发送钮(24/padding 0); 角标改白底状态色 - 小许-2026-12-11
// 编辑历史: 2026-12-11 小许 - 字形抽到共享图标组件 BgTaskKindIcon(src/components/BgTaskKindIcon): 本文件只留胶囊外壳与状态逻辑 - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - 终态判定改用 bgTasksStore 单源 BG_TERMINAL(删本地副本); 图标组件依赖改本目录相对路径(组件已归位 layout) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 状态色改用 streams/bgTaskState 单源(与浮层/工具行同口径); 新增 paused 分支: 中性灰静态、不脉冲、aria 报已暂停, 不再按运行中 — 小欧-2026-12-12
/**
 * BgTaskIcon - 会话顶部单条后台任务图标胶囊
 *
 * 纯图标无文字; 图标由 BgTaskKindIcon 绘制(24×24 满格实心色块 + 内描边, shell/delegate 白字形);
 * 主语义两态: active(心跳驱动脉冲+新鲜度渐变) / inactive(灰化静态保留), 终态另有 holding 过渡(按成败分色高亮 15 秒);
 * hover/focus 出单条浮层(受控, 父层管理开合); click/Enter 激活(二期接抽屉, 一期不传);
 * 不做 opacity 淡出, 灰化图标由 store 终态保留窗自然清理。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useState } from 'react';
import {
  CheckCircleFilled,
  CloseCircleFilled,
  ExclamationCircleFilled,
} from '@ant-design/icons';

import { PillShell } from '@/components/Layout/PillShell';
import { BgTaskKindIcon, BG_TASK_ICON_BOX } from './BgTaskKindIcon'; // 2026-12-12 小欧 - 单一消费方组件归位 layout, 不再冒充共享组件
import { BgHoverPopover } from './BgHoverPopover';
import {
  BG_TERMINAL,
  DEFAULT_HEARTBEAT_INTERVAL_S,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore'; // 2026-12-12 小欧 - 终态集单源
import { bgTaskColor } from '@/features/chat/streams/bgTaskState'; // 2026-12-12 小欧 - 状态色单源
import { Colors, FontSize, Radius, Spacing } from '@/utils/stepStyles';
const HOLDING_MS = 15000;

const ICON_CSS = `
@keyframes bgIconPulse { 0% { transform: scale(.7); opacity: .65; } 100% { transform: scale(2.2); opacity: 0; } }
.bg-icon-pulse { position: absolute; inset: 0; border-radius: ${Radius.LG}px; border: 1.5px solid currentColor; animation: bgIconPulse .9s ease-out forwards; pointer-events: none; }
.bg-icon-color { position: relative; display: inline-flex; transition: color .8s, opacity .8s; }
.bg-icon-badge { position: absolute; right: -${Spacing.XS}px; top: -${Spacing.XS}px; display: inline-flex; align-items: center; justify-content: center; width: ${Spacing.LG}px; height: ${Spacing.LG}px; border-radius: 50%; background: ${Colors.BG.PRIMARY}; font-size: ${FontSize.CAPTION}px; line-height: 1; }
@media (prefers-reduced-motion: reduce) { .bg-icon-pulse { animation: none; } .bg-icon-color { transition: none; } }
`;
const ICON_STYLE_ID = 'bg-icon-style';
const injectIconStyle = (): void => {
  if (typeof document === 'undefined' || document.getElementById(ICON_STYLE_ID))
    return;
  const el = document.createElement('style');
  el.id = ICON_STYLE_ID;
  el.textContent = ICON_CSS;
  document.head.appendChild(el);
};

// 模块级共享 1s 秒拍: 全站一个 interval, 所有图标订阅, 避免 N 图标 N 定时器
const tickListeners = new Set<() => void>();
let tickTimer: number | null = null;
let tickValue = 0;
const ensureTicker = (): void => {
  if (tickTimer !== null) return;
  tickTimer = window.setInterval(() => {
    tickValue += 1;
    tickListeners.forEach((fn) => fn());
  }, 1000);
};
const useSecondTick = (): number => {
  const [tick, setTick] = useState(tickValue);
  useEffect(() => {
    ensureTicker();
    const fn = (): void => setTick(tickValue);
    tickListeners.add(fn);
    return () => {
      tickListeners.delete(fn);
      if (tickListeners.size === 0 && tickTimer !== null) {
        window.clearInterval(tickTimer);
        tickTimer = null;
      }
    };
  }, []);
  return tick;
};

interface BgTaskIconProps {
  task: BgTaskView;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onLocate?: (taskKey: string) => void;
  onActivate?: (taskKey: string) => void;
  ownerTitle?: string;
}

export const BgTaskIcon: React.FC<BgTaskIconProps> = ({
  task,
  open,
  onOpenChange,
  onLocate,
  onActivate,
  ownerTitle,
}) => {
  const isTerminal = BG_TERMINAL.has(task.state);
  const isPaused = task.state === 'paused'; // 2026-12-12 小欧 - 已暂停单列: 非终态但不按运行中(灰静态/不脉冲/aria 已暂停)
  // 疑似失联: 通道健康下心跳缺失 K 拍(store 判定); 停脉冲, 琥珀橙告警
  const stale = !isTerminal && task.stale === true;
  const tick = useSecondTick(); // 订阅共享秒拍, 触发下方 ratio 每秒重算
  void tick;

  useEffect(() => {
    injectIconStyle();
  }, []);

  // 三阶段: active → holding(终态高亮 15s) → inactive(灰化保留)
  const [phase, setPhase] = useState<'active' | 'holding' | 'inactive'>(
    'active'
  );
  useEffect(() => {
    if (!isTerminal) {
      setPhase('active');
      return;
    }
    setPhase('holding');
    const t = setTimeout(() => setPhase('inactive'), HOLDING_MS);
    return () => clearTimeout(t);
  }, [isTerminal, task.taskKey]);

  // 心跳脉冲: lastBeatAt 每次变化自增 pulseKey, 绑定到脉冲元素 key 才重播 CSS 动画(paused 不脉冲, 效果里同步停增) — 小欧 2026-12-12
  const [pulseKey, setPulseKey] = useState(0);
  useEffect(() => {
    if (!isTerminal && !isPaused && !task.stale && task.lastBeatAt)
      setPulseKey((k) => k + 1);
  }, [task.lastBeatAt, isTerminal, isPaused, task.stale]);

  // 新鲜度档位: 每秒随 tick 重算, 离散档 + CSS transition 平滑, 不产生非令牌色;
  // 不做 opacity 降透明(会跌破非文字 3:1), critical 仅换色
  const intervalS = task.heartbeatIntervalS ?? DEFAULT_HEARTBEAT_INTERVAL_S;
  const ratio = Math.min(
    1,
    (Date.now() - (task.lastBeatAt ?? Date.now())) / (3 * intervalS * 1000)
  );
  const tier = ratio < 0.5 ? 'fresh' : ratio < 0.85 ? 'aging' : 'critical';
  const activeColor = tier === 'critical' ? Colors.ACCENT_ORANGE : Colors.INFO;

  // 三阶段着色(2026-12-12 小欧 改走 bgTaskState 单源): paused 中性灰优先 / inactive 灰 / holding 按状态色 / stale alert 色 / active 新鲜度渐变(本组件差异项保留)
  const phaseColor = isPaused
    ? bgTaskColor(task.state)
    : phase === 'inactive'
      ? Colors.TEXT.WEAK
      : phase === 'holding'
        ? bgTaskColor(task.state)
        : task.stale
          ? bgTaskColor(task.state, true)
          : activeColor;
  const holdingBadge =
    phase !== 'holding' ? null : task.state === 'failed' ? (
      <CloseCircleFilled
        className="bg-icon-badge"
        style={{ color: bgTaskColor(task.state) }}
        aria-hidden
      />
    ) : task.state === 'cancelled' ? null : (
      <CheckCircleFilled
        className="bg-icon-badge"
        style={{ color: bgTaskColor(task.state) }}
        aria-hidden
      />
    );
  const kindLabel = task.kind === 'delegate' ? '代理任务' : '命令任务';

  return (
    <PillShell
      role="button"
      ariaLabel={
        isTerminal
          ? `${kindLabel}已结束`
          : isPaused
            ? `${kindLabel}已暂停：${task.label}` // 2026-12-12 小欧 - paused 报已暂停, 不再误报运行中
            : stale
              ? `${kindLabel}疑似失联：${task.label}`
              : `${kindLabel}运行中：${task.label}`
      }
      tooltip={<span />}
      ariaHaspopup
      dense
      popover={{
        open,
        onOpenChange,
        content: (
          <BgHoverPopover
            task={task}
            onLocate={onLocate}
            open={open}
            ownerTitle={ownerTitle}
          />
        ),
      }}
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Escape' && open) {
          e.preventDefault();
          onOpenChange(false);
          e.currentTarget.focus();
          return;
        }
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
        className="bg-icon-color"
        style={{
          width: BG_TASK_ICON_BOX,
          height: BG_TASK_ICON_BOX,
          color: phaseColor,
        }}
      >
        <BgTaskKindIcon kind={task.kind} color={phaseColor} />
        {!isTerminal && !stale && !isPaused && (
          <span key={pulseKey} className="bg-icon-pulse" aria-hidden />
        )}
        {stale && (
          <ExclamationCircleFilled
            className="bg-icon-badge"
            style={{ color: bgTaskColor(task.state, true) }}
            aria-hidden
          />
        )}
        {holdingBadge}
      </span>
    </PillShell>
  );
};
