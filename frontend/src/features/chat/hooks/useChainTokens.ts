// 编辑历史: 2026-08-28 小欧 - 从NewChatContainer抽离链累计token逻辑至独立hook(三堂会审: 零逻辑变更,仅复制重组) - 小欧-2026-08-28
// 编辑历史: 2026-08-30 小欧 - 设计文档 v1.103: 结束沿锚点加 latestTaskId 兜底(排序一义后 tasks[0]≈最旧, 原 DESC 首行=最新语义失效, 改显式最新锚点防 ASC 回归取错任务)
// 编辑历史: 2026-09-01 小欧 - 顶栏token双口径(北京老陈定案): 返回 { sessionTokens, chainTokens } 两组3字段结构, 前面会话累计(session)后面链累计(chain); 取数字段由 r.total_tokens 改为对应层 3 字段
// 编辑历史: 2026-09-01 小欧 - 实时/静态双源合并(北京老陈"三思三省"): 运行中读 SSE metaFrames 实时值(每轮LLM调用推), 静止/历史/重进读 DB 拉取值; 实时优先覆盖静态
// 编辑历史: 2026-09-09 小欧 - 存量warning清零-B3: 任务结束沿useEffect依赖数组真补serverTaskId/latestTaskId
//   (原漏导致结束锚点陈旧, 结束沿拉取可能用旧任务ID), 功能增强无退化 — 小欧-2026-09-09
// 编辑历史: 2026-09-11 小欧 - DB落库信号触发刷新修复: 删旧prevReceivingRef effect改hasFinalStats信号(final_stats到达=DB已落库才触发refreshTasks+拉token), 替代receiving翻false旧逻辑 — 小欧-2026-09-11
// 编辑历史: 2026-09-11 小欧 - 三堂会审修复: hasFinalStats effect原deps含tasks, 体内refreshTasks更新tasks引用致自激无限循环; 改key型边界触发器(含session|anchor)防重入, 会话切/新任务到自动复位 — 小欧-2026-09-11
// 编辑历史: 2026-09-12 小欧 - 三堂会审修复: ①删私有TokenTriple统一复用stepStyles.ts公用TokenLayer(DRY, 消类型碎片);
//   ②抽fetchTokens内部函数消除L64-71/L89-97重复的getChainTokens+setState(DRY), 行为等价 — 小欧-2026-09-12
// 编辑历史: 2026-11-18 小欧 - 链累计跨会话残留修复: 会话切换瞬间 serverTaskId/latestTaskId 可能仍是上一会话的值,
//   拿它配新 session_id 属矛盾查询(实测 GET /token-usage?session_id=<新>&task_id=<旧会话任务> 返回
//   会话累计 0 + 旧链累计, 顶栏「链累计」显示上一会话数据); 现只对**属于当前会话任务清单**的锚点发查询
//   (tasks 即本会话清单, 成员校验=归属校验), 锚点不符就等 tasks 到位再拉, 期间保持 reset 后的 '-' — 小欧-2026-11-18
import { useEffect, useRef, useState } from 'react';
import { tokenUsageApi } from '../../../services/api/task.api';
import type { TaskMetaFrames } from '../../../types/sse';
import { type TokenLayer } from '@/utils/stepStyles'; // 2026-09-12 小欧: 复用公用TokenLayer消重复私有形状 — 小欧-2026-09-12

/**
 * 顶栏 token hook：实时/静态双源合并（北京老陈 2026-09-01 三思三省定案）
 * - 运行中(isReceiving)：读 SSE metaFrames.sessionAccumulated/chainAccumulated 实时帧（每轮 LLM 调用后端下发, 见 react_cycle usage 帧）
 * - 静止/历史/重进会话：阅读加载补拉 + 任务结束沿拉取 的 DB 落库值
 * - 优先级：实时 metaFrames > 静态拉取。返回 { sessionTokens, chainTokens } 两组 3 字段。
 */

/**
 * 锚点归属校验：锚点必须出现在本会话的任务清单里才允许查询。
 * 会话切换瞬间 serverTaskId/latestTaskId 可能仍是上一会话的值，拿它配新 session_id 会得到
 * 「会话 0 + 旧链累计」的矛盾结果（后端同样拒绝该组合）— 小欧-2026-11-18
 */
const anchorInTasks = (
  taskId: string | null | undefined,
  tasks: { task_id: string }[]
): taskId is string => !!taskId && tasks.some((t) => t.task_id === taskId);

export function useChainTokens(
  sessionId: string | null,
  serverTaskId: string | null,
  isReceiving: boolean,
  latestTaskId: string | null, // 2026-08-30 小欧 diff⑤ v1.103: 最新任务显式锚点
  tasks: { task_id: string }[],
  refreshTasks: () => void,
  metaFrames: TaskMetaFrames // 2026-09-01 小欧: SSE 实时 token 帧源
) {
  const [sessionTokens, setSessionTokens] = useState<TokenLayer>(null); // 2026-09-01 小欧: 会话累计 token (TokenLayer复用) — 小欧-2026-09-12
  const [chainTokens, setChainTokens] = useState<TokenLayer>(null); // 2026-09-01 小欧: 链累计 token(原 number 改 3字段, TokenLayer复用) — 小欧-2026-09-12
  // 2026-09-01 小欧 修复: 会话切重置锚点去重标记（随 token 一同复位，防残留跨会话 key）
  const fetchedAnchorRef = useRef<string | null>(null);

  // 2026-09-12 小欧: 抽fetchTokens消除两处重复的getChainTokens+setState(DRY), 语义等价(静默失败) — 小欧-2026-09-12
  const fetchTokens = async (sid: string, tid: string): Promise<void> => {
    try {
      const r = await tokenUsageApi.getChainTokens({
        sessionId: sid,
        taskId: tid,
      });
      // 2026-09-01 小欧: 会话累计在前, 链累计在后(北京老陈定案), 均为3字段; 无值时置null
      setSessionTokens(r.session_accumulated_tokens ?? null);
      setChainTokens(r.chain_accumulated_tokens ?? null);
    } catch {
      // 拉取失败静默保持现状(与原 .catch(() => undefined) 等价) — 小欧-2026-09-12
    }
  };

  // 2026-09-01 小欧 实时源: 运行中 SSE usage 帧有值 → 实时覆盖顶栏(会话/链累计每轮随 LLM 调用跳动)
  useEffect(() => {
    if (metaFrames.sessionAccumulated)
      setSessionTokens(metaFrames.sessionAccumulated);
    if (metaFrames.chainAccumulated)
      setChainTokens(metaFrames.chainAccumulated);
  }, [metaFrames.sessionAccumulated, metaFrames.chainAccumulated]);

  // 2026-08-27 修复#42: 切换会话时重置跨会话泄漏状态
  useEffect(() => {
    setSessionTokens(null); // 2026-09-01 小欧: 会话累计同步复位
    setChainTokens(null);
    fetchedAnchorRef.current = null; // 2026-09-01 小欧: 同步复位去重标记
  }, [sessionId]);

  // 2026-09-01 小欧 修复: 顶部累计token历史/重进会话恒为'-'根因——原仅任务结束沿拉取一次, 会话加载不拉。
  //   补一段: 会话切+任务就绪+非接收中 → 主动拉取一次(anchorRef去重防重复), 与任务结束沿并存不退化。
  useEffect(() => {
    const anchorTaskId = serverTaskId ?? latestTaskId ?? tasks[0]?.task_id;
    // 2026-11-18 小欧 - 锚点不属于本会话(切会话瞬间的陈旧值)时不发查询: 这是后端会拒的矛盾组合，
    //   也是「链累计显示上一会话数据」的直接成因; 等 tasks 到位后本 effect 依赖变化会再跑 — 小欧-2026-11-18
    if (!sessionId || !anchorInTasks(anchorTaskId, tasks) || isReceiving)
      return;
    const key = `${sessionId}|${anchorTaskId}`;
    if (fetchedAnchorRef.current === key) return;
    fetchedAnchorRef.current = key;
    void fetchTokens(sessionId, anchorTaskId); // 2026-09-12 小欧: 复用 fetchTokens — 小欧-2026-09-12
  }, [sessionId, serverTaskId, latestTaskId, tasks, isReceiving]);

  // 小欧 2026-09-11 DB落库信号触发刷新: 刷新信号改 hasFinalStats(DB 已落库 t3')，替代 prevReceivingRef 旧逻辑 — 小欧-2026-09-11
  // 2026-09-11 小欧 三堂会审修复: effect deps含tasks, 体内refreshTasks更新tasks引用致自激无限循环; 用key型边界触发器(含sessionId+anchor)防重入(会话切/新任务到复位) — 小欧-2026-09-11
  const hasFinalStats = !!metaFrames?.finalStats;
  // key型边界触发器——hasFinalStats到达且session|anchor首次出现时触发一次, 后续tasks引用变化不重入; 会话切或新任务到时锚点变化自动复位 — 小欧-2026-09-11
  const _handledFinalStatsKeyRef = useRef<string | null>(null);
  useEffect(() => {
    const anchor = serverTaskId ?? latestTaskId ?? tasks[0]?.task_id;
    if (!hasFinalStats || !anchor) {
      _handledFinalStatsKeyRef.current = null;
      return;
    }
    const key = `${sessionId ?? ''}|${anchor}`;
    if (_handledFinalStatsKeyRef.current === key) return; // 同一次final沿已处理, 防自激循环
    _handledFinalStatsKeyRef.current = key;
    void refreshTasks();
    // 2026-11-18 小欧 - token 侧同样只认本会话任务: 刷新任务清单这件事与归属无关(照做),
    //   但拿陈旧跨会话锚点查 token 会得到错误口径 — 小欧-2026-11-18
    if (sessionId && anchorInTasks(anchor, tasks)) {
      void fetchTokens(sessionId, anchor); // 2026-09-12 小欧: 复用 fetchTokens — 小欧-2026-09-12
    }
  }, [
    hasFinalStats,
    refreshTasks,
    sessionId,
    tasks,
    serverTaskId,
    latestTaskId,
  ]);

  return { sessionTokens, chainTokens };
}
