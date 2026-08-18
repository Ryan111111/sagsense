import React from 'react';
import { DeviceStatus } from '../types';
import { Clock, Activity, AlertTriangle, CheckCircle2 } from 'lucide-react';

interface StatusBarProps {
  status: DeviceStatus;
}

const StatusBar: React.FC<StatusBarProps> = ({ status }) => {
  return (
    <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
      <div className="bg-app-surface-muted p-4 rounded-lg border border-app-border flex items-center gap-4 shadow-app">
        <div className={`p-3 rounded-lg ${status.running ? 'bg-green-500/20 text-green-500' : 'bg-red-500/20 text-red-500'}`}>
          {status.running ? <Activity size={24} /> : <AlertTriangle size={24} />}
        </div>
        <div>
          <p className="text-sm text-app-muted uppercase tracking-wider font-semibold mb-0.5">设备运行状态</p>
          <p className={`text-xl font-bold ${status.running ? 'text-green-400' : 'text-red-400'}`}>{status.running ? '正在运行' : '已停止'}</p>
        </div>
      </div>

      <div className="bg-app-surface-muted p-4 rounded-lg border border-app-border flex items-center gap-4 shadow-app">
        <div className={`p-3 rounded-lg ${status.detecting ? 'bg-app-accent-muted text-app-accent' : 'bg-app-muted/30/20 text-app-muted'}`}>
          <CheckCircle2 size={24} />
        </div>
        <div>
          <p className="text-sm text-app-muted uppercase tracking-wider font-semibold mb-0.5">检测状态</p>
          <p className="text-xl font-bold text-white">{status.detecting ? '检测中' : '待机'}</p>
        </div>
      </div>

      <div className="bg-app-surface-muted p-4 rounded-lg border border-app-border flex items-center gap-4 shadow-app">
        <div className="p-3 rounded-lg bg-purple-500/20 text-purple-500">
          <Clock size={24} />
        </div>
        <div>
          <p className="text-sm text-app-muted uppercase tracking-wider font-semibold mb-0.5">平均检测耗时偏差</p>
          <p className="text-xl font-bold text-white">±{(status.avgTimeDeviation ?? 0).toFixed(2)}s</p>
        </div>
      </div>

      <div className="bg-app-surface-muted p-4 rounded-lg border border-app-border flex items-center gap-4 shadow-app">
        <div className="p-3 rounded-lg bg-orange-500/20 text-orange-500">
          <Clock size={24} />
        </div>
        <div>
          <p className="text-sm text-app-muted uppercase tracking-wider font-semibold mb-0.5">最后更新时间</p>
          <p className="text-xl font-bold text-white">{status.updateTime}</p>
        </div>
      </div>
    </div>
  );
};

export default StatusBar;
