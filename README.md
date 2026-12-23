# MeetMind AI — Intelligent Automatic Meeting Scheduler

MeetMind AI is a full-stack AI-powered meeting assistant built with **React + Vite**, **FastAPI**, **MongoDB**, **Google Gemini AI (`google-genai`)**, **Gmail API**, **Google Calendar API**, **Google Meet generation**, and **Google Cloud Pub/Sub**.

## Project Structure

```text
meetmind-ai/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/          # config.py, security.py (JWT, scrypt, Fernet encryption)
│   │   ├── database/      # mongodb.py (PyMongo manager & indexes)
│   │   ├── schemas/       # user.py, meeting.py, integration.py
│   │   ├── services/      # gemini_service.py, gmail_service.py, calendar_service.py, scheduling_service.py
│   │   ├── agent/         # meeting_agent.py, tools.py
│   │   ├── routes/        # auth.py, meetings.py, gmail.py, calendar.py, webhooks.py
│   │   ├── workers/       # email_worker.py (Pub/Sub processing, watch renewal, backup sync)
│   │   └── utils/         # datetime_utils.py (Asia/Kolkata timezone helpers)
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/    # Layout, AuthPage, MeetingModal, StatusBadge
│   │   ├── context/       # AuthContext, ToastContext
│   │   ├── pages/         # All 8 dashboard pages
│   │   └── services/api.js
│   ├── package.json
│   └── vite.config.js
├── .gitignore
└── README.md
```

## Quick Start (Local Development)

### 1. Configure Backend Environment

```powershell
cd d:\Projects\meetmind-ai\backend
Copy-Item .env.example .env
```

Open `backend/.env` and configure:

- **Security keys** (required):
  ```powershell
  # Generate JWT_SECRET_KEY
  .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
  # Generate TOKEN_ENCRYPTION_KEY (Fernet)
  .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
- **MongoDB** (required for accounts, meetings, logs):
  - `MONGODB_URI` — MongoDB Atlas connection string (`mongodb+srv://...`) or local `mongodb://localhost:27017`
  - `MONGODB_DB_NAME` — defaults to `meetmind_ai`
- **Google Gemini AI** (required for structured extraction & AI chat):
  - `GEMINI_API_KEY` — from Google AI Studio
  - `GEMINI_MODEL` — defaults to `gemini-3.5-flash-lite`
- **Google OAuth 2.0** (required for Gmail & Google Calendar integrations):
  - `GOOGLE_CLIENT_ID`
  - `GOOGLE_CLIENT_SECRET`
  - `GOOGLE_REDIRECT_URI=http://localhost:8000/api/auth/google/callback`
  - In Google Cloud Console, enable **Gmail API** and **Google Calendar API**, and add the redirect URI above.
- **Google Cloud Pub/Sub** (required for push Gmail notifications):
  - `GOOGLE_CLOUD_PROJECT_ID`
  - `GMAIL_PUBSUB_TOPIC=projects/<PROJECT_ID>/topics/<TOPIC_NAME>`
  - `PUBSUB_VERIFICATION_TOKEN` — random secret token expected on `/api/webhooks/gmail/pubsub?token=<TOKEN>` (or header `X-MeetMind-Token`)

### 2. Run Backend

```powershell
cd d:\Projects\meetmind-ai\backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

- API Health: `http://localhost:8000/api/health`
- Interactive OpenAPI docs: `http://localhost:8000/docs`

### 3. Run Frontend

```powershell
cd d:\Projects\meetmind-ai\frontend
npm run dev
```

- App URL: `http://localhost:5173` (proxies `/api` to `http://localhost:8000`)

### 4. Run Backend Tests

```powershell
cd d:\Projects\meetmind-ai\backend
.\.venv\Scripts\pytest.exe -v
```

## Dashboard Pages

1. **Dashboard** — Today's meetings, upcoming count, pending approvals, conflicts, connected service health, and recent activity logs.
2. **AI Chat Assistant** — Natural-language scheduling, availability queries, rescheduling, cancellation, and structured Gemini JSON inspection.
3. **Upcoming Meetings** — Filterable list with approve/reject, clarify missing details, reschedule, edit, conflict resolution slots, Google Meet links, and cancel.
4. **Calendar** — Interactive monthly calendar with Google Calendar sync and click-to-add/edit events.
5. **Email Activity** — Processed Gmail log, manual backup sync, and Gemini Email Analyzer test form.
6. **Connected Accounts** — Google OAuth 2.0 connect/disconnect, Gmail Pub/Sub watch setup/refresh, and environment readiness status.
7. **Automation Settings** — Switch between **Approval** (default), **Automatic**, and **Hybrid** modes, timezone, working hours, buffer minutes, trusted domains, and safety guardrails.
8. **Meeting History** — Full meeting history table and automated action audit log.

## Security Highlights

- Passwords hashed with salted `scrypt` (stdlib `hashlib.scrypt` + constant-time `hmac.compare_digest`).
- JWT session auth with strict per-user isolation on every MongoDB query.
- Google OAuth tokens encrypted at rest using Fernet (`TOKEN_ENCRYPTION_KEY`).
- Signed short-lived OAuth `state` tokens to prevent CSRF during Google OAuth callbacks.
- Pub/Sub webhook protected via constant-time verification token check.
- AI output sanitized before execution: hallucinated email addresses, invalid dates/times, and missing required fields are caught and flagged for clarification.
- Approval mode is enabled by default for every new account.
