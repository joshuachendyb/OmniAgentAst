/* OmniAgentAst Service Worker — WebPush 通知 — 小欧 2026-11-29
 * 只做两件事: ① push 事件按可见性展示通知(同 tag 替换去重); ② 点击聚焦/打开会话。
 * 不缓存资源、不拦截 fetch(与 PWA 离线无关, 只承担推送通知)。
 * 2026-12-21 小欧 - 新增 pushsubscriptionchange 自愈: 浏览器轮换端点后按旧密钥重订并回传页面落库 — 小欧-2026-12-21
 * 2026-12-22 小欧 - 通知选项丰富化: 透传后端 icon/requireInteraction/actions/silent, 补 lang/timestamp;
 *   点击与操作按钮均跳转 data.url。
 * 2026-12-22 小欧 - 可见性抑制改为按会话判定: 原来任一窗口可见就抑制, 并行会话在跑时
 *   用户停在别的会话就收不到完成/HITL 通知; 现仅当可见窗口正显示通知所属会话才抑制,
 *   前台会话由页面 postMessage 登记(URL 无 session_id 的采用态也能判定), 无登记时回退解析窗口 URL。 */
self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

// 订阅轮换: 端点到期/换新时浏览器发出此事件。按旧订阅的应用服务器密钥重订,
// 并把新订阅回传已打开页面落库; 无页面时下次启动的对账(reconcilePush)补登。
self.addEventListener('pushsubscriptionchange', (event) => {
  event.waitUntil(
    (async () => {
      const oldSub = event.oldSubscription;
      let sub = event.newSubscription;
      if (!sub && oldSub) {
        sub = await self.registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: oldSub.options.applicationServerKey,
        });
      }
      if (!sub) return;
      const json = sub.toJSON();
      const wins = await self.clients.matchAll({
        type: 'window',
        includeUncontrolled: true,
      });
      for (const c of wins) {
        c.postMessage({
          type: 'push-subscription-changed',
          subscription: json,
        });
      }
    })()
  );
});

// 前台会话登记(按客户端 id): 页面可见 ≠ 用户正在看该会话。
// 页面在会话切换/卸载时 postMessage; SW 被回收后重置, 由窗口 URL 兜底。
const foregroundByClient = new Map();

function sessionOfUrl(raw) {
  try {
    const u = new URL(raw, self.location.origin);
    return u.searchParams.get('session_id') || null;
  } catch (e) {
    return null;
  }
}

function sessionOfPush(data) {
  if (typeof data.session_id === 'string' && data.session_id) {
    return data.session_id;
  }
  return sessionOfUrl(data.url || '/');
}

self.addEventListener('message', (event) => {
  const msg = event.data || {};
  if (msg.type !== 'foreground-session') return;
  const id = event.source && event.source.id;
  if (!id) return;
  foregroundByClient.set(id, {
    mounted: msg.mounted === true,
    sessionId: typeof msg.sessionId === 'string' ? msg.sessionId : null,
  });
});

self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (e) {
    data = {};
  }
  event.waitUntil(
    (async () => {
      // 仅当可见窗口正显示通知所属会话才抑制: 并行会话在跑时, 停在别的会话仍应收到通知。
      // SW 自身无 document, matchAll 返回的 WindowClient 有 visibilityState 与 url。
      const wins = await self.clients.matchAll({
        type: 'window',
        includeUncontrolled: true,
      });
      const liveIds = new Set(wins.map((c) => c.id));
      for (const id of foregroundByClient.keys()) {
        if (!liveIds.has(id)) foregroundByClient.delete(id);
      }
      const visible = wins.filter((c) => c.visibilityState === 'visible');
      const target = sessionOfPush(data);
      const watchingTarget = target
        ? visible.some((c) => {
            const fg = foregroundByClient.get(c.id);
            const sid = fg && fg.mounted ? fg.sessionId : sessionOfUrl(c.url);
            return sid === target;
          })
        : visible.length > 0;
      if (watchingTarget) return;
      const options = {
        body: data.body || '',
        tag: data.tag,
        data: { url: data.url || '/' },
        icon: data.icon || '/icon-192.png',
        badge: '/icon-192.png',
        lang: 'zh-CN',
        timestamp: Date.now(),
        renotify: false,
        silent: data.silent === true,
        requireInteraction: data.requireInteraction === true,
      };
      if (Array.isArray(data.actions) && data.actions.length) {
        options.actions = data.actions;
      }
      await self.registration.showNotification(
        data.title || 'OmniAgentAst',
        options
      );
    })()
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const target =
    (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    (async () => {
      const wins = await self.clients.matchAll({
        type: 'window',
        includeUncontrolled: true,
      });
      for (const c of wins) {
        if ('focus' in c) {
          await c.focus();
          if ('navigate' in c) await c.navigate(target);
          return;
        }
      }
      await self.clients.openWindow(target);
    })()
  );
});
