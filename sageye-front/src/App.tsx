import React from 'react';
import { AppRouter } from './router';
import { Toaster } from 'sonner';
import { useTheme } from './context/ThemeContext';

function AppContent() {
  const { theme } = useTheme();

  return (
    <>
      <AppRouter />
      <Toaster position="top-right" richColors theme={theme} />
    </>
  );
}

function App() {
  return <AppContent />;
}

export default App;
