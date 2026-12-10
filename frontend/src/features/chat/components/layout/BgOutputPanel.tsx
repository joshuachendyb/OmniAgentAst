// 编辑历史: 2026-12-07 小欧 - 新建: 展开态输出面板(按需拉输出端点, 限长, 不显进度)。
// 编辑历史: 2026-12-11 小许 - UI 审查整改: 错误文字改 ERROR_TEXT(达 AA); 去 <pre> 内层 maxHeight 滚动交浮层统一滚动; 有输出文件时补 read 读取指引 - 小许-2026-12-11
/**
 * BgOutputPanel - 后台任务展开态输出面板
 *
 * 按需拉输出端点(展开才拉、收起停), 只展示输出尾部采样;
 * 不做进度百分比、不塞二级信息。只读展示, 不改任何状态。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { useEffect, useState } from 'react';

import { bgTaskApi, type BgTaskOutputResponse } from '@/services/api/task.api';
import { Colors, FontSize } from '@/utils/stepStyles';

const HEAD_CHARS = 300;
const TAIL_CHARS = 600;

interface BgOutputPanelProps {
  taskKey: string;
  /** 输出文件路径(仅展示用, 缺省不显) */
  outputFile?: string;
  /** 是否展开(false 时清空、不拉取) */
  open: boolean;
}

/** 端点无台账时返回 {success,state:null}; 有台账 state 为字符串, 其余字段按 kind 部分给出 */
type OutputResult = BgTaskOutputResponse;

/** 头 300 + 尾 600 限长, 中间省略 */
function clipOutput(text: string): string {
  if (text.length <= HEAD_CHARS + TAIL_CHARS) return text;
  return `${text.slice(0, HEAD_CHARS)}\n…（中间省略 ${text.length - HEAD_CHARS - TAIL_CHARS} 字）…\n${text.slice(-TAIL_CHARS)}`;
}

export const BgOutputPanel: React.FC<BgOutputPanelProps> = ({
  taskKey,
  outputFile,
  open,
}) => {
  const [data, setData] = useState<OutputResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    bgTaskApi
      .getBgTaskOutput(taskKey)
      .then((res) => {
        if (!cancelled) setData(res);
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
  }, [open, taskKey]);

  if (!open) return null;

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
        <div style={{ color: Colors.TEXT.MUTED, marginBottom: 4 }}>
          输出文件：{outputFile}
          <div style={{ fontSize: FontSize.SECONDARY }}>
            如需完整输出，用 read 工具读取此路径（建议按 offset/limit 分段）。
          </div>
        </div>
      )}
      {loading && <div style={{ color: Colors.TEXT.MUTED }}>读取输出…</div>}
      {error && <div style={{ color: Colors.ERROR_TEXT }}>{error}</div>}
      {!loading && !error && data && (
        <pre
          style={{
            margin: 0,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
            fontFamily: 'monospace',
          }}
        >
          {data.kind === 'delegate'
            ? (data.summary ?? '（暂无结果摘要）')
            : clipOutput(data.tail ?? '')}
        </pre>
      )}
      {!loading &&
        !error &&
        data &&
        !(data.kind === 'delegate' ? data.summary : data.tail) && (
          <div style={{ color: Colors.TEXT.MUTED }}>（暂无输出）</div>
        )}
    </div>
  );
};
