import React, { useState, useEffect, useCallback } from 'react';
import { 
  generateMockRecord, 
  DEFAULT_PARAMS 
} from '../utils/mockData';
import { DetectionRecord, DeviceStatus, CameraPosition } from '../types';
import StatusBar from '../components/StatusBar';
import { 
  Play, 
  Square, 
  RotateCcw, 
  Download, 
  Maximize2, 
  X,
  CheckCircle2,
  AlertCircle
} from 'lucide-react';
import { toast } from 'sonner';

const CAMERA_CONFIGS: { id: number; name: string; position: CameraPosition; color: string }[] = [
  { id: 1, name: '相机1', position: '上', color: 'bg-blue-500' },
  { id: 2, name: '相机2', position: '左上', color: 'bg-emerald-500' },
  { id: 3, name: '相机3', position: '中', color: 'bg-purple-500' },
  { id: 4, name: '相机4', position: '右下', color: 'bg-orange-500' },
  { id: 5, name: '相机5', position: '下', color: 'bg-indigo-500' },
];

const RealTimeDetection: React.FC = () => {
  const [status, setStatus] = useState<DeviceStatus>({
    running: false,
    detecting: false,
    updateTime: new Date().toLocaleTimeString(),
    avgDetectionTime: 1.85,
    avgTimeDeviation: 0.12
  });

  const [cameraRecords, setCameraRecords] = useState<Record<number, DetectionRecord>>({});
  const [zoomedCamera, setZoomedCamera] = useState<number | null>(null);

  const updateDetections = useCallback(() => {
    if (!status.running) return;

    const newRecords: Record<number, DetectionRecord> = {};
    
    CAMERA_CONFIGS.forEach(config => {
      const record = generateMockRecord(config.position);
      newRecords[config.id] = record;
    });
    
    setCameraRecords(newRecords);
    
    setStatus(prev => ({
      ...prev,
      detecting: true,
      lastDetectionTime: new Date().toLocaleTimeString(),
      updateTime: new Date().toLocaleTimeString()
    }));

    setTimeout(() => {
      setStatus(prev => ({ ...prev, detecting: false }));
    }, 800);
  }, [status.running]);

  useEffect(() => {
    let interval: any;
    if (status.running) {
      updateDetections();
      interval = setInterval(updateDetections, DEFAULT_PARAMS.captureInterval * 1000);
    }
    return () => clearInterval(interval);
  }, [status.running, updateDetections]);

  const handleStart = () => {
    setStatus(prev => ({ ...prev, running: true }));
    toast.success('检测系统已启动', { description: '5路摄像头已进入实时采集模式' });
  };

  const handleStop = () => {
    setStatus(prev => ({ ...prev, running: false, detecting: false }));
    toast.info('检测系统已停止');
  };

  const handleReset = () => {
    setCameraRecords({});
    setStatus(prev => ({
      ...prev,
      running: false,
      detecting: false,
      lastDetectionTime: undefined
    }));
    toast.info('系统已重置');
  };

  const handleExport = () => {
    toast.success('检测报告导出成功', { description: '报告文件已保存至本地目录' });
  };

  return (
    <div className="h-full w-full p-4 overflow-hidden flex flex-col gap-3 bg-app-bg">
      {/* 上行：状态栏 */}
      <div className="flex-none">
        <StatusBar status={status} />
      </div>

      {/* 中行：5 个摄像头一行平铺 */}
      <div className="flex-1 flex gap-3 min-h-0">
        {CAMERA_CONFIGS.map(config => (
          <div key={config.id} className="flex-1 h-full min-w-0">
            <CameraCard 
              config={config}
              record={cameraRecords[config.id]}
              onZoom={() => setZoomedCamera(config.id)}
            />
          </div>
        ))}
      </div>

      {/* 下行：控制按钮 */}
      <div className="h-20 flex-none bg-app-surface-muted border border-app-border rounded-lg flex items-center justify-center px-6 shadow-app">
        <div className="flex gap-4">
          {!status.running ? (
            <button
              onClick={handleStart}
              className="flex items-center gap-2 px-8 py-3 bg-app-primary hover:bg-app-primary-hover text-white rounded-md text-base font-bold transition-all shadow-app shadow-app"
            >
              <Play size={20} fill="currentColor" />
              开始检测
            </button>
          ) : (
            <button
              onClick={handleStop}
              className="flex items-center gap-2 px-8 py-3 bg-red-600 hover:bg-red-500 text-white rounded-md text-base font-bold transition-all shadow-app shadow-red-900/40"
            >
              <Square size={20} fill="currentColor" />
              停止检测
            </button>
          )}
          <button
            onClick={handleReset}
            className="flex items-center gap-2 px-6 py-3 bg-app-muted/30 hover:bg-app-muted/50 text-white rounded-md text-base font-bold transition-all"
          >
            <RotateCcw size={20} />
            系统重置
          </button>
          <button
            onClick={handleExport}
            className="flex items-center gap-2 px-6 py-3 bg-app-muted/30 hover:bg-app-muted/50 text-white rounded-md text-base font-bold transition-all"
          >
            <Download size={20} />
            导出报表
          </button>
        </div>
      </div>

      {/* Zoom Modal */}
      {zoomedCamera !== null && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-8 bg-black/80 backdrop-blur-sm">
          <div className="relative w-full max-w-5xl bg-app-surface rounded-lg overflow-hidden border border-app-border shadow-2xl animate-in zoom-in duration-300">
            <button 
              onClick={() => setZoomedCamera(null)}
              className="absolute top-6 right-6 z-10 p-2 bg-black/50 hover:bg-red-500 text-white rounded-full transition-colors"
            >
              <X size={24} />
            </button>
            
            <div className="p-8">
              <div className="flex items-center gap-4 mb-6">
                <div className={`w-4 h-4 rounded-full ${CAMERA_CONFIGS.find(c => c.id === zoomedCamera)?.color}`}></div>
                <h3 className="text-2xl font-bold text-white">
                  {CAMERA_CONFIGS.find(c => c.id === zoomedCamera)?.name} - {CAMERA_CONFIGS.find(c => c.id === zoomedCamera)?.position} (全尺寸视图)
                </h3>
              </div>
              
              <div className="relative aspect-video rounded-lg overflow-hidden bg-app-input border border-app-border">
                <CameraView 
                  record={cameraRecords[zoomedCamera]} 
                  config={CAMERA_CONFIGS.find(c => c.id === zoomedCamera)!} 
                  isZoomed 
                />
              </div>
              
              {cameraRecords[zoomedCamera] && (
                <div className="mt-8 grid grid-cols-3 gap-6">
                  <div className="p-6 bg-app-surface-subtle rounded-lg border border-app-border">
                    <p className="text-sm text-app-muted mb-2">检测结果</p>
                    <p className={`text-3xl font-bold ${cameraRecords[zoomedCamera].result === 'OK' ? 'text-green-500' : 'text-red-500'}`}>
                      {cameraRecords[zoomedCamera].result}
                    </p>
                  </div>
                  <div className="p-6 bg-app-surface-subtle rounded-lg border border-app-border">
                    <p className="text-sm text-app-muted mb-2">缺陷类型</p>
                    <p className="text-3xl font-bold text-app-foreground">
                      {cameraRecords[zoomedCamera].result === 'NG' ? cameraRecords[zoomedCamera].defectType : '无'}
                    </p>
                  </div>
                  <div className="p-6 bg-app-surface-subtle rounded-lg border border-app-border">
                    <p className="text-sm text-app-muted mb-2">检测时间</p>
                    <p className="text-3xl font-bold text-app-foreground font-mono">
                      {new Date(cameraRecords[zoomedCamera].timestamp).toLocaleTimeString()}
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

interface CameraCardProps {
  config: { id: number; name: string; position: CameraPosition; color: string };
  record?: DetectionRecord;
  onZoom: () => void;
}

const CameraCard: React.FC<CameraCardProps> = ({ config, record, onZoom }) => {
  return (
    <div className="h-full bg-app-surface-muted border border-app-border rounded-lg overflow-hidden flex flex-col shadow-app hover:border-app-primary/40 transition-all group">
      <div className="px-4 py-3 border-b border-app-border flex items-center justify-between bg-app-surface/50">
        <div className="flex items-center gap-2">
          <div className={`w-3 h-3 rounded-full ${config.color}`}></div>
          <span className="font-semibold text-base text-app-foreground truncate">{config.name} - {config.position}</span>
        </div>
        <button 
          onClick={onZoom}
          className="p-1.5 hover:bg-app-surface-subtle rounded text-app-muted hover:text-app-accent transition-colors"
          title="放大查看"
        >
          <Maximize2 size={18} />
        </button>
      </div>
      
      <div className="flex-1 relative bg-app-input group-hover:bg-slate-850 transition-colors min-h-0">
        <CameraView record={record} config={config} />
      </div>
    </div>
  );
};

interface CameraViewProps {
  record?: DetectionRecord;
  config: { id: number; name: string; position: CameraPosition; color: string };
  isZoomed?: boolean;
}

const CameraView: React.FC<CameraViewProps> = ({ record, config, isZoomed }) => {
  if (!record) {
    return (
      <div className="absolute inset-0 flex flex-col items-center justify-center text-app-muted gap-2">
        <div className="w-8 h-8 rounded-full border-2 border-app-border border-t-blue-500 animate-spin"></div>
        <span className="text-[10px] font-medium uppercase tracking-widest">Waiting...</span>
      </div>
    );
  }

  return (
    <div className="absolute inset-0 flex items-center justify-center overflow-hidden">
      {/* Simulated Image with Color Block */}
      <div className={`w-full h-full opacity-10 ${config.color}`}></div>
      
      {/* Overlay Content */}
      <div className="absolute inset-0 p-4 flex flex-col">
        <div className="flex justify-between items-start">
          <div className={`px-2 py-1 rounded text-xs font-bold text-white uppercase tracking-wider ${config.color}`}>
            Live
          </div>
          {record.result === 'NG' && (
            <div className="bg-red-600 text-white px-2 py-1 rounded text-xs font-bold animate-pulse">
              NG
            </div>
          )}
        </div>
        
        {/* Result Badge */}
        <div className="flex-1 flex items-center justify-center">
          <div className={`flex flex-col items-center gap-2 transform transition-all duration-500 scale-100 ${isZoomed ? 'scale-150' : ''}`}>
            {record.result === 'OK' ? (
              <>
                <div className="bg-green-500/20 p-3 rounded-full border border-green-500 shadow-[0_0_20px_rgba(34,197,94,0.3)]">
                  <CheckCircle2 size={isZoomed ? 80 : 40} className="text-green-500" />
                </div>
                <span className={`font-black text-green-500 drop-shadow-md ${isZoomed ? 'text-5xl' : 'text-2xl'}`}>OK</span>
              </>
            ) : (
              <>
                <div className="bg-red-500/20 p-3 rounded-full border border-red-500 shadow-[0_0_20px_rgba(239,68,68,0.3)]">
                  <AlertCircle size={isZoomed ? 80 : 40} className="text-red-500" />
                </div>
                <span className={`font-black text-red-500 drop-shadow-md ${isZoomed ? 'text-5xl' : 'text-2xl'}`}>NG</span>
                {!isZoomed && (
                  <span className="text-sm font-bold text-red-400 bg-red-950/80 px-3 py-1 rounded border border-red-800/50">
                    {record.defectType}
                  </span>
                )}
                {isZoomed && (
                  <span className="text-2xl font-bold text-red-400 bg-red-950/80 px-6 py-2 rounded-lg border border-red-800/50">
                    {record.defectType}
                  </span>
                )}
              </>
            )}
          </div>
        </div>

        {/* Simulated Detection Box */}
        {record.result === 'NG' && (
          <div 
            className="absolute border-2 border-red-500 shadow-[0_0_10px_rgba(239,68,68,0.5)] bg-red-500/10 pointer-events-none"
            style={{
              top: '30%',
              left: '40%',
              width: '20%',
              height: '25%',
            }}
          >
            <div className="absolute -top-5 left-0 bg-red-500 text-white text-[9px] font-bold px-1 py-0.5 rounded-t">
              {record.defectType}
            </div>
          </div>
        )}

        {/* Detection Box for OK (Simulated tracking) */}
        {record.result === 'OK' && (
          <div 
            className="absolute border border-green-500/30 bg-green-500/5 pointer-events-none"
            style={{
              top: '20%',
              left: '25%',
              width: '50%',
              height: '60%',
            }}
          />
        )}
      </div>
    </div>
  );
};

export default RealTimeDetection;
