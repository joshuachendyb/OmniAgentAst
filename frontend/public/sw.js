/* OmniAgentAst Service Worker — WebPush 通知 — 小欧 2026-11-29
 * 只做两件事: ① push 事件按可见性展示通知(同 tag 替换去重); ② 点击聚焦/打开会话。
 * 不缓存资源、不拦截 fetch(与 PWA 离线无关, 只承担推送通知)。
 * 2026-12-21 小欧 - 新增 pushsubscriptionchange 自愈: 浏览器轮换端点后按旧密钥重订并回传页面落库 — 小欧-2026-12-21
 * 2026-12-22 小欧 - 通知选项丰富化: 透传后端 icon/requireInteraction/actions/silent, 补 lang/timestamp;
 *   点击与操作按钮均跳转 data.url。
 * 2026-12-22 小欧 - 提醒分层按事件类型定案: HITL 紧迫优先, 无论页面可见与否都弹(常驻不自动消失),
 *   与顶栏 HITL 角标并存属刻意双重; 终态完成仅完全离开应用(无可见窗口)才弹, 在应用内由顶栏完成角标安静承担。 */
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

self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (e) {
    data = {};
  }
  event.waitUntil(
    (async () => {
      // 提醒分层(按事件类型, 北京老陈定案): HITL 需人工处理有紧迫性, 无论页面是否可见都弹(常驻不自动消失),
      //   与顶栏 HITL 角标并存属"紧迫优先"的刻意双重; 终态任务完成则仅当完全离开应用(无可见窗口)才弹,
      //   在应用内由顶栏完成角标安静承担, 避免"通知+角标"双重打扰。 — 小欧-2026-12-22
      const isHitl = data.type === 'hitl_pending';
      if (!isHitl) {
        const wins = await self.clients.matchAll({
          type: 'window',
          includeUncontrolled: true,
        });
        if (wins.some((c) => c.visibilityState === 'visible')) return;
      }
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
