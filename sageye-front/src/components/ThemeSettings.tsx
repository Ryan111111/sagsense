import React from 'react';
import { Moon, Sun } from 'lucide-react';
import { useTheme } from '../context/ThemeContext';
import { ThemeMode } from '../utils/theme';

const ThemeSettings: React.FC = () => {
  const { theme, setTheme } = useTheme();

  const options: { value: ThemeMode; label: string; description: string; icon: React.ReactNode }[] = [
    {
      value: 'light',
      label: '浅色主题',
      description: 'supOS 风格蓝色调，适合明亮环境',
      icon: <Sun size={22} className="text-amber-500" />,
    },
    {
      value: 'dark',
      label: '深色主题',
      description: '低亮度界面，适合长时间监控',
      icon: <Moon size={22} className="text-indigo-400" />,
    },
  ];

  return (
    <div className="h-full flex flex-col min-h-0">
      <div className="flex-1 min-h-0 overflow-y-auto pr-1 custom-scrollbar">
        <div className="bg-app-surface-muted rounded-lg border border-app-border overflow-hidden shadow-app">
          <div className="px-6 py-3.5 bg-app-surface-subtle border-b border-app-border flex items-center gap-2">
            <Sun size={18} className="text-app-accent" />
            <h3 className="font-semibold text-base text-app-foreground">界面主题</h3>
          </div>
          <div className="p-6">
            <p className="text-sm text-app-muted mb-5">
              选择浅色或深色界面风格。浅色主题参考 supOS 工业平台蓝色调设计。
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {options.map(option => {
                const selected = theme === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    onClick={() => setTheme(option.value)}
                    className={`relative flex flex-col items-start gap-3 p-5 rounded-xl border-2 text-left transition-all ${
                      selected
                        ? 'border-app-primary bg-app-accent-muted shadow-app'
                        : 'border-app-border bg-app-surface hover:border-app-primary/40 hover:bg-app-surface-subtle'
                    }`}
                  >
                    <div className="flex items-center gap-3 w-full">
                      <div className={`p-2.5 rounded-lg ${selected ? 'bg-app-primary/10' : 'bg-app-surface-subtle'}`}>
                        {option.icon}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="font-semibold text-app-foreground">{option.label}</p>
                        <p className="text-xs text-app-muted mt-0.5">{option.description}</p>
                      </div>
                      <div
                        className={`w-5 h-5 rounded-full border-2 shrink-0 flex items-center justify-center ${
                          selected ? 'border-app-primary' : 'border-app-border'
                        }`}
                      >
                        {selected && <div className="w-2.5 h-2.5 rounded-full bg-app-primary" />}
                      </div>
                    </div>
                    <div
                      className={`w-full h-16 rounded-lg overflow-hidden border border-app-border-subtle ${
                        option.value === 'light'
                          ? 'bg-gradient-to-br from-[#eef3fb] via-white to-[#e8f1ff]'
                          : 'bg-gradient-to-br from-[#0f172a] via-[#1e293b] to-[#0f172a]'
                      }`}
                    >
                      <div className="h-4 bg-app-primary/80 w-full" />
                      <div className="flex gap-1.5 p-2">
                        <div className={`h-6 w-8 rounded ${option.value === 'light' ? 'bg-white' : 'bg-slate-700'}`} />
                        <div className={`h-6 flex-1 rounded ${option.value === 'light' ? 'bg-[#e8f1ff]' : 'bg-slate-800'}`} />
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ThemeSettings;
