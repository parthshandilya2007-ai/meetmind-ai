import { useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Bot,
  Calendar,
  CalendarCheck2,
  Clock,
  History,
  LayoutDashboard,
  Link2,
  LogOut,
  Mail,
  Menu,
  Plus,
  Settings,
  Sparkles,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const NAV_ITEMS = [
  { section: 'Workspace' },
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/chat', label: 'AI Chat Assistant', icon: Bot },
  { to: '/meetings', label: 'Upcoming Meetings', icon: CalendarCheck2 },
  { to: '/calendar', label: 'Calendar', icon: Calendar },
  { section: 'Automation' },
  { to: '/email-activity', label: 'Email Activity', icon: Mail },
  { to: '/connected-accounts', label: 'Connected Accounts', icon: Link2 },
  { to: '/settings', label: 'Automation Settings', icon: Settings },
  { to: '/history', label: 'Meeting History', icon: History },
];

const ROUTE_TITLES = {
  '/': 'Dashboard',
  '/chat': 'AI Chat Assistant',
  '/meetings': 'Upcoming Meetings',
  '/calendar': 'Calendar',
  '/email-activity': 'Email Activity',
  '/connected-accounts': 'Connected Accounts',
  '/settings': 'Automation Settings',
  '/history': 'Meeting History',
};

export function Layout({ children, onOpenNewMeeting }) {
  const { user, health, logout } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();
  const pageTitle = ROUTE_TITLES[location.pathname] || 'MeetMind AI';

  const initials = (user?.name || 'MM')
    .split(' ')
    .map((p) => p[0])
    .slice(0, 2)
    .join('')
    .toUpperCase();

  const dbConnected = Boolean(health?.services?.mongodb?.connected);
  const geminiConfigured = Boolean(health?.services?.gemini?.configured);
  const mode = user?.automation?.mode || 'approval';

  return (
    <div className="app-shell">
      <div
        className={`sidebar-overlay ${sidebarOpen ? 'open' : ''}`}
        onClick={() => setSidebarOpen(false)}
      />

      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="sidebar-brand">
          <div className="brand-mark">
            <Sparkles size={20} />
          </div>
          <div>
            <div className="brand-name">MeetMind AI</div>
            <div className="brand-sub">Smart Scheduler</div>
          </div>
          <button
            className="mobile-menu-btn"
            style={{ marginLeft: 'auto' }}
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X size={16} />
          </button>
        </div>

        <nav className="sidebar-nav">
          {NAV_ITEMS.map((item, idx) => {
            if (item.section) {
              return (
                <div key={idx} className="nav-section-label">
                  {item.section}
                </div>
              );
            }
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="user-chip">
            <div className="avatar">{initials}</div>
            <div className="user-chip-info">
              <div className="user-chip-name">{user?.name}</div>
              <div className="user-chip-email">{user?.email}</div>
            </div>
            <button
              className="btn btn-ghost btn-icon"
              onClick={logout}
              title="Sign out"
              aria-label="Sign out"
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="mobile-menu-btn"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={18} />
            </button>
            <div className="page-title-bar">{pageTitle}</div>
          </div>

          <div className="topbar-right">
            <div className="status-pill" title="MongoDB connection status">
              <span className={`status-dot ${dbConnected ? 'green' : 'red'}`} />
              <span>DB {dbConnected ? 'Connected' : 'Offline'}</span>
            </div>
            <div className="status-pill" title="Gemini AI configuration status">
              <span className={`status-dot ${geminiConfigured ? 'green' : 'amber'}`} />
              <span>Gemini {geminiConfigured ? 'Ready' : 'Key Needed'}</span>
            </div>
            <div className="status-pill" title="Configured timezone">
              <Clock size={13} color="#64748b" />
              <span>{user?.timezone || 'Asia/Kolkata'}</span>
            </div>
            <span className="badge badge-purple" style={{ padding: '5px 10px' }}>
              {mode} mode
            </span>
            <button className="btn btn-primary btn-sm" onClick={onOpenNewMeeting}>
              <Plus size={15} />
              New Meeting
            </button>
          </div>
        </header>

        <main className="page-content">{children}</main>
      </div>
    </div>
  );
}
