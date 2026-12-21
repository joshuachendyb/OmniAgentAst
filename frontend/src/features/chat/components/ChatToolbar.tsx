// 编辑历史: 2026-08-26 小欧 - 8.1 实施: 会话工具栏精简仅新建会话(4.3.1)
// 编辑历史: 2026-08-28 小欧 - ②B/b1: 去Space冗余+删zIndex100残留, gap统一
// 编辑历史: 2026-12-07 小欧 - 新建会话左侧逐条渲染后台任务图标(会话级过滤/空态不渲染/浮层互斥/定位信号), 不新增插槽
// 编辑历史: 2026-12-11 小许 - UI 审查整改: 同 kind 多图标加序号角标; 发起任务显示任务名(ownerTasks 解析); 图标区超量横向滚动防挤走主按钮 - 小许-2026-12-11
// 编辑历史: 2026-12-11 小许 - 序号角标由右上移右下: 图标改 24 满格去内边距后, 右上与状态角标(完成/失败/失联)重叠 - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - 图标区取消横向滚动与半屏限宽, 就近挨排(北京老陈令: 几个图标直接排列, 不加滚动) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 图标区改不设上限横向滚动(北京老陈定案: 超宽滚动、新建会话按钮不被挤走; 内边距留角标/脉冲空间防纵向裁切) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 图标区改为向左填满: 工具栏占满可用宽, 图标自左向右排满再横向滚动, 新建会话按钮固定不缩 — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 方向纠正(北京老陈令): 图标锚定新建会话按钮左侧向左填充(首图标 marginLeft:auto 贴靠按钮, 超宽左滚), 非从左边起排 — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改取二: 同 kind 序号改一趟遍历预计算(原逐图标 slice+filter 为 O(n²)) — 小欧-2026-12-12
// 编辑历史: 2026-12-13 小欧 - 图标上下不居中根治(北京老陈令): 包图标 span 加 display:flex+alignItems:center, 让 PillTrigger 脱离行盒基线排布(inline-flex 按基线坐进父行盒, svg descent 使图标偏上)改走 flex 居中; 历次改内层 svg 不治本 — 小欧-2026-12-13
// 编辑历史: 2026-12-13 小欧 - 新建会话按钮钉死最右(北京老陈令: 图标只准在按钮左侧向左生长, 按钮必须最右侧纹丝不动): 按钮加 marginLeft:auto 自身靠右, 不再借图标区 flex:1 顶着(无任务时图标区不渲染按钮即漂左) — 小欧-2026-12-13
// 编辑历史: 2026-12-17 小欧 - 图标序列统一 startedAt 降序(终态瞬间不换位/序号不跳号); 终态移除 350ms 原位淡出退场(bg-icon-exit); 图标区可滚动时两端渐隐提示; 序号角标色改单源 bgTaskBadgeColor 随状态分档 — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 会审整改M1/M2/L1/L2: 退场清理定时器独立依赖[exiting](原挂[tasks]被并发变化取消致 exiting 项 DOM 永久残留); 序号角标失联口径收口 isEffectiveStale(终态+stale 残留不再误显失联橘红, 与图标本体同色); 退场项改纯视觉快照(aria-hidden 灰化块, 键盘/读屏不可达); edgeFade 随 renderItems 增减重校验 — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小强 - 图标区纵向 padding SM→MD 给脉冲环/角标留白防裁切; 序号角标 12→14px 高与状态角标同级可辨 — 小强-2026-12-17
// 编辑历史: 2026-12-17 小强 - 会审整改M1/L4/L5: 图标条纵向留白 MD→XS(去与 dense 内边距双重补偿)并用 ICON_STRIP_H 在外层恒预留防顶栏抖动; 序号角标落回命中盒边(右/下 0, 与状态角标同右缘)且尺寸引 BG_TASK_BADGE_BOX 单源 — 小强-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 序号角标传迟滞档: 与图标色块共用 freshTierOf/bgTaskFreshAnchorMs(迟滞档同取 WARNING), 消除蓝紫块配蓝号角标 — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小欧 - 三堂会审整改 P1: 序号角标迟滞档补重算驱动——原 render 时一次性 freshTierOf 求值无 tick, 任务迟滞(store 无变化不重渲)时角标滞留 INFO 蓝、图标已切 WARNING 蓝紫, 旧疾以时间差残留; 改订阅与图标同一共享秒拍(subscribeFreshTick), 档位集合变化才 setState, 同拍同相消不同步窗口 — 小欧-2026-12-17
// 编辑历史: 2026-12-20 小欧 - 后台任务图标条隐藏横向滚动条轨道: 与 .bg-icon-strip 类并用(轨道视觉隐藏, overflow-x:auto 滚动与 overscroll-behavior:contain 保留, 滚轮/Shift+滚轮/触控板可滚, 两端渐隐蒙层继续作提示; 其他 .panel-scroll 消费方不受影响) — 小欧-2026-12-20
// 编辑历史: 2026-12-20 小欧 - 北京老陈裁定彻底去除图标条横向滚动: 显示数封顶(取最新 BG_ICON_STRIP_CAP, 被隐藏的最旧项以 +N 余量 chip 交代不静默裁切), 容器 overflow-x:hidden(无滚动条/无滚轮/无轨道空间); 撤 edgeFade 两端渐隐提示与其重校验 effect、撤 .bg-icon-strip 隐藏轨道方案(取代 12-20 上午的隐藏轨道做法) — 小欧-2026-12-20
// 编辑历史: 2026-12-20 小欧 - 三堂会审复核整改: 余量 chip 补 role=note 与 title(aria-label 挂 generic span 部分读屏不播报), 文案去「较旧」(退场窗口内计数含淡出项, 不断言新旧) — 小欧-2026-12-20
// 编辑历史: 2026-12-21 小欧 - 三级弹窗接线(北京老陈定案点击开右侧500宽弹窗): 有tertiary.ref的delegate图标click开BgDelegateDrawer并先关浮层, 选中态以ref快照存(任务离窗仍可拉存量) — 小欧-2026-12-21
/**
 * ChatToolbar 组件 - 会话工具栏（topbar slot）
 *
 * @author 小欧
 * @date 2026-08-26
 */
import React, { useEffect, useRef, useState } from 'react';
import { Button } from 'antd';
import { PlusOutlined } from '@ant-design/icons';

import { BgTaskIcon } from './layout/BgTaskIcon';
import { BgDelegateDrawer } from './layout/BgDelegateDrawer';
import {
  BgTaskKindIcon,
  BG_TASK_BADGE_BOX,
  BG_TASK_ICON_BOX,
} from './layout/BgTaskKindIcon';
import { PILL_DENSE_PADDING } from '@/components/Layout/PillTrigger'; // 2026-12-17 小强 - dense 命中盒内边距单源
import {
  BG_TERMINAL,
  DEFAULT_HEARTBEAT_INTERVAL_S,
  isEffectiveStale,
  useBgTasks,
  useTerminalTasks,
  type BgTaskView,
} from '@/features/chat/streams/bgTasksStore';
import {
  bgTaskBadgeColor,
  bgTaskFreshAnchorMs,
  freshTierOf,
  subscribeFreshTick,
} from '@/features/chat/streams/bgTaskState';
import { Colors, FontSize, Radius, Spacing } from '@/utils/stepStyles';

/** 图标条高度预留: dense 命中盒(24+2×XS) + 上下 XS 留白 = 40px; 外层 minHeight 恒预留, 任务首现/末消时顶栏不抖动 — 小强-2026-12-17 */
const ICON_HIT_BOX = BG_TASK_ICON_BOX + PILL_DENSE_PADDING * 2;
const ICON_STRIP_PAD_Y = Spacing.XS;
const ICON_STRIP_H = ICON_HIT_BOX + ICON_STRIP_PAD_Y * 2;
/** 图标条显示数封顶(取最新 N 个): 北京老陈 2026-12-20 裁定彻底去除横向滚动——超出的最旧图标不静默裁切, 以 +N 余量 chip 交代, 容器 overflow-x:hidden 兜底(常规宽度下不裁) — 小欧-2026-12-20 */
const BG_ICON_STRIP_CAP = 10;

/** 页面层浮层定位信号: taskKey + 递增序号 */
export interface BgFloatSignal {
  taskKey: string;
  nonce: number;
}

interface ChatToolbarProps {
  onNewSession: () => void;
  sessionId?: string | null;
  bgFloatSignal?: BgFloatSignal | null;
  onLocateBgTask?: (taskKey: string) => void;
  /** 会话任务列表(取发起任务名, 把后台任务的 ownerTaskId 关联到可读名称) */
  ownerTasks?: { task_id: string; user_input: string }[];
}

/** 图标序列统一排序: startedAt 降序(新→旧), 缺失排最后; 活跃段与终态段同序,
 *  终态瞬间图标不换位、serialByKey 序号不跳号 — 小欧-2026-12-17 */
const byStartedDesc = (a: BgTaskView, b: BgTaskView): number => {
  if (a.startedAt === b.startedAt) return 0;
  if (!a.startedAt) return 1;
  if (!b.startedAt) return -1;
  return a.startedAt < b.startedAt ? 1 : -1;
};

/** 终态移除淡出退场时长(ms), 与 bg-icon-exit 动画时长一致 — 小欧-2026-12-17 */
const EXIT_FADE_MS = 350;

const ChatToolbar: React.FC<ChatToolbarProps> = ({
  onNewSession,
  sessionId,
  bgFloatSignal,
  onLocateBgTask,
  ownerTasks,
}) => {
  const activeTasks = useBgTasks();
  const terminalTasks = useTerminalTasks();
  const ownerTitleById = React.useMemo(
    () => new Map((ownerTasks ?? []).map((t) => [t.task_id, t.user_input])),
    [ownerTasks]
  );
  // 无会话任务(root/直调, sessionId=null)按 owner 归属兜底显示: owner 是本会话任务时进顶栏(与后端 snapshot 的 owner 兜底同口径), 否则不显 — 小欧 2026-12-11
  const tasks = React.useMemo(
    () =>
      sessionId
        ? [...activeTasks, ...terminalTasks]
            .filter(
              (t) =>
                t.sessionId === sessionId ||
                (t.sessionId == null &&
                  t.ownerTaskId != null &&
                  ownerTitleById.has(t.ownerTaskId))
            )
            // 活跃+终态统一 startedAt 降序: 终态瞬间不换位、序号不跳号(原拼接数组两段异序) — 小欧-2026-12-17
            .sort(byStartedDesc)
        : [],
    [activeTasks, terminalTasks, sessionId, ownerTitleById]
  );

  const [openKey, setOpenKey] = useState<string | null>(null);
  // 三级弹窗选中态(ref快照存id, 任务离保留窗后仍可按id拉存量steps) — 小欧-2026-12-21
  const [tertiarySel, setTertiarySel] = useState<{
    key: string;
    refId: string;
  } | null>(null);
  const tertiaryTask = tertiarySel
    ? (tasks.find((t) => t.taskKey === tertiarySel.key) ?? null)
    : null;
  // 同 kind 总数与逐条序号一趟遍历产出(原每图标 slice+filter 为 O(n²)) — 小欧 2026-12-12
  const { kindCount, serialByKey } = React.useMemo(() => {
    const kindCount = new Map<string, number>();
    const serialByKey = new Map<string, number>();
    tasks.forEach((t) => {
      const n = (kindCount.get(t.kind) ?? 0) + 1;
      kindCount.set(t.kind, n);
      serialByKey.set(t.taskKey, n);
    });
    return { kindCount, serialByKey };
  }, [tasks]);
  useEffect(() => {
    if (bgFloatSignal) setOpenKey(bgFloatSignal.taskKey);
  }, [bgFloatSignal]);

  // 终态移除淡出退场: store 保留窗清理(sweepStale 5s 精度)删终态项时, 图标以 350ms 原位淡出代替瞬间消失;
  // 只对"上一帧还在、本帧消失且原本就是终态"的项退场, 新任务诞生/活跃移除不误伤 — 小欧-2026-12-17
  const [exiting, setExiting] = useState<BgTaskView[]>([]);
  const prevTasksRef = useRef<BgTaskView[]>([]);
  // 检测退场项只依赖任务序列; 清理定时器拆到下方独立 effect(原挂本处, 淡出窗口内任何并发任务变化都会 clearTimeout 取消清理, exiting 项 DOM 永久残留) — 小欧-2026-12-17
  useEffect(() => {
    const gone = prevTasksRef.current.filter(
      (p) =>
        BG_TERMINAL.has(p.state) && !tasks.some((t) => t.taskKey === p.taskKey)
    );
    prevTasksRef.current = tasks;
    if (gone.length === 0) return;
    setExiting((cur) => [
      ...cur.filter((g) => !gone.some((x) => x.taskKey === g.taskKey)),
      ...gone,
    ]);
  }, [tasks]);

  // 退场清理定时器只依赖 [exiting]: 窗口内新退场批次到达会重置窗口(动画 forwards 已定格视觉, 无感), 到点全清 — 小欧-2026-12-17
  useEffect(() => {
    if (exiting.length === 0) return;
    const timer = window.setTimeout(() => setExiting([]), EXIT_FADE_MS);
    return () => window.clearTimeout(timer);
  }, [exiting]);

  // 切换会话即清退场残留: 终态淡出不跨会话漏影 — 小欧-2026-12-17
  useEffect(() => {
    setExiting([]);
  }, [sessionId]);

  // 渲染序列 = 真实任务 + 淡出退场项(原位), 统一 startedAt 降序: 退场图标不换位 — 小欧-2026-12-17
  const renderItems = React.useMemo(() => {
    const items = tasks.map((t) => ({ task: t, exiting: false }));
    if (exiting.length === 0) return items;
    const liveKeys = new Set(tasks.map((t) => t.taskKey));
    return [
      ...items,
      ...exiting
        .filter((t) => !liveKeys.has(t.taskKey))
        .map((t) => ({ task: t, exiting: true })),
    ].sort((a, b) => byStartedDesc(a.task, b.task));
  }, [tasks, exiting]);

  // 迟滞档角标重算驱动(三堂会审 P1): 订阅与图标本体同一共享秒拍(同拍同相, 消秒级不同步窗口),
  //  仅档位集合变化才 setState(不引入每秒全量重渲); 无运行中目标时不订阅 — 小欧-2026-12-17
  const [criticalKeys, setCriticalKeys] = useState<ReadonlySet<string>>(
    () => new Set<string>()
  );
  useEffect(() => {
    const hasFreshTarget = renderItems.some(
      (it) =>
        !it.exiting &&
        !BG_TERMINAL.has(it.task.state) &&
        it.task.state !== 'paused' &&
        !isEffectiveStale(it.task.state, it.task.stale)
    );
    const sync = (): void => {
      const next = new Set<string>();
      for (const it of renderItems) {
        if (it.exiting) continue;
        const t = it.task;
        if (BG_TERMINAL.has(t.state) || t.state === 'paused') continue;
        if (isEffectiveStale(t.state, t.stale)) continue;
        if (
          freshTierOf(
            bgTaskFreshAnchorMs(t),
            t.heartbeatIntervalS ?? DEFAULT_HEARTBEAT_INTERVAL_S
          ) === 'critical'
        )
          next.add(t.taskKey);
      }
      setCriticalKeys((prev) => {
        if (prev.size === next.size && [...next].every((k) => prev.has(k)))
          return prev;
        return next;
      });
    };
    sync();
    if (!hasFreshTarget) return;
    return subscribeFreshTick(sync);
  }, [renderItems]);

  // 显示数封顶(彻底去滚动): 取最新 BG_ICON_STRIP_CAP 项渲染, 更旧项以 +N 余量 chip 交代; 容器 overflow-x:hidden 兜底 — 北京老陈 2026-12-20 裁定, 小欧-2026-12-20
  const visibleItems = renderItems.slice(0, BG_ICON_STRIP_CAP);
  const hiddenOldCount = renderItems.length - visibleItems.length;

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: Spacing.LG,
        flex: 1,
        minWidth: 0,
        width: '100%',
        minHeight: ICON_STRIP_H, // 恒预留图标条高: 无任务/首个任务出现/最后一个消失顶栏高度不抖动 — 小强-2026-12-17
      }}
    >
      {renderItems.length > 0 && (
        <div
          style={{
            position: 'relative',
            flex: 1,
            minWidth: 0,
            display: 'flex',
            alignItems: 'stretch',
          }}
        >
          <div
            className="panel-scroll"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: Spacing.MD,
              overflowX: 'hidden', // 彻底去滚动: 无滚动条/无滚轮/无轨道空间, 超封顶仅极窄窗口兜底裁切(北京老陈 2026-12-20 裁定) — 小欧-2026-12-20
              overflowY: 'hidden',
              flex: 1,
              minWidth: 0,
              padding: `${ICON_STRIP_PAD_Y}px ${Spacing.XS}px`, // XS 纵向留白: 脉冲环外溢约 7px + 角标防裁切, 与 ICON_STRIP_H 同源 — 小强-2026-12-17
            }}
          >
            {visibleItems.map((it, i) => (
              <span
                key={it.exiting ? `exit-${it.task.taskKey}` : it.task.taskKey}
                className={it.exiting ? 'bg-icon-exit' : undefined}
                style={{
                  position: 'relative',
                  flexShrink: 0,
                  // 2026-12-13 小欧 - display:flex 让 PillTrigger 脱离行盒基线排布改走 alignItems:center 居中 (根因: PillTrigger inline-flex 按基线进父行盒, svg descent 使图标视觉偏上; 历次改内层无效 — 北京老陈令) — 小欧-2026-12-13
                  display: 'flex',
                  alignItems: 'center',
                  // 首图标自动左距: 图标群贴靠右侧新建会话按钮向左填充 — 小欧 2026-12-12
                  marginLeft: i === 0 ? 'auto' : undefined,
                }}
              >
                {it.exiting ? (
                  // 退场项纯视觉快照: 不渲染交互组件(浮层/键盘焦点/aria 全不可达), 灰化色与 inactive 阶段一致 — 小欧-2026-12-17
                  <span
                    aria-hidden
                    style={{
                      width: BG_TASK_ICON_BOX,
                      height: BG_TASK_ICON_BOX,
                      display: 'flex',
                      color: Colors.TEXT.WEAK,
                    }}
                  >
                    <BgTaskKindIcon
                      kind={it.task.kind}
                      color={Colors.TEXT.WEAK}
                    />
                  </span>
                ) : (
                  <>
                    <BgTaskIcon
                      task={it.task}
                      open={openKey === it.task.taskKey}
                      onOpenChange={(open) =>
                        setOpenKey(open ? it.task.taskKey : null)
                      }
                      onLocate={onLocateBgTask}
                      ownerTitle={
                        it.task.ownerTaskId
                          ? ownerTitleById.get(it.task.ownerTaskId)
                          : undefined
                      }
                      onActivate={
                        it.task.tertiaryRef
                          ? (k) => {
                              setOpenKey(null);
                              const t = tasks.find((x) => x.taskKey === k);
                              if (t?.tertiaryRef)
                                setTertiarySel({
                                  key: k,
                                  refId: t.tertiaryRef.id,
                                });
                            }
                          : undefined
                      }
                    />
                    {(kindCount.get(it.task.kind) ?? 0) > 1 && (
                      <span
                        aria-hidden
                        style={{
                          position: 'absolute',
                          bottom: 0, // 盒对齐 32px 命中盒边(与状态角标同右缘), 不再外溢 4px 防裁切/漂移 — 小强-2026-12-17
                          right: 0,
                          minWidth: BG_TASK_BADGE_BOX,
                          padding: `0 ${Spacing.XS / 2}px`,
                          borderRadius: Radius.DEFAULT,
                          fontSize: FontSize.CAPTION,
                          lineHeight: `${BG_TASK_BADGE_BOX}px`,
                          textAlign: 'center',
                          color: Colors.BG.PRIMARY,
                          // 序号角标色随状态分档(单源); 失联口径收口 isEffectiveStale(终态+stale 残留不误显失联橘红, 与图标本体同色) — 小欧-2026-12-17
                          background: bgTaskBadgeColor(
                            it.task.state,
                            isEffectiveStale(it.task.state, it.task.stale),
                            criticalKeys.has(it.task.taskKey)
                          ),
                        }}
                      >
                        {serialByKey.get(it.task.taskKey)}
                      </span>
                    )}
                  </>
                )}
              </span>
            ))}
            {hiddenOldCount > 0 && (
              <span
                role="note"
                title={`${hiddenOldCount} 个图标未显示（按最近优先保留）`}
                aria-label={`${hiddenOldCount} 个图标未显示`}
                style={{
                  flexShrink: 0,
                  display: 'flex',
                  alignItems: 'center',
                  color: Colors.TEXT.WEAK,
                  fontSize: FontSize.CAPTION,
                }}
              >
                +{hiddenOldCount}
              </span>
            )}
          </div>
        </div>
      )}
      <Button
        icon={<PlusOutlined />}
        onClick={onNewSession}
        size="small"
        type="primary"
        style={{
          flexShrink: 0,
          // 2026-12-13 小欧 - marginLeft:auto 钉死本按钮最右(北京老陈令: 新建会话必须最右侧不能动, 图标只准在其左侧向左生长): 无任务时图标区不渲染本声明独力推右; 有任务时 auto 被图标区 flex:1 吸收无叠加 — 小欧-2026-12-13
          marginLeft: 'auto',
        }}
      >
        新建会话
      </Button>
      <BgDelegateDrawer
        key={tertiarySel?.refId ?? 'none'}
        task={tertiaryTask}
        refId={tertiarySel?.refId ?? null}
        open={tertiarySel != null}
        onClose={() => setTertiarySel(null)}
      />
    </div>
  );
};

ChatToolbar.displayName = 'ChatToolbar';

export default ChatToolbar;
