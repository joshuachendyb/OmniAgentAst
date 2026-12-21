/* eslint-disable react/prop-types */
// 编辑历史: 2026-08-26 小欧 - 参与改造: 错误详情组件(任务信息条错误展示)
// 编辑历史: 2026-08-27 小欧 - 修复: 引入formatSafeTimestamp; formatErrorType提顶层; 来源/上下文注释澄清
// 编辑历史: 2026-08-27 小欧 - 修复chat-E: errorType 形如 network_error 需对齐配色键(network 等), 剥离 _error 后缀查表(BUG-E)
// 编辑历史: 2026-08-28 小强 - 修复: errorContext.step=0误用真值, 改为!=null兼容0 - 小强-2026-08-28
// 编辑历史: 2026-09-17 小欧 - 修改: 中文标签映射表导出并补 10 条(配额超限/响应超时/已取消/参数有误/服务繁忙/未知错误/服务暂不可用/调用出错/未知响应/智能体异常), 既有 10 条不动 — 小欧-2026-09-17
// 2026-09-26 - 小欧 - 落地: ①ERROR_TYPE_LABELS 补 config_error:'配置错误'(原缺该键,
//   formatErrorType 的 `LABELS[type] || type` 会让前端直接显示英文 config_error); ②ERROR_COLORS_MAP 补 config_error
//   配色组(蓝灰 #0958d9/⚙️/标题「配置错误」), 与红系(网络/参数/权限/文件/未知)、黄系(待确认)、蓝系(agent)区分 ——
//   配置问题属"用户可自行修复", 不应与系统/网络故障同色。配色查找为 ERROR_COLORS_MAP[type] → 去 _error 后缀 → default
//   三级兜底, config_error 精确命中第一级。标签总数 20 → 21 — 小欧-2026-09-26
// 编辑历史: 2026-11-08 小欧 - quota_exceeded 中文标签 `配额超限`→`限额超限`(用户裁定"限额"措辞更准, 与后端 429·限额 对齐) — 小欧-2026-11-08
// 2026-11-12 小欧 - 字号归位: 13px×5 全部废除, 同文件 14/15/12px 裸值一并改引 FontSize 阶梯
//   (label→SECONDARY / value→PRIMARY「值>label」/ 错误类型码与堆栈→CODE / 标题 15px 游离半档→SUBHEAD) — 小欧-2026-11-12
// 编辑历史: 2026-11-13 商量 - 字重与字号归位: fontWeight 600 → FontWeight.BOLD, fontSize 14 → FontSize.PRIMARY,
//   import 同步补 FontWeight — 商量-2026-11-13
// 编辑历史: 2026-12-21 小欧 - 补登近10天变更条目: 全站 panel-scroll 滚动容器与色板调深收口波及(12-12 系列), 仅补登历史条目, 行为不变 — 小欧-2026-12-21

import React, { memo } from 'react';
import { formatSafeTimestamp } from '@/utils/time'; // 2026-08-28 小欧 合并time模块: formatSafeTimestamp统一至utils/time.ts
import { Colors, FontSize, FontWeight } from '@/utils/stepStyles';

interface ErrorDetailProps {
  errorType?: string;
  errorMessage?: string;
  errorTimestamp?: string;
  errorDetails?: string;
  errorStack?: string;

  model?: string;
  provider?: string;
  errorContext?: {
    step?: number;
    model?: string;
    provider?: string;
    thought_content?: string;
  };
}

// ========== 错误类型格式化纯函数（模块顶层，2026-08-27 小欧 ） ==========
// 2026-08-27 小欧 : 提到模块顶层保持纯函数, 与上方常量同区, 便于复用与测试
// 2026-09-17 小欧 修改: formatErrorType/ERROR_TYPE_LABELS 导出供 PipelineRenderer/StaticStatsBlock 复用(DRY), 不另起映射表 — 小欧-2026-09-17
export const formatErrorType = (type?: string): string => {
  return ERROR_TYPE_LABELS[type || ''] || type || '未知';
};

// ========== Step 2: 外部颜色配置常量 ==========
// 2026-08-27 小欧 B36: codeBackground纳入配置, 消除三元嵌套散落
const ERROR_COLORS_MAP: Record<
  string,
  {
    background: string;
    border: string;
    color: string;
    icon: string;
    title: string;
    codeBackground: string;
  }
> = {
  security_error: {
    background: 'rgba(255, 193, 7, 0.1)',
    border: 'rgba(255, 193, 7, 0.3)',
    color: '#d48806',
    icon: '⚠️',
    title: '待确认',
    codeBackground: 'rgba(255, 193, 7, 0.2)',
  },
  agent: {
    background: 'rgba(24, 144, 255, 0.1)',
    border: 'rgba(24, 144, 255, 0.3)',
    color: Colors.PRIMARY,
    icon: '🤖',
    title: 'Agent错误',
    codeBackground: 'rgba(24, 144, 255, 0.2)',
  },
  network: {
    background: 'rgba(255, 77, 79, 0.08)',
    border: 'rgba(255, 77, 79, 0.2)',
    color: '#cf1322',
    icon: '🌐',
    title: '网络错误',
    codeBackground: 'rgba(255, 77, 79, 0.15)',
  },
  validation: {
    background: 'rgba(255, 77, 79, 0.08)',
    border: 'rgba(255, 77, 79, 0.2)',
    color: '#cf1322',
    icon: '⚠️',
    title: '参数错误',
    codeBackground: 'rgba(255, 77, 79, 0.15)',
  },
  file_system: {
    background: 'rgba(255, 77, 79, 0.08)',
    border: 'rgba(255, 77, 79, 0.2)',
    color: '#cf1322',
    icon: '📁',
    title: '文件错误',
    codeBackground: 'rgba(255, 77, 79, 0.15)',
  },
  security: {
    background: 'rgba(255, 77, 79, 0.08)',
    border: 'rgba(255, 77, 79, 0.2)',
    color: '#cf1322',
    icon: '🔒',
    title: '权限错误',
    codeBackground: 'rgba(255, 77, 79, 0.15)',
  },
  unknown: {
    background: 'rgba(255, 77, 79, 0.08)',
    border: 'rgba(255, 77, 79, 0.2)',
    color: '#cf1322',
    icon: '❓',
    title: '未知错误',
    codeBackground: 'rgba(255, 77, 79, 0.15)',
  },
  // 小欧 - 2026-09-26: config_error 中文标签 + 配色。
  // 背景：会话跨 provider 切换但目标 provider 未配置 api_key（resolver.ProviderKeyMissingError）。
  // 属【用户可自行修复的配置问题】，故用蓝灰色系（区别于红=网络/权限/参数错误、黄=待确认），
  // 不补则 formatErrorType 的 `LABELS[type] || type` 会直接显示英文 config_error。
  config_error: {
    background: 'rgba(22, 119, 255, 0.08)',
    border: 'rgba(22, 119, 255, 0.25)',
    color: '#0958d9',
    icon: '⚙️',
    title: '配置错误',
    codeBackground: 'rgba(22, 119, 255, 0.15)',
  },
  default: {
    background: 'rgba(255, 77, 79, 0.08)',
    border: 'rgba(255, 77, 79, 0.2)',
    color: '#cf1322',
    icon: '❌',
    title: '错误详情',
    codeBackground: 'rgba(255, 77, 79, 0.15)',
  },
};

// ========== Step 3: 外部类型标签映射常量 ==========
// 2026-09-17 小欧 修改: 补实际流通的 10 个错误类型中文标签(既有 10 条不动), 供失败细节行渲染 — 小欧-2026-09-17
export const ERROR_TYPE_LABELS: Record<string, string> = {
  empty_response: '空响应',
  timeout: '请求超时',
  network_error: '网络错误',
  server_error: '服务器错误',
  rate_limit: '速率限制',
  authentication_error: '认证失败',
  authorization_error: '权限不足',
  validation_error: '参数错误',
  not_found: '资源不存在',
  internal_error: '内部错误',
  quota_exceeded: '限额超限',
  idle_timeout: '响应超时',
  cancelled: '已取消',
  client: '参数有误',
  server: '服务繁忙',
  unknown: '未知错误',
  circuit_open: '服务暂不可用',
  llm_error: '调用出错',
  unknown_response: '未知响应',
  agent_operation_error: '智能体异常',
  // 小欧 - 2026-09-26: 补 config_error 中文标签（原缺，formatErrorType 会显示英文）
  config_error: '配置错误',
  // 小欧 - 2026-09-29: 补 [63] P3 Journal 四个 error_type 中文标签（原缺，界面直接显示英文枚举）
  task_interrupted: '任务已中断（服务重启，不会自动续算）',
  task_state_incomplete: '任务记录不完整',
  persistence_gap: '事件不完整（部分过程无法回放）',
  persistence_degraded: '事件持久化降级（部分过程刷新后不可恢复）',
};

// ========== Step 4: 合并内联style常量 ==========
// 2026-11-12 小欧 - 字号归位: 本文件原有 13px×5 与 14/15/12px 裸值, 违反 [31]「全局字号阶梯唯一,
//   13px 明确废除」与「数字只在 TS 一处」; 现全部改引 FontSize 阶梯档位:
//   label(次要标签)→SECONDARY 12 / value(键值对的值)→PRIMARY 14(值必须大于 label, [31] §3.4 同源原则)
//   code(错误类型码)→CODE 12 等宽专档 / 错误详情正文→SECONDARY 12 / 堆栈 pre→CODE 12 /
//   错误类型标题 15px(游离半档)→SUBHEAD 16 小节级 —— 小欧-2026-11-12
const containerStyle: React.CSSProperties = {
  marginTop: 12,
  padding: '16px',
  borderRadius: 8,
  fontSize: FontSize.PRIMARY,
};

const headerStyle: React.CSSProperties = {
  fontWeight: FontWeight.BOLD,
  marginBottom: 12,
  display: 'flex',
  alignItems: 'center',
  gap: 8,
  fontSize: FontSize.SUBHEAD,
  paddingBottom: 8,
};

const messageStyle: React.CSSProperties = {
  marginBottom: 8,
  fontWeight: FontWeight.MEDIUM,
  fontSize: FontSize.PRIMARY,
};

const gridStyle: React.CSSProperties = {
  display: 'grid',
  gridTemplateColumns: 'repeat(2, 1fr)',
  gap: '8px 16px',
};

const labelStyle: React.CSSProperties = {
  color: Colors.TEXT.WEAK,
  whiteSpace: 'nowrap',
  fontSize: FontSize.SECONDARY,
};

const valueStyle: React.CSSProperties = {
  color: Colors.TEXT.SECONDARY,
  fontSize: FontSize.PRIMARY,
};

const codeBlockStyle: React.CSSProperties = {
  padding: '2px 8px',
  borderRadius: 4,
  fontSize: FontSize.CODE,
  fontWeight: FontWeight.MEDIUM,
};

const contextBoxStyle: React.CSSProperties = {
  marginTop: 8,
  padding: '8px 12px',
  background: 'rgba(255, 255, 255, 0.3)',
  borderRadius: 6,
};

const detailsBoxStyle: React.CSSProperties = {
  color: Colors.TEXT.WEAK,
  fontSize: FontSize.SECONDARY,
  marginBottom: 4,
};

const contentBoxStyle: React.CSSProperties = {
  color: Colors.TEXT.SECONDARY,
  fontSize: FontSize.SECONDARY,
  whiteSpace: 'pre-wrap',
  wordBreak: 'break-all',
};

const stackPreStyle: React.CSSProperties = {
  margin: '8px 0 0 0',
  padding: '8px 12px',
  background: 'rgba(0, 0, 0, 0.03)',
  borderRadius: 6,
  color: Colors.TEXT.WEAK,
  fontSize: FontSize.CODE,
  whiteSpace: 'pre-wrap',
  wordBreak: 'break-all',
  maxHeight: '150px',
  overflow: 'auto',
};

// ========== Step 1 + Step 5: 组件使用 memo + useMemo ==========
const ErrorDetail: React.FC<ErrorDetailProps> = memo(
  ({
    errorType,
    errorMessage,
    errorTimestamp,
    errorDetails,
    errorStack,

    model,
    provider,
    errorContext,
  }) => {
    // 2026-08-27 小欧 修复: errorType 形如 'network_error'/'validation_error' 需对齐配色键(network/validation); 剥离 _error 后缀查表, 否则回落默认标题(BUG-E)
    const colors =
      ERROR_COLORS_MAP[errorType || ''] ||
      ERROR_COLORS_MAP[(errorType || '').replace(/_error$/, '')] ||
      ERROR_COLORS_MAP.default;

    return (
      <div
        style={{
          ...containerStyle,
          background: colors.background,
          border: `1px solid ${colors.border}`,
          color: colors.color,
        }}
      >
        {/* 错误类型标题 */}
        <div
          style={{
            ...headerStyle,
            borderBottom: `1px solid ${colors.border}`,
          }}
        >
          <span>{colors.icon}</span>
          <span>{colors.title}</span>
        </div>

        {/* 错误消息 - 简化显示 */}
        {errorMessage && (
          <div style={{ ...messageStyle, color: colors.color }}>
            {errorMessage}
          </div>
        )}

        {/* 两列布局的错误信息 */}
        <div style={gridStyle}>
          {/* 类型 */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={labelStyle}>类型:</span>
            <code
              style={{
                ...codeBlockStyle,
                background: colors.codeBackground,
                color: colors.color,
              }}
            >
              {formatErrorType(errorType)}
            </code>
          </div>

          {/* 时间 */}
          {errorTimestamp && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span style={labelStyle}>时间:</span>
              <span style={valueStyle}>
                {formatSafeTimestamp(errorTimestamp)}
              </span>
            </div>
          )}

          {/* 来源 */}
          {/* 2026-08-27 小欧 : 顶层model/provider = 错误来源展示(顶层上下文) */}
          {(model || provider) && (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                gridColumn: 'span 2',
              }}
            >
              <span style={labelStyle}>来源:</span>
              <span style={valueStyle}>
                {provider && model
                  ? `${provider} (${model})`
                  : provider
                    ? provider
                    : model}
              </span>
            </div>
          )}

          {/* 显示context字段 */}
          {errorContext && (
            <div style={{ ...contextBoxStyle, gridColumn: 'span 2' }}>
              <div style={detailsBoxStyle}>上下文:</div>
              {errorContext.step != null && (
                <div style={contentBoxStyle}>步骤: {errorContext.step}</div>
              )}
              {/* 2026-08-27 小欧 : errorContext.model/provider = 出错步骤内的上下文(非顶层来源) */}
              {errorContext.model && (
                <div style={contentBoxStyle}>模型: {errorContext.model}</div>
              )}
              {errorContext.provider && (
                <div style={contentBoxStyle}>
                  提供商: {errorContext.provider}
                </div>
              )}
            </div>
          )}

          {/* 显示details字段 */}
          {errorDetails && (
            <div style={{ ...contextBoxStyle, gridColumn: 'span 2' }}>
              <div style={detailsBoxStyle}>详情:</div>
              <div style={contentBoxStyle}>{errorDetails}</div>
            </div>
          )}

          {/* 显示stack字段（折叠显示） */}
          {errorStack && (
            <details style={{ marginTop: 8, gridColumn: 'span 2' }}>
              <summary
                style={{
                  color: Colors.TEXT.WEAK,
                  fontSize: FontSize.SECONDARY,
                  cursor: 'pointer',
                }}
              >
                查看堆栈信息
              </summary>
              <pre className="panel-scroll" style={stackPreStyle}>
                {errorStack}
              </pre>
            </details>
          )}
        </div>
      </div>
    );
  }
);

ErrorDetail.displayName = 'ErrorDetail';

export default ErrorDetail;
