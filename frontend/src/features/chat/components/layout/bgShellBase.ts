// 编辑历史:
// 2026-12-20 小欧 - 新建: 自 BgBasePopover 迁入 shell 一级差异(命令明细分区/输出结果目录/输出文件取值),
//   与 delegate 一级差异对称分文件; 浮层只留通用行与分区组装。逻辑逐字搬移, 零行为变化。
/**
 * bgShellBase - shell 一级信息分区渲染。
 *
 * 与 bgDelegateBase 对称: 本文件只含 shell 专属取数口径(命令明细/输出目录/输出文件),
 * 通用行(状态/所属任务/开始时间/label/耗时)与浮层外壳仍由 BgBasePopover 负责。
 *
 * @author 小欧
 * @date 2026-12-20
 */
import type {
  PillCardRow,
  PillCardSection,
} from '@/components/Layout/PillCard';
import {
  BG_TERMINAL,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore'; // 终态集单源
import { entryName, entryValue } from '@/features/chat/streams/bgTaskState'; // 条目表读口
import { formatBytes } from '@/utils/format'; // 输出字节复用公用函数(裸数→人类可读)

/** shell 命令明细分区: 心跳/拉取/终态采样三路 payload 同口径读 runtimePayload 条目表(判别键 tail) */
export function shellBaseSection(
  task: BgTaskView
): PillCardSection | undefined {
  const rp = task.runtimePayload;
  const st = rp && 'tail' in rp ? rp : null;
  const rows: PillCardRow[] = [];
  if (st) {
    // 行标签读后端条目 name 单源(前端零硬编码)
    const bytes = entryValue(st, 'output_bytes');
    if (typeof bytes === 'number')
      rows.push({
        label: entryName(st, 'output_bytes'),
        value: formatBytes(bytes), // 人类可读(公用函数), 全文提示保留精确字节数
        title: `${bytes} B`,
      });
    const lines = entryValue(st, 'sampled_lines');
    const truncated = entryValue(st, 'truncated') === true;
    if (typeof lines === 'number')
      rows.push({
        label: entryName(st, 'sampled_lines'),
        // truncated=true 时行数仅采样段下界, 必须带标记不冒充精确值
        value: truncated ? `≥${lines}（仅采样段）` : `${lines}`,
      });
    // tail 内容不在此重复预览: 输出区单源渲染同一 tail(限长), 明细区只留元数据
  }
  // 退出码唯一显示点: 命令明细区(状态行不再重复拼), 标签读条目 name 单源
  if (typeof task.exitCode === 'number' && BG_TERMINAL.has(task.state))
    rows.push({
      label: rp ? entryName(rp, 'exit_code') : '退出码',
      value: `${task.exitCode}`,
    });
  return rows.length ? { title: '命令明细', rows } : undefined;
}

/** shell 终态输出结果行: 取 outfile 所在目录 */
export function shellOutputRow(task: BgTaskView): PillCardRow {
  const ref = entryValue(task.result, 'ref');
  const dir = typeof ref === 'string' ? ref.replace(/[\\/][^\\/]*$/, '') : '';
  return { label: '输出结果', value: dir || '—', mono: !!dir };
}

/** shell 输出文件路径: 仅展示用, 缺省不显 */
export function shellOutputFile(task: BgTaskView): string | undefined {
  const ref = entryValue(task.result, 'ref');
  return typeof ref === 'string' ? ref : undefined;
}
