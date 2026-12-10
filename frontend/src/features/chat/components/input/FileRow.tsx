// 编辑历史: 2026-11-02 小欧 - 尺寸令牌: Spacing.XXL=20/Radius.CONTAINER=12/Size.HEADER_HEIGHT=43(Layout壳/NavContent/LayoutSkeleton跨文件同值收口, 零视觉差) — 小欧-2026-11-02
// 编辑历史: 2026-11-07 小欧 - Colors.BG 新增 SELECTED=#e6f4ff(antd blue-1): 文件抽屉列表行「已加入」底与左栏导航选中底共用(收口两处硬编码) — 小欧-2026-11-07
// 编辑历史: 2026-11-07 小欧: 附件列表行统一组件(勾位/类型图标/文件名/次行/☆ 收藏/⋯ 更多),
//   供「本会话附件/他会话附件/已收藏/本会话产物/合集」复用; 键盘焦点态由 active 传入; 点文件名回调预览 — 小欧-2026-11-07
// 编辑历史: 2026-11-07 小欧: 色值令牌化 —— 选中底改 Colors.BG.SELECTED, 收藏星改 Colors.WARNING(与全站警告色同源),
//   消两处硬编码 — 小欧-2026-11-07
// 编辑历史: 2026-11-07 小欧 注释清理: 去除文档号/修复序号/评审引用等过期标识, 注释语义不变 — 小欧-2026-11-07
// 编辑历史: 2026-11-11 小欧 - iconOf(kind,mime) 按类型图标 + 行内 QualityBadge(quality) — 小欧-2026-11-14
// 编辑历史: 2026-11-14 小欧 - iconOf 修 PDF 图标死代码: 原 PDF 分支在 richdoc 之后永不达; 改为按
//   mime/文件名先判 PDF, 补 name 入参(产物行无 mime 时靠 .pdf 后缀识别) — 小欧-2026-11-14
// 编辑历史: 2026-11-21 小欧 - iconOf 补 folder/link 两种形态图标: 产物新增目录与远程 URL 两类,
//   原统一落 FileOutlined 与文件不可区分 — 小欧-2026-11-21
/**
 * FileRow —— 文件抽屉的列表行（唯一实现）
 *
 * 布局：
 *   [✓/○] [类型图标] 文件名                  [☆] [⋯]
 *                    类型 · 大小 · 来源 · 相对时间
 *
 * 交互约定：整行 = 加入/移出本轮；文件名 = 预览；☆ = 收藏；⋯ = 低频操作。
 * 行内不设复选框 —— 整行就是开关，少一次"先勾选再点按钮"的往返。
 */
import React from 'react';
import { Button, Dropdown, Tooltip } from 'antd';
import type { MenuProps } from 'antd';
import {
  CheckOutlined,
  CustomerServiceOutlined,
  FileImageOutlined,
  FileOutlined,
  FilePdfOutlined,
  FileTextOutlined,
  FolderOutlined,
  LinkOutlined,
  MoreOutlined,
  StarFilled,
  StarOutlined,
  VideoCameraOutlined,
  WarningOutlined,
} from '@ant-design/icons';

import { Colors, FontSize } from '@/utils/stepStyles';
import { QualityBadge } from './QualityBadge';
import type { RefQuality } from '@/services/api/model.api';

/** 是否 PDF: mime 优先, 产物行无 mime 时退回文件名后缀 */
const isPdf = (mime: string, name: string): boolean =>
  mime === 'application/pdf' || name.toLowerCase().endsWith('.pdf');

/** 按 kind 取类型图标（record.kind 权威，mime/文件名仅兜底；线性图标，无 emoji） */
function iconOf(
  kind: string | undefined,
  mime: string,
  name: string
): React.ReactNode {
  const k =
    kind ||
    (mime.startsWith('image/') ? 'image' : isPdf(mime, name) ? 'richdoc' : '');
  if (k === 'image') return <FileImageOutlined />;
  if (k === 'video') return <VideoCameraOutlined />;
  if (k === 'audio') return <CustomerServiceOutlined />;
  if (isPdf(mime, name)) return <FilePdfOutlined />;
  if (k === 'richdoc' || k === 'text') return <FileTextOutlined />;
  // 2026-11-21 小欧 - 产物新增两种形态: 目录/远程链接各有专属图标(原统一落 FileOutlined)
  if (k === 'folder') return <FolderOutlined />;
  if (k === 'link') return <LinkOutlined />;
  return <FileOutlined />;
}

export interface FileRowProps {
  name: string;
  /** 次行说明：类型 · 大小 · 来源 · 相对时间 */
  meta: string;
  mime?: string;
  /** 附件权威类型(七类), mime 仅兜底 — 小欧-2026-11-11 */
  kind?: string;
  /** 当前模型对该内容类型的引用质量(ref_quality_map 只读索引) — 小欧-2026-11-14 */
  capQuality?: RefQuality;
  /** 已加入本轮 */
  added?: boolean;
  /** 已收藏（同 sha 存在全局行） */
  favorited?: boolean;
  /** 失效：磁盘文件已不存在 */
  invalid?: boolean;
  /** 键盘高亮行 */
  active?: boolean;
  /** 收藏按钮是否可点（失效/无会话时置灰） */
  starDisabled?: boolean;
  onToggle: () => void;
  onPreview?: () => void;
  onStar?: () => void;
  moreItems?: MenuProps['items'];
  onMoreClick?: (key: string) => void;
  rowRef?: (el: HTMLDivElement | null) => void;
}

const metaStyle: React.CSSProperties = {
  fontSize: FontSize.SECONDARY,
  color: Colors.TEXT.SECONDARY,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
};

const FileRow: React.FC<FileRowProps> = ({
  name,
  meta,
  mime = '',
  kind,
  capQuality,
  added = false,
  favorited = false,
  invalid = false,
  active = false,
  starDisabled = false,
  onToggle,
  onPreview,
  onStar,
  moreItems,
  onMoreClick,
  rowRef,
}) => (
  <div
    ref={rowRef}
    role="button"
    tabIndex={-1}
    onClick={onToggle}
    style={{
      display: 'flex',
      alignItems: 'center',
      gap: 8,
      padding: '6px 8px',
      borderRadius: 6,
      cursor: 'pointer',
      opacity: invalid ? 0.6 : 1,
      background: added
        ? Colors.BG.SELECTED
        : active
          ? Colors.BG.HOVER
          : 'transparent',
      borderLeft: added
        ? `2px solid ${Colors.PRIMARY}`
        : '2px solid transparent',
      outline: active ? `1px solid ${Colors.PRIMARY}` : 'none',
    }}
  >
    <span
      style={{
        width: 16,
        flexShrink: 0,
        textAlign: 'center',
        color: added ? Colors.PRIMARY : Colors.TEXT.SECONDARY,
        fontSize: FontSize.SECONDARY,
      }}
    >
      {added ? <CheckOutlined /> : '○'}
    </span>
    <span style={{ color: Colors.TEXT.SECONDARY, flexShrink: 0 }}>
      {invalid ? (
        <WarningOutlined style={{ color: Colors.ERROR_TEXT }} />
      ) : (
        iconOf(kind, mime, name)
      )}
    </span>
    <div style={{ flex: 1, minWidth: 0 }}>
      <div
        onClick={(e) => {
          if (!onPreview) return;
          e.stopPropagation();
          onPreview();
        }}
        title={onPreview ? '预览' : undefined}
        style={{
          fontSize: FontSize.PRIMARY,
          color: Colors.TEXT.STRONG,
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          whiteSpace: 'nowrap',
          cursor: onPreview ? 'pointer' : 'inherit',
        }}
      >
        {name}
      </div>
      <div style={metaStyle}>
        {invalid ? (
          <span style={{ color: Colors.ERROR_TEXT }}>源文件已不存在</span>
        ) : (
          <span
            style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
          >
            {meta}
            {added ? ' · 已加入' : ''}
            {capQuality && <QualityBadge quality={capQuality} />}
          </span>
        )}
      </div>
    </div>
    <Tooltip title={favorited ? '取消收藏' : '收藏（1 击，跨会话可用）'}>
      <Button
        type="text"
        size="small"
        disabled={starDisabled || invalid}
        aria-label={favorited ? '取消收藏' : '收藏'}
        icon={
          favorited ? (
            <StarFilled style={{ color: Colors.WARNING }} />
          ) : (
            <StarOutlined style={{ color: Colors.TEXT.SECONDARY }} />
          )
        }
        onClick={(e) => {
          e.stopPropagation();
          onStar?.();
        }}
      />
    </Tooltip>
    {moreItems && moreItems.length > 0 && (
      <Dropdown
        trigger={['click']}
        menu={{
          items: moreItems,
          onClick: ({ key, domEvent }) => {
            domEvent.stopPropagation();
            onMoreClick?.(key);
          },
        }}
      >
        <Button
          type="text"
          size="small"
          aria-label="更多操作"
          icon={<MoreOutlined />}
          onClick={(e) => e.stopPropagation()}
        />
      </Dropdown>
    )}
  </div>
);

export { FileRow };
