import React, { useState, useEffect } from 'react';
import FilterBar from '../components/FilterBar';
import ImageGrid from '../components/ImageGrid';
import { ImageRecord } from '../types';
import { generateMockImageHistory } from '../utils/mockData';

const ImageGallery: React.FC = () => {
  const [images, setImages] = useState<ImageRecord[]>([]);

  useEffect(() => {
    // Generate some mock image history
    setImages(generateMockImageHistory(12));
  }, []);

  const handleSearch = (filters: any) => {
    console.log('Searching images:', filters);
  };

  const handleReset = () => {
    setImages(generateMockImageHistory(12));
  };

  return (
    <div className="max-w-[1600px] mx-auto">
      <div className="mb-6">
        <h3 className="text-lg font-bold text-white">历史图像库</h3>
        <p className="text-sm text-app-muted">多维度查看各相机采集的原始图像及判定结果</p>
      </div>

      <FilterBar 
        onSearch={handleSearch} 
        onReset={handleReset} 
        showIndustrialPc={true} 
        showObjectId={true} 
      />

      <ImageGrid images={images} />

      {/* Pagination Mock */}
      <div className="mt-8 flex items-center justify-center gap-4">
        <button className="px-4 py-2 bg-app-surface border border-app-border rounded-lg text-sm text-app-muted">上一页</button>
        <div className="flex gap-2">
          {[1, 2, 3, '...', 12].map((p, i) => (
            <button 
              key={i} 
              className={`w-10 h-10 rounded-lg flex items-center justify-center text-sm font-medium border ${
                p === 1 ? 'bg-app-primary border-app-primary text-white' : 'bg-app-surface border-app-border text-app-muted'
              }`}
            >
              {p}
            </button>
          ))}
        </div>
        <button className="px-4 py-2 bg-app-surface border border-app-border rounded-lg text-sm text-app-foreground">下一页</button>
      </div>
    </div>
  );
};

export default ImageGallery;
