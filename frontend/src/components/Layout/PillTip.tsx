/** PillTip - 顶栏胶囊 Tooltip 骨架: 状态点+标题/副说明/分隔线/对齐键值/明细条目/动作出路(三胶囊共用)。 @author 小欧 @date 2026-11-02 */
// 编辑历史: 2026-11-02 小欧 - 新建: 两胶囊 Tip 统一骨架(北京老陈令: 按高级设计师水准重做视觉), 全令牌零硬编码色值 — 小欧-2026-11-02
// 编辑历史: 2026-11-02 小欧 - 版式定稿: 白色卡片浮层(浅底文字令牌), 字号收14/12两档, 键值行改栅格40px对齐 — 小欧-2026-11-02
// 编辑历史: 2026-12-07 小欧 - 新增可选 sections 分区列表变体(作 Popover 内容), 不传保持原行为
// 编辑历史: 2026-12-11 小许 - UI 审查整改: minWidth 用 min() 防极窄屏撑破; 分组小标题 TERTIARY(2.85:1)→MUTED(5.74:1); ok 状态点改 PILL_SUCCESS 深绿(2.27→5.59:1) - 小许-2026-12-11
// 编辑历史: 2026-12-12 小欧 - ok 状态点色收敛至 tone.ts 的 TONE_COLOR 单源(深绿), 本文件不再自带第二真源三元式 - 小欧-2026-12-12
// 编辑历史: 2026-12-12 小欧 - UI 审查整改: 动作改原生 button(Enter/Space 与焦点样式原生可达, 内边距扩命中区); 键值行支持全文 title 提示(截断值可看全) — 小欧-2026-12-12
// 编辑历史: 2026-12-17 小欧 - 键值行新增 pre 选项(whiteSpace: pre-line): 后台 shell 尾部预览等多行值保留换行, 不再被压平 — 小欧-2026-12-17
// 编辑历史: 2026-12-17 小强 - 标签列宽随最长标签自适应(48~88px, 中文12/西文7估算); 标题行长标题可断行状态点对齐首行; 分区标题加粗强色; 键值行加 XS 行距 — 小强-2026-12-17
// 编辑历史: 2026-12-17 小强 - 会审整改L1/L2/M2: 标签列宽每次渲染只算一次(原每行重扫); 估算改文本宽+XS 呼吸(去与 grid columnGap 双计的 MD), 注释改实(≥8 汉字仍折行); 删零生产者的 pre 字段与两处三元 — 小强-2026-12-17
// 编辑历史: 2026-12-18 小欧 - 新增可选 titleAction 标题行右侧插槽(缺省不渲染, 供浮层首行右侧放工具停止钮) — 小欧-2026-12-18
// 编辑历史: 2026-12-20 小欧 - 新增行级 foldable(默认折三行可展开, 仅视觉折叠不丢数据)与标题 titleFull(短显+悬停全文)选项, 缺省保持原行为 — 小欧-2026-12-20
// 编辑历史: 2026-12-20 小欧 - UI 整改: sections 分区行渲染补 foldable 分支(与主 rows 区同机制, 修二级区长值折叠声明失效); PillTipSection 新增 badges 计数徽章组(纯计数并排浅底 chip, 与键值行拉开信息密度层级) — 小欧-2026-12-20
import React, {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from 'react';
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
const LABEL_COL_MIN_W = 48;
const LABEL_COL_MAX_W = 88;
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
  /** 长文本默认折三行、可展开全文(仅视觉折叠, 数据不丢) — 小欧-2026-12-20 */
  foldable?: boolean;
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

/** 分区列表变体(作 Popover 内容): 每区带小标题 + 键值行 + 可选计数徽章组, 供一二级分区卡片 */
export interface PillTipSection {
  title: string;
  rows: PillTipRow[];
  /** 计数徽章组: 纯计数信息(如 LLM轮数/工具调用)并排浅底 chip 置分区标题下, 与键值行拉开信息密度层级 — 小欧-2026-12-20 */
  badges?: { label: string; value: string }[];
}

/** 标签列宽随信息自适应: 按全部行最长标签估算(中文 12px/字、西文 7px/字)+XS 呼吸, 钳制 48~88; 48 保证短标签列不塌, 88 内 7 汉字不折行(≥8 汉字在内容上限宽内折行, 不硬撑破浮层) — 小强-2026-12-17 */
const labelColumnWidth = (
  rows: PillTipRow[] | undefined,
  sections: PillTipSection[] | undefined
): number => {
  const labels = [
    ...(rows ?? []).map((r) => r.label),
    ...(sections ?? []).flatMap((s) => s.rows.map((r) => r.label)),
  ];
  const widest = labels.reduce(
    (max, label) =>
      Math.max(
        max,
        [...label].reduce((w, c) => w + (c.charCodeAt(0) > 255 ? 12 : 7), 0)
      ),
    0
  );
  return Math.min(
    LABEL_COL_MAX_W,
    Math.max(LABEL_COL_MIN_W, widest + Spacing.XS)
  );
};

interface PillTipProps {
  tone: Tone;
  title: string;
  /** 标题悬停全文(显示可短, title 属性放全文); 不传=与 title 相同 — 小欧-2026-12-20 */
  titleFull?: string;
  /** 标题行右侧插槽(渲染在状态点+标题同一行末尾); 不传=原行为 — 小欧-2026-12-18 */
  titleAction?: ReactNode;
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

/** 折叠行默认可见行数(展开后全文) — 小欧-2026-12-20 */
const FOLD_LINES = 3;

/** 可折叠长文本: 默认 -webkit-line-clamp 折三行, 展开看全文; 不改变数据, 只改视觉高度 */
const FoldableValue: React.FC<{ text: string }> = ({ text }) => {
  const [open, setOpen] = useState(false);
  const [overflows, setOverflows] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (el) setOverflows(el.scrollHeight > el.clientHeight + 1);
  }, [text, open]);
  return (
    <>
      <span
        ref={ref}
        style={
          open
            ? { whiteSpace: 'pre-wrap' }
            : {
                display: '-webkit-box',
                WebkitLineClamp: FOLD_LINES,
                WebkitBoxOrient: 'vertical',
                overflow: 'hidden',
                whiteSpace: 'pre-wrap',
              }
        }
      >
        {text}
      </span>
      {(overflows || open) && (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          style={{
            marginLeft: Spacing.XS,
            padding: 0,
            border: 'none',
            background: 'none',
            color: Colors.PRIMARY,
            cursor: 'pointer',
            font: 'inherit',
          }}
        >
          {open ? '收起' : '展开'}
        </button>
      )}
    </>
  );
};

export const PillTip: React.FC<PillTipProps> = ({
  tone,
  title,
  titleFull,
  titleAction,
  subtitle,
  rows,
  items,
  sections,
  action,
}) => {
  const labelWidth = labelColumnWidth(rows, sections);
  return (
    <div
      style={{
        minWidth: `min(${TIP_MIN_W}px, calc(100vw - 32px))`,
        maxWidth: PILL_TIP_MAX_W,
      }}
    >
      {/* 标题行: 状态点与文案同一基线, 点色即状态语义 */}
      <div
        style={{ display: 'flex', alignItems: 'flex-start', gap: Spacing.SM }}
      >
        <span
          style={{
            width: DOT_SIZE,
            height: DOT_SIZE,
            borderRadius: '50%',
            background: TONE_COLOR[tone], // 2026-12-12 小欧 - 点色单源走 TONE_COLOR(ok 深绿在 tone.ts 收敛)
            flex: '0 0 auto',
            marginTop: Spacing.XS, // 长标题折行时状态点与首行对齐(不随标题居中漂移) — 小强-2026-12-17
          }}
        />
        <span
          title={titleFull ?? title}
          style={{
            flex: 1,
            minWidth: 0,
            overflowWrap: 'anywhere', // 长任务名在窄浮层内断行不撑破根宽 — 小强-2026-12-17
            fontSize: FontSize.PRIMARY,
            fontWeight: FontWeight.BOLD,
            color: Colors.TEXT.STRONG,
            letterSpacing: 0.2,
          }}
        >
          {title}
        </span>
        {titleAction && <span style={{ flex: '0 0 auto' }}>{titleAction}</span>}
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
                    gridTemplateColumns: `${labelWidth}px 1fr`,
                    columnGap: Spacing.SM,
                    alignItems: 'baseline',
                    lineHeight: LINE_HEIGHT,
                    marginTop: idx === 0 ? 0 : Spacing.XS, // 行距呼吸: 多行信息不成面墙 — 小强-2026-12-17
                  }}
                >
                  <span style={LABEL_STYLE}>{row.label}</span>
                  <span
                    title={row.title}
                    style={{
                      fontSize: row.mono ? FontSize.CODE : FontSize.SECONDARY,
                      fontFamily: row.mono ? FontFamily.MONO : undefined,
                      color: row.tone
                        ? TONE_COLOR[row.tone]
                        : Colors.TEXT.STRONG,
                      fontVariantNumeric: 'tabular-nums',
                      overflowWrap: 'anywhere',
                      userSelect: 'text',
                    }}
                  >
                    {row.foldable ? (
                      <FoldableValue text={row.value} />
                    ) : (
                      row.value
                    )}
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
                  color: item.tone
                    ? TONE_COLOR[item.tone]
                    : Colors.TEXT.TERTIARY,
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
                fontWeight: FontWeight.BOLD, // 分区标题加粗强色, 与行标签(常规 MUTED)拉开层级 — 小强-2026-12-17
                color: Colors.TEXT.STRONG,
                letterSpacing: 0.4,
                marginBottom: Spacing.XS / 2,
              }}
            >
              {sec.title}
            </div>
            {/* 计数徽章组: 并排浅底 chip(标签灰+数值加粗), 纯计数信息高密度扫视 — 小欧-2026-12-20 */}
            {sec.badges?.length ? (
              <div
                style={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  gap: Spacing.XS,
                  marginBottom: Spacing.XS,
                }}
              >
                {sec.badges.map((b) => (
                  <span
                    key={b.label}
                    style={{
                      padding: `1px ${Spacing.SM}px`,
                      borderRadius: Radius.SM,
                      background: Colors.BG.TERTIARY,
                      fontSize: FontSize.SECONDARY,
                      color: Colors.TEXT.PRIMARY,
                      fontVariantNumeric: 'tabular-nums',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {b.label}{' '}
                    <span
                      style={{
                        fontWeight: FontWeight.BOLD,
                        color: Colors.TEXT.STRONG,
                      }}
                    >
                      {b.value}
                    </span>
                  </span>
                ))}
              </div>
            ) : null}
            {sec.rows.map((row, ridx) => (
              <div
                key={`${row.label}-${ridx}`}
                style={{
                  display: 'grid',
                  gridTemplateColumns: `${labelWidth}px 1fr`,
                  columnGap: Spacing.SM,
                  alignItems: 'baseline',
                  lineHeight: LINE_HEIGHT,
                  marginTop: ridx === 0 ? 0 : Spacing.XS,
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
                  }}
                >
                  {/* 分区行补 foldable 分支(与主 rows 区同机制, 修二级区长值折叠声明失效) — 小欧-2026-12-20 */}
                  {row.foldable ? (
                    <FoldableValue text={row.value} />
                  ) : (
                    row.value
                  )}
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
};
