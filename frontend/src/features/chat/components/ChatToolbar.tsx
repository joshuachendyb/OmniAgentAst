// 编辑历史: 2026-08-26 小欧 - 8.1 实施: 会话工具栏精简仅新建会话(4.3.1)
// 编辑历史: 2026-08-28 小欧 - ②B/b1: 去Space冗余+删zIndex100残留, gap统一
// 编辑历史: 2026-12-07 小欧 - 新建会话左侧逐条渲染后台任务图标(会话级过滤/空态不渲染/浮层互斥/定位信号), 不新增插槽
// 编辑历史: 2026-12-11 小许 - UI 审查整改: 同 kind 多图标加序号角标; 发起任务显示任务名(ownerTasks 解析); 图标区超量横向滚动防挤走主按钮 - 小许-2026-12-11
// 编辑历史: 2026-12-11 小许 - 序号角标由右上移右下: 图标改 24 满格去内边距后, 右上与状态角标(完成/失败/失联)重叠 - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - 图标区取消横向滚动与半屏限宽, 就近挨排(北京老陈令: 几个图标直接排列, 不加滚动) — 小欧-2026-12-12
/**
 * ChatToolbar 组件 - 会话工具栏（topbar slot）
 *
 * @author 小欧
 * @date 2026-08-26
 */
import React, { useEffect, useState } from 'react';
import { Button } from 'antd';
import { PlusOutlined } from '@ant-design/icons';

import { BgTaskIcon } from './layout/BgTaskIcon';
import {
  useBgTasks,
  useTerminalTasks,
} from '@/features/chat/streams/bgTasksStore';
import { Colors, FontSize, Radius, Spacing } from '@/utils/stepStyles';

/** 页面层浮层定位信号: taskKey + 递增序号 */
export interface BgFloatSignal {
  taskKey: string;
  nonce: number;
}

interface ChatToolbarProps {
  onNewSession: () => void;
  sessionId?: string | null;
  bgFloatSignal?: BgFloatSignal | null;
  onLocateBgTask?: (taskKey: string) => void;
  /** 会话任务列表(取发起任务名, 把后台任务的 ownerTaskId 关联到可读名称) */
  ownerTasks?: { task_id: string; user_input: string }[];
}

const ChatToolbar: React.FC<ChatToolbarProps> = ({
  onNewSession,
  sessionId,
  bgFloatSignal,
  onLocateBgTask,
  ownerTasks,
}) => {
  const activeTasks = useBgTasks();
  const terminalTasks = useTerminalTasks();
  const ownerTitleById = React.useMemo(
    () => new Map((ownerTasks ?? []).map((t) => [t.task_id, t.user_input])),
    [ownerTasks]
  );
  // 无会话任务(root/直调, sessionId=null)按 owner 归属兜底显示: owner 是本会话任务时进顶栏(与后端 snapshot 的 owner 兜底同口径), 否则不显 — 小欧 2026-12-11
  const tasks = React.useMemo(
    () =>
      sessionId
        ? [...activeTasks, ...terminalTasks].filter(
            (t) =>
              t.sessionId === sessionId ||
              (t.sessionId == null &&
                t.ownerTaskId != null &&
                ownerTitleById.has(t.ownerTaskId))
          )
        : [],
    [activeTasks, terminalTasks, sessionId, ownerTitleById]
  );

  const [openKey, setOpenKey] = useState<string | null>(null);
  const kindCount = React.useMemo(() => {
    const m = new Map<string, number>();
    tasks.forEach((t) => m.set(t.kind, (m.get(t.kind) ?? 0) + 1));
    return m;
  }, [tasks]);
  useEffect(() => {
    if (bgFloatSignal) setOpenKey(bgFloatSignal.taskKey);
  }, [bgFloatSignal]);

  return (
    <div
      style={{ display: 'inline-flex', alignItems: 'center', gap: Spacing.LG }}
    >
      {tasks.length > 0 && (
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: Spacing.MD,
          }}
        >
          {tasks.map((t, i) => (
            <span key={t.taskKey} style={{ position: 'relative' }}>
              <BgTaskIcon
                task={t}
                open={openKey === t.taskKey}
                onOpenChange={(open) => setOpenKey(open ? t.taskKey : null)}
                onLocate={onLocateBgTask}
                ownerTitle={
                  t.ownerTaskId ? ownerTitleById.get(t.ownerTaskId) : undefined
                }
              />
              {(kindCount.get(t.kind) ?? 0) > 1 && (
                <span
                  aria-hidden
                  style={{
                    position: 'absolute',
                    bottom: -Spacing.XS,
                    right: -Spacing.XS,
                    minWidth: Spacing.LG,
                    padding: `0 ${Spacing.XS / 2}px`,
                    borderRadius: Radius.DEFAULT,
                    fontSize: FontSize.CAPTION,
                    lineHeight: `${Spacing.LG}px`,
                    textAlign: 'center',
                    color: Colors.BG.PRIMARY,
                    background: Colors.INFO,
                  }}
                >
                  {tasks.slice(0, i).filter((x) => x.kind === t.kind).length +
                    1}
                </span>
              )}
            </span>
          ))}
        </div>
      )}
      <Button
        icon={<PlusOutlined />}
        onClick={onNewSession}
        size="small"
        type="primary"
      >
        新建会话
      </Button>
    </div>
  );
};

ChatToolbar.displayName = 'ChatToolbar';

export default ChatToolbar;
