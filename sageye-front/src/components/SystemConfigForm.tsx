import React, { useEffect, useState } from 'react';
import { CameraRuntimeStatus, SystemConfig } from '../types';
import { fetchCameraSyncStatus } from '../utils/api';
import { Save, RotateCcw, Server, Camera, RefreshCw } from 'lucide-react';

interface SystemConfigFormProps {
  initialConfig: SystemConfig;
  detectionRunning: boolean;
  onSave: (config: SystemConfig) => void | Promise<void>;
  onReset: () => void;
  onDetectionToggle: (running: boolean) => void;
}

const STATUS_LABELS: Record<CameraRuntimeStatus['status'], string> = {
  online: '在线',
  offline: '离线',
  disabled: '未配置',
};

const STATUS_CLASSES: Record<CameraRuntimeStatus['status'], string> = {
  online: 'text-emerald-500 bg-emerald-500/10 border-emerald-500/20',
  offline: 'text-orange-500 bg-orange-500/10 border-orange-500/20',
  disabled: 'text-app-muted bg-app-surface-subtle border-app-border-subtle',
};

const SystemConfigForm: React.FC<SystemConfigFormProps> = ({
  initialConfig,
  detectionRunning,
  onSave,
  onReset,
  onDetectionToggle,
}) => {
  const [config, setConfig] = useState<SystemConfig>(initialConfig);
  const [cameraStatus, setCameraStatus] = useState<CameraRuntimeStatus[]>([]);
  const [discoveredIps, setDiscoveredIps] = useState<string[]>([]);
  const [extraIps, setExtraIps] = useState<string[]>([]);
  const [scanning, setScanning] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setConfig(initialConfig);
  }, [initialConfig]);

  const refreshCameraStatus = async () => {
    setScanning(true);
    try {
      const status = await fetchCameraSyncStatus();
      setCameraStatus(status.perCamera ?? []);
      setDiscoveredIps(status.discovered.map(item => item.ip));
      setExtraIps(status.extra ?? []);
    } catch (error) {
      console.error(error);
    } finally {
      setScanning(false);
    }
  };

  useEffect(() => {
    void refreshCameraStatus();
  }, []);

  const statusById = Object.fromEntries(cameraStatus.map(item => [item.id, item]));

  const handleCameraIpChange = (id: string, ip: string) => {
    setConfig(prev => ({
      ...prev,
      cameras: prev.cameras.map(cam => (cam.id === id ? { ...cam, ip } : cam)),
    }));
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await onSave(config);
      await refreshCameraStatus();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="h-full flex flex-col min-h-0">
      <div className="flex-1 min-h-0 overflow-y-auto pr-1 custom-scrollbar space-y-3">
        <div className="bg-app-surface-muted rounded-lg border border-app-border overflow-hidden shadow-app">
          <div className="px-6 py-3.5 bg-app-surface-subtle border-b border-app-border flex items-center gap-2">
            <Server size={18} className="text-app-accent" />
            <h3 className="font-semibold text-base text-app-foreground">工况机配置</h3>
          </div>
          <div className="p-6 flex items-end gap-8">
            <div className="flex-1 min-w-0">
              <label className="block text-sm font-medium text-app-muted mb-2">工况机编号</label>
              <input
                type="text"
                value={config.industrialPcId}
                onChange={(e) => setConfig(prev => ({ ...prev, industrialPcId: e.target.value }))}
                className="w-full max-w-md bg-app-input border border-app-border rounded-lg px-4 py-3 text-app-foreground focus:outline-none focus:ring-2 focus:ring-app-primary/50"
                placeholder="例如 15#-1-1"
              />
            </div>
            <div className="flex flex-col items-end gap-2 shrink-0 pb-1">
              <span className="text-sm font-medium text-app-muted">开始检测</span>
              <button
                type="button"
                role="switch"
                aria-checked={detectionRunning}
                onClick={() => onDetectionToggle(!detectionRunning)}
                className={`relative w-14 h-7 rounded-full transition-colors ${
                  detectionRunning ? 'bg-app-primary' : 'bg-app-muted/40'
                }`}
              >
                <span
                  className={`absolute top-0.5 left-0.5 w-6 h-6 bg-white rounded-full shadow transition-transform ${
                    detectionRunning ? 'translate-x-7' : 'translate-x-0'
                  }`}
                />
              </button>
            </div>
          </div>
        </div>

        <div className="bg-app-surface-muted rounded-lg border border-app-border overflow-hidden shadow-app">
          <div className="px-6 py-3.5 bg-app-surface-subtle border-b border-app-border flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Camera size={18} className="text-emerald-500" />
              <h3 className="font-semibold text-base text-app-foreground">摄像头 IP 配置</h3>
            </div>
            <button
              type="button"
              onClick={() => void refreshCameraStatus()}
              disabled={scanning}
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-md text-sm font-medium border border-app-border text-app-foreground hover:bg-app-surface-subtle disabled:opacity-60"
            >
              <RefreshCw size={16} className={scanning ? 'animate-spin' : ''} />
              扫描在线相机
            </button>
          </div>
          <div className="px-6 pt-4 pb-2">
            <p className="text-xs text-app-muted">
              配置会与后端检测流水线联动：保存后按此处 IP 匹配相机名称与位置。留空表示该工位未启用。
            </p>
            {discoveredIps.length > 0 && (
              <p className="text-xs text-app-muted mt-2">
                当前在线 IP：
                <span className="font-mono text-app-foreground ml-1">{discoveredIps.join('、')}</span>
              </p>
            )}
            {extraIps.length > 0 && (
              <p className="text-xs text-orange-500 mt-1">
                未绑定 IP：{extraIps.join('、')}（可在下方填入对应工位）
              </p>
            )}
          </div>
          <div className="p-6 space-y-4">
            {config.cameras.map((camera, index) => {
              const runtime = statusById[camera.id];
              const status = runtime?.status ?? (camera.ip ? 'offline' : 'disabled');
              return (
                <div key={camera.id} className="grid grid-cols-[140px_1fr_auto] gap-4 items-center">
                  <label className="text-sm font-medium text-app-foreground">{camera.name}</label>
                  <input
                    type="text"
                    value={camera.ip}
                    onChange={(e) => handleCameraIpChange(camera.id, e.target.value)}
                    className="w-full max-w-md bg-app-input border border-app-border rounded-lg px-4 py-2.5 text-app-foreground font-mono text-sm focus:outline-none focus:ring-2 focus:ring-app-primary/50"
                    placeholder={`192.168.2.10${index + 1}`}
                  />
                  <span
                    className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium border ${STATUS_CLASSES[status]}`}
                  >
                    {STATUS_LABELS[status]}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="flex-none flex justify-end gap-4 py-4 border-t border-app-border-subtle">
        <button
          onClick={onReset}
          className="flex items-center gap-2 px-8 py-3 rounded-md bg-app-muted/30 hover:bg-app-muted/50 text-app-foreground text-base font-bold transition-all"
        >
          <RotateCcw size={20} /> 恢复默认
        </button>
        <button
          onClick={() => void handleSave()}
          disabled={saving}
          className="flex items-center gap-2 px-10 py-3 rounded-md bg-app-primary hover:bg-app-primary-hover text-white text-base font-bold shadow-lg shadow-app transition-all disabled:opacity-60"
        >
          <Save size={20} /> {saving ? '保存中...' : '保存配置'}
        </button>
      </div>
    </div>
  );
};

export default SystemConfigForm;
