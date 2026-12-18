// Suggested questions for the MentorConnect Guide: a few per role, plus one for the page the user
// is on (keyed by route name, see router/index.js).

const BY_ROLE = {
  student: ['How do I find a mentor?', 'How do I request a mentorship session?', 'Where can I see my sessions?', 'How do I cancel a mentorship request?'],
  mentor: ['How do I manage mentorship requests?', 'How do I update my availability?', 'Where can I see my upcoming sessions?', 'How do I record session notes?'],
  admin: ['How do I approve a mentor?', 'How do I manage users?', 'Where can I view administrative information?', 'How do I handle reported concerns?']
}

const PENDING_MENTOR = ['How do I get approved as a mentor?', 'How do I update my availability?', 'Which profile fields are required?']
const INCOMPLETE_PROFILE = { student: 'Which profile fields are required?', mentor: 'Which profile fields are required?' }

const BY_PAGE = {
  'student-home': 'What is the typical student journey?',
  'student-profile': 'Which profile fields are required?',
  'my-mentor': 'How do I end a mentorship?',
  'find-mentors': 'How do I send a mentorship request?',
  'mentor-detail': 'Why is the Request mentorship button disabled?',
  'send-request': 'What happens after I send a request?',
  'my-requests': 'How do I cancel a mentorship request?',
  messages: 'How do I request a meeting with my mentor?',
  'student-resources': 'How do I bookmark a resource?',
  'student-report': 'Who sees my report?',
  'student-settings': 'How do I turn off meeting reminders?',
  'mentor-home': 'How do I change my capacity?',
  'mentor-profile': 'How do I get approved as a mentor?',
  availability: 'How do I add more time slots?',
  'mentee-requests': 'How do I decline a request?',
  'my-mentees': 'How do I end a mentorship with a mentee?',
  'mentor-messages': 'How do I add a Google Meet link?',
  sessions: 'How do I assign action items?',
  'mentor-resources': 'How do I bookmark a resource?',
  'mentor-report': 'Who sees my report?',
  'mentor-settings': 'How do I turn off meeting reminders?',
  'admin-home': 'What does the Overview page show?',
  'mentor-approvals': "Why can't I approve a mentor application?",
  'mentor-review': 'How do I approve a mentor?',
  'all-mentors': 'How do I suspend a mentor?',
  'all-mentees': 'How do I reactivate a suspended account?',
  participation: 'What does Unmet needs show?',
  concerns: 'How do I resolve a report?'
}

/** The question suggested for this page, if any. */
export function pageSuggestion(pageName) {
  return BY_PAGE[pageName] || null
}

/** Up to four suggestions: the current page's first, then the role's (or what a new account needs). */
export function suggestionsFor({ role, pageName, needsProfile, needsApproval }) {
  let base = BY_ROLE[role] || []
  if (role === 'mentor' && needsApproval) base = PENDING_MENTOR
  const list = [needsProfile ? INCOMPLETE_PROFILE[role] : null, pageSuggestion(pageName), ...base]
  return [...new Set(list.filter(Boolean))].slice(0, 4)
}
