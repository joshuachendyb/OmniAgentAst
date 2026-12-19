// 编辑历史: 2026-08-28 小欧 - 合并antdApp.ts+antdAppBridge.tsx为单一bridge模块, 桥接antd<App>上下文的message/notification实例单例
// 编辑历史: 2026-12-19 小欧 - 静态回落 message 实例补全局同屏规则: 模块加载时单次 message.config({maxCount:3})(与 main.tsx 的 AntdApp message 配置同数, 上下文未就绪走静态回落时同屏不失控) — 小欧-2026-12-19
import React, { useEffect } from 'react';
import {
  App,
  message as staticMessage,
  notification as staticNotification,
} from 'antd';

import { Size } from '@/utils/stepStyles';

// 全局同屏数只配一次(模块级单次执行): 静态回落与上下文实例同口径, 不在此处重复调用
// top 必须走 message 配置: holder 的 top 是 antd 内联样式, CSS 覆盖无效; 值取 Size.TOAST_TOP 单源
staticMessage.config({ top: Size.TOAST_TOP, maxCount: 3 });

type AppInstances = ReturnType<typeof App.useApp>;
type MessageInstance = AppInstances['message'];
type NotificationInstance = AppInstances['notification'];

let messageInstance: MessageInstance | null = null;
let notificationInstance: NotificationInstance | null = null;

export const setAntdInstances = (instances: AppInstances): void => {
  messageInstance = instances.message;
  notificationInstance = instances.notification;
};

export const getMessage = (): MessageInstance =>
  messageInstance ?? staticMessage;
export const getNotification = (): NotificationInstance =>
  notificationInstance ?? staticNotification;

export const AntdAppBridge: React.FC = () => {
  const instances = App.useApp();
  useEffect(() => {
    setAntdInstances(instances);
  }, [instances]);
  return null;
};
