// 2026-11-18 商量 - 新建 question dock 状态管理(对齐 useAuthorization: 读 store 快照→归一→fire-and-forget 调 API→清快照)
// 2026-11-18 商量 - 三堂会审整改: 自定义输入框内按键不再触发面板快捷键; 自定义答案单选替换多选追加(防 radio 双值歧义); 新增 canSubmit 空答案守卫
// 2026-11-18 商量 - 新增倒计时: 读快照 backendTimeout 每秒递减纯展示(到点清窗由后端 question_resolved 收口, 单一权威源)
// 2026-11-19 小欧 - multiple→single 语义反转: 自定义答案追加判据/选中切换逻辑同步(single 默认true单选) — 小欧-2026-11-19
// 2026-11-19 小欧 - single 缺省判据统一: 仅明确 false 才追加自定义答案, 与选中逻辑(single!==false)同口径 — 小欧-2026-11-19
// 2026-12-08 小欧 - 到期捞已选: 倒计时归零且 canSubmit 时自动提交已勾选(每题一次); 后端实际等待=展示倒计时+QUESTION_SUBMIT_GRACE, 提交落正常作答路径 — 小欧-2026-12-08
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';

import { chatStreamStore } from '@/features/chat/streams/chatStreamStore';
import { useChatStreamSession } from '@/features/chat/streams/useChatStreamSession';
import { useCountdown } from '@/hooks/useCountdown';
import { ErrorType, handleError } from '@/services/error/handler';
import { taskControlApi } from '@/services/api/task.api';
import type { QuestionItem } from '@/types/chat';

export interface QuestionRequest {
  questionId: string;
  questions: QuestionItem[];
  backendTimeout?: number; // 2026-11-18 商量: 后端问询窗口秒数(已由 sseParser assignTimeout 归一), dock 倒计时
}

interface CustomState {
  on: boolean;
  text: string;
}

interface DockState {
  tab: number;
  answers: Record<number, string[]>;
  customs: Record<number, CustomState>;
  minimized: boolean;
}

const EMPTY_STATE: DockState = {
  tab: 0,
  answers: {},
  customs: {},
  minimized: false,
};

/** question 阻塞问答面板控制器 — 与 useAuthorization 同构的数据流 */
export function useQuestionDock(sessionId: string | null) {
  const { pendingQuestion } = useChatStreamSession(sessionId);
  const [request, setRequest] = useState<QuestionRequest | null>(null);
  const [state, setState] = useState<DockState>(EMPTY_STATE);
  const submittingRef = useRef(false);
  // 2026-11-18 商量 - 换题重置改为 ref 门控: 原写法在 setRequest 的更新函数内调 setState,
  //   更新函数须为纯函数(严格模式下会被调用两次 → 重置执行两次); 用 ref 记录已见 id 后同一处只做一件事
  const lastQuestionIdRef = useRef<string | null>(null);
  // 2026-12-08 小欧 - 自动提交去重标记(按 questionId): 保证每题倒计时归零只自动提交一次
  const autoSubmittedRef = useRef<string | null>(null);

  // 快照 → 请求态(同 id 去重, 新问询重置分页/答案/自定义)
  useEffect(() => {
    const id = pendingQuestion?.question_id ?? null;
    if (!id) {
      lastQuestionIdRef.current = null;
      autoSubmittedRef.current = null;
      setRequest(null);
      return;
    }
    if (lastQuestionIdRef.current === id) return;
    lastQuestionIdRef.current = id;
    autoSubmittedRef.current = null;
    setState(EMPTY_STATE);
    setRequest({
      questionId: id,
      questions: pendingQuestion?.questions || [],
      backendTimeout:
        typeof pendingQuestion?.backend_timeout === 'number'
          ? pendingQuestion.backend_timeout
          : undefined,
    });
  }, [pendingQuestion]);

  // 2026-11-18 商量 - 倒计时: 空选择到点仍由后端 question_resolved(expired) 收口清窗(单一权威源);
  //   2026-12-08 小欧 - 已勾选则由下方 effect 在归零时自动提交已选, 后端 grace 窗口兜底
  const countdown = useCountdown(
    request?.backendTimeout ?? 0,
    request?.questionId
  );

  const questions = request?.questions ?? [];
  const total = questions.length;
  const tab = Math.min(state.tab, Math.max(total - 1, 0));
  const current = questions[tab];
  const selected = useMemo(
    () => state.answers[tab] ?? [],
    [state.answers, tab]
  );
  const custom = useMemo(
    () => state.customs[tab] ?? { on: false, text: '' },
    [state.customs, tab]
  );

  const close = useCallback(() => {
    const qid = request?.questionId;
    setRequest(null);
    setState(EMPTY_STATE);
    submittingRef.current = false;
    // 2026-11-18 商量 - 按 id 收口: 旧问询的关闭回调可能晚于新问询到达, 无守卫会把新问题一起清掉(用户视角"问题自己消失")
    if (sessionId && qid) chatStreamStore.acknowledgeQuestion(sessionId, qid);
  }, [sessionId, request?.questionId]);

  // 2026-11-18 商量 - 可提交判据: 任一题已有选中项或已填自定义答案(空提交无合法含义, "取消"才是放弃)
  const canSubmit = useMemo(() => {
    if (!request) return false;
    return request.questions.some((_, i) => {
      if ((state.answers[i]?.length ?? 0) > 0) return true;
      const c = state.customs[i];
      return Boolean(c?.on && c.text.trim());
    });
  }, [request, state.answers, state.customs]);

  const submit = useCallback(() => {
    if (!request || submittingRef.current || !canSubmit) return;
    submittingRef.current = true;
    const answers = request.questions.map((q, i) => {
      const values = [...(state.answers[i] ?? [])];
      const c = state.customs[i];
      const text = c?.text?.trim();
      if (c?.on && text) {
        // 2026-11-18 商量 - 自定义答案: 多选追加为额外项, 单选替换(与 opencode radio 语义一致, 防双值歧义)
        if (q.single === false) values.push(text);
        else return [text];
      }
      return values;
    });
    void taskControlApi
      .answerQuestion(request.questionId, answers)
      .then((res) => {
        if (
          !res?.success &&
          (res as { code?: string })?.code !== 'question_stale'
        ) {
          handleError({
            message: res?.message || '提交回答失败',
            error_type: ErrorType.WARNING,
          });
        }
        close();
      })
      .catch((e) => {
        handleError({
          message: e?.message || '提交回答失败',
          error_type: ErrorType.WARNING,
        });
        submittingRef.current = false;
      });
  }, [request, state.answers, state.customs, canSubmit, close]);

  // 2026-12-08 小欧 - 倒计时归零自动提交已勾选(仅 canSubmit): 后端实际等待=展示倒计时+QUESTION_SUBMIT_GRACE,
  //   前端归零提交落在后端正常作答路径(部分作答→warning+推断), 不再被 expired 全量兜底覆盖; 每题仅自动提交一次
  useEffect(() => {
    if (!request || !canSubmit) return;
    if ((request.backendTimeout ?? 0) <= 0) return;
    if (countdown > 0) return;
    if (autoSubmittedRef.current === request.questionId) return;
    autoSubmittedRef.current = request.questionId;
    submit();
  }, [request, canSubmit, countdown, submit]);

  const cancel = useCallback(() => {
    if (!request || submittingRef.current) return;
    submittingRef.current = true;
    void taskControlApi
      .answerQuestion(request.questionId, [], true)
      .catch((e) => {
        handleError({
          message: e?.message || '取消回答失败',
          error_type: ErrorType.WARNING,
        });
      })
      .finally(() => {
        close();
      });
  }, [request, close]);

  const selectOption = useCallback(
    (label: string) => {
      setState((prev) => {
        const old = prev.answers[tab] ?? [];
        const single = current?.single !== false;
        const next = single
          ? [label]
          : old.includes(label)
            ? old.filter((x) => x !== label)
            : [...old, label];
        return { ...prev, answers: { ...prev.answers, [tab]: next } };
      });
    },
    [tab, current]
  );

  const toggleCustom = useCallback(() => {
    setState((prev) => {
      const c = prev.customs[tab] ?? { on: false, text: '' };
      return {
        ...prev,
        customs: { ...prev.customs, [tab]: { ...c, on: !c.on } },
      };
    });
  }, [tab]);

  const setCustomText = useCallback(
    (text: string) => {
      setState((prev) => {
        const c = prev.customs[tab] ?? { on: false, text: '' };
        return {
          ...prev,
          customs: { ...prev.customs, [tab]: { ...c, text } },
        };
      });
    },
    [tab]
  );

  const goTab = useCallback(
    (index: number) => {
      if (index >= 0 && index < total)
        setState((prev) => ({ ...prev, tab: index }));
    },
    [total]
  );

  const next = useCallback(() => {
    if (tab < total - 1) goTab(tab + 1);
    else submit();
  }, [tab, total, goTab, submit]);

  const prev = useCallback(() => {
    if (tab > 0) goTab(tab - 1);
  }, [tab, goTab]);

  const toggleMinimize = useCallback(() => {
    setState((s) => ({ ...s, minimized: !s.minimized }));
  }, []);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLDivElement>) => {
      if (!current) return;
      // 2026-11-18 商量 - 自定义输入框内的按键不触发面板快捷键(防数字选中/方向键切题/Escape误取消)
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'TEXTAREA' || tag === 'INPUT') return;
      if (e.key === 'Escape') {
        e.preventDefault();
        cancel();
        return;
      }
      if (e.ctrlKey && e.key === 'Enter') {
        e.preventDefault();
        submit();
        return;
      }
      if (e.altKey && e.key === 'ArrowLeft') {
        e.preventDefault();
        prev();
        return;
      }
      if (/^[1-9]$/.test(e.key)) {
        const idx = Number(e.key) - 1;
        const opt = current.options?.[idx];
        if (opt) {
          e.preventDefault();
          selectOption(opt.label);
        }
        return;
      }
      if (e.key === 'ArrowRight' && tab < total - 1) {
        e.preventDefault();
        goTab(tab + 1);
      } else if (e.key === 'ArrowLeft' && tab > 0) {
        e.preventDefault();
        goTab(tab - 1);
      }
    },
    [current, cancel, submit, prev, goTab, tab, total, selectOption]
  );

  return useMemo(
    () => ({
      request,
      total,
      tab,
      current,
      selected,
      custom,
      minimized: state.minimized,
      selectOption,
      toggleCustom,
      setCustomText,
      goTab,
      next,
      prev,
      submit,
      cancel,
      toggleMinimize,
      handleKeyDown,
      canSubmit,
      countdown,
    }),
    [
      request,
      total,
      tab,
      current,
      selected,
      custom,
      state.minimized,
      selectOption,
      toggleCustom,
      setCustomText,
      goTab,
      next,
      prev,
      submit,
      cancel,
      toggleMinimize,
      handleKeyDown,
      canSubmit,
      countdown,
    ]
  );
}

export type QuestionDockController = ReturnType<typeof useQuestionDock>;
