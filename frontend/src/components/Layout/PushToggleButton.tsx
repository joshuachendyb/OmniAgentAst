// 2026-11-29 小欧 - 顶栏桌面通知: 总开关 + 三级分类设置(Popover)
//   2026-11-29 商量 - 三级标签改用户可读文案(任务完成/HITL授权确认/question问询);
//     面板间距/行高/字号收口到 spacing.ts + stepStyles.ts 语义档, 去裸数字。
//   2026-11-29 商量 - 铃铛颜色语义化: 开启=蓝实心(Colors.PRIMARY, 活跃醒目),
//     关闭=灰空心(Colors.TEXT.TERTIARY, 静默低调); 补原生 title 悬停提示当前状态。
//   2026-11-29 商量 - 三堂会审修正: 挂载拉取补失败兜底(防 unhandled rejection); 清理注释中的问题序号。
import React, { useEffect, useState } from 'react';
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

  // 挂载时以后端为准回填: 三级开关的权威在订阅表。
  //   拉取失败时安静回落到默认(关闭态 + 全量分类), 不让异常逃逸成 unhandled rejection。
  useEffect(() => {
    void Promise.all([isPushEnabled(), getPushSettings()]).then(
      ([enabled, saved]) => {
        setOn(enabled);
        setTypes(saved);
      },
      (e) => console.warn('[push] 读取通知设置失败', e)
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
      // enablePush 失败(取公钥/订阅/落库)不逃逸成 unhandled rejection;
      //   安静降级(与 SW 注册同哲学), 开关保持关闭, 用户可重试。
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
