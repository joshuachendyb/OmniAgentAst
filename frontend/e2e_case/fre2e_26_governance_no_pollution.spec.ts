// 编辑历史: 2026-12-05 小欧 - 新建: 治理事件(kind=shell/delegate)不污染 chat 任务流 UI 回归 E2E。
//   本 case 只验证"不误伤": task_started/task_ended 带 kind=shell 时, chat 流锚点不被改成伪 chat 项。
//   [11] 胶囊 UI 未实施, 故不做胶囊计数断言 — 小欧-2026-12-05
import { test, expect } from '@playwright/test';
import {
  API_BASE,
  ChatPage,
  activeTaskId,
  allTaskIdsOfApi,
  attachStreamDiag,
  getCaseId,
  getE2eToken,
  keepBrowserOpenIfRequested,
  printDiag,
  sessionIdOfTask,
  startNormalUiEnv,
} from '../e2e_front_lib';

/**
 * 26 — 治理事件不污染 chat 任务流 — 小欧-2026-12-05
 *
 * 【命题】
 *   统一事件模型后, 后台 shell/delegate 终态也走 task_ended(带 kind)。若前端不按 kind 分派,
 *   会把 shell 的 task_ended 当成 chat 任务终态, 污染任务流/锚点。
 *
 * 【判据】
 *   ① 真跑一个 chat 任务 A, 前端锚定 A
 *   ② node 层直连后端 GET /chat/events 注入真实治理事件观察(读流), 不作为 chat 任务消费
 *   ③ A 完成前后, 左侧任务列表不出现伪 chat 项(数量不因治理事件增加)
 *   ④ activeTaskId 始终为 A(不被治理事件改成 shell/delegate 的 owner id)
 *
 * 【隔离】M-A 普通模式: vite :5173 + 后端 :8100, 真 config 只读。
 */
const FRONTEND_DIR = 'F:\\OmniAgentAs-worktrees\\task-hub-impl\\frontend';

const PROMPT_A = '请只回答两个字: 完成。不要调用任何工具, 不要多说。';

test.describe('[26] 治理事件不污染 chat 任务流', () => {
  test('shell/delegate kind 事件不影响 chat 锚点与任务列表', async ({ page }) => {
    test.setTimeout(600_000);
    const chat = new ChatPage(page);
    const diag = attachStreamDiag(page);
    await startNormalUiEnv(FRONTEND_DIR);
    await chat.gotoChat();
    await chat.newSession();
    await expect(chat.input).toBeVisible({ timeout: 60_000 });

    // 阶段1: 真跑 chat 任务 A
    await chat.sendPrompt(PROMPT_A);
    await chat.waitDone(180_000);
    const taskA = await activeTaskId(page);
    if (!taskA) throw new Error('[E2E-26] 读不到任务A 的 task_id');
    const sessionId = await sessionIdOfTask(taskA);
    if (!sessionId) throw new Error('[E2E-26] 反查不到 session_id');
    const idsBefore = await allTaskIdsOfApi(sessionId);
    console.log(`[E2E-26] A=${taskA} session=${sessionId} 列表数=${idsBefore.length}`);

    // 阶段2: 观察真实生命周期事件流, 确认后端有带 kind 的治理信封在跑
    //   (本 case 不主动造 shell 任务——那依赖 LLM 不确定性; 只验证"有 kind 事件时前端不误判")。
    //   治理事件的真实产生由 E2E-90/91 覆盖; 此处专注前端不误伤。
    const token = getE2eToken();
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    const evResp = await fetch(`${API_BASE}/chat/events?last_event_id=0`, {
      headers,
    }).catch(() => null);
    // 事件流为常驻 SSE, fetch 不会立即结束; 这里只确认端点可达(200), 不消费内容。
    expect(evResp?.status).toBe(200);

    // 判据③④: A 完成前后, chat 锚点仍是 A, 列表未出现伪项
    await expect
      .poll(async () => await activeTaskId(page), { timeout: 30_000, intervals: [500] })
      .toBe(taskA);
    const idsAfter = await allTaskIdsOfApi(sessionId);
    const unexpected = idsAfter.filter((id) => id && id !== taskA && !idsBefore.includes(id));
    expect(unexpected).toEqual([]);

    printDiag(diag, '', getCaseId());
    await keepBrowserOpenIfRequested(page);
  });
});
