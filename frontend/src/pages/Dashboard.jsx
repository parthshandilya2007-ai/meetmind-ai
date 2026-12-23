import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bot,
  Calendar,
  CalendarCheck,
  Check,
  Clock,
  ExternalLink,
  Mail,
  Sparkles,
  Users,
  Video,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { StatusBadge, formatTimeDisplay } from '../components/StatusBadge';

export function Dashboard({ refreshKey, onOpenClarify }) {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getDashboardSummary();
      setSummary(data);
    } catch (err) {
      setError(err.message || 'Unable to load dashboard summary.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  const handleApprove = async (id) => {
    setBusyId(id);
    try {
      const res = await api.approveMeeting(id);
      addToast(
        res.calendar_synced
          ? 'Meeting approved & synced to Google Calendar!'
          : 'Meeting approved and scheduled.',
        'success'
      );
      if (res.warnings?.length) addToast(res.warnings[0], 'warning');
      load();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setBusyId('');
    }
  };

  const handleReject = async (id) => {
    setBusyId(id);
    try {
      await api.rejectMeeting(id);
      addToast('Request rejected.', 'info');
      load();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setBusyId('');
    }
  };

  if (loading) {
    return (
      <div className="center-loader">
        <span className="spinner" /> Loading MeetMind AI dashboard...
      </div>
    );
  }

  if (error) {
    return (
      <div className="banner banner-red">
        <AlertTriangle size={18} style={{ flexShrink: 0 }} />
        <div>
          <strong>Dashboard unavailable:</strong> {error}
        </div>
      </div>
    );
  }

  const stats = summary?.stats || {};
  const services = summary?.services || {};

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Welcome back, {user?.name?.split(' ')[0]}</h1>
          <p>
            Overview of today&apos;s schedule, AI-detected requests, conflicts, and assistant activity ({summary?.timezone}).
          </p>
        </div>
        <Link to="/chat" className="btn btn-primary">
          <Bot size={16} />
          Ask AI Assistant
        </Link>
      </div>

      {!services.gemini_configured && (
        <div className="banner banner-amber">
          <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 1 }} />
          <div>
            <strong>Gemini API key not configured.</strong> Add <code>GEMINI_API_KEY</code> to{' '}
            <code>backend/.env</code> to enable automatic meeting extraction and AI chat.
          </div>
        </div>
      )}

      <div className="stats-grid">
        <div className="stat-card">
          <div>
            <div className="stat-label">Today&apos;s Meetings</div>
            <div className="stat-value">{stats.today_count ?? 0}</div>
            <div className="stat-sub">{summary?.today_str}</div>
          </div>
          <div className="stat-icon purple">
            <Calendar size={20} />
          </div>
        </div>

        <div className="stat-card">
          <div>
            <div className="stat-label">Upcoming Scheduled</div>
            <div className="stat-value">{stats.upcoming_count ?? 0}</div>
            <div className="stat-sub">Confirmed meetings</div>
          </div>
          <div className="stat-icon green">
            <CalendarCheck size={20} />
          </div>
        </div>

        <div className="stat-card">
          <div>
            <div className="stat-label">Pending Approvals</div>
            <div className="stat-value">{stats.pending_approvals_count ?? 0}</div>
            <div className="stat-sub">Awaiting your review</div>
          </div>
          <div className="stat-icon amber">
            <Clock size={20} />
          </div>
        </div>

        <div className="stat-card">
          <div>
            <div className="stat-label">Calendar Conflicts</div>
            <div className="stat-value">{stats.conflicts_count ?? 0}</div>
            <div className="stat-sub">Need alternative slot</div>
          </div>
          <div className="stat-icon red">
            <AlertTriangle size={20} />
          </div>
        </div>
      </div>

      <div className="grid-main-side">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          {/* Pending Approvals */}
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">
                <Sparkles size={17} color="#7c3aed" />
                Pending Approvals & Clarifications
              </h2>
              <span className="badge badge-amber">{summary?.pending_approvals?.length || 0}</span>
            </div>
            <div className="card-body">
              {summary?.pending_approvals?.length ? (
                <div className="meeting-list">
                  {summary.pending_approvals.map((m) => (
                    <div key={m.id} className="meeting-item">
                      <div style={{ minWidth: 0 }}>
                        <div className="meeting-item-title">
                          {m.title}
                          <StatusBadge status={m.status} />
                          {m.pending_action && (
                            <span className="badge badge-red">Pending {m.pending_action}</span>
                          )}
                        </div>
                        <div className="meeting-meta">
                          <span>
                            <Calendar size={13} /> {m.date || 'Date missing'}
                          </span>
                          <span>
                            <Clock size={13} /> {formatTimeDisplay(m.start_time)} ({m.duration_minutes}m)
                          </span>
                          <span>
                            <Video size={13} /> {m.platform}
                          </span>
                        </div>
                        {m.clarification_questions?.length > 0 && (
                          <div style={{ marginTop: 8, fontSize: 12.5, color: '#b45309' }}>
                            Needs info: {m.clarification_questions.join(' ')}
                          </div>
                        )}
                      </div>
                      <div className="meeting-actions">
                        {m.needs_clarification ? (
                          <button className="btn btn-secondary btn-sm" onClick={() => onOpenClarify?.(m)}>
                            Fill Details
                          </button>
                        ) : (
                          <button
                            className="btn btn-success btn-sm"
                            disabled={busyId === m.id}
                            onClick={() => handleApprove(m.id)}
                          >
                            <Check size={14} /> Approve
                          </button>
                        )}
                        <button
                          className="btn btn-danger btn-sm"
                          disabled={busyId === m.id}
                          onClick={() => handleReject(m.id)}
                        >
                          <X size={14} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-state" style={{ padding: '24px 16px' }}>
                  <p>All caught up! No pending meeting approvals or clarifications right now.</p>
                </div>
              )}
            </div>
          </div>

          {/* Today's Schedule */}
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">
                <Calendar size={17} color="#7c3aed" />
                Today&apos;s Schedule
              </h2>
              <Link to="/meetings" style={{ fontSize: 13, fontWeight: 600 }}>
                View all →
              </Link>
            </div>
            <div className="card-body">
              {summary?.todays_meetings?.length ? (
                <div className="meeting-list">
                  {summary.todays_meetings.map((m) => (
                    <div key={m.id} className="meeting-item">
                      <div>
                        <div className="meeting-item-title">
                          {m.title}
                          <StatusBadge status={m.status} />
                        </div>
                        <div className="meeting-meta">
                          <span>
                            <Clock size={13} /> {formatTimeDisplay(m.start_time)} – {formatTimeDisplay(m.end_time)}
                          </span>
                          <span>
                            <Video size={13} /> {m.platform}
                          </span>
                          {m.attendees?.length > 0 && (
                            <span>
                              <Users size={13} /> {m.attendees.length} attendee(s)
                            </span>
                          )}
                        </div>
                      </div>
                      {m.meet_link && (
                        <a href={m.meet_link} target="_blank" rel="noreferrer" className="btn btn-secondary btn-sm">
                          Join <ExternalLink size={13} />
                        </a>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-state" style={{ padding: '24px 16px' }}>
                  <p>No meetings scheduled for today ({summary?.today_str}).</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Right column */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          {/* Connected Services */}
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">
                <Activity size={17} color="#7c3aed" />
                Agent & Services Status
              </h2>
              <Link to="/connected-accounts" style={{ fontSize: 12.5, fontWeight: 600 }}>
                Manage
              </Link>
            </div>
            <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {[
                { label: 'MongoDB Database', ok: services.mongodb_connected, okText: 'Connected', offText: 'Offline' },
                { label: 'Gemini AI Engine', ok: services.gemini_configured, okText: 'Configured', offText: 'API Key Missing' },
                { label: 'Gmail API', ok: services.gmail_connected, okText: 'Connected', offText: 'Not Connected' },
                { label: 'Google Calendar', ok: services.calendar_connected, okText: 'Connected', offText: 'Not Connected' },
                { label: 'Pub/Sub Push Watch', ok: services.pubsub_watch_active, okText: 'Active', offText: 'Inactive' },
              ].map((s) => (
                <div
                  key={s.label}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    fontSize: 13.5,
                  }}
                >
                  <span style={{ color: '#334155', fontWeight: 500 }}>{s.label}</span>
                  <span className={`badge ${s.ok ? 'badge-green' : 'badge-gray'}`}>
                    {s.ok ? s.okText : s.offText}
                  </span>
                </div>
              ))}
              <div
                style={{
                  marginTop: 4,
                  paddingTop: 12,
                  borderTop: '1px solid #e5e7ef',
                  display: 'flex',
                  justifyContent: 'space-between',
                  fontSize: 13,
                }}
              >
                <span style={{ color: '#64748b' }}>Automation Mode</span>
                <span className="badge badge-purple">{services.automation_mode || 'approval'}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13 }}>
                <span style={{ color: '#64748b' }}>Emails Analyzed</span>
                <strong>{stats.emails_processed_count ?? 0}</strong>
              </div>
            </div>
          </div>

          {/* Recent Detected Requests */}
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">
                <Mail size={17} color="#7c3aed" />
                Recent Activity Log
              </h2>
            </div>
            <div className="card-body">
              {summary?.recent_logs?.length ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 11 }}>
                  {summary.recent_logs.map((log) => (
                    <div
                      key={log.id}
                      style={{
                        fontSize: 12.8,
                        borderLeft: `3px solid ${
                          log.status === 'error'
                            ? '#dc2626'
                            : log.status === 'warning'
                            ? '#d97706'
                            : '#7c3aed'
                        }`,
                        paddingLeft: 10,
                      }}
                    >
                      <div style={{ color: '#1e293b', lineHeight: 1.4 }}>{log.message}</div>
                      <div style={{ fontSize: 11.5, color: '#64748b', marginTop: 2 }}>
                        {new Date(log.created_at).toLocaleString()}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-state" style={{ padding: '20px 10px' }}>
                  <p>No automation events logged yet.</p>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
