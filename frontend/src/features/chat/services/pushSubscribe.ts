// 2026-11-29 小欧 - WebPush 订阅封装: SW 注册 + 订阅/退订 + 三级开关设置 + 状态查询
//   2026-11-29 小欧 - 审计修复(B1): 订阅落库回传用户已存的三级设置(先读后写),
//   不再用 DEFAULT_PUSH_TYPES 覆盖——否则重开总开关即丢失用户分类偏好。
//   2026-12-21 小欧 - 审计整改: 关闭通知以本地退订成败为准(服务端删行失败不再谎报已关);
//   开启时校验 applicationServerKey, VAPID 轮换后退订旧端点并重订; 三级开关落本地缓存兜底,
//   后端无行/读取失败不再用默认全开覆盖; SW ready 加超时; 新增订阅轮换回传同步与启动对账。
//   — 小欧-2026-12-21
// 2026-12-21 22:05:02 小欧 - 三堂会审修复: reconcilePush 轮换/重订失败也清旧端点(finally)防后端留脏行;
//   抽 postSubscribe 收口 POST /push/subscribe 的 body 两处重复构造 — 小欧-2026-12-21
// 2026-12-22 小欧 - 设置模型统一为 { types, sound }: 提示音开关与三级开关同源读写; 本地缓存同步兼容。
// 2026-12-22 小欧 - 前台会话同步: 新增 postForegroundSession 向 SW 登记可见会话, 通知抑制改按会话判定(并行会话不漏通知)。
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

/** 订阅设置: 三级开关 + 提示音开关(后端订阅行为权威) */
export interface PushSettings {
  types: PushType[];
  sound: boolean;
}

// 三级开关本地缓存: 后端订阅行被删/读取失败时的兜底, 与 device_id 同属本浏览器
const TYPES_CACHE_KEY = 'omniagent_push_types';
const SOUND_CACHE_KEY = 'omniagent_push_sound';
// SW ready 永不 reject: 注册失败时必须自超时, 否则开关永久转圈
const SW_READY_TIMEOUT_MS = 8000;

function withTimeout<T>(p: Promise<T>, ms: number, label: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(
      () => reject(new Error(`${label}超时(${ms}ms)`)),
      ms
    );
    p.then(
      (v) => {
        clearTimeout(timer);
        resolve(v);
      },
      (e) => {
        clearTimeout(timer);
        reject(e);
      }
    );
  });
}

function readTypesCache(): PushType[] | null {
  try {
    const raw = localStorage.getItem(TYPES_CACHE_KEY);
    if (!raw) return null;
    const arr: unknown = JSON.parse(raw);
    return Array.isArray(arr)
      ? arr.filter(
          (t): t is PushType => typeof t === 'string' && t in PUSH_TYPES
        )
      : null;
  } catch {
    return null;
  }
}

function writeTypesCache(types: PushType[]): void {
  try {
    localStorage.setItem(TYPES_CACHE_KEY, JSON.stringify(types));
  } catch {
    // 隐私模式/配额满: 缓存失败不影响主流程
  }
}

function readSoundCache(): boolean | null {
  try {
    const raw = localStorage.getItem(SOUND_CACHE_KEY);
    return raw === null ? null : raw === '1';
  } catch {
    return null;
  }
}

function writeSoundCache(sound: boolean): void {
  try {
    localStorage.setItem(SOUND_CACHE_KEY, sound ? '1' : '0');
  } catch {
    // 同上
  }
}

function sameKey(a: ArrayBuffer | null | undefined, b: Uint8Array): boolean {
  if (!a) return false;
  const x = new Uint8Array(a);
  return x.length === b.length && x.every((v, i) => v === b[i]);
}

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

  const reg = await withTimeout(
    navigator.serviceWorker.ready,
    SW_READY_TIMEOUT_MS,
    'Service Worker 未就绪'
  );
  const appKey = await fetchAppServerKey();
  if (!appKey) throw new Error('取 VAPID 公钥失败');
  let sub = await reg.pushManager.getSubscription();
  // VAPID 轮换后旧订阅永久 403: 密钥不符则重订; 旧端点行等新订阅落库后再删(保住三级设置)
  const currentKey = sub?.options?.applicationServerKey;
  let staleEndpoint: string | null = null;
  if (sub && currentKey && !sameKey(currentKey, appKey)) {
    staleEndpoint = sub.endpoint;
    await sub.unsubscribe();
    sub = null;
  }
  if (!sub) {
    sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: appKey,
    });
  }
  await saveSubscription(sub);
  if (staleEndpoint) await dropEndpoint(staleEndpoint);
  return true;
}

async function fetchAppServerKey(): Promise<Uint8Array<ArrayBuffer> | null> {
  try {
    const res = await fetch(`${API_BASE_URL}/push/vapid-public-key`, {
      headers: authHeaders(),
    });
    if (!res.ok) return null;
    const { public_key } = (await res.json()) as { public_key?: string };
    return public_key ? urlBase64ToUint8Array(public_key) : null;
  } catch {
    return null;
  }
}

/** POST /push/subscribe 唯一出口: endpoint + keys + 已存三级开关, 收口两处重复 body 构造 — 小欧 2026-12-21 */
async function postSubscribe(
  endpoint: string,
  keys: { p256dh: string; auth: string }
): Promise<Response> {
  const saved = await getPushSettings();
  return fetch(`${API_BASE_URL}/push/subscribe`, {
    method: 'POST',
    headers: { ...authHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify({
      endpoint,
      keys,
      enabled_types: saved.types,
      sound_enabled: saved.sound,
    }),
  });
}

async function saveSubscription(sub: PushSubscription): Promise<void> {
  const json = sub.toJSON();
  if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) {
    throw new Error('订阅信息不完整');
  }
  const res = await postSubscribe(json.endpoint, {
    p256dh: json.keys.p256dh,
    auth: json.keys.auth,
  });
  if (!res.ok) throw new Error(`保存订阅失败: ${res.status}`);
}

/** 订阅是否仍在后端; null = 无法确认(网络失败), 调用方不得据此重写 */
async function isEndpointRegistered(endpoint: string): Promise<boolean | null> {
  try {
    const res = await fetch(
      `${API_BASE_URL}/push/settings?endpoint=${encodeURIComponent(endpoint)}`,
      { headers: authHeaders() }
    );
    if (!res.ok) return null;
    const data = (await res.json()) as { subscribed?: boolean };
    return data.subscribed === true;
  } catch {
    return null;
  }
}

/** 启动/回前台对账: 校正 VAPID 轮换并确保后端有此 endpoint。返回是否处于已订阅态。 */
export async function reconcilePush(): Promise<boolean> {
  if (!isPushSupported() || Notification.permission !== 'granted') return false;
  const reg = await navigator.serviceWorker.getRegistration();
  if (!reg) return false;
  let sub = await reg.pushManager.getSubscription();
  if (!sub) return false;
  const appKey = await fetchAppServerKey();
  const currentKey = sub.options?.applicationServerKey;
  let staleEndpoint: string | null = null;
  try {
    if (appKey && currentKey && !sameKey(currentKey, appKey)) {
      staleEndpoint = sub.endpoint;
      await sub.unsubscribe();
      sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: appKey,
      });
    }
    if ((await isEndpointRegistered(sub.endpoint)) === false) {
      await saveSubscription(sub);
    }
    return true;
  } finally {
    // 2026-12-21 22:05:02 小欧 - 轮换/重订失败也必须清旧端点, 防后端留脏订阅行待 410 才清
    if (staleEndpoint) await dropEndpoint(staleEndpoint);
  }
}

export async function disablePush(): Promise<void> {
  const reg = await navigator.serviceWorker.getRegistration();
  const sub = await reg?.pushManager.getSubscription();
  if (!sub) return;
  // 本地退订才是"还会不会收到推送"的真实开关: 失败必须上抛, 让 UI 保持开启态
  await sub.unsubscribe();
  await dropEndpoint(sub.endpoint);
}

/** 服务端删订阅行(尽力): 失败不阻断, 旧端点后续会回 410 由 sink 清理。 */
async function dropEndpoint(endpoint: string): Promise<void> {
  try {
    const res = await fetch(`${API_BASE_URL}/push/subscribe`, {
      method: 'DELETE',
      headers: { ...authHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ endpoint }),
    });
    if (!res.ok) console.warn('[push] 服务端删除订阅失败', res.status);
  } catch (e) {
    console.warn('[push] 服务端删除订阅失败(旧端点将由 410 清理)', e);
  }
}

/** 读设置: 后端订阅行为权威; 无订阅行或网络失败时用本地缓存, 不用默认值覆盖偏好 */
export async function getPushSettings(): Promise<PushSettings> {
  try {
    const res = await fetch(`${API_BASE_URL}/push/settings`, {
      headers: authHeaders(),
    });
    if (res.ok) {
      const data = (await res.json()) as {
        enabled_types?: string[];
        sound_enabled?: boolean;
        subscribed?: boolean;
      };
      // subscribed=false: 后端无订阅行(已关闭/被清理), 返回值只是默认值, 不可当用户偏好
      if (data.subscribed !== false) {
        const types = (data.enabled_types ?? []).filter(
          (t): t is PushType => typeof t === 'string' && t in PUSH_TYPES
        );
        const sound = data.sound_enabled !== false;
        writeTypesCache(types);
        writeSoundCache(sound);
        return { types, sound };
      }
    }
  } catch {
    // 网络失败: 落到缓存
  }
  return {
    types: readTypesCache() ?? DEFAULT_PUSH_TYPES,
    sound: readSoundCache() ?? true,
  };
}

/** 写设置: 空 types=全关; 返回后端确认后的值 */
export async function setPushSettings(
  next: PushSettings
): Promise<PushSettings> {
  const res = await fetch(`${API_BASE_URL}/push/settings`, {
    method: 'PUT',
    headers: { ...authHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify({
      enabled_types: next.types,
      sound_enabled: next.sound,
    }),
  });
  if (!res.ok) throw new Error(`保存通知设置失败: ${res.status}`);
  const data = (await res.json()) as {
    enabled_types?: string[];
    sound_enabled?: boolean;
  };
  const saved: PushSettings = {
    types: (data.enabled_types ?? next.types) as PushType[],
    sound: data.sound_enabled ?? next.sound,
  };
  writeTypesCache(saved.types);
  writeSoundCache(saved.sound);
  return saved;
}

/** 前台会话同步: 让 SW 只在可见窗口正显示通知所属会话时抑制弹窗。
 *  无 SW 控制器时静默(SW 侧回退解析窗口 URL) - 小欧-2026-12-22 */
export function postForegroundSession(
  sessionId: string | null,
  mounted = true
): void {
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) {
    return;
  }
  navigator.serviceWorker.controller?.postMessage({
    type: 'foreground-session',
    mounted,
    sessionId,
  });
}

/** 订阅轮换回传同步: SW pushsubscriptionchange 后把新订阅落库; 由 main.tsx 启动时挂一次。 */
export function initPushSubscriptionSync(): void {
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator))
    return;
  navigator.serviceWorker.addEventListener('message', (event: MessageEvent) => {
    const data = event.data as {
      type?: string;
      subscription?: {
        endpoint?: string;
        keys?: { p256dh?: string; auth?: string };
      };
    };
    if (data?.type !== 'push-subscription-changed') return;
    const endpoint = data.subscription?.endpoint;
    const keys = data.subscription?.keys;
    if (!endpoint || !keys?.p256dh || !keys.auth) return;
    void postSubscribe(endpoint, { p256dh: keys.p256dh, auth: keys.auth })
      .then((res) => {
        if (!res.ok) console.warn('[push] 同步轮换订阅失败', res.status);
      })
      .catch((e) => console.warn('[push] 同步轮换订阅失败', e));
  });
}
