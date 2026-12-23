import { useState } from 'react';
import { Bot, Calendar, Mail, ShieldCheck, Sparkles } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export function AuthPage() {
  const { login, register, health } = useAuth();
  const { addToast } = useToast();
  const [tab, setTab] = useState('login');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [form, setForm] = useState({
    name: '',
    email: '',
    password: '',
    timezone: 'Asia/Kolkata',
  });

  const dbConnected = health?.services?.mongodb?.connected;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      if (tab === 'login') {
        await login(form.email, form.password);
        addToast('Welcome back to MeetMind AI!', 'success');
      } else {
        await register(form.name, form.email, form.password, form.timezone);
        addToast('Account created! Approval mode is enabled by default.', 'success');
      }
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-page">
      <section className="auth-hero">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <div
              style={{
                width: 42,
                height: 42,
                borderRadius: 12,
                background: 'rgba(255,255,255,0.18)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <Sparkles size={22} color="#fff" />
            </div>
            <span style={{ fontSize: 20, fontWeight: 700, letterSpacing: '-0.02em' }}>
              MeetMind AI
            </span>
          </div>

          <h1>Your Intelligent Automatic Meeting Scheduler</h1>
          <p>
            Automatically detect meeting requests across Gmail, extract structured details
            with Google Gemini AI, check availability, and schedule Google Calendar events
            with Meet links under your rules.
          </p>

          <div className="auth-features">
            <div className="auth-feature">
              <Mail size={20} style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                <div style={{ fontWeight: 600, fontSize: 14 }}>Real-time Gmail Monitoring</div>
                <div style={{ fontSize: 12.5, opacity: 0.8 }}>
                  Push notifications via Google Cloud Pub/Sub with duplicate protection.
                </div>
              </div>
            </div>
            <div className="auth-feature">
              <Bot size={20} style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                <div style={{ fontWeight: 600, fontSize: 14 }}>Structured Gemini Extraction</div>
                <div style={{ fontSize: 12.5, opacity: 0.8 }}>
                  Understands intent, times, and attendees without inventing missing details.
                </div>
              </div>
            </div>
            <div className="auth-feature">
              <Calendar size={20} style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                <div style={{ fontWeight: 600, fontSize: 14 }}>Calendar & Google Meet Sync</div>
                <div style={{ fontSize: 12.5, opacity: 0.8 }}>
                  Checks conflicts, suggests alternatives, and generates Meet links automatically.
                </div>
              </div>
            </div>
          </div>
        </div>

        <div style={{ fontSize: 12.5, opacity: 0.72, display: 'flex', alignItems: 'center', gap: 8 }}>
          <ShieldCheck size={16} />
          Encrypted OAuth tokens · Approval mode default · Asia/Kolkata timezone ready
        </div>
      </section>

      <section className="auth-form-side">
        <div className="auth-card">
          <div style={{ marginBottom: 22 }}>
            <h2 style={{ margin: 0, fontSize: 22, fontWeight: 700, letterSpacing: '-0.02em' }}>
              {tab === 'login' ? 'Sign in to MeetMind' : 'Create your account'}
            </h2>
            <p style={{ margin: '5px 0 0', fontSize: 13.5, color: '#64748b' }}>
              {tab === 'login'
                ? 'Manage your AI scheduling assistant and calendar.'
                : 'Start with Approval mode enabled safely by default.'}
            </p>
          </div>

          {health && !dbConnected && (
            <div className="banner banner-amber" style={{ fontSize: 12.5, marginBottom: 16 }}>
              <div>
                <strong>MongoDB not connected.</strong> Set a valid <code>MONGODB_URI</code> in{' '}
                <code>backend/.env</code> to enable account storage.
              </div>
            </div>
          )}

          <div className="auth-tabs">
            <button
              type="button"
              className={`auth-tab ${tab === 'login' ? 'active' : ''}`}
              onClick={() => {
                setTab('login');
                setError('');
              }}
            >
              Sign In
            </button>
            <button
              type="button"
              className={`auth-tab ${tab === 'register' ? 'active' : ''}`}
              onClick={() => {
                setTab('register');
                setError('');
              }}
            >
              Create Account
            </button>
          </div>

          {error && <div className="banner banner-red">{error}</div>}

          <form onSubmit={handleSubmit}>
            {tab === 'register' && (
              <div className="form-group">
                <label className="form-label">Full Name</label>
                <input
                  className="form-input"
                  required
                  placeholder="Parth Shandilya"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                />
              </div>
            )}

            <div className="form-group">
              <label className="form-label">Email Address</label>
              <input
                type="email"
                className="form-input"
                required
                placeholder="you@company.com"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
            </div>

            <div className="form-group">
              <label className="form-label">Password</label>
              <input
                type="password"
                className="form-input"
                required
                minLength={tab === 'register' ? 8 : 1}
                placeholder={tab === 'register' ? 'Minimum 8 characters' : 'Enter password'}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
              />
            </div>

            {tab === 'register' && (
              <div className="form-group">
                <label className="form-label">Timezone</label>
                <select
                  className="form-select"
                  value={form.timezone}
                  onChange={(e) => setForm({ ...form, timezone: e.target.value })}
                >
                  <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                  <option value="UTC">UTC</option>
                  <option value="America/New_York">America/New_York (EST/EDT)</option>
                  <option value="America/Los_Angeles">America/Los_Angeles (PST/PDT)</option>
                  <option value="Europe/London">Europe/London (GMT/BST)</option>
                  <option value="Asia/Singapore">Asia/Singapore (SGT)</option>
                </select>
              </div>
            )}

            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: '100%', padding: '11px 16px', marginTop: 4 }}
              disabled={submitting}
            >
              {submitting ? 'Please wait...' : tab === 'login' ? 'Sign In' : 'Create Account'}
            </button>
          </form>
        </div>
      </section>
    </div>
  );
}
