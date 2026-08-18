import { DetectionRecord, CameraPosition } from '../types';
import { generateMockRecord } from './mockData';

export interface GalleryImage {
  name: string;
  url: string;
}

export async function fetchGalleryImages(): Promise<GalleryImage[]> {
  const response = await fetch('/api/images');
  if (!response.ok) {
    return [];
  }
  const data = await response.json() as { images?: GalleryImage[] };
  return data.images ?? [];
}

export function buildRecordWithImage(
  position: CameraPosition,
  imageUrl: string,
): DetectionRecord {
  return {
    ...generateMockRecord(position),
    imageUrl,
  };
}
