// 编辑历史: 2026-09-20 小强 - 新建：组渲染（7.3 动态渲染；6.2 局部脏态汇总；外观预览小卡内联）
// 2026-09-21 小强 - 关于页功能：system 组"关于"小节 header 处集成 AboutFiles（查看配置文件全文 / version 文件全文入口）
// 2026-09-21 小欧 - 实施：预览小卡色/圆角→令牌、提示文字色→Colors.TEXT.SECONDARY
// 2026-09-21 小欧 - 实施：预览小卡改为双态并排对比
// 2026-09-21 小欧 - 全文核查：marginBottom/padding 裸数字 → Spacing.LG/XS/MD 令牌（设计文档 v1.12 铁规）
// 2026-09-21 小欧 - 关于区排版修复：按钮从独立竖排块改为嵌入对应信息行右侧（排版修复）
// 2026-09-21 小欧 - 映射修正：aboutIdx 计数器改为 item.key.includes('path') 判断（防 schema 顺序变化映射错）
// 2026-09-21 小强 - 删死分支 group==='chat'：后端注册表已删 chat 组，该块永不渲染（分组对齐后端唯一源）
// 2026-09-21 小欧 - 渲染修复: sources 缺键回退 ?? 'yaml' → ?? 'default'（后端缺省 source='default'，缺键=默认值语义）
// 2026-09-21 小强 - 系统Tab 3 小节（运维日志/工程目录/关于）：sectionOf 按 logging./paths.logs→运维日志、paths.*→工程目录、app.*→系统参数、其余→关于（对齐后端 system 组 12 项结构）
// 2026-09-23 小欧 - LLM补充采样参数: sectionOf 加 general 组「模型参数」小节（llm.sampling.* + llm.context_length_default → '模型参数'）
// 2026-09-23 小欧 - trim/compaction配置化: sectionOf 加 tuning.trim.→'裁剪(Trim)'、tuning.compaction.→'压缩(Compaction)' 两独立分块
// 2026-09-23 小欧 - cors_origins 迁系统组: tuning 分支删 network 映射，改挂 system 分支「关于」上方；键名去 tuning 前缀 network.cors_origins — 小欧-2026-09-23
// 2026-09-24 21:36:38 小欧 - tuning.stream_task.→tuning.live_front. 前缀同步(组名改，分组显示名「前后端之间的流/任务/缓存」不动) — 小欧-2026-09-24
// 2026-09-26 小欧: appearance 组内分 2 块 ——
//   块1「登录与准入」= 访问口令 + 免口令 IP 白名单（后端 registry 已把这两项移到本组最前）
//   块2「外观」= 系统语言 / 主题 / 字号（原有项）
//   理由: 准入控制（谁能进得来）与界面外观（语言/主题/字号）是两件事，混在一块会误导 ——
//   例如以为"改外观设置就能改准入"。分组机制复用既有 sectionOf + SectionTitle（与 general/system/tuning 同款），
//   不新造第二套渲染分支。
//   连带: 预览小卡（服务于"字号"）从"组首无条件渲染"改为"随「外观」块首项渲染" ——
//   否则它会孤零零压在「登录与准入」块上方，位置与语义都不对。 — 小欧-2026-09-26
// 2026-09-28 小欧: general 组小节名「模型参数」→「通用兜底模型参数」——
//   该块是全局默认采样参数，单模型可在「模型」Tab 单独覆盖，原名易误读为"当前模型的参数"。纯显示名。 — 小欧-2026-09-28
// 2026-10-05 小欧 - appearance 组加前缀支, 新分节「step渲染控制」: 不加会被 return '外观' 吞掉 — 小欧-2026-10-05
// 编辑历史: 2026-10-06 小欧 - security 组加块2「安全策略说明」: sectionOf 归块 + items.map 后追加
//   DirectoryAccessNote(纯说明无配置项故不进 registry, 与 appearancePreview 同款做法)。 — 小欧-2026-10-06
// 2026-10-13 小欧 - 缩进修复: sandbox/tuning 两分支归位 sectionOf 内(此前顶格, 与块结构错位)。纯排版, 零行为。 — 小欧-2026-10-13
// 2026-10-18 小欧 - security 组由「一律归『人工确认』」改为按组名进键名前缀拆三节:
//   security.system.* → 系统 / security.hitl.* → HTL人工确认 / security.trust.* → 信任。
//   原写法把开关、延迟秒数、信任天数全塞进「人工确认」一节, 归属与实际语义不符。
//   前缀即可判归属, 故用 if 直判而非新增分组注册机制(仅三个前缀, 注册表属过度设计);
//   块2「安全策略说明」仍为纯说明无配置项, 不进 registry, 仍在 items.map 后追加 DirectoryAccessNote。
// 2026-10-18 小欧 - 危险键随子命名空间跟改: security.hitl_enabled → security.hitl.enabled、
//   security.confirmDangerousOps → security.system.confirm_dangerous_ops, DANGEROUS_KEYS/LABELS/EFFECTS 三处同步。
// 2026-10-18 小欧 - 注释精简冗余标注, 技术说明原样保留。
// 2026-11-01 小欧 - 键名统一: sectionOf 判据 llm.context_limit_default → llm.context_length_default
//   （后端 settings_registry 键已改名；此处不改则「通用兜底模型参数」小节永远匹配不到） — 小欧-2026-11-01
// 2026-11-03 小欧 - sectionOf system 分支增「数据治理」分组: system.chat_retention_days 匹配到后单列一节渲染 — 小欧-2026-11-03
// 2026-11-03 小欧 - 系统组现状更正(L10/L80 的「3 小节/12 项」已过期): 实际 5 小节 = 运维日志/工程目录/网络/
//   数据治理/关于, 共 13 项; 无 app.* 项故「系统参数」小节不渲染 — 小欧-2026-11-03
// 2026-11-08 小欧 - sectionOf 增 media 分支: 本机图片(上限/压缩) 与 外链图片(转发/探测地址) 分两节 — 小欧-2026-11-08
// 2026-11-09 小欧 - visibleItems 过滤 hidden 项(media.probe_image_url 已迁②Image_URL 行就地配置): 键仍留 schema 供读写链 — 小欧-2026-11-09
// 2026-11-11 小欧 - 三个验证素材地址(probe_image_url/video/audio)由 hidden 回媒体页直接显示: visibleItems 过滤逻辑保留
//   (防御性, 其它组仍可能注册 hidden 项), media 组现无 hidden 项 — 小欧-2026-11-11
// 2026-11-12 小欧 - 预览小卡按 [31] §4.5 重做: 拆「界面密度双档 + 阅读区字号三档」双区, 密度样例按真实
//   密度参数渲染(DENSITY_PAD 留白 + controlScale 控件高), 字号样例三行纯文字, 当前档加主色边框 — 小欧-2026-11-12

// 2026-11-13 小欧 - 复核修复(3 项):
//   ① 预览卡读侧改 useAppearancePrefs()(全局生效值单点), 消除「values 草稿态 vs 本地预览缓存」双真源;
//   ② 密度样例外框圆角 Radius.DEFAULT(6)→Radius.SM(4), 对齐 [32] 设置页页面级圆角全档 4;
//   ③ 裸数字归位: lineHeight 1.6→READING_LINE_HEIGHT(markdownStyles 唯一常量)、
//     padding '0 8px'→Spacing.MD、三处 1px→BorderWidth.THIN。 — 小欧-2026-11-13

// 2026-11-26 小欧 - sectionOf 增两分支: system 组 server.* → 「服务」(API 文档开关); tuning 组 tuning.shell_* → 「命令执行」(前台/后台输出上限) — 小欧-2026-11-26
// 2026-12-02 23:02:31 小欧 - sectionOf 增 memory 分支: 29 项按功能链路分 8 节(总开关/注入配额/召回与读取/
//   语义与偏好/写入与抽取/检索权重/巩固与归档/增强实验), 复用既有 sectionOf+SectionTitle, 不新造渲染机制;
//   后端 registry 同序调整使同节项连续, 否则同名小节重复出现。
// 2026-12-03 商量 - memory 组加「高级」折叠分层: 检索权重/巩固与归档/增强实验三个专家向小节
//   默认收起(ADVANCED_SECTIONS 按小节名判定), 普通用户见精简面板, 专家展开可调。
//   行渲染提取为 renderItem 局部函数供基础/高级两段复用(DRY); 纯展示分层,
//   不改后端/默认值/读写链 — 商量-2026-12-03
// 2026-12-03 商量 - 修复: 「高级」折叠改受控(activeKey+onChange), highlightKey 命中高级项时
//   自动展开 — 否则 Collapse 收起时子项 DOM 不可见, 搜索跳转/记忆页深链的 scrollIntoView 定位落空 — 商量-2026-12-03
// 2026-12-05 小欧 - tuning 显示小节名按真实消费域重命名, 与后端注册表分组注释同口径:
//   LLM语义参数→LLM行为与容错 / 并发配额→并发与排队 / 命令执行→命令输出与产物 /
//   Agent循环参数→Agent行为 / 前后端之间的流/任务/缓存→连接保活与缓存;
//   新增 tuning.task_hub.* → 后台任务台账独立小节; 纯显示名, 不改键/默认值/读写链 — 小欧-2026-12-05
// 2026-12-12 小欧 - 小节归属补漏两处: tuning.refs.* 补「引用台账」分支(原无分支裸渲染无标题);
//   media.public_image_* 并入「外链图片」分支(图生视频公网化端点/代理原误落本机图片) — 小欧-2026-12-12
// 2026-12-12 小欧 - 设置归组定版: security 分支增「登录与准入」(access_token 两项自前端组迁入, 键不变) 与 tuning.hitl.* 计时五项同归「HTL人工确认」节(键不变); agent.subagent 两键改名 tuning.agent.subagent_*(后端迁调优组, 本文件 tuning.agent. 规则直命中) — 小欧-2026-12-12
// 2026-12-12 小欧 - 子Agent边界文件名设置项迁入系统组「工具」小节: sectionOf 增 tool_subagent_ 前缀→「工具」(与 tool_websearch_* 同节), 后端键同步改名 tool_subagent_baseline_filename — 小欧-2026-12-12
// 2026-12-12 小欧 - HITL 计时五键改名 security.hitl.timing.* 并归本组「HTL人工确认」节(组名进键名前缀规范, 旧键 tuning.hitl.* 废弃); access_token 两项迁入本组「登录与准入」节 — 小欧-2026-12-12

import React, { useEffect, useState } from 'react';
import { Card, Collapse } from 'antd';
import {
  BorderWidth,
  FontSize,
  Colors,
  Radius,
  Spacing,
} from '@/utils/stepStyles';
import {
  APPEARANCE_DENSITIES,
  APPEARANCE_FONT_SIZES,
} from '@/constants/appearancePrefs';
import { DENSITY_PAD, READING_LINE_HEIGHT } from '@/utils/markdownStyles';
import { controlHeightByDensity } from '@/theme/controlScale';
import { useAppearancePrefs } from '@/hooks/useAppearancePrefs';
import type {
  SettingSchemaItem,
  SettingSource,
} from '@/services/api/settings.api';
import { SettingRow } from './SettingRow';
import { SectionTitle } from './SectionTitle';
import { AboutFiles } from './AboutFiles';
import { DirectoryAccessNote } from './DirectoryAccessNote';

interface Props {
  group: string;
  items: SettingSchemaItem[];
  values: Record<string, unknown>;
  sources: Record<string, SettingSource>;
  dirtyKeys: Record<string, boolean>;
  highlightKey: string | null;
  onChange: (group: string, key: string, value: unknown) => void;
  /**
   * 重新拉取全部设置（secret 项走专用通道落盘后刷新显示）。
   * 2026-09-26 - 小欧 - secret 写成功后**不能**再用 onChange 去"刷新"——
   *   onChange 是 settings 通道 setter，会把该 key 置脏（useSettings.setValue: baseline 不等 → dirtyKeys=true），
   *   而 secret 已被设计稿在 settings 写路径显式拒绝 → 用户随后"保存本组"必然整组失败。
   */
  onRefresh?: () => void;
}

// 2026-09-22 小欧 - tuning Tab 分块：sectionOf 加 tuning.* 前缀→8 个子组名映射
// 2026-09-23 小欧 - 现 9 个子组名映射（加 trim/compaction；network 迁系统组后剔除）— 小欧-2026-09-23
function sectionOf(group: string, key: string): string | null {
  // ✅ general 组加模型参数小节（仿 system/tuning 分支写法）— 小欧 2026-09-23
  if (group === 'general') {
    // 2026-09-28 小欧: 小节名改「通用兜底模型参数」（全局兜底默认值，单模型值以「模型」Tab 为准）— 小欧-2026-09-28
    if (key.startsWith('llm.sampling.') || key === 'llm.context_length_default')
      return '通用兜底模型参数';
    return null; // 通用组其余项（workspace/logging/agent.*）保持无小节原样
  }
  if (group === 'system') {
    // 2026-09-21 小强 - 系统Tab 3 小节：运维日志(配置+日志目录只读) / 工程目录(6 只读) / 关于
    // 2026-11-03 小欧 - 更正: 现 5 小节(运维日志/工程目录/网络/数据治理/关于), system 组 13 项;
    //   无 app.* 项, 下方 app. 分支保留为将来扩展兜底 — 小欧-2026-11-03
    // 2026-09-23 小欧 - cors_origins 自 tuning 迁入系统组：关于上方新增「网络」分块，键名 network.cors_origins — 小欧-2026-09-23
    // 2026-11-24 商量 - 工具参数归 system 组: tool_websearch_* 前缀独立「工具」小节(对齐后端 registry 同组承载)
    if (key.startsWith('logging.') || key === 'paths.logs') return '运维日志';
    if (key.startsWith('paths.')) return '工程目录';
    if (key.startsWith('app.')) return '系统参数';
    if (key.startsWith('network.')) return '网络';
    if (key.startsWith('tool_websearch_') || key.startsWith('tool_subagent_'))
      return '工具'; // 2026-12-12 小欧 - 子Agent边界文件名迁入系统组工具小节 — 小欧-2026-12-12
    // 2026-11-26 小欧 - server.* 独立「服务」小节(API 文档开关)
    if (key.startsWith('server.')) return '服务';
    if (key === 'system.chat_retention_days') return '数据治理';
    return '关于';
  }
  // 2026-09-26 小欧: appearance 组分 2 块 ——
  //   块1「登录与准入」= 访问口令 + 免口令 IP 白名单（谁能进得来；由后端 registry 放在本组最前两项）
  //   块2「外观」= 系统语言 / 主题 / 字号（原有的界面外观项）
  //   语义切分理由同后端：准入控制 ≠ 外观偏好，混在一块会让人误以为"改外观就能改准入"。
  if (group === 'appearance') {
    if (key.startsWith('security.')) return '登录与准入';
    // 2026-10-05 小欧 - step渲染控制分组: 令两个 step 渲染开关独立成节,
    //   此前无前缀支 一律落 '外观' 兜底 与显示无关项混同; 前缀与后端 registry 同序同键名 - 小欧-2026-10-05
    if (key.startsWith('appearance.step_render.')) return 'step渲染控制';
    return '外观';
  }
  // 2026-10-18 小欧: security 组按**组名进键名前缀**拆三段(与 sandbox.tool.* 同一机制, 零新增渲染逻辑):
  //   security.system.* → 系统      —— 硬拦类: 要不要拦
  //   security.hitl.*   → HTL人工确认 —— 确认类: 要不要问
  //   security.trust.*  → 信任      —— 会话信任
  //   原为 security.* 四项一律归「人工确认」, 块 2「安全策略说明」是纯说明(无配置项故不进 registry),
  //   由 items.map 循环后追加 DirectoryAccessNote(见文件末)。
  if (group === 'security') {
    // 2026-12-12 小欧 - 登录与准入节(access_token 两项自前端组迁入) + tuning.hitl 计时五项迁入同节呈现 — 小欧-2026-12-12
    if (key.startsWith('security.access_token')) return '登录与准入';
    if (key.startsWith('security.hitl.')) return 'HTL人工确认'; // 2026-12-12 小欧 - 计时五键已改名 security.hitl.timing.* 归本节(旧 tuning.hitl.* 前缀分支删除) — 小欧-2026-12-12
    if (key.startsWith('security.trust.')) return '信任';
    return '系统';
  }
  // 2026-10-12 小欧: sandbox 组拆 3 块 — 运行控制(原有8项) / 工具(工具类扩展位) / 语法检测
  //   (sandbox.tool.syntax_check.*, 后端 2026-10-12 增; 沙箱页原为平铺8项, 偏空)
  if (group === 'sandbox') {
    if (key.startsWith('sandbox.tool.syntax_check.')) return '语法检测';
    if (key.startsWith('sandbox.tool.')) return '工具';
    return '运行控制';
  }
  // 2026-11-08 小欧: media 组按语义拆两段 —— 本机图片(上限/压缩) 与 外链(转发/探测地址) — 小欧-2026-11-08
  if (group === 'media') {
    // 2026-12-12 小欧 - public_image_*(图生视频公网化上传端点/代理)归外链小节, 不再误落本机图片 — 小欧-2026-12-12
    if (
      key.startsWith('media.remote_url') ||
      key.startsWith('media.probe_') ||
      key.startsWith('media.public_image_')
    )
      return '外链图片';
    return '本机图片';
  }
  if (group === 'tuning') {
    // 2026-12-05 小欧 - 显示小节名按真实消费域重命名并加括注, 让普通用户一眼看懂:
    //   名称带括注说明覆盖范围(纯显示名, 不改键/默认值/读写链); 与后端注册表分组注释同口径
    if (key.startsWith('tuning.llm.'))
      return '模型行为与容错（工具模式/重试/用量）';
    if (key.startsWith('tuning.llm_net.'))
      return '模型网络与超时（连接/读写/连接池）';
    // 2026-12-12 小欧 - refs 补小节归属(原无分支裸渲染无标题): 引用台账四键独立成节 — 小欧-2026-12-12
    if (key.startsWith('tuning.refs.')) return '引用台账（上限与拒绝线）';
    if (key.startsWith('tuning.concurrency.'))
      return '并发上限与排队（并发会话数/进程/后台 bash tool/后台 subagent tool）';
    if (key.startsWith('tuning.task_hub.'))
      return '后台任务台账（取消看护/对账保留）';
    if (key.startsWith('tuning.shell_'))
      return '命令输出与结果文件（前台/后台）';
    if (key.startsWith('tuning.agent.'))
      return '智能体行为（卡死保护/工具禁用）';
    if (key.startsWith('tuning.trim.')) return '上下文裁剪 Trim（每轮评估）';
    if (key.startsWith('tuning.compaction.'))
      return '开局压缩 Compaction（超容压摘要）';
    if (key.startsWith('tuning.live_front.'))
      return '流连接与缓存（保活/任务保留/显示名缓存）';
    if (key.startsWith('tuning.content.'))
      return '内容字数截断（规则/工具结果/临时副本）';
  }
  // 2026-12-02 23:02:31 小欧 - memory 组按功能链路分 8 节，判据全为键名前缀/精确键（与既有分支同款）。
  if (group === 'memory') {
    if (key === 'memory.enabled') return '总开关';
    if (key.startsWith('memory.budget.') || key === 'memory.total_budget')
      return '注入配额';
    if (key.startsWith('memory.score.')) return '检索权重';
    if (key.startsWith('memory.consolidate.')) return '巩固与归档';
    if (key.startsWith('memory.enhance.')) return '增强实验';
    if (
      key.startsWith('memory.ingest.') ||
      key.startsWith('memory.write_gate.')
    )
      return '写入与抽取';
    if (
      key === 'memory.semantic.enabled' ||
      key === 'memory.preference.enabled'
    )
      return '语义与偏好';
    // 其余为召回/读取类：top_k / signature / episodic / procedural / ttl_days / tool_observed
    return '召回与读取';
  }
  return null;
}

// 2026-12-03 商量 - memory 组「高级」分层: 这些小节是专家向调参项, 默认折叠收起,
//   普通用户只见精简面板, 专家展开可调。纯展示分层, 不改后端/默认值/读写链。
//   判据用 sectionOf 的**小节名**(非键名), 与分节逻辑单点对齐, 避免两套判据漂移。
const ADVANCED_SECTIONS = new Set(['检索权重', '巩固与归档', '增强实验']);

export const SettingsGroup: React.FC<Props> = ({
  group,
  items,
  values,
  sources,
  dirtyKeys,
  highlightKey,
  onChange,
  onRefresh,
}) => {
  let lastSection: string | null = null;
  // 2026-11-13 小欧 - 预览卡改读 useAppearancePrefs()(全局生效值唯一读取点):
  //   原读 values(设置页草稿态)与全局消费方(本地预览缓存)是两套来源 ——
  //   改了控件不保存就离开时, 卡片「当前档」与全局实际档不一致(双真源, P0)。
  //   现与全局同源: 拖动控件经写侧本地预应用 + 变更广播即时生效, 「实时变」语义不变。 — 小欧-2026-11-13
  const { fontSize, density } = useAppearancePrefs();
  // 2026-11-09 小欧 - hidden 项不渲染(已迁到功能行就地配置, 如 media.probe_image_url=②Image_URL 行)，
  //   键仍留 schema 供读写链(saveKeys/groupOfKey)工作 — 小欧-2026-11-09
  // 2026-11-11 小欧 - 三个验证素材地址已回媒体页直接显示(不再 hidden), media 组现无 hidden 项;
  //   过滤逻辑保留作防御(其它组仍可能注册 hidden 项) — 小欧-2026-11-11
  const visibleItems = items.filter((item) => !item.hidden);
  // 外观组分「登录与准入」/「外观」两块后，预览小卡（服务于"字号"这个外观项）
  //   必须随「外观」块一起渲染 —— 否则它会孤零零压在"登录与准入"上方，位置与语义都不对。
  //   故改为在渲染到「外观」块首项时再输出（appearance 组内顺序由后端 registry 保证：准入项在前、外观项在后）。
  // 2026-11-12 小欧 - 预览小卡按 [31] §4.5 重做: 一块卡片同时演示两个受控量, 各占一区互不混淆 ——
  //   上半「界面密度」: 左右两块用同一段示例文本, 按**真实密度参数**渲染(字号恒 14,
  //     阅读区留白按 DENSITY_PAD 缩放、控件高按 controlScale 刻度), 当前档加主色边框标示;
  //   下半「阅读区字号」: 12/14/16 三行纯文字样例(控件预览不是排版预览, 不接真实 Markdown),
  //     当前档加主色边框, 卡尾注明作用范围。
  //   原实现把「紧凑/舒适」两个标签贴在**字号**样例上(两格字号同值、只差 padding) —— 标签描述的是密度
  //     却挂在字号样例上, 是 [31] §4.1 判定的误导源头; 现两标签归位到密度样例块, 语义归位。
  // 小欧-2026-11-12
  const appearancePreview = (
    <Card
      size="small"
      style={{ marginBottom: Spacing.LG }}
      title="外观预览（拖动上面的控件，这里实时变）"
    >
      <div
        style={{
          fontSize: FontSize.SECONDARY,
          color: Colors.TEXT.SECONDARY,
          marginBottom: Spacing.XS,
        }}
      >
        界面密度（控件高 / 阅读区间距）
      </div>
      <div
        style={{
          display: 'flex',
          gap: Spacing.MD,
          alignItems: 'flex-start',
          marginBottom: Spacing.LG,
        }}
      >
        {APPEARANCE_DENSITIES.map((d) => {
          const pad = DENSITY_PAD[d];
          const controlHeight = controlHeightByDensity(d).normal;
          const gap = Math.max(2, Math.round((Spacing.MD * pad) / 2) * 2);
          const active = d === density;
          return (
            <div
              key={d}
              style={{
                border: `${BorderWidth.THIN}px solid ${active ? Colors.PRIMARY : Colors.BORDER.LIGHT}`,
                borderRadius: Radius.SM,
                padding: Spacing.XS,
              }}
            >
              <div
                style={{
                  fontSize: FontSize.SECONDARY,
                  color: Colors.TEXT.SECONDARY,
                  marginBottom: Spacing.XS,
                }}
              >
                {d === 'comfortable' ? '舒适' : '紧凑'}
              </div>
              <div
                style={{
                  fontSize: FontSize.PRIMARY,
                  lineHeight: READING_LINE_HEIGHT,
                  padding: gap,
                  background: Colors.BG.SECONDARY,
                  borderRadius: Radius.SM,
                  marginBottom: gap,
                }}
              >
                示例消息气泡
              </div>
              <div
                style={{
                  height: controlHeight,
                  display: 'flex',
                  alignItems: 'center',
                  padding: `0 ${Spacing.MD}px`,
                  fontSize: FontSize.PRIMARY,
                  background: Colors.BG.SECONDARY,
                  border: `${BorderWidth.THIN}px solid ${Colors.BORDER.DEFAULT}`,
                  borderRadius: Radius.SM,
                }}
              >
                输入框样例
              </div>
            </div>
          );
        })}
      </div>
      <div
        style={{
          fontSize: FontSize.SECONDARY,
          color: Colors.TEXT.SECONDARY,
          marginBottom: Spacing.XS,
        }}
      >
        阅读区字号（px）
      </div>
      {APPEARANCE_FONT_SIZES.map((px) => (
        <div
          key={px}
          style={{
            fontSize: px,
            lineHeight: READING_LINE_HEIGHT,
            padding: Spacing.XS,
            border: `${BorderWidth.THIN}px solid ${px === fontSize ? Colors.PRIMARY : 'transparent'}`,
            borderRadius: Radius.SM,
            color: Colors.TEXT.PRIMARY,
          }}
        >
          示例正文 {px}px
        </div>
      ))}
      <div
        style={{
          fontSize: FontSize.CAPTION,
          color: Colors.TEXT.SECONDARY,
          marginTop: Spacing.XS,
        }}
      >
        字号仅作用于阅读区（文件预览 / 说明弹框），不影响流水线正文与任务卡。
      </div>
    </Card>
  );
  // 2026-12-03 商量 - 行渲染提取为局部函数: 基础项与「高级」折叠项共用同一套
  //   行渲染(含小节标题去重 lastSection / 关于区 AboutFiles / 外观预览卡), 避免 DRY 违规。
  const renderItem = (item: SettingSchemaItem) => {
    const section = sectionOf(group, item.key);
    const header = section && section !== lastSection ? section : null;
    lastSection = section;
    const isAbout = section === '关于';
    // 预览小卡随「外观」块首项输出（不再置于组首，避免压住「登录与准入」块）
    const showAppearancePreview = group === 'appearance' && header === '外观';
    return (
      <React.Fragment key={item.key}>
        {header && <SectionTitle title={`── ${header} ──`} />}
        {showAppearancePreview && appearancePreview}
        {isAbout ? (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: Spacing.SM,
            }}
          >
            <div style={{ flex: 1 }}>
              <SettingRow
                item={item}
                value={values[item.key]}
                source={sources[item.key] ?? 'default'}
                dirty={!!dirtyKeys[item.key]}
                highlight={highlightKey === item.key}
                onChange={(v) => onChange(group, item.key, v)}
                onRefresh={onRefresh}
              />
            </div>
            <AboutFiles
              kind={item.key.includes('path') ? 'config' : 'version'}
            />
          </div>
        ) : (
          <SettingRow
            item={item}
            value={values[item.key]}
            source={sources[item.key] ?? 'default'}
            dirty={!!dirtyKeys[item.key]}
            highlight={highlightKey === item.key}
            onChange={(v) => onChange(group, item.key, v)}
            onRefresh={onRefresh}
          />
        )}
      </React.Fragment>
    );
  };

  // 2026-12-03 商量 - memory 组按小节名分流: 命中 ADVANCED_SECTIONS 的项进「高级」折叠,
  //   其余平铺。后端 registry 已保证同节项连续且高级节在尾部, 分流不打破小节顺序。
  const isAdvanced = (it: SettingSchemaItem) =>
    ADVANCED_SECTIONS.has(sectionOf(group, it.key) ?? '');
  const basicItems = visibleItems.filter((it) => !isAdvanced(it));
  const advancedItems = visibleItems.filter(isAdvanced);

  // 2026-12-03 商量 - 「高级」折叠受控展开: 搜索跳转/记忆页深链(jumpTo/scrollToKey)靠
  //   data-settings-key 锚点 scrollIntoView 定位, 而 Collapse 收起时子项 DOM 折叠不可见,
  //   高亮会落空。故 highlightKey 命中高级项时自动展开, 保证跳转定位可达; 其余时候默认收起。
  const [advancedOpen, setAdvancedOpen] = useState(false);
  useEffect(() => {
    if (highlightKey && advancedItems.some((it) => it.key === highlightKey)) {
      setAdvancedOpen(true);
    }
  }, [highlightKey, advancedItems]);

  return (
    <div>
      {basicItems.map(renderItem)}
      {advancedItems.length > 0 && (
        <Collapse
          ghost
          activeKey={advancedOpen ? ['advanced'] : []}
          onChange={(keys) => setAdvancedOpen(keys.includes('advanced'))}
          style={{ marginTop: Spacing.MD }}
          items={[
            {
              key: 'advanced',
              label: '高级设置（检索权重 / 巩固归档 / 增强实验，专家向）',
              children: <>{advancedItems.map(renderItem)}</>,
            },
          ]}
        />
      )}
      {/* 2026-10-06 小欧 - 块2「安全策略说明」：纯说明(分类表 + 两个说明弹框), 无配置项故不进 registry,
          只能在此追加(与 appearancePreview 同款做法)。仅 security 组出现。 */}
      {group === 'security' && (
        <>
          <SectionTitle title="── 安全策略说明 ──" />
          <DirectoryAccessNote />
        </>
      )}
    </div>
  );
};
