/** PillTip - 顶栏胶囊 Tooltip 骨架: 状态点+标题/副说明/分隔线/对齐键值/明细条目/动作出路(三胶囊共用)。 @author 小欧 @date 2026-11-02 */
// 编辑历史: 2026-11-02 小欧 - 新建: 两胶囊 Tip 统一骨架(北京老陈令: 按高级设计师水准重做视觉), 全令牌零硬编码色值 — 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 版式定稿: 白色卡片浮层(浅底文字令牌), 字号收14/12两档, 键值行改栅格40px对齐 — 小欧-2026-11-02
// 编辑历史: 2026-12-07 小欧 - 新增可选 sections 分区列表变体(作 Popover 内容), 不传保持原行为
// 编辑历史: 2026-12-11 小许 - UI 审查整改: minWidth 用 min() 防极窄屏撑破; 分组小标题 TERTIARY(2.85:1)→MUTED(5.74:1); ok 状态点改 PILL_SUCCESS 深绿(2.27→5.59:1) - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - ok 状态点色收敛至 tone.ts 的 TONE_COLOR 单源(深绿), 本文件不再自带第二真源三元式 - 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改: 动作改原生 button(Enter/Space 与焦点样式原生可达, 内边距扩命中区); 键值行支持全文 title 提示(截断值可看全) — 小欧-2026-12-12
// 编辑历史: 2026-12-17 小欧 - 键值行新增 pre 选项(whiteSpace: pre-line): 后台 shell 尾部预览等多行值保留换行, 不再被压平 — 小欧-2026-12-17
import React, { type CSSProperties } from 'react';
import {
  Spacing,
  FontSize,
  FontWeight,
  Colors,
  BorderWidth,
  FontFamily,
  Radius,
} from '../../utils/stepStyles';
import { TONE_COLOR, type Tone } from '../../utils/tone';

// 2026-11-02 小欧 - 浮层版式常量: 宽度区间/标签列宽(4字48px+留白, 服务胶囊"循环延迟/运行时长"须容得下)/状态点径/行高比 — 小欧-2026-11-02
const TIP_MIN_W = 240;
/** 内容最大宽, 胶囊侧据此算浮层根宽上限(antd 根节点默认 250px 会提前折行) — 2026-11-02 小欧 */
export const PILL_TIP_MAX_W = 320;
/** 浮层根宽上限: 内容宽+左右padding+描边; 三个胶囊共用同一算法 — 2026-11-02 小欧 */
export const PILL_TIP_ROOT_MAX_W =
  PILL_TIP_MAX_W + Spacing.LG * 2 + BorderWidth.THIN * 2;
const LABEL_COL_W = 56;
const DOT_SIZE = 8;
const LINE_HEIGHT = 1.6;

export interface PillTipRow {
  label: string;
  value: string;
  /** 地址/ID 等机器可读值走等宽字体并可选中复制 */
  mono?: boolean;
  /** 分组小标题: 与上一行不同则先渲染一条分组条(值缺省=不分组, 配置胶囊沿用) — 2026-11-02 小欧 */
  group?: string;
  /** 值异常时的语义色(正常值不着色, 保持灰阶克制) — 2026-11-02 小欧 */
  tone?: Exclude<Tone, 'neutral'>;
  /** 全文提示(值被截断时悬停看全, 如所属任务名/命令) — 小欧 2026-12-12 */
  title?: string;
  /** 值保留换行渲染(whiteSpace: pre-line): 多行采样文本不压平 — 小欧-2026-12-17 */
  pre?: boolean;
}

export interface PillTipItem {
  text: string;
  /** 缺省=普通说明, 只有真告警才给颜色 — 2026-11-02 小欧 */
  tone?: 'warn' | 'error';
}

export interface PillTipAction {
  label: string;
  onAction: () => void;
}

/** 分区列表变体(作 Popover 内容): 每区带小标题 + 键值行, 供一二级分区卡片 */
export interface PillTipSection {
  title: string;
  rows: PillTipRow[];
}

interface PillTipProps {
  tone: Tone;
  title: string;
  subtitle?: string;
  rows?: PillTipRow[];
  items?: PillTipItem[];
  sections?: PillTipSection[];
  action?: PillTipAction;
}

const RULE_STYLE: CSSProperties = {
  height: BorderWidth.THIN,
  background: Colors.BORDER.LIGHT,
  margin: `${Spacing.SM}px 0`,
};

// 2026-11-02 小欧 - 白底浮层小字对比度: 标签用 MUTED(#666, 5.7:1)、副说明用 PRIMARY(#595959, 7:1), 均达 AA — 小欧-2026-11-02
const LABEL_STYLE: CSSProperties = {
  fontSize: FontSize.SECONDARY,
  color: Colors.TEXT.MUTED,
};

export const PillTip: React.FC<PillTipProps> = ({
  tone,
  title,
  subtitle,
  rows,
  items,
  sections,
  action,
}) => (
  <div
    style={{
      minWidth: `min(${TIP_MIN_W}px, calc(100vw - 32px))`,
      maxWidth: PILL_TIP_MAX_W,
    }}
  >
    {/* 标题行: 状态点与文案同一基线, 点色即状态语义 */}
    <div style={{ display: 'flex', alignItems: 'center', gap: Spacing.SM }}>
      <span
        style={{
          width: DOT_SIZE,
          height: DOT_SIZE,
          borderRadius: '50%',
          background: TONE_COLOR[tone], // 2026-12-12 小欧 - 点色单源走 TONE_COLOR(ok 深绿在 tone.ts 收敛)
          flex: '0 0 auto',
        }}
      />
      <span
        title={title}
        style={{
          fontSize: FontSize.PRIMARY,
          fontWeight: FontWeight.BOLD,
          color: Colors.TEXT.STRONG,
          letterSpacing: 0.2,
        }}
      >
        {title}
      </span>
    </div>

    {subtitle && (
      <div
        style={{
          marginTop: Spacing.XS,
          fontSize: FontSize.SECONDARY,
          color: Colors.TEXT.PRIMARY,
          lineHeight: LINE_HEIGHT,
        }}
      >
        {subtitle}
      </div>
    )}

    {!!rows?.length && (
      <>
        <div style={RULE_STYLE} />
        {rows.map((row, idx) => {
          // 2026-11-02 小欧 - 分组条: 只在组名变化时出现, 首组不加上边距(分隔线已隔开)
          const showGroup = !!row.group && row.group !== rows[idx - 1]?.group;
          return (
            <React.Fragment key={`${row.label}-${idx}`}>
              {showGroup && (
                <div
                  style={{
                    marginTop: idx === 0 ? 0 : Spacing.MD,
                    marginBottom: Spacing.XS / 2,
                    fontSize: FontSize.SECONDARY,
                    color: Colors.TEXT.MUTED,
                    letterSpacing: 0.4,
                  }}
                >
                  {row.group}
                </div>
              )}
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: `${LABEL_COL_W}px 1fr`,
                  alignItems: 'baseline',
                  lineHeight: LINE_HEIGHT,
                }}
              >
                <span style={LABEL_STYLE}>{row.label}</span>
                <span
                  title={row.title}
                  style={{
                    fontSize: row.mono ? FontSize.CODE : FontSize.SECONDARY,
                    fontFamily: row.mono ? FontFamily.MONO : undefined,
                    color: row.tone ? TONE_COLOR[row.tone] : Colors.TEXT.STRONG,
                    fontVariantNumeric: 'tabular-nums',
                    overflowWrap: 'anywhere',
                    userSelect: 'text',
                    whiteSpace: row.pre ? 'pre-line' : undefined, // 2026-12-17 小欧 - 多行值保留换行
                  }}
                >
                  {row.value}
                </span>
              </div>
            </React.Fragment>
          );
        })}
      </>
    )}

    {!!items?.length && (
      <>
        <div style={RULE_STYLE} />
        {items.map((item, idx) => (
          <div
            key={idx}
            style={{
              display: 'flex',
              gap: Spacing.SM,
              lineHeight: LINE_HEIGHT,
            }}
          >
            <span
              style={{
                color: item.tone ? TONE_COLOR[item.tone] : Colors.TEXT.TERTIARY,
              }}
            >
              •
            </span>
            <span
              style={{
                fontSize: FontSize.SECONDARY,
                color: Colors.TEXT.PRIMARY,
              }}
            >
              {item.text}
            </span>
          </div>
        ))}
      </>
    )}

    {!!sections?.length &&
      sections.map((sec) => (
        <React.Fragment key={sec.title}>
          <div style={RULE_STYLE} />
          <div
            style={{
              fontSize: FontSize.SECONDARY,
              color: Colors.TEXT.PRIMARY,
              letterSpacing: 0.4,
              marginBottom: Spacing.XS / 2,
            }}
          >
            {sec.title}
          </div>
          {sec.rows.map((row, ridx) => (
            <div
              key={`${row.label}-${ridx}`}
              style={{
                display: 'grid',
                gridTemplateColumns: `${LABEL_COL_W}px 1fr`,
                alignItems: 'baseline',
                lineHeight: LINE_HEIGHT,
              }}
            >
              <span style={LABEL_STYLE}>{row.label}</span>
              <span
                title={row.title}
                style={{
                  fontSize: row.mono ? FontSize.CODE : FontSize.SECONDARY,
                  fontFamily: row.mono ? FontFamily.MONO : undefined,
                  color: row.tone ? TONE_COLOR[row.tone] : Colors.TEXT.STRONG,
                  fontVariantNumeric: 'tabular-nums',
                  overflowWrap: 'anywhere',
                  userSelect: 'text',
                  whiteSpace: row.pre ? 'pre-line' : undefined, // 2026-12-17 小欧 - 多行值保留换行
                }}
              >
                {row.value}
              </span>
            </div>
          ))}
        </React.Fragment>
      ))}

    {action && (
      <>
        <div style={RULE_STYLE} />
        <button
          type="button"
          aria-label={action.label}
          onClick={(e) => {
            e.stopPropagation();
            action.onAction();
          }}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: Spacing.XS,
            padding: `${Spacing.XS}px ${Spacing.SM}px`,
            margin: `-${Spacing.XS}px -${Spacing.SM}px`,
            background: 'none',
            border: 'none',
            borderRadius: Radius.SM,
            fontFamily: 'inherit',
            fontSize: FontSize.SECONDARY,
            fontWeight: FontWeight.MEDIUM,
            // 2026-11-02 小欧 - 动作链接用 INFO(#096dd9, 白底5.05:1达AA), PRIMARY(#1677ff)仅4.10:1不达 — 小欧-2026-11-02
            color: Colors.INFO,
            cursor: 'pointer',
          }}
        >
          {action.label}
          <span aria-hidden>→</span>
        </button>
      </>
    )}
  </div>
);
