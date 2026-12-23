import { useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import { AuthPage } from './components/AuthPage';
import { AutoSync } from './components/AutoSync';
import { Layout } from './components/Layout';
import { MeetingModal } from './components/MeetingModal';
import { Dashboard } from './pages/Dashboard';
import { ChatAssistant } from './pages/ChatAssistant';
import { UpcomingMeetings } from './pages/UpcomingMeetings';
import { CalendarPage } from './pages/CalendarPage';
import { EmailActivity } from './pages/EmailActivity';
import { ConnectedAccounts } from './pages/ConnectedAccounts';
import { AutomationSettings } from './pages/AutomationSettings';
import { MeetingHistory } from './pages/MeetingHistory';

function AppRoutes() {
  const { user, loading } = useAuth();
  const [refreshKey, setRefreshKey] = useState(0);
  const [modalState, setModalState] = useState({
    open: false,
    mode: 'create',
    meeting: null,
    initialDate: '',
  });

  const bumpRefresh = () => setRefreshKey((k) => k + 1);

  const openModal = (mode, meeting = null, initialDate = '') => {
    setModalState({ open: true, mode, meeting, initialDate });
  };

  if (loading) {
    return (
      <div className="center-loader" style={{ minHeight: '100vh' }}>
        <span className="spinner" /> Starting MeetMind AI...
      </div>
    );
  }

  if (!user) {
    return <AuthPage />;
  }

  return (
    <Layout onOpenNewMeeting={() => openModal('create')}>
      <AutoSync />
      <Routes>
        <Route
          path="/"
          element={
            <Dashboard
              refreshKey={refreshKey}
              onOpenClarify={(m) => openModal('clarify', m)}
            />
          }
        />
        <Route path="/chat" element={<ChatAssistant onDataChanged={bumpRefresh} />} />
        <Route
          path="/meetings"
          element={
            <UpcomingMeetings
              refreshKey={refreshKey}
              onNewMeeting={() => openModal('create')}
              onEdit={(m) => openModal('edit', m)}
              onReschedule={(m) => openModal('reschedule', m)}
              onClarify={(m) => openModal('clarify', m)}
            />
          }
        />
        <Route
          path="/calendar"
          element={
            <CalendarPage
              refreshKey={refreshKey}
              onCreateForDate={(d) => openModal('create', null, d)}
              onSelectMeeting={(m) => openModal('edit', m)}
            />
          }
        />
        <Route path="/email-activity" element={<EmailActivity onDataChanged={bumpRefresh} />} />
        <Route path="/connected-accounts" element={<ConnectedAccounts />} />
        <Route path="/settings" element={<AutomationSettings />} />
        <Route path="/history" element={<MeetingHistory refreshKey={refreshKey} />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>

      <MeetingModal
        open={modalState.open}
        mode={modalState.mode}
        meeting={modalState.meeting}
        initialDate={modalState.initialDate}
        onClose={() => setModalState((s) => ({ ...s, open: false }))}
        onSaved={bumpRefresh}
      />
    </Layout>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  );
}
