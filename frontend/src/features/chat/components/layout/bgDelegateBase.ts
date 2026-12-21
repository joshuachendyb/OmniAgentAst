// 编辑历史:
// 2026-12-20 小欧 - 新建: 自 BgBasePopover 迁入 delegate 一级差异(子任务状态后缀/输出结果摘要/
//   标题短标识/agent/二级三级组装/输出区门), 与 shell 一级差异对称分文件。逻辑逐字搬移, 零行为变化。
// 2026-12-20 小欧 - UI 整改: 子任务状态改独立行(带语义色, 状态行只显外层; 12-13"只附状态行尾"旧口径经裁定推翻); 标题改任务描述优先(最有信息量, 次选类型名); 删 delegateRendersOutput(delegate 输出区整体移除, summary 由 base 行单显)
// 2026-12-20 小欧 - LLM轮数归一级(北京老陈定案): 新增delegateLlmRow(base行, 行名优先一级runtime条目name), 自二级徽章迁来 — 小欧-2026-12-20
// 2026-12-21 小欧 - 补error_type读口(文档对账发现): 终态输出结果行在摘要后附一行错误类型(后端保真下发此前前端无人消费) — 小欧-2026-12-21
/**
 * bgDelegateBase - delegate 一级信息分区渲染。
 *
 * 与 bgShellBase 对称: 本文件只含 delegate 专属取数口径; 通用行与浮层外壳仍由
 * BgBasePopover 负责, 二级/三级明细仍由 bgDelegateSecondary/bgDelegateTertiary 承接。
 *
 * @author 小欧
 * @date 2026-12-20
 */
import type {
  PillCardRow,
  PillCardSection,
} from '@/components/Layout/PillCard';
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

/** delegate 子任务状态独立行: 状态行只显外层状态, 子任务状态单独成行带语义色;
 *  与外层 state 一致时不显(避免重复)。旧"只附状态行尾"口径(2026-12-13)经北京老陈裁定全量整改推翻 — 小欧-2026-12-20 */
export function delegateStatusRow(task: BgTaskView): PillCardRow | null {
  const raw =
    task.kind === 'delegate' &&
    typeof task.delegateStatus === 'string' &&
    task.delegateStatus &&
    task.delegateStatus !== task.state
      ? task.delegateStatus
      : '';
  if (!raw) return null;
  // 语义色与状态点同语言: 失败红/完成绿/进行类蓝, 中性态(空闲/暂停/取消)不上色
  const tone: PillCardRow['tone'] =
    raw === 'failed'
      ? 'error'
      : raw === 'completed'
        ? 'ok'
        : raw === 'thinking' || raw === 'executing' || raw === 'retrying'
          ? 'info'
          : undefined;
  return { label: '子任务', value: DELEGATE_STATUS_LABEL[raw] ?? raw, tone };
}

/** delegate LLM轮数行(base 一级): 行名优先一级 runtime 条目的 name, 无轮数不显 — 小欧-2026-12-20 */
export function delegateLlmRow(task: BgTaskView): PillCardRow | null {
  if (task.kind !== 'delegate' || typeof task.llmCallCount !== 'number')
    return null;
  return {
    label: task.runtimePayload?.llm_call_count?.name || 'LLM轮数',
    value: `${task.llmCallCount} 轮`,
  };
}

/** delegate 二级/三级分区组装: 空分区不渲染 */
export function delegateBaseSections(task: BgTaskView): PillCardSection[] {
  return [delegateSecondarySection(task), delegateTertiarySection(task)].filter(
    (s): s is PillCardSection => s != null
  );
}

/** delegate 终态输出结果行: 一句话结论全文(不截断, PillCard foldable折叠可展开); 失败时行尾附错误类型(后端error_type保真条目的唯一前端读口) — 小欧-2026-12-21 */
export function delegateOutputRow(task: BgTaskView): PillCardRow {
  const summary = entryValue(task.result, 'summary');
  const base =
    typeof summary === 'string' && summary ? summary : '（无结果摘要）';
  const errorType = entryValue(task.result, 'error_type');
  const full =
    typeof errorType === 'string' && errorType
      ? `${base}\n错误类型：${errorType}`
      : base;
  return { label: '输出结果', value: full, title: full, foldable: true };
}

/** delegate 浮层标题: 优先任务描述(做什么, 信息量最高), 次选类型名, 无则回落整串 — 小欧-2026-12-20 */
export function delegateTitleBase(task: BgTaskView, labelText: string): string {
  const desc = entryValue(task.label, 'description');
  if (typeof desc === 'string' && desc.trim()) return desc.trim();
  const agentRaw = entryValue(task.label, 'agent');
  return typeof agentRaw === 'string' && agentRaw.trim()
    ? agentRaw.trim()
    : labelText;
}
