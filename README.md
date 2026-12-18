# MentorConnect

**SE-SEP2026-Team-082**

MentorConnect is a web app for mentoring. Students find a mentor for their career goal and send a request. Mentors accept or decline requests, chat with their mentees, run meetings and record session notes. A programme admin approves mentors and follows participation.

| Part | Stack | Folder | Detailed guide |
|------|-------|--------|----------------|
| Backend (REST API) | Python 3.12, Flask 3, Flask-SQLAlchemy, SQLite, JWT | [`backend/`](backend/) | [backend/README.md](backend/README.md) |
| Frontend (single-page app) | Vue 3, Vite, Vue Router, Pinia | [`frontend/`](frontend/) | [frontend/README.md](frontend/README.md) |

The frontend gets all of its data from the backend; it has no dummy data. **Start the backend first.**

---

## Contents

1. [Features](#features)
2. [Prerequisites](#prerequisites)
3. [Quick start](#quick-start)
4. [First run: try the whole flow](#first-run-try-the-whole-flow)
5. [Email reminders (optional)](#email-reminders-optional)
6. [Running the tests](#running-the-tests)
7. [Project structure](#project-structure)
8. [Troubleshooting](#troubleshooting)
9. [Further documentation](#further-documentation)

---

## Features

**Students**
- Build a profile (programme, academic level, skills, career goal, LinkedIn, photo).
- Find mentors by goal and skills, open a mentor's profile and send a mentorship request with a preferred slot.
- Chat with their mentor in real time, with ✓ sent, ✓✓ delivered and blue ✓✓ read ticks.
- Request extra meetings in the mentor's open slots and join with the Google Meet link.
- Tick off action items, mark sessions complete, and end a mentorship. Ended chats stay readable.

**Mentors**
- Build a profile (role, company, career path, skills, mentoring area). It is reviewed by the admin before students can see it.
- Set weekly availability in 30-minute slots and the maximum number of active mentees.
- Accept or decline requests, chat with mentees, accept meeting requests and add meeting links.
- Record session notes and action items, and end a mentorship.

**Admin**
- Approve or reject mentor applications.
- View all mentors and mentees, and suspend or reactivate accounts.
- Overview and participation dashboards, and reports (concerns).

**For everyone**
- **AI guide:** a chat assistant on every dashboard page explains how to do things, step by step, for your role ("How do I find a mentor?", "How do I update my availability?"). It runs locally with Qwen3 4B (Ollama) and answers from MentorConnect's own guides; it only explains and never changes anything. Optional. See [backend/README.md](backend/README.md#ai-guidance-assistant).
- Email reminders **a day before** and **an hour before** every booked meeting. Each user can turn these off in Settings.
- Unread-message badge. New messages appear without reloading the page.

---

## Prerequisites

| Tool | Version | Check with |
|------|---------|-----------|
| [Python](https://www.python.org/downloads/) | 3.12 (3.10 or newer should work) | `python --version` |
| [Node.js](https://nodejs.org/) | 20.19+ or 22.12+ (needed by Vite 8). npm comes with Node. | `node --version` |
| [Git](https://git-scm.com/) | any recent version | `git --version` |

On Windows, tick **"Add python.exe to PATH"** in the Python installer. After installing Node.js, open a **new** terminal so that `node` and `npm` are on the PATH.

---

## Quick start

You need **two terminals**: one for the backend and one for the frontend.

### 1. Clone the repository

```bash
git clone https://github.com/CoderMaeraj/frontend_backend.git
cd frontend_backend
```

### 2. Backend: terminal 1

```bash
cd backend

# create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):   .venv\Scripts\Activate.ps1
# Windows (cmd):          .venv\Scripts\activate.bat
# macOS / Linux:          source .venv/bin/activate

pip install -r requirements.txt

# settings: copy the example file (the defaults work for local development)
cp .env.example .env              # Windows cmd: copy .env.example .env

flask --app app seed              # tables + career goals, skills and the admin account
flask --app app run --debug       # API on http://localhost:5000
```

Check that it is running by opening <http://localhost:5000/api/health>. It should show `{"status": "ok"}`.

### 3. Frontend: terminal 2

```bash
cd frontend
npm install
npm run dev                       # opens http://localhost:5173
```

### Optional: the AI guide

The app works without it. To turn on the chat assistant (in the backend terminal, with the virtual environment active):

```bash
pip install -r requirements-ai.txt     # ChromaDB + Sentence Transformers (pulls in PyTorch)
ollama pull qwen3:4b                    # install Ollama first: https://ollama.com/download
flask --app app ai-index                # builds the knowledge index (downloads the 130 MB embedding model once)
```

Restart the backend, then click the question-mark button in the bottom-right corner of any dashboard page. Details: [backend/README.md](backend/README.md#ai-guidance-assistant).

### 4. Sign in

| Role | How to get an account |
|------|-----------------------|
| Admin | `admin@mentorconnect.local` / `Admin@123`. Change these with `ADMIN_EMAIL` / `ADMIN_PASSWORD` in `backend/.env` before seeding. |
| Student / Mentor | **Sign up** on the website and choose the role. |

> The repository includes a development database (`backend/instance/mentorconnect.db`) with some sample data.
> To start from an empty database, run `flask --app app reset-db`. This deletes everything and seeds again.

---

## First run: try the whole flow

1. **Sign up as a mentor.** Complete the profile: it must reach **80%** before the other pages open. Then set your weekly **Availability** (30-minute slots).
2. **Sign in as the admin** and approve the mentor under **Mentor Approvals**.
3. **Sign up as a student** in another browser or a private window. Complete the profile, open **Find Mentors** and send a request with a slot.
4. **As the mentor**, refresh the page once, because pending mentors only see a reduced menu. Then accept the request under **Mentee Requests**. This books the first meeting.
5. **Chat** from **Messages** on both sides. Messages appear within about 3 seconds and the ticks turn blue once the other person reads them.
6. The student can **request more meetings** from the chat. The mentor accepts them and adds a Google Meet link. The **Join** button opens 10 minutes before the start.
7. After a meeting, the mentor adds **session notes and action items** under **Sessions**. The student ticks the action items off.

---

## Email reminders (optional)

Without mail settings, the reminder emails are only written to the backend's log, which is fine for development. To send real emails, add your SMTP details to `backend/.env`. With Gmail, create an **App Password** first (Google Account → Security → 2-Step Verification → App passwords):

```ini
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USERNAME=you@gmail.com
MAIL_PASSWORD=your-16-character-app-password
MAIL_FROM=MentorConnect <you@gmail.com>
FRONTEND_URL=http://localhost:5173
```

**Restart the backend** after changing `.env`. The running backend checks for due reminders every minute. See [backend/README.md](backend/README.md#email-reminders) for how this works and the cron alternative.

---

## Running the tests

```bash
cd backend
# with the virtual environment active
pytest tests/test_student_mentor_api.py tests/test_admin_api.py -v
pytest tests/test_ai_assistant.py -v     # AI guide; needs no Ollama (a fake model stands in)
```

These tests create a temporary database for each test, so no running server is needed. `tests/test_auth.py` sends real HTTP requests, so start the backend on port 5000 first. See [backend/README.md](backend/README.md#tests).

---

## Project structure

```
frontend_backend/
├── README.md                ← you are here
├── backend/                 Flask REST API   → backend/README.md
│   ├── app.py               app factory, CLI commands, starts the reminder checker
│   ├── config.py            settings (read from .env)
│   ├── models.py            database tables (SQLAlchemy)
│   ├── migrations.py        adds new columns to an existing database
│   ├── notifications.py     reminder emails (SMTP) and the background checker
│   ├── seed.py              career goals, skills, admin account
│   ├── routes/              API endpoints: auth, account, student, mentor, admin, public
│   ├── ai_assistant/        AI guide: RAG over knowledge/ (its guides), Ollama client, /api/ai/*
│   ├── tests/               pytest suites
│   ├── instance/            SQLite database and uploaded photos (created automatically)
│   ├── API.md, swagger.yaml API documentation
│   └── requirements.txt, requirements-ai.txt (optional AI guide)
└── frontend/                Vue 3 single-page app → frontend/README.md
    ├── src/
    │   ├── api/             every backend call (client.js, index.js)
    │   ├── views/           pages: public/, student/, mentor/, admin/, shared/
    │   ├── components/      layout and UI components
    │   ├── composables/     live chat (Socket.IO), meeting join times, toasts, options
    │   ├── router/          routes and role guards
    │   └── stores/          signed-in user (Pinia)
    ├── package.json
    └── vite.config.js
```

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| The page says **"Cannot reach the server"** | The backend is not running, or not on `http://localhost:5000`. Start it, or point the frontend at it with `VITE_API_BASE_URL` (see [frontend/README.md](frontend/README.md#configuration)). |
| **CORS error** in the browser console | Open the frontend on a URL listed in `CORS_ORIGINS` in `backend/.env`. The default is `http://localhost:5173` and `http://127.0.0.1:5173`. |
| `flask: command not found` | Activate the virtual environment first, or run `python -m flask --app app run --debug`. |
| PowerShell refuses to run `Activate.ps1` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use `.venv\Scripts\activate.bat` from cmd. |
| `.venv` exists but activation fails | It was created on another operating system (for example WSL or Linux). Delete the `backend/.venv` folder and create it again. |
| `npm` / `node` not recognised | Install Node.js 20.19+ and open a new terminal. |
| A page only shows **My Profile** | The profile is below 80% complete. Fill in the missing fields. Pending mentors also see only Profile, Availability and Settings until the admin approves them; refresh after approval. |
| Reminder emails are not arriving | Restart the backend after editing `.env`. Check the backend log for `Email not sent` or `Could not send email` lines, and check the recipients' spam folder. Each reminder is sent only once, at its time. |
| Port 5000 or 5173 already in use | Backend: `flask --app app run --port 5001`, then set `VITE_API_BASE_URL=http://localhost:5001/api`. Frontend: Vite picks the next free port. Add that URL to `CORS_ORIGINS`. |
| You want a clean database | `flask --app app reset-db` (this deletes all data). |
| The AI guide says **"offline right now"** | Ollama is not running or the model is missing. Start Ollama, and run `ollama list` to check that `qwen3:4b` is listed (else `ollama pull qwen3:4b`). |
| The AI guide says **"not available right now"** | The AI packages are not installed: `pip install -r requirements-ai.txt` in the backend environment, then restart the backend. |
| The AI guide's first answer is very slow | The first question loads the model and may build the knowledge index. Run `flask --app app ai-index` beforehand. Later answers are faster. |

---

## Further documentation

- [backend/README.md](backend/README.md): backend setup, configuration reference, CLI commands, database, reminders, tests.
- [frontend/README.md](frontend/README.md): frontend setup, configuration, scripts, structure, how live chat works.
- [backend/API.md](backend/API.md): every student, mentor, admin and public endpoint.
- [backend/swagger.yaml](backend/swagger.yaml): OpenAPI 3 spec. Paste it into <https://editor.swagger.io> to try the API.
