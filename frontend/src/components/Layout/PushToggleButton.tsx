// 2026-11-29 小欧 - 顶栏桌面通知: 总开关 + 三级分类设置(Popover)
//   2026-11-29 商量 - 三级标签改用户可读文案(任务完成/HITL授权确认/question问询);
//     面板间距/行高/字号收口到 spacing.ts + stepStyles.ts 语义档, 去裸数字。
//   2026-11-29 商量 - 铃铛颜色语义化: 开启=蓝实心(Colors.PRIMARY, 活跃醒目),
//     关闭=灰空心(Colors.TEXT.TERTIARY, 静默低调); 补原生 title 悬停提示当前状态。
//   2026-11-29 商量 - 三堂会审修正: 挂载拉取补失败兜底(防 unhandled rejection); 清理注释中的问题序号。
//   2026-12-21 小欧 - 审计整改: 失败不再只落 console, 用全局 message 给用户可见反馈;
//     关闭失败保持开启态(不谎报已关); 挂载与回前台时对账订阅(VAPID 轮换/后端丢行自愈)。 — 小欧-2026-12-21
//   2026-12-22 小欧 - 设置面板增提示音开关(与服务端 sound_enabled 同源); 三级开关/提示音统一为 { types, sound } 读写。
//   2026-12-22 小欧 - 设置读写收口: 合并同构的 changeTypes/changeSound 为 changeSettings, 统一 { types, sound } 事务。
import React, { useCallback, useEffect, useState } from 'react';
import { Button, Checkbox, Popover, Switch, Typography } from 'antd';
import { BellFilled, BellOutlined } from '@ant-design/icons';
import { COMMON_POPOVER } from '@/components/constants/commonPopoverSizes';
import { Gap, LineHeight } from '@/theme/spacing';
import { Colors, FontSize } from '@/utils/stepStyles';
// 瘦扁开关(40x18)与设置页同一规格, 样式收口在 theme/thinSwitch.css(.thin-switch 作用域)
import '@/theme/thinSwitch.css';
import {
  DEFAULT_PUSH_TYPES,
  disablePush,
  enablePush,
  getPushSettings,
  isPushEnabled,
  isPushSupported,
  PUSH_TYPES,
  reconcilePush,
  setPushSettings,
  type PushSettings,
  type PushType,
} from '@/features/chat/services/pushSubscribe';
import { getMessage } from '@/lib/antd/bridge';

const { Text } = Typography;
const TYPE_KEYS = Object.keys(PUSH_TYPES) as PushType[];

const PushToggleButton: React.FC = () => {
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [types, setTypes] = useState<PushType[]>(DEFAULT_PUSH_TYPES);
  const [sound, setSound] = useState(true);

  const applySettings = useCallback((s: PushSettings) => {
    setTypes(s.types);
    setSound(s.sound);
  }, []);

  // 挂载与回前台时对账: 订阅态以浏览器为准, 后端丢行/VAPID 轮换在此自愈。
  const refresh = useCallback(async () => {
    try {
      const enabled = await isPushEnabled();
      if (enabled) {
        await reconcilePush().catch((e) =>
          console.warn('[push] 订阅对账失败', e)
        );
      }
      setOn(enabled);
      applySettings(await getPushSettings());
    } catch (e) {
      console.warn('[push] 读取通知设置失败', e);
    }
  }, [applySettings]);

  useEffect(() => {
    void refresh();
    const onVisible = () => {
      if (document.visibilityState === 'visible') void refresh();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [refresh]);

  const toggleMain = async (checked: boolean) => {
    setBusy(true);
    try {
      if (checked) {
        if (!isPushSupported()) {
          getMessage().warning('当前浏览器不支持桌面通知');
          setOn(false);
          return;
        }
        const ok = await enablePush();
        setOn(ok);
        if (ok) applySettings(await getPushSettings());
        else if (Notification.permission === 'denied') {
          getMessage().warning('通知权限已被浏览器拒绝, 请在站点设置中允许');
        } else {
          getMessage().warning('未授予通知权限, 桌面通知保持关闭');
        }
      } else {
        await disablePush();
        setOn(false);
      }
    } catch (e) {
      // 关闭失败时本地订阅仍在(仍会收到推送), 必须保持开启态, 不能谎报已关。
      getMessage().error(e instanceof Error ? e.message : '切换桌面通知失败');
      setOn(await isPushEnabled().catch(() => false));
    } finally {
      setBusy(false);
    }
  };

  const changeSettings = async (next: PushSettings) => {
    const prev = { types, sound };
    applySettings(next);
    try {
      applySettings(await setPushSettings(next));
    } catch (e) {
      applySettings(prev);
      getMessage().error(e instanceof Error ? e.message : '保存通知设置失败');
    }
  };

  const panel = (
    // 间距/行高/字号一律取语义档(spacing.ts + stepStyles.ts), 不写裸数字;
    //   宽度按最长标签(操作授权HITL确认通知)一行为准, 避免折行。
    <div
      className="thin-switch"
      style={{
        width: COMMON_POPOVER.PUSH_TOGGLE_W,
        display: 'flex',
        flexDirection: 'column',
        gap: Gap.SECTION,
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: Gap.INLINE,
        }}
      >
        <Text strong>桌面通知</Text>
        <Switch
          checked={on}
          loading={busy}
          onChange={(v) => void toggleMain(v)}
        />
      </div>
      <Text
        type="secondary"
        style={{ fontSize: FontSize.SMALL, lineHeight: LineHeight.BODY }}
      >
        关闭后离开页面也收不到任何通知
      </Text>
      <div style={{ display: 'flex', flexDirection: 'column', gap: Gap.STACK }}>
        {TYPE_KEYS.map((k) => (
          <Checkbox
            key={k}
            disabled={!on}
            checked={types.includes(k)}
            onChange={(e) =>
              void changeSettings({
                types: e.target.checked
                  ? [...types, k]
                  : types.filter((t) => t !== k),
                sound,
              })
            }
          >
            {PUSH_TYPES[k]}
          </Checkbox>
        ))}
      </div>
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: Gap.INLINE,
        }}
      >
        <Text type="secondary" style={{ fontSize: FontSize.SMALL }}>
          通知提示音
        </Text>
        <Switch
          size="small"
          checked={sound}
          disabled={!on}
          onChange={(v) => void changeSettings({ types, sound: v })}
        />
      </div>
    </div>
  );

  return (
    <Popover content={panel} title="通知设置" trigger="click">
      <Button
        type="text"
        size="small"
        title={on ? '桌面通知已开启' : '桌面通知已关闭'}
        icon={
          on ? (
            <BellFilled style={{ color: Colors.PRIMARY }} />
          ) : (
            <BellOutlined style={{ color: Colors.TEXT.TERTIARY }} />
          )
        }
        aria-label="桌面通知设置"
      />
    </Popover>
  );
};

export { PushToggleButton };
