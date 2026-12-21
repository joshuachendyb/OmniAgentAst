/**
 * 应用入口组件 - App.tsx
 *
 * 功能：应用根组件，整合Layout布局和路由
 *
 * 优化：路由懒加载 - 减少首屏 bundle 大小
 *
 * @author 小新
 * @version 3.2.0
 * @since 2026-02-17
 * @update 2026-02-18 集成React Router，支持多页面路由 - by 小新
 * @update 2026-04-12 添加路由懒加载 - by 小强
 * @update 2026-06-09 删除未使用的SecurityProvider - by 小沈
 */
// 编辑历史: 2026-08-28 小欧 - 挂载AntdAppBridge桥接antd<App>上下文message/notification实例 - 小欧-2026-08-28
// 编辑历史: 2026-09-09 小欧 - 根挂 ErrorBoundary 包住 RouterContent: 渲染期异常(含 dev HMR hook 变更崩溃)
//   从整页白屏降级为 Result 提示 + 一键刷新 — 小欧-2026-09-09
// 编辑历史: 2026-09-21 小欧 - 旧设置页(pages/Settings=settings1版)整体退休: 移除 /settings 路由与懒加载, 唯一入口为 /settings2(settings2版)
// 编辑历史: 2026-09-26 小欧 - 实施: 引入登录页（访问口令输入）
// 编辑历史: 2026-09-26 小欧 - 实施: 新增 /login 路由（输入访问口令）。
// 编辑历史: 2026-10-21 小杨 - 新增 /files 路由（文件管理页，懒加载；必须排在 path="*" 兜底之前）— 小杨-2026-10-21
// 编辑历史: 2026-11-30 小欧 - 新增 /memory 路由（记忆管理页，懒加载；置于 path="*" 之前）— 小欧-2026-11-30
// 编辑历史: 2026-12-21 小欧 - 补登近10天变更条目: 壳层拆分波及(顶栏/侧栏/初始化骨架迁出, 12-13), 仅补登历史条目, 行为不变 — 小欧-2026-12-21

import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Routes, Route, useLocation } from 'react-router-dom';
// 2026-12-13 小欧 - AppLayout 改具名导出(组件禁默认导出) — 小欧-2026-12-13
import { AppLayout } from './components/Layout';
// 2026-09-30 小欧 [63]7.x - 引入 readStoredSessionId: 菜单「对话任务」回跳当前会话的 storage 读出口 — 小欧-2026-09-30
import { readStoredSessionId } from './utils/sessionStorage';
import ChatPage from './pages/ChatPage';
import { AppProvider } from './contexts/AppContext';
import { AntdAppBridge } from './lib/antd/bridge';
// 2026-09-09 小欧: 应用级错误边界(渲染异常白屏兜底)
import { ErrorBoundary } from './components/ErrorBoundary';
import LoginPage from './pages/LoginPage';

// 路由懒加载 - 减少首屏 bundle 大小
const HistoryPage = lazy(() => import('./pages/History'));
const Settings2 = lazy(() => import('./pages/Settings2')); // 2026-09-20 小强 - 设置2版（6 Tab + 模型管理）
// 2026-10-21 小杨 - 文件管理页（项目根目录浏览 + 文本查看）
const FilesPage = lazy(() => import('./pages/Files'));
// 2026-11-30 小欧 - 记忆管理页（候选队列/条目浏览/反馈回写），路由 /memory
const MemoryPage = lazy(() => import('./pages/Memory'));

// 懒加载加载中组件
const LazyLoadingFallback: React.FC = () => (
  <div
    style={{
      display: 'flex',
      justifyContent: 'center',
      alignItems: 'center',
      height: '100vh',
      color: '#999',
      fontSize: '14px',
    }}
  >
    加载中...
  </div>
);

/**
 * 路由内容组件
 *
 * 功能：根据当前路由渲染不同页面，并传递activeKey给Layout
 * 优化：使用 Suspense 包装懒加载路由
 *
 * @author 小新
 */
const RouterContent: React.FC = () => {
  const location = useLocation();

  //   登录页**不进 AppLayout**（无侧边栏/顶栏），避免未鉴权用户看到界面骨架。
  //   逻辑: 未登录访问任意页 → 401 拦截器跳 /login；已登录正常进入。
  // @update 2026-09-26 设计稿: 新增 /login 路由 — by 小欧
  if (location.pathname === '/login') {
    return <LoginPage />;
  }

  // 2026-09-30 小欧 [63]7.x - 实施: 解析「当前会话」id 供左侧菜单「对话任务」显式回跳
  //   病根: 菜单原为 navigate('/') 不带 session_id,会话归属隐式依赖 sessionStorage 缓存,
  //   缓存缺失/降级时静默漂到"最近会话"。本处 URL 优先(会话页权威)、sessionStorage 回落
  //   (离开会话页后 /history 等场景 URL 已无 session_id),两者皆无则 null → 菜单保持原 '/' 行为。
  //   URL 职责留在唯一持有 location 的 RouterContent,不外泄给纯壳 AppLayout。 — 小欧-2026-09-30
  const currentSessionId =
    new URLSearchParams(location.search).get('session_id') ??
    readStoredSessionId();

  return (
    <AppLayout
      activeKey={location.pathname}
      currentSessionId={currentSessionId}
    >
      <Suspense fallback={<LazyLoadingFallback />}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<ChatPage />} />
          <Route path="/history" element={<HistoryPage />} />
          {/* 2026-10-21 小杨 - /files 路由
              ⚠ 必须放在 path="*" 兜底之前 —— 否则被 "*" 吞掉，点菜单回首页 */}
          <Route path="/files" element={<FilesPage />} />
          <Route path="/settings2" element={<Settings2 />} />
          {/* 2026-11-30 小欧 - /memory 记忆管理页：候选确认与条目治理，须在 path="*" 之前 */}
          <Route path="/memory" element={<MemoryPage />} />
          {/* 默认重定向到首页 */}
          <Route path="*" element={<ChatPage />} />
        </Routes>
      </Suspense>
    </AppLayout>
  );
};

/**
 * 应用主组件
 *
 * 变更记录：
 * - v3.2.0 (2026-06-09 by 小沈): 删除未使用的SecurityProvider
 * - v3.0.0 (2026-02-18 by 小新): 集成React Router，支持多页面路由
 * - v2.0.0 (2026-02-17 by 小新): 重构为左右分栏布局，使用AppLayout组件
 * - v1.0.0: 初始版本，单栏布局
 */
const App: React.FC = () => {
  return (
    <BrowserRouter unstable_useTransitions={false}>
      <AppProvider>
        <AntdAppBridge />
        <ErrorBoundary>
          <RouterContent />
        </ErrorBoundary>
      </AppProvider>
    </BrowserRouter>
  );
};

export default App;
