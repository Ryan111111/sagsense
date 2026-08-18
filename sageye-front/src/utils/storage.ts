import { DetectionParams, SystemConfig } from '../types';
import { DEFAULT_PARAMS, DEFAULT_SYSTEM_CONFIG } from './mockData';

const KEYS = {
  HISTORY: 'saggar_detection_history',
  PARAMS: 'saggar_detection_params',
  SYSTEM: 'saggar_system_config',
  TOKEN: 'saggar_auth_token',
};

export const storage = {
  getHistory: (): any[] => {
    const data = localStorage.getItem(KEYS.HISTORY);
    return data ? JSON.parse(data) : [];
  },
  saveHistory: (record: any) => {
    const history = storage.getHistory();
    history.unshift(record);
    localStorage.setItem(KEYS.HISTORY, JSON.stringify(history.slice(0, 100))); // Keep last 100
  },
  getParams: (): DetectionParams => {
    const data = localStorage.getItem(KEYS.PARAMS);
    return data ? JSON.parse(data) : DEFAULT_PARAMS;
  },
  saveParams: (params: DetectionParams) => {
    localStorage.setItem(KEYS.PARAMS, JSON.stringify(params));
  },
  resetParams: () => {
    localStorage.removeItem(KEYS.PARAMS);
  },
  getSystemConfig: (): SystemConfig => {
    const data = localStorage.getItem(KEYS.SYSTEM);
    if (!data) return DEFAULT_SYSTEM_CONFIG;
    const parsed = JSON.parse(data) as Partial<SystemConfig>;
    return { ...DEFAULT_SYSTEM_CONFIG, ...parsed, cameras: parsed.cameras ?? DEFAULT_SYSTEM_CONFIG.cameras };
  },
  saveSystemConfig: (config: SystemConfig) => {
    localStorage.setItem(KEYS.SYSTEM, JSON.stringify(config));
  },
  resetSystemConfig: () => {
    localStorage.removeItem(KEYS.SYSTEM);
  },
  setToken: (token: string) => {
    localStorage.setItem(KEYS.TOKEN, token);
  },
  getToken: () => {
    return localStorage.getItem(KEYS.TOKEN);
  },
  clearToken: () => {
    localStorage.removeItem(KEYS.TOKEN);
  }
};
