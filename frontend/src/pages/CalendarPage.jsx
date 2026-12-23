import { useCallback, useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, Plus, RefreshCw } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { StatusBadge, formatTimeDisplay } from '../components/StatusBadge';

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function pad(n) {
  return String(n).padStart(2, '0');
}

function toIsoDate(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function CalendarPage({ refreshKey, onCreateForDate, onSelectMeeting }) {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [cursor, setCursor] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });
  const [meetings, setMeetings] = useState([]);
  const [syncing, setSyncing] = useState(false);
  const [selectedDay, setSelectedDay] = useState(() => toIsoDate(new Date()));

  const load = useCallback(async () => {
    try {
      const res = await api.listMeetings({ limit: 300 });
      setMeetings(
        (res.meetings || []).filter((m) => m.date && !['cancelled', 'rejected'].includes(m.status))
      );
    } catch (err) {
      addToast(err.message, 'error');
    }
  }, [addToast]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  const handleSyncCalendar = async () => {
    setSyncing(true);
    try {
      const res = await api.syncCalendar();
      addToast(`Synced Google Calendar: ${res.imported} imported, ${res.updated} updated.`, 'success');
      load();
    } catch (err) {
      addToast(err.message, 'warning');
    } finally {
      setSyncing(false);
    }
  };

  const todayIso = toIsoDate(new Date());

  const calendarCells = useMemo(() => {
    const year = cursor.getFullYear();
    const month = cursor.getMonth();
    const firstDay = new Date(year, month, 1);
    const startOffset = firstDay.getDay();
    const startDate = new Date(year, month, 1 - startOffset);

    return Array.from({ length: 42 }, (_, idx) => {
      const d = new Date(startDate);
      d.setDate(startDate.getDate() + idx);
      return {
        date: d,
        iso: toIsoDate(d),
        inMonth: d.getMonth() === month,
      };
    });
  }, [cursor]);

  const eventsByDate = useMemo(() => {
    const map = {};
    for (const m of meetings) {
      if (!map[m.date]) map[m.date] = [];
      map[m.date].push(m);
    }
    return map;
  }, [meetings]);

  const selectedDayMeetings = eventsByDate[selectedDay] || [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Calendar</h1>
          <p>Interactive monthly view with Google Calendar synchronization ({user?.timezone || 'Asia/Kolkata'}).</p>
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <button className="btn btn-secondary" onClick={handleSyncCalendar} disabled={syncing}>
            <RefreshCw size={15} />
            {syncing ? 'Syncing...' : 'Sync Google Calendar'}
          </button>
          <button className="btn btn-primary" onClick={() => onCreateForDate(selectedDay)}>
            <Plus size={15} />
            Add Event
          </button>
        </div>
      </div>

      <div className="grid-main-side">
        <div className="card" style={{ overflow: 'hidden' }}>
          <div className="calendar-header">
            <h2 className="card-title" style={{ fontSize: 17 }}>
              {cursor.toLocaleDateString('en-US', { month: 'long', year: 'numeric' })}
            </h2>
            <div style={{ display: 'flex', gap: 6 }}>
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() - 1, 1))}
              >
                <ChevronLeft size={15} />
              </button>
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => {
                  const now = new Date();
                  setCursor(new Date(now.getFullYear(), now.getMonth(), 1));
                  setSelectedDay(toIsoDate(now));
                }}
              >
                Today
              </button>
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1))}
              >
                <ChevronRight size={15} />
              </button>
            </div>
          </div>

          <div className="calendar-grid">
            {WEEKDAYS.map((wd) => (
              <div key={wd} className="calendar-weekday">
                {wd}
              </div>
            ))}
            {calendarCells.map((cell) => {
              const dayEvents = eventsByDate[cell.iso] || [];
              const isSelected = cell.iso === selectedDay;
              return (
                <div
                  key={cell.iso}
                  className={`calendar-cell ${cell.inMonth ? '' : 'other-month'} ${
                    cell.iso === todayIso ? 'today' : ''
                  }`}
                  style={isSelected ? { boxShadow: 'inset 0 0 0 2px #7c3aed' } : undefined}
                  onClick={() => setSelectedDay(cell.iso)}
                >
                  <div className="calendar-day-num">{cell.date.getDate()}</div>
                  {dayEvents.slice(0, 3).map((ev) => (
                    <button
                      key={ev.id}
                      className={`calendar-event-pill ${ev.status}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectMeeting(ev);
                      }}
                      title={`${ev.title} (${formatTimeDisplay(ev.start_time)})`}
                    >
                      {ev.start_time ? `${ev.start_time} ` : ''}
                      {ev.title}
                    </button>
                  ))}
                  {dayEvents.length > 3 && (
                    <div style={{ fontSize: 11, color: '#64748b', fontWeight: 600 }}>
                      +{dayEvents.length - 3} more
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div className="card" style={{ height: 'fit-content' }}>
          <div className="card-header">
            <h3 className="card-title">{selectedDay}</h3>
            <button className="btn btn-secondary btn-sm" onClick={() => onCreateForDate(selectedDay)}>
              + Add
            </button>
          </div>
          <div className="card-body">
            {selectedDayMeetings.length ? (
              <div className="meeting-list">
                {selectedDayMeetings.map((m) => (
                  <div
                    key={m.id}
                    className="meeting-item"
                    style={{ cursor: 'pointer', padding: 12 }}
                    onClick={() => onSelectMeeting(m)}
                  >
                    <div>
                      <div className="meeting-item-title" style={{ fontSize: 13.5 }}>
                        {m.title}
                        <StatusBadge status={m.status} />
                      </div>
                      <div className="meeting-meta" style={{ fontSize: 12 }}>
                        <span>
                          {formatTimeDisplay(m.start_time)} – {formatTimeDisplay(m.end_time)}
                        </span>
                        <span>{m.platform}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty-state" style={{ padding: '24px 12px' }}>
                <p>No meetings on {selectedDay}.</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
