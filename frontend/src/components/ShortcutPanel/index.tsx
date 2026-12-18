/**
 * ShortcutPanel组件 - 快捷指令面板
 *
 * 功能：提供常用快捷指令的快速访问
 *
 * @author 小新
 * @version 1.0.0
 * @since 2026-02-21
 */

// 编辑历史: 2026-09-21 小欧 - v4.20 旧设置页退休: 快捷指令 /settings → /settings2（设置2版唯一入口，行内注释在 shortcuts 列表）
// 编辑历史: 2026-12-13 小欧 - 删 /clear /help 假条目(执行层为空操作, 显示即误导); 改具名导出(组件禁默认导出) — 小欧-2026-12-13

import React from 'react';
import { Modal, List, Tag, Button } from 'antd';
import { ThunderboltOutlined } from '@ant-design/icons';
import { COMMON_POPOVER } from '@/components/constants/commonPopoverSizes';

interface ShortcutPanelProps {
  visible: boolean;
  onClose: () => void;
  onExecute: (command: string) => void;
}

interface Shortcut {
  command: string;
  description: string;
  category: string;
}

const shortcuts: Shortcut[] = [
  { command: '/history', description: '查看历史记录', category: '会话' },
  { command: '/settings2', description: '打开设置页面', category: '系统' }, // 2026-09-21 小欧 - 旧设置页整体退休, /settings → /settings2
];

export const ShortcutPanel: React.FC<ShortcutPanelProps> = ({
  visible,
  onClose,
  onExecute,
}) => {
  return (
    <Modal
      title={
        <>
          <ThunderboltOutlined /> 快捷指令
        </>
      }
      open={visible}
      onCancel={onClose}
      footer={null}
      width={COMMON_POPOVER.SHORTCUT_PANEL_W}
    >
      <List
        dataSource={shortcuts}
        renderItem={(item) => (
          <List.Item
            actions={[
              <Button
                key="execute"
                type="primary"
                size="small"
                onClick={() => {
                  onExecute(item.command);
                  onClose();
                }}
              >
                执行
              </Button>,
            ]}
          >
            <List.Item.Meta
              avatar={<Tag color="blue">{item.category}</Tag>}
              title={<code>{item.command}</code>}
              description={item.description}
            />
          </List.Item>
        )}
      />
    </Modal>
  );
};
