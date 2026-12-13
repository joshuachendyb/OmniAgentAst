// 编辑历史: 2026-12-13 小欧 - SRP拆分新建: 侧栏模式状态与 sidebar-mode-change 监听自 AppLayout 原样迁入(逻辑零改动, 仅改导入路径) — 小欧-2026-12-13
import { useEffect, useState } from 'react';
import { getSidebarWidths, readSidebarMode } from './SidebarModeSwitcher';

/**
 * 侧栏宽窄模式 — 小欧-2026-12-13
 *
 * 初始值读 localStorage(readSidebarMode), 设置页切换时经 sidebar-mode-change 事件同步,
 * 并派生当前模式的宽度参数。自 AppLayout 拆出, 逻辑与注释原样保留(拆分规则: 只搬运不重写)。
 */
export function useSidebarMode() {
  // 2026-10-27 小欧 - 侧边栏模式(宽/窄菜单), 从 localStorage 读取
  const [sidebarMode, setSidebarMode] = useState<'wide' | 'narrow'>(
    readSidebarMode
  );
  // 2026-10-27 小欧 - 监听侧边栏模式变化事件(设置页切换时触发)
  useEffect(() => {
    const handler = (e: Event) => {
      const mode = (e as CustomEvent<{ mode: 'wide' | 'narrow' }>).detail.mode;
      setSidebarMode(mode);
    };
    window.addEventListener('sidebar-mode-change', handler);
    return () => window.removeEventListener('sidebar-mode-change', handler);
  }, []);
  // 2026-10-27 小欧 - 获取当前模式的宽度参数
  const sidebarWidths = getSidebarWidths(sidebarMode);
  return { sidebarMode, sidebarWidths };
}
