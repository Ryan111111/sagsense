import {
  CameraPosition,
  CameraSyncStatus,
  DetectionParams,
  DetectionRecord,
  DeviceStatus,
  OverviewStats,
  RecentRoundCameraItem,
  RecentRoundMonitorItem,
  SystemConfig,
} from '../types';
import { CAMERA_POSITION_LABELS, CAMERA_POSITIONS_ORDER } from './cameraLabels';

const API_BASE = import.meta.env.VITE_API_BASE ?? '';

const CAMERA_NAME_TO_POSITION: Record<string, CameraPosition> = Object.fromEntries(
  Object.entries(CAMERA_POSITION_LABELS).map(([position, name]) => [name, position as CameraPosition]),
);

type LegacyRecentItem = {
  id: string;
  kind: string;
  timestamp: string;
  saggarId: string;
  cameraName?: string;
  result?: 'OK' | 'NG';
  message?: string;
};

function normalizeRoundItem(raw: Partial<RecentRoundMonitorItem> & { id: string; saggarId: string }): RecentRoundMonitorItem {
  const cameras = Array.isArray(raw.cameras) ? raw.cameras : [];
  const defectTypes = Array.isArray(raw.defectTypes) ? raw.defectTypes : [];
  const result = raw.result === 'NG' ? 'NG' : 'OK';

  return {
    id: raw.id,
    kind: 'round',
    saggarId: raw.saggarId,
    timestamp: raw.timestamp ?? '',
    vesselType: raw.vesselType === '下钵' ? '下钵' : '上钵',
    result,
    defectTypes,
    cameras,
    liftCompleted: result === 'NG' ? Boolean(raw.liftCompleted) : null,
    replenishCompleted: result === 'NG' ? Boolean(raw.replenishCompleted) : null,
  };
}

function groupLegacyRecentItems(items: LegacyRecentItem[]): RecentRoundMonitorItem[] {
  const roundMap = new Map<string, LegacyRecentItem[]>();

  for (const item of items) {
    if (item.kind === 'round-end' || !item.saggarId) {
      continue;
    }
    const group = roundMap.get(item.saggarId) ?? [];
    group.push(item);
    roundMap.set(item.saggarId, group);
  }

  const rounds: RecentRoundMonitorItem[] = [];

  for (const [saggarId, group] of roundMap) {
    const cameras: RecentRoundCameraItem[] = [];
    const defectTypes: string[] = [];

    for (const entry of group) {
      if (entry.kind !== 'detection' || !entry.cameraName || !entry.result) {
        continue;
      }
      const cameraPosition =
        CAMERA_NAME_TO_POSITION[entry.cameraName]
        ?? CAMERA_POSITIONS_ORDER.find(position => entry.cameraName?.includes(CAMERA_POSITION_LABELS[position].slice(0, 2)))
        ?? '上';

      cameras.push({
        cameraPosition,
        cameraName: entry.cameraName,
        result: entry.result,
        vesselType: '上钵',
      });
    }

    const hasNg = cameras.some(camera => camera.result === 'NG');
    const lastTimestamp = group[group.length - 1]?.timestamp ?? '';

    rounds.push(
      normalizeRoundItem({
        id: `round-${saggarId}`,
        saggarId,
        timestamp: lastTimestamp,
        vesselType: '上钵',
        result: hasNg ? 'NG' : 'OK',
        defectTypes,
        cameras,
        liftCompleted: hasNg ? false : null,
        replenishCompleted: hasNg ? false : null,
      }),
    );
  }

  return rounds;
}

export function normalizeRecentMonitorItems(items: unknown[] | undefined): RecentRoundMonitorItem[] {
  if (!items?.length) {
    return [];
  }

  const first = items[0] as Partial<RecentRoundMonitorItem> & LegacyRecentItem;
  if (first.kind === 'round') {
    return items.map(item => normalizeRoundItem(item as RecentRoundMonitorItem));
  }

  return groupLegacyRecentItems(items as LegacyRecentItem[]);
}

function normalizeDeviceStatus(data: DeviceStatus): DeviceStatus {
  return {
    ...data,
    avgDetectionTime: data.avgDetectionTime ?? 0,
    avgTimeDeviation: data.avgTimeDeviation ?? 0,
    updateTime: data.updateTime ?? new Date().toLocaleTimeString('zh-CN', { hour12: false }),
  };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!response.ok) {
    throw new Error(`API ${path} failed: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export async function fetchOverviewStats(): Promise<OverviewStats> {
  return request<OverviewStats>('/api/overview');
}

export async function fetchDetectionStatus(): Promise<DeviceStatus> {
  const data = await request<DeviceStatus>('/api/detection/status');
  return normalizeDeviceStatus(data);
}

export async function fetchDetectionHistory(limit = 500): Promise<DetectionRecord[]> {
  return request<DetectionRecord[]>(`/api/detection/history?limit=${limit}`);
}

export async function fetchRecentMonitor(limit = 50): Promise<RecentRoundMonitorItem[]> {
  const data = await request<{ items?: unknown[] }>(`/api/detection/recent?limit=${limit}`);
  return normalizeRecentMonitorItems(data.items);
}

export async function fetchLatestRound(): Promise<DetectionRecord[]> {
  return request<DetectionRecord[]>('/api/detection/latest-round');
}

export async function startDetection(): Promise<DeviceStatus> {
  const data = await request<DeviceStatus>('/api/detection/start', { method: 'POST' });
  return normalizeDeviceStatus(data);
}

export async function stopDetection(): Promise<DeviceStatus> {
  const data = await request<DeviceStatus>('/api/detection/stop', { method: 'POST' });
  return normalizeDeviceStatus(data);
}

export async function fetchParams(): Promise<DetectionParams> {
  return request<DetectionParams>('/api/params');
}

export async function updateParams(params: DetectionParams): Promise<DetectionParams> {
  return request<DetectionParams>('/api/params', {
    method: 'PUT',
    body: JSON.stringify(params),
  });
}

export async function fetchSystemConfig(): Promise<SystemConfig> {
  return request<SystemConfig>('/api/system/config');
}

export async function saveSystemConfig(config: SystemConfig): Promise<SystemConfig> {
  return request<SystemConfig>('/api/system/config', {
    method: 'PUT',
    body: JSON.stringify({
      industrialPcId: config.industrialPcId,
      cameras: config.cameras.map(camera => ({
        id: camera.id,
        name: camera.name,
        ip: camera.ip,
        position: camera.position,
      })),
    }),
  });
}

export async function fetchCameraSyncStatus(): Promise<CameraSyncStatus> {
  return request<CameraSyncStatus>('/api/cameras/sync-status');
}
