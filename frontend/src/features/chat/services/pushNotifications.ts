/**
 * pushNotifications - 页面侧 Web Push 通知回收(关闭 HITL 常驻通知) — 小欧-2026-12-22
 *
 * sw.js 以 tag=`hitl_<id>` + requireInteraction 展示待确认通知; 应用内处理/刷新待办后
 * 这些通知不会自动消失, 由页面侧按权威待办集合回收。仅操作本 registration 的通知。
 */
const HITL_TAG_PREFIX = 'hitl_';

async function getReg(): Promise<ServiceWorkerRegistration | null> {
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) {
    return null;
  }
  try {
    return (await navigator.serviceWorker.getRegistration()) ?? null;
  } catch {
    return null;
  }
}

/** 关闭指定 tag 的通知(不存在时静默) */
export async function closePushNotification(tag: string): Promise<void> {
  if (!tag) return;
  const reg = await getReg();
  if (!reg) return;
  try {
    const list = await reg.getNotifications({ tag });
    list.forEach((n) => n.close());
  } catch {
    // 浏览器不支持 getNotifications 时静默
  }
}

/** 回收陈旧 HITL 常驻通知: 保留 keepIds 内的, 其余 hitl_* 全部关闭 */
export async function closeStaleHitlNotifications(
  keepIds: ReadonlySet<string>
): Promise<void> {
  const reg = await getReg();
  if (!reg) return;
  try {
    const list = await reg.getNotifications();
    list.forEach((n) => {
      const tag = n.tag;
      if (!tag.startsWith(HITL_TAG_PREFIX)) return;
      if (keepIds.has(tag.slice(HITL_TAG_PREFIX.length))) return;
      n.close();
    });
  } catch {
    // 浏览器不支持 getNotifications 时静默
  }
}
