// 2026-11-29 小欧 - 顶栏桌面通知: 总开关 + 三级分类设置(Popover)
import React, { useEffect, useState } from 'react';
import { Button, Checkbox, Popover, Switch, Typography } from 'antd';
import { BellFilled, BellOutlined } from '@ant-design/icons';
import {
  DEFAULT_PUSH_TYPES,
  disablePush,
  enablePush,
  getPushSettings,
  isPushEnabled,
  PUSH_TYPES,
  setPushSettings,
  type PushType,
} from '@/features/chat/services/pushSubscribe';

const { Text } = Typography;
const TYPE_KEYS = Object.keys(PUSH_TYPES) as PushType[];

const PushToggleButton: React.FC = () => {
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [types, setTypes] = useState<PushType[]>(DEFAULT_PUSH_TYPES);

  // 挂载时以后端为准回填: 三级开关的权威在订阅表
  useEffect(() => {
    void Promise.all([isPushEnabled(), getPushSettings()]).then(
      ([enabled, saved]) => {
        setOn(enabled);
        setTypes(saved);
      }
    );
  }, []);

  const toggleMain = async (checked: boolean) => {
    setBusy(true);
    try {
      if (checked) {
        const ok = await enablePush();
        setOn(ok);
        if (ok) setTypes(await getPushSettings());
      } else {
        await disablePush();
        setOn(false);
      }
    } catch (e) {
      // B2 修复: enablePush 失败(取公钥/订阅/落库)不再逃逸成 unhandled rejection;
      //   安静降级(与 registerSW 同哲学), 开关保持关闭, 用户可重试
      console.warn('[push] 切换桌面通知失败', e);
      setOn(false);
    } finally {
      setBusy(false);
    }
  };

  const changeTypes = async (next: PushType[]) => {
    const prev = types;
    setTypes(next);
    try {
      setTypes(await setPushSettings(next));
    } catch {
      setTypes(prev);
    }
  };

  const panel = (
    <div
      style={{ width: 220, display: 'flex', flexDirection: 'column', gap: 10 }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        <Text strong>桌面通知</Text>
        <Switch
          checked={on}
          loading={busy}
          onChange={(v) => void toggleMain(v)}
        />
      </div>
      <Text type="secondary" style={{ fontSize: 12 }}>
        关闭后离开页面也收不到任何通知
      </Text>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {TYPE_KEYS.map((k) => (
          <Checkbox
            key={k}
            disabled={!on}
            checked={types.includes(k)}
            onChange={(e) =>
              void changeTypes(
                e.target.checked ? [...types, k] : types.filter((t) => t !== k)
              )
            }
          >
            {PUSH_TYPES[k]}
          </Checkbox>
        ))}
      </div>
    </div>
  );

  return (
    <Popover content={panel} title="通知设置" trigger="click">
      <Button
        type="text"
        size="small"
        icon={on ? <BellFilled /> : <BellOutlined />}
        aria-label="桌面通知设置"
      />
    </Popover>
  );
};

export { PushToggleButton };
