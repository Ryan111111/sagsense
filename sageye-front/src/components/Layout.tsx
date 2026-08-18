import React, { useState, useEffect } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  History,
  Settings,
  Activity,
  LayoutDashboard,
  LucideIcon,
} from 'lucide-react';
import { storage } from '../utils/storage';

const NAV_ICON_SIZE = 36;

const navItems: { path: string; Icon: LucideIcon; label: string }[] = [
  { path: '/', Icon: LayoutDashboard, label: '首页' },
  { path: '/history', Icon: History, label: '记录' },
  { path: '/settings', Icon: Settings, label: '设置' },
];

const Layout: React.FC = () => {
  const location = useLocation();
  const [currentTime, setCurrentTime] = useState(new Date());
  const [industrialPcId, setIndustrialPcId] = useState(
    () => storage.getSystemConfig().industrialPcId
  );

  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date());
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    setIndustrialPcId(storage.getSystemConfig().industrialPcId);
  }, [location.pathname]);

  const getCurrentLabel = () => industrialPcId;

  return (
    <div className="flex h-screen w-full bg-app-bg text-app-foreground overflow-hidden">
      <aside className="w-48 bg-app-sidebar border-r border-app-border flex flex-col shrink-0">
        <div className="h-20 flex flex-col items-center justify-center gap-1.5 border-b border-app-border shrink-0">
          <div className="bg-app-primary p-2 rounded-lg">
            <Activity className="text-white" size={24} />
          </div>
          <span className="text-xs font-bold text-app-foreground tracking-wide text-center">SagSense</span>
        </div>

        <nav className="flex-1 flex flex-col items-center gap-2 py-4 px-3 overflow-y-auto">
          {navItems.map(({ path, Icon, label }) => (
            <NavLink
              key={path}
              to={path}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center gap-2 w-28 h-28 rounded-xl text-center transition-all duration-200 ${
                  isActive
                    ? 'bg-app-nav-active-bg text-app-nav-active-text font-semibold shadow-inner'
                    : 'text-app-label hover:bg-app-surface-subtle hover:text-app-foreground'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon size={NAV_ICON_SIZE} strokeWidth={isActive ? 2.5 : 2} />
                  <span className="text-base tracking-wide font-medium text-center">{label}</span>
                </>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="py-5 flex flex-col items-center justify-center gap-2 border-t border-app-border-subtle">
          <div className="w-2.5 h-2.5 rounded-full bg-green-500 animate-pulse"></div>
          <div className="text-xs text-app-label font-mono text-center">V3.1</div>
        </div>
      </aside>

      <main className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="h-16 bg-app-header border-b border-app-border flex items-center justify-between px-8 shrink-0">
          <div className="flex items-center gap-4">
            <h2 className="text-xl font-bold text-app-foreground tracking-tight">
              {getCurrentLabel()}
            </h2>
          </div>
          <div className="flex items-center gap-6">
            <div className="bg-app-clock px-4 py-1.5 rounded-lg text-lg font-mono font-bold text-app-clock-text shadow-inner">
              {currentTime.toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric' })}{' '}
              {currentTime.toLocaleTimeString('zh-CN', { hour12: false })}
            </div>
          </div>
        </header>

        <section className="flex-1 relative bg-app-bg overflow-hidden">
          <Outlet />
        </section>
      </main>
    </div>
  );
};

export default Layout;
