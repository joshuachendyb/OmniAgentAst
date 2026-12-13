// 编辑历史: 2026-12-13 小欧 - SRP拆分新建: 骨架屏门状态/初始化失败处理/挂载初始化自 AppLayout 原样迁入(逻辑零改动, 仅改导入路径); useApp 改在本 hook 内调用, appVersion 一并返回 — 小欧-2026-12-13
import { useEffect, useState, useCallback } from 'react';
import { useApp } from '../../contexts/AppContext';
import { handleError, ErrorType } from '@/services/error/handler';

// 2026-11-02 小欧 - 魔法数字收口: 初始化完成→骨架屏收起延迟(自 AppLayout 常量区随迁) — 小欧-2026-11-02
const SKELETON_SWITCH_DELAY_MS = 100; // 初始化完成→骨架屏收起延迟

/**
 * 壳层初始化与骨架屏门 — 小欧-2026-12-13
 *
 * 挂载即 initializeApp(); 初始化完成后延迟收起骨架屏, 初始化失败经 errorHandler
 * 统一处理(带重试回调)。自 AppLayout 拆出, 逻辑与注释原样保留(拆分规则: 只搬运不重写)。
 */
export function useLayoutInit() {
  // ⭐ 使用AppContext缓存API数据，避免重复调用
  const { initializeApp, isInitialized, initError, appVersion } = useApp();

  // 2026-11-02 小欧 - 版本号真源化: 取后端 /health 的 version(version.txt 首行), 由 AppContext 存且只进不退;
  //   探活失败不再连带把底条版本清成"—"(旧实现直读 healthStatus?.version) — 小欧-2026-11-02

  // 【新增】骨架屏显示状态
  const [skeletonState, setSkeletonState] = useState<{
    visible: boolean;
    error?: string;
  }>({ visible: true });

  // 【修正】骨架屏切换：监听isInitialized完成后延迟100ms切换
  // 或监听initError使用errorHandler统一处理错误
  useEffect(() => {
    // 初始化成功，延迟切换到实际内容
    if (isInitialized && skeletonState.visible && !initError) {
      const timer = setTimeout(() => {
        setSkeletonState({ visible: false });
      }, SKELETON_SWITCH_DELAY_MS);
      return () => clearTimeout(timer);
    }

    // 初始化失败，使用errorHandler统一处理错误
    if (initError && skeletonState.visible) {
      // 使用errorHandler统一错误处理中心显示错误提示+重试按钮
      handleError(
        {
          message: initError,
          error_type: ErrorType.LOAD_FAILED,
        },
        {
          source: 'manual',
          onRetry: () => handleSkeletonRetry(),
        }
      );
      // 不在骨架屏显示错误，由errorHandler统一处理
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isInitialized, skeletonState.visible, initError]);

  // 【新增】骨架屏重试函数 - 用于加载失败时重试
  const handleSkeletonRetry = useCallback(async () => {
    setSkeletonState({ visible: true, error: undefined });
    await initializeApp();
  }, [initializeApp]);

  // 页面加载时初始化 - 使用AppContext
  // 【2026-04-08修复】页面加载不调用服务检查，与会话加载无关
  useEffect(() => {
    initializeApp();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { skeletonVisible: skeletonState.visible, appVersion };
}
