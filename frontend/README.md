# MentorConnect: Frontend

This is the single-page web app for MentorConnect, built with **Vue 3** (`<script setup>`), **Vite**, **Vue Router** and **Pinia**. All data comes from the [backend](../backend/README.md) REST API; there is no mock data.

← Back to the [project README](../README.md)

---

## Contents

1. [Requirements](#requirements)
2. [Setup](#setup)
3. [Configuration](#configuration)
4. [Scripts](#scripts)
5. [Pages and roles](#pages-and-roles)
6. [How it talks to the backend](#how-it-talks-to-the-backend)
7. [Live chat](#live-chat)
8. [AI guide (chat assistant)](#ai-guide-chat-assistant)
9. [Project structure](#project-structure)
10. [Building for production](#building-for-production)
11. [Troubleshooting](#troubleshooting)

---

## Requirements

- **Node.js 20.19+ or 22.12+**, which Vite 8 requires. npm comes with it. Check with `node --version`.
- The **backend running** on `http://localhost:5000`. See [backend/README.md](../backend/README.md#setup).

---

## Setup

```bash
cd frontend
npm install        # first time, and whenever package.json changes
npm run dev        # http://localhost:5173 (opens the browser)
```

Run all `npm` commands from inside this `frontend/` folder.

---

## Configuration

The only setting is the backend URL. Its default is `http://localhost:5000/api`.

To change it, create **`frontend/.env.local`**. This file is git-ignored.

```ini
VITE_API_BASE_URL=http://localhost:5001/api
```

Then restart `npm run dev`. The frontend's own URL must also be listed in the backend's `CORS_ORIGINS`.

| Setting | Where | Default |
|---------|-------|---------|
| Backend API URL | `VITE_API_BASE_URL` in `.env.local` | `http://localhost:5000/api` |
| Dev server port | `server.port` in [`vite.config.js`](vite.config.js) | `5173`. If it is busy, Vite uses the next free port. |
| `@` import alias | [`vite.config.js`](vite.config.js) | `@/…` → `src/…` |

---

## Scripts

| Command | What it does |
|---------|--------------|
| `npm run dev` | Development server with hot reload. |
| `npm run build` | Production build into `dist/`. |
| `npm run preview` | Serves the built `dist/` locally, to check a production build. |

---

## Pages and roles

The routes are in [`src/router/index.js`](src/router/index.js). A guard sends each user to the right area:

| Area | URL | Pages |
|------|-----|-------|
| Public | `/`, `/login`, `/signup` | Landing page, sign in, sign up |
| Student | `/student/…` | Home, My Profile, My Mentor, Find Mentors (and a mentor's page and request form), My Requests, Messages, Resources, Settings |
| Mentor | `/mentor/…` | Dashboard, My Profile, Availability, Mentee Requests, My Mentees, Messages, Sessions, Resources, Settings |
| Admin | `/admin/…` | Overview, Mentor Approvals (and review), All Mentors, All Mentees, Participation, Reports, Settings |

Guard rules:
- Users who are not signed in go to `/login`. Signed-in users are kept to their own role's area.
- **Profile below 80%:** only the profile page opens.
- **Mentor not approved yet** (or rejected): only Profile, Availability, Resources and Settings. Refresh after the admin approves.

---

## How it talks to the backend

- [`src/api/client.js`](src/api/client.js) has the `http()` helper. It is a thin `fetch` wrapper that:
  - adds `Authorization: Bearer <token>`,
  - sends JSON or multipart (photo uploads),
  - turns API errors into `Error(message)` with a `status`.
- [`src/api/index.js`](src/api/index.js) has **every** endpoint the app uses, grouped as `authApi`, `accountApi`, `commonApi`, `studentApi`, `mentorApi`, `adminApi` and `aiApi`. Each one has a comment naming the backend route it calls.
- [`src/stores/auth.js`](src/stores/auth.js) is a Pinia store for the signed-in user and token. They are kept in `localStorage` as `mc_token` and `mc_user`, and checked against `GET /auth/me` on load.
- Uploaded photos are paths like `uploads/avatars/…`. `mediaUrl()` turns them into full backend URLs.

---

## Live chat

Messages, ticks and the unread badge arrive **instantly without polling**. [`src/composables/useLiveChat.js`](src/composables/useLiveChat.js) holds one [socket.io-client](https://socket.io/docs/v4/client-api/) connection to the backend:

- **Opening and closing:** [`DashboardLayout.vue`](src/components/layout/DashboardLayout.vue) opens it when a student or mentor is signed in. Logging out closes it.
- **Address:** the backend's origin, taken from `VITE_API_BASE_URL` without `/api`.
- **Messages badge:** the server pushes the count (`unread`), so no request is needed.
- **Chat pages** (student [`SessionView.vue`](src/views/student/SessionView.vue), mentor [`MentorMessages.vue`](src/views/mentor/MentorMessages.vue)):
  - New messages (`message:new`) are added straight away.
  - Tick changes (`message:status`) are applied to your messages.
  - When a meeting, the notes or the mentorship change (`chat:state`), the page fetches that chat **once**.
- **Confirming messages:** the app answers each incoming message with `seen`. It counts as *read* when that chat is on screen, otherwise *delivered*. Messages that came in while the tab was hidden are marked read when you come back to it.
- **After a dropped connection:** socket.io reconnects by itself, and the open chat catches up with one request.

Ticks on your own messages ([`MessageTicks.vue`](src/components/ui/MessageTicks.vue)):
- ✓ sent
- ✓✓ delivered: the other person's app has received it
- blue ✓✓ read: they had the chat on screen

---

## AI guide (chat assistant)

Every dashboard page (student, mentor and admin) has a floating question-mark button in the bottom-right corner. It opens the **MentorConnect Guide**, a chat that explains how to do things in the app. The answers come from the backend's AI assistant; see [backend/README.md](../backend/README.md#ai-guidance-assistant) for its setup (Ollama, model, knowledge base).

- [`src/components/assistant/AiAssistant.vue`](src/components/assistant/AiAssistant.vue): the button and chat window, mounted once in `DashboardLayout.vue`. It has:
  - a welcome message, and suggested questions for the user's role and for the page they are on,
  - user and guide message bubbles, the guides each answer is based on, a typing indicator, errors with **Try again**, and a clear-conversation button.

  On phones it opens full screen.
- [`src/components/assistant/suggestions.js`](src/components/assistant/suggestions.js): suggested questions per role, plus one per page (by route name). Pending mentors and incomplete profiles get questions about finishing their profile and approval.
- [`src/components/assistant/FormattedText.vue`](src/components/assistant/FormattedText.vue): shows the answer's light markdown (numbered steps, bullets, **bold**) as Vue text nodes. It never uses `v-html`, so an answer cannot inject HTML.
- [`src/composables/useAssistant.js`](src/composables/useAssistant.js): the chat state.
  - Each question is sent with the conversation id (for follow-ups) and the current route name (`page`, context only). The role is never sent: the backend takes it from the token.
  - The chat is kept in `sessionStorage` (`mc_ai_chat`), so it survives page changes and reloads. It is cleared on logout.

The guide only explains. It never changes anything in the app.

---

## Project structure

```
frontend/
├── index.html
├── vite.config.js          Vue plugin, @ alias, dev server port
├── public/                 favicon
└── src/
    ├── main.js             creates the app (Pinia, router, v-reveal directive, font, global CSS)
    ├── App.vue
    ├── api/                client.js (fetch wrapper), index.js (all endpoints)
    ├── router/index.js     routes and role / profile / approval guards
    ├── stores/auth.js      signed-in user (Pinia)
    ├── composables/        useLiveChat (Socket.IO live chat, unread), useMeetingJoin (Join button times),
    │                       useOptions (skills / goals from the API), useToast, useAssistant (AI guide chat)
    ├── components/
    │   ├── layout/         DashboardLayout (sidebar, top bar, unread badge), AppLogo
    │   ├── ui/             avatar, badges, toggle, modal, tabs, charts, message ticks, toasts…
    │   ├── assistant/      AiAssistant (floating AI guide), FormattedText, suggestions
    │   └── …               MentorCard, ChipPicker, ProfilePhotoEditor, StudentProfileModal
    ├── views/
    │   ├── public/         Landing, Login, Signup
    │   ├── student/        Home, Profile, MyMentor, FindMentors, MentorDetail, SendRequest, MyRequests, SessionView (chat)
    │   ├── mentor/         Home, Profile, Availability, MenteeRequests, MyMentees, MentorMessages, Sessions
    │   ├── admin/          Overview, MentorApprovals, MentorReview, AllMentors, AllMentees, Participation, Concerns
    │   └── shared/         Settings, Resources
    ├── constants.js        degree programmes
    └── assets/             images, styles/main.css
```

---

## Building for production

```bash
VITE_API_BASE_URL=https://your-api.example.com/api npm run build
# Windows PowerShell:  $env:VITE_API_BASE_URL="https://your-api.example.com/api"; npm run build
```

- `VITE_API_BASE_URL` is fixed at **build time**, so set it before you build.
- Upload the `dist/` folder to any static host.
- The app uses HTML5 history routing, so the host must serve `index.html` for unknown paths (an "SPA fallback"). Otherwise refreshing `/student/messages` gives a 404.
- Add the site's URL to the backend's `CORS_ORIGINS`, and set the backend's `FRONTEND_URL` to it so links in emails point to the right place.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| "Cannot reach the server. Please make sure the backend is running." | Start the backend, or set `VITE_API_BASE_URL` and restart `npm run dev`. |
| CORS error in the browser console | Add the exact frontend URL (scheme, host and port) to `CORS_ORIGINS` in `backend/.env` and restart the backend. |
| `npm` / `node` not recognised | Install Node.js 20.19+ and open a new terminal. |
| `npm install` fails with engine or syntax errors | Your Node.js is too old. Upgrade to 20.19+ or 22.12+. |
| `Failed to resolve import "socket.io-client"` | Run `npm install` again (live chat added this package). |
| Messages or ticks only update after a reload | The live connection is failing. Check the browser console. Make sure the backend is running with the packages from `requirements.txt` (Flask-SocketIO), and that the frontend's URL is in `CORS_ORIGINS`. |
| Signed in but redirected to My Profile | The profile is below 80%, or the mentor has not been approved yet (refresh after approval). |
| Stuck on an old account or token | Log out. If needed, clear the site's local storage (`mc_token`, `mc_user`). |
