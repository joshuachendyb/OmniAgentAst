// 编辑历史: 2026-12-07 小欧 - 新建: 单条浮层(base 全显 + delegate 二级分区 + 耗时本地重算 + 定位)。
// 编辑历史: 2026-12-07 小欧 - 状态文案加疑似失联: 通道健康下心跳缺失 K 拍时报"疑似失联", 不误报运行中。
// 编辑历史: 2026-12-11 小许 - UI 审查整改: tone 按状态精确映射(运行中蓝/失联 alert/完成 ok/失败 error/取消 neutral); 浮层整体限高单滚动; 调用链超 8 项折叠; shell 结果传 outputFile; 发起任务显示任务名; 浮层加 role=dialog - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - 终态判定改用 bgTasksStore 单源 BG_TERMINAL(删本地副本); paused 文案入 STATE_TEXT 统一映射(删行尾特判) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 状态文案与 tone 改用 streams/bgTaskState 单源(BG_STATE_LABEL/bgTaskTone, 与胶囊/工具行同口径): paused 取 neutral 灰不再走运行中蓝 — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 行序按北京老陈定版: 状态→所属任务(截断20字)→开始时间→label→耗时, 终态加结束时间→输出结果(shell取outfile目录/delegate取summary); 容器挂 panel-scroll 细滚动条 — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改: 标题行放任务名(类目标题降副说明)/失联行显已无心跳秒数/所属任务与命令补全文提示/浮层内 Esc 关闭回调/输出区独立限高滚动 — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改取二: 秒拍仅在打开且非终态时运行(关闭即停, 重开对齐当前时刻); 失联口径收口 isEffectiveStale(暂停/终态不算); 删 STATE_TEXT 别名直引 BG_STATE_LABEL; 打开时键盘/触屏激活则把焦点移入对话框(tabIndex -1), 鼠标悬停不抢焦点 — 小欧-2026-12-12
// 编辑历史: 2026-12-13 小欧 - 运行期行改读统一信封心跳续传字段(task.runtimePayload, 即 payload 子槽): 轮数/调用链/产出物运行中实时显; 类型改收窄判别读 task.api 单源形状(删内联重复声明与双重断言): 以 'llm_call_count' in 判别 delegate 载荷 — 小欧-2026-12-13
// 编辑历史: 2026-12-13 小欧 - 打开瞬间拉 /current 补新鲜帧(store.refreshCurrent, 终态不拉); delegate 二级补当前动作/调用计数两行与子任务状态提示(已发未接三项接线, status 只附状态行不单独成行) — 小欧-2026-12-13
// 编辑历史: 2026-12-13 小欧 - 全链路整改: shell 运行期遥测上浮层(输出字节/行数含截断下界标记/尾部预览/退出码, 与 delegate 同分区口径); 失败态文案拼真退出码(exitCode 承接后)不再只剩英文 reason — 小欧-2026-12-13
// 编辑历史: 2026-12-14 小欧 - 耗时与后端 elapsed_s 校准: 偏差 ≤3s 本地秒拍不动, 超出才以后端值为锚外推(防时钟漂移/休眠累积误差); 终态用 finishedAt 精确区间不校准; 后端 elapsed_s 终态已冻结不再增长
// 编辑历史: 2026-12-16 小欧 - 浮层改读条目表(label/result/runtime 按后端顺序渲染), 新增运行中任务的终止按钮(调后端 tool-cancel, 失败就地提示)
// 编辑历史: 2026-12-16 小欧 - delegate 二级信息渲染拆至 bgDelegateSecondary.ts, 三级信息另立 bgDelegateTertiary.ts(浮层只做分区组装)
// 编辑历史: 2026-12-16 小欧 - 三级预留文件与接线保留不删(北京老陈定案: 预留备注不许删除), 本轮整改不动三级 — 小欧-2026-12-16
// 编辑历史: 2026-12-17 小欧 - 退出码只在命令明细区单显(状态行不再重复拼); 输出字节复用公用 formatBytes(裸数→人类可读); 尾部预览保留换行(按行截断, 不再压平成一行); 取消失败提示带错误细节; 运行期行标签改读后端条目 name(entryName 单源, 前端零硬编码) — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小强 - 尾部内容唯一归输出区(删命令明细区重复预览行, 明细只留元数据); 输出区删 180px 内滚动套改单滚动随内容高; 取消动作独立右置描边、失败信息块级独行 — 小强-2026-12-17
// 编辑历史: 2026-12-17 小强 - 会审整改观察②: 取消入口移至输出之后收尾(阅读动线先看输出、破坏性动作末位防误触) — 小强-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 7 节整改: delegateStatus 映射中文; delegate 基础行摘要截断+title 全文(输出区承载全文); delegate 非终态不渲染输出区; delegate label 行走正文字体(等宽仅 shell); 工具链/产出物补 title 全文; 标题优先 agent、aria-label 截 80 字; 输出区标题对齐 PillTip 分区标题 — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 三堂会审整改 P4: 读屏摘要上限改引 ARIA_SUMMARY_MAX 单源(删本地 ARIA_LABEL_MAX 副本, 与 BgTaskIcon 同口径) — 小欧-2026-12-17
// 编辑历史: 2026-12-18 小欧 - 工具停止钮改名「停止」并自浮层底部移至第一行右侧(经 PillTip titleAction 插槽); 中文术语统一「工具停止」以区别对话框的会话取消 — 小欧-2026-12-18
// 编辑历史: 2026-12-18 小欧 - 文件/组件改名 BgHoverPopover → BgBasePopover(与 bgDelegateSecondary/bgDelegateTertiary 按级命名对应; 本文件是 base 一级主渲染兼分区组装) — 小欧-2026-12-18
// 编辑历史: 2026-12-20 小欧 - 不截断整改: 基础行输出结果摘要删 60 字短显改全文+PillTip foldable; 标题短显保留但全文经 titleFull 悬停可见(数据不丢) — 小欧-2026-12-20
/**
 * BgBasePopover - 单条后台任务浮层(不是同类清单; base 一级信息主渲染 + 二级/三级分区组装; 原名 BgHoverPopover)
 *
 * 只显示这一条活: 一级 base 分区(含 shell 命令明细) + delegate 二级/三级分区(各自独立文件, 三级预留); shell 无二级(此区不渲染) — 小欧-2026-12-18 补明命令明细归一级;
 * 耗时由开始/结束时间本地计算, 浮层打开期间每秒重算(不进 store、不发请求);
 * 术语统一用「代理任务」。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useMemo, useRef, useState } from 'react';

import {
  PillTip,
  type PillTipRow,
  type PillTipSection,
} from '@/components/Layout/PillTip';
import { BgOutputPanel } from './BgOutputPanel';
import { delegateSecondarySection } from './bgDelegateSecondary';
import { delegateTertiarySection } from './bgDelegateTertiary';
import {
  BG_TERMINAL,
  bgTasksStore,
  isEffectiveStale,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore'; // 2026-12-12 小欧 - 终态集单源 + 有效失联口径; 打开拉取走 store 单飞口
import {
  ARIA_SUMMARY_MAX,
  BG_STATE_LABEL,
  bgTaskTone,
  entriesRows,
  entriesText,
  entryName,
  entryValue,
} from '@/features/chat/streams/bgTaskState'; // 2026-12-12 小欧 - 状态文案/tone 单源; 2026-12-16 - 条目表读口; 2026-12-17 - aria 摘要上限单源
import { CHAT_POPOVER } from '@/features/chat/constants/chatPopoverSizes';
import { bgTaskApi } from '@/services/api/task.api';
import { formatBytes } from '@/utils/format'; // 2026-12-17 小欧 - 输出字节复用公用函数(裸数→人类可读)
import {
  Colors,
  FontSize,
  FontWeight,
  Radius,
  Spacing,
} from '@/utils/stepStyles';

const REASON_TEXT: Record<string, string> = {
  timeout: '超时',
  oversize: '输出超限',
  error: '失败',
  killed: '已取消',
};

/** 后端 elapsed_s 校准阈值: 偏差在此内本地计时不动, 超出才以后端为锚 */
const ELAPSED_CALIBRATE_THRESHOLD_MS = 3000;

/** delegate 子任务状态→中文(后端下发 AgentStatus.value); 未知原样不臆造 — 小欧-2026-12-17 */
const DELEGATE_STATUS_LABEL: Record<string, string> = {
  idle: '空闲',
  thinking: '思考中',
  executing: '执行中',
  completed: '已完成',
  failed: '失败',
  cancelled: '已取消',
  retrying: '重试中',
  suspended: '已暂停',
};

/** 浮层标题上限(读屏摘要上限 ARIA_SUMMARY_MAX 引 bgTaskState 单源) — 小欧-2026-12-17
 *  仅显示用: 全文经 PillTip titleFull 悬停可见, 数据不丢 — 小欧-2026-12-20 */
const POP_TITLE_MAX = 36;

/** 耗时(ms): 运行期本地 startedAt→now; 有后端 elapsed_s 且偏差超阈值时改用后端锚点外推。
 *  终态用 finishedAt 精确区间, 不校准。 */
function elapsedMs(task: BgTaskView, nowMs: number): number | null {
  const start = Date.parse(task.startedAt);
  if (!Number.isFinite(start)) return null;
  const end = task.finishedAt ? Date.parse(task.finishedAt) : nowMs;
  if (!Number.isFinite(end) || end < start) return null;
  const local = end - start;
  if (task.finishedAt || task.elapsedS == null || task.elapsedAt == null)
    return local;
  const ref = task.elapsedS * 1000 + Math.max(0, nowMs - task.elapsedAt);
  return Math.abs(ref - local) > ELAPSED_CALIBRATE_THRESHOLD_MS ? ref : local;
}

function formatDuration(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (h > 0) return `${h}h${m}m${sec}s`;
  if (m > 0) return `${m}m${sec}s`;
  return `${sec}s`;
}

interface BgBasePopoverProps {
  task: BgTaskView;
  /** 浮层开合(与图标同源; 控制输出面板是否拉取) */
  open: boolean;
  onLocate?: (taskKey: string) => void;
  /** 浮层内 Esc 关闭(焦点回触发图标由消费方处理) — 小欧 2026-12-12 */
  onClose?: () => void;
  /** 发起任务名(由页面任务列表解析, 缺省只显 ID) */
  ownerTitle?: string;
}

export const BgBasePopover: React.FC<BgBasePopoverProps> = ({
  task,
  open,
  onLocate,
  onClose,
  ownerTitle,
}) => {
  const isTerminal = BG_TERMINAL.has(task.state);
  const rootRef = useRef<HTMLDivElement>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());
  // 工具停止走后端 tool-cancel 端点(按任务键只停这一个后台工具, 不碰对话框的会话取消):
  // 终态不渲染、请求在途禁用; 失败只就地提示不弹全局 — 小欧-2026-12-18
  const [stopBusy, setStopBusy] = useState(false);
  const [stopError, setStopError] = useState('');
  const requestStop = async (): Promise<void> => {
    setStopBusy(true);
    setStopError('');
    try {
      await bgTaskApi.cancelBgTask(task.taskKey);
    } catch (e) {
      // 失败带细节: 后端 message 原样透出, 不再只剩通用提示 — 小欧-2026-12-17
      setStopError(`停止失败: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setStopBusy(false);
    }
  };
  // 秒拍仅在浮层打开且非终态时运行(关闭即停, 不再后台每秒重渲), 重开先对齐当前时刻 — 小欧 2026-12-12
  useEffect(() => {
    if (!open || isTerminal) return;
    setNowMs(Date.now());
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [open, isTerminal]);
  // 打开瞬间拉一次 /current 补新鲜帧(场景一): 依赖只含 open+taskKey, 打开边沿与切任务时触发,
  // 打开期间心跳续刷不重复拉; 终态不拉(终态结论已在 ended/快照)。每次打开都拉会重采一帧,
  // 但单飞且仅打开边沿一次, 成本可控 — 小欧-2026-12-13
  useEffect(() => {
    if (!open || isTerminal) return;
    void bgTasksStore.refreshCurrent(task.taskKey);
    // isTerminal 不入依赖: 打开后转终态不应再拉, 下次打开由 open 边沿重新判定
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, task.taskKey]);
  // 打开时若触发图标持有焦点(键盘 Enter/触屏点按), 把焦点移入对话框便于 Tab 到定位/复制; 鼠标悬停(body 聚焦)不抢焦点 — 小欧 2026-12-12
  useEffect(() => {
    if (!open) return;
    const trigger = document
      .querySelector(`[data-task-key="${CSS.escape(task.taskKey)}"]`)
      ?.closest<HTMLElement>('[role="button"]');
    if (trigger && trigger.contains(document.activeElement)) {
      rootRef.current?.focus({ preventScroll: true });
    }
  }, [open, task.taskKey]);

  // 心跳缺失(通道健康下 K 拍)优先报疑似失联并显已无心跳时长, 不把静止标记当运行中; 暂停/终态不算失联 — 小欧 2026-12-12
  const stale = isEffectiveStale(task.state, task.stale);
  const staleSeconds =
    task.lastBeatAt != null
      ? Math.max(0, Math.floor((nowMs - task.lastBeatAt) / 1000))
      : null;
  // delegate 子任务状态只作提示附在状态行尾, 不单独成行; 与外层 state 一致时不显(避免重复) — 小欧-2026-12-13
  const rawDelegateStatus =
    task.kind === 'delegate' &&
    typeof task.delegateStatus === 'string' &&
    task.delegateStatus &&
    task.delegateStatus !== task.state
      ? task.delegateStatus
      : '';
  const delegateStatusText = rawDelegateStatus
    ? ` · 子任务${DELEGATE_STATUS_LABEL[rawDelegateStatus] ?? rawDelegateStatus}`
    : '';
  const stateText = stale
    ? staleSeconds != null
      ? `疑似失联（已 ${staleSeconds}s 无心跳）`
      : '疑似失联（心跳超时）'
    : (BG_STATE_LABEL[task.state] ?? '未知') + delegateStatusText; // 文案单源(含 paused=已暂停), 兜底只剩未知态
  const reasonText = task.reason
    ? (REASON_TEXT[task.reason] ?? task.reason)
    : '';
  // shell 失败的退出码只在命令明细区单显(原状态行与明细行重复显示) — 小欧-2026-12-17

  const baseRows = useMemo<PillTipRow[]>(() => {
    // 行序(北京老陈 2026-12-12 定): 状态 → 所属任务(截断20字) → 开始时间 → label → 耗时;
    // 终态再加 结束时间 → 输出结果(shell 取 outfile 所在目录, delegate 取一句话结论)。
    const timeText = (iso: string | null | undefined): string => {
      if (!iso) return '';
      const d = new Date(iso);
      if (!Number.isFinite(d.getTime())) return '';
      const p = (n: number) => String(n).padStart(2, '0');
      return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
    };
    const ownerRaw = (ownerTitle ?? '（未知任务）').replace(/\s+/g, ' ').trim();
    const ownerShort =
      ownerRaw.length > 20 ? `${ownerRaw.slice(0, 20)}…` : ownerRaw;
    const rows: PillTipRow[] = [
      {
        label: '状态',
        // 退出码不在此拼(命令明细区单显, 原两处重复) — 小欧-2026-12-17
        value: [stateText, reasonText].filter(Boolean).join(' · '),
      },
      {
        label: '所属任务',
        value: task.ownerTaskId ? ownerShort : '—',
        title: task.ownerTaskId ? ownerRaw : undefined,
      },
    ];
    const started = timeText(task.startedAt);
    if (started) rows.push({ label: '开始时间', value: started });
    // label 条目表按后端下发顺序逐行渲染(name 缺省用键名), 前端不做任何映射 — 小欧-2026-12-16
    const labelRows = entriesRows(task.label);
    if (labelRows.length) {
      for (const r of labelRows)
        rows.push({
          label: r.label,
          value: r.value,
          mono: task.kind === 'shell', // delegate 自然语言条目走正文, 等宽仅 shell — 小欧-2026-12-17
          title: r.value,
        });
    } else {
      rows.push({
        label: task.kind === 'delegate' ? '任务' : '命令',
        value: '（无摘要）',
      });
    }
    const ms = elapsedMs(task, nowMs);
    if (ms != null) rows.push({ label: '耗时', value: formatDuration(ms) });
    if (isTerminal) {
      const ended = timeText(task.finishedAt);
      if (ended) rows.push({ label: '结束时间', value: ended });
      if (task.kind === 'shell') {
        const ref = entryValue(task.result, 'ref');
        const dir =
          typeof ref === 'string' ? ref.replace(/[\\/][^\\/]*$/, '') : '';
        rows.push({ label: '输出结果', value: dir || '—', mono: !!dir });
      } else {
        const summary = entryValue(task.result, 'summary');
        const full =
          typeof summary === 'string' && summary ? summary : '（无结果摘要）';
        rows.push({
          label: '输出结果',
          value: full, // 不截断: 全文入行, 由 PillTip foldable 折叠可展开 — 小欧-2026-12-20
          title: full,
          foldable: true,
        });
      }
    }
    return rows;
  }, [task, stateText, reasonText, isTerminal, nowMs, ownerTitle]);

  const sections = useMemo<PillTipSection[] | undefined>(() => {
    if (task.kind === 'shell') {
      // shell 运行期分区: 心跳/拉取/终态采样三路 payload 同口径读 runtimePayload 条目表(判别键 tail) — 小欧-2026-12-13
      const rp = task.runtimePayload;
      const st = rp && 'tail' in rp ? rp : null;
      const rows: PillTipRow[] = [];
      if (st) {
        // 行标签读后端条目 name 单源(前端零硬编码) — 小欧-2026-12-17
        const bytes = entryValue(st, 'output_bytes');
        if (typeof bytes === 'number')
          rows.push({
            label: entryName(st, 'output_bytes'),
            value: formatBytes(bytes), // 人类可读(公用函数), 全文提示保留精确字节数 — 小欧-2026-12-17
            title: `${bytes} B`,
          });
        const lines = entryValue(st, 'sampled_lines');
        const truncated = entryValue(st, 'truncated') === true;
        if (typeof lines === 'number')
          rows.push({
            label: entryName(st, 'sampled_lines'),
            // truncated=true 时行数仅采样段下界, 必须带标记不冒充精确值 — 小欧-2026-12-13
            value: truncated ? `≥${lines}（仅采样段）` : `${lines}`,
          });
        // tail 内容不在此重复预览: 下方输出区单源渲染同一 tail(限长), 明细区只留元数据 — 小强-2026-12-17
      }
      // 退出码唯一显示点: 命令明细区(状态行不再重复拼), 标签读条目 name 单源 — 小欧-2026-12-17
      if (typeof task.exitCode === 'number' && BG_TERMINAL.has(task.state))
        rows.push({
          label: rp ? entryName(rp, 'exit_code') : '退出码',
          value: `${task.exitCode}`,
        });
      return rows.length ? [{ title: '命令明细', rows }] : undefined;
    }
    if (task.kind !== 'delegate') return undefined;
    // delegate 二级/三级信息各自独立文件(三级为预留分区, 当前无数据恒不渲染): 浮层只做分区组装 — 小欧-2026-12-16
    return [
      delegateSecondarySection(task),
      delegateTertiarySection(task),
    ].filter((s): s is PillTipSection => s != null);
  }, [task]);

  const kindLabel = task.kind === 'delegate' ? '代理任务' : '命令任务';
  const labelText = entriesText(task.label);
  // 标题优先短标识(agent), 无则回落整串; 读屏摘要上限 80 字, 全文由浮层承载 — 小欧-2026-12-17
  const agentRaw =
    task.kind === 'delegate' ? entryValue(task.label, 'agent') : undefined;
  const titleBase =
    typeof agentRaw === 'string' && agentRaw.trim()
      ? agentRaw.trim()
      : labelText;
  const popTitle = titleBase
    ? titleBase.length > POP_TITLE_MAX
      ? `${titleBase.slice(0, POP_TITLE_MAX)}…`
      : titleBase
    : kindLabel;
  const ariaLabelBase = labelText || kindLabel;
  const ariaLabelText =
    ariaLabelBase.length > ARIA_SUMMARY_MAX
      ? `${ariaLabelBase.slice(0, ARIA_SUMMARY_MAX)}…`
      : ariaLabelBase;

  return (
    <div
      ref={rootRef}
      tabIndex={-1}
      className="panel-scroll"
      role="dialog"
      aria-label={`后台任务详情：${ariaLabelText}`}
      onKeyDown={(e) => {
        if (e.key === 'Escape') onClose?.();
      }}
      style={{
        maxWidth: `min(${CHAT_POPOVER.BG_TASK_MAX_W}px, calc(100vw - 32px))`,
        maxHeight: `min(${CHAT_POPOVER.BG_TASK_MAX_H_VH}vh, ${CHAT_POPOVER.BG_TASK_MAX_H_PX}px)`,
        overflowY: 'auto',
      }}
    >
      <PillTip
        tone={bgTaskTone(task.state, stale)} // 2026-12-12 小欧 - tone 走 bgTaskState 单源(paused=neutral, 有效失联才 alert)
        title={popTitle}
        titleFull={titleBase || kindLabel}
        titleAction={
          !isTerminal ? (
            <button
              type="button"
              disabled={stopBusy}
              aria-label="停止此后台工具"
              title="停止此后台工具（不影响当前对话）"
              onClick={() => void requestStop()}
              style={{
                padding: `${Spacing.XS}px ${Spacing.SM}px`,
                background: 'none',
                border: `1px solid ${Colors.BORDER.LIGHT}`,
                borderRadius: Radius.SM,
                fontFamily: 'inherit',
                fontSize: FontSize.SECONDARY,
                fontWeight: FontWeight.MEDIUM,
                color: Colors.ERROR_TEXT,
                cursor: stopBusy ? 'default' : 'pointer',
                opacity: stopBusy ? 0.6 : 1,
              }}
            >
              {stopBusy ? '停止中…' : '停止'}
            </button>
          ) : undefined
        }
        subtitle={kindLabel}
        rows={baseRows}
        sections={sections}
        action={
          onLocate
            ? { label: '定位', onAction: () => onLocate(task.taskKey) }
            : undefined
        }
      />
      {stopError && (
        <div
          style={{
            marginTop: Spacing.XS,
            overflowWrap: 'anywhere',
            fontSize: FontSize.SECONDARY,
            color: Colors.ERROR_TEXT,
          }}
        >
          {stopError}
        </div>
      )}
      {/* delegate 非终态无摘要也无 tail: 不渲染输出区, 消「（暂无输出）」低价值占位; shell 运行期有 tail 照旧 — 小欧-2026-12-17 */}
      {open && (task.kind !== 'delegate' || isTerminal) && (
        <div style={{ marginTop: Spacing.SM }}>
          <div
            style={{
              fontSize: FontSize.SECONDARY,
              fontWeight: FontWeight.BOLD,
              color: Colors.TEXT.STRONG,
              letterSpacing: 0.4,
              marginBottom: Spacing.XS,
            }}
          >
            输出
          </div>
          {/* 单滚动: 输出随内容高度, 由浮层外层统一封顶滚动(删 180px 内滚动套防双滚轮争抢) — 小强-2026-12-17 */}
          <BgOutputPanel
            taskKey={task.taskKey}
            open={open}
            finished={isTerminal}
            outputFile={
              task.kind === 'shell' &&
              typeof entryValue(task.result, 'ref') === 'string'
                ? (entryValue(task.result, 'ref') as string)
                : undefined
            }
          />
        </div>
      )}
    </div>
  );
};
