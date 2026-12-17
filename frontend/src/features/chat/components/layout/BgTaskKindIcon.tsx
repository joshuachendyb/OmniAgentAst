// 编辑历史: 2026-12-11 小许 - 新建: 后台任务胶囊图标(24 满格实心色块 + 45% 白内框 + 白字形), shell/delegate 两型; 自 BgTaskIcon 抽出统一维护 - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - 组件归位本目录 layout/: 唯一消费方为 BgTaskIcon, 不再以共享组件名义置于 components 根 - 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - delegate 字形描边 2→2.4: 小屏上与 shell(2.6) 同档可辨 — 小欧-2026-12-12
// 编辑历史: 2026-12-17 小强 - 会审整改L5: 导出 BG_TASK_BADGE_BOX(14px 角标盒单源, 状态角标与工具栏序号角标共用, 消除两处 LG+2 魔数) — 小强-2026-12-17
import React from 'react';
import { Colors, Radius, Spacing } from '@/utils/stepStyles';

/** 图标盒边长: 与输入框发送钮同规格(24 见方, 容器无内边距) */
export const BG_TASK_ICON_BOX = 24;

/** 角标盒边长: 状态角标(本文件 CSS)与序号角标(ChatToolbar)同规格单源, 高出图标边角可辨 — 小强-2026-12-17 */
export const BG_TASK_BADGE_BOX = Spacing.LG + 2;

/** 色块上的白色字形(复用主背景白, 不新增颜色令牌) */
const GLYPH = Colors.BG.PRIMARY;

export type BgTaskKind = 'shell' | 'delegate';

/** 命令任务字形: 命令行提示符 ">" + 光标块 */
const ShellGlyph: React.FC = () => (
  <>
    <path
      d="M6 6.5 L11 12 L6 17.5"
      stroke={GLYPH}
      strokeWidth={2.6}
      fill="none"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <rect x="12.5" y="15" width="5" height="2.2" rx="1.1" fill={GLYPH} />
  </>
);

/** 代理任务字形: 一个根节点分叉到两个子节点 */
const DelegateGlyph: React.FC = () => (
  <>
    <path
      d="M12 8 V12 H6.5 V16 M12 12 H17.5 V16"
      stroke={GLYPH}
      strokeWidth={2.4}
      fill="none"
    />
    <rect x="10" y="2.5" width="4" height="4" rx="1.2" fill={GLYPH} />
    <rect x="4.5" y="16" width="4" height="4" rx="1.2" fill={GLYPH} />
    <rect x="15.5" y="16" width="4" height="4" rx="1.2" fill={GLYPH} />
  </>
);

interface BgTaskKindIconProps {
  kind: BgTaskKind;
  /** 色块颜色(状态色: 运行蓝/完成绿/失败红/取消灰/失联橙) */
  color: string;
  size?: number;
}

/**
 * BgTaskKindIcon - 后台任务胶囊图标
 *
 * 24 满格实心: 色块铺满图标框(圆角 Radius.LG) + 45% 白内框(E 组层次) + 白字形;
 * shell 画命令行提示符 / delegate 画节点树。
 *
 * @author 小许
 * @date 2026-12-11
 */
export const BgTaskKindIcon: React.FC<BgTaskKindIconProps> = ({
  kind,
  color,
  size = BG_TASK_ICON_BOX,
}) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 24 24"
    aria-hidden
    focusable="false"
  >
    <rect width="24" height="24" rx={Radius.LG} fill={color} />
    <rect
      x="1.6"
      y="1.6"
      width="20.8"
      height="20.8"
      rx={Radius.DEFAULT}
      fill="none"
      stroke={GLYPH}
      strokeOpacity={0.45}
      strokeWidth={0.9}
    />
    {kind === 'delegate' ? <DelegateGlyph /> : <ShellGlyph />}
  </svg>
);
