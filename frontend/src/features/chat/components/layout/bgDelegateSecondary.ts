// 编辑历史:
// 2026-12-16 小欧 - 新建: 从 BgHoverPopover 拆出 delegate 二级信息(代理明细)渲染, 浮层只做分区组装;
//   三级信息另立 bgDelegateTertiary.ts, 二级/三级各自独立文件, 后续加三级不挤进二级。
/**
 * bgDelegateSecondary - delegate 二级信息(代理明细)分区渲染。
 *
 * 运行期优先读心跳续传的 runtimePayload, 终态回退 task_ended 的静态值;
 * 以判别键 llm_call_count 收窄至 delegate 运行期条目表, 二级字段按条目 value 取值。
 *
 * @author 小欧
 * @date 2026-12-16
 */
import type { PillTipRow, PillTipSection } from '@/components/Layout/PillTip';
import type { BgTaskView } from '@/features/chat/streams/bgTasksStore';
import { entryValue } from '@/features/chat/streams/bgTaskState';

/** 调用链最多展示项数, 其余折叠为"还有 N 项" — 小欧-2026-12-16 */
const CHAIN_MAX = 8;

/** 条目值→非空字符串数组(类型不符返回 null, 由调用方回落旧值) — 小欧-2026-12-16 */
function stringList(v: unknown): string[] | null {
  if (!Array.isArray(v)) return null;
  const out = v.filter((x): x is string => typeof x === 'string');
  return out.length ? out : null;
}

/** delegate 二级分区(代理明细): 无有效行时返回 undefined, 不渲染空分区 — 小欧-2026-12-16 */
export function delegateSecondarySection(
  task: BgTaskView
): PillTipSection | undefined {
  const rp = task.runtimePayload;
  const rt = rp && 'llm_call_count' in rp ? rp : null;
  const rtLlm = entryValue(rt, 'llm_call_count');
  const llmCount = typeof rtLlm === 'number' ? rtLlm : task.llmCallCount;
  const toolChain = stringList(entryValue(rt, 'tool_chain')) ?? task.toolChain;
  const artifacts = stringList(entryValue(rt, 'artifacts')) ?? task.artifacts;
  const rtCalls = entryValue(rt, 'tool_calls');
  const toolCalls = typeof rtCalls === 'number' ? rtCalls : task.toolCalls;
  const rtCurrent = rt?.current?.value;
  const current =
    rtCurrent != null && typeof rtCurrent === 'object'
      ? (rtCurrent as { type: string; tool: string; summary: string })
      : rtCurrent === null
        ? null
        : task.delegateCurrent;
  const rows: PillTipRow[] = [];
  // 当前动作置首行: 工具名 + 截断摘要, 全文走 title — 小欧-2026-12-13
  const currentText = current
    ? [current.tool, current.summary].filter(Boolean).join('：')
    : '';
  if (currentText)
    rows.push({
      label: '当前动作',
      value:
        currentText.length > 60 ? `${currentText.slice(0, 60)}…` : currentText,
      title: currentText,
    });
  if (typeof llmCount === 'number')
    rows.push({ label: '轮数', value: `${llmCount} 轮` });
  if (typeof toolCalls === 'number')
    rows.push({ label: '调用计数', value: `${toolCalls} 次` });
  if (toolChain?.length) {
    const shown = toolChain.slice(0, CHAIN_MAX).join(' → ');
    const rest = toolChain.length - CHAIN_MAX;
    rows.push({
      label: '调用链',
      value: rest > 0 ? `${shown} → …还有 ${rest} 项` : shown,
      mono: true,
    });
  }
  if (artifacts?.length)
    rows.push({ label: '产出物', value: artifacts.join('、'), mono: true });
  return rows.length ? { title: '代理明细', rows } : undefined;
}
