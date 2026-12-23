import { useEffect, useState } from 'react';
import { CheckCircle2, Save, Shield } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

const MODES = [
  {
    id: 'approval',
    title: 'Approval Mode',
    badge: 'Default',
    desc: 'AI extracts and prepares meetings, checks conflicts, and always waits for your approval before scheduling.',
  },
  {
    id: 'automatic',
    title: 'Automatic Mode',
    badge: 'Hands-free',
    desc: 'Clear, conflict-free meeting requests are automatically scheduled and synced according to your rules.',
  },
  {
    id: 'hybrid',
    title: 'Hybrid Mode',
    badge: 'Flexible',
    desc: 'Auto-schedule internal/trusted requests while holding external or ambiguous requests for approval.',
  },
];

const TIMEZONES = [
  'Asia/Kolkata',
  'UTC',
  'America/New_York',
  'America/Chicago',
  'America/Los_Angeles',
  'Europe/London',
  'Europe/Berlin',
  'Asia/Singapore',
  'Asia/Tokyo',
  'Australia/Sydney',
];

export function AutomationSettings() {
  const { user, setUser } = useAuth();
  const { addToast } = useToast();
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState('');
  const [timezone, setTimezone] = useState('Asia/Kolkata');
  const [trustedText, setTrustedText] = useState('');
  const [prefs, setPrefs] = useState({
    mode: 'approval',
    auto_schedule_known_contacts: false,
    auto_schedule_internal_only: true,
    require_approval_for_external_invites: true,
    require_approval_for_cancellations: true,
    require_approval_for_reschedules: true,
    default_duration_minutes: 30,
    default_platform: 'Google Meet',
    working_hours_start: 9,
    working_hours_end: 19,
    buffer_minutes: 0,
    notify_on_conflict: true,
    notify_on_detection: true,
  });

  useEffect(() => {
    if (!user) return;
    setName(user.name || '');
    setTimezone(user.timezone || 'Asia/Kolkata');
    const a = user.automation || {};
    setPrefs((prev) => ({ ...prev, ...a }));
    setTrustedText((a.trusted_domains || []).join(', '));
  }, [user]);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const trusted_domains = trustedText
        .split(',')
        .map((d) => d.trim().toLowerCase())
        .filter(Boolean);
      const updated = await api.updateMe({
        name,
        timezone,
        automation: {
          ...prefs,
          default_duration_minutes: Number(prefs.default_duration_minutes),
          working_hours_start: Number(prefs.working_hours_start),
          working_hours_end: Number(prefs.working_hours_end),
          buffer_minutes: Number(prefs.buffer_minutes),
          trusted_domains,
        },
      });
      setUser(updated);
      addToast('Automation settings saved!', 'success');
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSave}>
      <div className="page-header">
        <div>
          <h1>Automation Settings</h1>
          <p>Control how MeetMind AI handles detected meeting requests, conflicts, and external invitations.</p>
        </div>
        <button type="submit" className="btn btn-primary" disabled={saving}>
          <Save size={15} />
          {saving ? 'Saving...' : 'Save Preferences'}
        </button>
      </div>

      {/* Mode Selection */}
      <div className="card" style={{ marginBottom: 18 }}>
        <div className="card-header">
          <h2 className="card-title">
            <Shield size={17} color="#7c3aed" />
            Scheduling Authorization Mode
          </h2>
        </div>
        <div className="card-body">
          <div className="mode-cards">
            {MODES.map((m) => (
              <button
                type="button"
                key={m.id}
                className={`mode-card ${prefs.mode === m.id ? 'selected' : ''}`}
                onClick={() => setPrefs({ ...prefs, mode: m.id })}
              >
                <div className="mode-card-title">
                  <span>{m.title}</span>
                  {prefs.mode === m.id ? (
                    <CheckCircle2 size={17} color="#7c3aed" />
                  ) : (
                    <span className="badge badge-gray">{m.badge}</span>
                  )}
                </div>
                <div className="mode-card-desc">{m.desc}</div>
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="grid-2">
        {/* Profile & Working Hours */}
        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Profile & Scheduling Defaults</h2>
          </div>
          <div className="card-body">
            <div className="form-group">
              <label className="form-label">Display Name</label>
              <input className="form-input" value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
            <div className="form-row">
              <div className="form-group">
                <label className="form-label">Timezone</label>
                <select className="form-select" value={timezone} onChange={(e) => setTimezone(e.target.value)}>
                  {TIMEZONES.map((tz) => (
                    <option key={tz} value={tz}>
                      {tz}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Default Platform</label>
                <select
                  className="form-select"
                  value={prefs.default_platform}
                  onChange={(e) => setPrefs({ ...prefs, default_platform: e.target.value })}
                >
                  <option>Google Meet</option>
                  <option>Zoom</option>
                  <option>Microsoft Teams</option>
                  <option>Phone</option>
                  <option>In-person</option>
                </select>
              </div>
            </div>

            <div className="form-row-3">
              <div className="form-group">
                <label className="form-label">Default Duration (m)</label>
                <input
                  type="number"
                  min={10}
                  max={480}
                  className="form-input"
                  value={prefs.default_duration_minutes}
                  onChange={(e) => setPrefs({ ...prefs, default_duration_minutes: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Work Start Hour</label>
                <input
                  type="number"
                  min={0}
                  max={23}
                  className="form-input"
                  value={prefs.working_hours_start}
                  onChange={(e) => setPrefs({ ...prefs, working_hours_start: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Work End Hour</label>
                <input
                  type="number"
                  min={1}
                  max={24}
                  className="form-input"
                  value={prefs.working_hours_end}
                  onChange={(e) => setPrefs({ ...prefs, working_hours_end: e.target.value })}
                />
              </div>
            </div>

            <div className="form-row">
              <div className="form-group">
                <label className="form-label">Buffer Between Meetings (min)</label>
                <input
                  type="number"
                  min={0}
                  max={60}
                  className="form-input"
                  value={prefs.buffer_minutes}
                  onChange={(e) => setPrefs({ ...prefs, buffer_minutes: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Trusted Domains (Hybrid)</label>
                <input
                  className="form-input"
                  placeholder="company.com, partner.org"
                  value={trustedText}
                  onChange={(e) => setTrustedText(e.target.value)}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Safety Rules */}
        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Authorization Guardrails</h2>
          </div>
          <div className="card-body">
            {[
              {
                key: 'require_approval_for_external_invites',
                title: 'Require approval for external invites',
                desc: 'Hold requests involving external email senders for review before scheduling.',
              },
              {
                key: 'require_approval_for_cancellations',
                title: 'Require approval for cancellations',
                desc: 'Never cancel an existing meeting automatically without confirmation.',
              },
              {
                key: 'require_approval_for_reschedules',
                title: 'Require approval for reschedules',
                desc: 'Queue AI-detected reschedule requests for approval in Approval mode.',
              },
              {
                key: 'auto_schedule_internal_only',
                title: 'Auto-schedule trusted/internal only',
                desc: 'Applies in Hybrid mode when evaluating attendee domains.',
              },
              {
                key: 'notify_on_conflict',
                title: 'Flag overlapping conflicts',
                desc: 'Automatically detect overlaps and suggest alternative open slots.',
              },
            ].map((item) => (
              <div className="toggle-row" key={item.key}>
                <div>
                  <div className="toggle-title">{item.title}</div>
                  <div className="toggle-desc">{item.desc}</div>
                </div>
                <label className="switch">
                  <input
                    type="checkbox"
                    checked={Boolean(prefs[item.key])}
                    onChange={(e) => setPrefs({ ...prefs, [item.key]: e.target.checked })}
                  />
                  <span className="switch-slider" />
                </label>
              </div>
            ))}
          </div>
        </div>
      </div>
    </form>
  );
}
