import React, { useState } from 'react';
import { Search, RotateCcw } from 'lucide-react';
import { DefectType, DetectionResult } from '../types';

export interface HistoryFilters {
  results: DetectionResult[];
  defectTypes: DefectType[];
  startDate: string;
  endDate: string;
  industrialPcId: string;
  objectId: string;
}

interface FilterBarProps {
  onSearch: (filters: HistoryFilters) => void;
  onReset: () => void;
  showIndustrialPc?: boolean;
  showObjectId?: boolean;
}

const RESULT_OPTIONS: { value: DetectionResult; label: string }[] = [
  { value: 'OK', label: 'OK (合格)' },
  { value: 'NG', label: 'NG (不合格)' },
];

const DEFECT_OPTIONS: { value: DefectType; label: string }[] = [
  { value: '裂纹', label: '裂纹' },
  { value: '缺角', label: '缺角' },
  { value: '表面瑕疵', label: '表面瑕疵' },
  { value: '尺寸偏差', label: '尺寸偏差' },
  { value: '无缺陷', label: '无缺陷' },
];

const ALL_RESULTS = RESULT_OPTIONS.map(item => item.value);
const ALL_DEFECTS = DEFECT_OPTIONS.map(item => item.value);

const createDefaultFilters = (): HistoryFilters => ({
  results: [...ALL_RESULTS],
  defectTypes: [...ALL_DEFECTS],
  startDate: '',
  endDate: '',
  industrialPcId: '',
  objectId: '',
});

interface CheckboxGroupProps<T extends string> {
  label: string;
  options: { value: T; label: string }[];
  selected: T[];
  onChange: (values: T[]) => void;
}

function CheckboxGroup<T extends string>({
  label,
  options,
  selected,
  onChange,
}: CheckboxGroupProps<T>) {
  const toggle = (value: T, checked: boolean) => {
    if (checked) {
      onChange([...selected, value]);
      return;
    }
    onChange(selected.filter(item => item !== value));
  };

  return (
    <div className="space-y-2">
      <p className="text-sm font-semibold text-app-muted uppercase tracking-wider">{label}</p>
      <div className="flex flex-wrap gap-x-4 gap-y-2">
        {options.map(option => (
          <label
            key={option.value}
            className="inline-flex items-center gap-2 cursor-pointer text-sm text-app-foreground select-none"
          >
            <input
              type="checkbox"
              checked={selected.includes(option.value)}
              onChange={event => toggle(option.value, event.target.checked)}
              className="w-4 h-4 rounded border-app-border bg-app-input text-app-primary focus:ring-app-primary/50 focus:ring-offset-0"
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </div>
  );
}

const FilterBar: React.FC<FilterBarProps> = ({ onSearch, onReset, showIndustrialPc, showObjectId }) => {
  const [filters, setFilters] = useState<HistoryFilters>(createDefaultFilters);

  const handleReset = () => {
    const defaults = createDefaultFilters();
    setFilters(defaults);
    onReset();
  };

  const handleSearch = () => {
    onSearch(filters);
  };

  return (
    <div className="bg-app-surface-muted p-4 rounded-lg border border-app-border mb-0 shadow-app shrink-0">
      <div className="flex flex-col gap-4">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <CheckboxGroup
            label="检测结果"
            options={RESULT_OPTIONS}
            selected={filters.results}
            onChange={results => setFilters(prev => ({ ...prev, results }))}
          />
          <CheckboxGroup
            label="缺陷类型"
            options={DEFECT_OPTIONS}
            selected={filters.defectTypes}
            onChange={defectTypes => setFilters(prev => ({ ...prev, defectTypes }))}
          />
        </div>

        <div className="flex flex-wrap items-end gap-4">
          {showIndustrialPc && (
            <div className="space-y-1.5 min-w-[160px]">
              <label className="text-sm font-semibold text-app-muted uppercase tracking-wider">工控机 ID</label>
              <input
                type="text"
                placeholder="输入 ID..."
                value={filters.industrialPcId}
                onChange={event => setFilters(prev => ({ ...prev, industrialPcId: event.target.value }))}
                className="w-full bg-app-input border border-app-border text-app-foreground text-base rounded-md px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-app-primary/50"
              />
            </div>
          )}

          {showObjectId && (
            <div className="space-y-1.5 min-w-[160px]">
              <label className="text-sm font-semibold text-app-muted uppercase tracking-wider">物体编号</label>
              <input
                type="text"
                placeholder="输入编号..."
                value={filters.objectId}
                onChange={event => setFilters(prev => ({ ...prev, objectId: event.target.value }))}
                className="w-full bg-app-input border border-app-border text-app-foreground text-base rounded-md px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-app-primary/50"
              />
            </div>
          )}

          <div className="space-y-1.5">
            <label className="text-sm font-semibold text-app-muted uppercase tracking-wider">时间区间</label>
            <div className="flex items-center gap-2">
              <input
                type="date"
                value={filters.startDate}
                max={filters.endDate || undefined}
                onChange={event => setFilters(prev => ({ ...prev, startDate: event.target.value }))}
                className="w-[150px] bg-app-input border border-app-border text-app-foreground text-base rounded-md px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-app-primary/50"
              />
              <span className="text-app-muted text-sm shrink-0">至</span>
              <input
                type="date"
                value={filters.endDate}
                min={filters.startDate || undefined}
                onChange={event => setFilters(prev => ({ ...prev, endDate: event.target.value }))}
                className="w-[150px] bg-app-input border border-app-border text-app-foreground text-base rounded-md px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-app-primary/50"
              />
            </div>
          </div>

          <div className="flex items-center gap-2 ml-auto">
            <button
              onClick={handleSearch}
              className="bg-app-primary hover:bg-app-primary-hover text-white text-base px-4 py-2 rounded-md font-medium transition-colors flex items-center justify-center gap-2"
            >
              <Search size={18} /> 查询
            </button>
            <button
              onClick={handleReset}
              className="bg-app-muted/30 hover:bg-app-muted/50 text-app-foreground text-base px-4 py-2 rounded-md font-medium transition-colors flex items-center justify-center gap-2"
            >
              <RotateCcw size={18} /> 重置
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default FilterBar;
