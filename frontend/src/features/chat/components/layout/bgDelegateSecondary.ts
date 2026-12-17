// 编辑历史:
// 2026-12-16 小欧 - 新建: 从 BgHoverPopover 拆出 delegate 二级信息(代理明细)渲染, 浮层只做分区组装;
//   三级信息另立 bgDelegateTertiary.ts, 二级/三级各自独立文件, 后续加三级不挤进二级。
// 2026-12-16 小欧 - 值只读 store 解包字段(task.llmCallCount 等单一读口), 显示名取后端条目 name(缺省回落同名文案), 删 runtimePayload 二次读值 — 小欧-2026-12-16
// 2026-12-17 小欧 - 工具链/产出物行补 title 全文(折叠或换行后仍可悬停看全量) — 小欧-2026-12-17
/**
 * bgDelegateSecondary - delegate 二级信息(代理明细)分区渲染。
 *
 * 值统一读 BgTaskView 已解包字段(store applyRuntimePayload 单一解包口);
 * 行显示名取 runtimePayload 条目 name, 缺省回落与后端采样器同名文案。
 *
 * @author 小欧
 * @date 2026-12-16
 */
import type { PillTipRow, PillTipSection } from '@/components/Layout/PillTip';
import type { BgTaskView } from '@/features/chat/streams/bgTasksStore';

/** 调用链最多展示项数, 其余折叠为"还有 N 项" — 小欧-2026-12-16 */
const CHAIN_MAX = 8;

/** delegate 二级分区(代理明细): 无有效行时返回 undefined, 不渲染空分区 — 小欧-2026-12-16 */
export function delegateSecondarySection(
  task: BgTaskView
): PillTipSection | undefined {
  const rp = task.runtimePayload;
  const nameOf = (key: string, fallback: string): string =>
    rp?.[key]?.name || fallback;
  const current = task.delegateCurrent;
  const rows: PillTipRow[] = [];
  // 当前动作置首行: 工具名 + 截断摘要, 全文走 title — 小欧-2026-12-13
  const currentText = current
    ? [current.tool, current.summary].filter(Boolean).join('：')
    : '';
  if (currentText)
    rows.push({
      label: nameOf('current', '当前动作'),
      value:
        currentText.length > 60 ? `${currentText.slice(0, 60)}…` : currentText,
      title: currentText,
    });
  if (typeof task.llmCallCount === 'number')
    rows.push({
      label: nameOf('llm_call_count', 'LLM轮数'),
      value: `${task.llmCallCount} 轮`,
    });
  if (typeof task.toolCalls === 'number')
    rows.push({
      label: nameOf('tool_calls', '工具调用'),
      value: `${task.toolCalls} 次`,
    });
  if (task.toolChain?.length) {
    const shown = task.toolChain.slice(0, CHAIN_MAX).join(' → ');
    const rest = task.toolChain.length - CHAIN_MAX;
    rows.push({
      label: nameOf('tool_chain', '工具链'),
      value: rest > 0 ? `${shown} → …还有 ${rest} 项` : shown,
      mono: true,
      title: task.toolChain.join(' → '),
    });
  }
  if (task.artifacts?.length)
    rows.push({
      label: nameOf('artifacts', '产出物'),
      value: task.artifacts.join('、'),
      mono: true,
      title: task.artifacts.join('、'),
    });
  return rows.length ? { title: '代理明细', rows } : undefined;
}
