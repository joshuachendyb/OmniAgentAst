// 编辑历史: 2026-12-04 小欧 - 新建: 后台续跑新任务前端自动渲染 E2E。验证 task_started 推送 +
//   DB 权威对账(reconcileSession)让前端自动锚定"别处发起"的新任务, 无需手动点任务/刷新 — 小欧-2026-12-04
// 编辑历史: 2026-12-04 小欧 - 三堂会审整改: ①判据③改浏览器实际 GET /chat/stream/{B} 且 RES 200 的硬证据
//   (原靠 console 帧计数且 statusB==='executing' 才判, 任务跑完即静默跳过 = 漏判"没接流");
//   ②判据④改断言发送钮可见/停止钮不可见(直接判 UI 解锁, 原只看 textarea 可见可输);
//   ③直连发起的响应体改后台 drain(不读会 TCP 背压卡死后端 agent 的 SSE 写);
//   ④超时预算 900s→1500s(最坏累计约 1230s, 原值必超时); ⑤探针产物 afterEach 清理 — 小欧-2026-12-04
// 编辑历史: 2026-12-04 小欧 - 三堂会审整改(二轮): 探针路径单源化(PROBE_DIR/PROBE_FILE → 提示词与清理
//   共用, 消除三处字面量各自漂移; 去掉与 backend/frontend 父子重叠的项目根重复项) — 小欧-2026-12-04
import { test, expect } from '@playwright/test';
import { rm } from 'node:fs/promises';
import path from 'node:path';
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
 *   ③ 前端真的接上了 B 的流: 浏览器实际发出 GET /chat/stream/{B} 且响应 200(网络硬证据, 不看帧计数)
 *   ④ B 完成后前端 UI 解锁: 发送钮可见 + 停止钮不可见(直接判回到可发送态), 不卡在"中断暂停"
 *
 * 【隔离】M-A 普通模式: vite :5173 + 后端 :8100(BACKEND_PORT), 真 config 只读。
 */
const FRONTEND_DIR = 'F:\\OmniAgentAs-worktrees\\task-hub-impl\\frontend';
const BACKEND_DIR = 'F:\\OmniAgentAs-worktrees\\task-hub-impl\\backend';

/** 探针文件与落点目录：单源定义，供"提示词目标路径"与"afterEach 清理"共用，
 *  避免两处各写一份字面量而漂移 — 小欧-2026-12-04
 *  落点为真项目根 E:\\test_dir(与 fre2e_19/21 同口径)，不用系统 temp：
 *  文件工具受安全边界约束，写授权目录之外可能被拦截，探针须落在可写可见处。
 *  LLM 若忽略绝对路径而按 cwd 落地，实际可能落 backend/frontend 目录，故三处一并清理。 */
const PROBE_FILE = 'e2e_bg_resume_probe.md';
const PROBE_DIR = 'E:\\test_dir';
/** 提示词用的正斜杠形态（LLM 对 Windows 反斜杠在 JSON 里易二次转义） */
const PROBE_PATH_FOR_PROMPT = `${PROBE_DIR.replace(/\\/g, '/')}/${PROBE_FILE}`;
const PROBE_PATHS = [PROBE_DIR, BACKEND_DIR, FRONTEND_DIR].map((dir) =>
  path.join(dir, PROBE_FILE)
);

/** 前置任务 A: 短, 必完成, 给"同会话已有历史任务"的前提 */
const PROMPT_A = '请只回答两个字: 完成。不要调用任何工具, 不要多说。';
/** 别处发起的任务 B: 有可见步骤(调一次真实文件工具), 给前端接管与渲染窗口 */
const PROMPT_B =
  `请严格按两步执行: 第一步, 用文件工具创建文件 ${PROBE_PATH_FOR_PROMPT}, 内容写 "B"; ` +
  '第二步, 回答一句话说明已创建。不要做其他事。';

/** node 层直连后端在同 session 发起任务(带 token), 只借响应头确认建任务, body 后台 drain —— 模拟"别处发起" */
async function launchTaskFromElsewhere(
  sessionId: string,
  content: string
): Promise<void> {
  const token = getE2eToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };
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
    throw new Error(
      `[E2E] 直连发起任务失败 HTTP ${resp.status}: ${await resp.text()}`
    );
  }
  // 响应头到达即证明后端已建任务。响应体必须后台 drain: 不读会触发 TCP 背压, 把后端 agent 的
  // SSE 写阻塞住(任务卡死/超时), 这是"别处发起"最容易被忽略的假失败源 — 小欧-2026-12-04
  const drain = async (): Promise<void> => {
    const reader = resp.body?.getReader();
    if (!reader) return;
    try {
      for (;;) {
        const { done } = await reader.read();
        if (done) return;
      }
    } catch {
      /* 连接结束即止: 本用例只借它建任务, 不消费内容 */
    }
  };
  void drain();
}

test.describe('[25] 后台续跑新任务 · 前端自动渲染', () => {
  // 探针产物清理: 无论用例成败都删, 避免把 B 造的文件留在仓库里 — 小欧-2026-12-04
  test.afterEach(async () => {
    for (const p of PROBE_PATHS) {
      await rm(p, { force: true }).catch(() => undefined);
    }
  });

  test('别处发起的新任务 → 前端 task_started 自动锚定渲染, 无需点/刷新', async ({
    page,
  }) => {
    test.setTimeout(1_500_000); // 最坏累计约 1230s(各阶段超时之和), 900s 必超时 — 小欧-2026-12-04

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
      throw new Error(
        '[E2E] 读不到任务A 的 task_id —— 左侧无 active 项, 不当通过处理'
      );
    }
    const sessionId = await sessionIdOfTask(taskIdA);
    if (!sessionId) {
      throw new Error(
        `[E2E] 反查不到任务A(${taskIdA}) 的 session_id, 不当通过处理`
      );
    }
    const statusA = await pollTaskStatus(sessionId, taskIdA, 120_000);
    if (statusA !== 'completed') {
      throw new Error(
        `[E2E] 前置任务A status=${statusA} 不是 completed, 前提不成立, 请重跑`
      );
    }
    console.log(
      `[E2E] 阶段1 A: session=${sessionId} task=${taskIdA} status=${statusA}`
    );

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
      throw new Error(
        '[E2E] 直连发起后 90s 内 DB 未出现新任务 B —— 后端未建任务, 不当通过处理'
      );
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
    console.log(
      `[E2E] 判据② activeTaskId 自动锚定到 B=${taskIdB}, 未点任务/未刷新 ✓`
    );

    // 判据③: 前端真的接上了 B 的流 —— 以浏览器实际发出的 GET /chat/stream/{B} 且 200 响应为硬证据。
    //   原判据靠 console 帧计数, 且 statusB==='executing' 才判: 任务一旦跑完就整段静默跳过,
    //   "没接流"反而被判通过(漏判)。网络证据与任务快慢无关 — 小欧-2026-12-04
    //   注意 REQ 与 RES 是两条独立日志(相差毫秒级), 必须合成同一条件轮询, 否则会拿到"只有 REQ"的瞬时快照。
    await expect
      .poll(
        () =>
          diag.streamReqs.some(
            (l) =>
              l.includes('RES 200') && l.includes(`/chat/stream/${taskIdB}`)
          ),
        { timeout: 120_000, intervals: [500] }
      )
      .toBeTruthy();
    const streamB = diag.streamReqs.filter((l) =>
      l.includes(`/chat/stream/${taskIdB}`)
    );
    console.log(`[E2E] 判据③ 已接上 B 的流: ${streamB.join(' | ')}`);

    // 判据④: B 完成后前端 UI 解锁 —— 发送钮回来、停止钮消失, 不卡"中断暂停"
    const statusBFinal = await pollTaskStatus(sessionId, taskIdB, 420_000);
    console.log(`[E2E] 判据④ B 终态 status=${statusBFinal}`);
    if (statusBFinal === 'failed' || statusBFinal === 'cancelled') {
      printDiag(diag, readLogSince(BLOG, logBase), getCaseId());
      throw new Error(
        `[E2E] 任务B 终态为 ${statusBFinal}(本 case 未点停止), DIAG 见上`
      );
    }
    if (statusBFinal !== 'completed') {
      throw new Error(`[E2E] 任务B 终态为 ${statusBFinal}, 不当通过处理`);
    }
    // 任务终态后前端必须解锁: 发送钮回来、停止钮消失 —— 直接判"能否再发", 不靠 textarea 可见性推断
    await expect(chat.sendBtn).toBeVisible({ timeout: 60_000 });
    await expect(chat.stopBtn).toBeHidden({ timeout: 60_000 });
    await expect(chat.input).toBeVisible({ timeout: 30_000 });

    // A 不受影响
    if ((await statusOfTask(sessionId, taskIdA)) !== 'completed') {
      throw new Error('[E2E] 任务A 被误改, 不当通过处理');
    }

    printDiag(diag, readLogSince(BLOG, logBase), getCaseId());
    await keepBrowserOpenIfRequested(page);
  });
});
