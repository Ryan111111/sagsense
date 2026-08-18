import React, { useState } from 'react';
import { Lock, Activity, ArrowRight } from 'lucide-react';
import { toast } from 'sonner';

const DEFAULT_PASSWORD = 'admin123';

interface SettingsLoginProps {
  onSuccess: () => void;
}

const SettingsLogin: React.FC<SettingsLoginProps> = ({ onSuccess }) => {
  const [password, setPassword] = useState('');

  const handleLogin = (e: React.FormEvent) => {
    e.preventDefault();
    if (password === DEFAULT_PASSWORD) {
      toast.success('登录成功');
      onSuccess();
    } else {
      toast.error('密码错误');
    }
  };

  return (
    <div className="h-full w-full bg-app-bg flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-app-surface rounded-2xl border border-app-border shadow-app overflow-hidden">
        <div className="p-8 pb-0 flex flex-col items-center text-center">
          <div className="bg-app-primary p-4 rounded-2xl mb-6 shadow-xl shadow-app">
            <Activity className="text-white" size={32} />
          </div>
          <h1 className="text-2xl font-black text-app-foreground tracking-tight">参数设置</h1>
          <p className="text-app-muted mt-2 text-sm">请输入密码以访问设置页面</p>
        </div>

        <form onSubmit={handleLogin} className="p-8 space-y-6">
          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-app-muted uppercase tracking-widest ml-1">
              密码
            </label>
            <div className="relative">
              <Lock className="absolute left-3 top-1/2 -translate-y-1/2 text-app-muted" size={18} />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full bg-app-input border border-app-border rounded-xl pl-10 pr-4 py-3 text-app-foreground focus:outline-none focus:ring-2 focus:ring-app-primary/50 transition-all"
                placeholder="请输入密码"
                autoFocus
                required
              />
            </div>
          </div>

          <button
            type="submit"
            className="w-full bg-app-primary hover:bg-app-primary-hover text-white font-bold py-3.5 rounded-xl shadow-lg shadow-app transition-all flex items-center justify-center gap-2 group"
          >
            进入设置 <ArrowRight size={18} className="group-hover:translate-x-1 transition-transform" />
          </button>
        </form>

        <div className="px-8 py-4 bg-app-surface-subtle border-t border-app-border text-center">
          <p className="text-xs text-app-muted">总览与记录页面无需登录</p>
        </div>
      </div>
    </div>
  );
};

export default SettingsLogin;
