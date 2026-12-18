<template>
  <div>
    <div class="page-head">
      <div>
        <h1>My Mentor</h1>
        <p>Your current mentor and past mentorships.</p>
      </div>
    </div>

    <div v-if="loading" class="stack"><div class="skeleton" style="height: 280px" /><div class="skeleton" style="height: 90px" /></div>

    <template v-else>
      <div v-if="!data.active.length" class="card">
        <EmptyState :icon="HeartHandshake" title="You don't have a mentor yet" text="Find a mentor that matches your goals and send a mentorship request.">
          <RouterLink to="/student/mentors" class="btn btn-primary btn-sm">Find mentors</RouterLink>
        </EmptyState>
      </div>

      <div class="stack">
        <section v-for="e in data.active" :key="e.mentorshipId" class="card mentor fade-up">
          <div class="head">
            <UiAvatar :src="e.mentor.avatar" :name="e.mentor.name" :size="88" />
            <div class="grow min0">
              <div class="flex items-center gap-2 wrap">
                <h2>{{ e.mentor.name }}</h2>
                <span class="badge badge-primary">Your mentor</span>
              </div>
              <p class="muted">{{ [e.mentor.title, e.mentor.company].filter(Boolean).join(' at ') }}</p>
              <div v-if="e.mentor.tags.length" class="flex wrap gap-1 mt-2">
                <span v-for="t in e.mentor.tags" :key="t" class="tag">{{ t }}</span>
              </div>
              <a v-if="safeLink(e.mentor.linkedin)" :href="safeLink(e.mentor.linkedin)" target="_blank" rel="noopener noreferrer" class="link-btn small mt-2">LinkedIn profile <ExternalLink /></a>
            </div>
          </div>

          <p v-if="e.mentor.about" class="about mt-3">{{ e.mentor.about }}</p>

          <div class="facts mt-4">
            <div><span class="lbl"><CalendarCheck /> Mentoring since</span><p>{{ e.startDate }}</p></div>
            <div><span class="lbl"><Target /> Goal</span><p>{{ e.goal || '—' }}</p></div>
            <div><span class="lbl"><NotebookPen /> Sessions completed</span><p>{{ e.sessionsCompleted }}</p></div>
            <div>
              <span class="lbl"><CalendarDays /> Next meeting</span>
              <p>{{ e.nextMeeting ? `${e.nextMeeting.date} · ${e.nextMeeting.time}` : 'Not scheduled' }}</p>
              <p v-if="e.pendingMeetingRequests" class="tiny muted">Meeting request waiting for {{ firstName(e) }}</p>
            </div>
          </div>

          <div class="actions mt-4">
            <RouterLink :to="{ path: '/student/messages', query: { mentorship: e.mentorshipId } }" class="btn btn-primary btn-sm"><MessageSquare /> Open chat</RouterLink>
            <RouterLink :to="`/student/mentors/${e.mentor.id}`" class="btn btn-outline btn-sm">View profile</RouterLink>
            <span class="grow" />
            <RouterLink :to="{ path: '/student/report', query: { mentorship: e.mentorshipId } }" class="btn btn-ghost btn-sm" :title="`Report ${e.mentor.name} to the administrator`"><Flag /> Report</RouterLink>
            <button type="button" class="btn btn-danger-outline btn-sm" @click="askEnd(e)"><UserX /> End mentorship</button>
          </div>
        </section>

        <section v-if="data.past.length" class="card">
          <div class="card-head"><h3>Past mentorships</h3><span class="small muted">{{ data.past.length }}</span></div>
          <div class="stack-sm">
            <div v-for="e in data.past" :key="e.mentorshipId" class="past">
              <UiAvatar :src="e.mentor.avatar" :name="e.mentor.name" :size="40" />
              <div class="grow min0">
                <b class="small">{{ e.mentor.name }}</b>
                <p class="tiny muted truncate">{{ e.startDate }} – {{ e.endDate || '—' }} · {{ e.sessionsCompleted }} session{{ e.sessionsCompleted === 1 ? '' : 's' }}{{ e.goal ? ` · ${e.goal}` : '' }}</p>
                <p v-if="e.endedBy" class="tiny muted">
                  {{ e.endedBy === 'mentor' ? `Ended by ${firstName(e)}` : 'Ended by you' }}<template v-if="e.endReason">: “{{ e.endReason }}”</template>
                </p>
              </div>
              <StatusBadge :status="e.status" />
              <RouterLink :to="{ path: '/student/messages', query: { mentorship: e.mentorshipId } }" class="btn btn-ghost btn-sm" :title="`Read your chat with ${e.mentor.name}`"><MessageSquare /> View chat</RouterLink>
              <RouterLink :to="{ path: '/student/report', query: { mentorship: e.mentorshipId } }" class="btn btn-ghost btn-sm" :title="`Report ${e.mentor.name} to the administrator`"><Flag /> Report</RouterLink>
            </div>
          </div>
        </section>
      </div>
    </template>

    <UiModal v-model="confirmOpen" :title="`End mentorship with ${ending?.mentor.name || ''}?`">
      <div v-if="ending" class="stack-sm">
        <p class="small">This will:</p>
        <ul class="small consequences">
          <li>end your mentorship with {{ firstName(ending) }} and close messaging (your chat stays readable),</li>
          <li v-if="ending.nextMeeting || ending.pendingMeetingRequests">cancel your upcoming meetings and meeting requests,</li>
          <li>free your place so you can request another mentor.</li>
        </ul>
        <p class="tiny muted">Completed sessions and action items stay in your history. This cannot be undone. To work with {{ firstName(ending) }} again you would send a new mentorship request.</p>
        <div class="field mt-2">
          <label class="label" for="end-reason">Reason <span class="muted">(optional, shared with {{ firstName(ending) }})</span></label>
          <textarea id="end-reason" v-model="reason" class="textarea" rows="3" maxlength="300" placeholder="e.g. I reached my goal, thank you!" />
          <span class="tiny muted" style="text-align: right">{{ reason.length }}/300</span>
        </div>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" :disabled="endBusy" @click="confirmOpen = false">Keep mentorship</button>
        <button type="button" class="btn btn-danger" :disabled="endBusy" @click="endMentorship">
          <span v-if="endBusy" class="spinner" /><template v-else>End mentorship</template>
        </button>
      </template>
    </UiModal>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { HeartHandshake, CalendarCheck, CalendarDays, Target, NotebookPen, MessageSquare, UserX, ExternalLink, Flag } from '@lucide/vue'
import UiAvatar from '@/components/ui/UiAvatar.vue'
import UiModal from '@/components/ui/UiModal.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { studentApi } from '@/api'
import { safeLink } from '@/composables/useMeetingJoin'
import { useToast } from '@/composables/useToast'

const toast = useToast()
const data = ref({ active: [], past: [] })
const loading = ref(true)
const confirmOpen = ref(false)
const ending = ref(null)
const reason = ref('')
const endBusy = ref(false)

const firstName = (e) => e.mentor.name.split(' ')[0]

onMounted(async () => {
  try {
    data.value = await studentApi.getMyMentors()
  } catch (e) {
    toast.error(e.message)
  } finally {
    loading.value = false
  }
})

function askEnd(e) {
  ending.value = e
  reason.value = ''
  confirmOpen.value = true
}

async function endMentorship() {
  const e = ending.value
  if (!e) return
  endBusy.value = true
  try {
    data.value = await studentApi.endMentorship(e.mentorshipId, reason.value.trim())
    confirmOpen.value = false
    toast.success(`Your mentorship with ${e.mentor.name} has ended`)
  } catch (err) {
    toast.error(err.message)
    if (err.status === 404 || err.status === 409) {
      // already ended elsewhere (another tab): refresh
      confirmOpen.value = false
      data.value = await studentApi.getMyMentors().catch(() => data.value)
    }
  } finally {
    endBusy.value = false
  }
}
</script>

<style scoped>
.head { display: flex; gap: 20px; align-items: flex-start; }
.min0 { min-width: 0; }
.about { color: var(--text-2); font-size: 14px; }
.facts { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; padding: 14px; border-radius: 12px; background: var(--surface-2); }
.lbl { display: flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 650; color: var(--muted); }
.lbl svg { width: 13px; height: 13px; color: var(--primary); }
.facts p { font-size: 13px; margin-top: 4px; color: var(--text-2); }
.actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.past { display: flex; align-items: center; gap: 12px; padding: 10px; border: 1px solid var(--border); border-radius: 10px; }
.consequences { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 4px; }
@media (max-width: 900px) { .facts { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 600px) { .head { flex-direction: column; } .facts { grid-template-columns: 1fr; } }
</style>
