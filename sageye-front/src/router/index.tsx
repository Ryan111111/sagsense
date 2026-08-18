import { Routes, Route, Navigate } from 'react-router-dom';
import Layout from '../components/Layout';
import Overview from '../pages/Overview';
import DetectionHistory from '../pages/DetectionHistory';
import SettingsPage from '../pages/SettingsPage';

export const AppRouter = () => {
  return (
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<Overview />} />
        <Route path="realtime" element={<Navigate to="/" replace />} />
        <Route path="history" element={<DetectionHistory />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
};
