import React, { useEffect, useState } from 'react';
import ParameterForm from '../components/ParameterForm';
import SystemConfigForm from '../components/SystemConfigForm';
import ThemeSettings from '../components/ThemeSettings';
import { DetectionParams, SystemConfig } from '../types';
import { storage } from '../utils/storage';
import { toast } from 'sonner';
import { startDetection, stopDetection, fetchSystemConfig, saveSystemConfig } from '../utils/api';
import { AlertCircle, Palette, Server, SlidersHorizontal } from 'lucide-react';

type SettingsTab = 'system' | 'algorithm' | 'appearance';

const ParameterSettings: React.FC = () => {
  const [activeTab, setActiveTab] = useState<SettingsTab>('system');
  const [params, setParams] = useState<DetectionParams | null>(null);
  const [systemConfig, setSystemConfig] = useState<SystemConfig | null>(null);

  useEffect(() => {
    setParams(storage.getParams());
    void (async () => {
      try {
        const remoteConfig = await fetchSystemConfig();
        const localConfig = storage.getSystemConfig();
        const mergedConfig = {
          ...localConfig,
          ...remoteConfig,
          detectionRunning: localConfig.detectionRunning,
          cameras: remoteConfig.cameras?.length ? remoteConfig.cameras : localConfig.cameras,
        };
        storage.saveSystemConfig(mergedConfig);
        setSystemConfig(mergedConfig);
      } catch (error) {
        console.error(error);
        setSystemConfig(storage.getSystemConfig());
      }
    })();
  }, []);

  const handleSaveParams = (newParams: DetectionParams) => {
    storage.saveParams(newParams);
    setParams(newParams);
    toast.success('算法参数已更新', {
      description: '检测引擎已完成热加载',
    });
  };

  const handleResetParams = () => {
    storage.resetParams();
    setParams(storage.getParams());
    toast.info('算法参数已恢复默认');
  };

  const handleSaveSystemConfig = async (newConfig: SystemConfig) => {
    const config = { ...newConfig, detectionRunning: systemConfig!.detectionRunning };
    try {
      const saved = await saveSystemConfig(config);
      const merged = { ...config, ...saved, detectionRunning: config.detectionRunning };
      storage.saveSystemConfig(merged);
      setSystemConfig(merged);
      toast.success('系统配置已保存', {
        description: '摄像头 IP 已同步到检测流水线',
      });
    } catch (error) {
      console.error(error);
      toast.error('保存系统配置失败');
    }
  };

  const handleResetSystemConfig = () => {
    storage.resetSystemConfig();
    setSystemConfig(storage.getSystemConfig());
    toast.info('系统配置已恢复默认');
  };

  const handleDetectionToggle = async (running: boolean) => {
    try {
      if (running) {
        await startDetection();
      } else {
        await stopDetection();
      }
      const config = { ...systemConfig!, detectionRunning: running };
      storage.saveSystemConfig(config);
      setSystemConfig(config);
      toast.success(running ? '检测已启动' : '检测已停止');
    } catch (error) {
      console.error(error);
      toast.error(running ? '启动检测失败' : '停止检测失败');
    }
  };

  if (!params || !systemConfig) return null;

  const tabs: { id: SettingsTab; label: string; icon: React.ReactNode }[] = [
    { id: 'system', label: '系统配置', icon: <Server size={18} /> },
    { id: 'algorithm', label: '算法阈值', icon: <SlidersHorizontal size={18} /> },
    { id: 'appearance', label: '外观主题', icon: <Palette size={18} /> },
  ];

  return (
    <div className="h-full w-full p-4 overflow-hidden flex flex-col gap-3 bg-app-bg">
      <div className="flex-none flex p-1 bg-app-surface-muted rounded-lg w-fit border border-app-border-subtle">
        {tabs.map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-2 px-6 py-2.5 rounded-md text-sm font-semibold transition-all ${
              activeTab === tab.id
                ? 'bg-app-primary text-white shadow-lg'
                : 'text-app-muted hover:text-app-foreground hover:bg-app-surface-subtle'
            }`}
          >
            {tab.icon}
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === 'algorithm' && (
        <div className="flex items-center gap-2 px-3 py-2 bg-orange-500/10 border border-orange-500/20 rounded-lg shrink-0">
          <AlertCircle className="text-orange-500 shrink-0" size={16} />
          <p className="text-xs text-orange-600 dark:text-orange-200/80">
            <span className="font-bold text-orange-500">注意：</span>
            算法阈值调整将立即影响检测结果，建议在调试模式下修改。
          </p>
        </div>
      )}

      <div className="flex-1 min-h-0 overflow-hidden flex flex-col">
        {activeTab === 'system' ? (
          <SystemConfigForm
            initialConfig={systemConfig}
            detectionRunning={systemConfig.detectionRunning}
            onSave={handleSaveSystemConfig}
            onReset={handleResetSystemConfig}
            onDetectionToggle={handleDetectionToggle}
          />
        ) : activeTab === 'algorithm' ? (
          <ParameterForm
            initialParams={params}
            onSave={handleSaveParams}
            onReset={handleResetParams}
          />
        ) : (
          <ThemeSettings />
        )}
      </div>
    </div>
  );
};

export default ParameterSettings;
