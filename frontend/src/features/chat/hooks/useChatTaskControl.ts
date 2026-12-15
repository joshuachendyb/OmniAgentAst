// 编辑历史: 2026-08-26 小欧 - 参与改造: 任务取消/暂停控制对齐final_cancel事件
// 编辑历史: 2026-08-27 小欧 - 三堂会审修复: 删内层finally/抽callCancelApi/waitForCancelOrTimeout/resetUiFlags编排
// 编辑历史: 2026-08-28 小强 - hooks修复#15: waitForCancelOrTimeout加5s超时兜底Promise.race, 防永久挂起
// 编辑历史: 2026-09-09 小欧 - 会话页console日志治理(北京老陈指示「与后端消息不匹配的必须一致起来」): 3 处「cancelled 事件」文案
//   对齐后端现行取消终态契约 type=final+outcome=cancelled(waitForCancelEvent 2处 + handleCancel 1处)——取消事件已不存在,
//   取消收尾单一由 final+outcome=cancelled 承担(sseParser 4.4.1 所述), 日志反映系统实际 — 小欧-2026-09-09
// 编辑历史: 2026-09-15 20:13:04 小欧 - 注释清理: 去除取消链路遗留代号, 改描述性术语(与commit b79b79b清理口径一致) — 小欧-2026-09-15 20:13:04
// 编辑历史: 2026-09-29 21:37:55 小欧 - [63] 5.14: 取消链路收口 chatStreamStore.stop(内部 cancel 确认终态 +
//   STOP_RACE 回读权威终态 + clearCompleted 释放); callCancelApi 与 Options.functions.disconnect 整删
//   (前者唯一调用点已迁, 后者为 useSSE 遗留死代码); 倒计时清理保留(本 hook 的 UI 计时器) — 小欧-2026-09-29 21:37:55
// 编辑历史: 2026-09-30 14:30 小欧 - 删 hasReceivedCancelEventRef 入参与 deps（handleCancel 函数体零引用，useSSE 时代残留）
// 编辑历史: 2026-10-30 小欧 - P2(体验, 纯展示层零后端改动): 暂停为轮边界挂起语义(本轮LLM完成后才真正挂起),
//   showTaskResultMessage('pause') 提示补齐排队说明「当前步骤完成后生效」, 避免"已暂停但内容仍在流式输出"体感困惑 — 小欧-2026-10-30
// 编辑历史: 2026-10-30 小欧 - 取消链路批量格式化顺带换行(按项目 prettier 重排长条件与对象字面量), 零逻辑改动 — 小欧-2026-10-30

// 编辑历史: 2026-11-06 小欧 - waitTimerRef 类型改 ReturnType<typeof setInterval> | null(同 useChatState
//   修复, @types/node@20 的 Timeout 覆盖 DOM number) — 小欧-2026-11-06
// 编辑历史: 2026-11-19 小欧 - handleTogglePause 加弹窗等待拦截: 命令式读 Store pending(HITL/question)时禁止暂停,
//   与 SubmitActions 置灰共用 hasPendingInteraction 单一真源, UI 绕过也拦得住 — 小欧-2026-11-19
// 编辑历史: 2026-11-19 小欧 - 暂停即时提示改本地文案「正在暂停…当前步骤输出完成后生效」(轮边界挂起语义),
//   不再用后端 result.message, 不接返回值 — 小欧-2026-11-19
// 编辑历史: 2026-12-16 小欧 - 取消提示收口(北京老陈定案): 删点击瞬间「正在取消任务...」info 叠弹, 只保留 stop 结果提示(成功/失败各一条) — 小欧-2026-12-16

/**
 * useChatTaskControl Hook - 任务取消与暂停控制
 *
 * 功能：
 * - handleCancel: 取消正在执行的任务
 * - handleTogglePause: 暂停/继续任务执行
 * - waitForCancelEvent: 等待取消事件的内部辅助函数
 *
 * 设计说明：
 * - 专门处理任务控制逻辑
 * - 依赖 chatStreaming 提供的 serverTaskId 和 disconnect
 * - 依赖 chatState 提供的状态 setters 和 refs
 *
 * @author 小强
 * @version 1.0.0
 * @since 2026-04-22
 */

import { useCallback } from 'react';
import { taskControlApi } from '../../../services/api/task.api';
import {
  chatStreamStore,
  hasPendingInteraction,
} from '@/features/chat/streams/chatStreamStore';
import {
  showTaskControlInfo,
  showTaskResultMessage,
  showTaskControlMessage,
  showNoActiveTaskWarning,
} from '../../../utils/chatMessages';
import { handleError } from '@/services/error/handler';

// ============================================================================
// 类型定义
// ============================================================================

/**
 * useChatTaskControl 配置参数
 *
 * 【优化】方案1：参数分组
 * - 将10个扁平参数改为4个分组参数
 * - setters: 状态设置函数
 * - states: 状态值
 * - refs: Ref引用
 * - functions: 函数
 */
export interface UseChatTaskControlOptions {
  // 状态设置函数
  setters: {
    setLoading: (v: boolean) => void;
    setIsPaused: (v: boolean) => void;
    setIsReceiving: (v: boolean) => void;
  };

  // 状态值
  states: {
    isPaused: boolean;
    sessionId: string | null;
    serverTaskId: string | null;
  };

  // Refs
  refs: {
    cancelInProgressRef: React.MutableRefObject<boolean>;
    // 2026-09-30 小欧 - 删 hasReceivedCancelEventRef 入参：handleCancel 函数体零引用（useSSE 时代残留）。
    //   它在 useChatCallbacks/useChatStreaming 仍真实使用，故只删本 hook 的接收，不动上游 ref 定义。
    waitTimerRef: React.MutableRefObject<ReturnType<typeof setInterval> | null>;
    isPausedRef: React.MutableRefObject<boolean>;
  };
  // [63] 5.14：原 functions.disconnect 组随 useSSE 退场整删——停止任务唯一入口是 chatStreamStore.stop()
}

/**
 * useChatTaskControl Hook返回值
 */
export interface UseChatTaskControlReturn {
  handleCancel: () => Promise<void>;
  handleTogglePause: () => Promise<void>;
}

// ============================================================================
// Hook实现
// ============================================================================

/**
 * useChatTaskControl - 任务取消与暂停控制
 *
 * 迁移自：NewChatContainer.tsx 中的 handleCancel 和 handleTogglePause 函数
 * - waitForCancelEvent: 等待取消事件的内部辅助函数
 * - handleCancel: 取消正在执行的任务
 * - handleTogglePause: 暂停/继续任务执行
 *
 * @param options - 配置参数
 * @returns 任务控制函数
 */
export const useChatTaskControl = (
  options: UseChatTaskControlOptions
): UseChatTaskControlReturn => {
  // 【优化】方案1参数分组解构
  // [63] 5.14：functions 组整删（disconnect 为 useSSE 遗留死代码）
  const { setters, states, refs } = options;
  const { setLoading, setIsPaused, setIsReceiving } = setters;
  const { isPaused, sessionId, serverTaskId } = states;
  const { cancelInProgressRef, waitTimerRef, isPausedRef } = refs;

  // =========================================================================
  // 任务控制函数
  // =========================================================================

  // 2026-08-27 小欧 三堂会审: 抽出小函数, 主函数仅编排(行为等价)
  const resetUiFlags = useCallback((): void => {
    setLoading(false);
    setIsPaused(false);
    if (setIsReceiving) setIsReceiving(false);
  }, [setLoading, setIsPaused, setIsReceiving]);

  /**
   * handleCancel - 取消正在执行的任务
   *
   * [63] 5.14 v1.29：取消链路收口 chatStreamStore.stop——内部 taskControlApi.cancel 确认终态、
   *   STOP_RACE（不存在/已结束 → success:false）回读权威终态并 clearCompleted 释放，见 5.4 stop 实现
   *
   * 功能：
   * 1. 防重复点击检查
   * 2. stop() 取消并确认终态（方案A 返回文案）
   * 3. 停倒计时
   * 4. 更新UI状态
   */
  // 2026-09-15 小欧 v1.3: 删强断连病根+取消失败复位点唯一化
  // 取消确认由 chatStreamStore.stop 内部回读权威终态承载，前端不再主动断连
  const handleCancel = useCallback(async () => {
    // 【防重复点击】如果正在取消中，忽略后续点击
    if (cancelInProgressRef.current) {
      return;
    }
    cancelInProgressRef.current = true;

    const taskIdToCancel = serverTaskId;

    try {
      if (taskIdToCancel) {
        try {
          // ✅【方案1】立即更新UI状态，给用户即时反馈（不再弹「正在取消」info，结果由 stop 返回后单条呈现）
          resetUiFlags();

          // [63] 5.14 v1.29：停止任务收口 chatStreamStore.stop——内部 taskControlApi.cancel 确认终态，
          //   STOP_RACE（不存在/已结束 → success:false）回读权威终态并 clearCompleted 释放，
          //   不报错不重试（4.6.2 红线 + 5.6 STOP_RACE 条）；返回 {success,message}（方案A）
          const result = await chatStreamStore.stop(sessionId ?? '');

          // ✅ 停止所有进行中的倒计时（本 hook 的 UI 计时器，与流资源无关，保留）
          if (waitTimerRef.current) {
            clearInterval(waitTimerRef.current);
            waitTimerRef.current = null;
          }

          // 显示后端返回的具体消息（方案A：stop 返回值直供后端/回读文案）
          showTaskResultMessage('cancel', result.message);
        } catch (error) {
          // 【增强错误处理】区分错误类型并给出明确提示
          let errorMessage = '取消请求失败';
          if (error instanceof Error) {
            if (
              error.message.includes('timeout') ||
              error.message.includes('超时')
            ) {
              errorMessage = '取消请求超时，任务可能仍在运行';
            } else if (
              error.message.includes('Failed to fetch') ||
              error.message.includes('Network')
            ) {
              errorMessage = '网络连接失败，请刷新页面重试';
            } else {
              errorMessage = error.message;
            }
          }

          showTaskControlMessage('cancel', false, errorMessage);

          // ✅ 即使出错也要确保UI状态更新
          resetUiFlags();

          // 取消失败/无取消终态帧路径兜底：显式复位闸，防取消闸永锁
          cancelInProgressRef.current = false;
        }
      } else {
        // 【问题4修复】即使没有taskId，也要更新UI状态
        resetUiFlags();

        // 无taskId路径兜底：显式复位闸，防取消闸永锁
        cancelInProgressRef.current = false;

        // 显示提示
        showTaskResultMessage('cancel', '任务尚未开始或已结束，请求已取消');
      }
    } finally {
      // 复位点唯一化：finally不再无条件复位（成功取消路径由取消终态帧 isCancelEvent 分支复位）
      // 仅保留兜底：若 try/catch 都未复位（极端异常），finally 兜底防永久锁死
      if (cancelInProgressRef.current) {
        cancelInProgressRef.current = false;
      }
    }
  }, [
    serverTaskId,
    sessionId,
    resetUiFlags,
    waitTimerRef,
    cancelInProgressRef,
  ]);

  /**
   * handleTogglePause - 暂停/继续任务执行
   *
   * 功能：
   * 1. 检查是否有活跃任务
   * 2. 根据当前暂停状态调用 pause 或 resume API
   * 3. 更新本地暂停状态
   */
  const handleTogglePause = useCallback(async () => {
    if (!serverTaskId) {
      showNoActiveTaskWarning();
      return;
    }
    // 2026-11-19 小欧 - 弹窗等待(HITL授权/question问询)时禁止暂停: agent 正挂起等用户交互,
    //   再点暂停会与之叠加(用户答完 interact 后任务在下一轮卡在等恢复)。命令式读 Store 权威快照, UI 绕过也拦得住。
    if (
      !isPaused &&
      hasPendingInteraction(chatStreamStore.getSnapshot(sessionId ?? ''))
    ) {
      showTaskControlInfo('请先处理当前的确认/提问, 完成后再暂停任务');
      return;
    }

    try {
      if (!isPaused) {
        // 暂停：发送暂停请求(2026-11-19 小欧: 提示改本地文案"正在暂停", 不再用后端 result.message, 不接返回值)
        await taskControlApi.pause(
          serverTaskId ?? undefined,
          sessionId ?? undefined
        );

        // 更新前端暂停状态
        setIsPaused(true);
        isPausedRef.current = true;

        // 2026-11-19 小欧 P2 体验整改: 暂停=轮边界挂起(本轮 LLM 输出完后才真停), 即时提示明确"正在暂停→完成后生效",
        //   与按钮图标(此时变▶)共同表达"暂停请求已受理、即将生效", 避免用户以为内容该立刻停 — 小欧-2026-11-19
        showTaskResultMessage('pause', '正在暂停…当前步骤输出完成后生效');
      } else {
        // 继续：发送恢复请求
        const result = await taskControlApi.resume(
          serverTaskId ?? undefined,
          sessionId ?? undefined
        );

        // 更新前端暂停状态
        setIsPaused(false);
        isPausedRef.current = false;

        // 显示后端返回的具体消息
        showTaskResultMessage('resume', result.message);
      }
    } catch (error) {
      // 使用统一错误处理中心 - 任务控制失败
      handleError(error, { source: 'api' });
    }
  }, [serverTaskId, sessionId, isPaused, isPausedRef, setIsPaused]);

  return {
    handleCancel,
    handleTogglePause,
  };
};
