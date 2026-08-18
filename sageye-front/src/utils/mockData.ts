import { 
  DetectionRecord, 
  ImageRecord, 
  DetectionParams,
  SystemConfig,
  DeviceStatus, 
  DefectType, 
  CameraPosition,
  CameraStatus,
  DailyStats,
  WeeklyStats,
  OverviewStats,
  DetectionResult,
  VesselType,
} from '../types';
import { CAMERA_POSITIONS_ORDER } from './cameraLabels';
import { buildSaggarId } from './saggarId';

export const DEFAULT_PARAMS: DetectionParams = {
  crackThreshold: 85,
  chipThreshold: 75,
  surfaceDefectThreshold: 90,
  sizeDeviationThreshold: 0.5,
  sensitivity: 8,
  minDefectArea: 2.5,
  detectionTimeout: 2,
  cameraExposure: 1000,
  captureInterval: 3,
};

export const DEFAULT_SYSTEM_CONFIG: SystemConfig = {
  industrialPcId: '15#-1-1',
  detectionRunning: false,
  cameras: [
    { id: 'cam-1', name: '顶部相机', ip: '192.168.2.101' },
    { id: 'cam-2', name: '进线相机', ip: '192.168.2.102' },
    { id: 'cam-3', name: '出线相机', ip: '' },
    { id: 'cam-4', name: '内线相机', ip: '192.168.2.104' },
    { id: 'cam-5', name: '外线相机', ip: '192.168.2.105' },
  ],
};

const MOCK_NG_RATE = 0.05;

const DEFECT_TYPES: DefectType[] = ['裂纹', '缺角', '表面瑕疵', '尺寸偏差'];

const rollMockNg = (): boolean => Math.random() < MOCK_NG_RATE;

const generateDetectionAccuracy = (result: DetectionResult): number => {
  const base = result === 'OK'
    ? 92 + Math.random() * 7.99
    : 65 + Math.random() * 24.99;
  return Number(base.toFixed(2));
};

const rollMockVesselType = (objectId?: string): VesselType => {
  if (objectId) {
    return objectId.length % 2 === 0 ? '上钵' : '下钵';
  }
  return rollMockNg() ? '下钵' : '上钵';
};

export const generateMockRecord = (position?: CameraPosition, objectId?: string): DetectionRecord => {
  const isNG = rollMockNg();
  const result = isNG ? 'NG' : 'OK';
  const defectType = isNG ? DEFECT_TYPES[Math.floor(Math.random() * DEFECT_TYPES.length)] : '无缺陷';
  const vesselType = rollMockVesselType(objectId);
  
  return {
    id: Math.random().toString(36).substr(2, 9),
    industrialPcId: DEFAULT_SYSTEM_CONFIG.industrialPcId,
    cameraPosition: position || CAMERA_POSITIONS_ORDER[Math.floor(Math.random() * CAMERA_POSITIONS_ORDER.length)],
    timestamp: new Date().toISOString(),
    result,
    defectType,
    vesselType,
    objectId: objectId ?? `OBJ-${Math.floor(Math.random() * 10000).toString().padStart(5, '0')}`,
    detectionAccuracy: generateDetectionAccuracy(result),
    imageUrl: `https://modao.cc/agent-py/media/generated_images/2026-06-08/642b096bba984d909bb627f31e1f982f.jpg#desc=%E4%B8%80%E5%BC%A0%E9%AB%98%E8%B4%A8%E9%87%8F%E3%80%81%E8%A7%86%E8%A7%89%E7%B2%BE%E7%BE%8E%E3%80%81%E7%AE%80%E7%BA%A6%E9%A3%8E%E6%A0%BC%E7%9A%84%E7%A4%BA%E4%BE%8B%E5%9B%BE%E7%89%87%EF%BC%8C%E7%AC%A6%E5%90%88%E7%8E%B0%E4%BB%A3%20Web%20%E8%AE%BE%E8%AE%A1%E5%AE%A1%E7%BE%8E'OK' ? 'Healthy%20Saggar' : 'Defective%20Saggar'}`,
  };
};

export const generateMockHistory = (count: number): DetectionRecord[] => {
  const industrialPcId = DEFAULT_SYSTEM_CONFIG.industrialPcId;
  const records: DetectionRecord[] = [];

  for (let i = 0; i < count; i += 1) {
    const vesselIndex = Math.floor(i / CAMERA_POSITIONS_ORDER.length);
    const cameraIndex = i % CAMERA_POSITIONS_ORDER.length;
    const baseDate = new Date();
    baseDate.setMinutes(baseDate.getMinutes() - vesselIndex * 5);

    const saggarId = buildSaggarId(industrialPcId, baseDate, vesselIndex + 1);
    const captureDate = new Date(baseDate);
    captureDate.setMilliseconds(cameraIndex * 137);

    const record = generateMockRecord(CAMERA_POSITIONS_ORDER[cameraIndex], saggarId);
    record.industrialPcId = industrialPcId;
    record.objectId = saggarId;
    record.timestamp = captureDate.toISOString();
    records.push(record);
  }

  return records;
};

export const generateMockImageHistory = (count: number): ImageRecord[] => {
  return Array.from({ length: count }, (_, i) => {
    const isNG = rollMockNg();
    const date = new Date();
    date.setHours(date.getHours() - i);
    
    return {
      id: Math.random().toString(36).substr(2, 9),
      industrialPcId: DEFAULT_SYSTEM_CONFIG.industrialPcId,
      objectId: `OBJ-${Math.floor(Math.random() * 10000).toString().padStart(5, '0')}`,
      timestamp: date.toISOString(),
      cameraImages: {
        '上': `https://modao.cc/agent-py/media/generated_images/2026-06-08/d8a2e3080c4d4133b227aa4548a2ec2e.jpg#desc=Top%20View`,
        '左上': `https://modao.cc/agent-py/media/generated_images/2026-06-08/21a30ec4c67b4348b0a8e7236dfa296b.jpg#desc=TopLeft%20View`,
        '中': `https://modao.cc/agent-py/media/generated_images/2026-06-08/e27ae9daea8f4b8c8c2ebc615af18826.jpg#desc=Center%20View`,
        '右下': `https://modao.cc/agent-py/media/generated_images/2026-06-08/7d7d3e0976434924ba0a57453a7cd492.jpg#desc=BottomRight%20View`,
        '下': `https://modao.cc/agent-py/media/generated_images/2026-06-08/511062a63ebd4d20b6758635d2f230a2.jpg#desc=Bottom%20View`,
      },
      hasDefect: isNG,
      defectType: isNG ? DEFECT_TYPES[Math.floor(Math.random() * DEFECT_TYPES.length)] : '无缺陷',
    };
  });
};

export const getCameraStatuses = (): CameraStatus[] => [
  { id: 'cam-1', name: '相机1', position: '上', online: true, fault: false, todayDetections: 128, todayNgCount: 6, currentStatus: '待机', lastDetectionTime: new Date().toISOString() },
  { id: 'cam-2', name: '相机2', position: '左上', online: true, fault: false, todayDetections: 142, todayNgCount: 7, currentStatus: '待机', lastDetectionTime: new Date().toISOString() },
  { id: 'cam-3', name: '相机3', position: '中', online: true, fault: false, todayDetections: 95, todayNgCount: 5, currentStatus: '待机', lastDetectionTime: new Date().toISOString() },
  { id: 'cam-4', name: '相机4', position: '右下', online: true, fault: false, todayDetections: 136, todayNgCount: 7, currentStatus: '待机', lastDetectionTime: new Date().toISOString() },
  { id: 'cam-5', name: '相机5', position: '下', online: true, fault: false, todayDetections: 118, todayNgCount: 6, currentStatus: '待机', lastDetectionTime: new Date().toISOString() },
];

export const getDailyStats = (): DailyStats[] => {
  return [
    { date: '05-13', total: 128, ngCount: 6 },
    { date: '05-14', total: 142, ngCount: 7 },
    { date: '05-15', total: 95, ngCount: 5 },
    { date: '05-16', total: 136, ngCount: 7 },
    { date: '05-17', total: 118, ngCount: 6 },
    { date: '05-18', total: 145, ngCount: 7 },
    { date: '05-19', total: 102, ngCount: 5 },
  ];
};

export const getWeeklyStats = (): WeeklyStats[] => [
  { week: 'W1', total: 8500, ngCount: 425 },
  { week: 'W2', total: 9200, ngCount: 460 },
  { week: 'W3', total: 8800, ngCount: 440 },
  { week: 'W4', total: 9500, ngCount: 475 },
  { week: 'W5', total: 9100, ngCount: 455 },
  { week: 'W6', total: 8900, ngCount: 445 },
  { week: 'W7', total: 9300, ngCount: 465 },
  { week: 'W8', total: 9600, ngCount: 480 },
];

export const getOverviewStats = (): OverviewStats => {
  const daily = getDailyStats();
  const latestRecords = generateMockHistory(10);
  return {
    stationStatus: '运行中',
    totalDetections: 886,
    ngCount: 44,
    ngRate: 5.0,
    onlineDevices: 5,
    dailyStats: daily,
    weeklyStats: getWeeklyStats(),
    cameraStatuses: getCameraStatuses(),
    latestRecords: latestRecords,
  };
};
