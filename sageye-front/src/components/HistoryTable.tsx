import React, { useState, useEffect, useMemo } from 'react';
import { X, ZoomIn, ImageOff, ChevronLeft, ChevronRight } from 'lucide-react';
import { DetectionRecord } from '../types';
import { formatDetectionTimestamp, getCameraPositionLabel } from '../utils/cameraLabels';

interface HistoryTableProps {
  records: DetectionRecord[];
}

const PAGE_SIZE = 10;

const HistoryImagePreview: React.FC<{
  record: DetectionRecord;
  onClose: () => void;
}> = ({ record, onClose }) => (
  <div
    className="fixed inset-0 z-50 flex items-center justify-center p-6 bg-black/80 backdrop-blur-sm"
    onClick={onClose}
  >
    <div
      className="relative w-full max-w-5xl bg-app-surface rounded-lg overflow-hidden border border-app-border shadow-app"
      onClick={e => e.stopPropagation()}
    >
      <button
        type="button"
        onClick={onClose}
        className="absolute top-4 right-4 z-10 p-2 bg-black/50 hover:bg-red-500 text-white rounded-full transition-colors"
        aria-label="关闭"
      >
        <X size={22} />
      </button>
      <div className="p-5 border-b border-app-border">
        <h3 className="text-lg font-bold text-app-foreground">{getCameraPositionLabel(record.cameraPosition)}</h3>
        <p className="text-sm text-app-muted mt-1 font-mono">{record.objectId || '-'}</p>
      </div>
      <div className="relative aspect-video bg-app-input">
        {record.imageUrl ? (
          <img
            src={record.imageUrl}
            alt={getCameraPositionLabel(record.cameraPosition)}
            className="w-full h-full object-contain"
          />
        ) : (
          <div className="absolute inset-0 flex items-center justify-center text-app-muted gap-2">
            <ImageOff size={24} />
            <span>暂无图片</span>
          </div>
        )}
        <span className={`absolute top-4 left-4 px-3 py-1 rounded-full text-sm font-bold ${
          record.result === 'OK'
            ? 'bg-green-600 text-white'
            : 'bg-red-600 text-white'
        }`}>
          {record.result}
        </span>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 p-5 text-sm">
        <div>
          <p className="text-app-muted mb-1">检测时间</p>
          <p className="text-app-foreground font-mono tabular-nums">
            {formatDetectionTimestamp(record.timestamp)}
          </p>
        </div>
        <div>
          <p className="text-app-muted mb-1">检测精度</p>
          <p className="text-app-foreground font-mono tabular-nums">
            {record.detectionAccuracy != null ? record.detectionAccuracy.toFixed(2) : '-'}
          </p>
        </div>
        <div>
          <p className="text-app-muted mb-1">缺陷类型</p>
          <p className="text-app-foreground">{record.defectType || '-'}</p>
        </div>
        <div>
          <p className="text-app-muted mb-1">相机位置</p>
          <p className="text-app-foreground">{getCameraPositionLabel(record.cameraPosition)}</p>
        </div>
      </div>
    </div>
  </div>
);

const HistoryTable: React.FC<HistoryTableProps> = ({ records }) => {
  const [previewRecord, setPreviewRecord] = useState<DetectionRecord | null>(null);
  const [page, setPage] = useState(1);

  const totalPages = Math.max(1, Math.ceil(records.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);

  useEffect(() => {
    setPage(1);
  }, [records]);

  useEffect(() => {
    if (page > totalPages) {
      setPage(totalPages);
    }
  }, [page, totalPages]);

  const pageRecords = useMemo(
    () => records.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE),
    [records, currentPage],
  );

  const rangeStart = records.length === 0 ? 0 : (currentPage - 1) * PAGE_SIZE + 1;
  const rangeEnd = Math.min(currentPage * PAGE_SIZE, records.length);

  return (
    <>
      <div className="bg-app-surface-muted rounded-lg border border-app-border overflow-hidden shadow-app flex-1 flex flex-col min-h-0">
        <div className="flex-1 overflow-hidden">
          <table className="w-full text-left border-collapse table-fixed">
            <thead>
              <tr className="bg-app-surface-subtle border-b border-app-border">
                <th className="px-4 py-3.5 text-sm font-semibold text-app-muted uppercase tracking-wider">闸钵编号</th>
                <th className="px-4 py-3.5 text-sm font-semibold text-app-muted uppercase tracking-wider">相机位置</th>
                <th className="px-4 py-3.5 text-sm font-semibold text-app-muted uppercase tracking-wider">检测时间</th>
                <th className="px-4 py-3.5 text-sm font-semibold text-app-muted uppercase tracking-wider">检测结果</th>
                <th className="px-4 py-3.5 text-sm font-semibold text-app-muted uppercase tracking-wider">检测精度</th>
                <th className="px-4 py-3.5 text-sm font-semibold text-app-muted uppercase tracking-wider">缺陷类型</th>
                <th className="px-4 py-3.5 text-sm font-semibold text-app-muted uppercase tracking-wider w-28">
                  缩略图
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-app-border-subtle">
              {records.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-16 text-center text-app-muted">
                    暂无记录
                  </td>
                </tr>
              ) : (
                pageRecords.map(record => (
                  <tr
                    key={record.id}
                    className="hover:bg-app-surface-subtle even:bg-app-surface-subtle/50 transition-colors group"
                  >
                    <td className="px-4 py-2.5">
                      <span className="text-sm font-medium text-app-foreground">{record.objectId || '-'}</span>
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-app-surface-subtle text-app-foreground border border-app-border">
                        {getCameraPositionLabel(record.cameraPosition)}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="text-sm text-app-muted font-mono tabular-nums">
                        {formatDetectionTimestamp(record.timestamp)}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold ${
                        record.result === 'OK'
                          ? 'bg-green-500/20 text-green-500 border border-green-500/30'
                          : 'bg-red-500/20 text-red-500 border border-red-500/30'
                      }`}>
                        {record.result}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="text-sm text-app-foreground font-mono tabular-nums">
                        {record.detectionAccuracy != null ? record.detectionAccuracy.toFixed(2) : '-'}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="text-sm text-app-foreground">{record.defectType || '-'}</span>
                    </td>
                    <td className="px-4 py-2">
                      {record.imageUrl ? (
                        <button
                          type="button"
                          onClick={() => setPreviewRecord(record)}
                          className="relative w-20 h-14 rounded-md overflow-hidden border border-app-border bg-app-input group/thumb hover:border-app-primary/60 transition-colors"
                          title="点击查看大图"
                        >
                          <img
                            src={record.imageUrl}
                            alt={getCameraPositionLabel(record.cameraPosition)}
                            className="w-full h-full object-cover"
                            loading="lazy"
                          />
                          <div className="absolute inset-0 bg-black/40 opacity-0 group-hover/thumb:opacity-100 transition-opacity flex items-center justify-center">
                            <ZoomIn size={18} className="text-white" />
                          </div>
                        </button>
                      ) : (
                        <div className="w-20 h-14 rounded-md border border-dashed border-app-border bg-app-surface-subtle flex items-center justify-center text-app-muted">
                          <ImageOff size={16} />
                        </div>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="px-6 py-3 bg-app-surface-muted border-t border-app-border flex items-center justify-between shrink-0">
          <span className="text-sm text-app-muted">
            {records.length === 0
              ? '共 0 条记录'
              : `第 ${rangeStart}-${rangeEnd} 条，共 ${records.length} 条 · 第 ${currentPage}/${totalPages} 页`}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setPage(p => Math.max(1, p - 1))}
              disabled={currentPage <= 1}
              className="inline-flex items-center gap-1 px-4 py-1.5 bg-app-surface-subtle border border-app-border rounded-md text-sm text-app-foreground hover:bg-app-accent-muted transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <ChevronLeft size={16} />
              上一页
            </button>
            <button
              type="button"
              onClick={() => setPage(p => Math.min(totalPages, p + 1))}
              disabled={currentPage >= totalPages}
              className="inline-flex items-center gap-1 px-4 py-1.5 bg-app-primary border border-app-primary rounded-md text-sm text-white hover:bg-app-primary-hover transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              下一页
              <ChevronRight size={16} />
            </button>
          </div>
        </div>
      </div>

      {previewRecord && (
        <HistoryImagePreview
          record={previewRecord}
          onClose={() => setPreviewRecord(null)}
        />
      )}
    </>
  );
};

export default HistoryTable;
