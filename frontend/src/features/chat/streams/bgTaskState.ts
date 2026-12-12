// 编辑历史: 2026-12-12 小欧 - 新建: 后台任务状态→语义色/文案单一真源(供胶囊图标/浮层/工具行点共用), 收敛原三处各自编码; paused 纳入统一映射(已暂停/neutral 灰, 不再按运行中或原样上屏) — 小欧-2026-12-12
import { TONE_COLOR, type Tone } from '@/utils/tone';

/** 状态→tone 唯一映射: failed→error/completed→ok/stale→alert/paused 与 cancelled→neutral/running 与 started→info; stale 优先于运行态 — 小欧-2026-12-12 */
export function bgTaskTone(state: string, stale?: boolean): Tone {
  if (state === 'paused') return 'neutral'; // 已暂停优先: 暂停无心跳, 不因 stale 误报失联色(与 isEffectiveStale 同口径)
  if (stale) return 'alert';
  switch (state) {
    case 'failed':
      return 'error';
    case 'completed':
      return 'ok';
    case 'paused':
    case 'cancelled':
      return 'neutral';
    case 'running':
    case 'started':
      return 'info';
    default:
      return 'neutral';
  }
}

/** 状态→颜色唯一口径(经 tone 单源): 三个消费面同状态恒同色 — 小欧-2026-12-12 */
export function bgTaskColor(state: string, stale?: boolean): string {
  return TONE_COLOR[bgTaskTone(state, stale)];
}

/** 状态→文案唯一映射(running 的命令/代理分化由消费方按 kind 保留): paused=已暂停, 未知态不臆造文案 — 小欧-2026-12-12 */
export const BG_STATE_LABEL: Record<string, string> = {
  running: '后台运行中',
  paused: '已暂停',
  completed: '已完成',
  failed: '已失败',
  cancelled: '已取消',
};
