import { useCallback, useEffect, useState } from 'react';
import { Activity, History } from 'lucide-react';
import { api } from '../services/api';
import { useToast } from '../context/ToastContext';
import { StatusBadge, formatTimeDisplay } from '../components/StatusBadge';

export function MeetingHistory({ refreshKey }) {
  const { addToast } = useToast();
  const [view, setView] = useState('meetings');
  const [meetings, setMeetings] = useState([]);
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [mRes, lRes] = await Promise.all([api.listMeetings({ limit: 200 }), api.getLogs(150)]);
      setMeetings(mRes.meetings || []);
      setLogs(lRes.logs || []);
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Meeting History & Audit Log</h1>
          <p>Complete record of all detected meetings and every automated action taken by MeetMind AI.</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button
            className={`btn btn-sm ${view === 'meetings' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setView('meetings')}
          >
            <History size={14} /> Meetings ({meetings.length})
          </button>
          <button
            className={`btn btn-sm ${view === 'logs' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setView('logs')}
          >
            <Activity size={14} /> Audit Logs ({logs.length})
          </button>
        </div>
      </div>

      <div className="card" style={{ overflow: 'hidden' }}>
        {loading ? (
          <div className="center-loader">
            <span className="spinner" /> Loading history...
          </div>
        ) : view === 'meetings' ? (
          meetings.length === 0 ? (
            <div className="empty-state">
              <h4>No meeting history yet</h4>
              <p>Scheduled, rescheduled, cancelled, and rejected meetings will appear here.</p>
            </div>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Title</th>
                    <th>Date & Time</th>
                    <th>Source</th>
                    <th>Platform</th>
                    <th>Status</th>
                    <th>Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {meetings.map((m) => (
                    <tr key={m.id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{m.title}</div>
                        {m.source_sender && (
                          <div style={{ fontSize: 12, color: '#64748b' }}>From: {m.source_sender}</div>
                        )}
                      </td>
                      <td style={{ whiteSpace: 'nowrap', fontSize: 13 }}>
                        {m.date || 'TBD'} · {formatTimeDisplay(m.start_time)} ({m.duration_minutes}m)
                      </td>
                      <td>
                        <span className="badge badge-gray">{m.source}</span>
                      </td>
                      <td style={{ fontSize: 13 }}>{m.platform}</td>
                      <td>
                        <StatusBadge status={m.status} />
                      </td>
                      <td style={{ fontSize: 12, color: '#64748b', whiteSpace: 'nowrap' }}>
                        {new Date(m.updated_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : logs.length === 0 ? (
          <div className="empty-state">
            <h4>No automation logs yet</h4>
            <p>All AI scheduling actions, syncs, approvals, and errors are recorded here.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Action</th>
                  <th>Actor</th>
                  <th>Details</th>
                  <th>Status</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((l) => (
                  <tr key={l.id}>
                    <td>
                      <code style={{ fontSize: 12 }}>{l.action}</code>
                    </td>
                    <td style={{ fontSize: 12.5 }}>{l.actor}</td>
                    <td style={{ fontSize: 13, maxWidth: 420 }}>{l.message}</td>
                    <td>
                      <span
                        className={`badge ${
                          l.status === 'error'
                            ? 'badge-red'
                            : l.status === 'warning'
                            ? 'badge-amber'
                            : l.status === 'skipped'
                            ? 'badge-gray'
                            : 'badge-green'
                        }`}
                      >
                        {l.status}
                      </span>
                    </td>
                    <td style={{ fontSize: 12, color: '#64748b', whiteSpace: 'nowrap' }}>
                      {new Date(l.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
