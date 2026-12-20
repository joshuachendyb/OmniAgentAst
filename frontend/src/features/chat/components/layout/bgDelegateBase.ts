// 编辑历史:
// 2026-12-20 小欧 - 新建: 自 BgBasePopover 迁入 delegate 一级差异(子任务状态后缀/输出结果摘要/
//   标题短标识/agent/二级三级组装/输出区门), 与 shell 一级差异对称分文件。逻辑逐字搬移, 零行为变化。
/**
 * bgDelegateBase - delegate 一级信息分区渲染。
 *
 * 与 bgShellBase 对称: 本文件只含 delegate 专属取数口径; 通用行与浮层外壳仍由
 * BgBasePopover 负责, 二级/三级明细仍由 bgDelegateSecondary/bgDelegateTertiary 承接。
 *
 * @author 小欧
 * @date 2026-12-20
 */
import type { PillTipRow, PillTipSection } from '@/components/Layout/PillTip';
import { delegateSecondarySection } from './bgDelegateSecondary';
import { delegateTertiarySection } from './bgDelegateTertiary';
import type { BgTaskView } from '@/features/chat/streams/bgTasksStore';
import { entryValue } from '@/features/chat/streams/bgTaskState'; // 条目表读口

/** delegate 子任务状态→中文(后端下发 AgentStatus.value); 未知原样不臆造 */
const DELEGATE_STATUS_LABEL: Record<string, string> = {
  idle: '空闲',
  thinking: '思考中',
  executing: '执行中',
  completed: '已完成',
  failed: '失败',
  cancelled: '已取消',
  retrying: '重试中',
  suspended: '已暂停',
};

/** delegate 子任务状态后缀: 只作提示附在状态行尾; 与外层 state 一致时不显(避免重复) */
export function delegateStatusSuffix(task: BgTaskView): string {
  const raw =
    task.kind === 'delegate' &&
    typeof task.delegateStatus === 'string' &&
    task.delegateStatus &&
    task.delegateStatus !== task.state
      ? task.delegateStatus
      : '';
  return raw ? ` · 子任务${DELEGATE_STATUS_LABEL[raw] ?? raw}` : '';
}

/** delegate 二级/三级分区组装: 空分区不渲染 */
export function delegateBaseSections(task: BgTaskView): PillTipSection[] {
  return [delegateSecondarySection(task), delegateTertiarySection(task)].filter(
    (s): s is PillTipSection => s != null
  );
}

/** delegate 终态输出结果行: 一句话结论全文(不截断, 由 PillTip foldable 折叠可展开) */
export function delegateOutputRow(task: BgTaskView): PillTipRow {
  const summary = entryValue(task.result, 'summary');
  const full =
    typeof summary === 'string' && summary ? summary : '（无结果摘要）';
  return { label: '输出结果', value: full, title: full, foldable: true };
}

/** delegate 浮层标题短标识: 优先短标识(agent), 无则回落整串 */
export function delegateTitleBase(task: BgTaskView, labelText: string): string {
  const agentRaw = entryValue(task.label, 'agent');
  return typeof agentRaw === 'string' && agentRaw.trim()
    ? agentRaw.trim()
    : labelText;
}

/** delegate 输出区门: 非终态无摘要也无 tail, 不渲染输出区(消低价值占位) */
export function delegateRendersOutput(isTerminal: boolean): boolean {
  return isTerminal;
}
