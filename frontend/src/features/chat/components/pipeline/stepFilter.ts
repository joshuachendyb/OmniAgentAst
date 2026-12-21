// 编辑历史: 2026-08-26 小欧 - 8.4/8.10 实施: 权威过滤业务内容步骤, meta/统计类归信息条(4.4.4)
// 编辑历史: 2026-08-27 小欧 - 三堂会审修复: META_STEP_TYPES补入cancelled(6)/取消thought-start特判统一二分(7)
// 编辑历史: 2026-08-27 小欧 - 三堂会审8.6: ExecutionStep导入改从types/execution(断类型环)
// 编辑历史: 2026-09-07 小欧 - 4.4.1旧case清零: 删META_STEP_TYPES的cancelled条目(取消收尾单一由final+cancelled承担)
// 编辑历史: 2026-09-28 小欧 - 活跃任务注入(设计文档[76] 6.13): META_STEP_TYPES加merged — 小欧-2026-09-28
// 编辑历史: 2026-10-11 08:59:04 小欧 - 北京老陈令「拒绝事件同时上 taskInfo 事件列表」: META_STEP_TYPES 补 'rejected'(meta/业务分流归位, 非新增事件类型; rejected 本就在 ProcessEvent['kind'] 且由后端 rejected 帧驱动), 防 pipeline 把 rejected 当业务步渲染致与 deniedTools 点名条同帧双绘 — 小欧-2026-10-11
// 编辑历史: 2026-10-11 08:59:04 小欧 - 北京老陈令「拒绝事件同时上 taskInfo 事件列表」: META_STEP_TYPES 补 'rejected'(meta/业务分流归位, 非新增事件类型; rejected 本就在 ProcessEvent['kind'] 且由后端 rejected 帧驱动), 防 pipeline 把 rejected 当业务步渲染致与 deniedTools 点名条同帧双绘 — 小欧-2026-10-11
// 编辑历史: 2026-11-18 商量 - META_STEP_TYPES 补 question_required/question_resolved: 原进业务流水线但无渲染分支(零产出), hasSteps 误判致查看区空白 — 商量-2026-11-18
// 编辑历史: 2026-11-19 小欧 - question_required/resolved 合并为 interact, META_STEP_TYPES 同步(否则又踩查看区空白) — 小欧-2026-11-19
// 编辑历史: 2026-12-21 小欧 - 新增 canonicalSteps: live 域 preview 配对剔除唯一派生(统计/历史域 canonical-only) — 小欧-2026-12-21
/**
 * pipeline 分流工具
 *
 * 【小欧 2026-08-26 8.4/8.10】4.4.4 权威过滤：查看区只渲染业务内容步骤
 * chunk/thought/action/observation/final/error；meta 小事件(start/paused/resumed/
 * retrying/question/notice)与统计类(usage/stats/final_stats/history_context/
 * truncated/startinfo)归任务信息条。thought-start 是 ThinkingStream 的起始信号标记，
 * 保留在业务流。
 *
 * @author 小欧
 * @date 2026-08-26
 */

import type { ExecutionStep } from '../../../../types/execution';

export const META_STEP_TYPES = [
  'start',
  'startinfo',
  'paused',
  'resumed',
  'retrying',
  'notice', // 2026-10-25 小欧: 通知信封(事前/事后统一), meta 类 — 不进业务流水线
  'merged', // 2026-09-28 小欧: 注入应答, meta 类不进业务流水线
  'usage',
  'stats',
  'final_stats',
  'history_context', // 2026-10-04 小欧: 原 context_overview, 改名(与后端帧类型同步)
  'truncated',
  // 2026-10-11 小欧 北京老陈令(拒绝事件同时上 taskInfo 事件列表): rejected 入 meta 类。
  //   改前不在此列 → isBusinessStep 返回 true, rejected 帧会被 pipeline 当业务步渲染,
  //   与既有 onRejected→deniedTools 点名条链路**同帧双绘**。归 meta 后业务流分流掉,
  //   只由 useTaskInfo 派生进事件列表, pipeline 侧点名条显示不变(仍走 deniedTools)。
  'rejected',
  // 2026-11-18 商量: question 成对事件为用户可见态由 QuestionDock 浮层承担, 不进业务流水线
  // 2026-11-19 小欧: 合并为通用 interact(question 等), 同样由浮层承担, 不进业务流水线
  'interact',
] as const;

export const isBusinessStep = (s: ExecutionStep): boolean =>
  !(META_STEP_TYPES as readonly string[]).includes(s.type);

export interface SplitResult {
  /** 查看区流水线输入：业务步骤 + thought-start 标记，按到达顺序 */
  business: ExecutionStep[];
  /** 任务信息条输入：全部 meta 步骤 */
  meta: ExecutionStep[];
}

export const splitSteps = (steps: ExecutionStep[]): SplitResult => {
  const business: ExecutionStep[] = [];
  const meta: ExecutionStep[] = [];
  for (const s of steps) {
    // 2026-08-27 小欧 三堂会审: 取消thought-start特判, 统一按业务/元步骤二分
    if (isBusinessStep(s)) business.push(s);
    else meta.push(s);
  }
  return { business, meta };
};

/**
 * live→history 域规范化: 同 step 既有 preview 又有 canonical 时剔 preview;
 * 全拒轮只有 preview(无 canonical) 时保留(被拒工具唯一行证据); step 缺失不误剔.
 * preview 属 live 显示域(齿轮先行), 步数/统计语义只能消费 canonical 集 — 小欧-2026-12-21
 */
export const canonicalSteps = (steps: ExecutionStep[]): ExecutionStep[] => {
  const canonicalStepNos = new Set(
    steps
      .filter((s) => s.type === 'action' && !s.preview && s.step != null)
      .map((s) => s.step)
  );
  return steps.filter(
    (s) =>
      !(
        s.type === 'action' &&
        s.preview === true &&
        s.step != null &&
        canonicalStepNos.has(s.step)
      )
  );
};
