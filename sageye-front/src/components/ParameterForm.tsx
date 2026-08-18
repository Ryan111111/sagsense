import React, { useState } from 'react';
import { DetectionParams } from '../types';
import { Save, RotateCcw } from 'lucide-react';

interface ParameterFormProps {
  initialParams: DetectionParams;
  onSave: (params: DetectionParams) => void;
  onReset: () => void;
}

const ParameterForm: React.FC<ParameterFormProps> = ({ initialParams, onSave, onReset }) => {
  const [params, setParams] = useState<DetectionParams>(initialParams);

  const handleChange = (key: keyof DetectionParams, value: number) => {
    setParams(prev => ({ ...prev, [key]: value }));
  };

  const sections = [
    {
      title: '检测阈值参数',
      items: [
        { key: 'crackThreshold', label: '裂纹检测阈值', min: 0, max: 100, unit: '%' },
        { key: 'chipThreshold', label: '缺角检测阈值', min: 0, max: 100, unit: '%' },
        { key: 'surfaceDefectThreshold', label: '表面瑕疵阈值', min: 0, max: 100, unit: '%' },
        { key: 'sizeDeviationThreshold', label: '尺寸偏差阈值', min: 0, max: 5, step: 0.1, unit: 'mm' },
      ],
    },
    {
      title: '检测算法参数',
      items: [
        { key: 'sensitivity', label: '检测灵敏度', min: 1, max: 10, step: 1, unit: '' },
        { key: 'minDefectArea', label: '最小缺陷面积', min: 0.1, max: 50, step: 0.1, unit: 'mm²' },
        { key: 'detectionTimeout', label: '检测超时时间', min: 0.5, max: 10, step: 0.5, unit: 's' },
      ],
    },
  ];

  return (
    <div className="h-full flex flex-col min-h-0">
      <div className="flex-1 min-h-0 overflow-y-auto pr-1 custom-scrollbar space-y-3">
        {sections.map((section) => (
          <div key={section.title} className="bg-app-surface-muted rounded-lg border border-app-border overflow-hidden shadow-app">
            <div className="px-4 py-2.5 bg-app-surface-subtle border-b border-app-border">
              <h3 className="font-semibold text-sm text-app-foreground">{section.title}</h3>
            </div>
            <div className="p-4 grid grid-cols-1 lg:grid-cols-2 gap-x-8 gap-y-4">
              {section.items.map((item) => (
                <div key={item.key} className="space-y-2">
                  <div className="flex justify-between items-center gap-2">
                    <label className="text-sm font-medium text-app-foreground shrink-0">
                      {item.label}
                    </label>
                    <span className="text-sm font-bold text-app-accent tabular-nums shrink-0">
                      {params[item.key as keyof DetectionParams]}{item.unit && ` ${item.unit}`}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={item.min}
                    max={item.max}
                    step={item.step || 1}
                    value={params[item.key as keyof DetectionParams]}
                    onChange={(e) => handleChange(item.key as keyof DetectionParams, parseFloat(e.target.value))}
                    className="w-full h-1.5 bg-app-surface-subtle rounded-lg appearance-none cursor-pointer accent-app-primary"
                  />
                  <div className="flex justify-between text-[10px] text-app-muted font-mono">
                    <span>{item.min}</span>
                    <span>{item.max}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="flex-none flex justify-end gap-3 pt-3 mt-3 border-t border-app-border-subtle shrink-0">
        <button
          onClick={onReset}
          className="flex items-center gap-2 px-5 py-2 rounded-md bg-app-muted/30 hover:bg-app-muted/50 text-app-foreground text-sm font-bold transition-all"
        >
          <RotateCcw size={16} /> 恢复默认
        </button>
        <button
          onClick={() => onSave(params)}
          className="flex items-center gap-2 px-6 py-2 rounded-md bg-app-primary hover:bg-app-primary-hover text-white text-sm font-bold shadow-lg shadow-app transition-all"
        >
          <Save size={16} /> 保存配置
        </button>
      </div>
    </div>
  );
};

export default ParameterForm;
