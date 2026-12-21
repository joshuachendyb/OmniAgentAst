// 编辑历史: 2026-10-10 小欧 - 文档[16] 设置页弹窗统一化审计后新建：设置页弹窗标准壳（SettingsModal）
//   归一化四件事（原先 11 个弹窗各写各的，行为不一致）：宽度令牌 / 关闭语义 / 销毁语义 / 提交防连发
//   定制项留给各弹窗自己传（title 样式/footer/内容），壳不吞业务
// 2026-10-10 22:15 小欧 - 视觉优化二轮（8 弹窗实拍取证后）：壳再补三能力，消 18 条问题里的 8 条
//   ① ModalSection —— 语义分区块（弱容器+小标题+可选右槽）。解决「各弹窗语义块裸奔」：
//      添加Provider 的 身份/连接/性能/批量模型四块、添加模型的参数模板区，全部靠它分区。
//   ② CodeChip —— 机器键名（provider::model / sandbox.enabled）专用等宽 chip。
//      解决「结构化键名与中文标题同权重、辨识不出是标识符」。
//   ③ bodyMaxHeight —— 壳级高度上限 + 滚动。解决「添加模型 641px / AboutFiles 602px 在
//      720p 屏把 footer 顶到边甚至裁切」。壳管上限，各弹窗不再各写 maxHeight。
// 编辑历史: 2026-10-11 00:18:37 小欧 - 设置页视觉密度统一(竖向内距 12→6/标题行 22→18, 本文件取 ModalSection/标题相关部分; 内联已记 2026-10-10 23:25/23:45 两条) — 小欧-2026-10-11
// 编辑历史: 2026-10-11 00:55:20 小欧 - dangerConfirm 内容可传具体变更(opts 扩展, 调用方传变更列表与后果, 不再只笼统提示) — 小欧-2026-10-11
// 编辑历史: 2026-10-11 01:24:25 小欧 - 后果按变更分组 + 定宽标签 + 组间距 8px: 每条变更自成一组(标签定宽「：」与值对齐, 后果挂各自变更下方; N 项即 N 个独立可读组) — 小欧-2026-10-11
// 编辑历史: 2026-10-11 01:44:36 小欧 - 后果块缩进值列成组, 说明行加下边框分层(说明行与变更组同左边距同灰度会糊成一块) — 小欧-2026-10-11
// 编辑历史: 2026-11-29 商量 - 弹窗根挂 thin-switch 类: 开关瘦扁规格按作用域类承载后, portal 内 switch 不再被后代选择器覆盖,
//   故把类挂到 Modal rootClassName, 弹窗内开关与设置页/通知面板保持同一规格 — 商量-2026-11-29
// 编辑历史: 2026-12-21 小欧 - 补登近10天变更条目: 全站 panel-scroll 滚动容器与色板调深收口波及(12-12 系列), 仅补登历史条目, 行为不变 — 小欧-2026-12-21

import type { CSSProperties, ReactNode } from 'react';
import { Modal } from 'antd';
import type { ButtonProps } from 'antd';
import { settingsModalWidth } from './settingsTokens';
import {
  Colors,
  FontFamily,
  FontSize,
  FontWeight,
  Radius,
  Spacing,
} from '@/utils/stepStyles';

export type SettingsModalWidth = keyof typeof settingsModalWidth;

interface SettingsModalProps {
  open: boolean;
  /** 标题：传字符串走标准样式；传 ReactNode 则原样渲染（各弹窗自定义标题时用） */
  title: ReactNode;
  onCancel: () => void;
  /** 宽度档位：display=800 大表单 / form=520 中表单 / confirm=480 确认类 */
  width?: SettingsModalWidth;
  /**
   * 关闭语义（归一化关键项）：
   *   'discard' 表单类 —— 点遮罩/ESC/取消即放弃（内部状态随 destroyOnHidden 销毁）
   *   'ignore'  只读类 —— 点遮罩无反应，只有点 × 或取消按钮能关
   */
  closeBehavior?: 'discard' | 'ignore';
  /** 关闭并销毁内部状态：默认 true（防重开看到上次脏数据） */
  destroyOnHidden?: boolean;
  /** 确定按钮回调；传了才渲染确定按钮 */
  onOk?: () => void;
  okText?: string;
  cancelText?: string;
  /** 提交进行中：确定按钮 loading 且防连发 */
  confirmLoading?: boolean;
  okButtonProps?: ButtonProps;
  /** 取消键属性（如单按钮提示窗传 {style:{display:'none'}}） */
  cancelButtonProps?: ButtonProps;
  /** 危险操作（删除/清空）—— 确定键转 danger 红 */
  danger?: boolean;
  /** 标题下方的说明行（如"创建后可在③区修改"） */
  description?: ReactNode;
  footer?: ReactNode;
  /**
   * 正文最大高度：超出则正文滚动、footer 永不被挤（壳级默认 62vh）。
   * 传null 关闭上限（内容极短的确认类弹窗可不设）。
   */
  bodyMaxHeight?: string | null;
  children?: ReactNode;
}

/** 等宽字体栈：与 AboutFiles 代码区同源（DRY：全设置页机器字只有这一份） */
// 2026-10-22 小欧 - 本地 MONO_FONT 常量删除, 改用公用令牌 FontFamily.MONO(DRY: 字体栈单一真相源;
//   原为 'Consolas, Menlo, monospace' 硬编码, 与全应用其余代码文本两套字形并存) — 小欧-2026-10-22

/**
 * CodeChip - 机器键名专用渲染（provider::model / sandbox.enabled 这类结构化标识符）
 *
 * 为什么不用普通文本：这类键名既不是标题也不是正文，混排时用户读不出"这是标识符"。
 * 等宽 + 浅底 + 与正文拉开一档字重，一眼可辨，且长键名不与中文标题抢行。
 */
export function CodeChip({
  children,
  tone = 'default',
  style,
}: {
  children: ReactNode;
  /** danger=破坏性操作涉及的键；default=普通标识符 */
  tone?: 'default' | 'danger';
  style?: CSSProperties;
}) {
  return (
    <code
      style={{
        fontFamily: FontFamily.MONO,
        fontSize: FontSize.CODE,
        lineHeight: '20px',
        padding: '1px 6px',
        borderRadius: Radius.SM,
        border: `1px solid ${Colors.BORDER.LIGHT}`,
        background: tone === 'danger' ? '#fff1f0' : Colors.BG.TERTIARY,
        color: tone === 'danger' ? '#cf1322' : Colors.TEXT.STRONG,
        wordBreak: 'break-all',
        ...style,
      }}
    >
      {children}
    </code>
  );
}

/**
 * ModalSection - 弹窗内语义分区块
 *
 * 设计依据（8 弹窗实拍取证）：弹窗表单一旦超过 3 个字段，字段就开始"平铺"，
 * 用户读不出哪些字段是一件事。加浅底+ 边框的弱容器与小标题后，块层级立刻成立。
 * 刻意不做成卡片（无阴影、圆角小），避免和弹窗卡片本身抢层级。
 */
export function ModalSection({
  title,
  hint,
  extra,
  children,
  style,
}: {
  /** 块标题；不传则只渲染内容（纯分隔用） */
  title?: ReactNode;
  /** 标题右侧的补充说明（如"勾选即带入新模型"） */
  hint?: ReactNode;
  /** 标题行右端的操作位（如"全选"） */
  extra?: ReactNode;
  children?: ReactNode;
  style?: CSSProperties;
}) {
  return (
    <section
      style={{
        background: Colors.BG.LIGHT,
        border: `1px solid ${Colors.BORDER.LIGHT}`,
        borderRadius: Radius.DEFAULT,
        // 2026-10-10 23:25 小欧 - 竖向内距 12→10→6：框框里上下留白还是多了。
        //   分区靠 bg + border 区分，不靠空白撑开；6px 是不显挤的下限。
        padding: '6px 12px',
        ...style,
      }}
    >
      {(title || hint || extra) && (
        <div
          style={{
            display: 'flex',
            alignItems: 'baseline',
            gap: Spacing.MD,
            // 2026-10-10 23:45 小欧 - 标题行 22→18（显式 lineHeight，字号不变仍是 14 粗体，
            //   只收行盒）+ 下缝 8→4。北京老陈"框框里上下留白还是多了"：
            //   原标题行+下缝占整块 38%，对"身份"两字太奢侈。
            marginBottom: 4,
          }}
        >
          {title && (
            <span
              style={{
                fontSize: FontSize.PRIMARY,
                fontWeight: FontWeight.BOLD,
                color: Colors.TEXT.PRIMARY,
                lineHeight: '18px',
                flexShrink: 0,
              }}
            >
              {title}
            </span>
          )}
          {hint && (
            <span
              style={{
                fontSize: FontSize.SECONDARY,
                color: Colors.TEXT.SECONDARY,
                lineHeight: '18px',
              }}
            >
              {hint}
            </span>
          )}
          {extra && <span style={{ marginLeft: 'auto' }}>{extra}</span>}
        </div>
      )}
      {children}
    </section>
  );
}

/**
 * SettingsModal - 设置页弹窗标准壳
 *
 * 为什么有壳（DRY/KISS-DIRECT）：审计 11 个弹窗发现同一批毛病分散在 10 个文件
 * —— 宽度硬编码、maskClosable 语义不明、缺 destroyOnHidden、3 处无提交防连发、
 * 4 处删除确认缺 danger。壳把这四类收敛成默认值，各弹窗只声明"我是什么档位、
 * 关闭是丢弃还是忽略"，不再各写一遍（改动一处，全页生效）。
 *
 * 各弹窗的专属优化（内容排版/留白/图表等）仍在自己文件里做，壳不越界。
 */
export function SettingsModal({
  open,
  title,
  onCancel,
  width = 'form',
  closeBehavior = 'discard',
  destroyOnHidden = true,
  onOk,
  okText = '确定',
  cancelText = '取消',
  confirmLoading = false,
  okButtonProps,
  cancelButtonProps,
  danger = false,
  description,
  footer,
  bodyMaxHeight = '62vh',
  children,
}: SettingsModalProps) {
  // 2026-10-10 22:15 小欧 - 壳级高度上限：内容再长也只滚正文，footer 常驻可见
  // 22:35 追加：Windows/Linux 默认 overlay 滚动条静止时不可见，正文被截断时用户
  //   完全看不出"下面还有"（实测「批量模型」整块被切在可视区外，像坏掉了）。
  //   显式给 scrollbar 宽度+滑块色，滚动条常驻可见，作为溢出信号。
  const bodyOverflowStyle: CSSProperties | undefined =
    bodyMaxHeight === null
      ? undefined
      : {
          maxHeight: bodyMaxHeight,
          overflowY: 'auto',
          scrollbarWidth: 'thin',
          scrollbarColor: '#bfbfbf transparent', // 2026-12-12 小欧 - 与 .panel-scroll 同色(BORDER.STRONG) — 小欧-2026-12-12
        };

  return (
    <Modal
      open={open}
      width={settingsModalWidth[width]}
      title={
        typeof title === 'string' ? (
          <span
            style={{ fontSize: FontSize.PRIMARY, fontWeight: FontWeight.BOLD }}
          >
            {title}
          </span>
        ) : (
          title
        )
      }
      // 关闭语义归一：表单类允许误触遮罩(=放弃)，只读类屏蔽误触
      maskClosable={closeBehavior === 'discard'}
      keyboard={closeBehavior === 'discard'}
      destroyOnHidden={destroyOnHidden}
      onCancel={onCancel}
      {...(onOk ? { onOk, okText, cancelText, confirmLoading } : {})}
      {...(footer !== undefined ? { footer } : {})}
      okButtonProps={{
        ...(danger ? { danger: true } : {}),
        ...okButtonProps,
      }}
      {...(cancelButtonProps ? { cancelButtonProps } : {})}
      styles={{ body: bodyOverflowStyle }}
      // antd Modal 渲染在 body portal, 需把 thin-switch 作用域类挂到模态根,
      //   否则弹窗内的 switch 落在 .thin-switch 后代作用域之外, 退回 antd 默认尺寸。
      rootClassName="thin-switch"
    >
      {description && (
        <div
          style={{
            fontSize: FontSize.SECONDARY,
            color: Colors.TEXT.SECONDARY,
            marginBottom: Spacing.LG,
          }}
        >
          {description}
        </div>
      )}
      {children}
    </Modal>
  );
}

export default SettingsModal;

/**
 * confirmDanger - 危险操作统一确认（删除/清空/查看密钥）
 *
 * 审计发现 4 处删除类确认没走 danger，误点与"取消"视觉等价，危险度错配。
 * 统一收口：okButtonProps.danger + okText 说清动作，杜绝各处自拼。
 */
export function confirmDanger(opts: {
  title: string;
  content: ReactNode;
  okText?: string;
  onOk: () => void | Promise<void>;
}) {
  Modal.confirm({
    ...opts,
    okText: opts.okText ?? '删除',
    cancelText: '取消',
    okButtonProps: { danger: true },
  });
}

/**
 * 2026-10-11 00:05 小欧 - dangerConfirm：危险确认弹框的**内容可传具体变更**。
 *
 * 为什么不在 SettingsModal 里直接挂 <SettingsModal>：Modal.confirm 是命令式 API，
 * 内容需要 ReactNode（CodeChip / label:value 行），用命令式传 ReactNode 会让调用方
 * 在模块顶层建元素、拿不到当次 state。此处只约定「变更清单 + 后果提示」两个结构化数据，
 * 由本函数内部渲染成 ReactNode —— 调用方只传数据不传元素（SLAP/DRY）。
 *
 * 单条变更与多条变更同构渲染；键名走 CodeChip 与「删除模型确认」同款，避免机器标识符
 * 与中文混排时辨识不出是标识符。
 */
export function dangerConfirm(opts: {
  title: string;
  /** 具体变更：label=键的中文名，from/to=旧值/新值 */
  changes: { label: string; from: string; to: string }[];
  /**
   * 后果说明**按变更分组**：key = changes[].label，值为该条变更自己的后果文案。
   * 2026-10-11 00:50 小欧 - 由扁平 string[] 改为按 label 索引：
   *   改 N 项时后果必须各自成组挂在对应变更下方，汇总成一个块会分不清谁对应谁。
   *   某条无后果（如"开启"方向）则该 label 不出现在本对象里，不占空间。
   */
  hintByChange?: Record<string, string[]>;
  okText?: string;
  onOk: () => void | Promise<void>;
}) {
  Modal.confirm({
    width: settingsModalWidth.confirm,
    okText: opts.okText ?? '确认保存',
    cancelText: '取消',
    okButtonProps: { danger: true },
    title: (
      <span style={{ fontSize: FontSize.PRIMARY, fontWeight: FontWeight.BOLD }}>
        {opts.title}
      </span>
    ),
    content: (
      <div style={{ fontSize: FontSize.SECONDARY }}>
        <div
          style={{
            color: Colors.TEXT.SECONDARY,
            marginBottom: Spacing.MD,
            paddingBottom: Spacing.SM,
            // 2026-10-11 00:58 小欧 - 加下边框：说明行与其下的变更组分层，
            //   否则「以下改动…」与变更行同左边距、同一灰度，读起来是一整块糊在一起。
            borderBottom: `1px solid ${Colors.BORDER.LIGHT}`,
          }}
        >
          以下改动提交后立即生效：
        </div>
        {/* 2026-10-11 00:50 小欧 - 每条变更自成一组（北京老陈："如果同时改变俩个 信息是两组 不要混排"）。
            改前两个毛病：
              ① 标签用 CodeChip，宽度随文字变 → 两条的「：」和值起始 x 对不齐，看着参差；
              ② 所有后果汇总进同一个琥珀框 → 分不清哪句后果对应哪条变更。
            改后：标签走**定宽列**（各组「：」与值同一 x），后果**挂在各自变更下方**，
            组间留 8px —— 改 N 项就是 N 个独立可读的信息组。 */}
        {opts.changes.map((c, i) => {
          const hint = opts.hintByChange?.[c.label] ?? [];
          return (
            <div
              key={c.label}
              style={{
                marginBottom: i === opts.changes.length - 1 ? 0 : 10,
                // 2026-10-11 01:02 小欧 - 整组左侧对齐到「以下改动…」那行的 x。
                //   截图复核发现说明行在 x=418、变更行在 x=458，三层左边缘不齐、读起来像阶梯。
                //   改为同一起点：说明行与变更组共享同一左边缘（content 内边距由 Modal 统一给）。
                marginLeft: 0,
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'baseline',
                  gap: Spacing.SM,
                }}
              >
                {/* 定宽标签列：不用 CodeChip，宽度随字变会导致各组值不对齐 */}
                <span
                  style={{
                    width: 88,
                    flexShrink: 0,
                    color: Colors.TEXT.STRONG,
                    fontWeight: FontWeight.BOLD,
                  }}
                >
                  {c.label}
                </span>
                <span style={{ color: Colors.TEXT.SECONDARY }}>{c.from}</span>
                <span style={{ color: Colors.TEXT.TERTIARY }}>→</span>
                <span
                  style={{ color: Colors.ERROR, fontWeight: FontWeight.BOLD }}
                >
                  {c.to}
                </span>
              </div>
              {hint.length > 0 && (
                <div
                  style={{
                    marginTop: 4,
                    // 2026-10-11 01:05 小欧 - 后果块缩进到「值列」（= 标签定宽 88 + 缝 6）。
                    //   截图复核后修正自己上一版：曾把它拉回 marginLeft:0 与标签同行 x，
                    //   结果丢了"说明从属于上面那行变更"的嵌套感，两行说明读起来像平级内容。
                    //   正确形态（北京老陈定）：一组 = 变更行 + 其下缩进的说明，二者紧挨；
                    //   组与组之间靠外层 marginBottom 拉开 —— 改 N 项就是 N 组。
                    marginLeft: 88 + Spacing.SM,
                    padding: '4px 10px',
                    background: Colors.BG.WARNING_LIGHT,
                    borderLeft: `3px solid ${Colors.WARNING}`,
                    borderRadius: `0 ${Radius.SM}px ${Radius.SM}px 0`,
                    color: Colors.TEXT.SECONDARY,
                  }}
                >
                  {hint.map((h, j) => (
                    <div key={j}>{h}</div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    ),
    // onOk 返回 Promise → antd OK 按钮自动 loading，保存期间防连点双发
    onOk: opts.onOk,
  });
}
