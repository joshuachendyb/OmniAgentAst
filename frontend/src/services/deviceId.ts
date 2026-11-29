// 2026-11-29 小欧 - 设备标识: 首次访问生成 UUID 并持久化, 不随会话/标签页变化。
//   2026-11-29 小欧 - 审计修复(B3): 从 features/chat/services/ 迁至共享 services/ 层——
//   设备标识是基础设施(订阅归属/HITL 审计), 放业务域下致 client.ts 等共享层反向依赖域, 违反分层。
const DEVICE_ID_KEY = 'omniagent_device_id';
const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function uuid(): string {
  if (
    typeof crypto !== 'undefined' &&
    typeof crypto.randomUUID === 'function'
  ) {
    return crypto.randomUUID();
  }
  // 非安全上下文兜底(randomUUID 仅在 secure context 可用)
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export function getDeviceId(): string {
  const cached = localStorage.getItem(DEVICE_ID_KEY);
  if (cached && UUID_RE.test(cached)) return cached;
  const id = uuid();
  localStorage.setItem(DEVICE_ID_KEY, id);
  return id;
}
