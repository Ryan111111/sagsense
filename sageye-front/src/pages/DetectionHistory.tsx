import React, { useState, useEffect, useCallback } from 'react';
import FilterBar, { HistoryFilters } from '../components/FilterBar';
import HistoryTable from '../components/HistoryTable';
import { DetectionRecord } from '../types';
import { fetchDetectionHistory } from '../utils/api';

const applyFilters = (records: DetectionRecord[], filters: HistoryFilters): DetectionRecord[] => {
  let filtered = records;

  if (filters.results.length > 0 && filters.results.length < 2) {
    filtered = filtered.filter(record => filters.results.includes(record.result));
  }

  if (filters.defectTypes.length > 0 && filters.defectTypes.length < 5) {
    filtered = filtered.filter(record =>
      filters.defectTypes.includes(record.defectType ?? '无缺陷'),
    );
  }

  if (filters.startDate || filters.endDate) {
    filtered = filtered.filter(record => {
      const recordDate = new Date(record.timestamp);
      if (filters.startDate) {
        const start = new Date(filters.startDate);
        start.setHours(0, 0, 0, 0);
        if (recordDate < start) return false;
      }
      if (filters.endDate) {
        const end = new Date(filters.endDate);
        end.setHours(23, 59, 59, 999);
        if (recordDate > end) return false;
      }
      return true;
    });
  }

  return filtered;
};

interface RecordStats {
  total: number;
  okCount: number;
  ngCount: number;
  ngRate: number;
}

const computeStats = (records: DetectionRecord[]): RecordStats => {
  const total = records.length;
  const ngCount = records.filter(record => record.result === 'NG').length;
  const okCount = total - ngCount;
  const ngRate = total > 0 ? (ngCount / total) * 100 : 0;
  return { total, okCount, ngCount, ngRate };
};

const HistorySummary: React.FC<{ stats: RecordStats }> = ({ stats }) => (
  <div className="bg-app-surface-muted rounded-lg border border-app-border shadow-app p-4 shrink-0">
    <p className="text-xs text-app-muted uppercase tracking-wider font-semibold mb-3">查询统计</p>
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      <div className="text-center px-3 py-2 rounded-lg bg-app-surface-subtle border border-app-border-subtle">
        <p className="text-2xl font-bold text-app-foreground tabular-nums">{stats.total}</p>
        <p className="text-xs text-app-muted mt-1">总检测数量</p>
      </div>
      <div className="text-center px-3 py-2 rounded-lg bg-app-surface-subtle border border-app-border-subtle">
        <p className="text-2xl font-bold text-green-500 tabular-nums">{stats.okCount}</p>
        <p className="text-xs text-app-muted mt-1">OK 数量</p>
      </div>
      <div className="text-center px-3 py-2 rounded-lg bg-app-surface-subtle border border-app-border-subtle">
        <p className="text-2xl font-bold text-red-500 tabular-nums">{stats.ngCount}</p>
        <p className="text-xs text-app-muted mt-1">NG 数量</p>
      </div>
      <div className="text-center px-3 py-2 rounded-lg bg-app-surface-subtle border border-app-border-subtle">
        <p className="text-2xl font-bold text-orange-500 tabular-nums">{stats.ngRate.toFixed(1)}%</p>
        <p className="text-xs text-app-muted mt-1">NG 率</p>
      </div>
    </div>
  </div>
);

const DetectionHistory: React.FC = () => {
  const [allRecords, setAllRecords] = useState<DetectionRecord[]>([]);
  const [records, setRecords] = useState<DetectionRecord[]>([]);
  const [summary, setSummary] = useState<RecordStats>({
    total: 0,
    okCount: 0,
    ngCount: 0,
    ngRate: 0,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchDetectionHistory(500)
      .then((data) => {
        setAllRecords(data);
        setRecords(data);
        setSummary(computeStats(data));
        setError(null);
      })
      .catch((err) => {
        console.error(err);
        setError('加载历史记录失败');
        setAllRecords([]);
        setRecords([]);
        setSummary(computeStats([]));
      })
      .finally(() => setLoading(false));
  }, []);

  const handleSearch = useCallback((filters: HistoryFilters) => {
    const filtered = applyFilters(allRecords, filters);
    setRecords(filtered);
    setSummary(computeStats(filtered));
  }, [allRecords]);

  const handleReset = () => {
    setRecords([...allRecords]);
    setSummary(computeStats(allRecords));
  };

  if (loading) {
    return (
      <div className="h-full flex items-center justify-center text-app-muted bg-app-bg">
        加载历史记录...
      </div>
    );
  }

  return (
    <div className="h-full w-full p-4 overflow-hidden flex flex-col gap-3 bg-app-bg">
      {error && (
        <div className="text-sm text-red-400 bg-red-500/10 border border-red-500/20 rounded-lg px-4 py-2">
          {error}
        </div>
      )}
      <HistorySummary stats={summary} />
      <FilterBar onSearch={handleSearch} onReset={handleReset} />
      <HistoryTable records={records} />
    </div>
  );
};

export default DetectionHistory;
