// 编辑历史: 2026-12-13 小欧 - SRP拆分新建: 顶栏 Header 整段 JSX 自 AppLayout 原样迁入(结构/样式/注释零改动, 仅导航回调改 props 注入: onOpenDrawer/onOpenHitlSession), HEADER_GAP/HEADER_SHADOW/HEADER_Z_INDEX/MENU_BUTTON_FONT_SIZE 常量随迁 — 小欧-2026-12-13
// 编辑历史: 2026-12-22 小欧 - 新增会话完成角标 SessionCompletionPill; 角标口径统一: hitlCurrentSessionId→currentSessionId、onOpenHitlSession→onOpenSession(HITL 与完成共用前台会话与跳转) — 小欧-2026-12-22
import React from 'react';
import { Layout, Avatar, Button } from 'antd';
import { DesktopOutlined, MenuOutlined } from '@ant-design/icons';
import { GlobalModelSelect } from './GlobalModelSelect';
import { ConfigStatusPill } from './ConfigStatusPill';
import { ServiceStatusPill } from './ServiceStatusPill';
import { StreamStatusPill } from './StreamStatusPill';
import { TitleStreamIcon } from './TitleStreamIcon';
import { HeaderWaitClock } from './HeaderWaitClock';
import type { PulseSubject } from '@/features/chat/streams/chatStreamStore';
import { HitlPendingPill } from './HitlPendingPill';
import { SessionCompletionPill } from './SessionCompletionPill';
import { PushToggleButton } from './PushToggleButton';
import { SidebarModeSwitcher } from './SidebarModeSwitcher';
import { Colors, FontSize, Spacing, Size } from '../../utils/stepStyles';

const { Header } = Layout;

// 2026-11-02 小欧 - 魔法数字收口: 壳层专属值命名常量化(自 AppLayout 常量区随迁) — 小欧-2026-11-02
const HEADER_GAP = 24; // 顶栏左组元素间距
const HEADER_SHADOW = '0 2px 8px rgba(0,0,0,0.05)'; // 顶栏投影
const HEADER_Z_INDEX = 99; // 顶栏层级
const MENU_BUTTON_FONT_SIZE = 20; // 移动端菜单按钮图标字号

interface LayoutHeaderProps {
  isMobile: boolean;
  pulseSubject: PulseSubject;
  /** 顶栏角标当前会话口径(会话页在眼前才传其 id, 否则 null) — 由壳层解析后注入, HITL/完成角标共用 */
  currentSessionId: string | null;
  onOpenDrawer: () => void;
  /** 角标点击跳转: 打开对应会话(HITL/完成角标共用) */
  onOpenSession: (sessionId: string) => void;
}

/**
 * 顶部 Header — 小欧-2026-12-13 自 AppLayout 拆出
 *
 * 左组(移动端菜单按钮/流状态圈圈/品牌字/等待钟面) + 右组(模型选择/三粒状态胶囊/
 * HITL 角标/推送开关/侧栏模式切换/头像)。JSX 与注释自 AppLayout 原样迁入,
 * 导航动作经 props 回调注入, 本组件不碰 Router。
 */
export const LayoutHeader: React.FC<LayoutHeaderProps> = ({
  isMobile,
  pulseSubject,
  currentSessionId,
  onOpenDrawer,
  onOpenSession,
}) => {
  return (
    <Header
      style={{
        height: Size.HEADER_HEIGHT,
        // 2026-09-21 小强 - 令牌零视觉差：#fff=Colors.BG.PRIMARY
        background: Colors.BG.PRIMARY,
        boxShadow: HEADER_SHADOW,
        // 2026-11-02 小欧 - 收口: 16=Spacing.XL, 20=Spacing.XXL(零视差) — 小欧-2026-11-02
        padding: isMobile ? `0 ${Spacing.XL}px` : `0 ${Spacing.XXL}px`,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        zIndex: HEADER_Z_INDEX,
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: HEADER_GAP,
        }}
      >
        {/* 移动端菜单按钮 - 前端小新代修改: 增大按钮尺寸，添加tooltip */}
        {isMobile && (
          <Button
            type="text"
            icon={<MenuOutlined />}
            onClick={onOpenDrawer}
            title="打开导航菜单"
            style={{
              fontSize: MENU_BUTTON_FONT_SIZE,
              // 2026-11-02 小欧 - 收口: 8=Spacing.MD, 12=Spacing.LG(零视差) — 小欧-2026-11-02
              padding: `${Spacing.MD}px ${Spacing.LG}px`,
            }}
          />
        )}
        {/* 2026-09-08 小欧 - 标题图标化(北京老陈令): "对话与任务"文字换D三色弧段loader(蓝绿橙),
            与对比页 title-icon-compare.html 的 D 三色版一致, 1s逆时针常转; Tooltip 保留原标题, 无障碍 — 小欧-2026-09-08
            2026-09-15 小欧 - 内联SVG抽离至 AnimatedIcons/TitleSpinIcon — 小欧-2026-09-15
            2026-11-03 06:40:41 小欧 - 换 TitleStreamIcon 联动流状态: 转速=节奏(停/快/慢), 文案与颜色仍归流胶囊 — 小欧-2026-11-03 */}
        {/* 2026-10-21 小杨 - 双 tooltip 收敛：原生 title 即可 */}
        <span title="事项对话">
          <TitleStreamIcon subject={pulseSubject} />
        </span>
        {/* 2026-09-15 小欧 - 品牌文字移此(北京老陈令): 左侧文字Logo挪到动画圈圈之后, 字号/粗细/色与左侧一致 — 小欧-2026-09-15 */}
        <span className="brand-title-text" aria-label="OmniAgentAst">
          OmniAgentAst.
        </span>
        {/* 2026-11-03 小欧 - 顶栏等待钟面: 紧随品牌字之后, 不插进三粒胶囊节奏; 平时零占宽 — 小欧-2026-11-03 */}
        <HeaderWaitClock subject={pulseSubject} />
      </div>

      {/* 右侧操作区 */}
      {/* 2026-09-21 小强 - 令牌零视觉差：gap 12=Spacing.LG */}
      <div style={{ display: 'flex', alignItems: 'center', gap: Spacing.LG }}>
        {/* 模型选择下拉框 - 2026-11-02 小欧 SRP拆分: 领域逻辑迁GlobalModelSelect, 壳层只留插槽 — 小欧-2026-11-02 */}
        <GlobalModelSelect />
        {/* 模型配置状态胶囊 - 2026-11-02 小欧 重设计: 五步校验三级分级(绿就绪/黄预警/红错误)语义=可发消息与否, 自动检测+点击重检(config.yaml完整性+凭证预警, 非LLM连通/非后端存活), 替代旧"检查服务"按钮+三态弹窗死链 — 小欧-2026-11-02 */}
        <ConfigStatusPill />
        {/* 后端服务状态胶囊 - 2026-11-02 小欧 新建(北京老陈令): 与配置胶囊分立, 只答"后端能不能应答"/health三态(绿正常/黄缓慢或降级/红离线), Tooltip全量常显地址/PID/耗时 — 小欧-2026-11-02 */}
        <ServiceStatusPill />
        {/* SSE 流状态小灯 - 2026-11-02 小欧 新建: 与服务胶囊正交, 只答"当前这条流活没活/心跳新不新", 只读 store 不发请求 — 小欧-2026-11-02 */}
        <StreamStatusPill subject={pulseSubject} />
        {/* 2026-11-24 商量 - HITL 待处理项角标: 用户不在发起确认的那个会话时也能知道"有活要干",
            点击直达该会话; 无待处理项时不渲染(不占位)。弹窗详情仍由会话页内容流提供。 */}
        <HitlPendingPill
          currentSessionId={currentSessionId}
          onOpen={(item) => {
            if (item.session_id) onOpenSession(item.session_id);
          }}
        />
        {/* 2026-12-22 小欧 - 别的会话已结束角标: 打开会话即清除; 与 HITL 分立(看过即读 vs 需处理) */}
        <SessionCompletionPill
          currentSessionId={currentSessionId}
          onOpen={onOpenSession}
        />
        {/* 2026-11-29 小欧 - 桌面通知开关(离开页面也能收到终态/待处理) — 小欧-2026-11-29 */}
        <PushToggleButton />
        {/* 2026-10-27 小欧 - 菜单宽度切换(宽/窄菜单, 漂亮的视觉设计) */}
        <SidebarModeSwitcher />
        <Avatar size="small" icon={<DesktopOutlined />} />
        {/* 2026-09-21 小强 - 令牌零视觉差：fontSize 14=FontSize.PRIMARY；2026-11-02 小欧 #666→TEXT.MUTED令牌收口 — 小欧-2026-11-02 */}
        <span style={{ color: Colors.TEXT.MUTED, fontSize: FontSize.PRIMARY }}>
          用户
        </span>
      </div>
    </Header>
  );
};
