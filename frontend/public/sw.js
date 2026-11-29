/* OmniAgentAst Service Worker — WebPush 通知 — 小欧 2026-11-29
 * 只做两件事: ① push 事件按可见性展示通知(同 tag 替换去重); ② 点击聚焦/打开会话。
 * 不缓存资源、不拦截 fetch(与 PWA 离线无关, 只承担推送通知)。 */
self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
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
      // 页面可见即抑制: SW 自身无 document, 但 matchAll 返回的 WindowClient 有 visibilityState。
      const wins = await self.clients.matchAll({
        type: 'window',
        includeUncontrolled: true,
      });
      if (wins.some((c) => c.visibilityState === 'visible')) return;
      await self.registration.showNotification(data.title || 'OmniAgentAst', {
        body: data.body || '',
        tag: data.tag,
        data: { url: data.url || '/' },
        icon: '/icon-192.png',
        badge: '/icon-192.png',
        renotify: false,
      });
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
