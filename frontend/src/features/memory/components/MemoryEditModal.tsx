// 编辑历史: 2026-12-03 小欧 - 新建: 记忆条目编辑弹窗(标题/正文/主题), 提交走 revise 候选制修正,
//   成功/失败文案由父组件按后端 change_type/reason 如实提示, 弹窗只负责收集字段与校验非空。
// 编辑历史: 2026-12-21 小欧 - 补登近10天变更条目: 记忆页浮层尺寸归拢(值零变化, 12-19), 仅补登历史条目, 行为不变 — 小欧-2026-12-21

import React, { useEffect } from 'react';
import { Form, Input, Modal } from 'antd';
import { MEMORY_POPOVER } from '@/features/memory/constants/memoryPopoverSizes';
import type { MemoryItem } from '@/services/api/memory.api';

export interface MemoryEditValues {
  title: string;
  content: string;
  subject: string;
}

interface Props {
  item: MemoryItem | null;
  open: boolean;
  submitting: boolean;
  onCancel: () => void;
  onSubmit: (values: MemoryEditValues) => void;
}

export const MemoryEditModal: React.FC<Props> = ({
  item,
  open,
  submitting,
  onCancel,
  onSubmit,
}) => {
  const [form] = Form.useForm<MemoryEditValues>();

  useEffect(() => {
    if (open && item) {
      form.setFieldsValue({
        title: item.title,
        content: item.content,
        subject: item.subject ?? '',
      });
    }
  }, [open, item, form]);

  return (
    <Modal
      open={open}
      title="编辑记忆条目"
      okText="保存"
      cancelText="取消"
      confirmLoading={submitting}
      onCancel={onCancel}
      onOk={() => form.submit()}
      width={MEMORY_POPOVER.EDIT_MODAL_W}
    >
      <Form form={form} layout="vertical" preserve={false} onFinish={onSubmit}>
        <Form.Item
          name="title"
          label="标题"
          rules={[{ required: true, message: '标题不能为空' }]}
        >
          <Input maxLength={200} placeholder="一句话概括这条记忆" />
        </Form.Item>
        <Form.Item
          name="content"
          label="正文"
          rules={[{ required: true, message: '正文不能为空' }]}
        >
          <Input.TextArea
            autoSize={{ minRows: 4, maxRows: 12 }}
            maxLength={4000}
            showCount
            placeholder="记忆的完整内容"
          />
        </Form.Item>
        <Form.Item
          name="subject"
          label="主题（可选）"
          tooltip="用于同主题冲突消解与扩召回；建议写成「实体+属性」，留空则清除"
        >
          <Input maxLength={100} placeholder="如：构建命令、Python 版本" />
        </Form.Item>
      </Form>
    </Modal>
  );
};
