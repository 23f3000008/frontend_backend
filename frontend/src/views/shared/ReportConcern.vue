<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Report a concern</h1>
        <p>Tell the programme administrator if {{ otherLabel.toLowerCase() }} behaved inappropriately. Reports are confidential.</p>
      </div>
    </div>

    <div v-if="loading" class="layout"><div class="skeleton" style="height: 420px" /><div class="skeleton" style="height: 420px" /></div>

    <div v-else class="layout">
      <form class="card" novalidate @submit.prevent="submit">
        <h3>New report</h3>

        <EmptyState
          v-if="!reportable.length"
          class="mt-3"
          :title="`No ${otherLabel.toLowerCase()}s to report`"
          :text="`You can report ${otherLabel.toLowerCase()}s you have, or had, a mentorship with.`"
        />

        <template v-else>
          <div class="field mt-3">
            <label class="label" for="report-person">{{ otherLabel }} <span class="req">*</span></label>
            <select id="report-person" v-model="form.mentorshipId" class="select" :class="{ invalid: errors.mentorshipId }">
              <option :value="null" disabled>Select {{ otherLabel.toLowerCase() }}</option>
              <option v-for="p in reportable" :key="p.mentorshipId" :value="p.mentorshipId">
                {{ p.name }} ({{ p.status === 'active' ? 'current' : `${p.status} ${p.endDate || ''}`.trim() }})
              </option>
            </select>
            <p v-if="errors.mentorshipId" class="err">{{ errors.mentorshipId }}</p>
          </div>

          <div v-if="person" class="who mt-3">
            <UiAvatar :src="person.avatar" :name="person.name" :size="36" />
            <div class="grow">
              <b class="small">{{ person.name }}</b>
              <p class="tiny muted">Mentorship since {{ person.startDate }}<template v-if="person.endDate"> · ended {{ person.endDate }}</template></p>
            </div>
            <StatusBadge :status="person.status" />
          </div>

          <div class="field mt-3">
            <label class="label" for="report-reason">Reason <span class="req">*</span></label>
            <select id="report-reason" v-model="form.reason" class="select" :class="{ invalid: errors.reason }">
              <option value="" disabled>Select a reason</option>
              <option v-for="r in reasons" :key="r" :value="r">{{ r }}</option>
            </select>
            <p v-if="errors.reason" class="err">{{ errors.reason }}</p>
          </div>

          <div class="field mt-3">
            <label class="label" for="report-details">Description <span class="req">*</span></label>
            <textarea
              id="report-details"
              v-model="form.details"
              class="textarea"
              :class="{ invalid: errors.details }"
              rows="6"
              :maxlength="MAX_DETAILS"
              placeholder="What happened, and when? Mention the session date if it happened during a session."
            />
            <div class="flex justify-between">
              <p v-if="errors.details" class="err">{{ errors.details }}</p><span v-else />
              <span class="tiny muted">{{ form.details.length }} / {{ MAX_DETAILS }}</span>
            </div>
          </div>

          <p class="note mt-3"><ShieldCheck /> Only the programme administrator sees this report. {{ person ? person.name : `The ${otherLabel.toLowerCase()}` }} is not notified.</p>

          <div class="flex justify-end mt-4">
            <button type="submit" class="btn btn-primary" :disabled="sending">
              <span v-if="sending" class="spinner" /><template v-else><Flag /> Submit report</template>
            </button>
          </div>
        </template>
      </form>

      <div class="card">
        <div class="card-head"><h3>My reports</h3><span class="small muted">{{ reports.length }}</span></div>
        <TransitionGroup tag="div" name="list" class="stack-sm mt-3">
          <div v-for="r in reports" :key="r.id" class="report">
            <div class="flex items-start justify-between gap-3">
              <div class="min0">
                <b class="small">{{ r.reason }}</b>
                <p class="tiny muted">About {{ r.reportedUser }} · {{ r.reportedOn }}</p>
              </div>
              <StatusBadge :status="r.status" />
            </div>
            <p class="small text mt-2">{{ r.details }}</p>
          </div>
        </TransitionGroup>
        <EmptyState v-if="!reports.length" title="No reports yet" text="Reports you submit appear here with their review status." />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { Flag, ShieldCheck } from '@lucide/vue'
import UiAvatar from '@/components/ui/UiAvatar.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { reportsApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useToast } from '@/composables/useToast'

const MIN_DETAILS = 20
const MAX_DETAILS = 2000

const auth = useAuthStore()
const route = useRoute()
const toast = useToast()

const loading = ref(true)
const sending = ref(false)
const reasons = ref([])
const reportable = ref([])
const reports = ref([])
const form = reactive({ mentorshipId: null, reason: '', details: '' })
const errors = reactive({ mentorshipId: '', reason: '', details: '' })

// A student reports a mentor; a mentor reports a mentee.
const otherLabel = computed(() => (auth.role === 'mentor' ? 'Mentee' : 'Mentor'))
const person = computed(() => reportable.value.find((p) => p.mentorshipId === form.mentorshipId) || null)

onMounted(async () => {
  try {
    const data = await reportsApi.get()
    reasons.value = data.reasons
    reportable.value = data.reportable
    reports.value = data.reports
    // "Report" buttons on My Mentor / My Mentees link here with ?mentorship=<id>
    const wanted = Number(route.query.mentorship)
    if (reportable.value.some((p) => p.mentorshipId === wanted)) form.mentorshipId = wanted
  } catch (e) {
    toast.error(e.message)
  } finally {
    loading.value = false
  }
})

function validate() {
  errors.mentorshipId = form.mentorshipId ? '' : `Choose the ${otherLabel.value.toLowerCase()} you are reporting`
  errors.reason = form.reason ? '' : 'Choose a reason'
  const n = form.details.trim().length
  errors.details = n >= MIN_DETAILS ? '' : `Please describe what happened in at least ${MIN_DETAILS} characters`
  return !errors.mentorshipId && !errors.reason && !errors.details
}

async function submit() {
  if (!validate()) return
  sending.value = true
  try {
    const report = await reportsApi.create({ mentorshipId: form.mentorshipId, reason: form.reason, details: form.details.trim() })
    reports.value.unshift(report)
    Object.assign(form, { mentorshipId: null, reason: '', details: '' })
    toast.success('Report submitted. The administrator will review it.')
  } catch (e) {
    toast.error(e.message)
  } finally {
    sending.value = false
  }
}
</script>

<style scoped>
.layout { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 20px; align-items: start; }
.req { color: var(--danger); }
.err { font-size: 12px; color: var(--danger); margin-top: 4px; }
.invalid { border-color: var(--danger); }
.who { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 12px; background: var(--surface-2); }
.note { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: var(--muted); }
.note svg { width: 16px; height: 16px; flex-shrink: 0; color: var(--primary); }
.report { padding: 12px; border: 1px solid var(--border); border-radius: 12px; }
.text { color: var(--text-2); white-space: pre-line; overflow-wrap: anywhere; }
.min0 { min-width: 0; }
@media (max-width: 1024px) { .layout { grid-template-columns: 1fr; } }
</style>
