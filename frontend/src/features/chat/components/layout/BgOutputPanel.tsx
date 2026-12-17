// 编辑历史: 2026-12-07 小欧 - 新建: 展开态输出面板(按需拉输出端点, 限长, 不显进度)。
// 编辑历史: 2026-12-11 小许 - UI 审查整改: 错误文字改 ERROR_TEXT(达 AA); 去 <pre> 内层 maxHeight 滚动交浮层统一滚动; 有输出文件时补 read 读取指引 - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - UI 审查整改: 终态输出按 taskKey 缓存不重拉/错误可重试/输出文件文案改用户语+复制路径/输出文本单源提取(修 delegate 空摘要双提示) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改取二: 终态缓存加 LRU 上限防长会话无界增长; 终态重校验期间保留旧内容不闪空; 复制路径补失败态与定时器卸载清理 — 小欧-2026-12-12
// 编辑历史: 2026-12-13 小欧 - 输出响应改统一 {success,message,data}: 只缓存/渲染 data 运行态对象, 文本按 kind 读 data.payload(shell tail/delegate summary) — 小欧-2026-12-13
// 编辑历史: 2026-12-13 小欧 - 加载态三态判别(undefined 未加载/null 无台账/对象有台账)修无台账空白与终态 null 不入缓存; 已加载值按 taskKey 隔离防切换串显 — 小欧-2026-12-13
// 编辑历史: 2026-12-13 小欧 - 全链路整改: 响应先验 success!==true 走错误可重试路径, 终态错误响应不再被当真值入缓存永不重拉 — 小欧-2026-12-13
// 编辑历史: 2026-12-16 小欧 - 输出文本按两槽条目表取值: delegate 取 result.summary, shell 取 runtime.tail
// 编辑历史: 2026-12-17 小欧 - H1 双源整改: 运行期输出单源读 store(心跳/拉取/终态采样三路已回写 runtimePayload), 不再另拉 GET /result 与浮层尾部预览双源双请求; 终态仍拉 /result 权威快照+LRU 缓存(终态定格, 心跳已停) — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小强 - 输出文件路径等宽独行可断行可选(长路径不撑破浮层), 复制钮纵向次行对齐行首, 删低信息量赘行 — 小强-2026-12-17
// 编辑历史: 2026-12-17 小强 - 会审整改L3: 修正两处"浮层尾部预览"过期口径(预览已删, 输出区为唯一读点); 输出等宽字体改引 FontFamily.MONO 令牌(去字面 monospace) — 小强-2026-12-17
/**
 * BgOutputPanel - 后台任务展开态输出面板
 *
 * 运行期单源读 store 心跳续刷的条目表(输出区唯一来源);
 * 终态按需拉输出端点(展开才拉、收起停) + LRU 缓存;
 * 不做进度百分比、不塞二级信息。只读展示, 不改任何状态。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useMemo, useRef, useState } from 'react';

import {
  bgTaskApi,
  type BgTaskResultResponse,
  type BgTaskRuntimeState,
} from '@/services/api/task.api';
import { useBgTaskByKey } from '@/features/chat/streams/bgTasksStore'; // 2026-12-17 小欧 - 运行期单条订阅单源
import { entryValue } from '@/features/chat/streams/bgTaskState'; // 2026-12-17 小欧 - 条目表读口
import {
  Colors,
  FontFamily,
  FontSize,
  FontWeight,
  Radius,
  Spacing,
} from '@/utils/stepStyles';

const HEAD_CHARS = 300;
const TAIL_CHARS = 600;

interface BgOutputPanelProps {
  taskKey: string;
  /** 输出文件路径(仅展示用, 缺省不显) */
  outputFile?: string;
  /** 是否展开(false 时清空、不拉取) */
  open: boolean;
  /** 已终态(终态输出不变, 可命中模块缓存不重拉) — 小欧 2026-12-12 */
  finished?: boolean;
}

/** 端点 data: 无台账为 null, 有台账为运行态对象(kind 判别 payload 子形状) */
type OutputResult = BgTaskRuntimeState | null;

/** 头 300 + 尾 600 限长, 中间省略 */
function clipOutput(text: string): string {
  if (text.length <= HEAD_CHARS + TAIL_CHARS) return text;
  return `${text.slice(0, HEAD_CHARS)}\n…（中间省略 ${text.length - HEAD_CHARS - TAIL_CHARS} 字）…\n${text.slice(-TAIL_CHARS)}`;
}

/** 输出文本单源(2026-12-16 两槽条目表): delegate 取 payload.result.summary, shell 取 payload.runtime.tail 限长 — 小欧-2026-12-16 */
function outputText(data: OutputResult): string {
  if (!data?.payload) return '';
  const { runtime, result } = data.payload;
  if (data.kind === 'delegate') {
    const summary = result?.summary?.value;
    return typeof summary === 'string' ? summary : '';
  }
  const tail = runtime && 'tail' in runtime ? runtime.tail.value : '';
  return typeof tail === 'string' ? clipOutput(tail) : '';
}

/** 终态输出缓存(taskKey→响应): 反复开关浮层不重拉; 运行中不入缓存; 上限防长会话无界增长(LRU: 命中重插) — 小欧 2026-12-12 */
const TERMINAL_OUTPUT_CACHE_MAX = 100;
const terminalOutputCache = new Map<string, OutputResult>();
const rememberTerminalOutput = (key: string, res: OutputResult): void => {
  terminalOutputCache.delete(key);
  terminalOutputCache.set(key, res);
  while (terminalOutputCache.size > TERMINAL_OUTPUT_CACHE_MAX) {
    const oldest = terminalOutputCache.keys().next().value;
    if (oldest === undefined) break;
    terminalOutputCache.delete(oldest);
  }
};

export const BgOutputPanel: React.FC<BgOutputPanelProps> = ({
  taskKey,
  outputFile,
  open,
  finished,
}) => {
  // 运行期单源: 订阅 store 单条视图(心跳 20s 续刷/拉取/终态采样三路已回写同口径), 与浮层尾部预览同拍同值 — 小欧-2026-12-17
  const liveTask = useBgTaskByKey(taskKey);
  // 三态判别: loaded=null 未加载; loaded.value=null 无台账; 对象=有台账(仅终态路径)。
  // 已加载值按 taskKey 隔离: 切换任务时旧值不串显(派生 data 为 undefined) — 小欧 2026-12-13
  const [loaded, setLoaded] = useState<{
    taskKey: string;
    value: OutputResult;
  } | null>(null);
  const data: OutputResult | undefined =
    loaded?.taskKey === taskKey ? loaded.value : undefined;
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryNonce, setRetryNonce] = useState(0);
  const [copyState, setCopyState] = useState<'idle' | 'ok' | 'fail'>('idle');
  const copyTimer = useRef<number | null>(null);
  useEffect(
    () => () => {
      if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
    },
    []
  );

  // 运行期输出单源: store 条目表(shell 取 runtime.tail 限长, delegate 取 result.summary 运行期通常为空)
  // 注: 必须无条件调用(hooks 规则), 故置于提前 return 之前 — 小欧-2026-12-17
  const liveText = useMemo(() => {
    if (finished || !liveTask) return '';
    const tail = entryValue(liveTask.runtimePayload, 'tail');
    if (typeof tail === 'string' && tail) return clipOutput(tail);
    const summary = entryValue(liveTask.result, 'summary');
    return typeof summary === 'string' ? summary : '';
  }, [finished, liveTask]);

  // 终态输出: GET /result 权威快照(终态定格一次, 心跳已停) + LRU 缓存反复开关不重拉;
  // 运行期不走此路(单源读 store 心跳续刷; 浮层已无尾部预览第二读点) — 小欧-2026-12-17
  useEffect(() => {
    if (!open || !finished) {
      setLoaded(null);
      setError(null);
      setLoading(false);
      return;
    }
    if (terminalOutputCache.has(taskKey)) {
      // 缓存值含无台账 null: 以 .has 判命中, null 也是终态真值不再重拉 — 小欧 2026-12-13
      const cached = terminalOutputCache.get(taskKey) ?? null;
      rememberTerminalOutput(taskKey, cached);
      setLoaded({ taskKey, value: cached });
      setError(null);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    bgTaskApi
      .getBgTaskResult(taskKey)
      .then((res: BgTaskResultResponse) => {
        if (cancelled) return;
        // 先验外壳: success!==true 视为失败走重试, 绝不把错误响应 data 当真值渲染/入终态缓存 — 小欧-2026-12-13
        if (!res?.success) throw new Error(res?.message || '输出读取失败');
        setLoaded({ taskKey, value: res.data });
        rememberTerminalOutput(taskKey, res.data);
      })
      .catch((e: unknown) => {
        if (!cancelled)
          setError(e instanceof Error ? e.message : '输出读取失败');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, taskKey, retryNonce, finished]);

  if (!open) return null;

  // 终态重校验期间保留旧内容(不闪空), 失败/无数据时才回退提示 — 小欧 2026-12-12
  const text = finished ? (data && !error ? outputText(data) : '') : liveText;
  const handleCopyPath = (): void => {
    if (!outputFile) return;
    const done = (ok: boolean): void => {
      setCopyState(ok ? 'ok' : 'fail');
      if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopyState('idle'), 1500);
    };
    if (!navigator.clipboard) {
      done(false);
      return;
    }
    void navigator.clipboard.writeText(outputFile).then(
      () => done(true),
      () => done(false)
    );
  };

  return (
    <div
      data-testid="bg-output-panel"
      style={{
        fontSize: FontSize.SECONDARY,
        color: Colors.TEXT.PRIMARY,
        lineHeight: 1.5,
      }}
    >
      {outputFile && (
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'flex-start',
            gap: Spacing.XS,
            marginBottom: Spacing.XS,
          }}
        >
          <span
            style={{
              color: Colors.TEXT.MUTED,
              fontFamily: FontFamily.MONO,
              overflowWrap: 'anywhere',
              userSelect: 'text',
            }}
          >
            输出文件：{outputFile}
          </span>
          <button
            type="button"
            onClick={handleCopyPath}
            style={{
              padding: `${Spacing.XS}px ${Spacing.SM}px`,
              background: 'none',
              border: 'none',
              borderRadius: Radius.SM,
              fontFamily: 'inherit',
              fontSize: FontSize.SECONDARY,
              fontWeight: FontWeight.MEDIUM,
              color: Colors.INFO,
              cursor: 'pointer',
            }}
          >
            {copyState === 'ok'
              ? '已复制'
              : copyState === 'fail'
                ? '复制失败'
                : '复制路径'}
          </button>
        </div>
      )}
      {finished && loading && data === undefined && (
        <div style={{ color: Colors.TEXT.MUTED }}>读取输出…</div>
      )}
      {error && (
        <div style={{ color: Colors.ERROR_TEXT }}>
          {error}
          <button
            type="button"
            onClick={() => setRetryNonce((n) => n + 1)}
            style={{
              marginLeft: Spacing.SM,
              padding: `${Spacing.XS}px ${Spacing.SM}px`,
              background: 'none',
              border: 'none',
              borderRadius: Radius.SM,
              fontFamily: 'inherit',
              fontSize: FontSize.SECONDARY,
              fontWeight: FontWeight.MEDIUM,
              color: Colors.INFO,
              cursor: 'pointer',
            }}
          >
            重试
          </button>
        </div>
      )}
      {!error && text && (
        <pre
          style={{
            margin: 0,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
            fontFamily: FontFamily.MONO, // 2026-12-17 小强 - 与全站等宽字体令牌单源一致
          }}
        >
          {text}
        </pre>
      )}
      {!loading &&
        !error &&
        !text &&
        (finished ? data !== undefined : true) && (
          <div style={{ color: Colors.TEXT.MUTED }}>（暂无输出）</div>
        )}
    </div>
  );
};
