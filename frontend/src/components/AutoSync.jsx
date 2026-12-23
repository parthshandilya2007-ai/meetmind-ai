import { useEffect } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';

let running = false;

export function AutoSync() {
  const { user } = useAuth();
  const userId = user?.id;

  useEffect(() => {
    if (!userId) return;

    const sync = async () => {
      if (running) return;
      running = true;
      for (const task of [() => api.syncGmail(15), () => api.syncCalendar()]) {
        try {
          await task();
        } catch (err) {
          console.warn('Auto sync failed:', err.message);
        }
      }
      running = false;
    };

    sync();
    const timer = setInterval(sync, 2 * 60 * 1000);
    return () => clearInterval(timer);
  }, [userId]);

  return null;
}
