// 编辑历史: 2026-09-01 小欧 - prettier格式统一: 修复引号风格(双→单)、字符串字面量统一单引号, 防止格式再次出错
// 编辑历史: 2026-11-13 商量 - 字号归位: 硬编码 fontSize 12 → FontSize.SECONDARY(阶梯唯一真源), import 同步补 FontSize — 商量-2026-11-13
import React, { useState, useEffect } from 'react';
import { Card, Tag, Button, Input } from 'antd';
import { FontSize } from '@/utils/stepStyles';
import { healthApi, type EchoResponse } from '../../services/api/health.api';
import { handleError, showSuccess, ErrorType } from '@/services/error/handler';

const HealthCheck: React.FC = () => {
  const [status, setStatus] = useState<string>('checking');
  const [version, setVersion] = useState<string>('');
  const [testMessage, setTestMessage] = useState<string>('');
  const [echoResponse, setEchoResponse] = useState<EchoResponse | null>(null);

  useEffect(() => {
    checkHealth();
  }, []);

  const checkHealth = async () => {
    try {
      // 2026-11-02 小欧 - 本页是 /health 的第三个消费者(调试面板, 用户主动点"重新检查");
      //   探活本身已 _silent 不弹全局 toast, 这里按本页语境自行提示, 不参与顶栏胶囊 — 小欧-2026-11-02
      const data = await healthApi.checkHealth();
      setStatus(data.status);
      setVersion(data.version);
    } catch (error) {
      setStatus('error');
      // 2026-08-27 小欧 修复: 健康检查失败不再静默吞掉, 统一进入错误处理中心通知用户
      handleError(error, {
        message: '系统健康检查失败，请确认后端服务已启动',
      });
    }
  };

  const handleEchoTest = async () => {
    if (!testMessage.trim()) {
      handleError({ message: '请输入测试消息', error_type: ErrorType.WARNING });
      return;
    }

    try {
      const response = await healthApi.echo(testMessage);
      setEchoResponse(response);
      showSuccess('通信测试成功');
    } catch (error) {
      handleError(error, { message: '通信测试失败' });
      console.error('Echo test failed:', error);
    }
  };

  return (
    <Card title="系统状态" style={{ marginBottom: 16 }}>
      <div style={{ marginBottom: 16 }}>
        <span style={{ marginRight: 8 }}>后端状态:</span>
        {status === 'ok' || status === 'healthy' ? (
          <Tag color="success">正常</Tag>
        ) : status === 'checking' ? (
          <Tag color="processing">检查中...</Tag>
        ) : (
          <Tag color="error">异常</Tag>
        )}
        {version && <span style={{ marginLeft: 16 }}>版本: {version}</span>}
      </div>

      <div style={{ marginBottom: 16 }}>
        <h4>通信测试</h4>
        <Input
          placeholder="输入测试消息"
          value={testMessage}
          onChange={(e) => setTestMessage(e.target.value)}
          style={{ width: 300, marginRight: 8 }}
          onPressEnter={handleEchoTest}
        />
        <Button type="primary" onClick={handleEchoTest}>
          发送测试
        </Button>
      </div>

      {echoResponse && (
        <div style={{ background: '#f6ffed', padding: 12, borderRadius: 4 }}>
          <div>
            <strong>后端回复:</strong> {echoResponse.received}
          </div>
          <div
            style={{
              fontSize: FontSize.SECONDARY,
              color: '#666',
              marginTop: 4,
            }}
          >
            时间戳: {new Date(echoResponse.timestamp).toLocaleString()}
          </div>
        </div>
      )}

      <Button onClick={checkHealth} style={{ marginTop: 16 }}>
        重新检查
      </Button>
    </Card>
  );
};

export default HealthCheck;
