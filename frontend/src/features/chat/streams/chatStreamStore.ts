// 会话级流运行时唯一真源——模块级单例 Store 持有 Map<sessionId, ChatStreamSession>、
//   SSE 连接、步骤与任务锚点。页面只订阅，卸载仅解绑（订阅者链表保证卸载不销毁流）。
//   状态写入唯一入口 commit()（SLAP：transport 只调 commit，不直写字段）。

// 编辑历史: 2026-09-29 21:37:55 小欧 - 新建: 会话级流运行时唯一真源(commit 唯一写入口/快照 bump/事件
//   emitEvent 双通道/终态资源释放/destroySession)。相对原稿 5 处修正: ①releaseUnsubscribed 改 console.info;
//   ②clearTimeout(null) 显式守卫; ③终态集抽为 TERMINAL_STATUSES+isTerminalStatus(DRY); ④断连接前置
//   intentionalAbort=true(防误判连接故障); ⑤新增 pumpDone 字段(空闲恢复依赖); sendMessage 返回 ResumeResult — 小欧-2026-09-29 21:37:55

// 编辑历史: 2026-09-29 22:47:10 小欧 - 补齐 heartbeatTs 落点 3 处: EMPTY_SNAPSHOT/toBackup/legacyToBackup
//   (快照迁移加入 heartbeatTs 后三处初始化未补齐致 tsc TS2741) — 小欧-2026-09-29 22:47:10
//
// 编辑历史: 2026-09-29 23:22:19 小欧 - 防退化修复: getClockSignals 改按会话缓存(零钟面锁死根因——
//   原每次新建 ref 对象, 组件层桥接 useMemo 缓存的 ZERO_CLOCK 被永久钉住)。新增会话字段 clockSignalsView
//   按会话惰性缓存、三字段全为活 getter, 与 executionStepsRefView 同模式(DRY) — 小欧-2026-09-29 23:22:19

// 编辑历史: 2026-09-30 10:35 小欧 - 根因修复后的死代码清理: 删 sendMessage 尾
//   `if (status==='idle'||'recovering') status='active'`(不可达——active 兜底已移入 sendStreamRequest 开篇,
//   本行执行时 status 必为终态/paused/failed/active) — 小欧-2026-09-30 10:35
// 编辑历史: 2026-09-30 14:30 小欧 - 删 clearCompleted 越权写瞬态标志；evictOverflow 查在飞工作；清理收敛单一出口；restore 改展开式
// 编辑历史: 2026-09-30 18:14:06 小欧 - 守卫修复（复核确认的实质项）：
//   resume 补退避窗口守卫（reconnectTimeout≠null 回读当前态），防 restore 覆盖在飞状态致序号倒退 + 提前 GET；
//   sendMessage 补空串守卫（return 'idle'），禁 ensureSession 造 '' 鬼会话，与 resume/stop 对称 — 小欧-2026-09-30 18:14:06
// 编辑历史: 2026-10-01 小欧 - 修复备份锚点: ①toBackup 补 lastBizTs/lastDataTime(静默升档判据);
//   ②新增 findLiveTask(sessionId,excludeTaskId) 抽 DB 权威"近300s在跑"判定, attachActiveTask/resume 共用(DRY) — 小欧-2026-10-01
// 编辑历史: 2026-10-03 小欧 - lastContextLinkMode 改名 linkEnabled: boolean(保留, 非删除 ——
//   它随备份落盘、随恢复还原, 是重连/回放天然带值的前提); sendMessage 第3参 mode 改 linkEnabled: boolean,
//   落 d.linkEnabled; sendStreamRequest 调用去第三参。 — 小欧-2026-10-03
// 编辑历史: 2026-10-05 22:16:38 小欧 - 新增 getActiveSessionStatusList 导出：列出「status 非终态且非 idle」的会话，
//   供 History 页在跑指示器做唯一对外查询口。各会话仍可独立 subscribe 驱动 UI 重渲染，无新事件、无新接口 — 小欧-2026-10-05
// 编辑历史: 2026-10-06 小欧 - 取消等帧看门狗并入本单一出口(否则终态释放后残留定时器仍会打 DB);
//   终态帧到达即撤看门狗并释放全套流资源; 看门狗超时兜底 DB 权威落状态; 终态帧 outcome 不再恒写 completed。 — 小欧-2026-10-06
// 编辑历史: 2026-10-21 小杨 - 新增引用台账（每会话 ≤50 条，新者前，只存路径不存正文）+
//   消息可带引用条目（refs 与消息同批上行） — 小杨-2026-10-21
// 编辑历史: 2026-10-21 小杨 - 台账改为 start 帧按真实 taskId 绑定（删空串/最新批次兜底） — 小杨-2026-10-21
// 编辑历史: 2026-10-22 小欧 - 引用台账入快照并随备份落盘: ①EMPTY_SNAPSHOT/bump/SNAPSHOT_KEYS 补 sentRefLedger;
//   ②toBackupOf 落盘; ③restore 补 sentRefLedger ?? []; ④SentRefLedgerEntry 类型迁至 chatStreamTypes — 小欧-2026-10-22
// 编辑历史: 2026-10-30 小欧 - 取消等帧看门狗与资源释放解耦: 原 settleCancelByDb 看门狗到期清连接,
//   掐断取消终态帧唯一送达通道(后端取消收敛需等 provider read_timeout 120~200s); 改到期只落状态,
//   由帧到达(settleCancelByFrame)或连接自然结束释放; 判据由"timer 非空"改"status 已取消" — 小欧-2026-10-30
// 编辑历史: 2026-10-30 小欧 - 批2/批3: ①带 refs 时禁用附着(D8: 引用属当轮任务);
//   ②发送台账改 wire 投影(toWireRef, 含 kind/size), 供 refs_blocked 重建 chips;
//   ③新增 restoreSentRefs(延后一拍重建, 避开输入框 clear) — 小欧-2026-10-30
// 编辑历史: 2026-10-30 小欧 - 批3收尾: ①interject 不再 finally 清 pendingSentRefs(只 throw 时清,
//   否则 refs_blocked 帧异步到达时台账已空, chips 丢失); ②restoreSentRefs 去 0ms 延迟(输入框改按
//   id 精确移除, 重建条目是新 id 不会被踩); ③toWireRef 改从 refs/identity 导入(投影归 refs 域) — 小欧-2026-10-30
// 编辑历史: 2026-11-03 06:40:41 小欧 - 多流挑选口径: 先比业务帧再比三线最大(原三线同权, 静默流刚发心跳会盖过
//   正在出数的流, 顶栏误报"流迟滞"); "在跑"判据收口到 isRunningStatus, 与历史页角标共用一份 — 小欧-2026-11-03
// 编辑历史: 2026-11-03 12:20 小欧 - 退订宽限期到不再无条件写 idle: settleReleasedSession 回读 chat_tasks 权威态
//   (非终态继续 60s 复核, releasedTimer 单飞); resume 改 detachResumeStream 建连即返回 — 小欧-2026-11-03
// 编辑历史: 2026-11-03 12:31:00 小欧 - findLiveTask 增 maxAgeMs(发送去重 300s / 恢复不限龄); StreamPulse 增 released,
//   顶栏分出第 9 档 detached, 释放后不再谎报"连接中" — 小欧-2026-11-03
// 编辑历史: 2026-11-03 12:58:00 小欧 - 顶栏主语收口为「当前会话」: 删 isBetterPick/lastActivityOf 与 activeSessions,
//   历史页角标仍走 getActiveSessionStatusList 独立表达 — 小欧-2026-11-03
// 编辑历史: 2026-11-03 16:40 小欧 - 状态词表收口: 新增 toStreamStatus 归一 DB 词表(executing→active), 删
//   activeSessions/others 与 releasedAt 判据(改 settledAt), 复核改轻量单任务读+预算, maxAgeMs 用 Infinity — 小欧-2026-11-03
// 编辑历史: 2026-11-18 小欧 - 引用整改: pushSentRefs 丢弃无 path 的引用(原补 '' 入台账,
//   渲染出点不动的空 chip 并随快照上传后端空 path 条目) — 小欧-2026-11-18
// 编辑历史: 2026-11-18 小沈 - interjectMessage 成功后把插话 refs 追加进目标运行任务的台账:
//   原仅首发(start 帧)pushSentRefs, 插话引用上行后无台账落点, 任务「本轮引用」缺插话的引用/图片 — 小沈-2026-11-18
// 编辑历史: 2026-11-18 小沈 - refs_blocked 被拒引用从台账剔除(dropSentRefs, 同键只删最新一条);
//   插话台账改为 POST 前入账(阻断帧必能看到条目)、失败回撤; SentRefInput/台账条目补 kind 透传 — 小沈-2026-11-18
// 编辑历史: 2026-11-18 小沈 - 续跑重锚定统一: resume 锚点纠正分支补清 lastSeq/steps/response
//   (原只改 taskId 保留旧 lastSeq → after_seq 对不上新任务 seq 0 起的事件, 续跑执行中刷新后不滚动);
//   与 attachOrphanTask 的清理抽为 reanchorToTask 共用 — 小沈-2026-11-18
// 编辑历史: 2026-11-18 商量 - pendingQuestion 入会话快照+acknowledgeQuestion(供切会话恢复与提交后清窗); 清窗按 questionId 守卫, 防旧问询的异步回调误清新问题 — 商量-2026-11-18
// 编辑历史: 2026-11-19 小欧 - scheduleList 入会话快照(EMPTY_SNAPSHOT/SNAPSHOT_KEYS/toBackupOf/restore/legacy 五处)
//   与 setScheduleList action: notice(kind=schedule) 写清单, 刷新恢复; 清单唯一来源, 不再从步骤流派生 — 小欧-2026-11-19
// 编辑历史: 2026-11-19 小欧 - 新增 hasPendingInteraction 纯函数: HITL授权/question问询等待唯一判据, 暂停按钮 handler 拦截与 UI 置灰共用 — 小欧-2026-11-19
// 编辑历史: 2026-11-22 商量 - clearSteps 补清 scheduleList: scheduleList 是任务级状态, 新任务边界须随 metaFrames 一并重置,
//   否则上个任务的执行计划残留到新任务(taskinfo 位置2计划卡片不复位); 与 metaFrames 同因同补 — 商量-2026-11-22
// 编辑历史: 2026-11-24 商量 - 生命周期信封驱动即时重锚定: 新增 handleLifecycleEvent 处理 task_started/task_ended/hitl_pending/hitl_settled,
//   sessionEventsStore 变更触发 attachOrphanTask 对账, 替代 ChatPage 每 3 秒查库轮询
// 编辑历史: 2026-11-25 小欧 - onTaskStarted 补陈旧信封守卫: 首连 last_event_id=0 会补发 ring 内历史 task_started,
//   比当前锚点更早的信封不得抢锚点(否则清掉在跑任务 steps/lastSeq 并停在已终态任务), 用 serverTaskStartedAt 判定 — 小欧-2026-11-25
// 编辑历史: 2026-12-04 小欧 - 根治后台完成前端卡死: 新增 reconcileSession(DB 权威对账)+settle(终态唯一出口),
//   task_started 走直接锚定(事件自带 task_id/DB 落库无关), 其余信封走 DB 对账兜底; 并发信号合并尾部(dirty+150ms 再查) — 小欧-2026-12-04
// 编辑历史: 2026-12-04 小欧 - 终态写权/接流权全链路收敛:
//   ①接流唯一闸门 attachTaskStream(断旧流→重锚→等旧泵与在飞续传真退出→再复位→接新流), 换锚复位唯一真源
//     resetTaskStreamState(补 scheduleList, 与 clearSteps 同口径), attachActiveTask/resume 锚点纠正共用;
//   ②续传单飞由 resumeDone 句柄承载(替代 resumeInFlight 布尔, 一事实一字段), 供接流闸门确定性等待;
//   ③settle 改 sessionId 入口, 且只在无活流时收敛终态——活流 final 帧是正文/步骤唯一送达通道,
//     抢写终态会让 onComplete 的终态守卫丢弃该帧;
//   ④对账双闸: isProcessing 在 await 之后复核(防 await 期间用户开始发送), 活流在飞不抢终态写权;
//   ⑤删零调用 attachOrphanTask(YAGNI 残留), 150ms 提为 RECONCILE_DEFER_MS — 小欧-2026-12-04

// 编辑历史: 2026-12-04 小欧 - 历史归属订正: 上文 11-18/11-24 两条所记 attachOrphanTask 是当时事实(该薄包装
//   直到 12-04 才删), 依据「编辑历史只追加不改写」恢复原文, 现状由本条与上条说明: 对账走 reconcileSession,
//   换锚统一到 attachTaskStream, reanchorToTask 由 attachActiveTask/resume 锚点纠正共用 — 小欧-2026-12-04
// 编辑历史: 2026-12-04 小欧 - 并发正确性与单一出口:
//   ①kickStream 补换锚代次守卫 anchorSeq: 等旧泵/在飞续传期间若又换锚, 旧代次的 then 不得再复位
//     ——原会二次 resetTaskStreamState 清掉新代次已收的 seq/steps(步骤重复渲染);
//   ②resumeStreamRequest 早退不建句柄: 抽 precheckResume 前置判定, 早退(pending_draft/recovering)直接返回,
//     不再留一个微任务的有效期 resumeDone, 防 hasInflightWork/对账闸②同 tick 误判"续传在飞";
//   ③断旧流单一出口: clearCompleted/purgeSessionEntry 改调 cutOldStream, 删三处手抄 — 小欧-2026-12-04
// 编辑历史: 2026-12-16 小欧 - 会话任务集合键对齐后端 items

import type { ExecutionStep } from '@/types/execution';
// 2026-10-21 小杨 - refs 随消息上行（类型来自 types/chat，勿在本文件另立形状）
import type { ChatRefPayload } from '@/types/chat';
import type { MutableRefObject } from 'react';
import { emptyMetaFrames } from '@/types/sse'; // 值函数必须值 import（type-only 不可调用）
import type { ClockSignals } from '@/types/sse';
import type {
  SessionSnapshot,
  SentRefLedgerEntry, // 2026-10-22 小欧 - 类型自本地迁出 chatStreamTypes，本地引用仍需 import
  ScheduleItem, // 2026-11-19 小欧: schedule notice 清单
  StreamBackup,
  StreamEvent,
  StreamStatus,
  ReconnectStatus,
  ResumeResult,
} from './chatStreamTypes'; // 类型唯一定义处
import {
  load as backupLoad,
  save as backupSave,
  remove as backupRemove,
  saveDraft,
  isAnchorGroupIntact,
} from './chatStreamPersistence';
import {
  sendStreamRequest,
  resumeStreamRequest,
  readAuthoritativeTask,
  postInterject, // 2026-10-07 小欧 - 插话投递(独立于 sendStreamRequest, 不掐断运行中流)
} from './chatStreamTransport';
import { sessionApi } from '@/services/api/session.api'; // 2026-11-03 小欧 - 退订后轻量复核单任务状态
import { toWireRef, refKeyOf } from '@/features/refs/identity'; // wire 投影/引用同键(台账剔除被拒引用复用, 归 refs 域) — 小沈-2026-11-18
import {
  composerRefStore,
  newRefId,
  refNoticeStore,
} from '@/features/refs/store';
import { refsBlockedDraftStore } from '../utils/refsBlockedDraft'; // refs_blocked 草稿回填通道 — 小欧-2026-10-30
import { taskControlApi, sessionTaskApi } from '@/services/api/task.api';
import type { SessionTaskItem } from '@/services/api/task.api';

/** 终态状态集（3.10.1 权威口径）：completed/failed/cancelled 由 chat_tasks 与 final 帧共同决定 */
export const TERMINAL_STATUSES = ['completed', 'failed', 'cancelled'] as const;

/** 2026-09-30 08:31 小欧 - 终态条目内存保留时长（沿用原 10 分钟口径）。
 *  仅删内存条目，sessionStorage 备份不受影响——重开该会话按备份正常恢复。 */
const TERMINAL_TTL_MS = 600_000;

/** 2026-09-30 08:31 小欧 - 内存会话条目容量上限。
 *  超出时按"可回收时刻"先后 LRU 淘汰；活跃（在飞/非终态）与被订阅的会话永不被淘汰。 */
const MAX_SESSIONS = 32;

/** 2026-10-06 22:52 小欧 - 取消后等终态帧的看门狗时长。
 *  取 5s：后端实测在同一秒内就推 final(cancelled)（日志 22:37:39），5s 已是数量级冗余；
 *  超时即转 DB 权威兜底，故宁短勿长（用户等的是「已取消」三个字，不是 5 秒）。 */
const CANCEL_FRAME_TIMEOUT_MS = 5_000;

/** 2026-11-03 小欧 - 「已释放但后端仍在跑」的复核间隔: 释放只断客户端连接, 任务是否结束以 chat_tasks 为准,
 *  非终态按本间隔回读, 直到终态或重新订阅, 否则顶栏/角标会长期显示"运行中"。 */
const RELEASED_RECHECK_MS = 60_000;

/** 2026-11-03 小欧 - 后台复核预算(次数), 超限即回收内存条目: 非终态条目不可淘汰且每分钟打一次后端。
 *  "系统里还有没有在跑"由 /sessions/tasks/running 表达, 回收不丢信息。30 次 = 半小时。 */
const RELEASED_RECHECK_MAX = 30;

export function isTerminalStatus(status: string): boolean {
  return (TERMINAL_STATUSES as readonly string[]).includes(status);
}

/** 2026-11-19 小欧 - 弹窗等待唯一判据: HITL 授权(pendingAuthorization)或 question 问询(pendingQuestion)
 *  任一非空即 agent 正等用户交互; 暂停按钮的 handler 拦截与 UI 置灰共用此判据(单一真源, DRY)。 */
export function hasPendingInteraction(
  snapshot: SessionSnapshot | null | undefined
): boolean {
  return Boolean(snapshot?.pendingAuthorization || snapshot?.pendingQuestion);
}

/** 2026-11-03 小欧 - 「在跑」四态(与终态/idle 互补), 供映射表声明 Record<RunningStreamStatus, ...>:
 *  漏键即编译错误; 上一轮 'executing' 查不到键致角标整片静默消失, 正是 Record<string,...> 放过了 undefined。 */
export const RUNNING_STATUSES = [
  'active',
  'paused',
  'recovering',
  'retrying',
] as const;
export type RunningStreamStatus = (typeof RUNNING_STATUSES)[number];

const RUNNING_STATUS_SET: ReadonlySet<string> = new Set(RUNNING_STATUSES);

/** 2026-11-03 06:40:41 小欧 - 「在跑」唯一判据: 顶栏流灯计数与历史页角标共用(原两处各写一遍)。
 *  2026-11-03 小欧 - 改真类型守卫(显式成员表): 排除式对未知字符串恒 true 且收窄不了类型; 未知值统一在 toStreamStatus 收敛。 */
export function isRunningStatus(status: string): status is RunningStreamStatus {
  return RUNNING_STATUS_SET.has(status);
}

/** DB 状态词表 → 前端 StreamStatus 的唯一映射表 — 2026-11-03 小欧
 *  chat_tasks 用 executing/completed/failed/cancelled, 前端用 active/...: 仅 executing↔active 改名, 其余同名直通。 */
const DB_STATUS_MAP: Record<string, StreamStatus> = {
  executing: 'active',
  idle: 'idle',
  active: 'active',
  paused: 'paused',
  retrying: 'retrying',
  recovering: 'recovering',
  completed: 'completed',
  failed: 'failed',
  cancelled: 'cancelled',
};

/** 未知 DB 状态按值去重告警(只报一次, 避免 1s 采样刷屏) — 2026-11-03 小欧 */
const warnedDbStatuses = new Set<string>();

/** 2026-11-03 小欧 - DB 词表 → 前端 StreamStatus 的唯一归一入口(消费方只认一套词汇)。
 *  未知值按"在跑"处理(不谎报已结束)并按值去重告警一次, 后端新增状态值时控制台立刻可见。 */
export function toStreamStatus(dbStatus: string): StreamStatus {
  const hit = DB_STATUS_MAP[dbStatus];
  if (hit) return hit;
  if (!warnedDbStatuses.has(dbStatus)) {
    warnedDbStatuses.add(dbStatus);
    console.warn(
      `[Store] 未知的 chat_tasks.status=${dbStatus}, 已按 active 处理; ` +
        `后端若新增状态值, 需同步 chatStreamStore.DB_STATUS_MAP`
    );
  }
  return 'active';
}

/** 内存在跑会话的唯一查询口(供 runningTasksStore 与后端快照合并): 判据 isRunningStatus, 返回快照不返引用。
 *  2026-11-03 小欧 - 补 taskId/startedAt: 合并需要"这条内存任务是否新于后端快照"的判据。 */
export function getActiveSessionStatusList(): Array<{
  sessionId: string;
  taskId: string | null;
  status: StreamStatus;
  startedAt: number;
}> {
  const out: Array<{
    sessionId: string;
    taskId: string | null;
    status: StreamStatus;
    startedAt: number;
  }> = [];
  sessions.forEach((s) => {
    if (!isRunningStatus(s.status)) return;
    out.push({
      sessionId: s.sessionId,
      taskId: s.serverTaskId,
      status: s.status,
      startedAt: s.serverTaskStartedAt,
    });
  });
  return out;
}

export interface StreamPulse {
  active: boolean;
  sessionId: string | null;
  status: StreamStatus;
  reconnectStatus: ReconnectStatus;
  isReceiving: boolean;
  serverTaskId: string | null;
  /** 读循环是否在飞(响应头已到、已开始收帧)。false=请求已发出但事件流未建立 */
  pumpActive: boolean;
  /** 2026-11-03 小欧 - 本页确已释放实时连接(settleReleasedSession 已 abort)但后端任务仍在跑: 与
   *  "请求已发出、尚未收帧"(pumpActive=false)分开, 判据用 settledAt(releasedAt 在退订即置位)。 */
  released: boolean;
  heartbeatTs: number;
  /** 最近一个业务帧（chunk/action/observation/stats…，不含 `: ping`）的时间 */
  lastBizTs: number;
  lastDataTime: number;
}

/** 2026-11-03 小欧 - 顶栏主语哨兵: 不在会话页 → 取「开跑最晚且仍在跑」的任务所在会话(会话 id 恒为 uuid, 不撞值)。 */
export const LATEST_RUNNING = 'latest-running';

/** 顶栏三件的主语: 具体会话 id / null(无任务) / LATEST_RUNNING(最新在跑) */
export type PulseSubject = string | null;

/** 候选集 = 此刻仍在跑的任务, 按任务开跑时刻(不可变)降序, 平局按 taskId 字典序, 口径只此一处。
 *  2026-11-03 小欧 - 只在「任务开跑」「任务结束」两个真实事件上换主语, 不随输出/落库抖动。 */
function runningSessions(): ChatStreamSession[] {
  const out: ChatStreamSession[] = [];
  sessions.forEach((s) => {
    if (isRunningStatus(s.status)) out.push(s);
  });
  out.sort(
    (a, b) =>
      b.serverTaskStartedAt - a.serverTaskStartedAt ||
      (b.serverTaskId ?? '').localeCompare(a.serverTaskId ?? '')
  );
  return out;
}

function pickSubject(
  subject: PulseSubject,
  running: ChatStreamSession[]
): ChatStreamSession | undefined {
  if (subject === LATEST_RUNNING) return running[0];
  const s = subject ? sessions.get(subject) : undefined;
  return s && isRunningStatus(s.status) ? s : undefined;
}

/** 2026-11-03 小欧 - 系统级在跑任务的最小视图(顶栏合成用): 只带会话/任务/状态三件,
 *  来源是 runningTasksStore 的合并结果 —— 本文件不认识那个模块, 结构类型即可(避免循环依赖)。 */
export interface RunningRef {
  sessionId: string;
  taskId: string;
  status: StreamStatus;
}

/** 空态脉冲(无任务): 常量对象, 让"无任务"每次返回同一引用, 采样侧不做无谓重渲 */
const EMPTY_PULSE: StreamPulse = {
  active: false,
  sessionId: null,
  status: 'idle',
  reconnectStatus: 'idle',
  isReceiving: false,
  serverTaskId: null,
  pumpActive: false,
  released: false,
  heartbeatTs: 0,
  lastBizTs: 0,
  lastDataTime: 0,
};

/** 内存会话 → 脉冲快照(唯一映射口) */
function pulseOf(s: ChatStreamSession): StreamPulse {
  return {
    active: true,
    sessionId: s.sessionId,
    status: s.status,
    reconnectStatus: s.reconnectStatus,
    isReceiving: s.isReceiving,
    serverTaskId: s.serverTaskId,
    pumpActive: s.pumpActive,
    released: s.settledAt !== null,
    heartbeatTs: s.heartbeatTs,
    lastBizTs: s.lastBizTs,
    lastDataTime: s.lastDataTime,
  };
}

/** 2026-11-03 小欧 - 顶栏三件(圈圈/钟面/胶囊)的唯一挑选口: 会话页→页面发布的会话, 非会话页→开跑最晚且仍在跑的任务。
 *  2026-11-03 小欧 - 增 systemRunning(后端快照 ∪ 内存): 内存表刷新即空会谎报"无任务"; 本页无连接时置 released=true。 */
export function buildStreamPulse(
  subject: PulseSubject = null,
  systemRunning: RunningRef[] = []
): StreamPulse {
  const target =
    subject === LATEST_RUNNING
      ? systemRunning[0] // 已按开跑时刻降序, 首条即"开跑最晚且仍在跑"
      : subject
        ? systemRunning.find((t) => t.sessionId === subject)
        : undefined;
  if (target) {
    const local = sessions.get(target.sessionId);
    if (
      local &&
      (local.serverTaskId === target.taskId || isRunningStatus(local.status))
    ) {
      return isRunningStatus(local.status) ? pulseOf(local) : EMPTY_PULSE;
    }
    return {
      active: true,
      sessionId: target.sessionId,
      status: target.status,
      reconnectStatus: 'idle',
      isReceiving: false,
      serverTaskId: target.taskId,
      pumpActive: false,
      released: true, // 本页没有这条连接, 与"已发请求未收帧"必须分开
      heartbeatTs: 0,
      lastBizTs: 0,
      lastDataTime: 0,
    };
  }
  const picked = pickSubject(subject, runningSessions());
  return picked ? pulseOf(picked) : EMPTY_PULSE;
}

/** 2026-09-30 07:58 小欧 - 会话状态 → ResumeResult 单一判定口。
 *  sendMessage 尾与 resume 活流守卫共用同一口径（DRY：终态/非终态二分只写一次，不两处各抄一遍）。 */
function resumeResultOf(s: ChatStreamSession): ResumeResult {
  return s.status === 'completed' || isTerminalStatus(s.status)
    ? 'terminal'
    : 'recovering';
}

/** 2026-09-30 07:58 小欧 - 该会话是否有在飞工作（活流守卫判据，单一判定口）。
 *  只认三个瞬态标志：读循环在飞(pumpActive)/发送在途(isProcessing)/续传在途(resumeDone 句柄非空)——
 *  三者各自在对应流程收尾时复位，能精确覆盖"状态正在被写"的所有窗口。
 *  刻意不认 isConnected：它非瞬态，仅在终态与错误路径才置 false，断线后残留 true，
 *  用它判活会把断线待重连的会话误判为活流，从而跳过本该做的恢复（实测 8 项重连用例转红）。 */
function hasInflightWork(s: ChatStreamSession): boolean {
  return s.pumpActive || s.isProcessing || s.resumeDone !== null;
}

/** 对账并发协调: inFlight=在飞 Promise(并发复用), dirty=在飞期间新信号(合并尾部再跑一次) — 小欧-2026-12-04 */
const reconcileInflight = new Map<string, Promise<boolean>>();
const reconcileDirty = new Set<string>();
/** 并发信号尾部重查的等待时长：后端 publish(task_started) 在 insert_task 之前(同协程毫秒级)，
 *  等一拍再查才能看到新任务落库；纯调度延时，不参与任何业务判定 — 小欧-2026-12-04 */
const RECONCILE_DEFER_MS = 150;

/** 断旧流句柄：abort 旧控制器 + 中止旧轮询(轮询只认 pollSignal 对象)，不动 isProcessing
 *  —— 发送路径正持 isProcessing 锁，不能在此越权复位 — 小欧-2026-12-04 */
function cutOldStream(s: ChatStreamSession): void {
  s.intentionalAbort = true;
  s.abortController?.abort();
  s.abortController = null;
  s.pollSignal.aborted = true;
}

/** 解闩旧会话卡死态(final 帧丢失残留的闩锁): 断旧流+清闩锁, 不写 status(由 reanchorToTask 置 active) — 小欧-2026-12-04 */
function releaseLocks(s: ChatStreamSession): void {
  cutOldStream(s);
  clearSessionTimers(s);
  s.isReceiving = false;
  s.isConnected = false;
  s.isProcessing = false;
  s.pendingMessage = null;
  s.reconnectStatus = 'idle';
  s.reconnectAttempts = 0;
  s.hitlWaitingKeys.clear();
}

const EMPTY_SNAPSHOT: SessionSnapshot = Object.freeze({
  serverTaskId: null,
  lastSeq: -1,
  executionSteps: [],
  currentResponse: '',
  metaFrames: emptyMetaFrames(),
  usageAccum: { prompt: 0, completion: 0, total: 0 },
  isReceiving: false,
  isConnected: false,
  status: 'idle' as StreamStatus,
  pendingAuthorization: null,
  // 2026-11-18 商量: question 阻塞问询原始载荷(与 HITL 等待语义相同, 快照入参)
  pendingQuestion: null,
  // 2026-11-19 小欧: schedule 清单(schedule notice 写入, 刷新恢复)
  scheduleList: null,
  reconnectStatus: 'idle' as const,
  // 2026-09-29 22:47:10 小欧 - 0 = 未收到心跳（与 ZERO_CLOCK 钟面恒 0 同口径）
  heartbeatTs: 0,
  // 2026-10-22 小欧 - 引用台账入快照（响应式 + 可落盘）
  sentRefLedger: [],
});

/** render 期零信号（无 session 不创建；钟面恒 0——真实 heartbeatTs 0=未收到） */
const ZERO_CLOCK: ClockSignals = {
  lastBizTsRef: {
    get current() {
      return 0;
    },
    set current(_v: number) {
      /* 只读零信号 */
    },
  } as MutableRefObject<number>,
  lastDataTsRef: {
    get current() {
      return 0;
    },
    set current(_v: number) {
      /* 只读零信号 */
    },
  } as MutableRefObject<number>,
  heartbeatTs: 0,
};

// 2026-09-30 08:44:31 小欧 - render 期"缺会话"活视图（按 id 缓存）。
//   病根：getExecutionStepsRef 原无条件 ensureSession，与「getSnapshot 路径绝不创建」相悖；
//   useChatStreamSession 又在 render 期显式 ensureSession（该行已删）。二者使组件首渲染即在 Store
//   里建出会话条目——render 会被丢弃时这些条目纯属泄漏，且会挤占 MAX_SESSIONS 容量。
//   设计：缺会话时返回**按 id 缓存的活视图**——getter 每次经 sessions.get(id) 现取，
//   故同一对象在会话出现后自动开始报告真值，既满足"render 不创建"，又不会像冻结零信号那样
//   把 useChatStreamSession 的 waitClock useMemo([id, heartbeatTs]) 永久钉在零钟面上。
//   回收：会话一创建即从本表移除（真视图 s.clockSignalsView / s.executionStepsRefView 接管），
//   evictSession / destroySession 删除条目时同步移除。
//
// 2026-09-30 小欧 - 补回收上限：本表对"永不建运行时"的 id 只进不出、无回收路径；
//   上限复用 MAX_SESSIONS，条目为可重建派生视图故超限整表清空而非 LRU
const MAX_MISSING_VIEWS = MAX_SESSIONS;
const missingViews = new Map<
  string,
  { clock: ClockSignals; steps: { current: ExecutionStep[] } }
>();

/** 钟面活视图：三个字段全为 getter，写入经 commit 回真会话；会话不存在时写为 no-op（禁凭空建会话） */
function makeClockView(
  resolve: () => ChatStreamSession | undefined
): ClockSignals {
  return {
    lastBizTsRef: {
      get current() {
        return resolve()?.lastBizTs ?? 0;
      },
      set current(v: number) {
        const s = resolve();
        if (s)
          commit(s, (d) => {
            d.lastBizTs = v;
          });
      },
    } as MutableRefObject<number>,
    lastDataTsRef: {
      get current() {
        return resolve()?.lastDataTime ?? 0;
      },
      set current(v: number) {
        const s = resolve();
        if (s)
          commit(s, (d) => {
            d.lastDataTime = v;
          });
      },
    } as MutableRefObject<number>,
    get heartbeatTs() {
      return resolve()?.heartbeatTs ?? 0;
    },
  };
}

/** 步骤活视图：与 makeClockView 同模式（DRY，不引第二套抽象） */
function makeStepsView(resolve: () => ChatStreamSession | undefined): {
  current: ExecutionStep[];
} {
  return {
    get current() {
      return resolve()?.executionSteps ?? [];
    },
    set current(v: ExecutionStep[]) {
      const s = resolve();
      if (s)
        commit(s, (d) => {
          d.executionSteps = v;
        });
    },
  };
}

/** 取（并按 id 缓存）缺会话视图；空 id 直接用 ZERO_CLOCK——无 id 即无会话，且 id 变化本身会让 memo 重算 */
function missingViewsOf(sessionId: string): {
  clock: ClockSignals;
  steps: { current: ExecutionStep[] };
} {
  let v = missingViews.get(sessionId);
  if (!v) {
    // 2026-09-30 小欧 - 超上限整表清空（本表为可重建派生视图，清空不丢真实数据）
    if (missingViews.size >= MAX_MISSING_VIEWS) missingViews.clear();
    const resolve = (): ChatStreamSession | undefined =>
      sessions.get(sessionId);
    v = { clock: makeClockView(resolve), steps: makeStepsView(resolve) };
    missingViews.set(sessionId, v);
  }
  return v;
}

/** 发送时的轻量引用（只带展示与定位字段，不带上行正文）— 小杨-2026-10-21 */
export interface SentRefInput {
  label: string;
  path?: string;
  lineRange?: { start: number; end: number } | null;
  /** 2026-11-18 小沈 - 种类随台账透传(URL 条目点击开外链) */
  kind?: 'file' | 'selection' | 'attachment' | 'url';
}

/**
 * 引用台账条目 —— 2026-10-22 小欧 - 类型已迁至 chatStreamTypes.ts（类型单一真源），
 *   此处 re-export 保持既有 import 路径不断（chatStreamStore 侧调用方零改动）。
 */
export type { SentRefLedgerEntry } from './chatStreamTypes';

/** 台账上限（每会话 50 条，新者前）— 小杨-2026-10-21 */
const SENT_REF_LEDGER_LIMIT = 50;

export interface ChatStreamSession extends SessionSnapshot {
  sessionId: string;
  revision: number;
  /** 2026-11-03 小欧 - 当前任务开跑时刻(epoch ms, 0=未知), 顶栏「最新任务」的唯一排序键: 取任务自身常量
   *  (开跑时刻/DB created_at), 用会话 updated_at 排序会因两条任务交替写库来回翻, 即"图标打架"。 */
  serverTaskStartedAt: number;
  // 锚点组（备份落盘口径，四元组 + 接收中标记已在 SessionSnapshot 内）
  pendingMessage: {
    clientMessageId: string;
    content: string;
    state: 'queued' | 'sent';
  } | null;
  linkEnabled: boolean;
  allowInterject: boolean; // 2026-10-07 小欧 - 会话快照字段(供 transport 直读)
  /**
   * 引用台账（2026-10-21 小杨）
   * 语义：**只存路径不存正文**（正文当轮即弃，路径才是长期有效信息），
   *   点击时现场重读盘面（恢复的是"引用意图"，不是 2MB 旧快照）。
   * 落盘口径：随会话 transient 链走，**不入 chatHistory 库**。
   */
  sentRefLedger: SentRefLedgerEntry[];
  /** 本次发送携带的引用(wire 形态; start 帧拿到 taskId 后写入台账并清空)。
   *  2026-10-30 小欧: 由 wire 投影承载(kind/label/path/lineRange/size), refs_blocked 时原样重建 chips。*/
  pendingSentRefs: ChatRefPayload[] | null;
  /** refs_blocked 时回填给输入框的正文(仅首发路径写入; 插话路径置 null, 免得把首条消息填回输入框)
   *  —— 2026-10-30 小欧 R6-1 */
  pendingSentRefsDraft: string | null;
  /** HITL 待确认请求属流状态，保证非激活视图/多 Tab 下弹窗与 confirmId 归属正确 */
  hitlWaitingKeys: Set<string>;
  // 连接与定时器资源句柄（clearAllTimers 五件套：idle/firstChunk/reconnect/saveSteps/intentionalAbort）
  abortController: AbortController | null;
  idleTimeout: number | null;
  firstChunkTimeout: number | null; // 180s 头超时
  reconnectTimeout: number | null; // 指数退避延时
  saveStepsTimer: number | null; // 5s 防抖落盘
  intentionalAbortTimer: number | null;
  pollSignal: { aborted: boolean };
  reconnectAttempts: number;
  isProcessing: boolean; // 发送防重
  intentionalAbort: boolean;
  lastDataTime: number;
  lastBizTs: number;
  heartbeatTs: number;
  pendingSteps: ExecutionStep[];
  flushScheduled: boolean; // rAF flush 去重
  pumpActive: boolean; // 读循环单飞标志，防双 pump
  /** 2026-09-29 小欧：在飞读循环的完成 promise（空闲恢复 recoverFromIdle 断旧读后 await 它再续传，
   *  否则 pumpActive 单飞守卫会把空闲超时恢复永久弹回 'recovering'） */
  pumpDone: Promise<ResumeResult> | null;
  /** 在飞续传的完成 promise（单飞 + 句柄，存在 ⟺ 续传在飞）：
   *  换任务接流时必须等它真正退出，否则 resumeStreamRequest 的单飞守卫会把新任务弹回 'recovering'
   *  → 新任务已锚定却无人接流，直到刷新 — 小欧-2026-12-04 */
  resumeDone: Promise<ResumeResult> | null;
  /** 换锚代次：每次 reanchorToTask 自增。kickStream 异步续接时比对代次，
   *  过期代次不得再复位状态（等待期间可能已换到更新的锚点）— 小欧-2026-12-04 */
  anchorSeq: number;
  // 订阅与快照
  snapshot: SessionSnapshot;
  listeners: Set<() => void>;
  eventListeners: Set<(e: StreamEvent) => void>;
  /** 无人订阅回收的宽限起点（epoch ms）；null 表示当前有订阅者 */
  releasedAt: number | null;
  /** 2026-11-03 小欧 - 连接确已释放的时刻(settleReleasedSession 执行 abort 那一刻), 顶栏 detached 档只认本字段 */
  settledAt: number | null;
  /** 2026-11-03 小欧 - 后台复核已执行次数(受 RELEASED_RECHECK_MAX 约束, 超限回收条目) */
  releasedRechecks: number;
  /** 2026-11-03 小欧 - 释放宽限计时/后台复核的单飞句柄（重复退订不再叠定时器） */
  releasedTimer: number | null;
  /** 2026-09-30 08:31 小欧 - 首次落终态的时刻（null = 未落终态）。
   *  双重职责：① 终态 TTL 排期的计时起点（与"是否曾零订阅"解耦）；② 容量淘汰的 LRU 排序键。 */
  terminalAt: number | null;
  /** 2026-09-30 08:31 小欧 - 终态 TTL 排期句柄（重排前先清，幂等不叠定时器）。 */
  terminalEvictTimer: number | null;
  /** 2026-10-06 小欧 - 取消后「等终态帧」看门狗句柄；null = 未在等。
   *  取消成功**不再立即 abort**，改为等后端经 SSE 推来的 final(cancelled) 帧（见 stop() 注释），
   *  本句柄到点仍未收到则走 DB 权威兜底，绝不让 UI 永久停在「执行中」。 */
  cancelFrameTimer: number | null;
  /** executionSteps 推导 ref 视图（getExecutionStepsRef 惰性创建、引用稳定）——
   *  读写均落 Store 快照，非第二真源；parser 与组件层共用同一对象 */
  executionStepsRefView?: { current: ExecutionStep[] };
  /** 钟面信号视图（getClockSignals 惰性创建、引用稳定，与 executionStepsRefView 同模式）——
   *  三个字段均为活 getter，恒读本 session，非第二真源 */
  clockSignalsView?: ClockSignals;
}

const sessions = new Map<string, ChatStreamSession>();

/** 唯一写入口：一切字段变更经此函数，尾随快照重建与订阅通知 */
/** 终态 TTL 排期（幂等，模块级单点）：重排前先清旧句柄，终态时起算，到点交 evictSession。
 *  2026-09-30 小欧 - 从 chatStreamStore 方法抽为模块级函数：原先 commit() 反调
 *  chatStreamStore.scheduleTerminalEviction，而 chatStreamStore 定义在 commit 之后 →
 *  定义顺序倒置的循环依赖，仅靠"调用发生在模块初始化之后"侥幸成立。抽为模块级后
 *  commit 不再引用 chatStreamStore，倒置消除（evictSession 的引用只留在定时器回调里，
 *  运行时才求值，语义不变）。 */
function scheduleTerminalEvictOf(sessionId: string): void {
  const s = sessions.get(sessionId);
  if (!s || !isTerminalStatus(s.status)) return;
  if (s.terminalEvictTimer !== null) window.clearTimeout(s.terminalEvictTimer);
  s.terminalEvictTimer = window.setTimeout(() => {
    s.terminalEvictTimer = null;
    chatStreamStore.evictSession(sessionId);
  }, TERMINAL_TTL_MS);
}

export function commit(
  s: ChatStreamSession,
  fn: (d: ChatStreamSession) => void
): void {
  // 2026-09-30 08:31 小欧 - 终态跃迁在此单点捕获（所有终态写入路径都经 commit，
  //   无需在各写入点分别设防），落终态即排期 TTL —— 排期与"是否曾零订阅"解耦。
  //   原稿把终态 TTL 嵌在 releaseUnsubscribed 的宽限期回调内，导致"用户盯着看完"的会话
  //   （全程有订阅者，宽限期回调首行即 return）永不被排期，标签页不关即永久泄漏。
  const wasTerminal = isTerminalStatus(s.status);
  fn(s);
  bump(s);
  schedulePersist(s);
  if (!wasTerminal && isTerminalStatus(s.status)) {
    s.terminalAt = Date.now();
    scheduleTerminalEvictOf(s.sessionId);
  } else if (wasTerminal && !isTerminalStatus(s.status)) {
    // 2026-09-30 08:31 小欧 - 离开终态即作废 terminalAt，维持"该字段 ⟺ 当前处于终态"
    //   的不变式。不作废则复用的会话带着陈旧极旧值，LRU 序里会被优先淘汰（该会话明明刚被用过）。
    //   已武装的 TTL 句柄无需在此清：到点 evictSession 见非终态自会拒收，且下次落终态时幂等重排。
    s.terminalAt = null;
  }
}

/** 快照重建与订阅通知；不合成事件，事件只由 emitEvent 按真实帧发出。
 *  纯资源字段写入（abortController/定时器等不进快照）不换引用、不通知，杜绝无谓重渲染。 */
function bump(s: ChatStreamSession): void {
  const next: SessionSnapshot = {
    serverTaskId: s.serverTaskId,
    lastSeq: s.lastSeq,
    executionSteps: s.executionSteps,
    currentResponse: s.currentResponse,
    metaFrames: s.metaFrames,
    usageAccum: s.usageAccum,
    isReceiving: s.isReceiving,
    isConnected: s.isConnected,
    status: s.status,
    pendingAuthorization: s.pendingAuthorization,
    // 2026-11-18 商量: question 入快照(bump 比较 + 响应式通知)
    pendingQuestion: s.pendingQuestion,
    // 2026-11-19 小欧: schedule 清单入快照(notice 写入后触发卡片重渲染)
    scheduleList: s.scheduleList,
    reconnectStatus: s.reconnectStatus,
    heartbeatTs: s.heartbeatTs,
    // 2026-10-22 小欧 - 台账入快照（pushSentRefs 后能触发重渲染）
    sentRefLedger: s.sentRefLedger,
  };
  if (shallowEqualSnapshot(s.snapshot, next)) return; // 快照内容未变：不 revision、不通知
  s.revision += 1;
  s.snapshot = next;
  s.listeners.forEach((cb) => cb());
}

const SNAPSHOT_KEYS: (keyof SessionSnapshot)[] = [
  'serverTaskId',
  'lastSeq',
  'executionSteps',
  'currentResponse',
  'metaFrames',
  'usageAccum',
  'isReceiving',
  'isConnected',
  'status',
  'pendingAuthorization',
  'pendingQuestion', // 2026-11-18 商量: question 入快照比较键
  'scheduleList', // 2026-11-19 小欧: schedule 清单入快照比较键
  'reconnectStatus',
  'heartbeatTs',
  // 2026-10-22 小欧 - 台账入比较键（引用变化即视为快照变化）
  'sentRefLedger',
];

function shallowEqualSnapshot(a: SessionSnapshot, b: SessionSnapshot): boolean {
  return SNAPSHOT_KEYS.every((k) => a[k] === b[k]);
}

/** 构造备份快照（模块级，2026-09-30 小欧 - 从 chatStreamStore 方法抽出，见 scheduleTerminalEvictOf 的说明）：
 *  原先 persistNow 反调 this.toBackup、而 persistNow 又被模块级 schedulePersist 调用，
 *  形成"模块级函数 → 后定义的对象 → 该对象方法 → 模块级函数"的绕圈依赖。 */
function toBackupOf(sessionId: string): StreamBackup {
  const s = chatStreamStore.ensureSession(sessionId);
  return {
    version: 2,
    revision: s.revision,
    sessionId: s.sessionId,
    taskId: s.serverTaskId,
    lastSeq: s.lastSeq,
    steps: [...s.executionSteps],
    metaFrames: s.metaFrames,
    currentResponse: s.currentResponse,
    usageAccum: { ...s.usageAccum },
    isReceiving: s.isReceiving,
    isConnected: s.isConnected,
    status: s.status,
    pendingAuthorization: s.pendingAuthorization,
    // 2026-11-18 商量: question 随备份落盘(切会话/刷新恢复 dock)
    pendingQuestion: s.pendingQuestion,
    // 2026-11-19 小欧: schedule 清单随备份落盘(刷新恢复卡片)
    scheduleList: s.scheduleList ? [...s.scheduleList] : null,
    hitlWaitingKeys: [...s.hitlWaitingKeys],
    pendingMessage: s.pendingMessage,
    linkEnabled: s.linkEnabled,
    allowInterject: s.allowInterject, // 2026-10-07 小欧 - 快照拷贝(备份/恢复, 漏=刷新重连丢开关)
    updatedAt: Date.now(),
    // 2026-09-29 22:47:10 小欧 - 随备份落盘，供刷新后恢复心跳钟面（0=未收到）
    heartbeatTs: s.heartbeatTs,
    // 2026-10-01 小欧 - 钟面静默升档基线随备份落盘(刷新后不丢, 见 chatStreamTypes 注释)
    lastBizTs: s.lastBizTs,
    lastDataTime: s.lastDataTime,
    // 2026-10-22 小欧 - 引用台账随备份落盘（刷新/崩溃后仍在）；
    //   只存路径不存正文；50 条上限由 pushSentRefs 保证，此处不再二次截断
    sentRefLedger: [...s.sentRefLedger],
  };
}

function persistNowOf(sessionId: string): void {
  backupSave(toBackupOf(sessionId));
}

/** 落盘调度：普通帧 5s 防抖（句柄存 session.saveStepsTimer），终态立即写 */
function schedulePersist(s: ChatStreamSession): void {
  if (isTerminalStatus(s.status)) {
    persistNowOf(s.sessionId);
    return;
  }
  if (s.saveStepsTimer !== null) return; // 防抖窗内不再重排
  s.saveStepsTimer = window.setTimeout(() => {
    s.saveStepsTimer = null;
    persistNowOf(s.sessionId);
  }, 5000); // 与 useSSE.ts:475 同为 5s 防抖
}

/** 真实帧事件投递：kind 归一化在 storeHandlers 各回调内完成；无帧不投递 */
export function emitEvent<K extends StreamEvent['kind']>(
  s: ChatStreamSession,
  kind: K,
  payload: Extract<StreamEvent, { kind: K }>['payload']
): void {
  const e: StreamEvent = {
    seq: s.lastSeq,
    taskId: s.serverTaskId,
    sessionId: s.sessionId,
    kind,
    payload,
    revision: s.revision,
    occurredAt: Date.now(),
  } as StreamEvent;
  s.eventListeners.forEach((cb) => cb(e));
}

/** 「新近」活动任务的年龄窗（DB 权威判定用）— 2026-11-03 小欧 */
const LIVE_TASK_FRESH_MS = 300_000;

/** 查该会话仍在执行的任务(DB 权威); excludeTaskId 排除已知锚点, maxAgeMs 由调用方给(发送去重 300s / 恢复 Infinity)。
 *  不限龄用 Infinity: 长任务 >5min 才是主场景, 原一律 300s 使刷新/新标签页认不出正在跑的任务。 — 小欧-2026-11-03 */
async function findLiveTask(
  sessionId: string,
  excludeTaskId: string | null,
  maxAgeMs: number
): Promise<SessionTaskItem | undefined> {
  const resp = await sessionTaskApi.listTasks(sessionId);
  const now = Date.now();
  const hits = resp.items.filter((t) => {
    if (t.status !== 'executing' || t.task_id === excludeTaskId) return false;
    const created = Date.parse(t.created_at ?? ''); // 2026-12-13 小欧 - 库列可空缺失为 null, ?? '' 解析 NaN 走不限龄放行口径 — 小欧-2026-12-13
    return Number.isNaN(now - created) || now - created <= maxAgeMs;
  });
  return hits[hits.length - 1]; // 取最新
}

/** POST 前查重附着: executing 活动任务只读跟随(年龄窗由 maxAgeMs 给), 未附着返回 null 交调用方走正常路径。
 *  content 为空时按"该会话最新 executing 任务"附着, 非空才精确比对(防双发); 刷新后备份 content 常陈旧。 — 小欧-2026-11-03
 *  2026-12-04 小欧 - 换锚改走 reanchorToTask + kickStream：原实现只改 taskId/开跑时刻，lastSeq 仍是上一任务的值
 *    (恢复时锚点判废、备份 lastSeq 保留)，after_seq 会过滤掉新任务 seq 0 起的全部事件。 */
async function attachActiveTask(
  s: ChatStreamSession,
  content: string,
  maxAgeMs: number
): Promise<ResumeResult | null> {
  const active = await findLiveTask(s.sessionId, s.serverTaskId, maxAgeMs);
  if (!active || (content && active.user_input !== content)) return null;
  cutOldStream(s); // 断旧流句柄(不动 isProcessing: 发送路径正持锁)
  reanchorToTask(s, active.task_id, active.created_at);
  commit(s, (d) => {
    d.pendingMessage = null; // 附着既有任务：排队气泡不得残留
  });
  kickStream(s);
  return 'recovering';
}

/** 任务级流态整体复位(seq/正文/步骤/meta/HITL/计划/状态)：换任务边界的唯一复位真源 — 小欧-2026-12-04
 *  seq 按 task 独立从 0 起(task_state.publish: seq=len(event_log))，换任务必须清 lastSeq/steps/response，
 *  否则 after_seq=lastSeq+1 把新任务 seq 0 起的事件全过滤(消息不滚动)。
 *  scheduleList 与 metaFrames 同为任务级状态，必须同因同补(与 clearSteps 口径一致)。 */
function resetTaskStreamState(s: ChatStreamSession): void {
  // 任务级瞬时缓冲先清(与 clearSteps 同口径)：pendingSteps 的下一个 rAF 落盘会把上一任务的步骤
  // 追加进新任务；isReceiving 是上一任务的接收态。两者都不得跨任务残留 — 小欧-2026-12-04
  s.pendingSteps = [];
  s.isReceiving = false;
  commit(s, (d) => {
    d.lastSeq = -1;
    d.executionSteps = [];
    d.currentResponse = '';
    d.metaFrames = emptyMetaFrames();
    d.scheduleList = null;
    d.hitlWaitingKeys = new Set();
    d.status = 'active';
    d.reconnectStatus = 'idle';
    d.pendingAuthorization = null;
  });
  persistNowOf(s.sessionId);
}

/** 重锚定到新任务并清空上一任务流态 — 2026-11-18 小沈
 *  resume 锚点纠正 / attachActiveTask / attachTaskStream 共用同一复位真源 — 小欧-2026-12-04 */
function reanchorToTask(
  s: ChatStreamSession,
  taskId: string,
  createdAt: string | null // 2026-12-13 小欧 - 后端库列可空, 缺失为 null 时下方 ?? '' 走 Date.now() 兜底 — 小欧-2026-12-13
): void {
  s.anchorSeq += 1; // 换锚代次自增：旧代次的 kickStream 异步续接据此作废
  commit(s, (d) => {
    d.serverTaskId = taskId;
    // 2026-11-03 小欧 - 附着任务的排序键取 DB created_at(任务自身常量), 不用"此刻"
    d.serverTaskStartedAt = Date.parse(createdAt ?? '') || Date.now();
  });
  resetTaskStreamState(s);
}

/** 接流唯一闸门：等旧泵与在飞续传真退出后再接新流 — 小欧-2026-12-04
 *  必须等真实的在飞 promise，不能等定时器/重试：resumeStreamRequest 的单飞守卫会把"续传仍在飞"时的
 *  接流请求弹回 'recovering'，新任务就此无人接流；pump 同理会被 pumpActive 单飞守卫弹回。
 *  旧泵退出前可能已把上一任务的帧(seq/steps/正文)写进新任务缓冲，故接新流前再整体复位一次。 */
function kickStream(s: ChatStreamSession): void {
  const gen = s.anchorSeq; // 记住本代次：等待期间若又换锚，续接权归新代次
  const waits = [s.pumpDone, s.resumeDone].filter(
    (p): p is Promise<ResumeResult> => p !== null
  );
  if (waits.length === 0) {
    detachResumeStream(s);
    return;
  }
  void Promise.allSettled(waits).then(() => {
    // 代次已变说明等待期间又发生一次换锚：新代次已自行复位并接流，
    // 此处再 resetTaskStreamState 会清掉它已收的 seq/steps(步骤重复渲染)，故直接退出 — 小欧-2026-12-04
    if (s.anchorSeq !== gen) return;
    resetTaskStreamState(s);
    detachResumeStream(s);
  });
}

/** 接管新任务流的唯一入口：断旧流→重锚→接新流 — 小欧-2026-12-04
 *  断旧流由 releaseLocks 统一承担(abort 旧控制器 + 清闩锁 + 中止旧轮询 + 置 intentionalAbort)，
 *  调用方不再各自拼装，杜绝"漏断旧流 → 双泵争 abortController / 旧轮询与新流并发"。 */
function attachTaskStream(
  s: ChatStreamSession,
  taskId: string,
  createdAt: string | null
): void {
  releaseLocks(s);
  reanchorToTask(s, taskId, createdAt);
  kickStream(s);
}

/** 2026-11-03 小欧 - 续传「建连即返回」: resume 负责决定恢复路径并接上流, 不等任务跑完(原 await pump 直至 SSE 关闭,
 *  使 useChatInit 的历史加载挂在其后 → 恢复中会话长时间空白); 返回 'recovering', 流仍由 resumeStreamRequest 全权负责。 */
function detachResumeStream(s: ChatStreamSession): ResumeResult {
  // 2026-11-03 小欧 - 补结果日志: 本函数不再 await 结果, 流的终局(terminal/not_found/aborted)
  //   若不落痕, 出问题只剩"界面没更新"一条线索; 失败仍走 warn, 不吞异常。
  void resumeStreamRequest(s)
    .then((r) => {
      console.info(
        `[Store] 续传流结束 session=${s.sessionId} result=${r} status=${s.status} task=${s.serverTaskId ?? '-'}`
      );
    })
    .catch((e) => {
      console.warn('[Store] 续传流异常退出(后台):', e);
    });
  return 'recovering';
}

/** 2026-09-30 08:31 小欧 - 容量上限淘汰（终态 LRU）。
 *  只淘汰"已无人订阅且已可回收"的条目，排序键 = 终态时刻 terminalAt ?? 退订时刻 releasedAt。
 *  两键皆 null（仍有订阅者）即不可回收——故正在跑/正在看的会话永不被淘汰。
 *  刚建的条目两键皆 null，天然不在候选内，无需特判"别淘汰自己"。
 *  逐个交 evictSession 复用其断连接/清定时器/删条目全套动作，不另写删除逻辑。 */
/**
 * 2026-09-30 小欧 - 定时器清理单一出口（6 个句柄）：原三处手抄且字段集各异（evictSession 仅
 *   3 个，漏 reconnectTimeout/firstChunkTimeout/intentionalAbortTimer，已致僵尸 GET 与误置真）
 */
function clearSessionTimers(s: ChatStreamSession): void {
  if (s.idleTimeout !== null) window.clearTimeout(s.idleTimeout);
  if (s.reconnectTimeout !== null) window.clearTimeout(s.reconnectTimeout);
  if (s.firstChunkTimeout !== null) window.clearTimeout(s.firstChunkTimeout);
  if (s.saveStepsTimer !== null) window.clearTimeout(s.saveStepsTimer);
  if (s.intentionalAbortTimer !== null)
    window.clearTimeout(s.intentionalAbortTimer);
  if (s.terminalEvictTimer !== null) window.clearTimeout(s.terminalEvictTimer);
  // 2026-10-06 小欧 - 取消等帧看门狗并入本单一出口（否则终态释放后残留定时器仍会打 DB）
  if (s.cancelFrameTimer !== null) window.clearTimeout(s.cancelFrameTimer);
  // 2026-11-03 小欧 - 退订宽限/后台复核并入单一出口（否则条目回收后仍有一次 listTasks 打后端）
  if (s.releasedTimer !== null) window.clearTimeout(s.releasedTimer);
  s.idleTimeout = null;
  s.reconnectTimeout = null;
  s.firstChunkTimeout = null;
  s.saveStepsTimer = null;
  s.intentionalAbortTimer = null;
  s.terminalEvictTimer = null;
  s.cancelFrameTimer = null;
  s.releasedTimer = null;
}

/** 条目纯清理（自身不做任何准入判断）：断流 + 清全部定时器 + 删两处 Map。
 *  2026-09-30 小欧 - 抽此函数以免 evictSession 与 evictOverflow 兜底各抄一份清理逻辑（DRY）。
 *  判据由调用方各自负责：evictSession 有终态/订阅守卫；evictOverflow 兜底已自证零订阅零在飞。 */
function purgeSessionEntry(sessionId: string, s: ChatStreamSession): void {
  cutOldStream(s); // 断流四件套单一出口(置主动中断+abort+清控制器+中止轮询)
  clearSessionTimers(s);
  sessions.delete(sessionId);
  missingViews.delete(sessionId); // 与条目同生命周期回收缺会话活视图，防该表独立增长
}

function evictOverflow(): void {
  if (sessions.size <= MAX_SESSIONS) return;
  const candidates = [...sessions.values()]
    .filter(
      (s) =>
        s.listeners.size === 0 &&
        s.eventListeners.size === 0 &&
        (isTerminalStatus(s.status) ||
          s.status === 'idle' ||
          s.settledAt !== null) &&
        // 2026-09-30 小欧 - 叠加在飞工作判据：sendMessage 置 isProcessing 但不改 status，其前置
        //   网络 await 窗口内本会话仍是上轮终态+零订阅，完全符合淘汰条件 → 流跑在孤儿对象上
        !hasInflightWork(s)
    )
    .map((s) => ({ s, key: s.terminalAt ?? s.settledAt ?? s.releasedAt }))
    .filter((x): x is { s: ChatStreamSession; key: number } => x.key !== null)
    .sort((a, b) => a.key - b.key); // 最旧可回收者先走
  for (const { s } of candidates) {
    if (sessions.size <= MAX_SESSIONS) break;
    chatStreamStore.evictSession(s.sessionId);
  }
  // 2026-09-30 小欧 - 硬上限兜底：上段判据若把全部候选否掉（如大量在飞或有订阅者），循环空转，
  //   而 MAX_SESSIONS 只是"触发淘汰的阈值"不是容量上限 → sessions 可无界增长。
  //   此处放宽为"零订阅 + 无在飞工作"（仍绝不动有订阅者与在飞流），按最后心跳时间最旧先删。
  if (sessions.size > MAX_SESSIONS) {
    const rest = [...sessions.values()]
      .filter(
        (s) =>
          s.listeners.size === 0 &&
          s.eventListeners.size === 0 &&
          !hasInflightWork(s) &&
          // 2026-10-01 小欧 - 补终态/idle 守卫。原兜底分支不看 status, 遇"零订阅 + 无在飞
          //   工作判据未覆盖的中间态"(status=active 但连接刚断、瞬态已复位)会 purge 非终态会话,
          //   其内存态(含 pendingMessage/重连意图)被静默丢弃。本兜底只在超硬上限时触发, 仍按
          //   最旧先删, 但不得删掉终态之外尚有恢复价值的条目。
          // 2026-11-03 小欧 - 放行 settledAt: 已主动断连接的条目不再持有资源, 属可回收
          (isTerminalStatus(s.status) ||
            s.status === 'idle' ||
            s.settledAt !== null)
      )
      .sort((a, b) => (a.heartbeatTs ?? 0) - (b.heartbeatTs ?? 0));
    for (const s of rest) {
      if (sessions.size <= MAX_SESSIONS) break;
      purgeSessionEntry(s.sessionId, s);
    }
  }
}

/** 2026-11-03 小欧 - 「本页重新持有该会话连接」的单一复位口(订阅/发送/恢复共用): settledAt 与复核预算同进同出。 */
function reacquireSession(s: ChatStreamSession): void {
  s.settledAt = null;
  s.releasedRechecks = 0;
}

/** 2026-11-03 小欧 - 退订宽限期到(及后台复核到点)的状态裁决: 断连接+清定时器(资源有界), 状态以后端 chat_tasks 为准。
 *  非终态落 active(recovering 也收口)并按 RELEASED_RECHECK_MS 复核, 超预算回收条目; 查询失败保持现状不判结束。 */
async function settleReleasedSession(sessionId: string): Promise<void> {
  const cur = sessions.get(sessionId);
  if (!cur || cur.listeners.size > 0 || cur.releasedAt === null) return;
  const hadConn = cur.abortController !== null;
  cur.intentionalAbort = true; // 释放即断连接，前置主动中断标志
  cur.abortController?.abort();
  cur.abortController = null;
  cur.pollSignal.aborted = true; // observeByPolling 只认 pollSignal
  cur.settledAt = Date.now(); // 连接确已释放（宽限期内仍在收帧，故不能用 releasedAt）
  persistNowOf(sessionId); // 清定时器之前先落盘，保证备份与内存一致
  clearSessionTimers(cur);
  if (hadConn) {
    console.info(
      `[Store] 无人订阅宽限期到，释放客户端资源 session=${sessionId}（任务未停，条目保留）`
    );
  }
  if (isTerminalStatus(cur.status)) return;

  // 复核预算用尽即回收条目: 非终态条目不可淘汰又每分钟打后端, 系统级在跑由 /sessions/tasks/running 表达。
  if (cur.releasedRechecks >= RELEASED_RECHECK_MAX) {
    console.info(
      `[Store] 后台复核 ${RELEASED_RECHECK_MAX} 次仍未终态，回收内存条目 session=${sessionId}（后端在跑列表继续表达）`
    );
    purgeSessionEntry(sessionId, cur);
    return;
  }
  cur.releasedRechecks += 1;

  const taskId = cur.serverTaskId;
  let known = false;
  let dbStatus: string | null = null; // null = 该任务行不存在(=已结束)
  try {
    dbStatus = taskId
      ? ((await sessionApi.getTaskStatus(taskId))?.status ?? null)
      : null;
    known = true;
  } catch {
    known = false; // 网络/后端异常：状态未知，不是"已结束"
  }
  // 复核期间会话可能被重新打开：有订阅者即交回订阅方，本函数不再裁决
  const after = sessions.get(sessionId);
  if (!after || after.listeners.size > 0 || after.releasedAt === null) return;

  if (known) {
    const st = dbStatus === null ? 'idle' : toStreamStatus(dbStatus);
    if (dbStatus === null || isTerminalStatus(st)) {
      commit(after, (d) => {
        d.status = st;
      });
      persistNowOf(sessionId);
      return;
    }
    // 仍在执行: 非终态统一落 active(paused 保留), 并清连接态(本页连接已主动释放)
    commit(after, (d) => {
      d.status = st === 'paused' ? 'paused' : 'active';
      d.pumpActive = false;
      d.reconnectStatus = 'idle';
    });
  } else {
    // 状态未知：保持现状，只清连接态，继续复核
    commit(after, (d) => {
      d.pumpActive = false;
      d.reconnectStatus = 'idle';
    });
  }
  persistNowOf(sessionId);
  chatStreamStore.releaseUnsubscribed(sessionId, RELEASED_RECHECK_MS);
}

export const chatStreamStore = {
  /** 显式创建；getSnapshot 路径绝不创建 */
  ensureSession(sessionId: string): ChatStreamSession {
    let s = sessions.get(sessionId);
    if (s) return s;
    s = {
      sessionId,
      revision: 0,
      serverTaskStartedAt: 0,
      ...EMPTY_SNAPSHOT,
      // 数组/对象字段不随展开共享 EMPTY_SNAPSHOT 引用（Object.freeze 仅浅层）：创建即独立实例
      executionSteps: [],
      currentResponse: '',
      metaFrames: emptyMetaFrames(),
      usageAccum: { prompt: 0, completion: 0, total: 0 },
      pendingAuthorization: null,
      pendingQuestion: null, // 2026-11-18 商量: 与 HITL 同款会话态初值
      scheduleList: null, // 2026-11-19 小欧: schedule 清单初值
      pendingMessage: null,
      linkEnabled: false,
      allowInterject: false, // 2026-10-07 小欧 - EMPTY_SNAPSHOT 默认(与 link 同款)
      sentRefLedger: [], // 2026-10-21 小杨 - 引用台账（新者前，≤50 条）
      pendingSentRefs: null,
      pendingSentRefsDraft: null,
      hitlWaitingKeys: new Set(),
      abortController: null,
      idleTimeout: null,
      reconnectTimeout: null,
      firstChunkTimeout: null,
      saveStepsTimer: null,
      intentionalAbortTimer: null,
      pollSignal: { aborted: false },
      reconnectAttempts: 0,
      isProcessing: false,
      intentionalAbort: false,
      lastDataTime: 0,
      lastBizTs: 0,
      heartbeatTs: 0,
      pendingSteps: [],
      flushScheduled: false,
      pumpActive: false,
      pumpDone: null,
      resumeDone: null,
      anchorSeq: 0,
      snapshot: EMPTY_SNAPSHOT,
      listeners: new Set(),
      eventListeners: new Set(),
      releasedAt: null,
      settledAt: null,
      releasedRechecks: 0,
      releasedTimer: null,
      terminalAt: null,
      terminalEvictTimer: null,
      cancelFrameTimer: null,
    };
    sessions.set(sessionId, s);
    // 2026-09-30 08:44:31 小欧 - 真会话已建立，缺会话活视图完成交接，即时移除防残留
    missingViews.delete(sessionId);
    evictOverflow();
    return s;
  },

  hasSession: (sessionId: string) => sessions.has(sessionId),

  /** 2026-11-02 小欧 - 顶栏流状态灯: 只读聚合快照(不创建会话), 由调用方按需采样。
   *  2026-11-03 小欧 - 入参为主语(会话 id / LATEST_RUNNING) + 系统级在跑(后端 ∪ 内存), 刷新后不谎报"无任务"。 */
  getPulse: (
    subject: PulseSubject = null,
    systemRunning: RunningRef[] = []
  ): StreamPulse => buildStreamPulse(subject, systemRunning),

  /** 终态 TTL 排期（幂等）：实现已归模块级 scheduleTerminalEvictOf（见其注释的说明），
   *  本方法仅为对外 API 保留，内部不再另写一份。 */
  scheduleTerminalEviction(sessionId: string): void {
    scheduleTerminalEvictOf(sessionId);
  },

  /** 返回缓存引用；session 不存在时返回冻结空快照，不惰性创建 */
  getSnapshot(sessionId: string): SessionSnapshot {
    return sessions.get(sessionId)?.snapshot ?? EMPTY_SNAPSHOT;
  },

  subscribe(sessionId: string, listener: () => void): () => void {
    const s = this.ensureSession(sessionId);
    s.listeners.add(listener);
    s.releasedAt = null; // 有订阅者 → 取消回收计时
    reacquireSession(s); // 本页重新持有 → "已释放"口径与复核预算一并归零
    return () => {
      s.listeners.delete(listener);
      if (s.listeners.size === 0 && s.eventListeners.size === 0) {
        this.releaseUnsubscribed(sessionId); // 最后一个订阅者离开即起宽限计时
      }
    };
  },

  subscribeEvents(
    sessionId: string,
    listener: (e: StreamEvent) => void
  ): () => void {
    const s = this.ensureSession(sessionId);
    s.eventListeners.add(listener);
    s.releasedAt = null;
    reacquireSession(s);
    return () => {
      s.eventListeners.delete(listener);
      if (s.listeners.size === 0 && s.eventListeners.size === 0) {
        this.releaseUnsubscribed(sessionId);
      }
    };
  },

  /**
   * 发送：先落盘 queued 再 POST；taskId 由 start 帧经 setServerTaskId 落定后置 sent；
   * POST 前经 attachActiveTask 查重附着（同内容 + 300s 窗内活动任务只读跟随，不发第二 POST）。
   * @param sessionId 会话 id
   * @param content 用户消息正文
   * @param linkEnabled 会话link开关值(随消息落库, 存session快照供transport直读)
   * @param allowInterject 会话插话开关值(随消息落库, 存session快照供transport直读) — 2026-10-06 小欧
   * @returns 发送与恢复结果（UI 据此提示）
   */
  async sendMessage(
    sessionId: string,
    content: string,
    linkEnabled: boolean = false,
    allowInterject: boolean = false, // 2026-10-07 小欧 - sendMessage 第4参(唯一调用方在 useChatStreaming, 默认 false 保旧调用)
    // 2026-10-21 小杨 - 本轮引用条目（当轮有效，不入库）
    refs?: ChatRefPayload[]
  ): Promise<ResumeResult> {
    // 2026-09-30 小欧（修复）：空串短路，禁 ensureSession 造 '' 鬼会话（对照 resume/stop
    //   已有守卫，本入口补齐对称防御；hook 侧 customSessionId??sessionId??'' 双 null 落空串即由此挡住）
    if (!sessionId) return 'idle';
    const s = this.ensureSession(sessionId);
    if (s.isProcessing) return 'recovering'; // 防双发
    reacquireSession(s); // 本页发起新请求 → "已释放"口径失效
    commit(s, (d) => {
      d.isProcessing = true;
      d.pendingMessage = {
        clientMessageId: crypto.randomUUID(),
        content,
        state: 'queued',
      };
      d.linkEnabled = linkEnabled; // 记录本次开关值, 续传/回放沿用(transport 直读本字段)
      d.allowInterject = allowInterject; // 2026-10-06 小欧 - 存会话快照, 续传/回放沿用(transport 直读本字段)
      // 2026-10-30 小欧(B4): 台账随发送带 refs(wire 投影, mtime 不进 wire), 插话被拒时可原样重建 chips
      d.pendingSentRefs = refs?.length ? refs.map(toWireRef) : null;
      // 2026-10-30 小欧 R6-1: 阻断后草稿回填源(仅首发路径; 插话路径显式置 null)
      d.pendingSentRefsDraft = refs?.length ? content : null;
    });
    refNoticeStore.clear(); // 2026-10-30 小欧: 新发货清旧回执(防上一轮黄/红标残留)
    this.persistNow(sessionId);
    try {
      // 2026-10-30 小欧(D8/批2序11): 带 refs 时禁用附着 —— 引用是当轮材料, 必须属于当轮任务,
      //   附着到旧任务会让引用无处可去(refs 不随附着上行)。
      if (!refs?.length) {
        const attached = await attachActiveTask(s, content, LIVE_TASK_FRESH_MS); // 附着分支内部已 resume + 持久化
        if (attached !== null) {
          commit(s, (d) => {
            d.pendingSentRefs = null;
            d.pendingSentRefsDraft = null;
          });
          return attached;
        }
      }
      this.clearSteps(sessionId); // 新请求清旧步骤（真实 useSSE.ts:791-795）
      await sendStreamRequest(s, content, refs);
      commit(s, (d) => {
        if (d.pendingMessage)
          d.pendingMessage = { ...d.pendingMessage, state: 'sent' };
        d.pendingSentRefs = null;
        d.pendingSentRefsDraft = null;
        // 2026-09-30 10:35 小欧 - 删原 `idle||recovering → active` 死分支：active 兜底已移入
        //   sendStreamRequest 开篇，本行执行时机在其后 → 守卫恒 false（约定删除不可达分支）
      });
      this.persistNow(sessionId);
      return resumeResultOf(s);
    } catch (e) {
      commit(s, (d) => {
        d.pendingSentRefs = null;
        d.pendingSentRefsDraft = null;
      });
      throw e;
    } finally {
      commit(s, (d) => {
        d.isProcessing = false;
      }); // 无论成败复位
    }
  },

  /**
   * 引用台账追加（2026-10-21 小杨）
   *
   * 触发点：start 帧拿到真实 taskId 后。
   * 口径：新者前，≤50 条截断；只存路径不存正文。
   */
  pushSentRefs(sessionId: string, taskId: string, refs: SentRefInput[]): void {
    // 2026-11-18 小欧 引用整改: 无 path 的引用不入台账 —— 台账条目是"点开即定位的文件引用",
    //   缺 path 点不动; 原先补 '' 塞进去会渲染出空 chip, 并被当成快照上传后端(ref_ledger 空 path 条目)
    const valid = refs.filter(
      (r): r is SentRefInput & { path: string } => !!r.path
    );
    if (!valid.length) return;
    const s = this.ensureSession(sessionId);
    commit(s, (d) => {
      d.sentRefLedger = [
        ...valid.map((r) => ({
          label: r.label,
          path: r.path,
          lineRange: r.lineRange ?? undefined,
          kind: r.kind,
          taskId,
          ts: Date.now(),
        })),
        ...d.sentRefLedger,
      ].slice(0, SENT_REF_LEDGER_LIMIT);
    });
  },

  /** 台账读取（按任务精确过滤）— 小杨-2026-10-21 */
  getSentRefLedger(sessionId: string, taskId: string): SentRefLedgerEntry[] {
    const s = sessions.get(sessionId);
    if (!s) return [];
    return s.sentRefLedger.filter((e) => e.taskId === taskId);
  },

  /**
   * 从台账剔除指定任务的引用（同 path+lineRange 只删最新一条）。
   * 2026-11-18 小沈 - refs_blocked 的被拒引用不得留在「本轮引用」；只删最新一条，
   *   同键重复时更早那条属于先前轮次的合法引用，不能被连带抹掉。
   */
  dropSentRefs(sessionId: string, taskId: string, refs: SentRefInput[]): void {
    const keys = new Set(
      refs
        .filter((r) => !!r.path)
        .map((r) => refKeyOf({ path: r.path, lineRange: r.lineRange }))
    );
    if (keys.size === 0) return;
    const s = sessions.get(sessionId);
    if (!s) return;
    commit(s, (d) => {
      const next = d.sentRefLedger.slice();
      for (const k of keys) {
        const i = next.findIndex(
          (e) => e.taskId === taskId && refKeyOf(e) === k
        );
        if (i >= 0) next.splice(i, 1);
      }
      d.sentRefLedger = next;
    });
  },

  /**
   * refs_blocked 回执恢复(R6): 本轮引用未参与, chips 会随发送成功被清 →
   * 用发送台账(wire 形态)原样重建到 composerRefStore, 用户删减后可重发。返回重建条数。
   *
   * 2026-10-30 小欧 批3: 删"延后 0ms"补丁 —— 它原本是为绕开输入框的 `clear()`(会把刚恢复的
   *   chips 一起抹掉)。现输入框改为按本次发送的 id 精确移除(removeWhere), 而这里重建的条目是
   *   **新 id**, 两条路径不再互相踩, 同步重建即可(少一层定时器, 也就没有"组件卸载后迟到写入")。
   * 2026-10-30 小欧 S4-1/R6-1: ①改走 store.restore(入队不清回执) —— 真实帧序是
   *   refs_notice → error(refs_blocked), 原实现重建后 `refNoticeStore.clear()` 把刚下发的
   *   回执抹掉, chip 无黄/红标(4.8 失效); ②首发路径把正文投给草稿回填通道(4.8 草稿保留)。
   */
  restoreSentRefs(sessionId: string): number {
    const s = sessions.get(sessionId);
    const pending = s?.pendingSentRefs ?? [];
    if (!s || pending.length === 0) return 0;
    const draft = s.pendingSentRefsDraft;
    commit(s, (d) => {
      d.pendingSentRefs = null;
      d.pendingSentRefsDraft = null;
    });
    // 2026-11-18 小沈 - 被拒引用不得留在「本轮引用」: 首发(draft 非 null)阻断时后端
    //   未建任务、台账也未入列; 只有插话(draft=null)已把 refs 记到运行任务台账, 需按同键剔除。
    if (draft === null && s.serverTaskId) {
      this.dropSentRefs(sessionId, s.serverTaskId, pending);
      persistNowOf(sessionId);
    }
    const n = composerRefStore.restore(
      pending.map((r) => ({ id: newRefId(), ...r }))
    );
    if (draft) refsBlockedDraftStore.signal(draft);
    return n;
  },

  /**
   * 插话投递（2026-10-07 小欧）
   *
   * 与 sendMessage 的分工（SRP：新建任务流 vs 给运行中任务追加输入，两件事不混）:
   *   本方法**刻意不做** sendMessage 的四件事——不查 isProcessing 防双发、不 commit
   *   isProcessing/pendingMessage/lastSeq/status、不 clearSteps、不走 attachActiveTask。
   *   原因：这些都是"新任务流"的编排状态，插话时改动会污染正在跑的任务（详见
   *   chatStreamTransport.postInterject 顶部注释：复用 sendStreamRequest 会掐断运行中的流）。
   *   落值：allowInterject 落会话快照（与 link 同款语义），供刷新/重连后仍为开。
   */
  async interjectMessage(
    sessionId: string,
    content: string,
    // 2026-10-21 小杨 - 插话也带 refs（漏传 = 插话丢引用）
    refs?: ChatRefPayload[]
  ): Promise<void> {
    if (!sessionId) return;
    const s = this.ensureSession(sessionId);
    commit(s, (d) => {
      d.allowInterject = true; // 插话已发生 → 开关落快照(刷新/重连后仍为开, 与 link 同款语义)
      // 2026-10-30 小欧: 插话被引用阻断时同样需要台账重建(chips 会在发送成功后清空)
      d.pendingSentRefs = refs?.length ? refs.map(toWireRef) : null;
      // 2026-10-30 小欧 R6-1: 插话阻断不回填草稿(那是任务首条消息, 不属于本次输入)
      d.pendingSentRefsDraft = null;
    });
    persistNowOf(sessionId);
    refNoticeStore.clear(); // 新发货清旧回执, 后续 refs_notice 重新落态
    // 2026-11-18 小沈 - 插话引用入「本轮引用」台账必须在 POST 之前: refs_blocked 帧是
    //   本次投递的后果, 先入账才能保证阻断剔除(restoreSentRefs)一定看到条目; 投递失败在
    //   catch 里回撤同一批条目(同键只删最新一条, 不伤先前轮次的同路径引用)。
    const ledgerRefs: SentRefInput[] = (refs ?? []).map((r) => ({
      label: r.label,
      path: r.path,
      lineRange: r.lineRange ?? null,
      kind: r.kind,
    }));
    if (ledgerRefs.length && s.serverTaskId) {
      this.pushSentRefs(sessionId, s.serverTaskId, ledgerRefs);
      persistNowOf(sessionId); // 与首发 start 帧入账后同口径落盘, 刷新/崩溃后台账仍可回看
    }
    try {
      await postInterject(s, content, refs);
    } catch (e) {
      // 2026-10-30 小欧 批3(竞态修复): 只在**投递失败**时清台账 —— 插话的新 POST 流前端只
      //   readToEnd 不解析, 引用被拒的 refs_blocked 帧是经**目标任务流**异步到达的; 原实现
      //   finally 立即清, 早于该帧到达, chips 就再也重建不回来(实测: 阻断提示弹出但引用区空了)。
      //   正常返回则保留台账, 等 refs_blocked 帧到达时由 restoreSentRefs 消费(并清)。
      commit(s, (d) => {
        d.pendingSentRefs = null;
      });
      if (ledgerRefs.length && s.serverTaskId) {
        this.dropSentRefs(sessionId, s.serverTaskId, ledgerRefs);
        persistNowOf(sessionId);
      }
      throw e;
    }
  },

  /**
   * 恢复状态机：PENDING_NO_TASK / ACTIVE / GET_* / STOP_RACE 全部在此分派。
   * @param sessionId 会话 id（空/缺省 → 无可恢复对象，直接 idle；禁 ensureSession 造 '' 假会话）
   * @returns 恢复结果
   */
  async resume(sessionId?: string): Promise<ResumeResult> {
    // 2026-09-29 小欧：无 id（如首屏无 URL session_id）即无可恢复对象，短路防造幽灵会话（调用形态）
    if (!sessionId) return 'idle';
    // 2026-09-30 07:58 小欧 - 活流守卫——该会话已有在飞读循环/连接时直接回读当前状态。
    //   成因：useChatInit 每次 urlSessionId 变化都调 resume()，切回正在跑的会话时 restore() 用备份
    //   覆盖在飞状态（lastSeq/steps/currentResponse 倒退闪烁、isConnected 假 false），
    //   随后 resumeStreamRequest 再抢占 abortController，泄漏旧连接并起第二条流。
    //   落点选在 restore() 的唯一调用方 resume()：一次拦住"覆盖状态"与"起第二条流"两个后果
    //   （restore 不再重复设防，避免同一不变量两处判断）。
    const cur = sessions.get(sessionId);
    // 2026-09-30 小欧（修复）：重连退避排期(reconnectTimeout≠null)也属于"状态正在被写"的窗口——
    //   仅凭三瞬态守卫会穿透：退避期 pumpActive/resumeDone/isProcessing 全空，restore() 用旧备份
    //   覆盖在飞 lastSeq/steps（序号倒退）并提前 GET。reconnectTimeout 即"退避进行中"可靠标志，
    //   非 null 一律回读当前状态，绝不 restore/续传。
    if (cur && (hasInflightWork(cur) || cur.reconnectTimeout !== null))
      return resumeResultOf(cur);
    const s = this.ensureSession(sessionId);
    reacquireSession(s); // 本页重新恢复该会话 → "已释放"口径失效
    const restored = await this.restore(sessionId);
    // 2026-10-01 小欧 - 备份判废(sessionStorage 已空, 如关标签页后重开)时也去 DB 找活任务。
    //   原先此处早退 'idle', 而备份是 sessionStorage 级的 —— 关掉标签页即整体消失, 于是
    //   "关页面再进来"永远恢复不了, 尽管后端 agent 仍在跑、结果也落库(纯前端没跟上)。
    //   两处 whenNone 各自保持改前的返回值语义: 判废路仍回 'idle'(书签访问等无活任务场景
    //   照旧走 initializeSession, loading/重试/404 处理一概不变), 备份有效但无 taskId 路仍回
    //   'pending_draft'。只有真附着到活任务才返回非 idle, 即只有那一种情况行为变。
    if (restored === 'invalid') return this.adoptLiveTaskOrDraft(s, 'idle');
    if (!s.serverTaskId) return this.adoptLiveTaskOrDraft(s, 'pending_draft');
    // 2026-10-01 小欧 - DB 权威校验 —— 备份的 serverTaskId 只是缓存, 可能陈旧
    //   (旧任务非终态备份未被覆盖 / 另一入口发起的任务)。若 DB 显示该会话另有一个 executing
    //   任务, 备份锚点即错, 继续对它发 GET 会取回错误任务的数据。改以 DB 为准重新锚定。
    //   不选"丢弃备份走 adoptLiveTaskOrDraft", 因那会多绕一层且丢掉备份里的 lastSeq/steps。
    //   2026-11-03 小欧 - 不限龄: 长任务(>5min)的锚点同样要按 DB 纠正, 否则提示锚点永远陈旧。
    const live = await findLiveTask(s.sessionId, s.serverTaskId, Infinity);
    if (live && live.task_id !== s.serverTaskId) {
      // 2026-11-18 小沈 - 续跑新任务 seq 从 0 起, 换任务须清 lastSeq/steps(见 reanchorToTask)
      reanchorToTask(s, live.task_id, live.created_at);
    } else if (live && s.serverTaskStartedAt === 0) {
      // 2026-11-03 小欧 - 锚点相同也要补开跑时刻: 备份不存该字段, 补不上就会在"最新任务"
      //   排序里被当成未知(垫底), 与它是不是最新无关。
      const started = Date.parse(live.created_at ?? '');
      if (started)
        commit(s, (d) => {
          d.serverTaskStartedAt = started;
        });
    }
    return detachResumeStream(s);
  },

  /**
   * 去 DB 找出本会话正在跑的任务并附着；没有则交还草稿本，绝不自动 POST。
   * 2026-10-01 小欧 - 原名 recoverWithoutTaskId 名不副实(它并非将就恢复, 而是主动查 taskId), 故改名。
   * @param whenNone 没附着到活任务时返回什么 —— 调用点各自的原语义, 不得统一。
   */
  async adoptLiveTaskOrDraft(
    s: ChatStreamSession,
    whenNone: ResumeResult
  ): Promise<ResumeResult> {
    const attached = await attachActiveTask(s, '', Infinity); // 恢复口径不限龄(长任务/刷新后仍要附着)
    if (attached !== null) return attached;
    commit(s, (d) => {
      d.status = 'idle';
    });
    return whenNone;
  },

  /**
   * 停止任务：真实取消端点 taskControlApi.cancel → {success,message}。
   * STOP_RACE = 后端 set_cancelled 失败（"不存在,可能已结束" → success:false）：
   * 此时回读权威终态确认，不报错不重试；成功路径后端已 set_cancelled。
   * @param sessionId 会话 id
   * @returns 后端/回读文案（showTaskResultMessage 直接展示）
   */
  async stop(
    sessionId: string
  ): Promise<{ success: boolean; message: string }> {
    // 2026-09-29 小欧：无会话 id / 该会话未建运行时 → 直接短路，
    //   禁走 ensureSession（否则凭空造出 '' 幽灵会话，违反 4.6 空会话不落库原则）
    if (!sessionId) return { success: false, message: '无进行中的任务' };
    const s = this.ensureSession(sessionId);
    if (!s.serverTaskId) return { success: false, message: '无进行中的任务' };
    const r = await taskControlApi.cancel(s.serverTaskId, s.sessionId);
    if (!r.success) {
      // STOP_RACE：任务已自然完成/不存在 → 回读权威终态（回读逻辑已抽为 transport 的
      //   readAuthoritativeTask，本处只保留本路径特有的"兜底落 completed + 释放 + 文案"）
      const t = await readAuthoritativeTask(s);
      commit(s, (d) => {
        // 2026-11-03 小欧 - 去掉 `as StreamStatus` 断言: DB 状态一律经 toStreamStatus 归一,
        //   断言会把 'executing' 这类 DB 词偷渡进前端字段(类型系统看不见, 运行时静默错判在跑)。
        d.status =
          t && isTerminalStatus(t.status)
            ? toStreamStatus(t.status)
            : 'completed';
      });
      this.clearCompleted(sessionId); // 终态确认 → 释放全套流资源
      this.persistNow(sessionId);
      return {
        success: true,
        message: t ? `任务已结束（${t.status}）` : '任务不存在，可能已结束',
      };
    }
    // 2026-10-06 22:52 小欧 - 缺陷修复（北京老陈实测「点中断后 UI 无任何反应」，2026-09-30 4ad89f7ed 回归）：
    //   旧序：commit(status='cancelled') → clearCompleted() → abortController.abort()。
    //   病根：终态 final(cancelled) 帧**唯一的通道就是这条 SSE**，先 abort 等于掐死自己的送达路径。
    //   后端实测确实产了帧（app_2026-10-06.log 22:37:39 [Runner] final_stats 已下发(seq=28, status=cancelled)），
    //   但 abort 后 intentionalAbort 静默吞掉 AbortError、pollSignal.aborted 又关掉 DB 回读，
    //   于是 UI 永远停在「执行中」+「连接疑似中断」，只有左侧列表（读 DB）正确显示已取消。
    //   新序：**不提前 abort**，等帧到达（transport onComplete → settleCancelByFrame）才释放；
    //   并在看门狗超时后走 DB 权威兜底（settleCancelByDb），保证任何情况下 UI 都能落到终态。
    //   注意此处**不**提前写 status='cancelled'：提前落终态会让 commit 的终态跃迁提前排期 TTL，
    //   且 badge 的真源是 executionSteps 里的 final 步（useTaskInfo case 'final'），此刻写它没有消费者。
    this.armCancelFrameWatch(sessionId);
    this.persistNow(sessionId);
    return { success: true, message: r.message || '任务已取消' };
  },

  /** 2026-10-06 22:52 小欧 - 武装「取消等帧」看门狗（幂等，不叠定时器）。
   *  到点仍无终态帧（后端异常/连接已死）即转 DB 权威兜底，绝不让 UI 卡在执行中。 */
  armCancelFrameWatch(sessionId: string): void {
    const s = sessions.get(sessionId);
    if (!s) return;
    if (s.cancelFrameTimer !== null) window.clearTimeout(s.cancelFrameTimer);
    s.cancelFrameTimer = window.setTimeout(() => {
      s.cancelFrameTimer = null;
      void chatStreamStore.settleCancelByDb(sessionId);
    }, CANCEL_FRAME_TIMEOUT_MS);
  },

  /** 终态帧已到达：撤看门狗并释放全套流资源（此时 abort 才是安全的）。
   *  2026-10-30 小欧 - 判据由"看门狗仍在等(timer 非空)"改为"本会话已落取消终态":
   *  看门狗 5s 到期只落状态、不再 abort（见 settleCancelByDb），若仍按 timer 判，
   *  晚到的 final(cancelled) 永远走不进释放分支 → 连接与资源滞留。
   *  自然完成路径 status 非 cancelled，行为与改动前一致（仍由既有收尾路径承担）。 */
  settleCancelByFrame(sessionId: string): void {
    const s = sessions.get(sessionId);
    if (!s) return;
    if (s.status !== 'cancelled' && s.cancelFrameTimer === null) return;
    if (s.cancelFrameTimer !== null) window.clearTimeout(s.cancelFrameTimer);
    s.cancelFrameTimer = null;
    chatStreamStore.clearCompleted(sessionId);
  },

  /** 看门狗超时兜底：DB 已是终态就以它为准落状态；只落状态，不断通道。
   *  2026-10-30 小欧 - 删除此处的 clearCompleted：它内含 abortController.abort() 与
   *  pollSignal.aborted=true，而取消终态帧的唯一送达通道就是这条 SSE —— 帧未到就 abort，
   *  后端随后发布的 final(cancelled) 永远进不来（表现即"前端完全无反应"）。
   *  资源释放在帧到达时由 settleCancelByFrame 完成；连接真死由既有空闲超时/轮询终态收尾。
   *  仍不伪造 executionSteps（steps 是帧/DB 的真源快照，宁缺勿造）。 */
  async settleCancelByDb(sessionId: string): Promise<void> {
    const s = sessions.get(sessionId);
    if (!s) return;
    // 必须 try/catch：DB 不可用时 readAuthoritativeTask 会抛，而本函数是看门狗的终点，
    //   抛出即成 unhandled rejection 且状态永不变（UI 依旧卡死），故降级为「按用户确实点了取消」
    //   落 cancelled（用户诉求优先于读权威）。— 小欧 2026-10-06
    let t: { status?: string } | null = null;
    try {
      t = (await readAuthoritativeTask(s)) as { status?: string } | null;
    } catch {
      t = null;
    }
    commit(s, (d) => {
      // 2026-11-03 小欧 - 同上: 去掉 `as StreamStatus` 断言, 统一走 toStreamStatus
      const ts = t?.status;
      d.status = ts && isTerminalStatus(ts) ? toStreamStatus(ts) : 'cancelled';
      d.pendingMessage = null; // 已落终态，排队气泡不得残留
    });
    chatStreamStore.persistNow(sessionId);
  },

  /** 终态资源全套释放——与真实卸载五件套等价；只释放客户端资源：
   *  不 cancel、不删备份、不改任务状态。 */
  clearCompleted(sessionId: string): void {
    const s = sessions.get(sessionId);
    if (!s || !isTerminalStatus(s.status)) return;
    // 2026-09-29 小欧：主动断连接前置标志，否则 AbortError 被判为连接故障弹错误/复活重连。
    // 2026-12-04 小欧 - 收敛到 cutOldStream 单一出口(置主动中断+abort+清控制器+中止轮询), 与
    //   releaseLocks/purgeSessionEntry 同源; 原此处手抄三行、pollSignal 另在下文再置一次。
    cutOldStream(s);
    // 2026-09-30 小欧 - 定时器清理收敛到单一出口（原手抄 5 个、字段集与另两处不一致）
    clearSessionTimers(s);
    // 2026-09-30 小欧 - 收尾两字段在此统一关闭：原先只在 stop() 的两处分支各写 isReceiving，
    //   漏 isConnected（终态后 UI 仍显示已连接）且是重复写。clearCompleted 即本层唯一收尾真源
    //   （transport 侧同名语义的 markDisconnected 是它对 transport 会话操作的等价实现）。
    s.isReceiving = false;
    s.isConnected = false;
    // 2026-09-30 小欧 - clearSessionTimers 清掉了 terminalEvictTimer，但 TTL 仅在"终态跃迁"
    //   与"退订补排"两处排期，此处不重排则订阅常驻时该条目只能靠零订阅淘汰（实际永不删）→ 就地重排。
    this.scheduleTerminalEviction(sessionId);
    s.isProcessing = false;
    // 2026-09-30 小欧 - 删对 pumpActive/resumeDone 的越权写入：abort() 只发信号、由各自
    //   finally 复位，提前置 false 会让双泵守卫失效而可建双流。isProcessing 保留（须能立即重发）
    s.reconnectAttempts = 0;
    commit(s, (d) => {
      d.reconnectStatus = 'idle';
    });
    s.pendingMessage = null;
    s.hitlWaitingKeys.clear(); // 待发/HITL 态随终态清空
  },

  /** 终态唯一出口: 收敛到 DB 权威终态+释放闩锁, 幂等(已终态跳过) — 小欧-2026-12-04
   *  调用前置: 该会话已无活流(doReconcile 的活流闸保证)。活流在飞时终态写权归 final 帧——
   *  final 帧是正文/步骤的唯一送达通道, 抢写终态会让 onComplete 的终态守卫丢弃它(只剩状态、丢内容)。 */
  settle(sessionId: string, dbStatus: string): void {
    const s = sessions.get(sessionId);
    if (!s || isTerminalStatus(s.status)) return;
    commit(s, (d) => {
      d.status = toStreamStatus(dbStatus);
    });
    chatStreamStore.clearCompleted(sessionId); // 内部 abort 流、清 isReceiving/isConnected/isProcessing/pendingMessage
    persistNowOf(sessionId);
    console.info(
      `[Store] settle 终态 session=${sessionId} status=${s.status} task=${s.serverTaskId ?? '-'}`
    );
  },

  /** DB 对账协调器: 并发信号合并尾部(在飞标 dirty, 完成后再跑一次), 防关键信号丢失 — 小欧-2026-12-04
   *  对账是"信封叫醒"的兜底，任何异常都不得外抛(调用点全是 void)：内部兜底并返回本次是否变更。 */
  async reconcileSession(sessionId: string): Promise<boolean> {
    if (!sessionId) return false;
    const running = reconcileInflight.get(sessionId);
    if (running) {
      reconcileDirty.add(sessionId); // 并发信号: 标记尾部重跑, 不丢弃
      return running;
    }
    const task = (async () => {
      let changed = false;
      try {
        changed = await this.doReconcile(sessionId);
        if (reconcileDirty.delete(sessionId)) {
          await new Promise<void>((resolve) =>
            window.setTimeout(resolve, RECONCILE_DEFER_MS)
          );
          changed = (await this.doReconcile(sessionId)) || changed; // 合并尾部
        }
      } catch (e) {
        console.warn(`[Store] 对账异常(已兜底) session=${sessionId}:`, e);
      }
      return changed;
    })();
    reconcileInflight.set(sessionId, task);
    try {
      return await task;
    } finally {
      reconcileInflight.delete(sessionId);
      reconcileDirty.delete(sessionId); // 兜底清理: 防异常路径残留标记
    }
  },

  /** DB 对账主体(由 reconcileSession 协调并发): 新任务则接管, 锚点已终态则 settle, 其余不动 — 小欧-2026-12-04
   *  两道闸决定"谁拥有写权":
   *    ①isProcessing(用户 POST 在飞) → 锚定权与终态写权都归 sendMessage，对账一律不动；
   *    ②活流在飞(pumpActive/resumeDone) → 终态写权归活流(final 帧携带正文/步骤)，对账不抢写；
   *      活流真卡死由空闲看门狗(60s)断流，断流后本对账即可收敛，不留"永久卡死"尾部。 */
  async doReconcile(sessionId: string): Promise<boolean> {
    const s = sessions.get(sessionId);
    if (!s) return false; // 本页未打开过该会话: 不主动造会话
    let tasks: SessionTaskItem[];
    try {
      const resp = await sessionTaskApi.listTasks(sessionId);
      tasks = resp.items ?? [];
    } catch {
      return false; // DB 查询失败静默, 下次对账自愈
    }
    // 闸①必须置于 await 之后: listTasks 在飞期间用户可能已开始发送, await 之前判定会漏
    if (s.isProcessing) return false; // 用户正在 POST, 交 sendMessage 自己锚定
    // 最新 executing 任务(按返回顺序取最后一个, 后端 tasks 按 created_at ASC)
    const live = tasks.filter((t) => t.status === 'executing').pop();
    const anchor = s.serverTaskId;

    if (live && live.task_id !== anchor) {
      const oldTask = anchor;
      attachTaskStream(s, live.task_id, live.created_at);
      console.info(
        `[Store] 对账接管新任务 session=${sessionId} old=${oldTask ?? '-'} -> new=${live.task_id}`
      );
      return true;
    }

    // 无在跑任务: 锚点任务 DB 已终态且前端仍非终态 → 收敛终态(解 final 帧丢失的卡死)
    if (!live) {
      // 闸②: 活流在飞时不抢终态写权(见函数注释)
      if (s.pumpActive || s.resumeDone !== null) return false;
      const anchored = tasks.find((t) => t.task_id === anchor);
      if (
        anchored &&
        isTerminalStatus(toStreamStatus(anchored.status)) &&
        !isTerminalStatus(s.status)
      ) {
        this.settle(sessionId, anchored.status);
        return true;
      }
    }
    return false;
  },

  /** 清空该会话已收步骤与正文缓冲（新请求/停止后置空）；真源清空与备份删除同一动作，
   *  故不走 commit 的落盘调度（防抖会把已删备份重新写回），截断在途防抖后直接 bump 通知。
   *  2026-10-01 小欧 - 删除备份后**立即落一份空态快照**，消除"删了到重建"之间的裸窗口 ——
   *   原实现 backupRemove 后直到首个 commit(经 5s 防抖)才有备份，该窗口内刷新 → restore 读不到
   *   任何快照 → serverTaskId 与 metaFrames 全空，右栏遂把在跑任务当历史任务读 DB(缺陷成因之一)。 */
  clearSteps(sessionId: string): void {
    const s = sessions.get(sessionId);
    if (!s) return;
    if (s.saveStepsTimer !== null) {
      window.clearTimeout(s.saveStepsTimer);
      s.saveStepsTimer = null;
    }
    s.executionSteps = [];
    s.currentResponse = '';
    s.pendingSteps = [];
    s.isReceiving = false;
    // 2026-10-01 小欧 metaFrames 是任务级帧状态却按会话级存且全仓无清空点, 上个任务的 finalStats 残留使次任务 taskFinished 恒真、秒表 interval 从不启动、耗时恒显上一任务 duration; 此处补齐任务边界重置(其余任务级字段已清, 唯此漏项)
    s.metaFrames = emptyMetaFrames();
    // 2026-11-22 商量: scheduleList 是任务级状态, 新任务边界须随 metaFrames 一并重置,
    //   否则上个任务的执行计划残留到新任务(位置2卡片不复位)。与 metaFrames 同因同补。
    s.scheduleList = null;
    backupRemove(sessionId);
    // 即落空态快照(无旧 taskId/旧 steps 但结构完整), 消除删备份到重建之间的裸窗口——
    //   该窗口内刷新 → restore 读不到快照 → serverTaskId/metaFrames 全空, 右栏把在跑任务
    //   当历史任务读 DB。恢复路径据此走 adoptLiveTaskOrDraft 按会话在跑任务附着。
    persistNowOf(sessionId);
    bump(s);
  },

  /** 推导 ref 视图：读——session.executionSteps（commit 后即新值）；写——commit 进 Store。
   *  2026-09-30 08:44:31 小欧 - 会话不存在时**不再 ensureSession**（render 期禁创建），
   *   改返回按 id 缓存的活视图——会话稍后出现，同一对象自动开始报告真步骤（冻结空数组会永久陈旧）。
   *  2026-09-30 小欧 - 删空 id 哨兵分支（原 `sessionId === '' ? EMPTY_STEPS_VIEW : ...`）：
   *   生产两处调用点（transport 传 s.sessionId、useChatStreamSession 已先判空用 EMPTY_STEPS_REF）
   *   均不传空串，该分支物理不可达，属 YAGNI 残留。 */
  getExecutionStepsRef(sessionId: string): { current: ExecutionStep[] } {
    const s = sessions.get(sessionId);
    if (!s) return missingViewsOf(sessionId).steps;
    if (!s.executionStepsRefView)
      s.executionStepsRefView = makeStepsView(() => s);
    return s.executionStepsRefView;
  },

  /** 用户已处理授权弹窗（确认/拒绝）——Store 侧清 pendingAuthorization（防切回页面重弹旧请求） */
  acknowledgeAuthorization(sessionId: string): void {
    const s = sessions.get(sessionId);
    if (s)
      commit(s, (d) => {
        d.pendingAuthorization = null;
      });
  },

  /** 2026-11-18 商量: 用户已处理问询(提交/取消)——按 questionId 收口清 pendingQuestion, 防切回重弹。
   *  必须比对 id: 旧问询的异步关闭回调可能晚于新问询落地, 无守卫会把刚弹的新问题一起清掉。 */
  acknowledgeQuestion(sessionId: string, questionId: string): void {
    const s = sessions.get(sessionId);
    if (s && s.pendingQuestion?.question_id === questionId)
      commit(s, (d) => {
        d.pendingQuestion = null;
      });
  },

  /** 2026-11-19 小欧: schedule notice 写入清单(成功时前端唯一来源), 整体替换; 入快照刷新恢复 */
  setScheduleList(sessionId: string, items: ScheduleItem[] | null): void {
    const s = sessions.get(sessionId);
    if (s)
      commit(s, (d) => {
        d.scheduleList = items;
      });
  },

  setReceiving(sessionId: string, v: boolean): void {
    const s = sessions.get(sessionId);
    if (!s || s.isReceiving === v) return;
    commit(s, (d) => {
      d.isReceiving = v;
    });
    this.persistNow(sessionId);
  },

  setServerTaskId(sessionId: string, taskId: string): void {
    const s = sessions.get(sessionId);
    if (!s) return;
    const pending = s.pendingSentRefs;
    if (s.serverTaskId === taskId && !pending) return;
    commit(s, (d) => {
      // 2026-11-03 小欧 - 开跑时刻随 taskId 一起落定(start 帧=任务真正开始);
      //   同一 taskId 重复上报不重置, 否则排序键会随帧漂移, 又变回"打架"。
      if (d.serverTaskId !== taskId || d.serverTaskStartedAt === 0)
        d.serverTaskStartedAt = Date.now();
      d.serverTaskId = taskId;
      d.pendingSentRefs = null;
      d.pendingSentRefsDraft = null;
    });
    if (pending?.length) this.pushSentRefs(sessionId, taskId, pending);
    this.persistNow(sessionId);
  },

  /** 钟面信号：lastBizTs/lastDataTime 以 getter 桥接 session 数字字段（heartbeatTs 直接读值），
   *  保持 ref 语义稳定，供 waitClock 消费；session 不存在返回按 id 缓存的零信号活视图（render 期不创建 session）。
   *  2026-09-30 08:44:31 小欧 - 原缺会话分支返回**冻结的** ZERO_CLOCK，而组件层桥接的
   *   waitClock 用 useMemo([id, snapshot.heartbeatTs]) 缓存——首渲染拿到冻结零信号后，会话随后
   *   建立也不会换引用（heartbeatTs 仍 0）→ 组件永久持有零钟面，等待动画与静默升档全失效。
   *   改为与真会话视图同构的活视图（同一 makeClockView 构造器，DRY）：会话出现后自动报真值。 */
  getClockSignals(sessionId: string): ClockSignals {
    const s = sessions.get(sessionId);
    if (!s)
      return sessionId === '' ? ZERO_CLOCK : missingViewsOf(sessionId).clock;
    if (!s.clockSignalsView) s.clockSignalsView = makeClockView(() => s);
    return s.clockSignalsView;
  },

  /** 宽限期后释放客户端资源：不 cancel、不停任务、不删快照；终态快照再经终态 TTL 删条目。
   *  2026-11-03 小欧 - 状态裁决移交 settleReleasedSession(以后端 chat_tasks 为准)；计时改 releasedTimer 单飞。 */
  releaseUnsubscribed(sessionId: string, graceMs = 60_000): void {
    const s = sessions.get(sessionId);
    if (!s || s.listeners.size > 0) return;
    s.releasedAt = Date.now();
    // 2026-09-30 08:31 小欧 - 已落终态者立即排期 TTL，不等宽限期。
    //   覆盖"上次 TTL 到点时仍有订阅者被 evictSession 拒收、计时空转"的情形——退订即补排。
    if (isTerminalStatus(s.status)) this.scheduleTerminalEviction(sessionId);
    if (s.releasedTimer !== null) window.clearTimeout(s.releasedTimer);
    s.releasedTimer = window.setTimeout(() => {
      s.releasedTimer = null;
      void settleReleasedSession(sessionId);
    }, graceMs);
  },

  /** 删除内存条目：只删 Map entry，不删 sessionStorage 备份，不碰后端任务 */
  evictSession(sessionId: string): void {
    const cur = sessions.get(sessionId);
    if (!cur || cur.listeners.size > 0) return;
    // 2026-11-03 小欧 - 放行 settledAt: 已释放连接的条目(含非终态)不持有资源, 可回收;
    //   系统级"还在跑"由 /sessions/tasks/running 表达, 内存条目回收不丢信息。
    if (
      !isTerminalStatus(cur.status) &&
      cur.status !== 'idle' &&
      cur.settledAt === null
    )
      return;
    purgeSessionEntry(sessionId, cur);
  },

  /** 删除会话专用（4.6.2）：后端删除接口确认成功后调用——断连接+清定时器+移除条目+删快照与草稿。
   *  与 evictSession 不同：不受 listeners.size/终态限制（删除是显式终局命令）；不调后端 cancel。 */
  destroySession(sessionId: string): void {
    const cur = sessions.get(sessionId);
    if (cur) {
      cur.intentionalAbort = true;
      cur.abortController?.abort();
      cur.abortController = null; // 断 SSE/fetch 连接
      cur.pollSignal.aborted = true; // 断轮询观察
      // 2026-09-30 小欧 - 收敛到单一出口（原 for 循环形态，且漏置 terminalEvictTimer = null）
      clearSessionTimers(cur);
      sessions.delete(sessionId); // 移除 Map 条目（显式终局，不看 listeners.size）
      missingViews.delete(sessionId); // 2026-09-30 08:44:31 小欧 - 同 evictSession 回收缺会话活视图
    }
    backupRemove(sessionId); // 删快照
    saveDraft(sessionId, ''); // 清草稿
  },

  /** 实现已归模块级 persistNowOf（见其注释的说明），本方法仅为对外 API 保留 */
  persistNow(sessionId: string): void {
    persistNowOf(sessionId);
  },

  /** 恢复：legacy 归一已由备份加载 load 完成（legacyToBackup），本函数不再有 version!==2 死分支。
   *  ① 过滤未完成 action 预览步（真实 useSSE.ts:612-614：拦截/拒绝的 action 不落库）；
   *  ② 不恢复 isConnected——连接态由在飞连接决定，恢复后未连即 false。 */
  async restore(sessionId: string): Promise<'ok' | 'invalid'> {
    const raw = backupLoad(sessionId);
    if (!raw || raw.version !== 2) return 'invalid';
    const s = this.ensureSession(sessionId);
    const b = raw as StreamBackup;
    if (!isAnchorGroupIntact(b)) return 'invalid'; // 锚点组非同一快照即丢弃，走历史加载
    // 2026-09-30 小欧 - 剥掉备份专属字段后整体展开：原手工列举 13 字段致已落盘的 heartbeatTs
    //   被静默丢弃（恢复后心跳钟面恒 0）；展开式使今后新增快照字段自动纳入，遗漏会被 TS 捕获。
    //   pendingMessage / linkEnabled 是会话真实字段且备份里同名，必须留在 rest 内随之恢复
    //   （曾被一并 void 掉致待发草稿与上下文链接模式丢失，比原缺陷更严重）。
    const {
      version,
      revision,
      sessionId: _sid,
      taskId,
      steps,
      hitlWaitingKeys,
      updatedAt,
      isConnected,
      ...rest
    } = b;
    void version;
    void revision;
    void _sid;
    void taskId;
    void steps;
    void hitlWaitingKeys;
    void updatedAt;
    void isConnected;
    commit(s, (d) =>
      Object.assign(d, rest, {
        // 2026-10-01 小欧 - 终态快照的 taskId 不作续传锚点。
        //   原无条件 serverTaskId = b.taskId，使"上次已完成任务"被当当前任务 → resumeStreamRequest
        //   对已完结 taskId 发 GET(after_seq)，同时守卫 activeTaskId===serverTaskId 被迫成立，
        //   右栏把在跑任务误判为"当前任务"或反之。终态任务无需续传，置 null 即可；
        //   steps/metaFrames 仍照常恢复，供给历史回放。
        serverTaskId: isTerminalStatus(b.status) ? null : b.taskId,
        // 2026-11-03 小欧 - 备份 status 是外部字符串(旧版可能写入 DB 词 executing), 按边界规则统一走 toStreamStatus,
        //   否则显式成员判定的 isRunningStatus 会把这会话判成"不在跑"(顶栏/角标漏报)。
        status: toStreamStatus(b.status),
        executionSteps: b.steps.filter(
          (st) => !(st.type === 'action' && st.preview === true)
        ),
        // 不恢复 isConnected——连接态由在飞连接决定，恢复后未连即 false（见上方方法注释②）
        isConnected: false,
        // 2026-09-30 小欧 - reconnectStatus 同理显式归零：它被 Omit 出备份（连接态属运行时量），
        //   若不重置则沿用内存现值，刷新后可能残留 reconnecting/failed 而 UI 一直显示"重连中"
        reconnectStatus: 'idle',
        hitlWaitingKeys: new Set(b.hitlWaitingKeys ?? []),
        // 2026-10-22 小欧 - 老备份无台账字段 → 显式给空数组，
        //   避免 getSentRefLedger 对 undefined 调 .filter 抛错（展开式恢复会把缺字段原样带入）
        sentRefLedger: b.sentRefLedger ?? [],
        // 2026-11-18 商量 - 老备份无 question 字段 → 显式 null(展开式会把 undefined 原样带入)
        pendingQuestion: b.pendingQuestion ?? null,
        // 2026-11-19 小欧: 老备份无 schedule 字段 → 显式 null(还原清单卡隐藏态)
        scheduleList: b.scheduleList ?? null,
      })
    );
    return 'ok';
  },

  /** task_started 即时锚定: 事件自带 task_id/created_at, 不依赖 DB 落库; isProcessing(用户 POST)与陈旧信封不抢锚点 — 小欧-2026-12-04 */
  onTaskStarted(sessionId: string, taskId: string, createdAt: string): boolean {
    const s = sessions.get(sessionId);
    if (!s || s.serverTaskId === taskId) return false; // 无运行时 / 已锚定同一任务
    if (s.isProcessing) return false; // 用户正在 POST, 交 sendMessage 自己锚定
    const startedAt = Date.parse(createdAt);
    if (Number.isFinite(startedAt) && startedAt < s.serverTaskStartedAt) {
      return false; // 陈旧信封: 比当前锚点更早, 不抢锚点
    }
    const oldTask = s.serverTaskId;
    attachTaskStream(s, taskId, createdAt);
    console.info(
      `[Store] task_started 即时锚定 session=${sessionId} old=${oldTask ?? '-'} -> new=${taskId}`
    );
    return true;
  },

  /** 生成不可变备份快照：lastSeq 与 steps 必须来自同一 revision（原子性要求）。
   *  实现已归模块级 toBackupOf（见其注释的说明），本方法仅为对外 API 保留。 */
  toBackup(sessionId: string): StreamBackup {
    return toBackupOf(sessionId);
  },
};
