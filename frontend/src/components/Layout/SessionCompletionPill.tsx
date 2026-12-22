/** SessionCompletionPill - 顶栏「别的会话已结束」提示角标 — 小欧-2026-12-22
 *
 * 解决: 别的会话的任务结束时, 用户不在那个页面就毫无感知(本页完成提示只在当前会话
 *   可见时弹)。本胶囊把"全站非当前会话的终态"显性化, 点击直达最近结束的会话。
 *
 * 分工: 只做提示与导航, 不承载详情; 待确认/待回答另有 HitlPendingPill(需处理才消失),
 *   本胶囊打开会话即视为已读清除。
 * 编辑历史: 2026-12-22 小欧 - 行内主显摘要(summary·短id, 无摘要回退短id, 与 StreamStatusPill 主标识口径一致); 未知/空状态不落绿(toneOf 全 completed 才 ok, 其余 neutral 中性灰; neutral 取 tone.ts 单源)
 * 编辑历史: 2026-12-22 小欧 - 交互浮层改 Popover 逐项可达(行级 onClick), 徽标文案按最严重态生成,
 *   浮层最多 5 条 + 其余汇总, 增"全部标为已读"入口 — 小欧-2026-12-22
 * 编辑历史: 2026-12-22 小欧 - 会审整改: 严重度单源(tone 与徽标文案共用一次判定, 复用 tone.ts 的 Tone); 超 5 条可展开全部; 项清空后浮层开态复位防下批自动弹出 — 小欧-2026-12-22
 */
import React, { useEffect, useState } from 'react';
import { Badge } from 'antd';
import type { BadgeProps } from 'antd';

import {
  ackAllSessions,
  ackSession,
  useSessionCompletions,
} from '../../features/chat/streams/sessionCompletionStore';
import { shortId } from '../../utils/format';
import type { Tone } from '../../utils/tone';
import { PillCard, type PillCardRow } from './PillCard';
import { PillTrigger } from './PillTrigger';

/** 浮层逐条上限: 超出折叠为汇总行, 徽标仍显总数(防数十条冲爆浮层) — 小欧-2026-12-22 */
const MAX_VISIBLE_ROWS = 5;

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

const BADGE_STATUS: Record<Tone, BadgeProps['status']> = {
  ok: 'success',
  warn: 'warning',
  alert: 'warning',
  error: 'error',
  neutral: 'default',
  info: 'processing',
};

/** 严重度单源: 色彩与徽标文案共用同一次判定(失败红/取消黄/全完成才绿/其余未知中性灰) — 小欧-2026-12-22 */
function severityOf(items: { state: string }[]): {
  tone: Tone;
  failed: number;
  cancelled: number;
} {
  const failed = items.filter((i) => i.state === 'failed').length;
  const cancelled = items.filter((i) => i.state === 'cancelled').length;
  const tone: Tone = failed
    ? 'error'
    : cancelled
      ? 'warn'
      : items.every((i) => i.state === 'completed')
        ? 'ok'
        : 'neutral';
  return { tone, failed, cancelled };
}

function badgeTextOf(
  items: { state: string }[],
  sev: ReturnType<typeof severityOf>
): string {
  const parts: string[] = [];
  if (sev.failed) parts.push(`${sev.failed} 失败`);
  if (sev.cancelled) parts.push(`${sev.cancelled} 取消`);
  if (parts.length) return `${parts.join(' · ')} · ${items.length} 项`;
  if (sev.tone === 'ok') return `已完成 ${items.length}`;
  return `${items.length} 项待看`;
}

const SessionCompletionPill: React.FC<SessionCompletionPillProps> = ({
  currentSessionId,
  onOpen,
}) => {
  const all = useSessionCompletions();
  const [open, setOpen] = useState(false);
  const [showAll, setShowAll] = useState(false);
  // 打开会话即已读: ack 清除; 渲染同时过滤当前会话, 避免清除前闪一帧
  useEffect(() => {
    ackSession(currentSessionId);
  }, [currentSessionId]);
  const items = currentSessionId
    ? all.filter((i) => i.session_id !== currentSessionId)
    : all;
  // 项清空后复位开态: 否则下一批终态到达时浮层自动弹出 — 小欧-2026-12-22
  useEffect(() => {
    if (items.length === 0) {
      setOpen(false);
      setShowAll(false);
    }
  }, [items.length]);
  if (items.length === 0) return null; // 无终态不占位(与 HitlPendingPill 同思路)

  const sev = severityOf(items);
  const tone = sev.tone;
  const visible = showAll ? items : items.slice(0, MAX_VISIBLE_ROWS);
  const hidden = items.length - visible.length;
  const rows: PillCardRow[] = visible.map((i, idx) => ({
    group: idx === 0 ? `${items.length} 个会话` : undefined,
    label: STATE_LABEL[i.state] ?? '已结束',
    // 行内主显摘要(与短 id 并列防同质摘要不可辨), 无摘要回退短 id; 长摘要三行截断, 悬停看全文, 点击直接达会话
    value: i.summary
      ? `${i.summary} · ${shortId(i.session_id)}`
      : shortId(i.session_id),
    foldable: !!i.summary,
    mono: !i.summary,
    // 逐项直达: 打开即 ack 该项(明确已读), 关浮层后交壳层导航 — 小欧-2026-12-22
    onClick: () => {
      ackSession(i.session_id);
      setOpen(false);
      onOpen(i.session_id);
    },
  }));
  if (hidden > 0) {
    rows.push({
      label: '其余',
      value: `还有 ${hidden} 个会话已结束 · 点击展开全部`,
      dim: true,
      onClick: () => setShowAll(true),
    });
  }

  return (
    <PillTrigger
      role="button"
      ariaLabel={`有 ${items.length} 个会话已结束，展开后可逐项前往`}
      ariaHaspopup
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Escape' && open) setOpen(false);
      }}
      popover={{
        open,
        onOpenChange: (v) => {
          setOpen(v);
          if (!v) setShowAll(false);
        },
        content: (
          <PillCard
            tone={tone}
            title={`${items.length} 个会话已结束`}
            subtitle="点击任一会话直达"
            rows={rows}
            items={[
              { text: '打开会话即视为已读；也可全部标为已读' },
              { text: '待确认/待回答另有角标，需处理后才消失' },
            ]}
            action={{
              label: '全部标为已读',
              onAction: () => {
                ackAllSessions();
                setOpen(false);
              },
            }}
          />
        ),
      }}
    >
      <Badge status={BADGE_STATUS[tone]} text={badgeTextOf(items, sev)} />
    </PillTrigger>
  );
};

export { SessionCompletionPill };
