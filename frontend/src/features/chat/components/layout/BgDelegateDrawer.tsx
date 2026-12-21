// 编辑历史:
// 2026-12-21 小欧 - 新建: delegate 三级详细过程右侧弹窗(500宽, 北京老陈定案): 打开拉全量落库steps存量渲染(每轮text正文+toolcall+执行content简化渲染), 心跳latest_step步号增长时重拉补齐(缺口同覆盖), 终态小结钉顶; 不渲染params大对象/回显全量/data-result(简化铁律) — 小欧-2026-12-21
// 2026-12-21 小欧 - 三堂会审整改: P1改复用既有executionApi.getTaskSteps(端点直返形状, 删自造信封封装); P2实时触发改游标步数增长(含轮内新步); P3拉取序号守卫防并发回滚 — 小欧-2026-12-21
// 2026-12-21 小欧 - 第8章差异整改: 终态结论去重(钉顶小结在场时列内final卡不重复, 错误类型并入钉顶块) — 小欧-2026-12-21
// 2026-12-21 小欧 - 全链三堂会审整改: 首拉在飞不消费水位(loadedTick完成后重算)、切任务清头部总数, 消漏步窗口与旧值闪现 — 小欧-2026-12-21
/**
 * BgDelegateDrawer - delegate 三级信息弹窗(右侧500宽): 点击图标(有ref时)或浮层「详细过程」按钮打开。
 *
 * 数据: 打开拉 GET /chat/execution/task/{ref.id}/steps 存量(经既有 executionApi.getTaskSteps);
 * 运行期随 store 游标步数(tertiaryStepCount)增长时重拉补齐(不逐拍追加拼装, 缺口一次盖齐)。
 * 渲染简化: 每步一卡(步号+类型标), thought取thought/reasoning正文折叠, action只显工具名+目标,
 * observation显执行content句面, rejected显拦截文案, final结论高亮; 非业务步(start/stats/
 * history_context/final_stats等)不入列表, final_stats收尾提炼一行统计。
 *
 * @author 小欧
 * @date 2026-12-21
 */
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Drawer, Spin } from 'antd';

import { FoldableValue } from '@/components/Layout/PillCard';
import {
  BG_TERMINAL,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore';
import { entryValue } from '@/features/chat/streams/bgTaskState';
import { executionApi, type ExecutionStep } from '@/services/api/task.api';
import {
  Colors,
  FontFamily,
  FontSize,
  FontWeight,
  Radius,
  Spacing,
  getStepLabel,
} from '@/utils/stepStyles';

/** 不入列表的步类型(落库但非业务过程): final_stats 单独提炼统计尾行 */
const SKIP_TYPES = new Set([
  'start',
  'startinfo',
  'stats',
  'history_context',
  'authorization_required',
  'truncated',
  'final_stats',
]);

const strOf = (step: ExecutionStep, key: string): string => {
  const v = step[key];
  return typeof v === 'string' ? v : '';
};

const StepText: React.FC<{ text: string; tone?: string }> = ({
  text,
  tone,
}) => (
  <div
    style={{
      fontSize: FontSize.SECONDARY,
      lineHeight: 1.6,
      color: tone ?? Colors.TEXT.PRIMARY,
      whiteSpace: 'pre-wrap',
      overflowWrap: 'anywhere',
    }}
  >
    <FoldableValue text={text} />
  </div>
);

/** 单步卡片: 步号+类型标头 + 类型化正文(简化渲染, 数据不截断仅折叠 — 小欧-2026-12-21) */
const StepCard: React.FC<{ step: ExecutionStep }> = ({ step }) => {
  const type = strOf(step, 'type');
  const stepNo = typeof step.step === 'number' ? step.step : null;
  let body: React.ReactNode = null;
  if (type === 'thought') {
    // 子步落库未做空白归一(主链落库前归一), 渲染端对齐: 连续空行收敛为一个空行 — 小欧-2026-12-21
    const text = (
      strOf(step, 'thought') ||
      strOf(step, 'reasoning') ||
      strOf(step, 'content')
    ).replace(/\n{3,}/g, '\n\n');
    body = text ? <StepText text={text} tone={Colors.TEXT.SECONDARY} /> : null;
  } else if (type === 'action') {
    const tools = Array.isArray(step.tools) ? step.tools : [];
    body = tools.length ? (
      <div style={{ fontSize: FontSize.SECONDARY, lineHeight: 1.6 }}>
        {tools.map((t, i) => {
          const tool =
            t != null && typeof t === 'object'
              ? (t as Record<string, unknown>)
              : {};
          const name = typeof tool.tool === 'string' ? tool.tool : '';
          const target = typeof tool.target === 'string' ? tool.target : '';
          return (
            <div key={i} style={{ overflowWrap: 'anywhere' }}>
              <span
                style={{
                  fontWeight: FontWeight.BOLD,
                  color: Colors.TEXT.STRONG,
                }}
              >
                {name}
              </span>
              {target ? (
                <span
                  style={{
                    marginLeft: Spacing.SM,
                    fontFamily: FontFamily.MONO,
                    color: Colors.TEXT.SECONDARY,
                  }}
                >
                  {target}
                </span>
              ) : null}
            </div>
          );
        })}
      </div>
    ) : null;
  } else if (type === 'observation') {
    // 执行content: content优先(一工具一句人话), 缺失回落 tool_result 各项的 content/result 文本 — 小欧-2026-12-21
    let text = strOf(step, 'content');
    if (!text && Array.isArray(step.tool_result)) {
      text = step.tool_result
        .map((r) => {
          if (r == null || typeof r !== 'object') return '';
          const o = r as Record<string, unknown>;
          return typeof o.content === 'string'
            ? o.content
            : typeof o.result === 'string'
              ? o.result
              : '';
        })
        .filter(Boolean)
        .join('\n');
    }
    body = text ? <StepText text={text} /> : null;
  } else if (type === 'rejected') {
    const name = strOf(step, 'tool_name');
    const text = strOf(step, 'content');
    body = (
      <div
        style={{
          fontSize: FontSize.SECONDARY,
          lineHeight: 1.6,
          color: Colors.WARNING,
        }}
      >
        {[name, text].filter(Boolean).join('：') || '已拒绝'}
      </div>
    );
  } else if (type === 'final') {
    const text = strOf(step, 'response') || strOf(step, 'content');
    const err = strOf(step, 'error_type');
    body = (
      <>
        {text ? <StepText text={text} /> : null}
        {err ? (
          <div
            style={{
              marginTop: Spacing.XS,
              fontSize: FontSize.SECONDARY,
              color: Colors.ERROR_TEXT,
            }}
          >
            错误类型：{err}
          </div>
        ) : null}
      </>
    );
  } else if (type === 'error') {
    const text = strOf(step, 'content') || strOf(step, 'error_message');
    body = text ? <StepText text={text} tone={Colors.ERROR_TEXT} /> : null;
  } else {
    const text = strOf(step, 'content');
    body = text ? <StepText text={text} /> : null;
  }
  if (body == null) return null;
  return (
    <div
      style={{
        padding: `${Spacing.SM}px 0`,
        borderBottom: `1px solid ${Colors.BORDER.LIGHT}`,
      }}
    >
      <div
        style={{
          display: 'flex',
          gap: Spacing.SM,
          alignItems: 'baseline',
          fontSize: FontSize.SECONDARY,
          color: Colors.TEXT.MUTED,
          marginBottom: Spacing.XS / 2,
        }}
      >
        <span style={{ fontVariantNumeric: 'tabular-nums' }}>
          {stepNo != null ? `#${stepNo}` : '—'}
        </span>
        <span>{getStepLabel(type)}</span>
      </div>
      {body}
    </div>
  );
};

interface BgDelegateDrawerProps {
  task: BgTaskView | null;
  /** 打开瞬间的 ref.id 快照(任务被保留窗清理后仍可按id拉存量) */
  refId: string | null;
  open: boolean;
  onClose: () => void;
}

export const BgDelegateDrawer: React.FC<BgDelegateDrawerProps> = ({
  task,
  refId,
  open,
  onClose,
}) => {
  const [steps, setSteps] = useState<ExecutionStep[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState('');
  const loadedRefIdRef = useRef<string | null>(null);
  const loadedMaxIndexRef = useRef(-1);
  const fetchSeqRef = useRef(0);
  const liveSeenCountRef = useRef(0);

  const totalRef = useRef(0);
  // 首拉完成计数: 首拉在飞时到达的心跳不消费水位(否则新步要等下一次计数变化), 完成后据此重算一次 — 小欧-2026-12-21
  const [loadedTick, setLoadedTick] = useState(0);
  /** 增量拉取: since 之后的行追加合并(按 step_index 去重守序), 断号与 total 不符时提示部分步骤未保存 — 小欧-2026-12-21 */
  const fetchSteps = useCallback(async (id: string): Promise<void> => {
    const seq = ++fetchSeqRef.current;
    setLoading(true);
    setLoadError('');
    try {
      // 复用既有 executionApi.getTaskSteps(端点直返{task_id,steps,count,total}, 非统一信封);
      // since_index 增量游标防止运行期全量重拉(O(n²)) — 小欧-2026-12-21
      const since =
        loadedRefIdRef.current === id ? loadedMaxIndexRef.current : -1;
      const res = await executionApi.getTaskSteps(
        id,
        since >= 0 ? since : undefined
      );
      if (seq !== fetchSeqRef.current) return;
      const incoming = (res.steps ?? []) as ExecutionStep[];
      totalRef.current =
        typeof res.total === 'number' ? res.total : incoming.length;
      setSteps((prev) => {
        const base = since >= 0 ? prev : [];
        const merged = [...base];
        const seen = new Set(
          merged.map((s) =>
            typeof s.step_index === 'number' ? s.step_index : -1
          )
        );
        for (const s of incoming) {
          const idx = typeof s.step_index === 'number' ? s.step_index : -1;
          if (idx >= 0 && seen.has(idx)) continue;
          if (idx >= 0) seen.add(idx);
          merged.push(s);
        }
        loadedMaxIndexRef.current = merged.reduce(
          (m, s) =>
            Math.max(m, typeof s.step_index === 'number' ? s.step_index : m),
          -1
        );
        return merged;
      });
      loadedRefIdRef.current = id;
      setLoadedTick((t) => t + 1);
    } catch (e) {
      if (seq !== fetchSeqRef.current) return;
      setLoadError(e instanceof Error ? e.message : String(e));
    } finally {
      if (seq === fetchSeqRef.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!open || !refId) return;
    if (loadedRefIdRef.current !== refId) {
      liveSeenCountRef.current = 0;
      loadedMaxIndexRef.current = -1;
      totalRef.current = 0; // 切任务先清总数, 防头部短暂显示上一任务的值
      void fetchSteps(refId);
    }
  }, [open, refId, fetchSteps]);

  // 实时补齐触发改游标步数增长(逐step递增, 轮内新步也可见): 首拉未完成不消费水位(loadedTick 完成后再比对),
  //   拉取中再增长由下个心跳再触发 — 小欧-2026-12-21
  const liveStepCount = task?.tertiaryStepCount;
  useEffect(() => {
    if (!open || !refId || liveStepCount == null) return;
    if (loadedRefIdRef.current !== refId) return;
    if (liveStepCount <= liveSeenCountRef.current) return;
    liveSeenCountRef.current = liveStepCount;
    void fetchSteps(refId);
  }, [open, refId, liveStepCount, loadedTick, fetchSteps]);

  const descRaw = task ? entryValue(task.label, 'description') : undefined;
  const titleText =
    typeof descRaw === 'string' && descRaw ? descRaw : '详细过程';
  const isTerminal = task ? BG_TERMINAL.has(task.state) : false;
  // 终态结论只显一处: 已钉顶小结时, 列内 final 卡不再重复(错误类型并入钉顶块) — 小欧-2026-12-21
  const pinnedSummary = task?.tertiaryFinalSummary;
  const finalErrorType = (() => {
    const f = steps.find((s) => strOf(s, 'type') === 'final');
    const e = f?.error_type;
    return typeof e === 'string' ? e : '';
  })();
  const visibleSteps = steps.filter(
    (s) =>
      !SKIP_TYPES.has(strOf(s, 'type')) &&
      !(pinnedSummary && strOf(s, 'type') === 'final')
  );
  const statsStep = steps.find((s) => strOf(s, 'type') === 'final_stats');
  const statsParts: string[] = [];
  if (statsStep) {
    const dur = statsStep.duration;
    if (typeof dur === 'number') statsParts.push(`耗时 ${dur}s`);
    if (typeof statsStep.llm_call_count === 'number')
      statsParts.push(`LLM ${statsStep.llm_call_count}轮`);
    if (typeof statsStep.retry_count === 'number' && statsStep.retry_count > 0)
      statsParts.push(`重试 ${statsStep.retry_count}`);
    if (typeof statsStep.step_count === 'number')
      statsParts.push(`步数 ${statsStep.step_count}`);
  }

  return (
    <Drawer
      placement="right"
      width={500}
      mask={false}
      zIndex={1100}
      open={open}
      onClose={onClose}
      title={titleText}
      styles={{ body: { padding: `${Spacing.LG}px ${Spacing.XL}px` } }}
    >
      <div
        style={{
          display: 'flex',
          gap: Spacing.SM,
          alignItems: 'center',
          fontSize: FontSize.SECONDARY,
          color: Colors.TEXT.SECONDARY,
          marginBottom: Spacing.SM,
        }}
      >
        <span>
          步数{' '}
          {steps.length > 0 ? steps.length : (task?.tertiaryStepCount ?? 0)}
          {totalRef.current > steps.length ? ` / ${totalRef.current}` : ''}
        </span>
        {totalRef.current > steps.length ? (
          <span style={{ color: Colors.WARNING }}>· 部分步骤未能加载</span>
        ) : null}
        {task ? <span>· {task.state}</span> : null}
        {task?.stale ? (
          <span style={{ color: Colors.WARNING }}>· 疑似失联</span>
        ) : null}
      </div>
      {pinnedSummary ? (
        <div
          style={{
            background: Colors.BG.SECONDARY,
            borderRadius: Radius.SM,
            padding: `${Spacing.SM}px ${Spacing.MD}px`,
            marginBottom: Spacing.MD,
            fontSize: FontSize.SECONDARY,
            lineHeight: 1.6,
            color: Colors.TEXT.STRONG,
            overflowWrap: 'anywhere',
          }}
        >
          <div
            style={{ color: Colors.TEXT.MUTED, marginBottom: Spacing.XS / 2 }}
          >
            终态小结
          </div>
          {pinnedSummary}
          {finalErrorType ? (
            <div style={{ marginTop: Spacing.XS, color: Colors.ERROR_TEXT }}>
              错误类型：{finalErrorType}
            </div>
          ) : null}
        </div>
      ) : null}
      {loading && steps.length === 0 ? (
        <div style={{ padding: `${Spacing.XL}px 0`, textAlign: 'center' }}>
          <Spin />
        </div>
      ) : loadError ? (
        <div
          style={{
            fontSize: FontSize.SECONDARY,
            color: Colors.ERROR_TEXT,
            lineHeight: 1.6,
          }}
        >
          <div>{loadError}</div>
          {refId ? (
            <button
              type="button"
              onClick={() => void fetchSteps(refId)}
              style={{
                marginTop: Spacing.SM,
                padding: `${Spacing.XS}px ${Spacing.SM}px`,
                background: 'none',
                border: `1px solid ${Colors.BORDER.LIGHT}`,
                borderRadius: Radius.SM,
                fontFamily: 'inherit',
                fontSize: FontSize.SECONDARY,
                color: Colors.INFO,
                cursor: 'pointer',
              }}
            >
              重试
            </button>
          ) : null}
        </div>
      ) : visibleSteps.length === 0 ? (
        <div
          style={{
            fontSize: FontSize.SECONDARY,
            color: Colors.TEXT.SECONDARY,
            padding: `${Spacing.XL}px 0`,
            textAlign: 'center',
          }}
        >
          {isTerminal ? '无步骤记录' : '采集中…'}
        </div>
      ) : (
        <div>
          {visibleSteps.map((s, i) => (
            <StepCard key={`${strOf(s, 'step')}-${i}`} step={s} />
          ))}
          {statsParts.length ? (
            <div
              style={{
                padding: `${Spacing.SM}px 0`,
                fontSize: FontSize.SECONDARY,
                color: Colors.TEXT.SECONDARY,
                fontVariantNumeric: 'tabular-nums',
              }}
            >
              {statsParts.join(' · ')}
            </div>
          ) : null}
        </div>
      )}
    </Drawer>
  );
};
