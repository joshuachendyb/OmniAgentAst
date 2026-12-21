// 编辑历史:
// 2026-12-16 小欧 - 新建: delegate 三级信息的独立文件占位(当前无三级数据), 与二级 bgDelegateSecondary 分文件;
//   后续三级字段只在此扩展, 不挤进二级。
// 2026-12-21 小欧 - 订正过期注释: 三级数据已由 BgDelegateDrawer 直接消费(tertiary ref 跳转), 本文件仅预留分区组装位(北京老陈定案保留不删)
/**
 * bgDelegateTertiary - delegate 三级信息分区渲染(独立文件)。
 *
 * 三级信息分区渲染预留位: 实际三级展示由 BgDelegateDrawer 承担, 本文件保留后续分区扩展入口,
 * 当前恒返回 undefined(不渲染空分区)。北京老陈定案保留本文件, 不删除 — 小欧-2026-12-21
 *
 * @author 小欧
 * @date 2026-12-16
 */
import type { PillCardSection } from '@/components/Layout/PillCard';
import type { BgTaskView } from '@/features/chat/streams/bgTasksStore';

/** delegate 三级分区: 当前无三级数据, 后续在此按 task 组装 — 小欧-2026-12-16 */
export function delegateTertiarySection(
  _task: BgTaskView
): PillCardSection | undefined {
  return undefined;
}
