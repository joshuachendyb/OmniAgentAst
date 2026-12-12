// 编辑历史: 2026-08-26 小欧 - 8.1 实施: 会话工具栏精简仅新建会话(4.3.1)
// 编辑历史: 2026-08-28 小欧 - ②B/b1: 去Space冗余+删zIndex100残留, gap统一
// 编辑历史: 2026-12-07 小欧 - 新建会话左侧逐条渲染后台任务图标(会话级过滤/空态不渲染/浮层互斥/定位信号), 不新增插槽
// 编辑历史: 2026-12-11 小许 - UI 审查整改: 同 kind 多图标加序号角标; 发起任务显示任务名(ownerTasks 解析); 图标区超量横向滚动防挤走主按钮 - 小许-2026-12-11
// 编辑历史: 2026-12-11 小许 - 序号角标由右上移右下: 图标改 24 满格去内边距后, 右上与状态角标(完成/失败/失联)重叠 - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - 图标区取消横向滚动与半屏限宽, 就近挨排(北京老陈令: 几个图标直接排列, 不加滚动) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 图标区改不设上限横向滚动(北京老陈定案: 超宽滚动、新建会话按钮不被挤走; 内边距留角标/脉冲空间防纵向裁切) — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 图标区改为向左填满: 工具栏占满可用宽, 图标自左向右排满再横向滚动, 新建会话按钮固定不缩 — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - 方向纠正(北京老陈令): 图标锚定新建会话按钮左侧向左填充(首图标 marginLeft:auto 贴靠按钮, 超宽左滚), 非从左边起排 — 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改取二: 同 kind 序号改一趟遍历预计算(原逐图标 slice+filter 为 O(n²)) — 小欧-2026-12-12
// 编辑历史: 2026-12-13 小欧 - 图标上下不居中根治(北京老陈令): 包图标 span 加 display:flex+alignItems:center, 让 PillShell 脱离行盒基线排布(inline-flex 按基线坐进父行盒, svg descent 使图标偏上)改走 flex 居中; 历次改内层 svg 不治本 — 小欧-2026-12-13
// 编辑历史: 2026-12-13 小欧 - 新建会话按钮钉死最右(北京老陈令: 图标只准在按钮左侧向左生长, 按钮必须最右侧纹丝不动): 按钮加 marginLeft:auto 自身靠右, 不再借图标区 flex:1 顶着(无任务时图标区不渲染按钮即漂左) — 小欧-2026-12-13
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
  // 同 kind 总数与逐条序号一趟遍历产出(原每图标 slice+filter 为 O(n²)) — 小欧 2026-12-12
  const { kindCount, serialByKey } = React.useMemo(() => {
    const kindCount = new Map<string, number>();
    const serialByKey = new Map<string, number>();
    tasks.forEach((t) => {
      const n = (kindCount.get(t.kind) ?? 0) + 1;
      kindCount.set(t.kind, n);
      serialByKey.set(t.taskKey, n);
    });
    return { kindCount, serialByKey };
  }, [tasks]);
  useEffect(() => {
    if (bgFloatSignal) setOpenKey(bgFloatSignal.taskKey);
  }, [bgFloatSignal]);

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: Spacing.LG,
        flex: 1,
        minWidth: 0,
        width: '100%',
      }}
    >
      {tasks.length > 0 && (
        <div
          className="panel-scroll"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: Spacing.MD,
            overflowX: 'auto',
            overflowY: 'hidden',
            flex: 1,
            minWidth: 0,
            padding: `${Spacing.SM}px ${Spacing.XS}px`,
          }}
        >
          {tasks.map((t, i) => (
            <span
              key={t.taskKey}
              style={{
                position: 'relative',
                flexShrink: 0,
                // 2026-12-13 小欧 - display:flex 让 PillShell 脱离行盒基线排布改走 alignItems:center 居中 (根因: PillShell inline-flex 按基线进父行盒, svg descent 使图标视觉偏上; 历次改内层无效 — 北京老陈令) — 小欧-2026-12-13
                display: 'flex',
                alignItems: 'center',
                // 首图标自动左距: 图标群贴靠右侧新建会话按钮向左填充; 超宽时自动边距归零、横向滚动不丢左侧图标 — 小欧 2026-12-12
                marginLeft: i === 0 ? 'auto' : undefined,
              }}
            >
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
                  {serialByKey.get(t.taskKey)}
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
        style={{
          flexShrink: 0,
          // 2026-12-13 小欧 - marginLeft:auto 钉死本按钮最右(北京老陈令: 新建会话必须最右侧不能动, 图标只准在其左侧向左生长): 无任务时图标区不渲染本声明独力推右; 有任务时 auto 被图标区 flex:1 吸收无叠加 — 小欧-2026-12-13
          marginLeft: 'auto',
        }}
      >
        新建会话
      </Button>
    </div>
  );
};

ChatToolbar.displayName = 'ChatToolbar';

export default ChatToolbar;
