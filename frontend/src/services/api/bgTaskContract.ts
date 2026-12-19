// 编辑历史: 2026-12-19 小欧 - 新建: 后台任务线缆契约的前端镜像与运行期对账(未知键/缺必键只告警不破坏, 按签名去重防刷屏);
//   键集真源在后端 task_constant.py(RUNTIME_PAYLOAD_KEYS/RUNTIME_DISPLAY_KEYS), 后端改键此处必须同步 — 小欧-2026-12-19

/**
 * 后台任务契约对账(bgTaskContract) — 小欧 2026-12-19
 *
 * 为什么需要: 同一套字段契约在后端常量、Pydantic 模型、前端类型三处手写; 后端有导入期断言守恒,
 * 前端 TS 类型编译后即消失(运行时不检查), 后端改键而前端漏改时编译不报错。本模块在承接边界
 * 做运行期对账, 让漂移在第一次真实数据到达时大声可见, 而不是静默吞掉。
 *
 * 口径: 只 console.warn 永不抛错(不因契约漂移打断用户操作); 同一签名只报一次。
 */
import type { BgTaskEntries, BgTaskItem } from './task.api';

/** 与后端 task_constant.RUNTIME_PAYLOAD_KEYS 对齐的镜像(单点): 后端增删键必须同步此表 */
const RUNTIME_KEYS: Record<'shell' | 'delegate', readonly string[]> = {
  shell: ['output_bytes', 'sampled_lines', 'tail', 'truncated', 'exit_code'],
  delegate: [
    'llm_call_count',
    'tool_calls',
    'tool_chain',
    'current',
    'artifacts',
    'status',
  ],
};

/** 有值才下发的可缺省键(采样器省略, GET 子模型才补缺省空条目) */
const RUNTIME_OPTIONAL_KEYS: Record<'shell' | 'delegate', readonly string[]> = {
  shell: [],
  delegate: ['artifacts'],
};

/** 与后端 TaskRecord.to_public_dict 公开投影白名单对齐(BgTaskItem 全部字段) */
const TASK_ITEM_KEYS = [
  'task_id',
  'kind',
  'owner_task_id',
  'session_id',
  'label',
  'state',
  'reason',
  'started_at_iso',
  'finished_at_iso',
  'result',
] as const;

const reported = new Set<string>();

const warnOnce = (signature: string, text: string): void => {
  if (reported.has(signature)) return;
  reported.add(signature);
  console.warn(`[bgTaskContract] ${text}`);
};

const isEntries = (value: unknown): value is BgTaskEntries =>
  value != null && typeof value === 'object' && !Array.isArray(value);

/** 运行期采样条目表对账: 未知键=后端新增未同步; 缺必键=后端删除或采样路径缺项 */
export function checkRuntimePayload(
  kind: 'shell' | 'delegate',
  entries: BgTaskEntries
): void {
  const allowed = new Set(RUNTIME_KEYS[kind]);
  const optional = new Set(RUNTIME_OPTIONAL_KEYS[kind]);
  const unknown = Object.keys(entries).filter((k) => !allowed.has(k));
  const missing = RUNTIME_KEYS[kind].filter(
    (k) => !(k in entries) && !optional.has(k)
  );
  if (unknown.length)
    warnOnce(
      `runtime:${kind}:unknown:${unknown.join(',')}`,
      `runtime 未知键(后端已加而前端未同步?): kind=${kind} unknown=${unknown.join(',')}`
    );
  if (missing.length)
    warnOnce(
      `runtime:${kind}:missing:${missing.join(',')}`,
      `runtime 缺必键(后端已删或采样缺项?): kind=${kind} missing=${missing.join(',')}`
    );
}

/** 快照项公开投影对账: 字段集应与后端 to_public_dict 白名单逐字一致 */
export function checkTaskItem(item: BgTaskItem): void {
  const allowed = new Set<string>(TASK_ITEM_KEYS);
  const unknown = Object.keys(item).filter((k) => !allowed.has(k));
  const missing = TASK_ITEM_KEYS.filter((k) => !(k in item));
  if (unknown.length)
    warnOnce(
      `item:unknown:${item.kind}:${unknown.join(',')}`,
      `快照项未知字段(后端新增而前端未同步?): kind=${item.kind} unknown=${unknown.join(',')}`
    );
  if (missing.length)
    warnOnce(
      `item:missing:${item.kind}:${missing.join(',')}`,
      `快照项缺字段(后端已删或投影变更?): kind=${item.kind} missing=${missing.join(',')}`
    );
  for (const slot of ['label', 'result'] as const) {
    const value = item[slot];
    if (value != null && !isEntries(value))
      warnOnce(
        `item:${slot}:shape:${item.kind}`,
        `快照项 ${slot} 非条目表: kind=${item.kind} type=${typeof value}`
      );
  }
}
