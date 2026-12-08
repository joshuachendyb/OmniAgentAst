// 编辑历史: 2026-12-07 小欧 - 新建: 页面层「打开后台任务浮层」回调分发, 避免逐层 prop 透传。
/**
 * BgFloatContext - 页面层打开后台任务浮层的回调分发
 *
 * ChatPage 用状态持有定位信号, 用本 Provider 把打开回调注入子树;
 * 工具行消费它打开对应浮层, 避免逐层 prop 透传。无 Provider 时返回空操作, 隔离渲染安全。
 *
 * @author 小欧
 * @date 2026-12-07
 */
import React, { createContext, useContext } from 'react';

export type OpenBgFloat = (taskKey: string) => void;

const BgFloatContext = createContext<OpenBgFloat | null>(null);

interface BgFloatProviderProps {
  onOpen: OpenBgFloat;
  children: React.ReactNode;
}

export const BgFloatProvider: React.FC<BgFloatProviderProps> = ({
  onOpen,
  children,
}) => (
  <BgFloatContext.Provider value={onOpen}>{children}</BgFloatContext.Provider>
);

export function useBgFloat(): OpenBgFloat {
  return useContext(BgFloatContext) ?? (() => undefined);
}
