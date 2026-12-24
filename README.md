# 🧠 MeetMind AI

### AI-powered meeting scheduler with Google Calendar integration

![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python-009688?logo=fastapi&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-Atlas-47A248?logo=mongodb&logoColor=white)
![Gemini](https://img.shields.io/badge/Google-Gemini-8E75B2?logo=googlegemini&logoColor=white)

**[🌐 Live App](https://meetmind-ai-zeta.vercel.app)** · **[⚙️ API Docs](https://meetmind-ai-backend-5wiu.onrender.com/docs)**

> Google account connection is currently limited to approved test users. The first request may be slow while the server wakes up.

---

## 📌 Overview

MeetMind AI turns a plain-English request into a calendar event. Describe the meeting, review it, approve it, and it is saved in the app and added to Google Calendar.

## ✨ Features

| Area | Capabilities |
|---|---|
| 🤖 AI assistant | Natural language chat and meeting detail extraction with Gemini |
| 📅 Scheduling | Availability lookup, approve, reject, clarify, reschedule, cancel |
| 🔄 Google Calendar | Event creation, sync and Google Meet links |
| 📧 Gmail | Inbox sync and email analysis for meeting requests |
| 📊 Workspace | Dashboard, upcoming meetings, history, email activity, automation settings |
| 🔐 Security | JWT sessions, scrypt password hashing, encrypted Google tokens |

## 🏗️ Architecture

```mermaid
flowchart LR
    U([User]) --> F["React + Vite<br/>Vercel"]
    F -->|REST + JWT| B["FastAPI<br/>Render"]
    B --> DB[("MongoDB Atlas")]
    B --> AI["Google Gemini"]
    B --> CAL["Calendar API"]
    B --> GM["Gmail API"]
    PS["Pub/Sub (optional)"] -.->|push notifications| B
```

## 🔁 Scheduling Workflow

```mermaid
sequenceDiagram
    actor U as User
    participant F as Frontend
    participant B as Backend
    participant G as Gemini
    participant C as Google Calendar
    participant D as MongoDB
    U->>F: Describe a meeting
    F->>B: Send chat message
    B->>G: Extract details
    G-->>B: Title, time, attendees
    B->>D: Save pending meeting
    B-->>F: Ask for approval
    U->>F: Approve
    F->>B: Approve meeting
    B->>C: Create event and Meet link
    B->>D: Update meeting status
    B-->>F: Confirmation
```

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 6, React Router, Lucide icons |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Database | MongoDB Atlas (PyMongo) |
| AI | Google Gemini (`google-genai`) |
| Auth | JWT, Google OAuth 2.0 |
| Integrations | Google Calendar, Gmail, Cloud Pub/Sub |
| Hosting | Vercel (frontend), Render (backend) |

## 📂 Project Structure

```text
meetmind-ai/
├── backend/
│   ├── app/
│   │   ├── agent/      # AI meeting agent and tools
│   │   ├── core/       # Configuration and security
│   │   ├── database/   # MongoDB connection
│   │   ├── routes/     # API endpoints
│   │   ├── schemas/    # Data models
│   │   ├── services/   # Gemini, Gmail, Calendar, scheduling
│   │   ├── workers/    # Background tasks
│   │   └── main.py
│   └── tests/
└── frontend/
    └── src/            # components, context, pages, services
```

## 🚀 Getting Started

**You need:** Python, Node.js, a MongoDB database, a Gemini API key and a Google Cloud OAuth client with the Gmail and Calendar APIs enabled.

```bash
git clone https://github.com/parthshandilya2007-ai/meetmind-ai.git
cd meetmind-ai
```

**Backend** (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # then fill in your values
uvicorn app.main:app --reload --port 8000
```

**Frontend** (second terminal)

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

## 🔑 Environment Variables

| Variable | Purpose |
|---|---|
| `MONGODB_URI`, `MONGODB_DB_NAME` | Database |
| `JWT_SECRET_KEY` | Signs login tokens |
| `TOKEN_ENCRYPTION_KEY` | Encrypts Google tokens. Keep it stable |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | AI model |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Google OAuth |
| `FRONTEND_URL` | Allowed frontend address |
| `VITE_API_BASE_URL` | Backend address (frontend) |

See the `.env.example` files for the full list. Never commit `.env`.

## 📡 Main API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login` | Accounts |
| GET | `/api/auth/google/url` | Start Google connection |
| POST | `/api/agent/chat` | Talk to the assistant |
| GET | `/api/meetings` | List meetings |
| POST | `/api/meetings/{id}/approve` | Approve a meeting |
| POST | `/api/meetings/{id}/reschedule` | Reschedule |
| POST | `/api/meetings/{id}/cancel` | Cancel |
| GET | `/api/calendar/availability` | Check availability |
| POST | `/api/calendar/sync` | Sync with Google Calendar |
| GET | `/api/health` | Service status |

## 🧪 Tests

```bash
cd backend
pytest
```

## 🔭 Roadmap

- [ ] Real-time Gmail notifications in production with Pub/Sub
- [ ] Google OAuth app verification for public access
- [ ] Screenshots and demo video

## 👤 Author

**Parth Shandilya** · [GitHub](https://github.com/parthshandilya2007-ai)
