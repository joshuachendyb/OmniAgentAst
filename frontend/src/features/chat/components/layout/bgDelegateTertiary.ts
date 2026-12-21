// 编辑历史:
// 2026-12-16 小欧 - 新建: delegate 三级信息的独立文件占位(当前无三级数据), 与二级 bgDelegateSecondary 分文件;
//   后续三级字段只在此扩展, 不挤进二级。
/**
 * bgDelegateTertiary - delegate 三级信息分区渲染(独立文件)。
 *
 * 三级信息与二级(代理明细)分文件: 后续新增的三级字段在此组装, 二级保持单一职责。
 * 当前后端未下发三级数据, 恒返回 undefined(不渲染空分区)。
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
