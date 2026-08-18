import React, { useEffect, useState } from 'react';
import SettingsLogin from './SettingsLogin';
import ParameterSettings from './ParameterSettings';
import { storage } from '../utils/storage';

const SettingsPage: React.FC = () => {
  const [authed, setAuthed] = useState(false);

  useEffect(() => {
    return () => {
      storage.clearToken();
    };
  }, []);

  if (!authed) {
    return <SettingsLogin onSuccess={() => setAuthed(true)} />;
  }

  return <ParameterSettings />;
};

export default SettingsPage;
