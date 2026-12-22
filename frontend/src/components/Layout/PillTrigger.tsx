/**
 * PillTrigger - 顶栏胶囊触发器: 悬停底色 + 容器 span(role/aria-label/光标) + Tooltip/Popover 挂载与开合时机。
 * 三胶囊(配置/服务/流状态)只传内容与外层语义, 浮层版式与悬停交互在此一处定义。
 *
 * @author 小欧
 * @date 2026-11-03
 */
// 编辑历史: 2026-11-03 小欧 - 新建: 三胶囊各自复制 Tooltip 颜色/styles、容器栅格与 hover 事件(DRY),
//   抽出外壳后三处只留内容 — 小欧-2026-11-03
// 编辑历史: 2026-11-03 小欧 - 容器收口字号12/行高16px/nowrap: 原继承顶栏 64px 行高致色块高 72px(字的6倍);
//   16+pad8=24 与顶栏 Button/Select 同高, 三胶囊不再各自声明字号 — 小欧-2026-11-03
// 编辑历史: 2026-12-07 小欧 - 新增可选键盘 prop 与 Popover 受控分支(承载交互式浮层); 不传保持原行为
// 编辑历史: 2026-12-08 小欧 - 交互浮层键盘可达: trigger 加 focus(Tab 聚焦即开)、补 aria-expanded — 小欧-2026-12-08
// 编辑历史: 2026-12-11 小许 - 新增 dense: 去容器内边距, 供「图标本身即内容块」的胶囊(后台任务胶囊 24px 对齐发送钮) — 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - Popover 增指针切换(触屏可开, onPointerUp 透传)、hover 意图延迟 150ms、placement 可配(缺省 bottomLeft 防顶栏裁切) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改取二(交互模型统一): 悬停仅对鼠标指针生效(触屏不再被 hover 模拟与 focus 双重开合); 点击切换与点外关闭交 antd click trigger; 悬停延迟/移出延迟自管并可在进入浮层时取消; 删无调用方的 placement 与 onPointerUp(props YAGNI); tooltip 改可选(删哑值) — 小欧-2026-12-12
// 编辑历史: 2026-12-17 小强 - 浮层弹出方向随锚点方位(可选 placement, 缺省 bottomLeft); dense 命中盒补 XS 内边距(32px) — 小强-2026-12-17
// 编辑历史: 2026-12-17 小强 - 会审整改L3: dense 内边距抽 PILL_DENSE_PADDING 常量(工具栏据此单源派生图标条预留高度), 修正 dense 注释(非"去内边距") — 小强-2026-12-17
// 编辑历史: 2026-12-21 小欧 - 高级UI整改: 交互式浮层触发器补显式键盘焦点环(focus显式描边/blur清除, 不依赖全局默认样式) — 小欧-2026-12-21
// 编辑历史: 2026-12-21 小欧 - 按kind分宽: popover分支增rootMaxW可选覆盖(缺省PILL_CARD_ROOT_MAX_W), delegate宽浮层根宽放宽 — 小欧-2026-12-21
// 编辑历史: 2026-12-21 小欧 - 正名更名(北京老陈定案): PillShell→PillTrigger(Shell与shell任务撞名混淆, 正名为触发器职责), 行为零变化 — 小欧-2026-12-21
// 编辑历史: 2026-12-21 小欧 - popover增triggerClick开关(缺省开): 关时点击归调用方开三级弹窗, 悬停开合不变 — 小欧-2026-12-21
// 编辑历史: 2026-12-22 小欧 - 会审整改: Enter/Space 开合下沉到本触发器统一兑现(原注释称由调用方处理但无调用方实现), 调用方 keydown 仍后行(Escape 等)
// 编辑历史: 2026-12-22 小欧 - 三堂会审整改: Enter/Space 已兑现后直接返回不再后行调用方 onKeyDown, 契约单一避免新调用方双重触发 — 小欧-2026-12-22
import React, {
  useEffect,
  useRef,
  type CSSProperties,
  type ReactNode,
} from 'react';
import { Popover, Tooltip } from 'antd';
import type { TooltipProps } from 'antd';
import {
  Colors,
  Radius,
  Spacing,
  BorderWidth,
  FontSize,
} from '../../utils/stepStyles';
import { PILL_CARD_ROOT_MAX_W } from './PillCard';

/** 紧凑胶囊内边距: 图标 24 + 2×XS = 32px 命中盒(图标本体不缩) — 小强-2026-12-17 */
export const PILL_DENSE_PADDING = Spacing.XS;

/** 浮层白卡片: 根宽上限/内边距/描边/圆角, 三胶囊同一份 — 小欧-2026-11-03 */
const TOOLTIP_PROPS: Pick<TooltipProps, 'color' | 'styles'> = {
  color: Colors.BG.PRIMARY,
  styles: {
    root: { maxWidth: PILL_CARD_ROOT_MAX_W },
    body: {
      padding: `${Spacing.MD}px ${Spacing.LG}px`,
      border: `${BorderWidth.THIN}px solid ${Colors.BORDER.VERTICAL}`,
      borderRadius: Radius.LG,
    },
  },
};

/** 悬停意图延迟: 扫过图标不逐闪, 停稳才开; 移出稍缓以便鼠标进入浮层继续操作 */
const HOVER_OPEN_DELAY_MS = 150;
const HOVER_CLOSE_DELAY_MS = 200;

/** 顶栏白底上的悬停浅灰(与侧栏底条 hover 同令牌) — 小欧-2026-11-03 */
const HOVER_BG = Colors.BG.HOVER;

/** 容器栅格: pad 4/8=Spacing.XS/MD, 圆角4=Radius.SM, 字12 — 小欧-2026-11-03
 *  行高钉死16px(保留裸值: 字号令牌12/14无同值可替): 顶栏 .ant-layout-header 默认 64px 行高会被继承,
 *  色块高 72px=12px 字的 6 倍; 16+上下 pad 8=24 与顶栏 Button/Select/Avatar 同高。nowrap 防挤压逐字换行 — 小欧-2026-11-03 */
const SHELL_STYLE: CSSProperties = {
  display: 'inline-flex',
  alignItems: 'center',
  padding: `${Spacing.XS}px ${Spacing.MD}px`,
  borderRadius: Radius.SM,
  fontSize: FontSize.SECONDARY,
  lineHeight: '16px',
  whiteSpace: 'nowrap',
  transition: 'background 0.2s',
};

interface PillTriggerProps {
  role: 'button' | 'img';
  ariaLabel: string;
  /** 浮层内容(PillCard); 交互式浮层分支可省 */
  tooltip?: ReactNode;
  /** 点击行为; 缺省=纯展示胶囊, 光标 help */
  onClick?: () => void;
  /** 忙态(检测中): 不显示悬停底色, 光标回落默认 */
  busy?: boolean;
  className?: string;
  /** 浮层开合回调(服务胶囊打开即静默重检) */
  onTooltipOpenChange?: (open: boolean) => void;
  /** 键盘可达(图标胶囊用; 不传=原行为) */
  tabIndex?: number;
  onKeyDown?: (e: React.KeyboardEvent<HTMLSpanElement>) => void;
  /** 有交互式浮层时表达可展开语义(不传=原行为) */
  ariaHaspopup?: boolean;
  /** 紧凑: 内边距收至 PILL_DENSE_PADDING(图标本体 24px 不缩, 命中盒 32px; 不传=原 4/8 内边距) */
  dense?: boolean;
  /** 交互式浮层分支(antd Popover 受控); 不传=纯展示胶囊维持 Tooltip 不变 */
  popover?: {
    open: boolean;
    content: ReactNode;
    onOpenChange?: (open: boolean) => void;
    /** 弹出方位: 缺省 bottomLeft; 右侧锚定的图标群传 bottomRight 防出界 — 小强-2026-12-17 */
    placement?: 'bottomLeft' | 'bottomRight';
    /** 浮层根宽上限覆盖(缺省PILL_CARD_ROOT_MAX_W): 长文本浮层(delegate)放宽一档 — 小欧-2026-12-21 */
    rootMaxW?: number;
    /** antd click触发开关(缺省true): 传false时点击归调用方(如三级弹窗), 悬停开合不受影响 — 小欧-2026-12-21 */
    triggerClick?: boolean;
  };
  children: ReactNode;
}

export const PillTrigger: React.FC<PillTriggerProps> = ({
  role,
  ariaLabel,
  tooltip,
  onClick,
  busy,
  className,
  onTooltipOpenChange,
  tabIndex,
  onKeyDown,
  ariaHaspopup,
  dense,
  popover,
  children,
}) => {
  // 交互模型(全设备统一): 鼠标悬停延迟开/移出延迟关(进浮层可取消); 点击切换与点外关闭交 antd click trigger;
  // 键盘 Enter/Space 由本触发器统一切换(调用方 keydown 后行只管 Escape 等自有键)。触屏不再受 hover 模拟与 focus 双重开合影响 — 小欧 2026-12-12
  const hoverOpenTimer = useRef<number | null>(null);
  const hoverCloseTimer = useRef<number | null>(null);
  const clearHoverTimer = (t: React.MutableRefObject<number | null>): void => {
    if (t.current !== null) {
      window.clearTimeout(t.current);
      t.current = null;
    }
  };
  useEffect(
    () => () => {
      clearHoverTimer(hoverOpenTimer);
      clearHoverTimer(hoverCloseTimer);
    },
    []
  );
  const scheduleHoverOpen = (): void => {
    clearHoverTimer(hoverCloseTimer);
    clearHoverTimer(hoverOpenTimer);
    hoverOpenTimer.current = window.setTimeout(() => {
      popover?.onOpenChange?.(true);
    }, HOVER_OPEN_DELAY_MS);
  };
  const scheduleHoverClose = (): void => {
    clearHoverTimer(hoverOpenTimer);
    clearHoverTimer(hoverCloseTimer);
    hoverCloseTimer.current = window.setTimeout(() => {
      popover?.onOpenChange?.(false);
    }, HOVER_CLOSE_DELAY_MS);
  };
  // 交互式浮层走 Popover(受控 open, 键盘可进内容); 纯展示胶囊维持 Tooltip 不变, 其余胶囊零变化
  const inner = (
    <span
      role={role}
      aria-label={ariaLabel}
      className={className}
      onClick={onClick}
      tabIndex={tabIndex}
      onKeyDown={(e) => {
        if (popover && (e.key === 'Enter' || e.key === ' ')) {
          e.preventDefault();
          popover.onOpenChange?.(!popover.open);
          return;
        }
        onKeyDown?.(e);
      }}
      aria-haspopup={ariaHaspopup ? 'dialog' : undefined}
      aria-expanded={popover ? popover.open : undefined}
      style={{
        ...SHELL_STYLE,
        padding: dense ? `${PILL_DENSE_PADDING}px` : SHELL_STYLE.padding, // dense: XS 内边距扩命中盒至 32px(图标本体仍 24px) — 小强-2026-12-17
        cursor: busy ? 'default' : onClick || popover ? 'pointer' : 'help',
      }}
      onFocus={(e) => {
        if (!popover) return;
        e.currentTarget.style.outline = `2px solid ${Colors.INFO}`;
        e.currentTarget.style.outlineOffset = '1px';
      }}
      onBlur={(e) => {
        e.currentTarget.style.outline = 'none';
      }}
      onPointerEnter={(e) => {
        if (!busy) e.currentTarget.style.background = HOVER_BG;
        if (popover && e.pointerType === 'mouse') scheduleHoverOpen();
      }}
      onPointerLeave={(e) => {
        e.currentTarget.style.background = 'transparent';
        if (popover && e.pointerType === 'mouse') scheduleHoverClose();
      }}
    >
      {children}
    </span>
  );
  if (popover) {
    return (
      <Popover
        open={popover.open}
        onOpenChange={popover.onOpenChange}
        content={
          <div
            onPointerEnter={() => clearHoverTimer(hoverCloseTimer)}
            onPointerLeave={(e) => {
              if (e.pointerType === 'mouse') scheduleHoverClose();
            }}
          >
            {popover.content}
          </div>
        }
        trigger={popover.triggerClick === false ? [] : ['click']}
        placement={popover.placement ?? 'bottomLeft'}
        color={Colors.BG.PRIMARY}
        styles={{
          root: { maxWidth: popover.rootMaxW ?? PILL_CARD_ROOT_MAX_W },
          body: {
            padding: `${Spacing.MD}px ${Spacing.LG}px`,
            border: `${BorderWidth.THIN}px solid ${Colors.BORDER.VERTICAL}`,
            borderRadius: Radius.LG,
          },
        }}
      >
        {inner}
      </Popover>
    );
  }
  return (
    <Tooltip
      {...TOOLTIP_PROPS}
      onOpenChange={onTooltipOpenChange}
      title={tooltip}
    >
      {inner}
    </Tooltip>
  );
};
