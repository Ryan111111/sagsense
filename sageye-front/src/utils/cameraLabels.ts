import { CameraPosition } from '../types';

export const CAMERA_POSITION_LABELS: Record<CameraPosition, string> = {
  '上': '顶部相机',
  '左上': '进线相机',
  '右下': '出线相机',
  '中': '内线相机',
  '下': '外线相机',
};

export const CAMERA_SHORT_LABELS: Record<CameraPosition, string> = {
  '上': '顶部',
  '左上': '进线',
  '右下': '出线',
  '中': '内线',
  '下': '外线',
};

export const CAMERA_POSITIONS_ORDER: CameraPosition[] = ['上', '左上', '右下', '中', '下'];

export function getCameraPositionLabel(position: CameraPosition): string {
  return CAMERA_POSITION_LABELS[position] ?? position;
}

export function getCameraShortLabel(position: CameraPosition): string {
  return CAMERA_SHORT_LABELS[position] ?? position;
}

export function formatDetectionTimestamp(timestamp: string): string {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) {
    return timestamp;
  }

  const pad = (value: number, length = 2) => value.toString().padStart(length, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} `
    + `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}.${pad(date.getMilliseconds(), 3)}`;
}
