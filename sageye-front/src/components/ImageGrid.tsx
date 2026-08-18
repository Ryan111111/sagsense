import React from 'react';
import { ImageRecord } from '../types';
import { Maximize2, Camera } from 'lucide-react';

interface ImageGridProps {
  images: ImageRecord[];
}

const ImageGrid: React.FC<ImageGridProps> = ({ images }) => {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 overflow-auto flex-1 custom-scrollbar pr-1">
      {images.map((record) => (
        <div key={record.id} className="bg-app-surface-muted rounded-lg border border-app-border overflow-hidden shadow-app hover:shadow-app transition-all group h-fit">
          <div className="relative aspect-video bg-black overflow-hidden">
            <img 
              src={record.cameraImages['上'] || ''} 
              alt="Saggar detection" 
              className="w-full h-full object-contain group-hover:scale-105 transition-transform duration-500"
            />
            <div className={`absolute top-3 right-3 px-2 py-1 rounded text-xs font-bold uppercase ${
              record.hasDefect ? 'bg-red-600 text-white shadow-app' : 'bg-green-600 text-white shadow-app'
            }`}>
              {record.hasDefect ? '有缺陷' : '无缺陷'}
            </div>
            <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center pointer-events-none">
              <Maximize2 size={32} className="text-white" />
            </div>
          </div>
          
          <div className="p-4 space-y-3">
            <div className="flex justify-between items-start">
              <div>
                <p className="text-base font-bold text-app-foreground">{record.objectId || '未知编号'}</p>
                <p className="text-sm text-app-muted mt-1 font-mono">
                  {new Date(record.timestamp).toLocaleString('zh-CN')}
                </p>
              </div>
              <div className="flex gap-1.5">
                {['上', '中', '下'].map(pos => (
                  <div key={pos} className="w-6 h-6 rounded bg-app-surface-subtle border border-app-border flex items-center justify-center" title={`${pos}相机`}>
                    <Camera size={14} className="text-app-muted" />
                  </div>
                ))}
              </div>
            </div>
            
            {record.hasDefect && (
              <div className="bg-red-500/10 border border-red-500/20 rounded px-3 py-1.5">
                <p className="text-xs font-semibold text-red-500 uppercase">缺陷类型: {record.defectType}</p>
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
  );
};

export default ImageGrid;
