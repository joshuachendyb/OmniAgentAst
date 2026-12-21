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
// 编辑历史: 2026-12-17 小欧 - 7 节整改: delegateStatus 映射中文; delegate 基础行摘要截断+title 全文(输出区承载全文); delegate 非终态不渲染输出区; delegate label 行走正文字体(等宽仅 shell); 工具链/产出物补 title 全文; 标题优先 agent、aria-label 截 80 字; 输出区标题对齐 PillCard 分区标题 — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 三堂会审整改 P4: 读屏摘要上限改引 ARIA_SUMMARY_MAX 单源(删本地 ARIA_LABEL_MAX 副本, 与 BgTaskIcon 同口径) — 小欧-2026-12-17
// 编辑历史: 2026-12-18 小欧 - 工具停止钮改名「停止」并自浮层底部移至第一行右侧(经 PillCard titleAction 插槽); 中文术语统一「工具停止」以区别对话框的会话取消 — 小欧-2026-12-18
// 编辑历史: 2026-12-18 小欧 - 文件/组件改名 BgHoverPopover → BgBasePopover(与 bgDelegateSecondary/bgDelegateTertiary 按级命名对应; 本文件是 base 一级主渲染兼分区组装) — 小欧-2026-12-18
// 编辑历史: 2026-12-20 小欧 - 不截断整改: 基础行输出结果摘要删 60 字短显改全文+PillCard foldable; 标题短显保留但全文经 titleFull 悬停可见(数据不丢) — 小欧-2026-12-20
// 编辑历史: 2026-12-20 小欧 - 按 kind 分区下沉: shell 一级差异迁 bgShellBase, delegate 一级差异迁 bgDelegateBase, 本文件只留通用行与分区组装, 逻辑零变化 — 小欧-2026-12-20
// 编辑历史: 2026-12-20 小欧 - delegate UI 综合整改: 子任务状态独立行插状态后(带语义色, 删行尾拼接); delegate label 行 foldable(描述/说明长文折三行); delegate 输出区整体移除(summary 由 base 行「输出结果」单显, 消同屏双显), 输出区收敛为 shell 专用 — 小欧-2026-12-20
// 编辑历史: 2026-12-20 小欧 - LLM轮数归一级(北京老陈定案): delegateLlmRow插子任务行之后成base行(二级区徽章删除) — 小欧-2026-12-20
// 编辑历史: 2026-12-21 小欧 - 高级UI综合整改: base行压缩重排(状态簇前置+耗时上移+起止时间合并+delegate label合一行折叠, 代理明细拉回首屏); 停止钮移底栏双确认(删标题行红钮与subtitle占行); 根宽单源PILL_CARD_ROOT_MAX_W; 可滚时底部渐隐提示 — 小欧-2026-12-21
// 编辑历史: 2026-12-21 小欧 - 三级入口: 底栏增「详细过程」按钮(onOpenTertiary有ref才显, 开右侧500宽弹窗; 键盘进浮层点此达三级) — 小欧-2026-12-21
// 编辑历史: 2026-12-21 小欧 - 按kind分宽(北京老陈问询): delegate浮层内容放宽一档(maxContentW与根内宽同步按kind取, shell保持320) — 小欧-2026-12-21
/**
 * BgBasePopover - 单条后台任务浮层(不是同类清单; base 一级信息主渲染 + 二级/三级分区组装; 原名 BgHoverPopover)
 *
 * 只显示这一条活: 一级 base 分区(通用行 + kind 专属分区, shell/delegate 各自独立文件) + 输出区;
 * shell 无二级(此区不渲染); 耗时由开始/结束时间本地计算, 浮层打开期间每秒重算(不进 store、不发请求);
 * 术语统一用「代理任务」。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useMemo, useRef, useState } from 'react';

import {
  PillCard,
  PILL_CARD_DELEGATE_MAX_W,
  PILL_CARD_MAX_W,
  type PillCardRow,
  type PillCardSection,
} from '@/components/Layout/PillCard';
import { BgOutputPanel } from './BgOutputPanel';
import {
  shellBaseSection,
  shellOutputFile,
  shellOutputRow,
} from './bgShellBase';
import {
  delegateBaseSections,
  delegateLlmRow,
  delegateOutputRow,
  delegateStatusRow,
  delegateTitleBase,
} from './bgDelegateBase';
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
} from '@/features/chat/streams/bgTaskState'; // 2026-12-12 小欧 - 状态文案/tone 单源; 2026-12-16 - 条目表读口; 2026-12-17 - aria 摘要上限单源
import { CHAT_POPOVER } from '@/features/chat/constants/chatPopoverSizes';
import { bgTaskApi } from '@/services/api/task.api';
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

/** 浮层标题上限(读屏摘要上限 ARIA_SUMMARY_MAX 引 bgTaskState 单源) — 小欧-2026-12-17
 *  仅显示用: 全文经 PillCard titleFull 悬停可见, 数据不丢 — 小欧-2026-12-20 */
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
  /** 三级详细过程入口(有tertiary.ref才传): 点击开右侧500宽弹窗 — 小欧-2026-12-21 */
  onOpenTertiary?: () => void;
  /** 发起任务名(由页面任务列表解析, 缺省只显 ID) */
  ownerTitle?: string;
}

export const BgBasePopover: React.FC<BgBasePopoverProps> = ({
  task,
  open,
  onLocate,
  onClose,
  onOpenTertiary,
  ownerTitle,
}) => {
  const isTerminal = BG_TERMINAL.has(task.state);
  const rootRef = useRef<HTMLDivElement>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());
  // 工具停止走后端 tool-cancel 端点(按任务键只停这一个后台工具, 不碰对话框的会话取消):
  // 终态不渲染、请求在途禁用; 失败只就地提示不弹全局 — 小欧-2026-12-18
  const [stopBusy, setStopBusy] = useState(false);
  const [stopError, setStopError] = useState('');
  // 停止二次确认: 首次点击武装3秒(过期/切任务/关闭自动解除), 再点才真停 — 小欧-2026-12-21
  const [stopConfirm, setStopConfirm] = useState(false);
  useEffect(() => {
    setStopConfirm(false);
  }, [open, task.taskKey]);
  useEffect(() => {
    if (!stopConfirm) return;
    const t = setTimeout(() => setStopConfirm(false), 3000);
    return () => clearTimeout(t);
  }, [stopConfirm]);
  // 底部渐隐提示: 内容可滚且未滚到底时显(消无声截断的"以为看完"错觉) — 小欧-2026-12-21
  const [showFade, setShowFade] = useState(false);
  const updateFade = (): void => {
    const el = rootRef.current;
    if (!el) return;
    setShowFade(
      el.scrollHeight > el.clientHeight + 4 &&
        el.scrollTop + el.clientHeight < el.scrollHeight - 4
    );
  };
  useEffect(() => {
    if (!open) return;
    const raf = requestAnimationFrame(updateFade);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, task]);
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
      setStopConfirm(false);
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
  const stateText = stale
    ? staleSeconds != null
      ? `疑似失联（已 ${staleSeconds}s 无心跳）`
      : '疑似失联（心跳超时）'
    : (BG_STATE_LABEL[task.state] ?? '未知'); // 文案单源(含 paused=已暂停), 兜底只剩未知态; 子任务状态独立成行不再拼行尾
  const reasonText = task.reason
    ? (REASON_TEXT[task.reason] ?? task.reason)
    : '';
  // shell 失败的退出码只在命令明细区单显(原状态行与明细行重复显示) — 小欧-2026-12-17

  const baseRows = useMemo<PillCardRow[]>(() => {
    // 行序(2026-12-21 高级UI整改): 状态簇(状态→子任务→LLM→耗时) → 身份簇(所属任务→起止时间→任务label合并行);
    // 终态再加 输出结果(shell 取 outfile 所在目录, delegate 取一句话结论)。起止时间合并一行、delegate label三条目合一行折叠, 把代理明细拉回首屏。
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
    const rows: PillCardRow[] = [
      {
        label: '状态',
        // 退出码不在此拼(命令明细区单显, 原两处重复) — 小欧-2026-12-17
        value: [stateText, reasonText].filter(Boolean).join(' · '),
      },
    ];
    // 子任务状态独立行(delegate 且与外层不同才显): 插在状态之后, 旧"附状态行尾"口径经裁定推翻 — 小欧-2026-12-20
    const dsRow = delegateStatusRow(task);
    if (dsRow) rows.push(dsRow);
    // LLM轮数行(base一级, 插子任务行之后): delegate且有轮数才显 — 小欧-2026-12-20
    const llmRow = delegateLlmRow(task);
    if (llmRow) rows.push(llmRow);
    // 耗时上移入状态簇(运行指标相邻扫视); 身份簇随后 — 小欧-2026-12-21
    const ms = elapsedMs(task, nowMs);
    if (ms != null) rows.push({ label: '耗时', value: formatDuration(ms) });
    rows.push({
      label: '所属任务',
      value: task.ownerTaskId ? ownerShort : '—',
      title: task.ownerTaskId ? ownerRaw : undefined,
    });
    // 起止时间合并一行(运行期只开始、终态开始·结束), 省一行把明细拉回首屏 — 小欧-2026-12-21
    const started = timeText(task.startedAt);
    const ended = isTerminal ? timeText(task.finishedAt) : '';
    const timeValue = [started, ended].filter(Boolean).join(' · ');
    if (timeValue) rows.push({ label: '时间', value: timeValue });
    if (task.kind === 'delegate') {
      // delegate label三条目(类型/描述/说明)合一行折叠: 首行见类型·描述, 说明展开看全(不丢数据), 省2行 — 小欧-2026-12-21
      const labelRows = entriesRows(task.label);
      if (labelRows.length) {
        const joined = labelRows.map((r) => r.value).join('\n');
        rows.push({
          label: '任务',
          value: joined,
          title: joined,
          foldable: true,
        });
      } else {
        rows.push({ label: '任务', value: '（无摘要）' });
      }
    } else {
      // shell label 条目表按后端下发顺序逐行渲染(name 缺省用键名, 等宽短文本不折) — 小欧-2026-12-16
      const labelRows = entriesRows(task.label);
      if (labelRows.length) {
        for (const r of labelRows)
          rows.push({
            label: r.label,
            value: r.value,
            mono: true,
            title: r.value,
          });
      } else {
        rows.push({ label: '命令', value: '（无摘要）' });
      }
    }
    if (isTerminal) {
      if (task.kind === 'shell') rows.push(shellOutputRow(task));
      else rows.push(delegateOutputRow(task));
    }
    return rows;
  }, [task, stateText, reasonText, isTerminal, nowMs, ownerTitle]);

  const sections = useMemo<PillCardSection[] | undefined>(() => {
    if (task.kind === 'shell') {
      const s = shellBaseSection(task);
      return s ? [s] : undefined;
    }
    if (task.kind !== 'delegate') return undefined;
    // delegate 二级/三级各自独立文件组装, 本层只收一级差异分区
    return delegateBaseSections(task);
  }, [task]);

  const kindLabel = task.kind === 'delegate' ? '代理任务' : '命令任务';
  const labelText = entriesText(task.label);
  // 标题优先短标识(agent), 无则回落整串; 读屏摘要上限 80 字, 全文由浮层承载 — delegate 取数迁 bgDelegateBase
  const titleBase =
    task.kind === 'delegate' ? delegateTitleBase(task, labelText) : labelText;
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
    <div style={{ position: 'relative' }}>
      <div
        ref={rootRef}
        tabIndex={-1}
        className="panel-scroll"
        role="dialog"
        aria-label={`后台任务详情：${ariaLabelText}`}
        onKeyDown={(e) => {
          if (e.key === 'Escape') onClose?.();
        }}
        onScroll={updateFade}
        style={{
          maxWidth: `min(${task.kind === 'delegate' ? PILL_CARD_DELEGATE_MAX_W : PILL_CARD_MAX_W}px, calc(100vw - 32px))`,
          maxHeight: `min(${CHAT_POPOVER.BG_TASK_MAX_H_VH}vh, ${CHAT_POPOVER.BG_TASK_MAX_H_PX}px)`,
          overflowY: 'auto',
        }}
      >
        <PillCard
          tone={bgTaskTone(task.state, stale)} // 2026-12-12 小欧 - tone 走 bgTaskState 单源(paused=neutral, 有效失联才 alert)
          title={popTitle}
          titleFull={titleBase || kindLabel}
          maxContentW={
            task.kind === 'delegate' ? PILL_CARD_DELEGATE_MAX_W : undefined
          }
          rows={baseRows}
          sections={sections}
        />
        {(onLocate || onOpenTertiary || !isTerminal) && (
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginTop: Spacing.SM,
            }}
          >
            {onLocate ? (
              <button
                type="button"
                aria-label="定位到工具行"
                onClick={(e) => {
                  e.stopPropagation();
                  onLocate(task.taskKey);
                }}
                style={{
                  padding: `${Spacing.XS}px ${Spacing.SM}px`,
                  background: 'none',
                  border: 'none',
                  fontFamily: 'inherit',
                  fontSize: FontSize.SECONDARY,
                  fontWeight: FontWeight.MEDIUM,
                  color: Colors.INFO,
                  cursor: 'pointer',
                }}
              >
                定位<span aria-hidden>→</span>
              </button>
            ) : (
              <span />
            )}
            {onOpenTertiary ? (
              <button
                type="button"
                aria-label="查看详细过程"
                onClick={(e) => {
                  e.stopPropagation();
                  onOpenTertiary();
                }}
                style={{
                  padding: `${Spacing.XS}px ${Spacing.SM}px`,
                  background: 'none',
                  border: 'none',
                  fontFamily: 'inherit',
                  fontSize: FontSize.SECONDARY,
                  fontWeight: FontWeight.MEDIUM,
                  color: Colors.INFO,
                  cursor: 'pointer',
                }}
              >
                详细过程<span aria-hidden>→</span>
              </button>
            ) : null}
            {!isTerminal && (
              <button
                type="button"
                disabled={stopBusy}
                aria-label={
                  stopConfirm ? '再次点击确认停止此后台工具' : '停止此后台工具'
                }
                title="停止此后台工具（不影响当前对话）"
                onClick={() => {
                  if (!stopConfirm) {
                    setStopConfirm(true);
                    return;
                  }
                  void requestStop();
                }}
                style={{
                  padding: `${Spacing.XS}px ${Spacing.SM}px`,
                  background: stopConfirm ? Colors.ERROR_TEXT : 'none',
                  border: `1px solid ${stopConfirm ? Colors.ERROR_TEXT : Colors.BORDER.LIGHT}`,
                  borderRadius: Radius.SM,
                  fontFamily: 'inherit',
                  fontSize: FontSize.SECONDARY,
                  fontWeight: FontWeight.MEDIUM,
                  color: stopConfirm ? Colors.BG.PRIMARY : Colors.ERROR_TEXT,
                  cursor: stopBusy ? 'default' : 'pointer',
                  opacity: stopBusy ? 0.6 : 1,
                }}
              >
                {stopBusy
                  ? '停止中…'
                  : stopConfirm
                    ? '再次点击确认停止'
                    : '停止'}
              </button>
            )}
          </div>
        )}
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
        {/* 输出区收敛为 shell 专用: delegate 终态 summary 由 base 行「输出结果」折叠单显, 消同屏双显 — 小欧-2026-12-20 */}
        {open && task.kind === 'shell' && (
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
                task.kind === 'shell' ? shellOutputFile(task) : undefined
              }
            />
          </div>
        )}
      </div>
      {showFade ? (
        <div
          aria-hidden
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            bottom: 0,
            height: 20,
            pointerEvents: 'none',
            background: `linear-gradient(to bottom, transparent, ${Colors.BG.PRIMARY})`,
          }}
        />
      ) : null}
    </div>
  );
};
