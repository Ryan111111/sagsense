import React from 'react';
import { CheckCircle2, XCircle } from 'lucide-react';
import { RecentRoundMonitorItem } from '../types';
import { formatDetectionTimestamp, getCameraShortLabel, CAMERA_POSITIONS_ORDER } from '../utils/cameraLabels';

interface RecentRoundCardProps {
  item: RecentRoundMonitorItem;
}

const ActionStatus: React.FC<{ label: string; completed: boolean }> = ({ label, completed }) => (
  <div className="flex items-center gap-1.5 text-sm">
    <span className="text-app-label shrink-0">{label}</span>
    <span className={`inline-flex items-center gap-1 font-semibold ${completed ? 'text-green-500' : 'text-orange-500'}`}>
      {completed ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
      {completed ? '已完成' : '未完成'}
    </span>
  </div>
);

const RecentRoundCard: React.FC<RecentRoundCardProps> = ({ item }) => {
  const isNg = item.result === 'NG';
  const cameras = item.cameras ?? [];
  const defectTypes = item.defectTypes ?? [];
  const cameraMap = Object.fromEntries(
    cameras.map(camera => [camera.cameraPosition, camera]),
  );

  return (
    <div
      className={`rounded-lg border p-3 animate-in fade-in slide-in-from-top-1 duration-300 ${
        isNg
          ? 'border-red-500/30 bg-red-500/5'
          : 'border-app-border bg-app-surface-subtle'
      }`}
    >
      <div className="flex items-start justify-between gap-2 mb-2">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-mono text-app-accent truncate" title={item.saggarId}>
            {item.saggarId}
          </p>
          <p className="text-xs text-app-label font-mono tabular-nums mt-0.5">
            {formatDetectionTimestamp(item.timestamp)}
          </p>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-app-accent-muted text-app-accent border border-app-accent/20">
            {item.vesselType}
          </span>
          <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-bold ${
            isNg
              ? 'bg-red-500/20 text-red-500 border border-red-500/30'
              : 'bg-green-500/20 text-green-500 border border-green-500/30'
          }`}>
            {item.result}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-5 gap-1 mb-2">
        {CAMERA_POSITIONS_ORDER.map(position => {
          const camera = cameraMap[position];
          if (!camera) {
            return (
              <div
                key={`${item.id}-${position}-empty`}
                className="rounded px-1 py-1.5 text-center border border-dashed border-app-border bg-app-surface-muted/50"
              >
                <p className="text-xs text-app-label font-medium truncate">{getCameraShortLabel(position)}</p>
                <p className="text-xs font-bold mt-0.5 text-app-muted">—</p>
              </div>
            );
          }
          return (
            <div
              key={`${item.id}-${position}`}
              className={`rounded px-1 py-1.5 text-center border ${
                camera.result === 'NG'
                  ? 'border-red-500/40 bg-red-500/10'
                  : 'border-app-border bg-app-surface-muted'
              }`}
            >
              <p className="text-xs text-app-label font-medium truncate">{getCameraShortLabel(position)}</p>
              <p className={`text-xs font-bold mt-0.5 ${
                camera.result === 'NG' ? 'text-red-500' : 'text-green-500'
              }`}>
                {camera.result}
              </p>
            </div>
          );
        })}
      </div>

      {isNg && (
        <div className="pt-2 border-t border-app-border-subtle space-y-1.5">
          <p className="text-sm text-app-foreground">
            <span className="text-app-muted">NG 类型：</span>
            {defectTypes.length > 0 ? defectTypes.join('、') : '未分类'}
          </p>
          <div className="flex flex-col gap-1">
            <ActionStatus label="踢钵" completed={Boolean(item.liftCompleted)} />
            <ActionStatus label="补钵" completed={Boolean(item.replenishCompleted)} />
          </div>
        </div>
      )}
    </div>
  );
};

export default RecentRoundCard;
