// 编辑历史（按日合并，只留结论）:
// 2026-04-11 小强 - 创建统一错误处理中心
// 2026-08-27 小欧 - formatTime 复用 / formatError 重试死循环改 Math.pow；storage 归可重试、quota 单列
//   QUOTA_EXCEEDED；timeout 分支前置于 network；classifyError 兼容顶层 err.status 与字符串型错误；
//   404 仅当 url 含 sessions 才归 SESSION_NOT_FOUND；isSilentError 补 "Canceled"；错误展示保留
//   原始 message。handleSSEError 无 onReconnect 不误导、空文案不弹
// 2026-08-28 小欧/小沈 - 新增 extractErrorMessage 及其优先级（后端 detail/message 优先于 error.message）；
//   retryWithBackoff 改 async/await + 计数器防无限递归；静态 message 改走 antdApp.getMessage() 上下文实例
// 2026-09-08 小欧 - sanitizeDisplayMessage 过滤纯数字/占位垃圾值（防 "xx 60000" 裸数字 toast），
//   回退该 errorType 的固定中文文案；console 仍留完整报文
// 2026-09-09 小欧 - extractErrorMessage 入参改 Record<string, unknown>（消除 any 与裸断言）
// 2026-09-20 小强 - 新增设置/模型域三错误类型与固定文案
// 2026-09-21 小欧 - 去重键由 errorType 改为 errorType+最终文案（同类不同因不再互相吞）
// 2026-09-27 小欧 - ERROR_CONFIG_MAP 直接索引无 fallback 致白屏，收敛为唯一兜底口 getErrorConfig()；
//   AUTH_401 文案由「API Key无效」改「访问口令无效」（张冠李戴）；AUTH_403 改兜底措辞
// 2026-09-29 21:37:55 小欧 - getErrorConfig 加 export 供 [63] 5.3 传输层复用（唯一兜底口，不重建同义表）——
//   原 useSSE 本地那份 ERROR_CONFIG_MAP 副本随 hook 删除，改由传输层直引本处（DRY：唯一同义表）— 小欧-2026-09-29 21:37:55
// 2026-10-05 小欧 - 超时文案人话化(C方案, 老陈裁定): axios默认超时消息"timeout of 60000ms exceeded"
//   是完整英文句, 不被sanitize纯数字拦, 直接弹给用户看不懂 —— 在sanitizeDisplayMessage内将其
//   及同类超时文案改写成"后端响应超时，请重试"。不修根本根因(axios超时仍是超时), 只解决展示 — 小欧-2026-10-05
// 编辑历史: 2026-10-10 小欧 - 文档[16] §3.6.7: 新增 ErrorType.WORKSPACE_REJECTED + ERROR_CONFIG_MAP 条目(severity=warning)
//   + classifyError 显式提取分支(422 信封体里无 error_type，自映射走不到，须按 error.workspace_rejected 特征识别)
// 编辑历史: 2026-10-21 小杨 - 新增 ErrorType.FILE_READ（文件/引用正文读取失败）+ 错误配置表对应条目 — 小杨-2026-10-21
// 编辑历史: 2026-10-30 小欧 - RequestDiagnostics 诊断上下文与 handleApiError 的 message/diag 透传，补 URL/耗时/请求ID 日志
// 编辑历史: 2026-11-06 小欧 - 三堂会审(DRY): 新增 errorCodeOf 业务错误码唯一提取(信封 data.error.code),
//   供 localImport 复用(原手动三层解构且读错信封路径 data.code) — 小欧-2026-11-06
// 编辑历史: 2026-12-15 小欧 - 新增 ErrorType.FINAL_SUMMARY_FAILED(critical, 终步摘要生成失败固定文案) — 小欧-2026-12-15
// 编辑历史: 2026-12-19 小欧 - toast 时长收口: UI_CONFIG 删 maxCount 五项与 loading 死字段(同屏数归全局 maxCount=3), 增 maxDuration 四档(error15/warning10/info10/success8); 新增 deriveToastDuration 按字符宽单位派生行数再派生时长(字符串才派生, 非字符串用 base), showMessage 三口/showSuccess/SSE 重试直调统一走派生, showSuccess 与 SSE 重试补 key 与点击关闭 — 小欧-2026-12-19
/**
 * 统一错误处理中心：分类、提示风格、重试、错误去重。
 *
 * @author 小强
 * @version 1.0.0
 * @since 2026-04-11
 */

import { getMessage } from '@/lib/antd/bridge';

// 2026-08-27 小欧 修复review-bugs: 自引用命名空间, 使 vi.spyOn(errorHandler,'showMessage') 能拦截内部调用(统一错误提示的测试可观测)
import * as ErrorHandlerSelf from './handler';

// ============================================
// UI配置标准 - 统一提示样式
// ============================================

/**
 * UI显示配置(时长)。同屏数量由全局 maxCount=3 配置(main.tsx 的 AntdApp message 配置 +
 * bridge.ts 静态实例各配一次，同一份数)；toast 位置/宽度/外观在 index.css 消费 --toast-* 变量
 * (值唯一真源 stepStyles)。本表只管"显示多久"，时长按文案长度派生，
 * 上限 error 15s / warning 10s / info 10s / success 8s — 小欧 2026-12-19
 */
export const UI_CONFIG = {
  error: { duration: 5, maxDuration: 15 },
  warning: { duration: 3, maxDuration: 10 },
  success: { duration: 2, maxDuration: 8 },
  info: { duration: 3, maxDuration: 10 },
} as const;

/**
 * toast 时长按文案长度派生：字符宽单位(CJK 码点>255 计 1、ASCII 计 0.5) →
 * 行数=max(1,ceil(units/18)) → clamp(base+(lines-1)*1.5, base, maxDuration)。
 * 仅字符串内容派生，ReactNode 等非字符串跳过用 base。
 */
const deriveToastDuration = (
  content: unknown,
  base: number,
  maxDuration: number
): number => {
  if (typeof content !== 'string') return base;
  let units = 0;
  for (const ch of content) units += ch.charCodeAt(0) > 255 ? 1 : 0.5;
  const lines = Math.max(1, Math.ceil(units / 18));
  return Math.min(maxDuration, Math.max(base, base + (lines - 1) * 1.5));
};

// ============================================
// 错误类型枚举 - 53种错误类型
// ============================================

export enum ErrorType {
  // 网络错误
  CONNECTION_REFUSED = 'connection_refused',
  CONNECTION_RESET = 'connection_reset',
  NETWORK_ERROR = 'network_error',
  WEAK_NETWORK = 'weak_network',

  // 超时错误
  REQUEST_TIMEOUT = 'request_timeout',
  IDLE_TIMEOUT = 'idle_timeout',

  // 服务器错误
  SERVER_500 = 'server_500',
  SERVER_502 = 'server_502',
  SERVER_503 = 'server_503',

  // 认证错误
  AUTH_401 = 'auth_401',
  AUTH_403 = 'auth_403',

  // 业务错误
  SESSION_CONFLICT = 'session_conflict',
  // 2026-10-06 小欧 - 文档[11] 决策 19: 会话有活跃任务且插话开关关 → 后端 message_service.save_message 落库前 409。
  //   必与 SESSION_CONFLICT(版本冲突)分开: 后者"请刷新页面重试"对本场景是错误引导。
  SESSION_BUSY = 'session_busy',
  // 2026-10-30 小欧 A8: 引用全部不可用(后端编排早退 error_type=refs_blocked)。
  //   必须登记, 否则 getErrorConfig 取不到 → toast 落到 UNKNOWN「发生未知错误」。
  REFS_BLOCKED = 'refs_blocked',
  SESSION_NOT_FOUND = 'session_not_found',
  VERSION_CONFLICT = 'version_conflict',
  CONTENT_TOO_LONG = 'content_too_long',
  RATE_LIMIT_429 = 'rate_limit_429',

  // 存储错误
  QUOTA_EXCEEDED = 'quota_exceeded',
  STORAGE_ERROR = 'storage_error',

  // 操作错误
  SAVE_FAILED = 'save_failed',
  LOAD_FAILED = 'load_failed',
  SETTINGS_SCHEMA_FAILED = 'settings_schema_failed', // 2026-09-20 小强 - 设置 Schema 拉取失败
  SETTINGS_SAVE_FAILED = 'settings_save_failed', // 2026-09-20 小强 - 设置保存失败
  MODEL_MANAGEMENT_FAILED = 'model_management_failed', // 2026-09-20 小强 - 模型管理 CRUD 失败
  SEND_FAILED = 'send_failed',
  USER_MESSAGE_SAVE_FAILED = 'user_message_save_failed',

  // 安全相关
  DANGEROUS_OPERATION = 'dangerous_operation',
  DANGER_CONFIRM_FAIL = 'danger_confirm_fail',
  SECURITY_SERVICE_DOWN = 'security_service_down',
  DANGER_CANCELLED = 'danger_cancelled',

  // 防抖
  DUPLICATE_CLICK = 'duplicate_click',
  RETRY_WARNING = 'retry_warning',

  // 任务控制
  TASK_CONTROL_FAILED = 'task_control_failed',
  TASK_INTERRUPT = 'task_interrupt',
  IDLE_STATE = 'idle_state',
  // 终步摘要后台生成失败(下次对话使用原有摘要兜底; 全局轻提示) — 小欧-2026-12-15
  FINAL_SUMMARY_FAILED = 'final_summary_failed',

  // 会话相关
  CREATE_SESSION_FAILED = 'create_session_failed',

  // 成功类型
  SAVE_SUCCESS = 'save_success',
  TASK_SUCCESS = 'task_success',

  // 静默处理
  REQUEST_ABORT = 'request_abort',
  COMPONENT_UNMOUNTED = 'component_unmounted',

  // Settings 页面错误。CONFIG_ERROR 对应后端 resolver 的 ProviderKeyMissingError
  // （error_type="config_error"）；现仅走对话流渲染层，此处补同义项防将来改走 toast 时无配置。
  CONFIG_ERROR = 'config_error',
  PROVIDER_CONFIG_ERROR = 'provider_config_error',
  MODEL_CONFIG_ERROR = 'model_config_error',
  ADD_PROVIDER_FAILED = 'add_provider_failed',
  DELETE_PROVIDER_FAILED = 'delete_provider_failed',
  UPDATE_PROVIDER_FAILED = 'update_provider_failed',
  ADD_MODEL_FAILED = 'add_model_failed',
  DELETE_MODEL_FAILED = 'delete_model_failed',
  SWITCH_MODEL_FAILED = 'switch_model_failed',
  LOAD_CONFIG_FAILED = 'load_config_failed',
  SAVE_CONFIG_FAILED = 'save_config_failed',
  OPEN_CONFIG_DIR_FAILED = 'open_config_dir_failed',
  READ_CONFIG_FAILED = 'read_config_failed',
  VALIDATE_CONFIG_FAILED = 'validate_config_failed',

  // History页面错误
  SESSION_LIST_FAILED = 'session_list_failed',
  REFRESH_FAILED = 'refresh_failed',
  DELETE_SESSION_FAILED = 'delete_session_failed',
  BATCH_DELETE_FAILED = 'batch_delete_failed',
  NAVIGATE_FAILED = 'navigate_failed',

  // 其他
  BACKEND_ERROR = 'backend_error',
  UNKNOWN = 'unknown',

  // 通用提示类型（非错误）
  WARNING = 'warning',
  INFO = 'info',

  // 会话目录被拒
  // 2026-10-10 小欧 - 文档[16] §3.6.7 新增：PATCH /sessions/{id}/workspaces 命中禁区
  //   整单 422，detail 为 {workspace_rejected: [{path, reason}]}。
  //   ⚠ 该响应体里没有 error_type 字段，classifyError 必须走显式提取分支（见下）
  WORKSPACE_REJECTED = 'workspace_rejected',

  // 2026-10-21 小杨 - 新增（文件浏览页面）：
  //   FILE_READ —— 文件/引用正文读取失败（文件页刷新、足迹面板引用、推荐行现场重读共用）
  FILE_READ = 'file_read',
  //   COPY_FAILED —— 复制到剪贴板失败（非安全上下文 / 权限被拒；须可感知，不静默）
  COPY_FAILED = 'copy_failed',
}

// ============================================
// 错误配置接口
// ============================================

export interface ErrorConfig {
  retryable: boolean;
  maxRetries: number;
  retryDelay: number;
  retryBackoff?: number;
  message: string;
  description?: string;
  severity: 'critical' | 'warning' | 'info';
  silent?: boolean;
  dedupWindow?: number;
  continueOnError?: boolean;
  deleteMessage?: boolean;
  fallbackMode?: string;
}

// ============================================
// 错误配置映射表 - ERROR_CONFIG_MAP
// ============================================

export const ERROR_CONFIG_MAP: Record<ErrorType, ErrorConfig> = {
  // 网络错误
  [ErrorType.CONNECTION_REFUSED]: {
    retryable: true,
    maxRetries: 3,
    retryDelay: 1000,
    retryBackoff: 2,
    message: '服务器连接被拒绝，请检查后端服务是否运行',
    severity: 'warning',
  },
  [ErrorType.CONNECTION_RESET]: {
    retryable: true,
    maxRetries: 3,
    retryDelay: 1000,
    retryBackoff: 2,
    message: '连接被重置，请检查网络后重试',
    severity: 'warning',
  },
  [ErrorType.NETWORK_ERROR]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1500,
    message: '网络连接失败，请检查网络后重试',
    severity: 'warning',
  },
  [ErrorType.WEAK_NETWORK]: {
    retryable: true,
    maxRetries: 1,
    retryDelay: 2000,
    message: '网络不稳定，请稍后重试',
    severity: 'warning',
  },

  // 超时错误
  [ErrorType.REQUEST_TIMEOUT]: {
    retryable: true,
    maxRetries: 3,
    retryDelay: 1000,
    message: '请求超时，请稍后重试',
    severity: 'warning',
  },
  [ErrorType.IDLE_TIMEOUT]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 500,
    message: '空闲超时，连接可能已断开',
    severity: 'warning',
  },

  // 服务器错误
  [ErrorType.SERVER_500]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '服务器内部错误，请稍后刷新页面重试',
    severity: 'critical',
  },
  [ErrorType.SERVER_502]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 2000,
    message: '服务器网关错误，请稍后重试',
    severity: 'warning',
  },
  [ErrorType.SERVER_503]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 2000,
    message: '服务暂不可用，请稍后重试',
    severity: 'warning',
  },

  // 认证错误
  [ErrorType.AUTH_401]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    // 原文案「API Key无效」是张冠李戴 —— 访问令牌与 provider 的 API Key 无关，
    // 用户输错访问口令却被指去检查 LLM 服务商密钥配置，方向完全错误
    message: '访问口令无效，请重新输入',
    severity: 'critical',
  },
  [ErrorType.AUTH_403]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    // 改为兜底措辞。403 的精确引导来自后端 detail（如「只能在服务端本机进行」），
    // 调用方优先透传原话，本条仅在后端未给文案时兜底
    message: '此操作不被允许，请按提示处理',
    severity: 'critical',
  },

  // 业务错误
  [ErrorType.SESSION_CONFLICT]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '会话冲突，请刷新页面重试',
    severity: 'warning',
  },
  [ErrorType.SESSION_BUSY]: {
    retryable: false, // 2026-10-07 小欧 - 文档[11] 3.5.8(决策 19): 非瞬时故障(需等任务结束或先取消), 自动重试无意义
    maxRetries: 0,
    retryDelay: 0,
    // 2026-10-07 小欧: 本 message 仅兜底; 真源是后端 detail/error_message(handleError 经 extractErrorMessage 已优先使用)。改文案须三处同步。
    message: '任务执行中，插话开关未开启；请等待完成或先取消',
    severity: 'warning', // 非 critical: 这是"现在不方便"而非"故障"
  },
  [ErrorType.REFS_BLOCKED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    // 真源是后端 error_message(点名哪几条不可用, handleSSEError 已透传); 本 message 仅兜底
    message: '引用不可用，请移除后重发',
    severity: 'warning',
  },
  [ErrorType.SESSION_NOT_FOUND]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '会话不存在，请返回重试',
    severity: 'warning',
  },
  [ErrorType.VERSION_CONFLICT]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '版本冲突，请刷新页面重试',
    severity: 'warning',
  },
  [ErrorType.CONTENT_TOO_LONG]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '内容过长，请精简后重试',
    severity: 'warning',
  },
  [ErrorType.RATE_LIMIT_429]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '请求太频繁，请稍后再试',
    severity: 'warning',
  },

  // 存储错误
  [ErrorType.QUOTA_EXCEEDED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '存储满了，请清理空间后重试',
    severity: 'warning',
  },
  [ErrorType.STORAGE_ERROR]: {
    retryable: true,
    maxRetries: 1,
    retryDelay: 500,
    message: '存储操作失败，请重试',
    severity: 'warning',
  },

  // 操作错误
  [ErrorType.SAVE_FAILED]: {
    retryable: true,
    maxRetries: 3,
    retryDelay: 1000,
    message: '保存失败，请重试',
    severity: 'warning',
  },
  [ErrorType.SETTINGS_SCHEMA_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '设置结构加载失败，请重试',
    severity: 'warning',
  },
  [ErrorType.SETTINGS_SAVE_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '设置保存失败，请重试',
    severity: 'warning',
  },
  [ErrorType.MODEL_MANAGEMENT_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '模型管理操作失败，请重试',
    severity: 'warning',
  },
  [ErrorType.LOAD_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '加载失败，请重试',
    severity: 'warning',
  },
  [ErrorType.SEND_FAILED]: {
    retryable: true,
    maxRetries: 3,
    retryDelay: 1000,
    message: '发送失败，请重试',
    severity: 'warning',
  },
  [ErrorType.USER_MESSAGE_SAVE_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 500,
    message: '用户消息保存失败',
    severity: 'warning',
    continueOnError: true,
  },

  // 安全相关
  [ErrorType.DANGEROUS_OPERATION]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '危险操作已被拦截',
    severity: 'critical',
    deleteMessage: true,
  },
  [ErrorType.DANGER_CONFIRM_FAIL]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '危险操作确认失败',
    severity: 'warning',
  },
  [ErrorType.SECURITY_SERVICE_DOWN]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '安全服务异常，已降级为普通模式',
    severity: 'warning',
    fallbackMode: 'normal',
  },
  [ErrorType.DANGER_CANCELLED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '已取消危险命令的执行',
    severity: 'info',
    silent: true,
  },

  // 防抖
  [ErrorType.DUPLICATE_CLICK]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '请求处理中，请稍后再试',
    severity: 'info',
    silent: true,
  },
  [ErrorType.RETRY_WARNING]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '',
    severity: 'warning',
  },

  // 任务控制
  [ErrorType.TASK_CONTROL_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '暂停/继续请求失败，请重试',
    severity: 'warning',
  },
  [ErrorType.TASK_INTERRUPT]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '正在中断任务...',
    severity: 'info',
    silent: true,
  },
  [ErrorType.IDLE_STATE]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '当前没有进行中的任务',
    severity: 'warning',
    silent: true,
  },

  // 会话相关
  [ErrorType.CREATE_SESSION_FAILED]: {
    retryable: true,
    maxRetries: 3,
    retryDelay: 1000,
    message: '创建会话失败，请重试',
    severity: 'warning',
  },

  // 成功类型
  [ErrorType.SAVE_SUCCESS]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '操作成功',
    severity: 'info',
  },
  [ErrorType.TASK_SUCCESS]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '任务操作成功',
    severity: 'info',
  },

  // 静默处理
  [ErrorType.REQUEST_ABORT]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '',
    severity: 'info',
    silent: true,
  },
  [ErrorType.COMPONENT_UNMOUNTED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '',
    severity: 'info',
    silent: true,
  },

  // Settings页面错误
  // 与 ErrorDetail.ERROR_TYPE_LABELS 的 config_error 同义（同一后端 error_type 的两个消费面）
  [ErrorType.CONFIG_ERROR]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '配置错误，请检查配置（例：目标 Provider 未配置 API Key）',
    severity: 'critical',
  },
  [ErrorType.PROVIDER_CONFIG_ERROR]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: 'Provider配置错误，请检查配置',
    severity: 'critical',
  },
  [ErrorType.MODEL_CONFIG_ERROR]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: 'Model配置错误，请检查配置',
    severity: 'critical',
  },
  [ErrorType.ADD_PROVIDER_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '添加Provider失败，请重试',
    severity: 'warning',
  },
  [ErrorType.DELETE_PROVIDER_FAILED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '删除Provider失败',
    severity: 'warning',
  },
  [ErrorType.UPDATE_PROVIDER_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '更新Provider失败，请重试',
    severity: 'warning',
  },
  [ErrorType.ADD_MODEL_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '添加Model失败，请重试',
    severity: 'warning',
  },
  [ErrorType.DELETE_MODEL_FAILED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '删除Model失败',
    severity: 'warning',
  },
  [ErrorType.SWITCH_MODEL_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '切换模型失败，请重试',
    severity: 'warning',
  },
  [ErrorType.LOAD_CONFIG_FAILED]: {
    retryable: true,
    maxRetries: 3,
    retryDelay: 1000,
    message: '加载配置失败，请重试',
    severity: 'warning',
  },
  [ErrorType.SAVE_CONFIG_FAILED]: {
    retryable: true,
    maxRetries: 3,
    retryDelay: 1000,
    message: '保存配置失败，请重试',
    severity: 'warning',
  },
  [ErrorType.OPEN_CONFIG_DIR_FAILED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '打开配置目录失败',
    severity: 'warning',
  },
  [ErrorType.READ_CONFIG_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '读取配置文件失败，请重试',
    severity: 'warning',
  },
  [ErrorType.VALIDATE_CONFIG_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '检测配置失败，请重试',
    severity: 'warning',
  },

  // History页面错误
  [ErrorType.SESSION_LIST_FAILED]: {
    retryable: true,
    maxRetries: 3,
    retryDelay: 1000,
    message: '加载会话列表失败，请重试',
    severity: 'warning',
  },
  [ErrorType.REFRESH_FAILED]: {
    retryable: true,
    maxRetries: 2,
    retryDelay: 1000,
    message: '刷新失败，请重试',
    severity: 'warning',
  },
  [ErrorType.DELETE_SESSION_FAILED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '删除会话失败',
    severity: 'warning',
  },
  [ErrorType.BATCH_DELETE_FAILED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '批量删除会话失败',
    severity: 'warning',
  },
  [ErrorType.NAVIGATE_FAILED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '跳转失败',
    severity: 'warning',
  },

  // 其他
  [ErrorType.BACKEND_ERROR]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '后端错误，请稍后重试',
    severity: 'critical',
  },
  [ErrorType.UNKNOWN]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '发生未知错误',
    severity: 'warning',
  },

  // 会话目录被拒
  // 2026-10-10 小欧 - 文档[16] §3.6.7 新增
  //   severity=warning：用户可自行纠正的校验问题，不是 critical
  [ErrorType.WORKSPACE_REJECTED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '目录被拒绝',
    description:
      '被拒路径与原因见 error.workspace_rejected（Panel 内逐条展示）',
    severity: 'warning',
  },

  // 通用提示类型（非错误）
  [ErrorType.WARNING]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '',
    severity: 'warning',
  },
  [ErrorType.INFO]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '',
    severity: 'info',
  },
  // 2026-10-21 小杨 - 新增错误类型**必须同时**登记枚举与本配置表
  //   （只加枚举不加配置 → getErrorConfig 取不到 → showMessage 静默不弹，比不写更坏）
  [ErrorType.FILE_READ]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '文件读取失败',
    severity: 'warning',
  },
  [ErrorType.COPY_FAILED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '复制失败',
    severity: 'warning',
  },
  [ErrorType.FINAL_SUMMARY_FAILED]: {
    retryable: false,
    maxRetries: 0,
    retryDelay: 0,
    message: '终步摘要生成失败，下次对话将使用原有摘要',
    severity: 'critical',
  },
};

/**
 * 取错误配置（唯一兜底口）。未登记/空/null 一律降级为 UNKNOWN：
 * classifyError 会把后端 error_type 原样返回，直接索引会因缺键而 config.silent 抛 TypeError 白屏。
 * case: errorhandler-unknown-type.test.ts
 * 2026-09-29 小欧: 改为 export — [63] 5.3 传输层需按 classifyError 结果查可重试性（原 useSSE 本地
 *   ERROR_CONFIG_MAP 副本随 hook 删除），复用本唯一兜底口避免重建同义表（DRY，且直索引有白屏前科）
 *   — 小欧-2026-09-29 21:37:55
 */
export function getErrorConfig(
  errorType: ErrorType | string | undefined | null
) {
  return (
    ERROR_CONFIG_MAP[errorType as ErrorType] ??
    ERROR_CONFIG_MAP[ErrorType.UNKNOWN]
  );
}

// ============================================
// 错误去重机制 - 30秒内不重复提示
// ============================================

const ERROR_DEDUP_WINDOW = 30000;
const recentErrors = new Map<string, number>();

/**
 * 判断错误是否应该显示（30秒去重，键="类型:文案"，同类型不同原因不互相吞）
 * @param key 去重键（errorType 或 "errorType:文案"）
 * @returns 是否应该显示
 */
export function shouldShowError(key: string): boolean {
  const now = Date.now();
  const lastShowTime = recentErrors.get(key);

  if (lastShowTime && now - lastShowTime < ERROR_DEDUP_WINDOW) {
    return false;
  }

  recentErrors.set(key, now);
  return true;
}

/**
 * 清理过期的错误记录
 */
export function clearExpiredErrors(): void {
  const now = Date.now();
  for (const [key, timestamp] of recentErrors.entries()) {
    if (now - timestamp >= ERROR_DEDUP_WINDOW) {
      recentErrors.delete(key);
    }
  }
}

// 定期清理过期记录（单例守卫：避免模块热重载重复创建计时器导致泄漏）
if (
  !(globalThis as unknown as { __clearExpiredTimerSet?: boolean })
    .__clearExpiredTimerSet
) {
  (
    globalThis as unknown as { __clearExpiredTimerSet?: boolean }
  ).__clearExpiredTimerSet = true;
  setInterval(clearExpiredErrors, ERROR_DEDUP_WINDOW); // 2026-08-27 小欧 修复#37: 防止计时器泄漏
}

// ============================================
// 静默处理判断 - AbortError等不需要提示
// ============================================

/**
 * 判断是否需要静默处理
 * @param error 错误对象
 * @returns 是否静默处理
 */
export function isSilentError(error: unknown): boolean {
  if (!error) return false;

  const err = error as { name?: string; message?: string };

  if (err.name === 'AbortError') {
    return true;
  }

  // 2026-08-27 小欧 修复: 补美式"Canceled", 统一大小写不敏感匹配
  const silentMsg = err.message?.toLowerCase() ?? '';
  if (silentMsg.includes('canceled') || silentMsg.includes('cancelled')) {
    return true;
  }

  if (
    err.message?.includes('组件已卸载') ||
    err.message?.includes('component unmounted')
  ) {
    return true;
  }

  return false;
}

// ============================================
// 统一显示函数
// ============================================

// 提示文案防裸值：纯数字（如后端毫秒值 60000）与占位垃圾值（undefined/null/[object Object]）
// 直上弹窗用户无法理解，返回 undefined 让 showMessage 回退该 errorType 的固定文案。
// 完整报文仍走 console，调试信息不丢。
//
// 已知边界：过滤不区分来源，后端 detail 本身为纯数字时（如 "0"）精确信息同样被丢弃。
// 代码层无信号可区分噪声与有效值，根治方式为后端 detail 不返回裸数字。
const sanitizeDisplayMessage = (raw: unknown): string | undefined => {
  if (typeof raw !== 'string') return undefined;
  const t = raw.trim();
  if (!t) return undefined;
  // 2026-10-05 小欧 C方案: axios实例timeout(默认60s)超时消息渲染为人话; 完整报文仍由 console.info([Toast])留存
  if (/timeout\s*of\s*[\d.]+\s*ms\s*exceeded/i.test(t))
    return '后端响应超时，请重试';
  if (/^\s*timeout\s+exceeded\s*$/i.test(t)) return '后端响应超时，请重试';
  if (/^-?\d+(\.\d+)?$/.test(t)) return undefined; // 纯数字(含负数/小数), 如 "60000"
  if (/^[0-9,.\s]+$/.test(t)) return undefined; // 纯数字字符集(防千分位 "60,000"), 排除科学记数/字母
  if (/^(undefined|null|nan|\[object object\])$/i.test(t)) return undefined;
  return raw;
};

// 2026-10-30 小欧 - 诊断上下文接口(供 client.ts describeRequest 返回)
/**
 * 一次失败请求的可诊断上下文 — 小欧 2026-10-30
 * 为什么需要: 原 [Toast] 日志只有「类型: 文案」, 出事无法回答
 *   "哪个接口、等了多久、请求有没有到后端"; 补上 URL/耗时/请求ID 才能与后端 [slow] 日志对账。
 */
export interface RequestDiagnostics {
  url?: string;
  elapsedMs?: number;
  requestId?: string;
}

/**
 * 统一显示错误/警告/成功提示
 * @param errorType 错误类型
 * @param customMessage 可选的自定义消息
 * @param diag 可选诊断上下文(URL/耗时/请求ID), 只进 console
 */
export function showMessage(
  errorType: ErrorType,
  customMessage?: string,
  diag?: RequestDiagnostics
): void {
  const config = getErrorConfig(errorType);

  if (config.silent) {
    return;
  }

  // 2026-09-08 小欧 B加固: 透传文案过 sanitizeDisplayMessage 防裸数字/垃圾值上弹窗(如 "60000"), 非法即回退固定中文 — 小欧-2026-09-08
  const displayMessage =
    sanitizeDisplayMessage(customMessage) || config.message;

  // 修复: 去重检查移到文案定稿后, 键=类型+文案(原仅类型, 会吞掉同类型不同原因)
  if (!shouldShowError(`${errorType}:${displayMessage ?? ''}`)) {
    return;
  }

  // 2026-09-08 小欧 实证打点: 每次 toast 上弹前打印 errorType 与最终文案, 「xx 60000」再次出现时据此反查来源 — 小欧-2026-09-08
  // 2026-10-30 小欧 - 补 URL/耗时/请求ID, 与后端 [slow] 日志对账
  const _diagTxt = diag
    ? ` | ${diag.url ?? '-'} ${diag.elapsedMs ?? '-'}ms req=${diag.requestId ?? '-'}`
    : '';
  console.info(`[Toast] ${errorType}: ${displayMessage ?? ''}${_diagTxt}`);

  // 2026-08-27 小欧 修复: 空文案(如RETRY_WARNING)不弹空toast
  if (!displayMessage) {
    return;
  }

  switch (config.severity) {
    case 'critical':
      getMessage().error({
        content: displayMessage,
        duration: deriveToastDuration(
          displayMessage,
          UI_CONFIG.error.duration,
          UI_CONFIG.error.maxDuration
        ),
        key: `eh-${errorType}`,
        onClick: () => getMessage().destroy(`eh-${errorType}`),
      });
      break;
    case 'warning':
      getMessage().warning({
        content: displayMessage,
        duration: deriveToastDuration(
          displayMessage,
          UI_CONFIG.warning.duration,
          UI_CONFIG.warning.maxDuration
        ),
        key: `eh-${errorType}`,
        onClick: () => getMessage().destroy(`eh-${errorType}`),
      });
      break;
    case 'info':
      if (displayMessage) {
        getMessage().info({
          content: displayMessage,
          duration: deriveToastDuration(
            displayMessage,
            UI_CONFIG.info.duration,
            UI_CONFIG.info.maxDuration
          ),
          key: `eh-${errorType}`,
          onClick: () => getMessage().destroy(`eh-${errorType}`),
        });
      }
      break;
  }
}

/**
 * 显示成功提示
 * @param msg 成功消息
 */
export function showSuccess(msg: string = '操作成功'): void {
  getMessage().success({
    content: msg,
    duration: deriveToastDuration(
      msg,
      UI_CONFIG.success.duration,
      UI_CONFIG.success.maxDuration
    ),
    key: 'eh-success',
    onClick: () => getMessage().destroy('eh-success'),
  });
}

// 2026-08-28 小欧 修复: 统一从各类错误形态提取可读文案(含 axios response.data.detail)
// 2026-08-28 小沈 修复优先级: response.data.detail/message优先于e.message(后端精确文案优先), 数组detail用JSON.stringify
// 2026-09-27 小欧 根因修复：改为 export。调用方（如 SettingRow）此前直接取 e.message，
//   拿到的是 axios 造的英文 "Request failed with status code 403"，后端 detail 被丢弃。
export function extractErrorMessage(error: unknown): string | undefined {
  if (typeof error === 'string') return error;
  if (error == null) return undefined;
  const e = error as Record<string, unknown>;
  const resp = e.response;
  if (resp && typeof resp === 'object') {
    const raw = (resp as Record<string, unknown>).data;
    if (typeof raw === 'string' && raw) return raw; // 纯文本 body（如 403 Forbidden 文本）
    const data = raw as Record<string, unknown> | undefined;
    if (data && typeof data === 'object') {
      if (data.detail !== undefined && data.detail !== null) {
        if (Array.isArray(data.detail)) return JSON.stringify(data.detail);
        if (typeof data.detail === 'string' && data.detail) return data.detail;
      }
      if (typeof data.message === 'string' && data.message) return data.message;
      // 2026-10-21 小欧 - 本项目后端的错误信封是 {success:false, error:{code,message}, status_code, timestamp}
      //   （全局 http_exception_handler 把 detail 放进 **error** 键）→ 上面两条都不命中，
      //   只能落到 axios 造的英文 "Request failed with status code 413"（用户看不懂）。
      //   故补这条：优先取业务信封里的中文 message。
      const errObj = data.error as Record<string, unknown> | undefined;
      if (typeof data.error === 'string' && data.error) return data.error;
      if (
        errObj &&
        typeof errObj === 'object' &&
        typeof errObj.message === 'string' &&
        errObj.message
      ) {
        return errObj.message;
      }
    }
  }
  if (typeof e.message === 'string' && e.message) return e.message;
  if (typeof e.detail === 'string' && e.detail) return e.detail;
  if (typeof e.error === 'string' && e.error) return e.error;
  return undefined;
}

/**
 * 提取业务错误码(唯一实现): 本项目错误信封是 {success:false, error:{code,message}},
 *   code 在 data.error.code; 兼容旧形态 data.code。 — 小欧-2026-11-06
 */
export function errorCodeOf(error: unknown): string | undefined {
  if (error == null) return undefined;
  const e = error as Record<string, unknown>;
  const resp = e.response;
  if (resp && typeof resp === 'object') {
    const data = (resp as Record<string, unknown>).data as
      | Record<string, unknown>
      | undefined;
    if (data && typeof data === 'object') {
      const errObj = data.error as Record<string, unknown> | undefined;
      if (
        errObj &&
        typeof errObj === 'object' &&
        typeof errObj.code === 'string'
      )
        return errObj.code;
      if (typeof data.code === 'string') return data.code;
    }
  }
  return undefined;
}

// ============================================
// 错误处理主函数
// ============================================

/**
 * 根据错误对象分类错误类型
 * @param error 错误对象
 * @returns 错误类型
 */
export function classifyError(error: unknown): ErrorType {
  if (!error) {
    return ErrorType.UNKNOWN;
  }

  // 2026-08-27 小欧 修复: 支持字符串型错误(无.message属性)
  const err = (typeof error === 'string' ? { message: error } : error) as {
    name?: string;
    message?: string;
    response?: { status?: number; config?: { url?: string } };
    status?: number;
    error_type?: string;
    code?: string;
  };

  if (err.name === 'AbortError') {
    return ErrorType.REQUEST_ABORT;
  }

  if (
    err.message?.includes('组件已卸载') ||
    err.message?.includes('component unmounted')
  ) {
    return ErrorType.COMPONENT_UNMOUNTED;
  }

  // 2026-08-27 小欧 修复: 兼容顶层err.status(非仅response.status, fetch类错误常放顶层)
  const status = err.response?.status ?? err.status;
  if (status) {
    switch (status) {
      case 401:
        return ErrorType.AUTH_401;
      case 403:
        return ErrorType.AUTH_403;
      case 404:
        // 2026-08-27 小欧 修复: 404仅当url含sessions才归SESSION_NOT_FOUND, 其余归通用后端错误避免过度归类
        if (err.response?.config?.url?.includes('sessions')) {
          return ErrorType.SESSION_NOT_FOUND;
        }
        return ErrorType.BACKEND_ERROR;
      case 409:
        // 2026-10-06 小欧 - 文档[11] 决策 19: 按 URL 细分, 防版本冲突与插话拒发共用一个错误类型。
        //   做法同构既有 404 先例(404 仅当 url 含 sessions 才归 SESSION_NOT_FOUND)。
        if (err.response?.config?.url?.includes('/messages')) {
          return ErrorType.SESSION_BUSY;
        }
        return ErrorType.SESSION_CONFLICT;
      case 429:
        return ErrorType.RATE_LIMIT_429;
      case 500:
        return ErrorType.SERVER_500;
      case 502:
        return ErrorType.SERVER_502;
      case 503:
        return ErrorType.SERVER_503;
    }
  }

  if (err.message) {
    const msg = err.message.toLowerCase();
    if (
      msg.includes('connection refused') ||
      msg.includes('err_connection_refused')
    ) {
      return ErrorType.CONNECTION_REFUSED;
    }
    if (
      msg.includes('connection reset') ||
      msg.includes('err_connection_reset')
    ) {
      return ErrorType.CONNECTION_RESET;
    }
    // 2026-08-27 小欧 修复: timeout优先于network, "网络连接超时"正确归REQUEST_TIMEOUT
    if (msg.includes('timeout') || msg.includes('超时')) {
      return ErrorType.REQUEST_TIMEOUT;
    }
    if (msg.includes('idle') || msg.includes('空闲')) {
      return ErrorType.IDLE_TIMEOUT;
    }
    if (
      msg.includes('network') ||
      msg.includes('fetch') ||
      msg.includes('网络')
    ) {
      return ErrorType.NETWORK_ERROR;
    }
    // 2026-08-27 小欧 修复: storage/存储归STORAGE_ERROR(可重试), quota单独归QUOTA_EXCEEDED
    if (msg.includes('storage') || msg.includes('存储')) {
      return ErrorType.STORAGE_ERROR;
    }
    if (msg.includes('quota')) {
      return ErrorType.QUOTA_EXCEEDED;
    }
  }

  if (err.error_type) {
    // 2026-08-27 小欧 修复#9: 前端自定义错误类型(err.error_type 即 ErrorType 枚举值)直接映射返回, 避免全归 UNKNOWN 导致去重/重试语义错乱
    const asEnum = err.error_type as ErrorType;
    if (Object.values(ErrorType).includes(asEnum)) return asEnum;
    switch (err.error_type) {
      case 'empty_response':
        return ErrorType.BACKEND_ERROR;
      case 'timeout':
        return ErrorType.REQUEST_TIMEOUT;
      case 'network':
        return ErrorType.NETWORK_ERROR;
      case 'server':
        return ErrorType.SERVER_500;
    }
  }

  // 2026-10-10 小欧 - 文档[16] §3.6.7 新增：422 workspace_rejected 显式提取
  //   ⚠ 该响应体是 {success:false, error:{workspace_rejected:[...]}}，**没有 error_type 字段**，
  //     故上面的自映射永远走不到，必须按特征字段识别。
  //   主流程在 SessionWorkspacePanel 内直接读并自动清除被拒条目，本分支是全局兜底。
  if (
    (err as { response?: { data?: { error?: Record<string, unknown> } } })
      ?.response?.data?.error?.workspace_rejected
  ) {
    return ErrorType.WORKSPACE_REJECTED;
  }

  if (err.code === 'ECONNABORTED') {
    return ErrorType.REQUEST_TIMEOUT;
  }

  return ErrorType.UNKNOWN;
}

// ============================================
// 错误处理结果
// ============================================

export interface ActionResult {
  handled: boolean;
  shouldContinue?: boolean;
  deleteMessage?: boolean;
  fallbackMode?: string;
  errorType?: ErrorType;
}

// ============================================
// 统一错误处理入口
// ============================================

export interface ErrorContext {
  source?: 'api' | 'sse' | 'manual';
  onRetry?: () => void;
  continueOnError?: boolean;
  // 2026-08-27 小欧 修复: 调用方自定义文案优先于原始error.message透传
  message?: string;
}

// 2026-08-27 小欧 三堂会审A34: 抽取重试递归共用函数(DRY), 消除handleError/handleApiError重复
// 2026-08-28 小沈 修复: 改async/await, await onRetry()成功则停止, 失败才递归, 加计数器防无限
const retryWithBackoff = async (
  onRetry: () => void | Promise<void>,
  maxRetries: number,
  retryDelay: number,
  retryBackoff: number
): Promise<void> => {
  let retryCount = 0;
  const retry = async (): Promise<void> => {
    if (retryCount >= maxRetries) return;
    retryCount++;
    const delay = retryDelay * Math.pow(retryBackoff || 1, retryCount - 1);
    await new Promise((resolve) => setTimeout(resolve, delay));
    try {
      await onRetry();
    } catch {
      await retry();
    }
  };
  await retry();
};

/**
 * 统一错误处理入口
 * @param error 原始错误对象
 * @param context 错误上下文
 * @returns 处理结果
 */
export function handleError(
  error: unknown,
  context: ErrorContext = {}
): ActionResult {
  if (isSilentError(error)) {
    return { handled: true };
  }

  const errorType = classifyError(error);
  const config = getErrorConfig(errorType);

  // 2026-08-27 小欧 修复: 展示原始error.message, 不丢调试信息(空则回退config.message)
  // 2026-08-28 小欧 修复: 改用 extractErrorMessage, 兼容 axios response.data.detail 等后端具体文案
  const rawMsg = extractErrorMessage(error);
  // 2026-08-27 小欧 修复: context.message 优先透传, 其次原始error.message, 确保调用方自定义文案不丢失
  const customMsg =
    (typeof context.message === 'string' && context.message) ||
    (typeof rawMsg === 'string' ? rawMsg : undefined);
  ErrorHandlerSelf.showMessage(errorType, customMsg);

  const result: ActionResult = {
    handled: true,
    errorType,
  };

  if (config.deleteMessage) {
    result.deleteMessage = true;
  }

  if (config.fallbackMode) {
    result.fallbackMode = config.fallbackMode;
  }

  if (config.continueOnError || context.continueOnError) {
    result.shouldContinue = true;
  }

  if (config.retryable && context.onRetry) {
    // 2026-08-27 小欧 三堂会审A34: 调用共用retryWithBackoff(DRY)
    retryWithBackoff(
      context.onRetry,
      config.maxRetries,
      config.retryDelay,
      config.retryBackoff || 1
    );
  }

  return result;
}

// ============================================
// API错误处理
// ============================================

/**
 * API错误处理函数
 * @param error axios错误对象
 * @param options 选项
 */
export function handleApiError(
  error: unknown,
  options?: {
    onRetry?: () => void;
    showError?: boolean;
    /** 覆盖上屏文案(超时探活后按探测结果选一句, 探活文案表) — 小欧 2026-10-30 */
    message?: string;
    /** 可诊断上下文, 只进 console — 小欧 2026-10-30 */
    diag?: RequestDiagnostics;
  }
): ActionResult {
  if (isSilentError(error)) {
    return { handled: true };
  }

  const errorType = classifyError(error);
  const config = getErrorConfig(errorType);

  // 2026-08-27 小欧 修复: 展示原始error.message, 不丢调试信息
  // 2026-08-28 小欧 修复: 改用 extractErrorMessage, 兼容 axios response.data.detail
  const rawMsg = extractErrorMessage(error);
  if (options?.showError !== false) {
    ErrorHandlerSelf.showMessage(
      errorType,
      // 显式覆盖 > 后端原文 > 不传(回退该类型的固定文案)
      typeof options?.message === 'string'
        ? options.message
        : typeof rawMsg === 'string'
          ? rawMsg
          : undefined,
      options?.diag
    );
  }

  const result: ActionResult = {
    handled: true,
    errorType,
  };

  if (config.deleteMessage) {
    result.deleteMessage = true;
  }

  if (config.fallbackMode) {
    result.fallbackMode = config.fallbackMode;
  }

  if (config.continueOnError) {
    result.shouldContinue = true;
  }

  if (config.retryable && options?.onRetry) {
    // 2026-08-27 小欧 三堂会审A34: 调用共用retryWithBackoff(DRY)
    retryWithBackoff(
      options.onRetry,
      config.maxRetries,
      config.retryDelay,
      config.retryBackoff || 1
    );
  }

  return result;
}

// ============================================
// SSE错误处理
// ============================================

export interface SSEErrorContext {
  reconnectAttempts: number;
  maxRetries?: number;
  onReconnect?: () => void;
}

/**
 * SSE错误处理函数
 * @param error SSE错误对象
 * @param context SSE错误上下文
 */
export function handleSSEError(
  error: unknown,
  context: SSEErrorContext
): ActionResult {
  if (isSilentError(error)) {
    return { handled: true };
  }

  const errorType = classifyError(error);
  const config = getErrorConfig(errorType);

  const maxRetries = context.maxRetries ?? config.maxRetries;
  const canRetry = config.retryable && context.reconnectAttempts < maxRetries;

  if (canRetry) {
    // 2026-08-27 小欧 修复: 无onReconnect时不展示"正在重试"误导文案(实际不会重连)
    if (context.onReconnect) {
      const retryMessage = `正在重试 (${context.reconnectAttempts + 1}/${maxRetries})...`;
      getMessage().warning({
        content: retryMessage,
        duration: deriveToastDuration(
          retryMessage,
          UI_CONFIG.warning.duration,
          UI_CONFIG.warning.maxDuration
        ),
        key: 'eh-sse-retry',
        onClick: () => getMessage().destroy('eh-sse-retry'),
      });

      const delay =
        config.retryDelay *
        Math.pow(config.retryBackoff || 2, context.reconnectAttempts);
      setTimeout(() => {
        context.onReconnect?.();
      }, delay);
    }

    return { handled: true, errorType };
  }

  // 2026-10-30 小欧 A8: 后端 error_message 才是明细真源(如 refs_blocked 点名哪几条不可用)。
  //   原实现只 showMessage(type) → toast 只能取配置兜底文案, 后端明细只在 assistant 气泡里出现。
  //   透传后 toast 与气泡同一句话; 未带该字段的错误不受影响(showMessage 回落配置文案)。
  const _detail = (error as { error_message?: string } | null)?.error_message;
  ErrorHandlerSelf.showMessage(errorType, _detail);

  return {
    handled: true,
    errorType,
  };
}

// ============================================
// 特殊场景处理函数
// ============================================

/**
 * 处理危险操作
 */
export function handleDangerousOperation(): ActionResult {
  ErrorHandlerSelf.showMessage(ErrorType.DANGEROUS_OPERATION);
  return {
    handled: true,
    deleteMessage: true,
    errorType: ErrorType.DANGEROUS_OPERATION,
  };
}

/**
 * 处理安全服务降级
 */
export function handleSecurityServiceDown(): ActionResult {
  ErrorHandlerSelf.showMessage(ErrorType.SECURITY_SERVICE_DOWN);
  return {
    handled: true,
    fallbackMode: 'normal',
    errorType: ErrorType.SECURITY_SERVICE_DOWN,
  };
}

/**
 * 处理用户消息保存失败但继续发送
 */
export function handleUserMessageSaveFailed(): ActionResult {
  ErrorHandlerSelf.showMessage(ErrorType.USER_MESSAGE_SAVE_FAILED);
  return {
    handled: true,
    shouldContinue: true,
    errorType: ErrorType.USER_MESSAGE_SAVE_FAILED,
  };
}

/**
 * 处理重复点击
 */
export function handleDuplicateClick(): ActionResult {
  ErrorHandlerSelf.showMessage(ErrorType.DUPLICATE_CLICK);
  return {
    handled: true,
    shouldContinue: false,
    errorType: ErrorType.DUPLICATE_CLICK,
  };
}

/**
 * 处理存储满
 */
export function handleQuotaExceeded(): ActionResult {
  ErrorHandlerSelf.showMessage(ErrorType.QUOTA_EXCEEDED);
  return {
    handled: true,
    errorType: ErrorType.QUOTA_EXCEEDED,
  };
}

// ============================================
// 导出所有函数
// ============================================
// 2026-08-27 小欧 修复review-bugs: 移除未使用的默认导出(无调用方), 避免自引用命名空间实例化成独立模块导致 vi.spyOn 无法拦截内部 showMessage 调用
