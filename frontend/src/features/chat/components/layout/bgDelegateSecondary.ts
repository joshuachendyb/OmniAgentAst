// 编辑历史:
// 2026-12-16 小欧 - 新建: 从 BgHoverPopover 拆出 delegate 二级信息(代理明细)渲染, 浮层只做分区组装;
//   三级信息另立 bgDelegateTertiary.ts, 二级/三级各自独立文件, 后续加三级不挤进二级。
// 2026-12-20 小欧 - 不截断整改: 删当前动作 60 字截断与工具链前 8 项折叠, 三行长值全量入行, 由 PillTip foldable 折三行并可展开全文 — 小欧-2026-12-20
// 2026-12-16 小欧 - 值只读 store 解包字段(task.llmCallCount 等单一读口), 显示名取后端条目 name(缺省回落同名文案), 删 runtimePayload 二次读值 — 小欧-2026-12-16
// 2026-12-17 小欧 - 工具链/产出物行补 title 全文(折叠或换行后仍可悬停看全量) — 小欧-2026-12-17
// 2026-12-20 小欧 - UI 整改: LLM轮数/工具调用两行纯计数改 badges 徽章组(并排 chip 高密度扫视), 键值行只留叙事性条目(当前动作/工具链/产出物) — 小欧-2026-12-20
// 2026-12-20 小欧 - 行名改取 secondaryPayload 条目(一级 runtime 只剩 status), 产出物行以二级 result 非空数组为组行条件 — 小欧-2026-12-20
// 2026-12-20 小欧 - LLM轮数归一级(北京老陈定案): 删本分区LLM徽章(改bgDelegateBase的base行), 本区计数徽章只剩工具调用 — 小欧-2026-12-20
/**
 * bgDelegateSecondary - delegate 二级信息(代理明细)分区渲染。
 *
 * 值统一读 BgTaskView 已解包字段(store applyRuntimePayload 单一解包口);
 * 行显示名取 secondaryPayload 条目 name, 缺省回落与后端采样器同名文案。
 * 长值不截断: 原文全量入行, 由 PillTip foldable 折三行并可展开全文。
 *
 * @author 小欧
 * @date 2026-12-16
 */
import type { PillTipRow, PillTipSection } from '@/components/Layout/PillTip';
import type { BgTaskView } from '@/features/chat/streams/bgTasksStore';

/** delegate 二级分区(代理明细): 无有效行时返回 undefined, 不渲染空分区 — 小欧-2026-12-16 */
export function delegateSecondarySection(
  task: BgTaskView
): PillTipSection | undefined {
  const sp = task.secondaryPayload;
  const nameOf = (key: string, fallback: string): string =>
    sp?.[key]?.name || fallback;
  const current = task.delegateCurrent;
  const rows: PillTipRow[] = [];
  // 当前动作置首行: 工具名 + 截断摘要, 全文走 title — 小欧-2026-12-13
  const currentText = current
    ? [current.tool, current.summary].filter(Boolean).join('：')
    : '';
  if (currentText)
    rows.push({
      label: nameOf('current', '当前动作'),
      value: currentText,
      title: currentText,
      foldable: true,
    });
  // 纯计数改 badges 徽章组(并排 chip): 计数是扫视型信息, 与叙事性键值行(当前动作/工具链/产出物)拉开密度层级 — 小欧-2026-12-20
  const badges: { label: string; value: string }[] = [];
  if (typeof task.toolCalls === 'number')
    badges.push({
      label: nameOf('tool_calls', '工具调用'),
      value: `${task.toolCalls} 次`,
    });
  if (task.toolChain?.length) {
    rows.push({
      label: nameOf('tool_chain', '工具链'),
      value: task.toolChain.join(' → '),
      mono: true,
      title: task.toolChain.join(' → '),
      foldable: true,
    });
  }
  if (task.artifacts?.length)
    rows.push({
      label: nameOf('artifacts', '产出物'),
      value: task.artifacts.join('、'),
      mono: true,
      title: task.artifacts.join('、'),
      foldable: true,
    });
  return rows.length || badges.length
    ? {
        title: '代理明细',
        rows,
        badges: badges.length ? badges : undefined,
      }
    : undefined;
}
