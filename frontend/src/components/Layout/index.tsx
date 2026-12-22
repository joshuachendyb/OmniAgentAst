// 编辑历史: 2026-02-17 小新 - 创建Layout组件(左右分栏+响应式)
// 编辑历史: 2026-02-18 小新 - 添加移动端响应式支持
// 编辑历史: 2026-08-22 小欧 - model结构化归一: updateConfig改传ai_model_ref结构; serviceStatus的provider/model读取点改经status.model_ref派生
// 编辑历史: 2026-08-27 小欧 - serviceStatus.success→valid字段名对齐后端返回
// 编辑历史: 2026-08-27 小欧 - 删_sessionCount死状态/refreshModelList透传/unreadCount死值; 精简console.log; Option上移; 更正Header高度注释
// 编辑历史: 2026-08-27 小欧 - #1890ff→#1677ff(头像背景/标题); 删5处console.log调试语句
// 编辑历史: 2026-08-28 老杨 - 引用比较改为深比较关键字段valid/status，避免每次新对象即true
// 编辑历史: 2026-09-01 小欧 - prettier格式统一: 修复注释行尾多余空白, 防止格式再次出错
// 编辑历史: 2026-09-08 小欧 - 删顶部模型状态指示Tag(北京老陈令): 右侧已有独立模型Select+检查按钮, 左侧Tag功能完全冗余, 删除更简洁 — 小欧-2026-09-08
// 编辑历史: 2026-09-08 小欧 - 删左侧Logo区Avatar(北京老陈令): 顶部仅保留文字标识"OmniAgentAst.", 更简洁 — 小欧-2026-09-08
// 编辑历史: 2026-09-08 小欧 - 标题图标化(北京老陈令): 顶部"对话与任务"文字换D三色弧段loader(蓝绿橙, 与 title-icon-compare.html 的D三色版一致),
//   复用 waiting-spin 逆时针1s常转, Tooltip 保留原标题; Title 组件仍被 Logo 区使用, import 保留 — 小欧-2026-09-08
// 编辑历史: 2026-09-09 小欧 - 存量warning清零-A类: 去refreshAll解构; isManualRefreshing改[,setIsManualRefreshing]
//   (保留setter调用防死状态:131注释, 仅弃读值) — 小欧-2026-09-09
// 编辑历史: 2026-09-15 小欧 - 左侧Logo图形化+品牌文字移位(北京老陈令): ①删Logo区文字Title, 换斜向波浪3x3九色点阵SVG(gridwave动画);
//   ②"OmniAgentAst."移右侧顶栏圈圈(title-spin-icon)之后(brand-title-text); ③Title组件不再使用, 保留import防他处引用破坏 — 小欧-2026-09-15
// 编辑历史: 2026-09-15 小欧 - 10大规范自查整改: ①删Typography/Title死import(禁止backward); ②9个rect抽
//   LOGO_GRID_CELLS常量数组+map迭代渲染(DRY); ③行内width/height冗余删除由CSS定义(DRY) — 小欧-2026-09-15
// 编辑历史: 2026-09-15 小欧 - 动画图标抽离(北京老陈令): 左侧Logo点阵+右侧顶栏圈圈两段内联SVG统一移入
//   新建 AnimatedIcons/index.tsx(LogoGridIcon/TitleSpinIcon, 数据+渲染随组件走), Layout改import引用, LOGO_GRID_CELLS随组件移走 — 小欧-2026-09-15
// 编辑历史: 2026-09-15 小欧 - 折叠后Logo不显示修复+菜单栏优化(北京老陈令): ①折叠态Logo渲染条件去!collapsed; ②Logo区高度64→43对齐Header;
//   ③Logo包Tooltip"OmniAgentAst"; ④disabled项统一"即将上线"预留样式; ⑤展开态Logo对齐菜单图标中心; ⑥菜单栏默认折叠 — 小欧-2026-09-15
// 编辑历史: 2026-09-15 小欧 - 折叠态Tooltip黑框无字修复(北京老陈反馈): 折叠时AntD自动Tooltip取label文本,
//   label为JSX(Badge/Tooltip包裹)取不到字符串→黑框无字, 所有菜单项显式加title字符串兜底 — 小欧-2026-09-15
// 编辑历史: 2026-09-20 小强 - 侧边"系统设置"菜单/快捷跳转由 /settings 切换为 /settings2(设置2版: 6Tab+模型管理) — 小强-2026-09-20
// 编辑历史: 2026-09-21 小欧 - 旧设置页整体退休: 配置验证弹窗"去设置"跳转由 /settings 改 /settings2(旧页路由已移除)
// 编辑历史: 2026-09-21 小强 - 顶栏Header优化: ①删写-only死状态isManualRefreshing(值从未被读, 收尾09-09半删YAGNI);
//   ②配置验证Tag emoji改WarningOutlined(禁emoji); ③#fff/fontSize14/gap12→Colors.BG.PRIMARY/FontSize.PRIMARY/Spacing.LG令牌零视觉差 — 小强-2026-09-21
// 编辑历史: 2026-09-21 小强 - DRY收口: handleModelChange改经configApi.switchCurrentModel共用切全局模型唯一写链(去本地装配ai_model_ref) — 小强-2026-09-21
// 编辑历史: 2026-09-24 19:15:07 小欧 - DRY收口: handleModelChange改经AppContext.switchAndRefreshModel(API+刷新收口), 删configApi直调与手动refreshAfterModelChange — 小欧-2026-09-24
// 编辑历史: 2026-10-20 小欧 - Content底部留白10→4px(北京老陈令): 压缩聊天页输入区下方红框留白(上层ChatPage已8→2, 本层为全站通用底距) — 小欧-2026-10-20
// 编辑历史: 2026-10-21 小杨 - 文件管理菜单解禁(/files 去掉 disabled 与"即将上线" Tooltip) + 双 tooltip 收敛(只留原生 title) — 小杨-2026-10-21
// 编辑历史: 2026-10-25 小欧 - 修左侧菜单tooltip双重显示: 移除所有menu item的title属性(展开原生title+折叠antd自带=双重显示),
//   移除后展开无tooltip, 折叠由antd自动从label提取文本显示 — 小欧-2026-10-25
// 编辑历史: 2026-10-27 小欧 - 侧边栏宽度优化(北京老陈令): 宽/窄菜单切换(宽:180/80px, 窄:120/48px)+顶栏切换图标localStorage持久化;
//   窄模式文字截断修复: <style>移出Menu(AntD 5.x不渲染非菜单项children), padding改逻辑属性+补图标/正文margin覆盖 — 小欧-2026-10-27
// 编辑历史: 2026-11-02 小欧 - 顶栏模型选择框 minWidth:350 改定宽+popupMatchSelectWidth=false 弹层自适应全宽条(长名不再撑宽选中框,下拉完整显示provider (model)),端内HMR实测两框生效 - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 顶栏模型框宽度归常量TOP_MODEL_SELECT_WIDTH=180(选中框+弹层minWidth两槽位共引,调宽只改一行),与底部ModelPicker各自持常量互不共享隔离 - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 北京老陈令: 顶框选中框width回归minWidth下限语义(修手改minWidth::双冒号语法错),常量仅作下限 - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 历史条目合规整改: 抹除各类序号类引用(15处), 超行条目压缩为2行, 乱序条目按日期归位; 条目未删, 技术含义不变 - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - SRP拆分6件套迁出: useValidationFeedback/GlobalModelSelect/ServiceCheckButton/ValidationDetailModal/ValidationErrorModal/NavContent, 壳层只留组合编排 - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 版本号真源化: APP_VERSION死字串删除, health.version(version.txt首行)入props走NavContent底条; 底条bottom抬到触发条上方治从未显示 - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - SidebarModeSwitcher控件及宽窄模式常量/读写迁独立文件, 壳层回归组合编排单职责 - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 魔法数字清零: 壳层高43/抽屉220/层级99,100/投影×2/pad16,20,24/字20/8,12/内容区6,6,4,6,12,100ms 共14处, 令牌或命名常量(零视觉差) - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 死链删除: ValidationDetailModal+顶栏死Tag+validationModalVisible+validationResult解构全删(AppContext validationResult仅被写null, Tag条件恒false永不可达), 零行为变化 - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 功能重设计: "检查服务"按钮+三态弹窗半死链(成功/警告分支死后端无status字段)+toast复读 → ConfigStatusPill配置状态胶囊(语义订正: 实查config.yaml四步校验) - 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 顶栏加ServiceStatusPill(服务存活与本胶囊分立); 版本号改为从AppContext的/health派生, 删壳层单独打health的useEffect与healthApi导入 - 小欧-2026-11-02
// 编辑历史: 2026-11-03 06:40:41 小欧 - 顶栏标题圈圈换 TitleStreamIcon(流状态联动): 壳层零逻辑, 仍是纯插槽 - 小欧-2026-11-03
// 编辑历史: 2026-11-03 07:52:00 小欧 - 品牌字后插入 HeaderWaitClock(顶栏等待钟面), 壳层仍是纯插槽 - 小欧-2026-11-03
// 编辑历史: 2026-11-03 12:58:00 小欧 - 顶栏三件(圈圈/钟面/胶囊)统一收 currentSessionId: 只报当前会话,
//   并行会话不上镜(浮层仅计数), 壳层仍零逻辑、只透传 — 小欧-2026-11-03
// 编辑历史: 2026-11-03 14:30:00 小欧 - 顶栏主语改由本层解析: 会话页在眼前取 ChatPage 发布的会话,
//   否则取 LATEST_RUNNING(开跑最晚且仍在跑); currentSessionId 只留给侧栏, 不再当顶栏主语 — 小欧-2026-11-03
// 编辑历史: 2026-11-03 16:40 小欧 - 主语改读 foregroundSessionStore(页面发布, URL 不再当权威): mounted 与 sessionId
//   分开表达; 挂载/窗口聚焦/路由变化各拉一次 refreshRunningTasks, 壳层仍只透传 — 小欧-2026-11-03
// 编辑历史: 2026-11-24 商量 - 接入生命周期事件流与 HITL 待处理项: 订阅 sessionEventsStore + hitlPendingStore, 顶栏角标即时感知任务起停与待确认项
// 编辑历史: 2026-12-05 小欧 - 生命周期事件按 kind 分流: 后台任务交给后台台账 store, 会话任务才刷新在跑任务列表 - 小欧-2026-12-05
// 编辑历史: 2026-12-05 小欧 - 壳层挂载/重连补后台任务全量快照对账, 非会话页也能收敛 - 小欧-2026-12-05
// 编辑历史: 2026-12-07 小欧 - 非会话页后台 task_ended 也触发快照对账: 未知终态(开始事件被丢)不建占位, 靠对账补齐 - 小欧-2026-12-07
// 编辑历史: 2026-12-07 小欧 - 订阅 task_heartbeat 交 bgTasksStore.applyHeartbeat, 并 5s 巡检 sweepStale: 通道健康下缺心跳 K 拍灰化(通道断不误标) - 小欧-2026-12-07
// 编辑历史: 2026-12-13 小欧 - HITL 事件改读统一信封 payload(hitl_id/hitl_kind/tool_name/count), 外壳仅留 task_id 定位 — 小欧-2026-12-13
// 编辑历史: 2026-12-13 小欧 - SRP拆分: 生命周期订阅两段effect迁 useLayoutLifecycle(逻辑原样); AppLayout/ShortcutPanel 改具名导出; 删注释死导入与显示快捷指令空分支(/clear /help 无执行实现, 面板条目同步删除) — 小欧-2026-12-13
// 编辑历史: 2026-12-13 小欧 - SRP拆分二轮: 侧栏模式迁 useSidebarMode/初始化骨架门迁 useLayoutInit/顶栏迁 LayoutHeader/侧栏双形态迁 LayoutSidebar(均逻辑与JSX原样, 仅改导入与props注入), 本文件收口为纯组合层 — 小欧-2026-12-13
// 编辑历史: 2026-12-22 小欧 - 顶栏角标统一口径: hitlCurrentSessionId→currentSessionId、onOpenHitlSession→onOpenSession, HITL 与新增的会话完成角标共用同一前台会话与跳转回调 — 小欧-2026-12-22
/**
 * Layout组件 - 应用主布局（响应式版）
 *
 * 功能：左右分栏布局，左侧导航栏，右侧内容区，支持移动端响应式
 *
 * @author 小新
 * @version 1.1.0
 * @since 2026-02-17
 * @update 2026-02-18 添加移动端响应式支持
 * @update 2026-08-22 小欧 - model结构化归一(前端随后端修改): updateConfig 改传 ai_model_ref 结构; serviceStatus 的 provider/model 读取点(4处)改经 status.model_ref 派生
 */
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Layout, Grid } from 'antd';
import {
  LATEST_RUNNING,
  type PulseSubject,
} from '@/features/chat/streams/chatStreamStore';
import { useForegroundSession } from '@/features/chat/services/foregroundSessionStore';
import { useLayoutLifecycle } from './useLayoutLifecycle';
import { useSidebarMode } from './useSidebarMode';
import { useLayoutInit } from './useLayoutInit';
import { LayoutHeader } from './LayoutHeader';
import { LayoutSidebar } from './LayoutSidebar';
import { ShortcutPanel } from '../ShortcutPanel';
import { LayoutSkeleton } from '../Skeleton';
import { Spacing, Radius } from '../../utils/stepStyles';

const { useBreakpoint } = Grid;

const { Content } = Layout;

// 2026-12-13 小欧 - 顶栏/侧栏/骨架延迟常量随各自组件与 hook 迁出(见 LayoutHeader/LayoutSidebar/useLayoutInit), 此处仅留内容区底色 — 小欧-2026-12-13
// 2026-11-02 小欧 - #f8fafc无同值令牌(BG.SECONDARY=#fafafa不混用), 硬规定不新增颜色令牌, 留此处常量 — 小欧-2026-11-02
const CONTENT_BG = '#f8fafc'; // 内容区底色

interface LayoutProps {
  children: React.ReactNode;
  activeKey?: string;
  // 2026-09-30 小欧 [63]7.x - 实施: 当前会话 id(由 App 壳解析: URL 优先/sessionStorage 回落),供「对话任务」显式回跳 — 小欧-2026-09-30
  currentSessionId?: string | null;
}

/**
 * 主布局组件
 *
 * 设计要点：
 * - 左侧导航栏(宽/窄两模式: 宽180/80px, 窄120/48px, localStorage持久化)
 * - 右侧自适应内容区
 * - 响应式：移动端变为抽屉
 * - 导航项带图标和徽标
 * - 集成React Router导航
 *
 * @param children - 子组件（页面内容）
 * @param activeKey - 当前激活的菜单项
 *
 * @author 小新
 * @version 1.2.0
 * @since 2026-02-17
 * @update 2026-02-18 集成React Router导航 - by 小新
 */
export const AppLayout: React.FC<LayoutProps> = ({
  children,
  activeKey = '/',
  currentSessionId = null,
}) => {
  // 2026-11-03 小欧 - 顶栏三件主语(与侧栏 currentSessionId 分家): 会话页在眼前取页面发布的会话(URL 非权威),
  //   否则 LATEST_RUNNING, 由 store 按任务开跑时刻每秒重算, 不随落库抖动。
  const foreground = useForegroundSession();
  const pulseSubject: PulseSubject = foreground.mounted
    ? foreground.sessionId
    : LATEST_RUNNING;
  // 2026-12-13 小欧 - SRP拆分: 对账与生命周期订阅迁 useLayoutLifecycle(原两段effect逻辑原样, 见该文件) — 小欧-2026-12-13
  useLayoutLifecycle();
  // 路由导航
  const navigate = useNavigate();
  // 导航折叠状态
  // 2026-09-15 小欧 - 默认折叠(北京老陈令): useState初始true, 用户可手动展开 — 小欧-2026-09-15
  const [collapsed, setCollapsed] = useState(true);
  // 2026-12-13 小欧 - SRP拆分: 侧栏模式状态/事件监听/宽度派生迁 useSidebarMode(逻辑原样, 见该文件) — 小欧-2026-12-13
  const { sidebarMode, sidebarWidths } = useSidebarMode();
  // 移动端抽屉显示状态
  const [drawerVisible, setDrawerVisible] = useState(false);
  // 快捷指令面板显示状态
  const [shortcutPanelVisible, setShortcutPanelVisible] = useState(false);
  // 响应式断点
  const screens = useBreakpoint();
  const isMobile = !screens.md; // md 以下认为是移动端

  // 2026-12-13 小欧 - SRP拆分: 初始化/骨架屏门/失败处理迁 useLayoutInit(逻辑原样, 见该文件; useApp 改在该 hook 内调用, appVersion 随之返回) — 小欧-2026-12-13
  const { skeletonVisible, appVersion } = useLayoutInit();

  /**
   * 快捷指令执行处理
   */

  // 2026-12-13 小欧 - 删 /clear /help 空分支(无执行实现, 面板条目同步删除); 其余分支原样 — 小欧-2026-12-13
  const handleShortcutExecute = (command: string) => {
    switch (command) {
      case '/history':
        // 跳转到历史记录
        navigate('/history');
        break;
      case '/settings2':
        // 跳转到设置2版 — 小强 2026-09-20
        navigate('/settings2');
        break;
      default:
      // 执行快捷指令
    }
  };

  return (
    <Layout style={{ height: '100vh', overflow: 'hidden' }}>
      {/* 快捷指令弹窗 */}
      <ShortcutPanel
        visible={shortcutPanelVisible}
        onClose={() => setShortcutPanelVisible(false)}
        onExecute={handleShortcutExecute}
      />
      {/* 2026-12-13 小欧 - SRP拆分: 侧栏双形态(移动端 Drawer/桌面端 Sider)迁 LayoutSidebar(结构原样, 见该文件) — 小欧-2026-12-13 */}
      <LayoutSidebar
        isMobile={isMobile}
        collapsed={collapsed}
        onCollapse={setCollapsed}
        drawerVisible={drawerVisible}
        onCloseDrawer={() => setDrawerVisible(false)}
        sidebarMode={sidebarMode}
        sidebarWidths={sidebarWidths}
        activeKey={activeKey}
        currentSessionId={currentSessionId}
        appVersion={appVersion || '—'}
        onOpenShortcuts={() => setShortcutPanelVisible(true)}
      />

      {/* 右侧内容区 */}
      <Layout>
        {/* 顶部Header - 固定Header高度43px（与LayoutSkeleton一致） */}
        {/* 2026-12-13 小欧 - SRP拆分: 顶栏整段迁 LayoutHeader(结构原样, 见该文件; HITL 当前会话口径与跳转仍由本层解析注入) — 小欧-2026-12-13 */}
        <LayoutHeader
          isMobile={isMobile}
          pulseSubject={pulseSubject}
          currentSessionId={foreground.mounted ? foreground.sessionId : null}
          onOpenDrawer={() => setDrawerVisible(true)}
          onOpenSession={(sessionId) => navigate(`/?session_id=${sessionId}`)}
        />

        {/* 主内容区 - 只有这层有留白 - 前端小新代修改: 留白优化, 背景色优化 */}
        {/* 
          📝 留白调整说明（修改这里调整 Card 组件与外边框的间距）：
          padding: "上 右 下 左"
          - 上：Card 与顶部标题栏的间距（当前值：6px）
          - 右：Card 与右侧边框的间距（当前值：6px）
          - 下：Card 与底部边框的间距（当前值：4px）
          - 左：Card 与左侧菜单的间距（当前值：6px）
        */}
        <Content
          className="panel-scroll"
          style={{
            margin: 0,
            // 2026-10-20 小欧 - 底10→4(北京老陈令: 红框留白压缩), 其余三边不变; 2026-11-02 收口: 6=Spacing.SM, 4=Spacing.XS(零视差) — 小欧-2026-11-02
            padding: `${Spacing.SM}px ${Spacing.SM}px ${Spacing.XS}px ${Spacing.SM}px`,
            background: CONTENT_BG,
            borderRadius: Radius.CONTAINER,
            minHeight: 0,
            flex: 1,
            overflow: 'auto',
          }}
        >
          {/* 【新增】骨架屏/实际内容切换 */}
          {skeletonVisible ? <LayoutSkeleton /> : children}
        </Content>
      </Layout>
    </Layout>
  );
};
