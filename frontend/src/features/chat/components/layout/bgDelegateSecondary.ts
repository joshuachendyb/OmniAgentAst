// 编辑历史:
// 2026-12-16 小欧 - 新建: 从 BgHoverPopover 拆出 delegate 二级信息(代理明细)渲染, 浮层只做分区组装;
//   三级信息另立 bgDelegateTertiary.ts, 二级/三级各自独立文件, 后续加三级不挤进二级。
// 2026-12-20 小欧 - 不截断整改: 删当前动作 60 字截断与工具链前 8 项折叠, 三行长值全量入行, 由 PillCard foldable 折三行并可展开全文 — 小欧-2026-12-20
// 2026-12-16 小欧 - 值只读 store 解包字段(task.llmCallCount 等单一读口), 显示名取后端条目 name(缺省回落同名文案), 删 runtimePayload 二次读值 — 小欧-2026-12-16
// 2026-12-17 小欧 - 工具链/产出物行补 title 全文(折叠或换行后仍可悬停看全量) — 小欧-2026-12-17
// 2026-12-20 小欧 - UI 整改: LLM轮数/工具调用两行纯计数改 badges 徽章组(并排 chip 高密度扫视), 键值行只留叙事性条目(当前动作/工具链/产出物) — 小欧-2026-12-20
// 2026-12-20 小欧 - 行名改取 secondaryPayload 条目(一级 runtime 只剩 status), 产出物行以二级 result 非空数组为组行条件 — 小欧-2026-12-20
// 2026-12-20 小欧 - LLM轮数归一级(北京老陈定案): 删本分区LLM徽章(改bgDelegateBase的base行), 本区计数徽章只剩工具调用 — 小欧-2026-12-20
// 2026-12-21 小欧 - 高级UI综合整改: 工具调用徽章(单徽章孤儿)回归普通行恢复行序; 工具链折叠改尾窗(最新项优先可见); 当前动作加live鲜活点(运行蓝/失联橘黄); 无数据时占位行(采集中/暂无新采样/无明细数据)消除整区跳变 — 小欧-2026-12-21
/**
 * bgDelegateSecondary - delegate 二级信息(代理明细)分区渲染。
 *
 * 值统一读 BgTaskView 已解包字段(store applyRuntimePayload 单一解包口);
 * 行显示名取 secondaryPayload 条目 name, 缺省回落与后端采样器同名文案。
 * 长值不截断: 原文全量入行, 由 PillCard foldable 折三行并可展开全文。
 *
 * @author 小欧
 * @date 2026-12-16
 */
import type {
  PillCardRow,
  PillCardSection,
} from '@/components/Layout/PillCard';
import {
  BG_TERMINAL,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore';
import { Colors } from '@/utils/stepStyles';

/** delegate 二级分区(代理明细): 行序当前动作→工具调用→工具链→产出物; 无有效行时占位行(采集中/暂无新采样/无明细数据, 弱化色)不缺席不跳变 — 小欧-2026-12-21 */
export function delegateSecondarySection(
  task: BgTaskView
): PillCardSection | undefined {
  const sp = task.secondaryPayload;
  const nameOf = (key: string, fallback: string): string =>
    sp?.[key]?.name || fallback;
  const current = task.delegateCurrent;
  const rows: PillCardRow[] = [];
  const isTerminal = BG_TERMINAL.has(task.state);
  // 当前动作置首行: 工具名 + 摘要全文, 折叠展开看全 — 小欧-2026-12-13
  const currentText = current
    ? [current.tool, current.summary].filter(Boolean).join('：')
    : '';
  if (currentText)
    rows.push({
      label: nameOf('current', '当前动作'),
      value: currentText,
      title: currentText,
      foldable: true,
      // 鲜活点: 运行中蓝/失联橘黄/终态静态值不给点 — 小欧-2026-12-21
      liveDot: isTerminal
        ? undefined
        : task.stale
          ? Colors.WARNING
          : Colors.INFO,
    });
  if (typeof task.toolCalls === 'number')
    rows.push({
      label: nameOf('tool_calls', '工具调用'),
      value: `${task.toolCalls} 次`,
    });
  if (task.toolChain?.length) {
    const chainText = task.toolChain.join(' → ');
    rows.push({
      label: nameOf('tool_chain', '工具链'),
      value: chainText,
      // 折叠尾窗: 链尾最新项优先可见(超8项折叠只显末8项, 展开看全链不丢数据) — 小欧-2026-12-21
      collapsedValue:
        task.toolChain.length > 8
          ? `…${task.toolChain.slice(-8).join(' → ')}`
          : undefined,
      mono: true,
      title: chainText,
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
  if (!rows.length)
    rows.push({
      label: nameOf('current', '当前动作'),
      value: isTerminal ? '无明细数据' : task.stale ? '暂无新采样' : '采集中…',
      dim: true,
    });
  return {
    title: '代理明细',
    rows,
  };
}
