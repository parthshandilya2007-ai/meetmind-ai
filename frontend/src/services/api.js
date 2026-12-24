const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

const TOKEN_KEY = 'meetmind_access_token';

// Clear any legacy persistent token so sessions only live for the current tab.
localStorage.removeItem(TOKEN_KEY);

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  localStorage.removeItem(TOKEN_KEY);
  if (token) {
    sessionStorage.setItem(TOKEN_KEY, token);
  } else {
    sessionStorage.removeItem(TOKEN_KEY);
  }
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const contentType = res.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await res.json() : await res.text();

  if (!res.ok) {
    const detail =
      typeof data === 'object' && data !== null
        ? data.detail || data.message || JSON.stringify(data)
        : data;
    const err = new Error(detail || `Request failed (${res.status})`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export const api = {
  // Health
  health: () => request('/api/health'),

  // Auth & Profile
  register: (payload) => request('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  login: (payload) => request('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
  getMe: () => request('/api/auth/me'),
  updateMe: (payload) => request('/api/auth/me', { method: 'PATCH', body: JSON.stringify(payload) }),
  getGoogleOAuthUrl: () => request('/api/auth/google/url'),
  disconnectGoogle: () => request('/api/auth/google/disconnect', { method: 'POST' }),

  // Dashboard
  getDashboardSummary: () => request('/api/dashboard/summary'),

  // AI Agent
  chat: (message, conversation_history = []) =>
    request('/api/agent/chat', {
      method: 'POST',
      body: JSON.stringify({ message, conversation_history }),
    }),
  extractMeeting: (payload) =>
    request('/api/agent/extract', { method: 'POST', body: JSON.stringify(payload) }),

  // Meetings
  listMeetings: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v);
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/meetings${suffix}`);
  },
  createMeeting: (payload) =>
    request('/api/meetings', { method: 'POST', body: JSON.stringify(payload) }),
  updateMeeting: (id, payload) =>
    request(`/api/meetings/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  approveMeeting: (id) => request(`/api/meetings/${id}/approve`, { method: 'POST' }),
  rejectMeeting: (id) => request(`/api/meetings/${id}/reject`, { method: 'POST' }),
  clarifyMeeting: (id, payload) =>
    request(`/api/meetings/${id}/clarify`, { method: 'POST', body: JSON.stringify(payload) }),
  rescheduleMeeting: (id, payload) =>
    request(`/api/meetings/${id}/reschedule`, { method: 'POST', body: JSON.stringify(payload) }),
  cancelMeeting: (id, reason = 'Cancelled by user') =>
    request(`/api/meetings/${id}/cancel?reason=${encodeURIComponent(reason)}`, { method: 'POST' }),
  deleteMeeting: (id) => request(`/api/meetings/${id}`, { method: 'DELETE' }),

  // Logs
  getLogs: (limit = 100) => request(`/api/logs?limit=${limit}`),

  // Gmail
  getGmailStatus: () => request('/api/gmail/status'),
  getEmailActivity: (limit = 50) => request(`/api/gmail/activity?limit=${limit}`),
  setupGmailWatch: () => request('/api/gmail/watch', { method: 'POST' }),
  syncGmail: (maxResults = 15) => request(`/api/gmail/sync?max_results=${maxResults}`, { method: 'POST' }),
  analyzeEmail: (payload) =>
    request('/api/gmail/analyze', { method: 'POST', body: JSON.stringify(payload) }),

  // Calendar
  getCalendarStatus: () => request('/api/calendar/status'),
  getCalendarEvents: (daysAhead = 30) => request(`/api/calendar/events?days_ahead=${daysAhead}`),
  checkAvailability: (date, startTime, duration = 30) => {
    const qs = new URLSearchParams({ date, duration_minutes: String(duration) });
    if (startTime) qs.set('start_time', startTime);
    return request(`/api/calendar/availability?${qs.toString()}`);
  },
  syncCalendar: () => request('/api/calendar/sync', { method: 'POST' }),
};
