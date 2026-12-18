import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import DashboardLayout from '@/components/layout/DashboardLayout.vue'

const shared = [
  { path: 'resources', name: 'resources', component: () => import('@/views/shared/ResourcesView.vue'), meta: { title: 'Resources' } },
  { path: 'settings', name: 'settings', component: () => import('@/views/shared/SettingsView.vue'), meta: { title: 'Settings' } }
]

const routes = [
    { path: '/', name: 'landing', component: () => import('@/views/public/LandingView.vue') },
    { path: '/login', name: 'login', component: () => import('@/views/public/LoginView.vue'), meta: { guest: true } },
    { path: '/signup', name: 'signup', component: () => import('@/views/public/SignupView.vue'), meta: { guest: true } },

  // relevant paths for student dashboard
    {
    path: '/student',
    component: DashboardLayout,
    meta: { role: 'student', layout: 'student' },
    children: [
      { path: '', name: 'student-home', component: () => import('@/views/student/StudentHome.vue'), meta: { title: 'Home' } },
      { path: 'profile', name: 'student-profile', component: () => import('@/views/student/StudentProfile.vue'), meta: { title: 'My Profile' } },
      { path: 'my-mentor', name: 'my-mentor', component: () => import('@/views/student/MyMentor.vue'), meta: { title: 'My Mentor' } },
      { path: 'mentors', name: 'find-mentors', component: () => import('@/views/student/FindMentors.vue'), meta: { title: 'Find Mentors' } },
      { path: 'mentors/:id', name: 'mentor-detail', component: () => import('@/views/student/MentorDetail.vue'), meta: { title: 'Mentor' } },
      { path: 'mentors/:id/request', name: 'send-request', component: () => import('@/views/student/SendRequest.vue'), meta: { title: 'Send Request' } },
      { path: 'requests', name: 'my-requests', component: () => import('@/views/student/MyRequests.vue'), meta: { title: 'My Requests' } },
      { path: 'messages', name: 'messages', component: () => import('@/views/student/SessionView.vue'), meta: { title: 'Messages' } },
      { path: 'report', name: 'student-report', component: () => import('@/views/shared/ReportConcern.vue'), meta: { title: 'Report a Concern' } },
      ...shared.map((r) => ({ ...r, name: 'student-' + r.name }))
    ]
  },
  {
    path: '/mentor',
    component: DashboardLayout,
    meta: { role: 'mentor', layout: 'mentor' },
    children: [
      { path: '', name: 'mentor-home', component: () => import('@/views/mentor/MentorHome.vue'), meta: { title: 'Dashboard' } },
      { path: 'profile', name: 'mentor-profile', component: () => import('@/views/mentor/MentorProfile.vue'), meta: { title: 'My Profile' } },
      { path: 'availability', name: 'availability', component: () => import('@/views/mentor/AvailabilityView.vue'), meta: { title: 'Availability' } },
      { path: 'requests', name: 'mentee-requests', component: () => import('@/views/mentor/MenteeRequests.vue'), meta: { title: 'Mentee Requests' } },
      { path: 'mentees', name: 'my-mentees', component: () => import('@/views/mentor/MyMentees.vue'), meta: { title: 'My Mentees' } },
      { path: 'messages/:id?', name: 'mentor-messages', component: () => import('@/views/mentor/MentorMessages.vue'), meta: { title: 'Messages' } },
      { path: 'sessions', name: 'sessions', component: () => import('@/views/mentor/SessionsView.vue'), meta: { title: 'Sessions' } },
      { path: 'report', name: 'mentor-report', component: () => import('@/views/shared/ReportConcern.vue'), meta: { title: 'Report a Concern' } },
      ...shared.map((r) => ({ ...r, name: 'mentor-' + r.name }))
    ]
  },
  {
    path: '/admin',
    component: DashboardLayout,
    meta: { role: 'admin', layout: 'admin' },
    children: [
      { path: '', name: 'admin-home', component: () => import('@/views/admin/AdminOverview.vue'), meta: { title: 'Overview' } },
      { path: 'mentors', name: 'mentor-approvals', component: () => import('@/views/admin/MentorApprovals.vue'), meta: { title: 'Mentor Approvals' } },
      { path: 'mentors/:id', name: 'mentor-review', component: () => import('@/views/admin/MentorReview.vue'), meta: { title: 'Review Mentor' } },
      { path: 'all-mentors', name: 'all-mentors', component: () => import('@/views/admin/AllMentors.vue'), meta: { title: 'All Mentors' } },
      { path: 'all-mentees', name: 'all-mentees', component: () => import('@/views/admin/AllMentees.vue'), meta: { title: 'All Mentees' } },
      { path: 'participation', name: 'participation', component: () => import('@/views/admin/ParticipationView.vue'), meta: { title: 'Participation' } },
      { path: 'concerns', name: 'concerns', component: () => import('@/views/admin/ConcernsView.vue'), meta: { title: 'Reports' } },
      { path: 'settings', name: 'admin-settings', component: () => import('@/views/shared/SettingsView.vue'), meta: { title: 'Settings' } }
    ]
  },

    { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('@/views/NotFound.vue') }
    
]


const PENDING_MENTOR_PAGES = ['mentor-profile', 'availability', 'mentor-resources', 'mentor-settings']

const router = createRouter({
    history: createWebHistory(),
    routes,
    scrollBehavior(to, from, saved) {
      if (saved) return saved
      if (to.hash) return { el: to.hash, behavior: 'smooth', top: 80 }
      return { top: 0 }
    }
  })

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.verify()
  const role = to.meta.role
  if (role && !auth.isLoggedIn) return { name: 'login', query: { redirect: to.fullPath } }
  if (role && auth.role !== role) return auth.home
  // Profile completion is mandatory: only the profile page is reachable until it is complete.
  if (role && auth.needsProfile && to.path !== auth.profilePage) return auth.profilePage
  // Mentors awaiting approval (or rejected) only get their profile, availability, resources and settings.
  if (role === 'mentor' && auth.needsApproval && !PENDING_MENTOR_PAGES.includes(to.name)) return auth.profilePage
  if (to.meta.guest && auth.isLoggedIn) return auth.home
})

router.afterEach((to) => {
  document.title = to.meta.title ? `${to.meta.title} · MentorConnect` : 'MentorConnect'
})

export default router
