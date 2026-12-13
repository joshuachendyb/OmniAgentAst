// 编辑历史: 2026-12-13 小欧 - SRP拆分新建: 移动端 Drawer/桌面端 Sider 双形态导航段自 AppLayout 原样迁入(结构/样式/注释零改动, 仅状态与回调改 props 注入), MOBILE_DRAWER_WIDTH/SIDER_SHADOW/SIDER_Z_INDEX 常量随迁 — 小欧-2026-12-13
import React from 'react';
import { Layout, Drawer } from 'antd';
import NavContent from './NavContent';

const { Sider } = Layout;

// 2026-11-02 小欧 - 魔法数字收口: 壳层专属值命名常量化(自 AppLayout 常量区随迁) — 小欧-2026-11-02
const MOBILE_DRAWER_WIDTH = 220; // 移动端抽屉宽
const SIDER_SHADOW = '2px 0 8px rgba(0,0,0,0.05)'; // 侧栏投影(向右)
const SIDER_Z_INDEX = 100; // 侧栏层级

interface LayoutSidebarProps {
  isMobile: boolean;
  collapsed: boolean;
  onCollapse: (collapsed: boolean) => void;
  drawerVisible: boolean;
  onCloseDrawer: () => void;
  sidebarMode: 'wide' | 'narrow';
  sidebarWidths: { expanded: number; collapsed: number };
  activeKey: string;
  currentSessionId: string | null;
  appVersion: string;
  onOpenShortcuts: () => void;
}

/**
 * 左侧导航双形态 — 小欧-2026-12-13 自 AppLayout 拆出
 *
 * 移动端走 Drawer 抽屉, 桌面端走 Sider(宽/窄两模式); 内容均为 NavContent,
 * 两形态 props 一致(移动端多一个关抽屉回调)。JSX 与注释自 AppLayout 原样迁入,
 * 状态与回调经 props 注入, 本组件不持有状态。
 */
export const LayoutSidebar: React.FC<LayoutSidebarProps> = ({
  isMobile,
  collapsed,
  onCollapse,
  drawerVisible,
  onCloseDrawer,
  sidebarMode,
  sidebarWidths,
  activeKey,
  currentSessionId,
  appVersion,
  onOpenShortcuts,
}) => {
  return (
    <>
      {/* 移动端：抽屉式导航 */}
      {isMobile ? (
        <Drawer
          placement="left"
          closable={false}
          onClose={onCloseDrawer}
          open={drawerVisible}
          width={MOBILE_DRAWER_WIDTH}
          styles={{ body: { padding: 0 } }}
        >
          <NavContent
            activeKey={activeKey}
            collapsed={collapsed}
            isMobile={isMobile}
            sidebarMode={sidebarMode}
            currentSessionId={currentSessionId}
            onOpenShortcuts={onOpenShortcuts}
            onCloseDrawer={onCloseDrawer}
            appVersion={appVersion}
          />
        </Drawer>
      ) : (
        /* 桌面端：左侧导航栏 - 前端小新代修改: 220px→180px */
        /* 2026-10-27 小欧 - 侧边栏宽度优化: 支持宽/窄菜单切换, 从 localStorage 读取 */
        <Sider
          width={sidebarWidths.expanded}
          collapsedWidth={sidebarWidths.collapsed}
          theme="light"
          collapsible
          collapsed={collapsed}
          onCollapse={onCollapse}
          style={{
            boxShadow: SIDER_SHADOW,
            zIndex: SIDER_Z_INDEX,
          }}
        >
          <NavContent
            activeKey={activeKey}
            collapsed={collapsed}
            isMobile={isMobile}
            sidebarMode={sidebarMode}
            currentSessionId={currentSessionId}
            onOpenShortcuts={onOpenShortcuts}
            appVersion={appVersion}
          />
        </Sider>
      )}
    </>
  );
};
