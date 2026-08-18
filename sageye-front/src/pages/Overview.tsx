import React, { useState, useEffect, useCallback } from 'react';
import {
  DetectionRecord,
  DeviceStatus,
  CameraPosition,
  CameraStatus,
  OverviewStats,
  RecentRoundMonitorItem,
} from '../types';
import RecentRoundCard from '../components/RecentRoundCard';
import {
  X,
  CheckCircle2,
  AlertCircle,
  Activity,
  Clock,
  CircleSlash,
  Radio,
  CameraOff,
  TrendingUp,
  TrendingDown,
  Layers,
  ArrowUpFromLine,
} from 'lucide-react';
import { storage } from '../utils/storage';
import { getCameraPositionLabel } from '../utils/cameraLabels';
import {
  fetchDetectionStatus,
  fetchLatestRound,
  fetchOverviewStats,
  fetchRecentMonitor,
} from '../utils/api';

const POLL_MS_IDLE = 5000;
const POLL_MS_DETECTING = 1500;
const CAMERA_ORDER_IDS = [1, 2, 3, 4, 5] as const;

const recordsEqual = (
  a: Record<number, DetectionRecord>,
  b: Record<number, DetectionRecord>,
): boolean => {
  const aKeys = Object.keys(a);
  const bKeys = Object.keys(b);
  if (aKeys.length !== bKeys.length) {
    return false;
  }
  return aKeys.every(key => a[Number(key)]?.id === b[Number(key)]?.id);
};

const CAMERA_CONFIGS: {
  id: number;
  name: string;
  position: CameraPosition;
  color: string;
}[] = [
  { id: 1, name: '顶部相机', position: '上', color: 'bg-blue-500' },
  { id: 2, name: '进线相机', position: '左上', color: 'bg-emerald-500' },
  { id: 3, name: '出线相机', position: '右下', color: 'bg-orange-500' },
  { id: 4, name: '内线相机', position: '中', color: 'bg-purple-500' },
  { id: 5, name: '外线相机', position: '下', color: 'bg-indigo-500' },
];

const POSITION_TO_CAMERA_ID: Record<CameraPosition, number> = {
  上: 1,
  左上: 2,
  右下: 3,
  中: 4,
  下: 5,
};

const getDeviceOnlineMap = (
  cameraStatuses: CameraStatus[] | undefined,
): Record<number, boolean> => {
  const map: Record<number, boolean> = {};
  for (const config of CAMERA_CONFIGS) {
    const status = cameraStatuses?.find(item => item.position === config.position);
    map[config.id] = Boolean(status?.online);
  }
  return map;
};

const getOnlineCameraIds = (deviceOnlineMap: Record<number, boolean>): number[] =>
  CAMERA_ORDER_IDS.filter(id => deviceOnlineMap[id]);

/** 当前轮次中，已有图片且序号最大的相机（最后完成的一路） */
const getLatestCompletedCameraId = (
  records: Record<number, DetectionRecord>,
  candidateIds: readonly number[] = CAMERA_ORDER_IDS,
): number => {
  let latestId: number = candidateIds[0] ?? CAMERA_ORDER_IDS[0];
  for (const cameraId of candidateIds) {
    if (records[cameraId]?.imageUrl) {
      latestId = cameraId;
    }
  }
  return latestId;
};

type RecentMonitorItem = RecentRoundMonitorItem;

const Overview: React.FC = () => {
  const [stats, setStats] = useState<OverviewStats | null>(null);
  const [status, setStatus] = useState<DeviceStatus>({
    running: false,
    detecting: false,
    updateTime: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
    avgDetectionTime: 0,
    avgTimeDeviation: 0,
  });
  const [cameraRecords, setCameraRecords] = useState<Record<number, DetectionRecord>>({});
  const [activeCameraId, setActiveCameraId] = useState(1);
  const [zoomedCamera, setZoomedCamera] = useState<number | null>(null);
  const [feedItems, setFeedItems] = useState<RecentMonitorItem[]>([]);
  const [cycleVesselCount, setCycleVesselCount] = useState(0);
  const [cycleLiftCount, setCycleLiftCount] = useState(0);
  const [cycleReplenishCount, setCycleReplenishCount] = useState(0);
  const [captureInterval, setCaptureInterval] = useState(
    () => storage.getParams().captureInterval,
  );
  const roundSaggarRef = React.useRef<string | null>(null);
  const userSelectedCameraRef = React.useRef(false);
  const pollSeqRef = React.useRef(0);
  const cameraRecordsRef = React.useRef(cameraRecords);
  cameraRecordsRef.current = cameraRecords;

  const applyLatestRound = useCallback((
    records: DetectionRecord[],
    deviceStatus: DeviceStatus,
    onlineCameraIds: number[],
  ) => {
    if (records.length === 0) {
      if (!deviceStatus.detecting && !deviceStatus.running) {
        if (Object.keys(cameraRecordsRef.current).length > 0) {
          setCameraRecords({});
        }
      }
      return;
    }

    const roundId = records[0]?.objectId ?? null;
    if (roundId && roundId !== roundSaggarRef.current) {
      roundSaggarRef.current = roundId;
      userSelectedCameraRef.current = false;
    }

    const mapped: Record<number, DetectionRecord> = {};
    for (const record of records) {
      const cameraId = POSITION_TO_CAMERA_ID[record.cameraPosition];
      if (cameraId) {
        mapped[cameraId] = record;
      }
    }

    if (Object.keys(mapped).length === 0) {
      return;
    }

    if (!recordsEqual(cameraRecordsRef.current, mapped)) {
      setCameraRecords(mapped);
    }

    if (!userSelectedCameraRef.current) {
      setActiveCameraId(getLatestCompletedCameraId(mapped, onlineCameraIds));
    }
  }, []);

  const refreshLiveData = useCallback(async () => {
    const pollSeq = ++pollSeqRef.current;
    try {
      const [overview, deviceStatus, feed, latestRound] = await Promise.all([
        fetchOverviewStats(),
        fetchDetectionStatus(),
        fetchRecentMonitor(50),
        fetchLatestRound(),
      ]);
      if (pollSeq !== pollSeqRef.current) {
        return;
      }
      setStats(overview);
      const deviceOnlineMap = getDeviceOnlineMap(overview.cameraStatuses);
      const onlineCameraIds = getOnlineCameraIds(deviceOnlineMap);
      setStatus(prev => ({
        ...prev,
        running: deviceStatus.running,
        detecting: deviceStatus.detecting,
        lastDetectionTime: deviceStatus.lastDetectionTime,
        updateTime: deviceStatus.updateTime ?? prev.updateTime,
        avgDetectionTime: deviceStatus.avgDetectionTime ?? prev.avgDetectionTime ?? 0,
        avgTimeDeviation: deviceStatus.avgTimeDeviation ?? prev.avgTimeDeviation ?? 0,
      }));
      setFeedItems(feed);
      applyLatestRound(latestRound, deviceStatus, onlineCameraIds);
      setCaptureInterval(storage.getParams().captureInterval);
    } catch (error) {
      if (pollSeq === pollSeqRef.current) {
        console.error('刷新首页数据失败', error);
      }
    }
  }, [applyLatestRound]);

  const handleSelectCamera = useCallback((cameraId: number) => {
    userSelectedCameraRef.current = true;
    setActiveCameraId(cameraId);
  }, []);

  useEffect(() => {
    refreshLiveData();
    const pollMs = status.detecting ? POLL_MS_DETECTING : POLL_MS_IDLE;
    const timer = setInterval(refreshLiveData, pollMs);
    return () => clearInterval(timer);
  }, [refreshLiveData, status.detecting]);

  if (!stats) {
    return (
      <div className="flex items-center justify-center h-full text-base text-app-muted">
        加载中...
      </div>
    );
  }

  const deviceOnlineMap = getDeviceOnlineMap(stats.cameraStatuses);
  const onlineCameraIds = getOnlineCameraIds(deviceOnlineMap);

  const mainCameraId = userSelectedCameraRef.current
    ? activeCameraId
    : getLatestCompletedCameraId(cameraRecords, onlineCameraIds);
  const mainConfig = CAMERA_CONFIGS.find(c => c.id === mainCameraId) ?? CAMERA_CONFIGS[0];
  const mainRecord = cameraRecords[mainCameraId];

  const detectingCameraId = status.detecting
    ? onlineCameraIds.find(id => !cameraRecords[id]?.imageUrl) ?? null
    : null;

  const hasAnyCameraImage = onlineCameraIds.some(id => cameraRecords[id]?.imageUrl);
  const mainIsCapturing = status.detecting && !hasAnyCameraImage && deviceOnlineMap[mainCameraId];
  const mainShowDetectingBadge = status.detecting && hasAnyCameraImage;

  return (
    <div className="h-full w-full p-4 overflow-hidden flex flex-col gap-3 bg-app-bg">
      <div className="flex-none grid grid-cols-5 gap-3 min-w-0">
        <DeviceStatusCard
          running={status.running}
          detecting={status.detecting}
          stationStatus={stats.stationStatus}
        />
        <TodayStatsPanel stats={stats} />
        <DetectionTimeCard
          avgTime={status.avgDetectionTime}
          currentDeviation={status.avgTimeDeviation}
        />
        <CycleInfoCard vesselCount={cycleVesselCount} intervalSec={captureInterval} />
        <VesselActionCard liftCount={cycleLiftCount} replenishCount={cycleReplenishCount} />
      </div>

      <div className="flex-1 flex gap-3 min-h-0">
        <div className="flex-1 flex flex-col gap-3 min-h-0 min-w-0">
          <div className="flex-1 min-h-0 bg-app-surface-muted border border-app-border rounded-lg overflow-hidden shadow-lg relative">
            <CameraView
              record={mainRecord}
              config={mainConfig}
              isMain
              isDeviceOnline={deviceOnlineMap[mainCameraId]}
              isCapturing={mainIsCapturing}
              showDetectingBadge={mainShowDetectingBadge}
            />
          </div>

          <div className="flex-none grid grid-cols-5 gap-2 h-32">
            {CAMERA_CONFIGS.map(config => (
              <button
                key={config.id}
                onClick={() => handleSelectCamera(config.id)}
                onDoubleClick={() => setZoomedCamera(config.id)}
                className={`rounded-lg border overflow-hidden flex flex-col transition-all text-left ${
                  activeCameraId === config.id && status.running
                    ? 'border-app-accent ring-1 ring-app-accent/50 shadow-lg shadow-app'
                    : 'border-app-border hover:border-app-primary/40'
                }`}
              >
                <div className="px-2 py-1 bg-app-surface-muted border-b border-app-border flex items-center gap-1.5 shrink-0">
                  <div
                    className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                      deviceOnlineMap[config.id]
                        ? 'bg-green-500 shadow-[0_0_6px_rgba(34,197,94,0.45)]'
                        : 'bg-red-500 shadow-[0_0_6px_rgba(239,68,68,0.45)]'
                    }`}
                    title={deviceOnlineMap[config.id] ? '相机在线' : '相机离线'}
                  />
                  <span className="text-sm font-medium text-app-foreground truncate">{config.name}</span>
                </div>
                <div className="flex-1 relative bg-app-input min-h-0">
                  <CameraView
                    record={cameraRecords[config.id]}
                    config={config}
                    compact
                    isDeviceOnline={deviceOnlineMap[config.id]}
                    isCapturing={status.detecting && detectingCameraId === config.id}
                  />
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="w-[360px] shrink-0 bg-app-surface-muted border border-app-border rounded-lg flex flex-col overflow-hidden shadow-lg min-h-0">
          <div className="px-4 py-3 border-b border-app-border flex items-center gap-2 shrink-0 bg-app-surface-subtle">
            <Radio size={18} className="text-app-accent" />
            <h3 className="text-base font-semibold text-app-foreground">最近监测</h3>
            <span className={`ml-auto w-2 h-2 rounded-full ${status.detecting ? 'bg-app-accent animate-pulse' : 'bg-app-muted/40'}`} />
          </div>
          <div className="flex-1 overflow-y-auto custom-scrollbar p-2 space-y-2 min-h-0">
            {feedItems.length === 0 ? (
              <div className="h-full flex items-center justify-center text-sm text-app-label text-center px-4">
                等待 PLC 触发检测...
              </div>
            ) : (
              feedItems.map(item => (
                <RecentRoundCard key={item.id} item={item} />
              ))
            )}
          </div>
        </div>
      </div>

      {zoomedCamera !== null && (
        <ZoomModal
          cameraId={zoomedCamera}
          record={cameraRecords[zoomedCamera]}
          isDeviceOnline={deviceOnlineMap[zoomedCamera]}
          onClose={() => setZoomedCamera(null)}
        />
      )}
    </div>
  );
};

const DeviceStatusCard: React.FC<{
  running: boolean;
  detecting: boolean;
  stationStatus: OverviewStats['stationStatus'];
}> = ({ running, detecting, stationStatus }) => {
  const isError = stationStatus === '报错';
  const isRunning = running && !isError;

  return (
    <div className={`p-4 rounded-lg border shadow-lg flex items-center gap-3 min-w-0 ${
      isError
        ? 'bg-red-500/10 border-red-500/30'
        : isRunning
          ? 'bg-green-500/10 border-green-500/30'
          : 'bg-app-surface-muted border-app-border'
    }`}>
      <div className={`p-2.5 rounded-lg shrink-0 ${
        isError ? 'bg-red-500/20 text-red-500' : isRunning ? 'bg-green-500/20 text-green-500' : 'bg-app-muted/20 text-app-muted'
      }`}>
        {isError ? <AlertCircle size={22} /> : isRunning ? <Activity size={22} /> : <CircleSlash size={22} />}
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-sm text-app-label uppercase tracking-wider font-semibold mb-0.5">设备运行状态</p>
        <p className={`text-base font-bold leading-tight ${
          isError ? 'text-red-400' : isRunning ? 'text-green-400' : 'text-app-label'
        }`}>
          {isError ? stationStatus : isRunning ? (detecting ? '运行中 · 检测中' : '运行中') : '已停止'}
        </p>
      </div>
    </div>
  );
};

const TodayStatsPanel: React.FC<{ stats: OverviewStats }> = ({ stats }) => (
  <div className="p-4 rounded-lg border border-app-border bg-app-surface-muted shadow-lg flex flex-col min-w-0">
    <p className="text-sm text-app-label uppercase tracking-wider font-semibold mb-2">今日监测统计</p>
    <div className="flex-1 flex items-center min-h-[52px]">
      <div className="flex-1 text-center px-3">
        <p className="text-2xl font-bold text-app-foreground tabular-nums">{stats.totalDetections.toLocaleString()}</p>
        <p className="text-sm text-app-label mt-1 font-medium">闸钵总数</p>
      </div>
      <div className="w-px self-stretch bg-app-border shrink-0" />
      <div className="flex-1 text-center px-3">
        <p className="text-2xl font-bold text-red-500 tabular-nums">{stats.ngCount}</p>
        <p className="text-sm text-app-label mt-1 font-medium">闸钵 NG</p>
      </div>
      <div className="w-px self-stretch bg-app-border shrink-0" />
      <div className="flex-1 text-center px-3">
        <p className="text-2xl font-bold text-orange-500 tabular-nums">{stats.ngRate}%</p>
        <p className="text-sm text-app-label mt-1 font-medium">NG 率</p>
      </div>
    </div>
  </div>
);

const formatSeconds = (value?: number, fallback = 0): string =>
  (Number.isFinite(value) ? value! : fallback).toFixed(2);

const DetectionTimeCard: React.FC<{ avgTime?: number; currentDeviation?: number }> = ({
  avgTime,
  currentDeviation,
}) => {
  const safeAvgTime = Number.isFinite(avgTime) ? avgTime! : 0;
  const safeDeviation = Number.isFinite(currentDeviation) ? currentDeviation! : 0;
  const hasSamples = safeAvgTime > 0;
  const isIncrease = safeDeviation > 0;
  const isDecrease = safeDeviation < 0;
  const absDeviation = Math.abs(safeDeviation);

  return (
    <div className="p-4 rounded-lg border border-app-border bg-app-surface-muted shadow-lg flex flex-col min-w-0 w-full">
      <div className="flex items-center gap-2 mb-2">
        <div className="p-2 rounded-lg bg-purple-500/20 text-purple-400 shrink-0">
          <Clock size={18} />
        </div>
        <p className="text-sm text-app-label uppercase tracking-wider font-semibold">检测耗时</p>
      </div>
      <div className="grid grid-cols-2 w-full min-h-[52px] items-center">
        <div className="text-center px-3 py-1 border-r border-app-border">
          <p className="text-xl font-bold text-app-foreground tabular-nums">
            {hasSamples ? `${formatSeconds(safeAvgTime)}s` : '--'}
          </p>
          <p className="text-sm text-app-label mt-1 font-medium">平均检测耗时</p>
        </div>
        <div className="text-center px-3 py-1">
          <div className="flex items-center justify-center gap-1">
            {isIncrease && <TrendingUp size={16} className="text-red-500 shrink-0" aria-label="耗时增加" />}
            {isDecrease && <TrendingDown size={16} className="text-green-500 shrink-0" aria-label="耗时减少" />}
            <p className={`text-xl font-bold tabular-nums ${
              !hasSamples
                ? 'text-app-foreground'
                : isIncrease
                  ? 'text-red-500'
                  : isDecrease
                    ? 'text-green-500'
                    : 'text-app-foreground'
            }`}>
              {hasSamples ? `${absDeviation.toFixed(2)}s` : '--'}
            </p>
          </div>
          <p className="text-sm text-app-label mt-1 font-medium">本次检测耗时偏差</p>
        </div>
      </div>
    </div>
  );
};

const CycleInfoCard: React.FC<{ vesselCount: number; intervalSec: number }> = ({ vesselCount, intervalSec }) => (
  <div className="p-4 rounded-lg border border-app-border bg-app-surface-muted shadow-lg flex flex-col min-w-0">
    <div className="flex items-center gap-2 mb-2">
      <div className="p-2 rounded-lg bg-app-accent-muted text-app-accent shrink-0">
        <Layers size={18} />
      </div>
      <p className="text-sm text-app-label uppercase tracking-wider font-semibold">周期监测</p>
    </div>
    <div className="flex-1 flex items-center min-h-[52px]">
      <div className="flex-1 text-center px-3">
        <p className="text-xl font-bold text-app-foreground tabular-nums">{vesselCount}</p>
        <p className="text-sm text-app-label mt-1 font-medium">闸钵数量</p>
      </div>
      <div className="w-px self-stretch bg-app-border shrink-0" />
      <div className="flex-1 text-center px-3">
        <p className="text-xl font-bold text-app-accent tabular-nums">{intervalSec}s</p>
        <p className="text-sm text-app-label mt-1 font-medium">间隔时间</p>
      </div>
    </div>
  </div>
);

const VesselActionCard: React.FC<{ liftCount: number; replenishCount: number }> = ({
  liftCount,
  replenishCount,
}) => (
  <div className="p-4 rounded-lg border border-app-border bg-app-surface-muted shadow-lg flex flex-col min-w-0 w-full">
    <div className="flex items-center gap-2 mb-2">
      <div className="p-2 rounded-lg bg-amber-500/20 text-amber-400 shrink-0">
        <ArrowUpFromLine size={18} />
      </div>
      <p className="text-sm text-app-label uppercase tracking-wider font-semibold">钵体统计</p>
    </div>
    <div className="grid grid-cols-2 w-full min-h-[52px] items-center">
      <div className="text-center px-3 py-1 border-r border-app-border">
        <p className="text-xl font-bold text-app-foreground tabular-nums">{liftCount}</p>
        <p className="text-sm text-app-label mt-1 font-medium">踢钵数量</p>
      </div>
      <div className="text-center px-3 py-1">
        <p className="text-xl font-bold text-orange-400 tabular-nums">{replenishCount}</p>
        <p className="text-sm text-app-label mt-1 font-medium">补钵数量</p>
      </div>
    </div>
  </div>
);

interface CameraViewProps {
  record?: DetectionRecord;
  config: { id: number; name: string; position: CameraPosition; color: string };
  compact?: boolean;
  isMain?: boolean;
  isZoomed?: boolean;
  isDeviceOnline?: boolean;
  isCapturing?: boolean;
  showDetectingBadge?: boolean;
}

const CameraView = React.memo<CameraViewProps>(({
  record,
  config,
  compact,
  isMain,
  isZoomed,
  isDeviceOnline = true,
  isCapturing,
  showDetectingBadge,
}) => {
  const showImage = Boolean(record?.imageUrl);

  if (!isDeviceOnline) {
    return (
      <div className="absolute inset-0 flex flex-col items-center justify-center text-app-label gap-2 bg-app-surface-subtle/60">
        <CameraOff
          size={compact ? 18 : isMain ? 40 : 28}
          className="text-red-400/80"
        />
        <span className={`font-semibold text-red-400/90 text-center ${compact ? 'text-xs' : isMain ? 'text-base' : 'text-sm'}`}>
          相机离线
        </span>
      </div>
    );
  }

  if (!record || !showImage) {
    return (
      <div className="absolute inset-0 flex flex-col items-center justify-center text-app-label gap-1">
        {!compact && isCapturing && (
          <div className="w-6 h-6 rounded-full border-2 border-app-border border-t-app-primary animate-spin" />
        )}
        <span className={`font-medium tracking-wide text-center ${compact ? 'text-xs' : 'text-sm'}`}>
          {isCapturing ? '检测中' : compact ? '待机' : '等待 PLC 触发'}
        </span>
      </div>
    );
  }

  return (
    <div className="absolute inset-0 overflow-hidden bg-app-input">
      <img
        key={record.id}
        src={record.imageUrl}
        alt={config.name}
        className="w-full h-full object-contain object-center"
        decoding="async"
      />
      {!compact && (
        <div className="absolute inset-0 p-2 flex flex-col pointer-events-none">
          <div className="flex justify-between items-start">
            <div className={`px-2 py-0.5 rounded text-xs font-bold text-white ${config.color}`}>
              {isMain ? config.name : 'Live'}
            </div>
            {showDetectingBadge && (
              <div className="flex items-center gap-1 bg-app-primary/90 text-white px-2 py-0.5 rounded text-xs font-bold">
                <span className="w-1.5 h-1.5 rounded-full bg-white animate-pulse" />
                检测中
              </div>
            )}
            {record.result === 'NG' && (
              <div className="bg-red-600 text-app-foreground px-2 py-0.5 rounded text-xs font-bold">NG</div>
            )}
          </div>
          {!isMain && !isZoomed && record.result === 'OK' && (
            <div className="mt-auto self-end bg-green-600/90 text-app-foreground px-1.5 py-0.5 rounded text-[11px] font-bold">
              OK
            </div>
          )}
        </div>
      )}
      {compact && record.result === 'NG' && (
        <div className="absolute top-1 right-1 bg-red-600 text-app-foreground px-1.5 py-0.5 rounded text-[11px] font-bold">
          NG
        </div>
      )}
    </div>
  );
});
CameraView.displayName = 'CameraView';

const ZoomModal: React.FC<{
  cameraId: number;
  record?: DetectionRecord;
  isDeviceOnline: boolean;
  onClose: () => void;
}> = ({ cameraId, record, isDeviceOnline, onClose }) => {
  const config = CAMERA_CONFIGS.find(c => c.id === cameraId)!;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-8 bg-black/80 backdrop-blur-sm">
      <div className="relative w-full max-w-5xl bg-app-surface rounded-lg overflow-hidden border border-app-border shadow-app">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 z-10 p-2 bg-black/50 hover:bg-red-500 text-white rounded-full transition-colors"
        >
          <X size={24} />
        </button>
        <div className="p-6">
          <h3 className="text-xl font-bold text-app-foreground mb-4">{config.name}</h3>
          <div className="relative aspect-video rounded-lg overflow-hidden bg-app-input border border-app-border">
            <CameraView record={record} config={config} isZoomed isDeviceOnline={isDeviceOnline} />
          </div>
        </div>
      </div>
    </div>
  );
};

export default Overview;
