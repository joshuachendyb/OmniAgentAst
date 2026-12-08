// 编辑历史: 2026-08-26 小欧 - 8.1 实施: 会话工具栏精简仅新建会话(4.3.1)
// 编辑历史: 2026-08-28 小欧 - ②B/b1: 去Space冗余+删zIndex100残留, gap统一
// 编辑历史: 2026-12-07 小欧 - 新建会话左侧逐条渲染后台任务图标(会话级过滤/空态不渲染/浮层互斥/定位信号), 不新增插槽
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
import { Spacing } from '@/utils/stepStyles';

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
}

const ChatToolbar: React.FC<ChatToolbarProps> = ({
  onNewSession,
  sessionId,
  bgFloatSignal,
  onLocateBgTask,
}) => {
  const activeTasks = useBgTasks();
  const terminalTasks = useTerminalTasks();
  const tasks = React.useMemo(
    () =>
      sessionId
        ? [...activeTasks, ...terminalTasks].filter(
            (t) => t.sessionId === sessionId
          )
        : [],
    [activeTasks, terminalTasks, sessionId]
  );

  const [openKey, setOpenKey] = useState<string | null>(null);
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
          {tasks.map((t) => (
            <BgTaskIcon
              key={t.taskKey}
              task={t}
              open={openKey === t.taskKey}
              onOpenChange={(open) => setOpenKey(open ? t.taskKey : null)}
              onLocate={onLocateBgTask}
            />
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
