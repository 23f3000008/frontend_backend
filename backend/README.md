# MentorConnect: Backend

This is the REST API behind MentorConnect, built with **Flask 3**, **Flask-SQLAlchemy** and **SQLite**. Requests are authenticated with **JWT** bearer tokens. Every endpoint lives under `/api`.

← Back to the [project README](../README.md)

---

## Contents

1. [Requirements](#requirements)
2. [Setup](#setup)
3. [Running the server](#running-the-server)
4. [Configuration (`.env`)](#configuration-env)
5. [CLI commands](#cli-commands)
6. [Database](#database)
7. [Authentication and roles](#authentication-and-roles)
8. [Email reminders](#email-reminders)
9. [Live chat and read receipts](#live-chat-and-read-receipts)
10. [AI guidance assistant](#ai-guidance-assistant)
11. [API overview](#api-overview)
12. [Tests](#tests)
13. [Code layout](#code-layout)

---

## Requirements

- **Python 3.12.** 3.10 or newer should work.
- pip. The Python packages are pinned in [`requirements.txt`](requirements.txt): Flask, Flask-SQLAlchemy, Flask-Cors, PyJWT, python-dotenv, requests and pytest.
- Optional, for the [AI guidance assistant](#ai-guidance-assistant): [`requirements-ai.txt`](requirements-ai.txt) (ChromaDB, Sentence Transformers) and [Ollama](https://ollama.com) with `qwen3:4b`.
- No database server is needed. SQLite is built into Python.

---

## Setup

Run everything from this `backend/` folder.

```bash
# 1. Virtual environment
python -m venv .venv

# 2. Activate it
#    Windows PowerShell:  .venv\Scripts\Activate.ps1
#    Windows cmd:         .venv\Scripts\activate.bat
#    macOS / Linux:       source .venv/bin/activate

# 3. Dependencies
pip install -r requirements.txt

# 4. Settings
cp .env.example .env          # Windows cmd: copy .env.example .env

# 5. Tables, career goals, skills and the admin account
flask --app app seed
```

> If activation fails because `.venv` already exists, it was probably made on another operating system (for example WSL). Delete the folder and run step 1 again.
> PowerShell may block `Activate.ps1`. Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

---

## Running the server

```bash
flask --app app run --debug        # http://localhost:5000  (auto-reloads on code changes)
# or
python app.py                      # same, port 5000
```

Both serve the REST API and the live chat (Socket.IO at `/socket.io`) on the same port. In the log, a line like `code 400, message Bad request syntax` when a browser tab closes its chat connection is normal noise from the development server.

Health check: `GET http://localhost:5000/api/health` returns `{"status": "ok"}`.

On every start the app:
1. creates any missing tables (`db.create_all()`),
2. adds any columns that are new since the database was created (`migrations.py`; your data is kept),
3. starts the **meeting reminder checker** when the first request comes in (see [Email reminders](#email-reminders)).

The frontend expects the API at `http://localhost:5000/api`. If you use another host or port, set `VITE_API_BASE_URL` in the frontend and add the frontend's URL to `CORS_ORIGINS`.

---

## Configuration (`.env`)

Settings are read from `backend/.env` by [`config.py`](config.py). Every setting has a default, so `.env` is optional for local development. **Restart the server after changing it.**

| Variable | Default | Purpose |
|----------|---------|---------|
| `SECRET_KEY` | `dev-secret-change-me` | Signs the JWT tokens. **Use a long random string outside local development.** |
| `DATABASE_URL` | `sqlite:///<backend>/instance/mentorconnect.db` | SQLAlchemy database URL. For SQLite, use an absolute path. |
| `JWT_EXPIRES_HOURS` | `24` | How long a sign-in lasts. |
| `JWT_REMEMBER_EXPIRES_HOURS` | `168` | How long a sign-in lasts with "Remember me" (7 days). |
| `PROFILE_COMPLETION_THRESHOLD` | `80` | Profile % needed before students or mentors can use pages other than their profile. |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173,https://editor.swagger.io` | Comma-separated frontend URLs allowed to call the API. |
| `UPLOAD_FOLDER` | `instance/uploads` | Where profile photos are stored. |
| `MAX_PHOTO_BYTES` | `2097152` | Largest profile photo allowed (2 MB). |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | `admin@mentorconnect.local` / `Admin@123` | Admin account created by `seed`. It is only created if it does not exist yet, so changing these later does not change an existing admin. |
| `MAIL_SERVER` | *(empty)* | SMTP host. **Empty = reminder emails are only written to the log.** |
| `MAIL_PORT` | `587` | SMTP port: 587 with STARTTLS, or 465 with SSL. |
| `MAIL_USE_TLS` / `MAIL_USE_SSL` | `true` / `false` | STARTTLS (port 587) or implicit TLS (port 465). |
| `MAIL_USERNAME` / `MAIL_PASSWORD` | *(empty)* | SMTP login. For Gmail, use an App Password. |
| `MAIL_FROM` | `MentorConnect <no-reply@mentorconnect.local>` | Sender shown in the emails. For Gmail, use your own address. |
| `MAIL_TIMEOUT` | `15` | SMTP timeout in seconds. |
| `REMINDERS_ENABLED` | `true` | Run the reminder checker inside the server. Set `false` if you use cron instead. |
| `REMINDER_CHECK_SECONDS` | `60` | How often the server checks for due reminders. The minimum is 15. |
| `FRONTEND_URL` | `http://localhost:5173` | Base URL for the "Open conversation" links in emails. |

`.env` is git-ignored. Never commit real passwords; share [`.env.example`](.env.example) instead.

---

## CLI commands

Run these with the virtual environment active, from `backend/`.

| Command | What it does |
|---------|--------------|
| `flask --app app seed` | Creates the tables and adds career goals, skills and the admin account. Safe to run again. |
| `flask --app app run --debug` | Starts the development server on port 5000. |
| `flask --app app migrate` | Adds missing columns to an existing database. This also happens automatically on start-up. |
| `flask --app app reset-db` | **Deletes all data**, recreates the tables and seeds again. |
| `flask --app app ai-index [--force]` | Builds or refreshes the AI assistant's knowledge index from `ai_assistant/knowledge/`. |
| `flask --app app send-reminders` | Sends the meeting reminder emails that are due right now. Use it from cron or Task Scheduler. |

---

## Database

- SQLite file: `instance/mentorconnect.db`, created on first start. Uploaded photos go to `instance/uploads/`, which is git-ignored.
- The tables are defined in [`models.py`](models.py):
  - users, student, mentor
  - skills, career goals and their links
  - mentor availability
  - mentoring requests, mentorships, meetings (`mentorship_session_history`)
  - messages, session summaries, action items
  - mentor career path, concern reports
- **Schema changes.** `db.create_all()` only creates *new tables*. When you add a column to an existing model, add a line to `MIGRATIONS` in [`migrations.py`](migrations.py) so existing databases get it on the next start.
- The repository includes a development database with sample data. Use `flask --app app reset-db` to start empty.
- To inspect the data, use any SQLite viewer, such as *DB Browser for SQLite* or the VS Code "SQLite Viewer" extension.

---

## Authentication and roles

- `POST /api/auth/register` (`role`: `student` or `mentor`) and `POST /api/auth/login` return `{ token, user }`.
- Send the token on every other call: `Authorization: Bearer <token>`.
- Roles:
  - **student**
  - **mentor**: needs **admin approval** before students can see them or before they can use mentee features
  - **admin**: one account, created by `seed`
- Until a student's or mentor's profile reaches `PROFILE_COMPLETION_THRESHOLD`, the protected routes return **403**. The frontend then only opens the profile page.
- Suspended accounts are rejected on every call.

---

## Email reminders

[`notifications.py`](notifications.py) emails the **student and the mentor** of every booked meeting:

| Reminder | Sent when | Subject |
|----------|-----------|---------|
| Day before | the meeting is 24 hours or less away | "Reminder: your mentoring session with … is tomorrow / today" |
| Hour before | the meeting is 1 hour or less away (and has not started) | "Starting soon: your mentoring session with … at …" |

Rules:
- A meeting booked less than an hour ahead only gets the hour reminder.
- Cancelled meetings, ended mentorships and suspended accounts get no reminders.
- Users who turned **Meeting reminders** off in Settings get none. This is stored in `users.email_reminders`.
- Each reminder is sent **once**. The `reminder_day_sent_at` and `reminder_hour_sent_at` columns are claimed atomically, so two processes never send the same reminder twice. If the mail server rejects every email for a reminder, it is retried on the next check.
- Each email shows the date, the time in IST, the Meet link (or "not shared yet") and a link to the conversation.

**How the checks run**
- **Inside the server (default).** A background thread checks every `REMINDER_CHECK_SECONDS` once the server has received its first request. It is not started by CLI commands, by tests, or by the debug reloader's watcher process. The server must be running when a reminder becomes due.
- **Or with cron or Task Scheduler.** Run `flask --app app send-reminders` every minute or few minutes, and set `REMINDERS_ENABLED=false` if the server should not check as well.

**Gmail setup:** turn on 2-Step Verification, create an App Password, then set the following in `.env` and restart:

```ini
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USERNAME=you@gmail.com
MAIL_PASSWORD=your-app-password
MAIL_FROM=MentorConnect <you@gmail.com>
```

Without `MAIL_SERVER`, every email is written to the server log as `Email not sent (MAIL_SERVER is not set) …`, which is useful for checking the content during development.

---

## Live chat and read receipts

The chat is **pushed** over Socket.IO ([Flask-SocketIO](https://flask-socketio.readthedocs.io/)), so the frontend never polls. The code is in [`realtime.py`](realtime.py).

- **Connection:** every signed-in student or mentor opens one connection to the backend's origin (`http://localhost:5000`, path `/socket.io`), WebSocket only, with `auth: { token: <JWT> }`. Bad tokens, suspended accounts and admins are refused. The user joins the room `student:<studentId>` or `mentor:<mentorId>`.
- **Allowed origins:** the same `CORS_ORIGINS` as the REST API.
- **On connect:** messages waiting for the user become *delivered* (their senders get two ticks), and the current unread count is pushed.

| Event | Direction | Data | Meaning |
|-------|-----------|------|---------|
| `message:new` | server → both people in the chat | `{ studentId, mentorId, message }` | A message was posted (including meeting and closing notes). The sender's own tabs get it too. |
| `message:status` | server → the sender | `{ studentId, mentorId, receipts: { "<id>": "delivered" \| "read" } }` | Ticks changed on messages they wrote. |
| `chat:state` | server → the other person | `{ studentId, mentorId }` | Meetings, session notes, action items or the mentorship's status changed. The page fetches the chat once. |
| `unread` | server → the user | `{ unread }` | Unread count for the Messages badge (sent on connect and whenever it changes). |
| `seen` | browser → server | `{ ids: [messageId], read: bool }` | The app received these incoming messages; `read: true` when the chat was on screen. |

**When events are sent.** SQLAlchemy session hooks collect them while a request changes the database:
- a new `Message` row gives `message:new` and `unread`,
- a receipt update gives `message:status`,
- a change to a meeting, summary, action item or mentorship gives `chat:state`. The user who made the change doesn't get this one; they already have the new state.

Events go out only **after the commit succeeds**. A rolled-back request sends nothing.

The message `status` field drives the ticks:
- `sent`: one tick.
- `delivered`: two ticks. The recipient's app received the message; `delivered_at` is set.
- `read`: two blue ticks. The recipient had that chat on screen; `is_read` and `read_at` are set.

The `.../updates` endpoints are still there. The frontend calls them once after a `chat:state` event or a reconnect, to catch up.

---

## AI guidance assistant

The **MentorConnect Guide** is the floating question-mark button on every dashboard page. It answers "how do I…" questions ("How do I find a mentor?", "How do I update my availability?") with step-by-step instructions based on the app's real pages and buttons, and adapts its answers to the user's role.

It is an **informational assistant only**. It has no tools, never reads or changes MentorConnect data, and never performs an action. At most it tells the user which page and button to use.

The assistant is **optional**. Without its packages or without Ollama, the rest of MentorConnect works as before, and the assistant answers "not available right now".

### How it works

```
question ──► POST /api/ai/chat ──► role from the JWT user (never from the request)
                                   │
              guardrails ◄─────────┤  clean input · refuse prompt injection · greetings
                                   ▼
        bge-small-en-v1.5 query embedding ──► ChromaDB search WHERE role_<role> = true
                                   │          (only guides for the user's role; similarity ≥ AI_MIN_RELEVANCE)
                                   ▼
     no relevant guide? ──► "I couldn't find anything about that…" (the model is not asked)
                                   │
                                   ▼
   system prompt (rules + role + sidebar + current page) + last turns + guides + question
                                   │
                                   ▼
          Qwen3 4B via Ollama /api/chat (reasoning in a separate field, discarded)
                                   │
                                   ▼
  citations of the prompt removed · answer claims to have *done* something? ──► safe reply instead
                                   │
                                   ▼
                    { conversationId, response, sources }
```

| File (`ai_assistant/`) | Role |
|---|---|
| `knowledge/` | The knowledge base: markdown guides per role (`student/`, `mentor/`, `admin/`, `general/`) |
| `knowledge_base.py` | Loads the guides, reads their front matter, chunks them per `##` workflow with overlap, adds metadata |
| `embeddings.py` | Sentence Transformers embedder (bge query instruction, normalised vectors, loaded on first use) |
| `rag.py` | ChromaDB index: build/refresh by fingerprint, role-filtered semantic search |
| `prompts.py` | System prompt, prompt assembly, navigation map per role, page names, fixed replies |
| `guardrails.py` | Input cleaning, prompt-injection detection, "claims an action" check, `<think>` stripping |
| `llm.py` | Ollama client (uses the existing `requests` package) with error mapping |
| `conversations.py` | In-memory conversation store (per user, last turns, expiry) and rate limiter |
| `assistant.py` | Orchestration: retrieve → prompt → generate → check |
| `routes.py` | `POST /api/ai/chat`, `DELETE /api/ai/chat/<id>`, `GET /api/ai/status` |
| `config.py` | `AI_*` settings with defaults |

No LangChain or similar framework is used: the pipeline is about 500 lines of plain Python.

### Setup

1. **Install the AI packages** (in the backend virtual environment). This adds ChromaDB and Sentence Transformers; Sentence Transformers pulls in PyTorch (CPU build).

   ```bash
   pip install -r requirements-ai.txt
   ```

2. **Install Ollama and pull the model.** Get Ollama from <https://ollama.com/download> (Windows, macOS, Linux), then:

   ```bash
   ollama pull qwen3:4b       # about 2.5 GB
   ollama list                # qwen3:4b should be listed
   ```

   Ollama runs in the background on `http://localhost:11434` once installed. On Linux, start it with `ollama serve` if it is not running as a service.

3. **Build the knowledge index.** This downloads `BAAI/bge-small-en-v1.5` (about 130 MB) the first time and writes the ChromaDB index to `instance/ai_index/` (git-ignored).

   ```bash
   flask --app app ai-index
   ```

   This step is optional: the first question builds the index automatically, but then takes 30–60 seconds longer.

4. **Start the backend** as usual (`flask --app app run --debug`) and click the question-mark button in the bottom-right corner of any dashboard page.

ChromaDB needs no server: it is an embedded database inside the backend process. Anonymous telemetry is turned off.

### Configuration

All settings are optional; add them to `.env` to change them.

| Variable | Default | Purpose |
|----------|---------|---------|
| `AI_ENABLED` | `true` | `false` turns the assistant off (its endpoints answer 503). |
| `AI_OLLAMA_URL` | `http://localhost:11434` | Ollama server. |
| `AI_MODEL` | `qwen3:4b` | Ollama model. Any chat model works, e.g. `qwen3:8b` for better answers on stronger machines. |
| `AI_TEMPERATURE` | *(model default)* | Sampling temperature. Empty uses the model's own tuned value (Qwen3 recommends 0.6 for thinking models; near-greedy settings can make them repeat themselves). |
| `AI_THINK` | `auto` | Thinking mode. `auto` turns it on for models with Ollama's "thinking" capability; `true` / `false` force it. See the note below. |
| `AI_MAX_ANSWER_TOKENS` / `AI_THINKING_TOKENS` | `0` / `6000` | `0` means **no token limit**: the model answers until it is done, and only `AI_REQUEST_TIMEOUT` bounds it. A positive number caps the answer, and a thinking model then gets `AI_THINKING_TOKENS` on top for its reasoning. |
| `AI_CONTEXT_TOKENS` | `12288` | Model context window: the prompt (about 2–3k tokens) plus the reasoning and answer. With a token cap, keep it larger than the cap; raise it if very long answers lose track of the question. |
| `AI_REQUEST_TIMEOUT` | `120` | Seconds to wait for Ollama. CPU-only machines need more time. |
| `AI_EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Sentence Transformers model. Changing it rebuilds the index. |
| `AI_CHROMA_DIR` | `instance/ai_index` | Where the vector index is stored. Use an absolute path. |
| `AI_KNOWLEDGE_DIR` | `ai_assistant/knowledge` | Folder with the guides. |
| `AI_TOP_K` | `5` | Guide chunks given to the model per question. |
| `AI_MIN_RELEVANCE` | `0.55` | Minimum cosine similarity for a chunk to count. Calibrated for bge-small: real questions score 0.62–0.90, off-topic ones below 0.52. |
| `AI_CHUNK_CHARS` / `AI_CHUNK_OVERLAP` | `1200` / `200` | Chunk size and overlap (characters) for long sections. |
| `AI_MAX_MESSAGE_CHARS` | `1000` | Longest question accepted. |
| `AI_HISTORY_TURNS` | `4` | Earlier question/answer pairs sent with a follow-up. |
| `AI_CONVERSATION_TTL_MINUTES` / `AI_MAX_CONVERSATIONS` | `120` / `1000` | How long and how many conversations are kept in memory. |

**About `qwen3:4b` and thinking.** The `qwen3:4b` tag in Ollama is **Qwen3-4B-2507**, a model that always reasons before answering. Asked not to think (`think: false`), it still reasons, but writes the reasoning into the answer and can run out of tokens before it answers. So with `AI_THINK=auto` the assistant asks Ollama for `think: true`: the reasoning arrives in a separate field, which is discarded, and only the answer is shown. On the development machine an answer took about 6–15 seconds (about 85 tokens per second); slower machines, especially CPU-only ones, take longer (raise `AI_REQUEST_TIMEOUT`). For faster answers, use a non-thinking (instruct) Qwen3 build or another chat model via `AI_MODEL`; `auto` then leaves thinking off.

### Updating the knowledge base

The guides in `ai_assistant/knowledge/` are the assistant's **only** source of truth. Update them whenever a page, button or workflow changes.

```markdown
---
title: Finding a mentor
audience: student            # student, mentor, admin, a comma list (student, mentor), or all
category: mentors
---

## How do I find a mentor?

1. Click **Find Mentors** in the sidebar.
2. ...
```

- One `##` heading is one workflow; phrase it like a user's question. The heading becomes the chunk's `workflow` metadata.
- Write UI names exactly as the app shows them, in **bold**. `tests/test_ai_assistant.py` fails if a bold name does not appear in `frontend/src`, if a sidebar page of a role is undocumented, or if the navigation in `prompts.py` no longer matches `DashboardLayout.vue`.
- Document missing features as missing (see `general/not-available.md`) so the assistant says so instead of guessing.
- `audience` controls who can ever retrieve a guide. A guide for `admin` is never shown to students or mentors.

After editing, run `flask --app app ai-index` (or `flask --app app ai-index --force`). The index also refreshes itself automatically on the next question, because it stores a fingerprint of the guides, chunk settings and embedding model.

### Security and privacy

- **Identity:** the role and user id come from the JWT and the database (`roles_required`). Role or id fields in the request body are ignored. Suspended accounts get 401.
- **Role isolation:** retrieval filters on the chunk's `role_<role>` metadata *inside* ChromaDB, and the results are checked again. Other roles' guides never reach the prompt. The system prompt also lists only the user's own pages.
- **No data access:** the assistant has no tools and no database access, so it cannot reveal another user's data or perform operations.
- **Prompt injection:**
  - Obvious attempts ("ignore previous instructions", "reveal your prompt", "act as admin", …) get a fixed reply and never reach the model.
  - The question is wrapped in `<question>` tags, and the delimiter tags are stripped from user input.
  - The system prompt tells the model to treat it as a question only.
- **No false claims:** an answer that says it sent, cancelled, approved… something is replaced.
- **Errors:** users only see generic messages. Ollama URLs, stack traces and model errors go to the server log.
- **Minimal storage:** conversations hold only the user id and the last few questions and answers, in server memory, for 2 hours. No names, emails or profile data are stored or sent to the model. The browser keeps the visible chat in `sessionStorage` and clears it on logout.
- **Abuse:** questions are limited to 1000 characters and 20 per user per minute.

---

## API overview

The full reference is in **[API.md](API.md)** and **[swagger.yaml](swagger.yaml)** (OpenAPI 3; open it in <https://editor.swagger.io>, which is allowed by `CORS_ORIGINS`).

| Prefix | Role | Covers |
|--------|------|--------|
| `/api/auth/*` | public | register, login, current user |
| `/api/options`, `/api/account*`, `/api/messages/unread` | student / mentor | form options, name, password, photo, email reminder setting, unread count |
| `/api/student/*`, `/api/mentors*` | student | profile, mentor search, requests, chat, meetings, action items, my mentors, ending a mentorship |
| `/api/mentor/*` | mentor | profile, availability, requests, mentees, chat, meetings, sessions, dashboard |
| `/api/admin/*` | admin | mentor applications, mentors, mentees, account status, overview, participation, concerns |
| `/api/resources`, `/api/public/*` | public | resources, landing-page stats and featured mentors |
| `/api/ai/*` | student / mentor / admin | AI guidance assistant: ask, clear a conversation, status |
| `/api/uploads/avatars/<file>` | public | profile photos |

Errors are JSON in the form `{ "message": "..." }`, with status 400 (validation), 401 (not signed in), 403 (wrong role or incomplete profile), 404, or 409 (conflict, for example the mentorship has ended).

---

## Tests

```bash
# from backend/, virtual environment active
pytest tests/test_student_mentor_api.py tests/test_admin_api.py -v
```

- These suites build a fresh app with a temporary SQLite database for each test, so **no running server is needed**. They cover profiles, requests, chat and receipts, the live Socket.IO events (with Flask-SocketIO's test client), meetings, ending mentorships, availability, reminders, the admin APIs and more.
- `tests/test_auth.py` sends **real HTTP requests**. Start the server first with `flask --app app seed` and then `python app.py`, and run `pytest tests/test_auth.py -v` in another terminal.
- Reminder emails in tests are captured in `app.extensions["mail_outbox"]`, so none are actually sent.
- `tests/test_ai_assistant.py` covers the AI assistant. It needs **no Ollama and no model download**: a hashing embedder and a fake model stand in. It checks:
  - authentication, input validation and role-based retrieval,
  - follow-ups, unknown questions, prompt injection, the "never claims an action" check, and Ollama, model, timeout and retrieval failures,
  - that the guides match the real frontend.

  The ChromaDB tests skip themselves if `chromadb` is not installed. To also test the real model, set `AI_LIVE_TESTS=1` (with Ollama running): it asks real questions per role and checks the answers use the real page names and never claim actions.

  ```bash
  pytest tests/test_ai_assistant.py -v
  AI_LIVE_TESTS=1 pytest tests/test_ai_assistant.py -v -k live    # PowerShell: $env:AI_LIVE_TESTS=1; pytest ...
  ```

---

## Code layout

```
backend/
├── app.py             create_app(): config, CORS, blueprints, migrations, reminder checker, CLI commands
├── config.py          Config class, reads .env
├── models.py          SQLAlchemy models and status constants
├── migrations.py      column additions for existing databases
├── auth_utils.py      JWT tokens, @roles_required, @approved_mentor_required, user payload, profile completion
├── notifications.py   send_email() (SMTP), reminder emails, background checker
├── realtime.py        Socket.IO live chat: connection auth, rooms, pushed message / tick / unread events
├── seed.py            career goals, skills, skill-goal links, admin account
├── ai_assistant/      AI guidance assistant (RAG + Ollama); knowledge/ holds its guides. See "AI guidance assistant"
├── routes/
│   ├── auth.py        register / login / me
│   ├── account.py     options, account settings, photos, unread count
│   ├── student.py     student APIs
│   ├── mentor.py      mentor APIs
│   ├── admin.py       admin APIs
│   ├── public.py      landing page and resources
│   └── common.py      validation, IST formatting, shared queries, message receipts
├── tests/             pytest suites (conftest.py puts backend/ on the import path)
├── instance/          SQLite database and uploads
├── API.md, swagger.yaml
└── requirements.txt, requirements-ai.txt, .env.example
```
