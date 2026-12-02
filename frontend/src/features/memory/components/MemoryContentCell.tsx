// 编辑历史: 2026-12-02 22:24:46 小欧 - 新建: 记忆内容单元格(完整折行不截断, 主文本色),
//   从候选队列/条目表两处重复的 span 渲染抽取(DRY); 后端 title 缺省取 content[:40], 故只显示 content 一次。
import React from 'react';
import { Colors, FontSize } from '@/utils/stepStyles';

/** 记忆内容单元格: 完整折行显示全文, 不省略。候选队列/条目表共用。 */
export const MemoryContentCell: React.FC<{ content: string }> = ({
  content,
}) => (
  <span
    style={{
      color: Colors.TEXT.STRONG,
      fontSize: FontSize.SECONDARY,
      wordBreak: 'break-word',
    }}
  >
    {content}
  </span>
);
