// 编辑历史: 2026-11-30 小欧 - 新建: 记忆管理页入口(/memory); 控件刻度复用 pageControlTokens(density),
//   与设置页/文件页同一口径, 不另写控件规格。
// 编辑历史: 2026-12-21 小欧 - 补登近10天变更条目: 记忆页浮层尺寸归拢波及(值零变化, 12-19), 仅补登历史条目, 行为不变 — 小欧-2026-12-21

import React from 'react';
import { ConfigProvider } from 'antd';
import type { ThemeConfig } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import { MemoryAdminPage } from '@/features/memory/components/MemoryAdminPage';
import { useAppearancePrefs } from '@/hooks/useAppearancePrefs';
import { pageControlTokens } from '@/theme/controlScale';
import type { AppearanceDensity } from '@/constants/appearancePrefs';
import { Spacing } from '@/utils/stepStyles';

const pageTheme = (density: AppearanceDensity): ThemeConfig => ({
  token: pageControlTokens(density),
});

const PAGE_THEME_CACHE: Record<AppearanceDensity, ThemeConfig> = {
  comfortable: pageTheme('comfortable'),
  compact: pageTheme('compact'),
};

const MemoryPage: React.FC = () => {
  const { density } = useAppearancePrefs();
  return (
    <ConfigProvider locale={zhCN} theme={PAGE_THEME_CACHE[density]}>
      <div
        className="panel-scroll"
        style={{
          padding: Spacing.MD,
          height: '100%',
          boxSizing: 'border-box',
          overflow: 'auto',
        }}
      >
        <MemoryAdminPage />
      </div>
    </ConfigProvider>
  );
};

export default MemoryPage;
