export type CameraPosition = '上' | '左上' | '中' | '右下' | '下';
export type DetectionResult = 'OK' | 'NG';
export type DefectType = '裂纹' | '缺角' | '表面瑕疵' | '尺寸偏差' | '无缺陷';
export type VesselType = '上钵' | '下钵';

export interface DetectionRecord {
  id: string;
  industrialPcId: string;       // 工控机id
  cameraPosition: CameraPosition;
  timestamp: string;            // ISO 时间字符串
  result: DetectionResult;
  defectType?: DefectType;
  vesselType?: VesselType;
  objectId?: string;            // 闸钵编号
  detectionAccuracy?: number;   // 检测精度
  imageUrl: string;             // 检测图片URL
}

export interface ImageRecord {
  id: string;
  industrialPcId: string;
  objectId?: string;
  timestamp: string;
  cameraImages: Record<string, string>;  // 各摄像头id -> 图片URL
  hasDefect: boolean;
  defectType?: DefectType;
}

export interface DetectionParams {
  crackThreshold: number;        // 裂纹检测阈值 0-100
  chipThreshold: number;         // 缺角检测阈值 0-100
  surfaceDefectThreshold: number;// 表面瑕疵阈值 0-100
  sizeDeviationThreshold: number;// 尺寸偏差阈值 mm
  sensitivity: number;           // 检测灵敏度 1-10
  minDefectArea: number;         // 最小缺陷面积 mm²
  detectionTimeout: number;      // 检测超时秒
  cameraExposure: number;        // 相机曝光时间 μs
  captureInterval: number;       // 采集间隔秒
}

export interface CameraIpConfig {
  id: string;
  name: string;
  ip: string;
  position?: string;
}

export interface CameraRuntimeStatus {
  id: string;
  name: string;
  position: string;
  ip: string;
  status: 'online' | 'offline' | 'disabled';
}

export interface CameraSyncStatus {
  configured: CameraIpConfig[];
  discovered: Array<{ ip: string; serialNumber?: string; modelName?: string }>;
  matched: string[];
  missing: string[];
  extra: string[];
  perCamera: CameraRuntimeStatus[];
}

export interface SystemConfig {
  industrialPcId: string;
  detectionRunning: boolean;
  cameras: CameraIpConfig[];
}

export interface DeviceStatus {
  running: boolean;
  detecting: boolean;
  lastDetectionTime?: string;
  lastSaggarId?: string;
  lastRecordCount?: number;
  avgDetectionTime: number;      // 平均检测耗时（秒）
  avgTimeDeviation: number;      // 本次检测耗时偏差（秒）
  updateTime: string;
}

export interface CameraStatus {
  id: string;
  name: string;
  position: string;
  online: boolean;
  fault: boolean;
  todayDetections: number;
  todayNgCount: number;
  currentStatus: '检测中' | '待机';
  lastDetectionTime?: string;
}

export interface DailyStats {
  date: string;
  total: number;
  ngCount: number;
}

export interface WeeklyStats {
  week: string;
  total: number;
  ngCount: number;
}

export interface RecentRoundCameraItem {
  cameraPosition: CameraPosition;
  cameraName: string;
  result: DetectionResult;
  defectType?: DefectType;
  vesselType?: VesselType;
}

export interface RecentRoundMonitorItem {
  id: string;
  kind: 'round';
  saggarId: string;
  timestamp: string;
  vesselType: VesselType;
  result: DetectionResult;
  defectTypes: string[];
  cameras: RecentRoundCameraItem[];
  liftCompleted?: boolean | null;
  replenishCompleted?: boolean | null;
}

export interface OverviewStats {
  stationStatus: '运行中' | '停止' | '报错';
  totalDetections: number;
  ngCount: number;
  ngRate: number;
  onlineDevices: number;
  dailyStats: DailyStats[];
  weeklyStats: WeeklyStats[];
  cameraStatuses: CameraStatus[];
  latestRecords: DetectionRecord[];
}
