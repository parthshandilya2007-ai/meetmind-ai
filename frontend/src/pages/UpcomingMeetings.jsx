import { useCallback, useEffect, useState } from 'react';
import {
  Calendar,
  CalendarClock,
  Check,
  Clock,
  Edit3,
  ExternalLink,
  Search,
  Trash2,
  Users,
  Video,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { useToast } from '../context/ToastContext';
import { StatusBadge, formatTimeDisplay } from '../components/StatusBadge';

const TABS = [
  { id: 'active', label: 'Upcoming & Active', statuses: 'scheduled,rescheduled' },
  { id: 'pending', label: 'Pending Approval', statuses: 'pending_approval,needs_clarification' },
  { id: 'conflict', label: 'Conflicts', statuses: 'conflict' },
  { id: 'all', label: 'All Meetings', statuses: '' },
];

export function UpcomingMeetings({ refreshKey, onEdit, onReschedule, onClarify, onNewMeeting }) {
  const { addToast } = useToast();
  const [tab, setTab] = useState('all');
  const [search, setSearch] = useState('');
  const [meetings, setMeetings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const selected = TABS.find((t) => t.id === tab);
      const res = await api.listMeetings({
        status: selected?.statuses || '',
        search: search.trim(),
      });
      setMeetings(res.meetings || []);
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [tab, search, addToast]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  const act = async (fn, id, successMsg) => {
    setBusyId(id);
    try {
      await fn();
      addToast(successMsg, 'success');
      load();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setBusyId('');
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Upcoming Meetings</h1>
          <p>Review scheduled events, approve AI-detected requests, resolve conflicts, and reschedule.</p>
        </div>
        <button className="btn btn-primary" onClick={onNewMeeting}>
          + Schedule Meeting
        </button>
      </div>

      <div className="card" style={{ marginBottom: 18 }}>
        <div
          className="card-body"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 14,
            flexWrap: 'wrap',
            padding: '14px 18px',
          }}
        >
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {TABS.map((t) => (
              <button
                key={t.id}
                className={`btn btn-sm ${tab === t.id ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>
          <div style={{ position: 'relative', minWidth: 240 }}>
            <Search
              size={15}
              color="#64748b"
              style={{ position: 'absolute', left: 11, top: '50%', transform: 'translateY(-50%)' }}
            />
            <input
              className="form-input"
              style={{ paddingLeft: 34 }}
              placeholder="Search title or sender..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>
      </div>

      {loading ? (
        <div className="center-loader">
          <span className="spinner" /> Loading meetings...
        </div>
      ) : meetings.length === 0 ? (
        <div className="card">
          <div className="empty-state">
            <div className="empty-state-icon">
              <Calendar size={22} />
            </div>
            <h4>No meetings found</h4>
            <p>Schedule a meeting manually or ask the MeetMind AI assistant to create one for you.</p>
          </div>
        </div>
      ) : (
        <div className="meeting-list">
          {meetings.map((m) => (
            <div key={m.id} className="meeting-item">
              <div style={{ minWidth: 0, flex: 1 }}>
                <div className="meeting-item-title">
                  {m.title}
                  <StatusBadge status={m.status} />
                  <span className="badge badge-gray">{m.source}</span>
                </div>
                <div className="meeting-meta">
                  <span>
                    <Calendar size={13} /> {m.date || 'Date missing'}
                  </span>
                  <span>
                    <Clock size={13} /> {formatTimeDisplay(m.start_time)} – {formatTimeDisplay(m.end_time)} ({m.duration_minutes}m)
                  </span>
                  <span>
                    <Video size={13} /> {m.platform}
                  </span>
                  {m.attendees?.length > 0 && (
                    <span>
                      <Users size={13} /> {m.attendees.join(', ')}
                    </span>
                  )}
                </div>
                {m.description && (
                  <p style={{ margin: '7px 0 0', fontSize: 13, color: '#475569' }}>{m.description}</p>
                )}
                {m.clarification_questions?.length > 0 && (
                  <div style={{ marginTop: 7, fontSize: 12.5, color: '#b45309' }}>
                    Clarification needed: {m.clarification_questions.join(' ')}
                  </div>
                )}
                {m.conflicts?.length > 0 && (
                  <div style={{ marginTop: 7, fontSize: 12.5, color: '#dc2626' }}>
                    Overlaps with: {m.conflicts.map((c) => c.title).join(', ')}
                  </div>
                )}
                {m.suggested_slots?.length > 0 && (
                  <div className="slot-chips">
                    {m.suggested_slots.slice(0, 4).map((slot, i) => (
                      <button
                        key={i}
                        className="slot-chip"
                        onClick={() =>
                          act(
                            () =>
                              api.rescheduleMeeting(m.id, {
                                date: slot.date,
                                start_time: slot.start_time,
                                duration_minutes: m.duration_minutes,
                              }),
                            m.id,
                            `Moved "${m.title}" to ${slot.label}`
                          )
                        }
                      >
                        Use {slot.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="meeting-actions">
                {m.meet_link && (
                  <a href={m.meet_link} target="_blank" rel="noreferrer" className="btn btn-secondary btn-sm">
                    Meet <ExternalLink size={13} />
                  </a>
                )}
                {m.needs_clarification && (
                  <button className="btn btn-primary btn-sm" onClick={() => onClarify(m)}>
                    Fill Details
                  </button>
                )}
                {(m.status === 'pending_approval' || m.pending_action) && (
                  <>
                    <button
                      className="btn btn-success btn-sm"
                      disabled={busyId === m.id}
                      onClick={() => act(() => api.approveMeeting(m.id), m.id, 'Meeting approved!')}
                    >
                      <Check size={14} /> Approve
                    </button>
                    <button
                      className="btn btn-danger btn-sm"
                      disabled={busyId === m.id}
                      onClick={() => act(() => api.rejectMeeting(m.id), m.id, 'Request rejected.')}
                    >
                      <X size={14} />
                    </button>
                  </>
                )}
                {!['cancelled', 'rejected'].includes(m.status) && (
                  <>
                    <button className="btn btn-secondary btn-sm" onClick={() => onReschedule(m)} title="Reschedule">
                      <CalendarClock size={14} />
                    </button>
                    <button className="btn btn-secondary btn-sm" onClick={() => onEdit(m)} title="Edit">
                      <Edit3 size={14} />
                    </button>
                    <button
                      className="btn btn-danger btn-sm"
                      disabled={busyId === m.id}
                      onClick={() => act(() => api.cancelMeeting(m.id), m.id, 'Meeting cancelled.')}
                      title="Cancel"
                    >
                      <X size={14} />
                    </button>
                  </>
                )}
                <button
                  className="btn btn-ghost btn-sm"
                  disabled={busyId === m.id}
                  onClick={() => act(() => api.deleteMeeting(m.id), m.id, 'Meeting deleted.')}
                  title="Delete record"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
