import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  BellRing,
  Calendar,
  CheckCircle2,
  Database,
  Link2,
  Mail,
  ShieldCheck,
  Sparkles,
  Unlink,
} from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export function ConnectedAccounts() {
  const { health, refreshHealth, refreshUser } = useAuth();
  const { addToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const [gmailStatus, setGmailStatus] = useState(null);
  const [calendarStatus, setCalendarStatus] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [g, c] = await Promise.all([api.getGmailStatus(), api.getCalendarStatus()]);
      setGmailStatus(g);
      setCalendarStatus(c);
      await refreshHealth();
    } catch (err) {
      addToast(err.message, 'error');
    }
  }, [addToast, refreshHealth]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const result = searchParams.get('google');
    if (result === 'connected') {
      addToast(`Connected Google account ${searchParams.get('email') || ''}!`, 'success');
      refreshUser();
      load();
      setSearchParams({}, { replace: true });
    } else if (result === 'error') {
      addToast(`Google OAuth error: ${searchParams.get('reason') || 'unknown'}`, 'error');
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, setSearchParams, addToast, refreshUser, load]);

  const handleConnectGoogle = async () => {
    setBusy(true);
    try {
      const { auth_url } = await api.getGoogleOAuthUrl();
      window.location.href = auth_url;
    } catch (err) {
      addToast(err.message, 'warning');
      setBusy(false);
    }
  };

  const handleDisconnectGoogle = async () => {
    setBusy(true);
    try {
      await api.disconnectGoogle();
      addToast('Google account disconnected and tokens cleared.', 'info');
      await refreshUser();
      load();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleEnableWatch = async () => {
    setBusy(true);
    try {
      const res = await api.setupGmailWatch();
      addToast(`Gmail Pub/Sub watch enabled (historyId: ${res.history_id}).`, 'success');
      load();
    } catch (err) {
      addToast(err.message, 'warning');
    } finally {
      setBusy(false);
    }
  };

  const googleConnected = Boolean(gmailStatus?.connected);
  const envServices = health?.services || {};

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Connected Accounts</h1>
          <p>Connect Google OAuth 2.0 for Gmail push monitoring, Google Calendar sync, and Google Meet links.</p>
        </div>
      </div>

      {/* Main Google Integration Card */}
      <div className="card" style={{ marginBottom: 18 }}>
        <div className="card-header">
          <h2 className="card-title">
            <Link2 size={17} color="#7c3aed" />
            Google Workspace (Gmail + Calendar + Meet)
          </h2>
          <span className={`badge ${googleConnected ? 'badge-green' : 'badge-gray'}`}>
            {googleConnected ? 'Connected' : 'Not Connected'}
          </span>
        </div>
        <div className="card-body">
          <div
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              justifyContent: 'space-between',
              gap: 16,
              flexWrap: 'wrap',
            }}
          >
            <div style={{ maxWidth: 640 }}>
              <p style={{ margin: '0 0 10px', fontSize: 14, color: '#334155', lineHeight: 1.55 }}>
                MeetMind AI uses one secure Google OAuth 2.0 connection to read incoming emails via Gmail API,
                receive real-time updates through Google Cloud Pub/Sub, check availability, create Calendar events,
                and generate Google Meet links.
              </p>
              {googleConnected ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: 13 }}>
                  <div>
                    <CheckCircle2 size={14} color="#059669" style={{ verticalAlign: 'middle', marginRight: 6 }} />
                    Connected account: <strong>{gmailStatus?.email}</strong>
                  </div>
                  <div style={{ color: '#64748b' }}>
                    Last sync: {gmailStatus?.last_sync_at ? new Date(gmailStatus.last_sync_at).toLocaleString() : 'Never'}
                  </div>
                  <div style={{ color: '#64748b' }}>
                    Pub/Sub Watch:{' '}
                    <strong>{gmailStatus?.watch_active ? `Active (expires ${gmailStatus.watch_expiration || 'soon'})` : 'Inactive'}</strong>
                  </div>
                </div>
              ) : (
                <div className="banner banner-purple" style={{ marginBottom: 0, fontSize: 13 }}>
                  <ShieldCheck size={17} style={{ flexShrink: 0, marginTop: 1 }} />
                  <div>
                    OAuth refresh tokens are encrypted using Fernet before being stored in MongoDB.
                    {!envServices.google_oauth?.configured && (
                      <>
                        {' '}Add <code>GOOGLE_CLIENT_ID</code> and <code>GOOGLE_CLIENT_SECRET</code> to{' '}
                        <code>backend/.env</code> to enable the OAuth button.
                      </>
                    )}
                  </div>
                </div>
              )}
            </div>

            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              {googleConnected ? (
                <>
                  <button className="btn btn-secondary" onClick={handleEnableWatch} disabled={busy}>
                    <BellRing size={15} />
                    {gmailStatus?.watch_active ? 'Refresh Pub/Sub Watch' : 'Enable Pub/Sub Watch'}
                  </button>
                  <button className="btn btn-danger" onClick={handleDisconnectGoogle} disabled={busy}>
                    <Unlink size={15} /> Disconnect
                  </button>
                </>
              ) : (
                <button className="btn btn-primary" onClick={handleConnectGoogle} disabled={busy}>
                  <Link2 size={15} /> Connect Google Account
                </button>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Environment Readiness Grid */}
      <div className="grid-2">
        {[
          {
            title: 'MongoDB Atlas / Local',
            icon: Database,
            ready: envServices.mongodb?.connected,
            envKey: 'MONGODB_URI',
            desc: envServices.mongodb?.connected
              ? `Connected to database "${envServices.mongodb?.database}".`
              : envServices.mongodb?.error || 'Configure a reachable MongoDB Atlas or local URI.',
          },
          {
            title: 'Google Gemini AI',
            icon: Sparkles,
            ready: envServices.gemini?.configured,
            envKey: 'GEMINI_API_KEY',
            desc: envServices.gemini?.configured
              ? `Using official google-genai SDK with model ${envServices.gemini?.model}.`
              : 'Required for structured JSON meeting intent detection and AI chat.',
          },
          {
            title: 'Google OAuth 2.0',
            icon: Calendar,
            ready: envServices.google_oauth?.configured,
            envKey: 'GOOGLE_CLIENT_ID & GOOGLE_CLIENT_SECRET',
            desc: `Redirect URI: ${envServices.google_oauth?.redirect_uri || 'http://localhost:8000/api/auth/google/callback'}`,
          },
          {
            title: 'Google Cloud Pub/Sub',
            icon: Mail,
            ready: envServices.pubsub?.configured,
            envKey: 'GMAIL_PUBSUB_TOPIC & PUBSUB_VERIFICATION_TOKEN',
            desc: 'Enables push notifications to /api/webhooks/gmail/pubsub without polling.',
          },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <div key={item.title} className="card">
              <div className="card-body">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 9, fontWeight: 700, fontSize: 14.5 }}>
                    <Icon size={18} color="#7c3aed" />
                    {item.title}
                  </div>
                  <span className={`badge ${item.ready ? 'badge-green' : 'badge-amber'}`}>
                    {item.ready ? 'Ready' : 'Needs Setup'}
                  </span>
                </div>
                <p style={{ margin: '0 0 8px', fontSize: 13, color: '#475569', lineHeight: 1.5 }}>{item.desc}</p>
                <div style={{ fontSize: 11.5, color: '#64748b' }}>
                  Env variable: <code>{item.envKey}</code>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {calendarStatus?.scopes?.length > 0 && (
        <div className="card" style={{ marginTop: 18 }}>
          <div className="card-header">
            <h3 className="card-title">Granted OAuth Scopes</h3>
          </div>
          <div className="card-body" style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {calendarStatus.scopes.map((s) => (
              <span key={s} className="badge badge-gray" style={{ textTransform: 'none' }}>
                {s}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
