// 编辑历史:
// 2026-12-21 小欧 - 新建: delegate 三级详细过程右侧弹窗(500宽, 北京老陈定案): 打开拉全量落库steps存量渲染(每轮text正文+toolcall+执行content简化渲染), 心跳latest_step步号增长时重拉补齐(缺口同覆盖), 终态小结钉顶; 不渲染params大对象/回显全量/data-result(简化铁律) — 小欧-2026-12-21
// 2026-12-21 小欧 - 三堂会审整改: P1改复用既有executionApi.getTaskSteps(端点直返形状, 删自造信封封装); P2实时触发改游标步数增长(含轮内新步); P3拉取序号守卫防并发回滚 — 小欧-2026-12-21
// 2026-12-21 小欧 - 第8章差异整改: 终态结论去重(钉顶小结在场时列内final卡不重复, 错误类型并入钉顶块) — 小欧-2026-12-21
// 2026-12-21 小欧 - 全链三堂会审整改: 首拉在飞不消费水位(loadedTick完成后重算)、切任务清头部总数, 消漏步窗口与旧值闪现 — 小欧-2026-12-21
// 2026-12-21 小欧 - 头部补进行轮数(LLM N 轮, 取一级 runtime 承接的 llmCallCount 与浮层同源) — 小欧-2026-12-21
// 2026-12-21 小欧 - 打开期间自刷新节拍 DRAWER_REFRESH_MS=3s(独立于20s心跳, 增量索引查询, 在飞跳过, 终态停表) — 小欧-2026-12-21
// 2026-12-21 小欧 - KISS全局整改: 父级key按refId重挂载灭切任务整类问题(删重置清表)、总数改state、水位成功后提交(失败不消费)、删loadedRefIdRef/loadedTick影子状态 — 小欧-2026-12-21
// 2026-12-21 小欧 - 水位达标消费: step_count为采样已处理口径(落库在飞时高于库内), 拉取后total未达target不消费水位待下拍重试, 终态到强制对账拉取一次; 增量失败只显横幅不整表错误屏 — 小欧-2026-12-21
// 2026-12-21 小欧 - 滚动容器自持: Drawer body 改 overflow hidden + flex 列, 滚动收敛到自包容器(ref 直取 + onScroll 直绑), 删全局 querySelector 找 .ant-drawer-body 与手工监听/清理, 多实例互不串扰; 重试按钮补 loading 反馈 — 小欧-2026-12-21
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

/** 弹窗打开期间的自刷新节拍(ms): 独立于心跳(默认20s), 只做增量索引查询; 取3s兼顾即时感与开销, 需调只改此值 */
const DRAWER_REFRESH_MS = 3000;
/** 跟随最新: 用户距底部在此像素内视为"在底部", 新步到达时自动滚到底; 上翻超此距离则不打扰 */
const FOLLOW_BOTTOM_THRESHOLD_PX = 24;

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
  const [total, setTotal] = useState(0);
  const loadedMaxIndexRef = useRef(-1);
  const fetchSeqRef = useRef(0);
  const inFlightRef = useRef(false);
  const liveSeenCountRef = useRef(0);
  // 跟随最新: 开关默认开, atBottomRef 由滚动事件维护(用户上翻看历史时置 false, 自动跟随让位) — 小欧-2026-12-21
  const [followLatest, setFollowLatest] = useState(true);
  const atBottomRef = useRef(true);
  const bodyRef = useRef<HTMLDivElement | null>(null);
  // 首拉成功标记: 首拉在飞时到达的心跳不消费水位, 完成后据此重算一次(切任务由父级key重挂载清零) — 小欧-2026-12-21
  const [firstLoaded, setFirstLoaded] = useState(false);
  /** 增量拉取: since 之后的行追加合并(按 step_index 去重守序); 返回是否达标: HTTP成功且(未给target或库内total>=target), 供水位提交判定 — 小欧-2026-12-21 */
  const fetchSteps = useCallback(
    async (
      id: string,
      target?: number,
      showLoading = false
    ): Promise<boolean> => {
      const seq = ++fetchSeqRef.current;
      inFlightRef.current = true;
      // 仅首拉显示 loading: 3秒空拍若每次翻转 loading 会多两次无谓重渲(Profiler 实测) — 小欧-2026-12-21
      if (showLoading) setLoading(true);
      setLoadError('');
      try {
        // 复用既有 executionApi.getTaskSteps(端点直返{task_id,steps,count,total}, 非统一信封);
        // since_index 增量游标防止运行期全量重拉(O(n²)) — 小欧-2026-12-21
        const since = loadedMaxIndexRef.current;
        const res = await executionApi.getTaskSteps(
          id,
          since >= 0 ? since : undefined
        );
        if (seq !== fetchSeqRef.current) return false;
        const incoming = (res.steps ?? []) as ExecutionStep[];
        const totalVal =
          typeof res.total === 'number' ? res.total : incoming.length;
        setTotal(totalVal);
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
          // 无新行时保留原引用(React 跳过重渲): 3秒自刷新空拍不再重渲整张步骤表 — 小欧-2026-12-21
          return merged.length === prev.length ? prev : merged;
        });
        setFirstLoaded(true);
        // 达标才算成功供水位提交: total为库内真值, 未达target说明落库在飞, 不消费水位待下拍重试 — 小欧-2026-12-21
        return target == null || totalVal >= target;
      } catch (e) {
        if (seq !== fetchSeqRef.current) return false;
        setLoadError(e instanceof Error ? e.message : String(e));
        return false;
      } finally {
        if (seq === fetchSeqRef.current) {
          inFlightRef.current = false;
          if (showLoading) setLoading(false);
        }
      }
    },
    []
  );

  // 打开即首拉(切任务由父级 key 重挂载保证全新实例, 无需重置清表逻辑) — 小欧-2026-12-21
  useEffect(() => {
    if (!open || !refId) return;
    void fetchSteps(refId, undefined, true); // 首拉显示 loading, 后续增量静默 — 小欧-2026-12-21
  }, [open, refId, fetchSteps]);

  // 实时补齐触发改游标步数增长(逐step递增, 轮内新步也可见): 首拉未完成不消费水位,
  //   水位只在拉取达标后提交(total>=target; 落库在飞未达标不消费, 下一拍心跳重试) — 小欧-2026-12-21
  const liveStepCount = task?.tertiaryStepCount;
  const isTerminal = task ? BG_TERMINAL.has(task.state) : false;
  useEffect(() => {
    if (!open || !refId || liveStepCount == null) return;
    if (!firstLoaded) return;
    if (liveStepCount <= liveSeenCountRef.current) return;
    // 自刷新正在飞则本拍不重复请求(增量结果等价, 3秒内自刷新会补齐) — 小欧-2026-12-21
    if (inFlightRef.current) return;
    const target = liveStepCount;
    void fetchSteps(refId, target).then((ok) => {
      if (ok)
        liveSeenCountRef.current = Math.max(liveSeenCountRef.current, target);
    });
  }, [open, refId, liveStepCount, firstLoaded, fetchSteps]);

  // 自刷新节拍(mode 独立于20s心跳): 弹窗打开期间按更细节拍做增量拉取(索引查询, 成本低), 终态停表;
  //   心跳只作兜底触发。节拍值集中一处, 需要时可再调或接设置项。 — 小欧-2026-12-21
  useEffect(() => {
    if (!open || !refId || !firstLoaded || isTerminal) return;
    const timer = setInterval(() => {
      if (!inFlightRef.current) void fetchSteps(refId);
    }, DRAWER_REFRESH_MS);
    return () => clearInterval(timer);
  }, [open, refId, firstLoaded, isTerminal, fetchSteps]);

  // 终态对账: 心跳停止后水位触发不再来, 终态到强制拉取一次以库内total为准并消费水位(去重致total恒<target时以库为准不再等) — 小欧-2026-12-21
  const terminalReconciledRef = useRef(false);
  useEffect(() => {
    if (!open || !refId || !firstLoaded || !isTerminal) return;
    if (terminalReconciledRef.current) return;
    terminalReconciledRef.current = true;
    void fetchSteps(refId).then((ok) => {
      if (ok && liveStepCount != null)
        liveSeenCountRef.current = Math.max(
          liveSeenCountRef.current,
          liveStepCount
        );
    });
  }, [open, refId, firstLoaded, isTerminal, liveStepCount, fetchSteps]);

  // 新步到达时若开关开且用户原在底部, 滚到最新(用 steps.length 作依赖, 无新行不触发) — 小欧-2026-12-21
  useEffect(() => {
    if (!followLatest || !atBottomRef.current) return;
    const el = bodyRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [steps.length, followLatest]);

  const onBodyScroll = (e: React.UIEvent<HTMLDivElement>): void => {
    const el = e.currentTarget;
    if (el.scrollHeight === 0) return;
    atBottomRef.current =
      el.scrollHeight - el.scrollTop - el.clientHeight <=
      FOLLOW_BOTTOM_THRESHOLD_PX;
  };

  const descRaw = task ? entryValue(task.label, 'description') : undefined;
  const titleText =
    typeof descRaw === 'string' && descRaw ? descRaw : '详细过程';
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

  // 重试按钮单源(整表错误屏与增量失败横幅共用) — 小欧-2026-12-21
  const retryButton = refId ? (
    <button
      type="button"
      onClick={() => void fetchSteps(refId, undefined, true)} // 重试给 loading 反馈(整表错误屏下无内容可看, 需显进行中) — 小欧-2026-12-21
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
  ) : null;

  return (
    <Drawer
      placement="right"
      width={500}
      mask={false}
      zIndex={1100}
      open={open}
      onClose={onClose}
      title={titleText}
      // 滚动收敛到自包容器: Drawer body 不滚(overflow hidden), 免全局 DOM 查询/多实例串扰 — 小欧-2026-12-21
      styles={{
        body: {
          padding: `${Spacing.LG}px ${Spacing.XL}px`,
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
        },
      }}
      extra={
        <button
          type="button"
          aria-pressed={followLatest}
          onClick={() => {
            const next = !followLatest;
            setFollowLatest(next);
            if (next) {
              const el = bodyRef.current;
              if (el) el.scrollTop = el.scrollHeight;
              atBottomRef.current = true;
            }
          }}
          style={{
            padding: `${Spacing.XS / 2}px ${Spacing.XS}px`,
            background: followLatest ? Colors.BG.TERTIARY : 'none',
            border: `1px solid ${Colors.BORDER.LIGHT}`,
            borderRadius: Radius.SM,
            fontFamily: 'inherit',
            fontSize: FontSize.CAPTION,
            color: followLatest ? Colors.TEXT.STRONG : Colors.TEXT.MUTED,
            cursor: 'pointer',
          }}
        >
          {followLatest ? '✓ 跟随最新' : '跟随最新'}
        </button>
      }
    >
      {/* 自包滚动容器: ref 直取, onScroll 由 React 直绑本元素(非冒泡, 故不可依赖父级委托); 多实例各自独立 — 小欧-2026-12-21 */}
      <div
        ref={bodyRef}
        onScroll={onBodyScroll}
        style={{
          flex: 1,
          minHeight: 0,
          overflowY: 'auto',
          overflowX: 'hidden',
        }}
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
          {/* 进行轮数前置(北京老陈定序), 取一级 runtime 承接的 llmCallCount(与浮层 LLM轮数行同源) — 小欧-2026-12-21 */}
          {typeof task?.llmCallCount === 'number' ? (
            <span>LLM {task.llmCallCount} 轮 ·</span>
          ) : null}
          <span>
            步数{' '}
            {steps.length > 0 ? steps.length : (task?.tertiaryStepCount ?? 0)}
            {total > steps.length ? ` / ${total}` : ''}
          </span>
          {total > steps.length ? (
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
        ) : loadError && visibleSteps.length === 0 ? (
          <div
            style={{
              fontSize: FontSize.SECONDARY,
              color: Colors.ERROR_TEXT,
              lineHeight: 1.6,
            }}
          >
            <div>{loadError}</div>
            {retryButton}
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
            {/* 增量拉取失败横幅: 已加载步骤不隐藏, 只提示并可重试 — 小欧-2026-12-21 */}
            {loadError ? (
              <div
                style={{
                  fontSize: FontSize.SECONDARY,
                  color: Colors.ERROR_TEXT,
                  lineHeight: 1.6,
                  marginBottom: Spacing.SM,
                }}
              >
                <div>{loadError}</div>
                {retryButton}
              </div>
            ) : null}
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
      </div>
    </Drawer>
  );
};
