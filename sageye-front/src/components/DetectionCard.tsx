import React from 'react';
import { DetectionRecord } from '../types';
import { ShieldCheck, ShieldAlert, Cpu, Hash, Clock } from 'lucide-react';

interface DetectionCardProps {
  record: DetectionRecord | null;
}

const DetectionCard: React.FC<DetectionCardProps> = ({ record }) => {
  if (!record) {
    return (
      <div className="bg-app-surface rounded-2xl border border-app-border h-[500px] flex items-center justify-center text-app-muted">
        等待检测数据...
      </div>
    );
  }

  const isOK = record.result === 'OK';

  return (
    <div className="bg-app-surface rounded-2xl border border-app-border overflow-hidden flex flex-col h-full shadow-2xl">
      <div className="relative flex-1 bg-black overflow-hidden group">
        <img 
          src={record.imageUrl} 
          alt="Detection result" 
          className="w-full h-full object-contain"
        />
        
        {/* Detection Overlay */}
        <div className="absolute inset-0 pointer-events-none">
          {/* Mock Detection Boxes */}
          {!isOK && (
            <div className="absolute top-1/4 left-1/3 w-32 h-32 border-2 border-red-500 bg-red-500/10 animate-pulse">
              <span className="absolute -top-6 left-0 bg-red-500 text-white text-[10px] px-1 font-bold">
                {record.defectType}
              </span>
            </div>
          )}
          <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[80%] h-[80%] border border-app-primary/30"></div>
        </div>

        {/* Status Badge Large */}
        <div className={`absolute top-6 right-6 px-6 py-3 rounded-xl font-black text-3xl shadow-2xl border-4 ${
          isOK ? 'bg-green-500/20 text-green-500 border-green-500' : 'bg-red-500/20 text-red-500 border-red-500'
        }`}>
          {isOK ? '✓ OK' : '✕ NG'}
        </div>
      </div>

      <div className="p-6 grid grid-cols-2 lg:grid-cols-4 gap-6 bg-app-surface/50 backdrop-blur-sm border-t border-app-border">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-app-muted text-xs font-semibold uppercase tracking-wider">
            <Cpu size={14} /> 工控机 ID
          </div>
          <p className="text-white font-bold">{record.industrialPcId}</p>
        </div>
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-app-muted text-xs font-semibold uppercase tracking-wider">
            <Hash size={14} /> 物体编号
          </div>
          <p className="text-white font-bold">{record.objectId || '-'}</p>
        </div>
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-app-muted text-xs font-semibold uppercase tracking-wider">
            {isOK ? <ShieldCheck size={14} className="text-green-500" /> : <ShieldAlert size={14} className="text-red-500" />}
            判定结果
          </div>
          <p className={`font-bold ${isOK ? 'text-green-500' : 'text-red-500'}`}>
            {isOK ? '合格' : `不合格 (${record.defectType})`}
          </p>
        </div>
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-app-muted text-xs font-semibold uppercase tracking-wider">
            <Clock size={14} /> 检测时间
          </div>
          <p className="text-white font-bold">
            {new Date(record.timestamp).toLocaleTimeString('zh-CN')}
          </p>
        </div>
      </div>
    </div>
  );
};

export default DetectionCard;
