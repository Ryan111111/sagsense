import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock, User, Activity, ArrowRight } from 'lucide-react';
import { storage } from '../utils/storage';
import { toast } from 'sonner';

const Login: React.FC = () => {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const navigate = useNavigate();

  const handleLogin = (e: React.FormEvent) => {
    e.preventDefault();
    // Simple mock validation
    if (username === 'admin' && password === 'admin123') {
      storage.setToken('mock-token-123');
      toast.success('登录成功');
      navigate('/settings');
    } else {
      toast.error('用户名或密码错误');
    }
  };

  return (
    <div className="min-h-screen w-full bg-app-bg flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-app-surface rounded-3xl border border-app-border shadow-2xl overflow-hidden">
        <div className="p-8 pb-0 flex flex-col items-center text-center">
          <div className="bg-app-primary p-4 rounded-2xl mb-6 shadow-xl shadow-app">
            <Activity className="text-white" size={32} />
          </div>
          <h1 className="text-2xl font-black text-white tracking-tight">匣钵检测 HIM</h1>
          <p className="text-app-muted mt-2 text-sm">参数设置专用访问通道</p>
        </div>

        <form onSubmit={handleLogin} className="p-8 space-y-6">
          <div className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-app-muted uppercase tracking-widest ml-1">用户名</label>
              <div className="relative">
                <User className="absolute left-3 top-1/2 -translate-y-1/2 text-app-muted" size={18} />
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full bg-app-bg border border-app-border rounded-xl pl-10 pr-4 py-3 text-app-foreground focus:outline-none focus:ring-2 focus:ring-app-primary/50 transition-all"
                  placeholder="admin"
                  required
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-app-muted uppercase tracking-widest ml-1">密码</label>
              <div className="relative">
                <Lock className="absolute left-3 top-1/2 -translate-y-1/2 text-app-muted" size={18} />
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full bg-app-bg border border-app-border rounded-xl pl-10 pr-4 py-3 text-app-foreground focus:outline-none focus:ring-2 focus:ring-app-primary/50 transition-all"
                  placeholder="••••••••"
                  required
                />
              </div>
            </div>
          </div>

          <button
            type="submit"
            className="w-full bg-app-primary hover:bg-app-primary-hover text-white font-bold py-3.5 rounded-xl shadow-app shadow-app transition-all flex items-center justify-center gap-2 group"
          >
            进入系统 <ArrowRight size={18} className="group-hover:translate-x-1 transition-transform" />
          </button>
        </form>
        
        <div className="px-8 py-6 bg-app-bg/50 border-t border-app-border text-center">
          <p className="text-xs text-app-muted">
            © 2026 工业视觉检测事业部 | 系统版本 v2.4.0
          </p>
        </div>
      </div>
    </div>
  );
};

export default Login;
