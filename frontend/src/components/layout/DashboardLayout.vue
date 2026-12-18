<template>
  <div class="shell" :class="[`is-${layout}`, { open: menuOpen }]">
    <!-- Sidebar -->
    <aside class="sidebar">
      <div class="side-top">
        <AppLogo :to="auth.home" :light="isAdmin" />
        <button class="btn btn-ghost btn-icon btn-sm close-btn" aria-label="Close menu" @click="menuOpen = false"><X /></button>
      </div>
      <span class="role-pill">{{ roleLabel }}</span>

      <nav class="nav">
        <RouterLink
          v-for="item in nav"
          :key="item.to"
          :to="item.to"
          class="nav-item"
          :class="{ active: isActive(item) }"
          @click="menuOpen = false"
        >
          <component :is="item.icon" />
          <span>{{ item.label }}</span>
          <span v-if="item.to.endsWith('/messages') && unreadCount" class="nav-badge" :aria-label="`${unreadCount} unread messages`">{{ unreadCount > 99 ? '99+' : unreadCount }}</span>
        </RouterLink>
      </nav>

      <div class="side-bottom">
        <div v-if="!isAdmin" class="side-quote">
          <Sparkles />
          <p>“Share your journey.<br />Create brighter futures.”</p>
        </div>
        <RouterLink :to="`/${layout}/settings`" class="nav-item" :class="{ active: route.path.endsWith('/settings') }" @click="menuOpen = false"><Settings /><span>Settings</span></RouterLink>
        <button class="nav-item" @click="logout"><LogOut /><span>Log out</span></button>
      </div>
    </aside>
    <div class="scrim" @click="menuOpen = false" />

    <!-- Main -->
    <div class="main">
      <header class="topbar">
        <button class="btn btn-ghost btn-icon menu-btn" aria-label="Open menu" @click="menuOpen = true"><Menu /></button>
        <form v-if="layout === 'student'" class="input-icon search" @submit.prevent="search">
          <Search />
          <input v-model="q" class="input" placeholder="Search mentors, skills or careers..." />
        </form>
        <h3 v-else class="top-title">{{ route.meta.title }}</h3>

        <div class="top-actions">
          <div class="dropdown" v-click-outside="() => (userOpen = false)">
            <button class="user-btn" @click="userOpen = !userOpen">
              <UiAvatar :src="auth.user?.avatar" :name="auth.user?.name" :size="34" />
              <div class="user-meta">
                <b>{{ auth.user?.name }}</b>
                <span>{{ roleLabel }}</span>
              </div>
              <ChevronDown class="chev" />
            </button>
            <Transition name="drop">
              <div v-if="userOpen" class="menu">
                <RouterLink v-if="!isAdmin" :to="`/${layout}/profile`" class="menu-item" @click="userOpen = false"><User /> My profile</RouterLink>
                <RouterLink :to="`/${layout}/settings`" class="menu-item" @click="userOpen = false"><Settings /> Settings</RouterLink>
                <button class="menu-item danger" @click="logout"><LogOut /> Log out</button>
              </div>
            </Transition>
          </div>
        </div>
      </header>

      <main class="content">
        <RouterView v-slot="{ Component, route: r }">
          <Transition name="page" mode="out-in">
            <component :is="Component" :key="r.path" />
          </Transition>
        </RouterView>
      </main>
    </div>

    <!-- AI guidance assistant: floating button on every dashboard page -->
    <AiAssistant />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  House, User, Search, Inbox, MessageSquare, BookOpen, Settings, LogOut, Menu, X, ChevronDown, Sparkles,
  LayoutDashboard, CalendarDays, Users, NotebookPen, UserCheck, ChartBar, Flag, Briefcase, GraduationCap,
  HeartHandshake
} from '@lucide/vue'
import AppLogo from './AppLogo.vue'
import UiAvatar from '@/components/ui/UiAvatar.vue'
import AiAssistant from '@/components/assistant/AiAssistant.vue'
import { useAuthStore } from '@/stores/auth'
import { connectLive, unreadCount } from '@/composables/useLiveChat'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

// Live chat connection (students and mentors): the backend pushes new messages, ticks and the unread
// count for the "Messages" badge, so nothing is polled. Connecting also marks waiting messages delivered.
watch(() => [auth.token, auth.user?.role], ([token, role]) => connectLive(token, role), { immediate: true })

const layout = computed(() => route.meta.layout)
const isAdmin = computed(() => layout.value === 'admin')
const roleLabel = computed(() => ({ student: 'Student', mentor: 'Mentor', admin: 'Programme Admin' })[layout.value])

const NAV = {
  student: [
    { to: '/student', label: 'Home', icon: House, exact: true },
    { to: '/student/profile', label: 'My Profile', icon: User },
    { to: '/student/my-mentor', label: 'My Mentor', icon: HeartHandshake },
    { to: '/student/mentors', label: 'Find Mentors', icon: Search },
    { to: '/student/requests', label: 'My Requests', icon: Inbox },
    { to: '/student/messages', label: 'Messages', icon: MessageSquare },
    { to: '/student/resources', label: 'Resources', icon: BookOpen },
    { to: '/student/report', label: 'Report a Concern', icon: Flag }
  ],
  mentor: [
    { to: '/mentor', label: 'Dashboard', icon: LayoutDashboard, exact: true },
    { to: '/mentor/profile', label: 'My Profile', icon: User },
    { to: '/mentor/availability', label: 'Availability', icon: CalendarDays },
    { to: '/mentor/requests', label: 'Mentee Requests', icon: Inbox },
    { to: '/mentor/mentees', label: 'My Mentees', icon: Users },
    { to: '/mentor/messages', label: 'Messages', icon: MessageSquare },
    { to: '/mentor/sessions', label: 'Sessions', icon: NotebookPen },
    { to: '/mentor/resources', label: 'Resources', icon: BookOpen },
    { to: '/mentor/report', label: 'Report a Concern', icon: Flag }
  ],
  admin: [
    { to: '/admin', label: 'Overview', icon: LayoutDashboard, exact: true },
    { to: '/admin/mentors', label: 'Mentor Approvals', icon: UserCheck },
    { to: '/admin/all-mentors', label: 'All Mentors', icon: Briefcase },
    { to: '/admin/all-mentees', label: 'All Mentees', icon: GraduationCap },
    { to: '/admin/participation', label: 'Participation', icon: ChartBar },
    { to: '/admin/concerns', label: 'Reports', icon: Flag }
  ]
}
// Mentors awaiting admin approval only see the pages they can use (see router PENDING_MENTOR_PAGES)
const PENDING_MENTOR_NAV = ['/mentor/profile', '/mentor/availability', '/mentor/resources']
const nav = computed(() => {
  const items = NAV[layout.value] || []
  return layout.value === 'mentor' && auth.needsApproval ? items.filter((i) => PENDING_MENTOR_NAV.includes(i.to)) : items
})
const isActive = (item) => (item.exact ? route.path === item.to : route.path.startsWith(item.to))

const menuOpen = ref(false)
const userOpen = ref(false)
const q = ref('')

function search() {
  router.push({ path: '/student/mentors', query: q.value ? { q: q.value } : {} })
}
watch(() => route.query.q, (v) => (q.value = v || ''), { immediate: true })

function logout() {
  auth.logout() // also closes the live connection and clears the badge
  router.push('/login')
}

// close dropdowns when clicking outside
const vClickOutside = {
  mounted(el, binding) {
    el._out = (e) => { if (!el.contains(e.target)) binding.value() }
    document.addEventListener('click', el._out)
  },
  unmounted(el) { document.removeEventListener('click', el._out) }
}
</script>

<style scoped>
.shell { display: flex; min-height: 100vh; }

/* ---- sidebar ---- */
.sidebar {
  position: sticky; top: 0; height: 100vh; width: 248px; flex-shrink: 0;
  display: flex; flex-direction: column; padding: 18px 14px;
  background: var(--surface); border-right: 1px solid var(--border);
  z-index: 40;
}
.side-top { display: flex; align-items: center; justify-content: space-between; padding: 2px 8px; }
.close-btn { display: none; }
.role-pill { align-self: flex-start; margin: 14px 8px 10px; font-size: 11px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }
.nav { display: flex; flex-direction: column; gap: 2px; }
.nav-item {
  position: relative; display: flex; align-items: center; gap: 12px;
  height: 40px; padding: 0 12px; border-radius: 10px; border: 0; background: none; width: 100%;
  font-size: 13.5px; font-weight: 600; color: var(--text-2); text-align: left;
  transition: background 0.2s, color 0.2s;
}
.nav-item svg { width: 18px; height: 18px; flex-shrink: 0; transition: transform 0.3s var(--ease); }
.nav-item:hover { background: var(--surface-2); color: var(--text); }
.nav-item:hover svg { transform: translateX(2px); }
.nav-item.active { background: var(--primary-50); color: var(--primary-text); }
.nav-item.active svg { color: var(--primary); }
.nav-item.active::before { content: ''; position: absolute; left: -14px; top: 9px; bottom: 9px; width: 3px; border-radius: 0 3px 3px 0; background: var(--primary); animation: pop 0.3s var(--ease); }
.side-bottom { margin-top: auto; display: flex; flex-direction: column; gap: 2px; }
.side-quote { margin-bottom: 10px; padding: 14px; border-radius: 12px; background: linear-gradient(135deg, var(--primary-50), #fdf9f1); font-size: 12.5px; font-weight: 600; color: var(--text-2); }
.side-quote svg { width: 18px; height: 18px; color: var(--primary); margin-bottom: 6px; }

/* admin = dark sidebar */
.is-admin .sidebar { background: linear-gradient(180deg, var(--navy), var(--navy-2)); border-right: 0; }
.is-admin .role-pill { color: #c9bda5; }
.is-admin .nav-item { color: #e6dccb; }
.is-admin .nav-item:hover { background: rgba(255, 255, 255, 0.07); color: #fff; }
.is-admin .nav-item.active { background: rgba(var(--primary-rgb), 0.18); color: #fff; }
.is-admin .nav-item.active svg { color: var(--primary); }
.is-admin .nav-item.active::before { background: var(--primary); }
.is-admin .close-btn { color: #fff; }

/* ---- main ---- */
.main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.topbar {
  position: sticky; top: 0; z-index: 30;
  display: flex; align-items: center; gap: 12px;
  height: 64px; padding: 0 28px;
  background: rgba(250, 246, 239, 0.85); backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--border);
}
.menu-btn { display: none; }
.search { width: 100%; max-width: 380px; }
.search .input { background: var(--surface); }
.top-title { font-size: 1rem; }
.top-actions { margin-left: auto; display: flex; align-items: center; gap: 8px; }
.user-btn { display: flex; align-items: center; gap: 10px; border: 0; background: none; padding: 4px 6px; border-radius: 12px; transition: background 0.2s; }
.user-btn:hover { background: var(--surface-2); }
.user-meta { display: flex; flex-direction: column; text-align: left; line-height: 1.25; }
.user-meta b { font-size: 13px; }
.user-meta span { font-size: 11.5px; color: var(--muted); }
.chev { width: 16px; height: 16px; color: var(--muted); }

.dropdown { position: relative; }
.menu {
  position: absolute; right: 0; top: calc(100% + 8px); min-width: 200px;
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px; box-shadow: var(--shadow-lg);
  padding: 6px; z-index: 50;
}
.menu-item { display: flex; align-items: center; gap: 10px; width: 100%; padding: 9px 10px; border-radius: 8px; border: 0; background: none; color: var(--text-2); font-size: 13.5px; font-weight: 550; }
.menu-item svg { width: 16px; height: 16px; }
.menu-item:hover { background: var(--surface-2); }
.menu-item.danger { color: var(--danger); }

.content { padding: 28px; max-width: 1320px; width: 100%; }
.scrim { display: none; }

@media (max-width: 960px) {
  .sidebar { position: fixed; left: 0; top: 0; transform: translateX(-100%); transition: transform 0.35s var(--ease); box-shadow: var(--shadow-lg); }
  .open .sidebar { transform: none; }
  .scrim { display: block; position: fixed; inset: 0; background: rgba(46, 42, 34, 0.4); z-index: 35; opacity: 0; pointer-events: none; transition: opacity 0.3s; }
  .open .scrim { opacity: 1; pointer-events: auto; }
  .close-btn, .menu-btn { display: inline-flex; }
  .topbar { padding: 0 16px; }
  .content { padding: 20px 16px; }
  .user-meta, .chev { display: none; }
}
.nav-badge { margin-left: auto; min-width: 20px; height: 20px; padding: 0 6px; border-radius: 10px; background: var(--primary); color: #fff; font-size: 11px; font-weight: 700; display: grid; place-items: center; line-height: 1; }
</style>
