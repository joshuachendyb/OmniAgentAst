// 编辑历史: 2026-12-12 小欧 - 新建: 推理档位四值表单一真源, 供设置页参数预设与聊天悬浮卡兜底共用(与后端 app/constants.REASONING_EFFORTS 同值), 收敛原两处字面量手写 — 小欧-2026-12-12

/** 全局兜底推理档位: default 为缺省哨兵(不发送字段), low/medium/high 为核心值; 少数派真值只走模型级 param_options(与后端 app/constants.REASONING_EFFORTS 同值) — 小欧-2026-12-12 */
export const REASONING_EFFORTS: string[] = ['default', 'low', 'medium', 'high'];
