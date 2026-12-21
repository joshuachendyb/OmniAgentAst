// 编辑历史: 2026-12-07 小欧 - 新建: 一任务一图标胶囊(两态/兜底图标/键盘可达/终态淡出)。
// 编辑历史: 2026-12-07 小欧 - 加疑似失联态: stale 时灰化不呼吸, ariaLabel 报"疑似失联", 不当作活动态。
// 编辑历史: 2026-12-11 小许 - 胶囊视觉升级(2026-12-10 定案): Unicode 字符换 antd 矢量图标; 固定呼吸换心跳驱动脉冲+新鲜度渐变; 终态 holding 按成败分色高亮 15 秒后转灰化保留(取消 8s 淡出幽灵占位); stale 琥珀橙+感叹号角标; 1s 秒拍全站共享 - 小许-2026-12-11
// 编辑历史: 2026-12-11 小许 - 图标改 24 满格实心(E 组定案): 细线 antd 字形换自绘 24×24 色块(圆角 8 + 45% 白内框), 白字形画在色块上; 胶囊去内边距对齐输入框发送钮(24/padding 0); 角标改白底状态色 - 小许-2026-12-11
// 编辑历史: 2026-12-11 小许 - 字形抽到共享图标组件 BgTaskKindIcon(src/components/BgTaskKindIcon): 本文件只留胶囊外壳与状态逻辑 - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - 终态判定改用 bgTasksStore 单源 BG_TERMINAL(删本地副本); 图标组件依赖改本目录相对路径(组件已归位 layout) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 状态色改用 streams/bgTaskState 单源(与浮层/工具行同口径); 新增 paused 分支: 中性灰静态、不脉冲、aria 报已暂停, 不再按运行中 — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改: 触屏 pointerup 切换浮层/定位先关浮层/终态 aria 报成败与任务名/取消减号角标区别于 paused/色块走 PILL 深档与 ACCENT_ORANGE 达对比/脉冲 scale1.6/终态退订秒拍 — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改取二: 失联口径收口 isEffectiveStale(暂停/终态不算失联); 阶段着色抽 resolvePhaseColor 纯函数; 终态文案改引 BG_STATE_LABEL 单源(与浮层/工具行一致, 删本地副本); 删 void tick 哑表达式与 tooltip 哑值; 删 pointerup 切换(交互归 PillTrigger 统一模型) — 小欧-2026-12-12
// 编辑历史: 2026-12-16 小欧 - 无障碍文案的 label 经 entriesText 拼接
// 编辑历史: 2026-12-17 小欧 - 秒拍改档位驱动(useFreshnessTier): 档变才 setState, N 图标不再每秒全量重渲, 暂停/失联/终态直接退订; 失联计时锚点回落 startedAt(与 sweepStale 同口径, 无首拍心跳不再恒显最新鲜); critical 预警改 WARNING 蓝紫、stale 经 tone 单源 ORANGE_RED(与浮层 alert 同色), 两档不再撞色; ICON_CSS 增 bg-icon-exit 淡出动画类(供工具栏终态移除退场) — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 会审整改L4: 新鲜度档位收敛为两档(删 aging 档)——原三档中 aging(0.5~0.85)与 fresh 同色 INFO 视觉无差异属设计冗余, 删档后三级视觉序列不变: 蓝(健康)→蓝紫 WARNING(迟滞预警)→橘红(stale 失联确诊) — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小强 - 图标群右锚定故浮层改 bottomRight 向左展开(防最右图标出界); 状态角标 12→14px 提可辨性; 补 :focus-visible 2px 环与全站同规格 — 小强-2026-12-17
// 编辑历史: 2026-12-17 小强 - 会审整改L5/观察①: 状态角标盒改引 BG_TASK_BADGE_BOX 单源; 浮层方位按图标右缘到视口左缘余量动态选(足则 bottomRight 向左, 否则 bottomLeft, antd autoAdjust 兜底) — 小强-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 新鲜度档位/锚点改引 bgTaskState 单源(与序号角标同档); aria-label 摘要上限 80 字截断(防长命令读屏冗长, 全文由浮层承载) — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 修正档位重算调用名 tierOf→freshTierOf(单源函数名), 恢复类型检查 — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 三堂会审整改 P1/P3/P4: 删本地 FreshTier 类型改引 BgFreshTier 单源; 秒拍机制改订阅 bgTaskState.subscribeFreshTick 共享单源(与工具栏序号角标同拍同相); aria 摘要 80 字改引 ARIA_SUMMARY_MAX 单源 — 小欧-2026-12-17
// 编辑历史: 2026-12-18 小欧 - 浮层组件改名引用同步 BgHoverPopover → BgBasePopover(按级命名与二级/三级对应) — 小欧-2026-12-18
// 编辑历史: 2026-12-21 小欧 - 按kind分宽: delegate浮层根宽放宽一档(PILL_CARD_DELEGATE_ROOT_MAX_W), 方位余量阈值与popover根宽同步按kind取 — 小欧-2026-12-21
// 编辑历史: 2026-12-21 小欧 - 三级弹窗分流(北京老陈定案点击开右侧500宽弹窗): 鼠标click归onActivate开弹窗(关antd浮层click触发), 键盘Enter/Space恒切浮层(详细信息经浮层底栏按钮), onOpenTertiary透传浮层 — 小欧-2026-12-21
/**
 * BgTaskIcon - 会话顶部单条后台任务图标胶囊
 *
 * 纯图标无文字; 图标由 BgTaskKindIcon 绘制(24×24 满格实心色块 + 内描边, shell/delegate 白字形);
 * 主语义两态: active(心跳驱动脉冲+新鲜度渐变) / inactive(灰化静态保留), 终态另有 holding 过渡(按成败分色高亮 15 秒);
 * hover/focus 出单条浮层(受控, 父层管理开合); click/Enter 激活(二期接抽屉, 一期不传);
 * 图标本体不做 opacity 淡出, 终态移除的 350ms 淡出退场由工具栏用 bg-icon-exit 类承接。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useLayoutEffect, useState } from 'react';
import {
  CheckCircleFilled,
  CloseCircleFilled,
  ExclamationCircleFilled,
  MinusCircleFilled,
} from '@ant-design/icons';

import { PillTrigger } from '@/components/Layout/PillTrigger';
import {
  PILL_CARD_DELEGATE_ROOT_MAX_W,
  PILL_CARD_ROOT_MAX_W,
} from '@/components/Layout/PillCard'; // 浮层根宽单源(按kind分宽), 方位按实际余量选 — 小欧-2026-12-21
import {
  BgTaskKindIcon,
  BG_TASK_BADGE_BOX,
  BG_TASK_ICON_BOX,
} from './BgTaskKindIcon'; // 2026-12-12 小欧 - 单一消费方组件归位 layout, 不再冒充共享组件
import { BgBasePopover } from './BgBasePopover';
import {
  BG_TERMINAL,
  DEFAULT_HEARTBEAT_INTERVAL_S,
  isEffectiveStale,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore'; // 2026-12-12 小欧 - 终态集单源 + 有效失联口径
import {
  ARIA_SUMMARY_MAX,
  BG_STATE_LABEL,
  bgTaskColor,
  bgTaskFreshAnchorMs,
  type BgFreshTier,
  entriesText,
  freshTierOf,
  subscribeFreshTick,
} from '@/features/chat/streams/bgTaskState'; // 2026-12-12 小欧 - 状态色/文案单源; 2026-12-17 - 档位/锚点/秒拍/aria 上限同引单源
import { Colors, FontSize, Radius, Spacing } from '@/utils/stepStyles';
const HOLDING_MS = 15000;

const ICON_CSS = `
@keyframes bgIconPulse { 0% { transform: scale(.7); opacity: .65; } 100% { transform: scale(1.6); opacity: 0; } }
.bg-icon-pulse { position: absolute; inset: 0; border-radius: ${Radius.LG}px; border: 1.5px solid currentColor; animation: bgIconPulse .9s ease-out forwards; pointer-events: none; }
.bg-icon-color { position: relative; display: inline-flex; transition: color .8s, opacity .8s; }
.bg-icon-badge { position: absolute; right: -${Spacing.XS}px; top: -${Spacing.XS}px; display: inline-flex; align-items: center; justify-content: center; width: ${BG_TASK_BADGE_BOX}px; height: ${BG_TASK_BADGE_BOX}px; border-radius: 50%; background: ${Colors.BG.PRIMARY}; font-size: ${FontSize.CAPTION}px; line-height: 1; }
@media (prefers-reduced-motion: reduce) { .bg-icon-pulse { animation: none; } .bg-icon-color { transition: none; } .bg-icon-exit { animation: none; } }
@keyframes bgIconExit { from { opacity: 1; } to { opacity: 0; } }
.bg-icon-exit { animation: bgIconExit .35s ease-out forwards; pointer-events: none; } /* 终态保留窗清理时工具栏淡出退场用 — 小欧-2026-12-17 */
.bg-task-icon:focus-visible { outline: 2px solid ${Colors.INFO}; outline-offset: 2px; border-radius: ${Radius.SM}px; } /* 键盘焦点环与全站入口同规格 — 小强-2026-12-17 */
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

/** 档位驱动秒拍: 订阅 bgTaskState 共享秒拍但仅档位变化才 setState(同值跳过), N 图标常驻不再每秒全量重渲;
 *  锚点/间隔变化(心跳到达)立即重算不等下一拍; enabled=false(暂停/失联/终态色固定)直接不订阅 — 小欧-2026-12-17 */
const useFreshnessTier = (
  enabled: boolean,
  anchorMs: number | null,
  intervalS: number
): BgFreshTier => {
  const [tier, setTier] = useState<BgFreshTier>(() =>
    freshTierOf(anchorMs, intervalS)
  );
  useEffect(() => {
    const sync = (): void => {
      setTier((prev) => {
        const next = freshTierOf(anchorMs, intervalS);
        return prev === next ? prev : next;
      });
    };
    sync();
    if (!enabled) return;
    return subscribeFreshTick(sync);
  }, [enabled, anchorMs, intervalS]);
  return tier;
};

type IconPhase = 'active' | 'holding' | 'inactive';

/** 阶段着色唯一决策(优先级: 暂停 > 灰化 > 终态高亮 > 失联 > 运行新鲜度), 抽函数降嵌套便于复核 — 小欧 2026-12-12 */
function resolvePhaseColor(
  state: string,
  phase: IconPhase,
  flags: { paused: boolean; stale: boolean; activeColor: string }
): string {
  if (flags.paused) return Colors.PILL_CANCELLED; // 白字 7:1
  if (phase === 'inactive') return Colors.TEXT.WEAK;
  if (phase === 'holding') {
    if (state === 'failed') return Colors.PILL_ERROR;
    if (state === 'cancelled') return Colors.PILL_CANCELLED;
    return bgTaskColor(state);
  }
  // 失联色经 tone 单源(bgTaskColor(state,true)=ORANGE_RED), 与浮层 alert 点/角标同色, 不再本地硬编码第二真源 — 小欧-2026-12-17
  return flags.stale ? bgTaskColor(state, true) : flags.activeColor;
}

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
  // 疑似失联: 通道健康下心跳缺失 K 拍(store 判定); 停脉冲, 橘红告警。口径唯一 isEffectiveStale(暂停/终态不算) — 小欧 2026-12-12
  const stale = isEffectiveStale(task.state, task.stale);

  // 浮层方位: 向左展开需图标右缘到视口左缘容得下浮层上限宽(按kind分宽取根宽); 不足则向右展开, 极窄屏由 antd autoAdjust 兜底 — 小强-2026-12-17
  const rootMaxW =
    task.kind === 'delegate'
      ? PILL_CARD_DELEGATE_ROOT_MAX_W
      : PILL_CARD_ROOT_MAX_W;
  const [placement, setPlacement] = useState<'bottomLeft' | 'bottomRight'>(
    'bottomRight'
  );
  useLayoutEffect(() => {
    if (!open) return;
    const icon = document.querySelector(
      `[data-testid="bg-task-icon"][data-task-key="${CSS.escape(task.taskKey)}"]`
    );
    if (!icon) return;
    const fitsLeft = icon.getBoundingClientRect().right >= rootMaxW;
    setPlacement(fitsLeft ? 'bottomRight' : 'bottomLeft');
  }, [open, task.taskKey, rootMaxW]);

  useEffect(() => {
    injectIconStyle();
  }, []);

  // 三阶段: active → holding(终态高亮 15s) → inactive(灰化保留)
  const [phase, setPhase] = useState<IconPhase>('active');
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

  // 新鲜度档位: 档变才重渲(不再每秒全量重算), 离散档 + CSS transition 平滑, 不产生非令牌色;
  // 不做 opacity 降透明(会跌破非文字 3:1), critical 仅换色。
  // 失联计时锚点 = lastBeatAt ?? startedAt(与 sweepStale 同口径): 无首拍心跳的任务不再恒显最新鲜 — 小欧-2026-12-17
  const intervalS = task.heartbeatIntervalS ?? DEFAULT_HEARTBEAT_INTERVAL_S;
  const anchorMs = bgTaskFreshAnchorMs(task);
  // 暂停/失联/终态色固定不订阅秒拍; critical=WARNING 蓝紫预警(心跳迟滞), 与 stale 橘红分档不再撞色 — 小欧-2026-12-17
  const tier = useFreshnessTier(
    !isTerminal && !isPaused && !stale,
    anchorMs,
    intervalS
  );
  const activeColor = tier === 'critical' ? Colors.WARNING : Colors.INFO;

  // 三阶段着色(状态色单源, 图标块白字形走深档达对比): 决策全部收在 resolvePhaseColor — 小欧 2026-12-12
  const phaseColor = resolvePhaseColor(task.state, phase, {
    paused: isPaused,
    stale,
    activeColor,
  });
  // 终态角标: holding 按成败(成勾/败叉/取消减号), inactive 后仅取消保留减号(与同灰 paused 区分) — 小欧 2026-12-12
  const cancelledBadge = (
    <MinusCircleFilled
      className="bg-icon-badge"
      style={{ color: Colors.PILL_CANCELLED }}
      aria-hidden
    />
  );
  const terminalBadge =
    phase === 'holding' ? (
      task.state === 'failed' ? (
        <CloseCircleFilled
          className="bg-icon-badge"
          style={{ color: Colors.PILL_ERROR }}
          aria-hidden
        />
      ) : task.state === 'cancelled' ? (
        cancelledBadge
      ) : (
        <CheckCircleFilled
          className="bg-icon-badge"
          style={{ color: bgTaskColor(task.state) }}
          aria-hidden
        />
      )
    ) : phase === 'inactive' && task.state === 'cancelled' ? (
      cancelledBadge
    ) : null;
  const kindLabel = task.kind === 'delegate' ? '代理任务' : '命令任务';
  const labelText = entriesText(task.label);
  // aria-label 摘要上限(单源 ARIA_SUMMARY_MAX): 长命令/长 prompt 不把读屏播报拖成整段, 全文由浮层承载 — 小欧-2026-12-17
  const ariaLabelText =
    labelText.length > ARIA_SUMMARY_MAX
      ? `${labelText.slice(0, ARIA_SUMMARY_MAX)}…`
      : labelText;
  // 终态文案单源(与浮层/工具行同口径): 不再本地手写三分支 — 小欧 2026-12-12
  const terminalText = BG_STATE_LABEL[task.state] ?? '已结束';
  // 浮层内 Esc: 关闭并把焦点送回触发图标 — 小欧 2026-12-12
  const handleCloseAndRefocus = (): void => {
    onOpenChange(false);
    const inner = document.querySelector(
      `[data-task-key="${CSS.escape(task.taskKey)}"]`
    );
    const trigger = inner?.closest<HTMLElement>('[role="button"]');
    trigger?.focus();
  };

  return (
    <PillTrigger
      role="button"
      ariaLabel={
        isTerminal
          ? `${kindLabel}${terminalText}：${ariaLabelText}`
          : isPaused
            ? `${kindLabel}已暂停：${ariaLabelText}` // 2026-12-12 小欧 - paused 报已暂停, 不再误报运行中
            : stale
              ? `${kindLabel}疑似失联：${ariaLabelText}`
              : `${kindLabel}运行中：${ariaLabelText}`
      }
      ariaHaspopup
      dense
      popover={{
        open,
        onOpenChange,
        placement, // 按图标到视口左缘余量动态选向(默认右锚向左展开), 见上方 useState/useLayoutEffect — 小强-2026-12-17
        rootMaxW, // 按kind分宽根宽(delegate放宽一档), 与方位阈值同源 — 小欧-2026-12-21
        triggerClick: !onActivate, // 有三级弹窗入口时click归弹窗(开详细过程), 悬停浮层不受影响 — 小欧-2026-12-21
        content: (
          <BgBasePopover
            task={task}
            onLocate={
              onLocate
                ? (k) => {
                    onOpenChange(false); // 定位先关浮层, 防浮层盖住已滚到的目标 — 小欧 2026-12-12
                    onLocate(k);
                  }
                : undefined
            }
            onClose={handleCloseAndRefocus}
            onOpenTertiary={
              onActivate ? () => onActivate(task.taskKey) : undefined
            }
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
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault(); // 键盘恒切浮层(鼠标click开三级弹窗分工, 详见下方onClick) — 小欧 2026-12-12
          onOpenChange(!open);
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
            style={{ color: bgTaskColor(task.state, true) }} // 失联角标与色块/浮层 alert 同源色 — 小欧-2026-12-17
            aria-hidden
          />
        )}
        {terminalBadge}
      </span>
    </PillTrigger>
  );
};
