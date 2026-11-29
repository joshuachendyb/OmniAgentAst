// 2026-11-29 小欧 - WebPush 订阅封装: SW 注册 + 订阅/退订 + 三级开关设置 + 状态查询
//   2026-11-29 小欧 - 审计修复(B1): 订阅落库回传用户已存的三级设置(先读后写),
//   不再用 DEFAULT_PUSH_TYPES 覆盖——否则重开总开关即丢失用户分类偏好。
import { API_BASE_URL, getAccessToken } from '@/services/api/client';
import { getDeviceId } from '@/services/deviceId';

/** 三级通知开关标签(用户可见文案): 任务完成 / HITL 授权确认 / question 问询 */
export const PUSH_TYPES = {
  task_ended: '任务完成通知',
  hitl_confirm: '操作授权HITL确认通知',
  hitl_question: 'question问询通知',
} as const;
export type PushType = keyof typeof PUSH_TYPES;
export const DEFAULT_PUSH_TYPES: PushType[] = [
  'task_ended',
  'hitl_confirm',
  'hitl_question',
];

function authHeaders(): Record<string, string> {
  const token = getAccessToken();
  return {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    'X-Device-Id': getDeviceId(),
  };
}

export function urlBase64ToUint8Array(base64: string): Uint8Array<ArrayBuffer> {
  const padding = '='.repeat((4 - (base64.length % 4)) % 4);
  const b64 = (base64 + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(b64);
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i += 1) out[i] = raw.charCodeAt(i);
  return out;
}

export async function registerSW(): Promise<ServiceWorkerRegistration | null> {
  if (!('serviceWorker' in navigator)) return null;
  try {
    return await navigator.serviceWorker.register('/sw.js');
  } catch (e) {
    console.warn('[push] Service Worker 注册失败', e);
    return null;
  }
}

/** 环境支持判定: 无 SW / PushManager / Notification 即不支持 */
export function isPushSupported(): boolean {
  return (
    typeof navigator !== 'undefined' &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    typeof Notification !== 'undefined'
  );
}

export async function isPushEnabled(): Promise<boolean> {
  if (!isPushSupported()) return false;
  if (Notification.permission !== 'granted') return false;
  const reg = await navigator.serviceWorker.getRegistration();
  const sub = await reg?.pushManager.getSubscription();
  return !!sub;
}

export async function enablePush(): Promise<boolean> {
  if (!isPushSupported()) return false;
  const perm = await Notification.requestPermission();
  if (perm !== 'granted') return false;

  const reg = await navigator.serviceWorker.ready;
  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    const res = await fetch(`${API_BASE_URL}/push/vapid-public-key`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw new Error(`取 VAPID 公钥失败: ${res.status}`);
    const { public_key } = (await res.json()) as { public_key: string };
    sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(public_key),
    });
  }

  const json = sub.toJSON();
  if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) {
    throw new Error('订阅信息不完整');
  }
  // B1 修复: 先读后写——未订阅时后端返回默认全开, 已订阅时保留用户三级设置
  const saved = await getPushSettings();
  const res = await fetch(`${API_BASE_URL}/push/subscribe`, {
    method: 'POST',
    headers: { ...authHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify({
      endpoint: json.endpoint,
      keys: json.keys,
      enabled_types: saved,
    }),
  });
  if (!res.ok) throw new Error(`保存订阅失败: ${res.status}`);
  return true;
}

export async function disablePush(): Promise<void> {
  const reg = await navigator.serviceWorker.getRegistration();
  const sub = await reg?.pushManager.getSubscription();
  if (!sub) return;
  await fetch(`${API_BASE_URL}/push/subscribe`, {
    method: 'DELETE',
    headers: { ...authHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify({ endpoint: sub.endpoint }),
  });
  await sub.unsubscribe();
}

/** 读三级开关: 后端订阅表为权威; 网络失败退回默认全开 */
export async function getPushSettings(): Promise<PushType[]> {
  try {
    const res = await fetch(`${API_BASE_URL}/push/settings`, {
      headers: authHeaders(),
    });
    if (!res.ok) return DEFAULT_PUSH_TYPES;
    const data = (await res.json()) as { enabled_types?: string[] };
    return (data.enabled_types ?? []).filter(
      (t): t is PushType => t in PUSH_TYPES
    );
  } catch {
    return DEFAULT_PUSH_TYPES;
  }
}

/** 写三级开关: 空数组=全关; 返回后端确认后的值 */
export async function setPushSettings(types: PushType[]): Promise<PushType[]> {
  const res = await fetch(`${API_BASE_URL}/push/settings`, {
    method: 'PUT',
    headers: { ...authHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled_types: types }),
  });
  if (!res.ok) throw new Error(`保存通知设置失败: ${res.status}`);
  const data = (await res.json()) as { enabled_types?: string[] };
  return (data.enabled_types ?? types) as PushType[];
}
