// 编辑历史: 2026-12-04 小欧 - 新建: 后台续跑新任务前端自动渲染 E2E。验证 task_started 推送 +
//   DB 权威对账(reconcileSession)让前端自动锚定"别处发起"的新任务, 无需手动点任务/刷新 — 小欧-2026-12-04
import { test, expect } from '@playwright/test';
import {
  API_BASE,
  ChatPage,
  activeTaskId,
  allTaskIdsOfApi,
  attachStreamDiag,
  getCaseId,
  getE2eToken,
  getTodayLogPath,
  keepBrowserOpenIfRequested,
  logBaseOf,
  pollTaskStatus,
  printDiag,
  readLogSince,
  sessionIdOfTask,
  startNormalUiEnv,
  statusOfTask,
} from '../e2e_front_lib';

/**
 * 25 — 后台续跑新任务的【前端自动渲染】全链路 E2E — 小欧-2026-12-04
 *
 * 【命题】
 *   一个会话里先跑完任务 A; 随后由"别处"(本 case 用 node 层直连后端 API, 模拟后台 shell 完成后
 *   resume_session_with_notice 发起的续跑任务)在同一 session 发起任务 B。**浏览器 UI 全程不经过
 *   sendMessage**, 前端要仅靠后端的 task_started 信封 + DB 权威对账自动把右栏锚定到 B 并渲染其步骤。
 *
 * 【为什么用直连 API 而不是让 LLM 调后台 shell 工具】
 *   真·后台 shell 完成依赖 LLM 是否调用 background 工具, 不确定、易 flake。task_started 是 register_task
 *   在任务入表时同步发出的同一信封, 不管任务由"用户发消息 / 后台续跑 / 直连 API"发起都走它。
 *   直连 API 精确复现"任务由别处发起、前端未走 sendMessage"这一关键前提, 且完全真实(真后端/真LLM/真SQLite)。
 *
 * 【判据】
 *   ① 列表出现新 task_id B(≠A)
 *   ② activeTaskId 自动变成 B —— 无需点左侧任务、无需刷新(本 case 的核心)
 *   ③ B 执行中前端真的渲染了它的步骤(SSE 帧流入)
 *   ④ B 完成后前端 UI 解锁(isReceiving 翻 false, 发送钮回来), 不卡在"中断暂停"
 *
 * 【隔离】M-A 普通模式: vite :5173 + 后端 :8100(BACKEND_PORT), 真 config 只读。
 */
const FRONTEND_DIR = 'F:\\OmniAgentAs-01\\frontend';
const BACKEND_DIR = 'F:\\OmniAgentAs-01\\backend';

/** 前置任务 A: 短, 必完成, 给"同会话已有历史任务"的前提 */
const PROMPT_A = '请只回答两个字: 完成。不要调用任何工具, 不要多说。';
/** 别处发起的任务 B: 有可见步骤(调一次真实文件工具), 给前端接管与渲染窗口 */
const PROMPT_B =
  '请严格按两步执行: 第一步, 用文件工具在当前工作目录创建一个名为 e2e_bg_resume_probe.md 的文件, 内容写 "B"; ' +
  '第二步, 回答一句话说明已创建。不要做其他事。';

/** node 层直连后端在同 session 发起任务(带 token), 不消费 SSE body —— 模拟"别处发起" */
async function launchTaskFromElsewhere(sessionId: string, content: string): Promise<void> {
  const token = getE2eToken();
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  const resp = await fetch(`${API_BASE}/chat/stream`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      messages: [{ role: 'user', content }],
      stream: true,
      session_id: sessionId,
      link_enabled: false,
      allow_interject: false,
    }),
  });
  if (!resp.ok) {
    throw new Error(`[E2E] 直连发起任务失败 HTTP ${resp.status}: ${await resp.text()}`);
  }
  // 响应头到达即证明后端已建任务; 不消费 body(让 agent 在独立后台任务继续跑)。
}

test.describe('[25] 后台续跑新任务 · 前端自动渲染', () => {
  test('别处发起的新任务 → 前端 task_started 自动锚定渲染, 无需点/刷新', async ({ page }) => {
    test.setTimeout(900_000);

    const chat = new ChatPage(page);
    const diag = attachStreamDiag(page);
    const BLOG = getTodayLogPath(BACKEND_DIR);

    await startNormalUiEnv(FRONTEND_DIR);
    await chat.gotoChat();
    await chat.newSession();
    await expect(chat.input).toBeVisible({ timeout: 60_000 });
    const logBase = logBaseOf(BLOG);

    // ═══ 阶段1: 前置任务 A(短, 必完成) ═══
    await chat.sendPrompt(PROMPT_A);
    await chat.waitDone(180_000);
    const taskIdA = await activeTaskId(page);
    if (!taskIdA) {
      throw new Error('[E2E] 读不到任务A 的 task_id —— 左侧无 active 项, 不当通过处理');
    }
    const sessionId = await sessionIdOfTask(taskIdA);
    if (!sessionId) {
      throw new Error(`[E2E] 反查不到任务A(${taskIdA}) 的 session_id, 不当通过处理`);
    }
    const statusA = await pollTaskStatus(sessionId, taskIdA, 120_000);
    if (statusA !== 'completed') {
      throw new Error(`[E2E] 前置任务A status=${statusA} 不是 completed, 前提不成立, 请重跑`);
    }
    console.log(`[E2E] 阶段1 A: session=${sessionId} task=${taskIdA} status=${statusA}`);

    // ═══ 阶段2: "别处"直连后端在同 session 发起任务 B(浏览器 UI 不走 sendMessage) ═══
    const tasksBeforeB = await allTaskIdsOfApi(sessionId);
    await launchTaskFromElsewhere(sessionId, PROMPT_B);

    // 轮询 DB 直到出现新 task_id B(≠A)
    let taskIdB = '';
    const dlB = Date.now() + 90_000;
    while (Date.now() < dlB && !taskIdB) {
      const ids = await allTaskIdsOfApi(sessionId);
      const fresh = ids.find((id) => id && !tasksBeforeB.includes(id));
      if (fresh) taskIdB = fresh;
      else await page.waitForTimeout(500);
    }
    if (!taskIdB) {
      printDiag(diag, readLogSince(BLOG, logBase), getCaseId());
      throw new Error('[E2E] 直连发起后 90s 内 DB 未出现新任务 B —— 后端未建任务, 不当通过处理');
    }
    console.log(`[E2E] 阶段2 B: task=${taskIdB} (A=${taskIdA})`);

    // 判据①: 列表出现 B
    await expect
      .poll(async () => (await allTaskIdsOfApi(sessionId)).includes(taskIdB), {
        timeout: 60_000,
        intervals: [500],
      })
      .toBeTruthy();

    // 判据②(核心): activeTaskId 自动变成 B —— 不点任务、不刷新
    //   旧实现因 pendingMessage/isRunningStatus 守卫挡死 task_started, 右栏停在 A, 此处必红。
    await expect
      .poll(async () => await activeTaskId(page), {
        timeout: 120_000,
        intervals: [500],
      })
      .toBe(taskIdB);
    console.log(`[E2E] 判据② activeTaskId 自动锚定到 B=${taskIdB}, 未点任务/未刷新 ✓`);

    // 判据③: B 执行中前端真的渲染步骤(SSE 帧流入, console 出现 B 的帧)
    const statusB = await statusOfTask(sessionId, taskIdB);
    if (statusB === 'executing') {
      const base = diag.consoleAll.length;
      const watchMs = 90_000;
      const dlWatch = Date.now() + watchMs;
      let framesIn = 0;
      while (Date.now() < dlWatch && framesIn < 3) {
        await page.waitForTimeout(1000);
        framesIn = diag.consoleAll.length - base;
      }
      console.log(`[E2E] 判据③ B 执行中 ${watchMs / 1000}s 内 SSE 帧流入=${framesIn}`);
      expect(framesIn, '前端未收到 B 的内容帧 —— 新任务虽锚定但流没接上').toBeGreaterThan(0);
    }

    // 判据④: B 完成后前端 UI 解锁 —— 发送钮回来(isReceiving 翻 false), 不卡"中断暂停"
    const statusBFinal = await pollTaskStatus(sessionId, taskIdB, 420_000);
    console.log(`[E2E] 判据④ B 终态 status=${statusBFinal}`);
    if (statusBFinal === 'failed' || statusBFinal === 'cancelled') {
      printDiag(diag, readLogSince(BLOG, logBase), getCaseId());
      throw new Error(`[E2E] 任务B 终态为 ${statusBFinal}(本 case 未点停止), DIAG 见上`);
    }
    if (statusBFinal !== 'completed') {
      throw new Error(`[E2E] 任务B 终态为 ${statusBFinal}, 不当通过处理`);
    }
    // 任务终态后, 前端输入框发送钮应恢复(停止钮消失): textarea 可见且可输入即证明未卡在接收态
    await expect(chat.input).toBeVisible({ timeout: 30_000 });
    await expect
      .poll(async () => await chat.input.isEnabled(), { timeout: 60_000, intervals: [500] })
      .toBeTruthy();

    // A 不受影响
    if ((await statusOfTask(sessionId, taskIdA)) !== 'completed') {
      throw new Error('[E2E] 任务A 被误改, 不当通过处理');
    }

    printDiag(diag, readLogSince(BLOG, logBase), getCaseId());
    await keepBrowserOpenIfRequested(page);
  });
});
