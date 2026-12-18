# MentorConnect API reference

This is the reference for every endpoint of the MentorConnect backend, grouped by role. Setup and configuration are in [README.md](README.md); an OpenAPI version is in [swagger.yaml](swagger.yaml).

## Contents

1. [Conventions](#conventions)
2. [Common responses](#common-responses)
3. [Access rules](#access-rules)
4. [Shared objects](#shared-objects)
5. [Health](#health)
6. [Auth APIs](#auth-apis)
7. [Shared student/mentor APIs](#shared-studentmentor-apis)
8. [Student APIs](#student-apis)
9. [Mentor APIs](#mentor-apis)
10. [Admin APIs](#admin-apis)
11. [Public and resources APIs](#public-and-resources-apis)
12. [AI assistant APIs](#ai-assistant-apis)
13. [Live chat and read receipts](#live-chat-and-read-receipts)
14. [Meeting reminder emails](#meeting-reminder-emails)
15. [Schema changes (`migrations.py`)](#schema-changes-migrationspy)
16. [Frontend wiring](#frontend-wiring)
17. [Endpoint index](#endpoint-index)

---

## Conventions

- **Base URL:** `http://localhost:5000/api`. Every path below is relative to `/api`.
- **Format:** requests and responses are JSON. The only exception is the photo upload, which is `multipart/form-data`.
- **Authentication:** `Authorization: Bearer <token>`. You get the token from [`/auth/login` or `/auth/register`](#auth-apis). It is a JWT signed with HS256 and lasts `JWT_EXPIRES_HOURS` (24 h), or `JWT_REMEMBER_EXPIRES_HOURS` (7 days) when you sign in with `remember: true`.
- **Ownership:** the current user always comes from the token. Ids in URLs or bodies only *select* a resource, which is then checked for ownership. Someone else's resource answers **404**.
- **Times:** shown in **IST**. Display strings look like `"28 Oct 2026"`, `"Wed, 4 Nov 2026"` and `"4:30 PM – 5:30 PM (IST)"`. Machine-readable fields are ISO: `sentAt` is UTC with a `Z`; `startsAt`, `endsAt` and `joinFrom` carry the `+05:30` offset.
- **Secrets:** passwords, hashes and tokens are never returned.

## Common responses

| Status | When |
|--------|------|
| 400 | Invalid or missing fields, wrong types, or the body is not a JSON object |
| 401 | Missing, invalid or expired token; the account no longer exists or is suspended (on token checks) |
| 403 | Wrong role · profile below the completion threshold (`"Please complete your profile first"`) · mentor not approved · login to a suspended account |
| 404 | Unknown id, or a resource that belongs to someone else |
| 409 | Invalid state change: already decided, duplicate pending request, capacity full, **mentorship has ended**, email already registered, … |
| 413 | Request body larger than 5 MB |

Errors look like `{ "message": "..." }`.

## Access rules

- **Profile gate:** until `profileCompletion` ≥ `PROFILE_COMPLETION_THRESHOLD` (80%), only the profile endpoints and the endpoints marked "no profile gate" work.
- **Approval gate (mentors):** new mentors are `pending`. Pending and rejected mentors can only use their profile and availability; all other mentor endpoints return 403. Only approved mentors are shown to students or can receive requests.
  - The approval state is stored as `mentor.approved` plus `mentor.reviewed_at`:
    - `approved = true` → approved
    - `false` with `reviewed_at` set → rejected
    - otherwise → pending
  - It is returned as `approvalStatus` in user payloads and in the mentor profile.
- **Ended mentorships are read-only:** their chat can still be read, but sending messages, requesting or answering meetings, setting links, ticking action items and completing sessions all answer **409** (`"This mentorship has ended. …"`).

---

## Shared objects

**User** (`user` in auth and account responses)

```json
{
  "id": 7, "name": "Ananya Rao", "email": "ananya@example.com", "role": "student",
  "avatar": "uploads/avatars/7_ab12cd34.png", "accountStatus": "active", "emailReminders": true,
  "createdAt": "2026-10-01T09:30:00", "profileCompletion": 100, "profileComplete": true,
  "studentId": 3
}
```

Mentors have `mentorId`, `approved` and `approvalStatus` (`pending | approved | rejected`) instead of `studentId`.

**Message**

```json
{ "id": 42, "from": "student", "text": "Hi!", "time": "4:05 PM", "sentAt": "2026-12-08T10:35:00Z", "status": "read" }
```

`status` is the receipt shown to the sender:

| `status` | Ticks | Meaning |
|----------|-------|---------|
| `sent` | ✓ | Saved |
| `delivered` | ✓✓ | The recipient's app fetched it |
| `read` | blue ✓✓ | The recipient had the chat open |

**Meeting** (meeting requests and booked meetings)

```json
{ "id": 9, "slot": "Wed, 9 Dec 2026 · 9:00 AM – 9:30 AM", "date": "Wed, 9 Dec 2026",
  "time": "9:00 AM – 9:30 AM (IST)", "status": "booked", "link": "https://meet.google.com/abc-defg-hij" }
```

- `status` is one of `requested | booked | declined | cancelled | completed`.
- Where a Join button is needed, the meeting also has `startsAt`, `endsAt` and `joinFrom`. `joinFrom` is 10 minutes before the start.

---

## Health

| API | Method & endpoint | Access | Response |
|---|---|---|---|
| Health check | `GET /health` | no login | `{ "status": "ok" }` |

## Auth APIs

| API | Method & endpoint | Access | Request | Response | DB operations | Frontend |
|---|---|---|---|---|---|---|
| Register | `POST /auth/register` | no login | `{ name ≤120, email, password ≥6, role: "student"\|"mentor" }` | **201** `{ token, user }`. 400 if invalid, **409** if the email is already registered. | insert `users` plus an empty `student` or `mentor` row (mentors start `available=false`, `approved=false`) | SignupView |
| Login | `POST /auth/login` | no login | `{ email, password, remember? }` | `{ token, user }`. **401** for a wrong email or password, **403** for a suspended account. | read `users` | LoginView |
| Current user | `GET /auth/me` | any signed-in user | — | `{ user }` | read `users` | auth store (checks the stored token on load) |

The email is stored in lower case. Admin accounts are created only by `flask --app app seed`.

---

## Shared student/mentor APIs

Role: `student` or `mentor`. None of these have the profile gate.

| API | Method & endpoint | Request | Response | DB operations | Frontend |
|---|---|---|---|---|---|
| Form options | `GET /options` | — | `{ careerGoals[{ name, description }], skills[], academicLevels[] }` | read `career_goals`, `skills` | StudentProfile, MentorProfile, FindMentors, SendRequest |
| Update account | `PATCH /account` | `{ name? ≤120, emailReminders? (true\|false) }`. The email cannot be changed: a different `email` gives 400. | `{ user }` | update `users.name`, `users.email_reminders` | SettingsView (name; Meeting reminders toggle) |
| Change password | `PUT /account/password` | `{ currentPassword, newPassword ≥6 }` (must differ from the current one) | `{ message }`. 403 if the current password is wrong. | update `users.password` (hashed) | SettingsView |
| Unread messages | `GET /messages/unread` | — | `{ unread }`: messages to this user not read yet, across all chats | marks this user's incoming messages **delivered** (`message.delivered_at`) | not used by the app any more (the badge count is pushed as the `unread` event) |
| Upload photo | `POST /account/photo` (**any role**, including admin) | multipart `photo`: PNG, JPG, GIF or WebP (checked by its content), ≤2 MB | `{ user }` with `avatar: "uploads/avatars/<file>"` | file saved in `UPLOAD_FOLDER/avatars` (old file deleted), update `users.user_photo` | ProfilePhotoEditor (MentorProfile, StudentProfile, Settings) |
| Remove photo | `DELETE /account/photo` (**any role**) | — | `{ user }` with `avatar: null` | delete the file, clear `users.user_photo` | ProfilePhotoEditor |
| Serve photo | `GET /uploads/avatars/:file` (public) | — | the image (cached for 1 day) | — | UiAvatar (via `mediaUrl()`) |
| Report page data | `GET /reports` (profile gate; mentors must be approved) | — | `{ reasons[], reportable[{ mentorshipId, name, avatar, role, status, startDate, endDate }], reports[{ id, reason, details, reportedUser, reportedRole, mentorshipId, reportedOn, status }] }`. `reportable`: a student's mentors / a mentor's mentees from current and past mentorships (one entry per person, latest mentorship). `reports`: only this user's own reports, newest first. | read `mentorship`, `concern_report` | ReportConcern (student and mentor) |
| Report a concern | `POST /reports` (profile gate; mentors must be approved) | `{ mentorshipId, reason (one of reasons), details 20–2000 chars }` | 201 report. 404 if the mentorship is not the user's own; 409 if the user already has an Open / Under review report about that person. | insert `concern_report` (reported user = the other side of the mentorship, `issue_summary` = `"<reason>\n<details>"`, status Open) | ReportConcern, Report buttons on MyMentor and MyMentees |

---

## Student APIs

Role: `student`. The **Gate** column says whether the profile gate applies.

| API | Method & endpoint | Gate | Request | Response | DB operations | Frontend |
|---|---|---|---|---|---|---|
| Get profile | `GET /student/profile` | — | — | `{ id, studentId, name, email, avatar, academicLevel, programme, dualDegree, bio, careerGoal, linkedin, skills[], profileCompletion, profileComplete }` | read `student`, `student_skills`, `career_goals` | StudentProfile, StudentHome |
| Update profile | `PUT /student/profile` | — | any of `{ academicLevel (Foundation/Diploma/BSc/BS), programme ≤150, dualDegree ≤150, bio ≤300, careerGoal (goal name), linkedin (linkedin.com URL or ""), skills[] ≤5 known names }`. Only the keys sent are changed. | same as Get profile | update `student`; replace `student_skills` | StudentProfile |
| Browse / search mentors | `GET /mentors?q=&goal=&domain=&availability=available&sort=match\|experience` | profile | — | `[{ id, name, avatar, photo, title, company, location, domain, goals[], tags[], experience, match, available, rating, sessions, quote, about, linkedin, isMyMentor }]` | read approved, active, complete mentors with their skills, availability and mentorship counts | FindMentors, StudentHome, MentorCard |
| Mentor detail | `GET /mentors/:id` | profile | — | card fields plus `careerPath[{ title, organization, org, startYear, endYear, period }]` and `slots[]` (next 14 days, ≤8 open slots) | read mentor, `mentor_career_path`, `mentor_availability` | MentorDetail, SendRequest |
| List my requests | `GET /student/requests` | profile | — | `[{ id, mentorId, mentor{ id, name, avatar, title, company }, goal, message, status, sentOn, sentAt, respondedAt, slot, reason }]`, newest first | read `mentoring_request` | MyRequests, StudentHome, MentorDetail |
| Send request | `POST /student/requests` | profile | `{ mentorId, goal, message? ≤500, slot? }` (`slot` must be one of the mentor's `slots`) | **201** request | insert `mentoring_request` (with `preferred_slot_id`, `preferred_date`) | SendRequest |
| Cancel request | `PATCH /student/requests/:id/cancel` | profile | — | request with `status: "cancelled"` | update `mentoring_request` | MyRequests |
| Mentorship chat | `GET /student/mentorship?id=&read=` | profile | `id` (optional): the mentorship to open. Without it: the **active** mentorship, else the most recently **ended** one. `read=0`: do not mark messages read. | `null`, or the [mentorship object](#student-mentorship-object) | marks all incoming messages delivered; unless `read=0`, marks this chat's mentor messages **read** | SessionView (Messages); StudentHome with `read=0` |
| Chat updates | `GET /student/mentorship/updates?id=&after=&read=1` | profile | `after`: the last message id shown. `read=1`: the chat is on screen. | `null`, or `{ messages[] (after that id), receipts{ "<id>": "sent"\|"delivered"\|"read" } (the student's own messages), state }`, where `state` is the mentorship object without `messages`. 400 if `after` is not a number. | marks incoming messages delivered; with `read=1` also read | SessionView (once after a `chat:state` event or a reconnect) |
| Send message | `POST /student/mentorship/messages` | profile | `{ text ≤2000, mentorshipId? }` (without `mentorshipId`, the active mentorship) | **201** message (`status: "sent"`). **409** if there is no active mentorship or it has ended. | insert `message` (`sender=student`) | SessionView |
| Update mentorship | `PATCH /student/mentorship` | profile | `{ mentorshipId?, actionItems?: [{ id, done }], completed?: true, sessionId? }`. `completed` only works once the session's end time has passed (409 before; see `canMarkComplete`). | mentorship object | update `action_items`; set that booked session (else the latest ended one) to `COMPLETED` | SessionView |
| Request a meeting | `POST /student/mentorship/meetings` | profile | `{ slot, mentorshipId? }` (`slot` must be one of the mentorship's `slots`). 409 while a request is pending or a booked meeting has not ended (`hasUpcomingMeeting`), or if the slot is taken or the mentorship has ended. | **201** mentorship object | insert `mentorship_session_history` (`REQUESTED`) plus a chat message | SessionView |
| Withdraw meeting request | `PATCH /student/mentorship/meetings/:id/cancel` | profile | — | mentorship object. 409 if the request is not pending or the mentorship has ended. | `REQUESTED` → `CANCELLED` plus a chat message | SessionView |
| My mentors | `GET /student/my-mentors` | profile | — | `{ active[], past[] }`, each `{ mentorshipId, status, mentor{card}, goal, startDate, endDate, endedBy (student\|mentor\|null), endReason, sessionsCompleted, nextMeeting, pendingMeetingRequests }` | read `mentorship` | MyMentor |
| End mentorship | `POST /student/mentorships/:id/end` | profile | `{ reason? ≤300 }` | `{ active[], past[] }`. 409 if not active. | `mentorship.status = Ended`, `end_date` = today, `ended_by = student`, `end_reason`; upcoming `BOOKED` and `REQUESTED` meetings → `CANCELLED`; closing chat message. The chat stays readable. | MyMentor |

<a id="student-mentorship-object"></a>**Student mentorship object** (from `GET /student/mentorship` and the student's write responses)

```text
{ id, status (active|ended|completed), canMessage, startDate, endDate, endedBy, endReason,
  conversations[{ mentorshipId, status, mentorName, avatar, unread }],   // one per mentor; ended chats included
  goal, mentor{card},
  session{ id, date, time, link, status, startsAt, endsAt, joinFrom },   // next booked, else latest booked/completed
  messages[Message], notes, actionItems[{ id, text, done }], completed, canMarkComplete,
  meetingRequests[Meeting (requested|declined)], slots[], hasUpcomingMeeting }
```

When the mentorship has ended, `canMessage` is false, and `meetingRequests` and `slots` are empty.

**Rules**
- A student can have only one **pending** request at a time.
- No request to a mentor who is already the student's active mentor (409; mentor cards carry `isMyMentor`).
- The mentor must be approved, available and below capacity.
- Only pending requests can be cancelled.
- `match` (0–100) is made up of:
  - 50%: the same career goal as the mentor's mentoring area,
  - 30%: the share of the student's skills the mentor has,
  - 20%: the share of the goal's key skills the mentor has.

---

## Mentor APIs

Role: `mentor`. **Gate** says what the mentor needs: `profile` = a complete profile; `approved` = a complete profile and admin approval.

| API | Method & endpoint | Gate | Request | Response | DB operations | Frontend |
|---|---|---|---|---|---|---|
| Get profile | `GET /mentor/profile` | — | — | `{ id, mentorId, name, email, avatar, workRole, company, workJoiningYear, experience, bio, linkedin, skills[], mentoringArea, careerPath[], available, maxMentees, approved, approvalStatus, profileCompletion, profileComplete }` | read `mentor`, skills, career path | MentorProfile |
| Update profile | `PUT /mentor/profile` | — | any of `{ name, workRole, company, workJoiningYear (1950 to this year), bio ≤300, linkedin, skills[], mentoringArea, careerPath[{ title, organization?, startYear, endYear? }] ≤20 }`. `avatar` is ignored; use `/account/photo`. | same as Get | update `users.name`, `mentor`; replace `mentor_skills`, `mentor_career_path` | MentorProfile |
| Get availability | `GET /mentor/availability` | profile | — | `{ available, maxMentees, filled, timezone: "IST", schedule[{ day, enabled, ranges[{ id, start, end }] }] }` | read `mentor_availability` | AvailabilityView, MenteeRequests |
| Update availability | `PUT /mentor/availability` | profile | `{ available?, maxMentees? (1–10, ≥ filled), timezone? ("IST"), schedule?[{ day, enabled, ranges[{ start: "HH:MM", end }] ≤48 }] }`. Ranges cannot overlap; an enabled day needs at least one range. The page uses 30-minute slots. | same as Get | diff-update `mentor_availability`: unchanged rows keep their ids; removed rows are deleted and bookings pointing to them become NULL | AvailabilityView |
| Dashboard | `GET /mentor/dashboard` | approved | — | `{ pending, mentees, capacity, sessions, rating: null, upcoming[{ id, name, avatar, when, goal }], recentRequests[≤3] }` | counts over requests, mentorships and sessions | MentorHome |
| Incoming requests | `GET /mentor/requests` | approved | — | `[{ id, studentId, name, avatar, course, institute, goal, topic, message, status, receivedAgo, sentOn, sentAt, slot, mode, reason }]`, newest first (cancelled excluded) | read `mentoring_request` | MenteeRequests, MentorHome |
| Accept / decline | `PATCH /mentor/requests/:id` | approved | `{ status: "accepted"\|"declined", reason? ≤200 }` | request. 409 if already answered or at full capacity. | update the request; on accept, insert `mentorship` (plus a booked `mentorship_session_history` row for the chosen future slot) | MenteeRequests |
| Student profile | `GET /mentor/students/:id` | approved | — | `{ id, name, email (only after acceptance), avatar, academicLevel, programme, dualDegree, bio, careerGoal, linkedin, skills[], joinedOn, pastMentorships }` | read `student` (the student must have a non-cancelled request to this mentor) | StudentProfileModal |
| My mentees | `GET /mentor/mentees` | approved | — | `{ list[mentee], capacity }`, **active** mentorships only | read active `mentorship` | MyMentees |
| End mentoring | `POST /mentor/mentees/:id/end` (`:id` = mentorship id) | approved | `{ reason? ≤300 }` | `{ list, capacity }`. 409 if not active. | `mentorship.status = Ended`, `end_date`, `ended_by = mentor`, `end_reason`; upcoming `BOOKED` and `REQUESTED` meetings → `CANCELLED`; closing chat message. The chat stays readable. | MyMentees |
| Conversations | `GET /mentor/conversations` | approved | — | `[{ mentee, lastMessage, unread }]`: one per student, **active first, then ended** (`mentee.status`, `mentee.canMessage`) | marks the mentor's incoming messages delivered; read `message` | MentorMessages (on load; again after a `chat:state` event for a chat that is not open) |
| Conversation | `GET /mentor/conversations/:menteeId` (`:menteeId` = mentorship id) | approved | — | `{ mentee, messages[Message] }`. Works for ended mentorships too. | marks this chat's student messages **read** | MentorMessages |
| Chat updates | `GET /mentor/conversations/:menteeId/updates?after=&read=1` | approved | `after`: the last message id shown. `read=1`: the chat is on screen. | `{ messages[] (after that id), receipts{ "<id>": status } (the mentor's own messages), mentee }`. 400 if `after` is not a number. | marks delivered; with `read=1` also read | MentorMessages (once after a `chat:state` event or a reconnect) |
| Send message | `POST /mentor/conversations/:menteeId/messages` | approved | `{ text ≤2000 }` | **201** message (`status: "sent"`). **409** if the mentorship has ended. | insert `message` (`sender=mentor`) | MentorMessages |
| Answer meeting request | `PATCH /mentor/meetings/:id` | approved | `{ status: "accepted"\|"declined", link? (http/https), reason? ≤200 }` | `{ mentee, messages[] }`. 409 if already answered, expired, the slot is taken, or the mentorship has ended. | `REQUESTED` → `BOOKED` (with `google_meet_link`) or `DECLINED`; chat message | MentorMessages |
| Set meeting link | `PUT /mentor/meetings/:id/link` | approved | `{ link: "https://..." \| null }` | `{ mentee, messages[] }`. 409 if the meeting is not booked, has already ended, or the mentorship has ended. | update `google_meet_link`; chat message when it changes | MentorMessages |
| Session history | `GET /mentor/sessions` | approved | — | `{ list[{ id, menteeId, mentee, date, isoDate, time, upcoming, title, summary, status, actionItems[{ id, text, status, done }] }], mentees[names], menteeOptions[{ id, name }] }` | read sessions and summaries | SessionsView |
| Notes and actions for a meeting | `PUT /mentor/sessions/:id` | approved | `{ title? ≤150, summary ≤500, actionItems?[{ text, done }] }`. Adds new items only; existing ones are kept (≤20 per session). Only for a booked or completed meeting of an **active** mentee that has already taken place. | session | mark the session completed, upsert its `session_summary`, insert `action_items` | SessionsView |
| Record session | `POST /mentor/sessions` | approved | `{ menteeId? \| mentee (name), date ("16 Oct 2026" or ISO, not in the future), title? ≤150, summary ≤500, actionItems?[{ text, done }] ≤20 }` | **201** session | complete the booked session on that date, or insert a completed one; insert `session_summary`, `action_items` | SessionsView |

**Mentee object** (in My mentees, Conversations and Conversation)

```text
{ id (mentorship id), studentId, name, avatar, course, institute, goal, nextSession, lastNote, progress, startDate,
  status (active|ended|completed), canMessage, endDate, endedBy, endReason,
  meetingRequests[Meeting (requested)], nextMeeting{ Meeting + startsAt, endsAt, joinFrom } | null }
```

- `nextMeeting` is the next booked meeting that has not ended. The Join button is open from `joinFrom` (10 minutes before the start) until `endsAt`.
- When the mentorship has ended, `meetingRequests` is empty and `nextMeeting` is null.

**Rules**
- Accepting needs a pending request and free capacity, and a request can be answered only once.
- New messages, meetings and session notes are only allowed for the mentor's own **active** mentorships.
- `progress` is the % of the mentorship's action items that are completed.

---

## Admin APIs

Role: `admin`.

| API | Method & endpoint | Request | Response | DB operations | Frontend |
|---|---|---|---|---|---|
| List applications | `GET /admin/mentor-applications?status=pending\|approved\|rejected&page=&perPage=` | — | `[{ id (mentorId), userId, name, email, avatar, accountStatus, role, company, location, careerPath (mentoring area), careerPathSteps[], expertise[], topics[], experience, workJoiningYear, summary, bio, linkedin, submitted, submittedAt, reviewedAt, status, profileCompletion, checklist{} }]`. Paging is optional (`perPage` defaults to 20); the total is in the `X-Total-Count` header. | read `mentor`, `users` | MentorApprovals, MentorReview |
| Approve / reject | `PATCH /admin/mentor-applications/:id` | `{ status: "approved"\|"rejected" }` | application | update `mentor.approved`, `mentor.reviewed_at` | MentorApprovals, MentorReview |
| Overview | `GET /admin/overview` | — | `{ stats{}, deltas{} (% this month, or null), requestStatus[], trend{ months, requests, completed }, directory{}, insight{ title, text } }` | counts | AdminOverview |
| Participation | `GET /admin/participation` | — | `{ months[6], requests[], completed[], requestStatus[], capacityUsed, mentorsAvailable, lowAvailability[], topics[{ topic, requests, students, mentors, slots, unmet, monthlyRequests[], monthlyCompleted[] }] }` (aggregated, no student identities). `students` = active students with a complete profile and that career goal; `slots` = total capacity of the mentors in that area; `unmet` = students beyond that capacity (0 = balanced) | counts | ParticipationView |
| All mentors | `GET /admin/mentors-list` | — | `[{ id (mentorId), userId, name, email, avatar, title, company, accountStatus, domain, goals[], tags[], experience, about, linkedin, sessions, available, capacity, activeMentees, pendingRequests, menteeList[], careerPath[], rating, location }]`: every approved mentor, suspended ones included | read approved mentors | AllMentors |
| All mentees | `GET /admin/mentees` | — | `[{ id (studentId), userId, name, email, avatar, accountStatus, academicLevel, programme, careerGoal, skills[], status (active\|pending\|completed\|unmatched), mentor, progress, nextSession }]` | read students | AllMentees |
| Student profile | `GET /admin/students/:studentId` | — | student profile plus `accountStatus` | read `student` | StudentProfileModal |
| Suspend / reactivate | `PATCH /admin/users/:id/status` (`:id` = mentorId or studentId, depending on `role`) | `{ role: "mentor"\|"student", accountStatus: "active"\|"suspended" }` | `{ id, userId, role, name, accountStatus }` | update `users.account_status` | AllMentors, AllMentees |
| Concerns | `GET /admin/concerns` | — | `[{ id, type, reporterType, reporter, reportedUser, reportedRole, reportedOn, status, mentee, mentor, details, notes, timeline[] }]`, newest first | read `concern_report` | ConcernsView |
| Update concern | `PATCH /admin/concerns/:id` | `{ status?: "Open"\|"Under review"\|"Resolved", notes? ≤2000 }` | concern | update `concern_report.status`, `admin_notes` | ConcernsView |

**Rules**
- A mentor appears as a *pending application* once their profile is complete.
- Only pending applications can be decided; deciding again or reversing a decision gives 409. Only complete profiles can be approved. `changes_requested` is not supported (400).
- Without `status`, all applications are listed (the admin page filters by tab). `checklist` is derived from the profile.
- Concerns: `type` is the first line (or sentence) of `issue_summary`, and `timeline` is the submission plus the current status (the table has no title and no status history). Students and mentors create reports with `POST /reports`, which stores `"<reason>\n<details>"`: `type` is then the reason and `details` the description.

---

## Public and resources APIs

| API | Method & endpoint | Access | Response | Frontend |
|---|---|---|---|---|
| Resources | `GET /resources?category=` | student, mentor (no profile gate) | `[{ id, title, category, type, mins, thumb }]`. `category` empty or `All` returns everything. The list is fixed in `routes/public.py`; `thumb` is a frontend image key. | ResourcesView |
| Public stats | `GET /public/stats` | no login | `{ mentors, areas, sessions, feedback: null }` | not displayed yet |
| Featured mentors | `GET /public/mentors` | no login | up to 4 `{ id, name, avatar, title, company, tags[], available }` | LandingView |

---

## AI assistant APIs

The MentorConnect Guide (`backend/ai_assistant/`) answers "how do I…" questions from the app's own guides (RAG: bge-small embeddings in ChromaDB, answers by Qwen3 through Ollama). It only explains: it has no tools, never reads or changes app data, and the user's role comes from the token. Setup: [README.md](README.md#ai-guidance-assistant).

| API | Method & endpoint | Access | Request | Response | Frontend |
|---|---|---|---|---|---|
| Ask | `POST /ai/chat` | student, mentor, admin (no profile gate) | `{ message, conversationId?, page? }` | `{ conversationId, response, sources: [{ title, source }] }` | AiAssistant (floating button) |
| Clear conversation | `DELETE /ai/chat/:conversationId` | student, mentor, admin | – | `{ message: "Conversation cleared" }` (idempotent; only the user's own) | AiAssistant |
| Status | `GET /ai/status` | student, mentor, admin | – | `{ enabled, available }` | AiAssistant |

- `message`: 1–1000 characters (`AI_MAX_MESSAGE_CHARS`). Control characters and prompt delimiters are removed.
- `conversationId`: from an earlier answer, for follow-ups (`conversation_id` is accepted too). The server keeps the last `AI_HISTORY_TURNS` question/answer pairs in memory for `AI_CONVERSATION_TTL_MINUTES`. An unknown, expired or other user's id silently starts a new conversation.
- `page`: the frontend route name (for example `find-mentors`). It only adds context and is ignored if it is not one of the user's pages.
- `response` is light markdown: numbered steps and **bold** UI names.
- `sources` lists the guides used. It is empty for fixed answers: greetings, questions the guides don't cover ("I couldn't find anything about that…"), refused prompt-injection attempts, and answers replaced because they claimed to have done something.
- At most 20 messages per user per minute.

| Status | When |
|---|---|
| 400 | Empty, non-string or too long `message`; body is not a JSON object |
| 401 | Missing, invalid or expired token; suspended account |
| 429 | More than 20 messages in a minute |
| 500 | The knowledge base could not be built or searched |
| 502 | The model failed or timed out (`AI_REQUEST_TIMEOUT`) |
| 503 | `AI_ENABLED=false`, AI packages not installed, Ollama not reachable, or the model is not pulled |

Error messages are always the generic `{ "message": "..." }`; details only go to the server log.

---

## Live chat and read receipts

Chat changes are **pushed over Socket.IO** (see [`realtime.py`](realtime.py)). The frontend does not poll.

- **Connect:** `io("http://localhost:5000", { auth: { token }, transports: ["websocket"] })`. Students and mentors only.
- **On connect:** the user's waiting messages become delivered, and `unread` is pushed.

| Event | Direction | Data | Meaning |
|-------|-----------|------|---------|
| `message:new` | server → both people in the chat | `{ studentId, mentorId, message }` | A message was posted (including meeting and closing notes). The sender's own tabs get it too. |
| `message:status` | server → the sender | `{ studentId, mentorId, receipts: { "<id>": "delivered" \| "read" } }` | Ticks changed on messages they wrote. |
| `chat:state` | server → the other person | `{ studentId, mentorId }` | Meetings, session notes, action items or the mentorship's status changed. The page fetches the chat once. |
| `unread` | server → the user | `{ unread }` | Unread count for the Messages badge (sent on connect and whenever it changes). |
| `seen` | browser → server | `{ ids: [messageId], read: bool }` | The app received these incoming messages; `read: true` when the chat was on screen. |

How receipts are recorded:
- **Delivered:** connecting, a `seen` event, `GET /messages/unread`, the conversation list, or a chat request with `read=0` sets `delivered_at` on the caller's incoming messages.
- **Read:** opening a chat, `seen` with `read: true`, or an updates call with `read=1` sets `is_read` and `read_at` (and `delivered_at` if it was not set yet).
- Each change is pushed to the sender as `message:status`. The `receipts` map in the updates endpoints gives the same information on request.

The REST `.../updates` endpoints are only called once after a `chat:state` event or a reconnect, to fetch the changed state.

## Meeting reminder emails

There is no endpoint for this. The backend emails the student and the mentor of every booked meeting of an active mentorship:
- **a day before:** once the meeting is ≤24 h away,
- **an hour before:** once it is ≤1 h away and has not started.

Details:
- Users whose `emailReminders` is false, suspended accounts, and cancelled meetings get no email.
- Each reminder is sent once; this is tracked in `reminder_day_sent_at` and `reminder_hour_sent_at`.
- The server checks every minute; `flask --app app send-reminders` does a single check from cron.
- See [README.md](README.md#email-reminders) for the SMTP settings.

---

## Schema changes (`migrations.py`)

These are applied automatically at start-up, or with `flask --app app migrate`. Each one adds a nullable or defaulted column; no existing data is changed.

| Column | Why |
|---|---|
| `mentor.max_mentees` (default 3) | Capacity ("Maximum active mentees") |
| `mentor.reviewed_at` | Tells rejected mentors apart from pending ones |
| `mentoring_request.preferred_slot_id`, `preferred_date` | The slot the student picked; booked as the first session on acceptance |
| `mentoring_request.decline_reason` | Optional reason shown to the student |
| `message.sender` | Who sent each chat message |
| `session_summary.title` | Session title shown in the history |
| `mentorship.ended_by`, `mentorship.end_reason` | Who ended a mentorship early, and why |
| `users.email_reminders` (default true) | The Meeting reminders toggle in Settings |
| `mentorship_session_history.reminder_day_sent_at`, `reminder_hour_sent_at` | Each reminder email is sent once |
| `message.delivered_at`, `message.read_at` | Delivered (✓✓) and read (blue ✓✓) receipts |

## Frontend wiring

[`frontend/src/api/index.js`](../frontend/src/api/index.js) calls the backend directly for every API above, with no dummy data. Each function has a comment naming its endpoint.

- **Not collected anywhere** (returned as `null` and hidden in the UI): `rating`, `location`, `institute`, request `mode`.
- **Settings:** the "Email updates" and "New resources" toggles are not built yet. "Meeting reminders" is live.

---

## Endpoint index

| # | Method | Endpoint | Role |
|---|--------|----------|------|
| 1 | GET | `/health` | public |
| 2 | POST | `/auth/register` | public |
| 3 | POST | `/auth/login` | public |
| 4 | GET | `/auth/me` | any |
| 5 | GET | `/options` | student, mentor |
| 6 | PATCH | `/account` | student, mentor |
| 7 | PUT | `/account/password` | student, mentor |
| 8 | GET | `/messages/unread` | student, mentor |
| 9 | POST | `/account/photo` | any |
| 10 | DELETE | `/account/photo` | any |
| 11 | GET | `/uploads/avatars/:file` | public |
| 12 | GET | `/student/profile` | student |
| 13 | PUT | `/student/profile` | student |
| 14 | GET | `/mentors` | student |
| 15 | GET | `/mentors/:id` | student |
| 16 | GET | `/student/requests` | student |
| 17 | POST | `/student/requests` | student |
| 18 | PATCH | `/student/requests/:id/cancel` | student |
| 19 | GET | `/student/mentorship` | student |
| 20 | GET | `/student/mentorship/updates` | student |
| 21 | POST | `/student/mentorship/messages` | student |
| 22 | PATCH | `/student/mentorship` | student |
| 23 | POST | `/student/mentorship/meetings` | student |
| 24 | PATCH | `/student/mentorship/meetings/:id/cancel` | student |
| 25 | GET | `/student/my-mentors` | student |
| 26 | POST | `/student/mentorships/:id/end` | student |
| 27 | GET | `/mentor/profile` | mentor |
| 28 | PUT | `/mentor/profile` | mentor |
| 29 | GET | `/mentor/availability` | mentor |
| 30 | PUT | `/mentor/availability` | mentor |
| 31 | GET | `/mentor/dashboard` | approved mentor |
| 32 | GET | `/mentor/requests` | approved mentor |
| 33 | PATCH | `/mentor/requests/:id` | approved mentor |
| 34 | GET | `/mentor/students/:id` | approved mentor |
| 35 | GET | `/mentor/mentees` | approved mentor |
| 36 | POST | `/mentor/mentees/:id/end` | approved mentor |
| 37 | GET | `/mentor/conversations` | approved mentor |
| 38 | GET | `/mentor/conversations/:menteeId` | approved mentor |
| 39 | GET | `/mentor/conversations/:menteeId/updates` | approved mentor |
| 40 | POST | `/mentor/conversations/:menteeId/messages` | approved mentor |
| 41 | PATCH | `/mentor/meetings/:id` | approved mentor |
| 42 | PUT | `/mentor/meetings/:id/link` | approved mentor |
| 43 | GET | `/mentor/sessions` | approved mentor |
| 44 | PUT | `/mentor/sessions/:id` | approved mentor |
| 45 | POST | `/mentor/sessions` | approved mentor |
| 46 | GET | `/admin/mentor-applications` | admin |
| 47 | PATCH | `/admin/mentor-applications/:id` | admin |
| 48 | GET | `/admin/overview` | admin |
| 49 | GET | `/admin/participation` | admin |
| 50 | GET | `/admin/mentors-list` | admin |
| 51 | GET | `/admin/mentees` | admin |
| 52 | GET | `/admin/students/:studentId` | admin |
| 53 | PATCH | `/admin/users/:id/status` | admin |
| 54 | GET | `/admin/concerns` | admin |
| 55 | PATCH | `/admin/concerns/:id` | admin |
| 56 | GET | `/resources` | student, mentor |
| 57 | GET | `/public/stats` | public |
| 58 | GET | `/public/mentors` | public |
| 59 | POST | `/ai/chat` | student, mentor, admin |
| 60 | DELETE | `/ai/chat/:conversationId` | student, mentor, admin |
| 61 | GET | `/ai/status` | student, mentor, admin |
| 62 | GET | `/reports` | student, mentor |
| 63 | POST | `/reports` | student, mentor |
