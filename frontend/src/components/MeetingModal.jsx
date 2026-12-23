import { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { api } from '../services/api';
import { useToast } from '../context/ToastContext';

const PLATFORMS = ['Google Meet', 'Zoom', 'Microsoft Teams', 'Phone', 'In-person'];

export function MeetingModal({ open, onClose, onSaved, mode = 'create', meeting = null, initialDate = '' }) {
  const { addToast } = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [form, setForm] = useState({
    title: '',
    date: '',
    start_time: '15:00',
    duration_minutes: 30,
    attendees: '',
    platform: 'Google Meet',
    description: '',
    location: '',
    create_google_meet: true,
  });

  useEffect(() => {
    if (!open) return;
    if (meeting && mode !== 'create') {
      setForm({
        title: meeting.title || '',
        date: meeting.date || initialDate || '',
        start_time: meeting.start_time || '15:00',
        duration_minutes: meeting.duration_minutes || 30,
        attendees: (meeting.attendees || []).join(', '),
        platform: meeting.platform || 'Google Meet',
        description: meeting.description || '',
        location: meeting.location || '',
        create_google_meet: true,
      });
    } else {
      const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
      setForm({
        title: '',
        date: initialDate || tomorrow,
        start_time: '15:00',
        duration_minutes: 30,
        attendees: '',
        platform: 'Google Meet',
        description: '',
        location: '',
        create_google_meet: true,
      });
    }
  }, [open, meeting, mode, initialDate]);

  if (!open) return null;

  const parseAttendees = () =>
    form.attendees
      .split(',')
      .map((e) => e.trim())
      .filter(Boolean);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      if (mode === 'reschedule' && meeting) {
        const res = await api.rescheduleMeeting(meeting.id, {
          date: form.date,
          start_time: form.start_time,
          duration_minutes: Number(form.duration_minutes),
        });
        if (res.conflict) {
          addToast('That time conflicts with an existing meeting. Please pick another slot.', 'warning');
        } else {
          addToast(`Rescheduled "${meeting.title}".`, 'success');
          onSaved?.();
          onClose();
        }
      } else if (mode === 'clarify' && meeting) {
        await api.clarifyMeeting(meeting.id, {
          title: form.title,
          date: form.date,
          start_time: form.start_time,
          duration_minutes: Number(form.duration_minutes),
          attendees: parseAttendees(),
          platform: form.platform,
        });
        addToast('Meeting details updated and ready for approval.', 'success');
        onSaved?.();
        onClose();
      } else if (mode === 'edit' && meeting) {
        await api.updateMeeting(meeting.id, {
          title: form.title,
          date: form.date,
          start_time: form.start_time,
          duration_minutes: Number(form.duration_minutes),
          attendees: parseAttendees(),
          platform: form.platform,
          description: form.description,
          location: form.location,
        });
        addToast('Meeting updated.', 'success');
        onSaved?.();
        onClose();
      } else {
        const res = await api.createMeeting({
          title: form.title,
          date: form.date,
          start_time: form.start_time,
          duration_minutes: Number(form.duration_minutes),
          attendees: parseAttendees(),
          platform: form.platform,
          description: form.description,
          location: form.location,
          create_google_meet: form.create_google_meet,
        });
        if (res.meeting?.status === 'conflict') {
          addToast('Meeting saved with a conflict status. Review suggested slots.', 'warning');
        } else {
          addToast(
            res.meeting?.calendar_synced
              ? 'Meeting scheduled and synced to Google Calendar!'
              : 'Meeting scheduled in MeetMind AI.',
            'success'
          );
        }
        onSaved?.();
        onClose();
      }
    } catch (err) {
      addToast(err.message || 'Could not save meeting.', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const titleMap = {
    create: 'Schedule New Meeting',
    edit: 'Edit Meeting',
    reschedule: 'Reschedule Meeting',
    clarify: 'Provide Missing Details',
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3>{titleMap[mode] || 'Meeting'}</h3>
          <button className="btn btn-ghost btn-icon" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="modal-body">
            {mode !== 'reschedule' && (
              <div className="form-group">
                <label className="form-label">Meeting Title</label>
                <input
                  className="form-input"
                  required
                  placeholder="e.g., Project Discussion"
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                />
              </div>
            )}

            <div className="form-row-3">
              <div className="form-group">
                <label className="form-label">Date</label>
                <input
                  type="date"
                  className="form-input"
                  required
                  value={form.date}
                  onChange={(e) => setForm({ ...form, date: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Start Time</label>
                <input
                  type="time"
                  className="form-input"
                  required
                  value={form.start_time}
                  onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Duration (min)</label>
                <input
                  type="number"
                  min={5}
                  max={480}
                  className="form-input"
                  required
                  value={form.duration_minutes}
                  onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })}
                />
              </div>
            </div>

            {mode !== 'reschedule' && (
              <>
                <div className="form-row">
                  <div className="form-group">
                    <label className="form-label">Platform</label>
                    <select
                      className="form-select"
                      value={form.platform}
                      onChange={(e) => setForm({ ...form, platform: e.target.value })}
                    >
                      {PLATFORMS.map((p) => (
                        <option key={p} value={p}>
                          {p}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label">Location (optional)</label>
                    <input
                      className="form-input"
                      placeholder="Office / Room / Link"
                      value={form.location}
                      onChange={(e) => setForm({ ...form, location: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label">Participant Emails (comma-separated)</label>
                  <input
                    className="form-input"
                    placeholder="alex@example.com, priya@example.com"
                    value={form.attendees}
                    onChange={(e) => setForm({ ...form, attendees: e.target.value })}
                  />
                </div>

                {mode !== 'clarify' && (
                  <div className="form-group">
                    <label className="form-label">Description / Agenda</label>
                    <textarea
                      className="form-textarea"
                      rows={3}
                      placeholder="Key discussion topics..."
                      value={form.description}
                      onChange={(e) => setForm({ ...form, description: e.target.value })}
                    />
                  </div>
                )}

                {mode === 'create' && form.platform === 'Google Meet' && (
                  <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={form.create_google_meet}
                      onChange={(e) => setForm({ ...form, create_google_meet: e.target.checked })}
                    />
                    Generate Google Meet link when Google Calendar is connected
                  </label>
                )}
              </>
            )}
          </div>

          <div className="modal-footer">
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? 'Saving...' : mode === 'reschedule' ? 'Confirm Reschedule' : 'Save Meeting'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
