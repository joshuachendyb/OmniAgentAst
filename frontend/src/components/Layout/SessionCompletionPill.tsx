/** SessionCompletionPill - 顶栏「别的会话已结束」提示角标 — 小欧-2026-12-22
 *
 * 解决: 别的会话的任务结束时, 用户不在那个页面就毫无感知(本页完成提示只在当前会话
 *   可见时弹)。本胶囊把"全站非当前会话的终态"显性化, 点击直达最近结束的会话。
 *
 * 分工: 只做提示与导航, 不承载详情; 待确认/待回答另有 HitlPendingPill(需处理才消失),
 *   本胶囊打开会话即视为已读清除。
 * 编辑历史: 2026-12-22 小欧 - 行内主显摘要(summary·短id, 无摘要回退短id, 与 StreamStatusPill 主标识口径一致); 未知/空状态不落绿(toneOf 全 completed 才 ok, 其余 neutral 中性灰; neutral 取 tone.ts 单源)
 */
import React, { useEffect } from 'react';
import { Badge } from 'antd';
import type { BadgeProps } from 'antd';

import {
  ackSession,
  useSessionCompletions,
} from '../../features/chat/streams/sessionCompletionStore';
import { shortId } from '../../utils/format';
import { PillCard, type PillCardRow } from './PillCard';
import { PillTrigger } from './PillTrigger';

interface SessionCompletionPillProps {
  /** 当前页正在显示的会话 id: 打开即 ack 清除(与 HITL 角标同一口径来源) */
  currentSessionId?: string | null;
  /** 点击某一项: 前往该会话(导航由壳层提供, 组件不碰 Router) */
  onOpen: (sessionId: string) => void;
}

const STATE_LABEL: Record<string, string> = {
  completed: '已完成',
  failed: '已失败',
  cancelled: '已取消',
};

type CompletionTone = 'ok' | 'warn' | 'error' | 'neutral';

const BADGE_STATUS: Record<CompletionTone, BadgeProps['status']> = {
  ok: 'success',
  warn: 'warning',
  error: 'error',
  neutral: 'default',
};

/** 严重度取最重的一条: 有失败即红, 有取消即黄, 全 completed 才绿, 其余(未知/空)中性灰不臆测 */
function toneOf(states: string[]): CompletionTone {
  if (states.includes('failed')) return 'error';
  if (states.includes('cancelled')) return 'warn';
  if (states.every((s) => s === 'completed')) return 'ok';
  return 'neutral';
}

const SessionCompletionPill: React.FC<SessionCompletionPillProps> = ({
  currentSessionId,
  onOpen,
}) => {
  const all = useSessionCompletions();
  // 打开会话即已读: ack 清除; 渲染同时过滤当前会话, 避免清除前闪一帧
  useEffect(() => {
    ackSession(currentSessionId);
  }, [currentSessionId]);
  const items = currentSessionId
    ? all.filter((i) => i.session_id !== currentSessionId)
    : all;
  if (items.length === 0) return null; // 无终态不占位(与 HitlPendingPill 同思路)

  const tone = toneOf(items.map((i) => i.state));
  const allCompleted = items.every((i) => i.state === 'completed');
  const rows: PillCardRow[] = items.map((i, idx) => ({
    group: idx === 0 ? `${items.length} 个会话` : undefined,
    label: STATE_LABEL[i.state] ?? '已结束',
    // 行内主显摘要(与短 id 并列防同质摘要不可辨), 无摘要回退短 id; 长摘要走 foldable 折行展开
    value: i.summary
      ? `${i.summary} · ${shortId(i.session_id)}`
      : shortId(i.session_id),
    foldable: !!i.summary,
    mono: !i.summary,
  }));

  return (
    <PillTrigger
      role="button"
      ariaLabel={`有 ${items.length} 个会话已结束，点击前往`}
      onClick={() => {
        const first = items[0];
        if (first) onOpen(first.session_id);
      }}
      tooltip={
        <PillCard
          tone={tone}
          title={`${items.length} 个会话已结束`}
          subtitle="点击前往最近结束的会话"
          rows={rows}
          items={[
            { text: '打开会话后该提示自动清除' },
            { text: '待确认/待回答另有角标, 需处理后才消失' },
          ]}
        />
      }
    >
      <Badge
        status={BADGE_STATUS[tone]}
        text={
          allCompleted ? `已完成 ${items.length}` : `已结束 ${items.length}`
        }
      />
    </PillTrigger>
  );
};

export { SessionCompletionPill };
