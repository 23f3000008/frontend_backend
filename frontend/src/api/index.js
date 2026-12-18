// All API calls used by the app, with the backend endpoint of each one.
import { http } from './client'
import resCareer from '@/assets/img/res-career.jpg'
import resResume from '@/assets/img/res-resume.jpg'
import resHigher from '@/assets/img/res-higher.jpg'
import resStartup from '@/assets/img/res-startup.jpg'

const fail = (msg) => { throw new Error(msg) }

// The backend names a resource's image; the files are bundled with the frontend.
const THUMBS = { career: resCareer, resume: resResume, higher: resHigher, startup: resStartup }


/* ---------------- Auth (backend/routes/auth.py) ---------------- */
export const authApi = {
  // POST /auth/login  { email, password, remember } -> { token, user }
  login: (data) => http({ url: '/auth/login', method: 'POST', data }),

  // POST /auth/register  { name, email, password, role: 'student' | 'mentor' } -> { token, user }
  register: (data) => http({ url: '/auth/register', method: 'POST', data }),

  // GET /auth/me -> { user }
  me: () => http({ url: '/auth/me' })
}


/* ---------------- Account & form options, students and mentors (backend/routes/account.py) ---------------- */
export const accountApi = {
  // GET /options -> { careerGoals: [{ name, description }], skills: [name], academicLevels: [name] }
  getOptions: () => http({ url: '/options' }),

  // PATCH /account  { name?, emailReminders? } -> { user }   (the email address cannot be changed)
  update: (data) => http({ url: '/account', method: 'PATCH', data }),

  // POST /account/photo  multipart { photo } -> { user }   (every role; PNG/JPG/GIF/WebP, max 2 MB)
  uploadPhoto: (file) => {
    const data = new FormData()
    data.append('photo', file)
    return http({ url: '/account/photo', method: 'POST', data })
  },

  // DELETE /account/photo -> { user }
  removePhoto: () => http({ url: '/account/photo', method: 'DELETE' }),

  // GET /messages/unread -> { unread }   (students and mentors; also marks their incoming messages delivered)
  getUnread: () => http({ url: '/messages/unread' }),

  // PUT /account/password  { currentPassword, newPassword } -> { message }
  changePassword: (currentPassword, newPassword) =>
    http({ url: '/account/password', method: 'PUT', data: { currentPassword, newPassword } })
}


/* ---------------- Shared (backend/routes/public.py) ---------------- */
export const commonApi = {
  // GET /resources?category=
  getResources: async (params = {}) =>
    (await http({ url: '/resources', params })).map((r) => ({ ...r, thumb: THUMBS[r.thumb] })),

  // GET /public/stats -> { mentors, areas, sessions, feedback }
  getPublicStats: () => http({ url: '/public/stats' }),

  // GET /public/mentors (featured mentors on landing page)
  getFeaturedMentors: () => http({ url: '/public/mentors' })
}


/* ---------------- Student (backend/routes/student.py) ---------------- */
export const studentApi = {
  // GET /student/profile
  getProfile: () => http({ url: '/student/profile' }),

  // PUT /student/profile  { academicLevel, programme, dualDegree, bio, careerGoal, linkedin, skills }
  //   -> updated profile incl. { profileCompletion, profileComplete }
  updateProfile: (data) => http({ url: '/student/profile', method: 'PUT', data }),

  // GET /mentors?q=&domain=&availability=&sort=&goal=   (approved mentors only)
  getMentors: (params = {}) => http({ url: '/mentors', params }),

  // GET /mentors/:id
  getMentor: (id) => http({ url: `/mentors/${id}` }),

  // GET /student/requests
  getRequests: () => http({ url: '/student/requests' }),

  // POST /student/requests  { mentorId, goal, message, slot }
  sendRequest: (data) => http({ url: '/student/requests', method: 'POST', data }),

  // PATCH /student/requests/:id/cancel
  cancelRequest: (id) => http({ url: `/student/requests/${id}/cancel`, method: 'PATCH' }),

  // GET /student/mentorship?id=&read= -> a mentorship chat (mentor, session, chat, action items) or null
  //   no id: the active one, else the latest ended one. { status, canMessage, endDate, endedBy, endReason, conversations }
  //   Marks the mentor's messages read, unless read is 0 (pages that only peek at the mentorship).
  getMentorship: (id, { read = true } = {}) =>
    http({ url: '/student/mentorship', params: { ...(id ? { id } : {}), ...(read ? {} : { read: 0 }) } }),

  // GET /student/mentorship/updates?id=&after=&read=1 -> { messages (new), receipts: { id: status }, state } | null
  //   polled while the chat is open; read=1 when the chat is on screen
  getMentorshipUpdates: (id, after, read) =>
    http({ url: '/student/mentorship/updates', params: { id, after, ...(read ? { read: 1 } : {}) } }),

  // POST /student/mentorship/messages  { text, mentorshipId? }   (409 once the mentorship has ended)
  sendMessage: (text, mentorshipId) =>
    http({ url: '/student/mentorship/messages', method: 'POST', data: { text, ...(mentorshipId ? { mentorshipId } : {}) } }),

  // PATCH /student/mentorship  { actionItems: [{ id, done }] } | { completed: true, sessionId }   (only after the session's end time)
  updateMentorship: (data) => http({ url: '/student/mentorship', method: 'PATCH', data }),

  // GET /student/my-mentors -> { active: [...], past: [...] }
  //   each: { mentorshipId, status, mentor{card}, goal, startDate, endDate, sessionsCompleted, nextMeeting, pendingMeetingRequests }
  getMyMentors: () => http({ url: '/student/my-mentors' }),

  // POST /student/mentorships/:id/end  { reason? } -> { active, past }   (cancels upcoming meetings of that mentorship)
  endMentorship: (id, reason = '') => http({ url: `/student/mentorships/${id}/end`, method: 'POST', data: { reason } }),

  // POST /student/mentorship/meetings  { slot } -> mentorship   (ask the current mentor for another meeting)
  requestMeeting: (slot, mentorshipId) =>
    http({ url: '/student/mentorship/meetings', method: 'POST', data: { slot, ...(mentorshipId ? { mentorshipId } : {}) } }),

  // PATCH /student/mentorship/meetings/:id/cancel -> mentorship   (withdraw a pending meeting request)
  cancelMeeting: (id) => http({ url: `/student/mentorship/meetings/${id}/cancel`, method: 'PATCH' })
}


/* ---------------- Mentor (backend/routes/mentor.py) ---------------- */
export const mentorApi = {
  // GET /mentor/dashboard   (approved mentors)
  getDashboard: () => http({ url: '/mentor/dashboard' }),

  // GET /mentor/profile
  getProfile: () => http({ url: '/mentor/profile' }),

  // PUT /mentor/profile  { name, workRole, company, workJoiningYear, bio, linkedin, skills, mentoringArea,
  //                       careerPath: [{ title, organization, startYear, endYear }] }
  //   -> updated profile incl. { profileCompletion, profileComplete, approvalStatus }
  updateProfile: (data) => http({ url: '/mentor/profile', method: 'PUT', data }),

  // GET /mentor/availability
  getAvailability: () => http({ url: '/mentor/availability' }),

  // PUT /mentor/availability  { available, maxMentees, timezone, schedule }
  updateAvailability: (data) => http({ url: '/mentor/availability', method: 'PUT', data }),

  // GET /mentor/requests
  getRequests: () => http({ url: '/mentor/requests' }),

  // GET /mentor/students/:id  (profile of a student who sent a request / is a mentee)
  getStudentProfile: (id) => http({ url: `/mentor/students/${id}` }),

  // PATCH /mentor/requests/:id  { status: 'accepted' | 'declined', reason }
  respond: (id, status, reason = '') => http({ url: `/mentor/requests/${id}`, method: 'PATCH', data: { status, reason } }),

  // GET /mentor/mentees -> { list, capacity }
  getMentees: () => http({ url: '/mentor/mentees' }),

  // POST /mentor/mentees/:id/end  { reason? } -> { list, capacity }   (:id = mentorship id; cancels upcoming meetings)
  endMentee: (id, reason = '') => http({ url: `/mentor/mentees/${id}/end`, method: 'POST', data: { reason } }),

  // GET /mentor/conversations -> [{ mentee, lastMessage, unread }]   (active first, then ended: mentee.status / canMessage)
  getConversations: () => http({ url: '/mentor/conversations' }),

  // GET /mentor/conversations/:menteeId -> { mentee, messages }
  getConversation: (menteeId) => http({ url: `/mentor/conversations/${menteeId}` }),

  // GET /mentor/conversations/:menteeId/updates?after=&read=1 -> { messages (new), receipts: { id: status }, mentee }
  //   polled while the chat is open; read=1 when the chat is on screen
  getConversationUpdates: (menteeId, after, read) =>
    http({ url: `/mentor/conversations/${menteeId}/updates`, params: { after, ...(read ? { read: 1 } : {}) } }),

  // POST /mentor/conversations/:menteeId/messages  { text }
  sendMessage: (menteeId, text) => http({ url: `/mentor/conversations/${menteeId}/messages`, method: 'POST', data: { text } }),

  // GET /mentor/sessions -> { list, mentees, menteeOptions: [{ id, name }] }
  //   list items: { id, menteeId, date, isoDate, time, upcoming, status, title, summary, actionItems }
  getSessions: () => http({ url: '/mentor/sessions' }),

  // PUT /mentor/sessions/:id  { title, summary, actionItems: [{ text, done }] }  (new items; existing ones are kept)
  updateSession: (id, data) => http({ url: `/mentor/sessions/${id}`, method: 'PUT', data }),

  // PATCH /mentor/meetings/:id  { status: 'accepted' | 'declined', link?, reason? } -> { mentee, messages }
  // PUT /mentor/meetings/:id/link  { link: url | null } -> { mentee, messages }   (booked meetings that have not ended)
  setMeetingLink: (id, link) => http({ url: `/mentor/meetings/${id}/link`, method: 'PUT', data: { link } }),

  respondMeeting: (id, status, extra = {}) => http({ url: `/mentor/meetings/${id}`, method: 'PATCH', data: { status, ...extra } }),

  // POST /mentor/sessions  { menteeId, date, title, summary, actionItems: [{ text, done }] }
  recordSession: (data) => http({ url: '/mentor/sessions', method: 'POST', data })
}


/* ---------------- Reporting a concern: students and mentors (backend/routes/reports.py) ---------------- */
export const reportsApi = {
  // GET /reports -> { reasons: [text], reportable: [{ mentorshipId, name, avatar, role, status, startDate, endDate }],
  //                   reports: [{ id, reason, details, reportedUser, reportedRole, mentorshipId, reportedOn, status }] }
  //   a student can report their mentors, a mentor their mentees (current or past mentorships)
  get: () => http({ url: '/reports' }),

  // POST /reports  { mentorshipId, reason, details } -> report   (409 if an open report about that person exists)
  create: (data) => http({ url: '/reports', method: 'POST', data })
}


/* ---------------- AI guidance assistant (backend/ai_assistant/routes.py) ---------------- */
export const aiApi = {
  // POST /ai/chat  { message, conversationId?, page? } -> { conversationId, response, sources: [{ title, source }] }
  //   page = current route name (context only); the role always comes from the token
  chat: (message, conversationId, page) =>
    http({ url: '/ai/chat', method: 'POST', data: { message, ...(conversationId ? { conversationId } : {}), ...(page ? { page } : {}) } }),

  // DELETE /ai/chat/:conversationId -> { message }
  clear: (conversationId) => http({ url: `/ai/chat/${encodeURIComponent(conversationId)}`, method: 'DELETE' }),

  // GET /ai/status -> { enabled, available }
  status: () => http({ url: '/ai/status' })
}


/* ---------------- Admin (backend/routes/admin.py) ---------------- */
export const adminApi = {
  // GET /admin/mentor-applications?status=   (all applications when status is empty)
  getApplications: (status) => http({ url: '/admin/mentor-applications', params: { status } }),

  // The backend has no single-application endpoint: the list carries the full details.
  getApplication: async (id) =>
    (await http({ url: '/admin/mentor-applications' })).find((a) => String(a.id) === String(id)) || fail('Application not found'),

  // PATCH /admin/mentor-applications/:id  { status: 'approved' | 'rejected' }
  decideApplication: (id, status) => http({ url: `/admin/mentor-applications/${id}`, method: 'PATCH', data: { status } }),

  // GET /admin/mentors-list   (approved mentors with their current load)
  getAllMentors: () => http({ url: '/admin/mentors-list' }),

  // GET /admin/mentees   (all students with mentorship status)
  getAllMentees: () => http({ url: '/admin/mentees' }),

  // GET /admin/students/:id
  getStudentProfile: (id) => http({ url: `/admin/students/${id}` }),

  // PATCH /admin/users/:id/status  { role: 'mentor' | 'student', accountStatus: 'active' | 'suspended' }
  //   :id is the mentor id / student id from the two lists above
  setAccountStatus: (id, role, accountStatus) =>
    http({ url: `/admin/users/${id}/status`, method: 'PATCH', data: { role, accountStatus } }),

  // GET /admin/overview -> { stats, deltas, requestStatus, trend, directory, insight }
  getOverview: () => http({ url: '/admin/overview' }),

  // GET /admin/participation
  getParticipation: () => http({ url: '/admin/participation' }),

  // GET /admin/concerns
  getConcerns: () => http({ url: '/admin/concerns' }),

  // PATCH /admin/concerns/:id  { status, notes }
  updateConcern: (id, data) => http({ url: `/admin/concerns/${id}`, method: 'PATCH', data })
}
