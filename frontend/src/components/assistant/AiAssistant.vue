<template>
  <div class="ai" :class="{ open }">
    <!-- Chat window -->
    <Transition name="ai-panel">
      <section v-if="open" class="panel" role="dialog" aria-label="MentorConnect Guide" @keydown.esc="open = false">
        <header class="head">
          <span class="icon-box bot"><Sparkles /></span>
          <div class="grow min0">
            <b>MentorConnect Guide</b>
            <p class="tiny status" :class="statusClass"><i />{{ statusText }}</p>
          </div>
          <button
            v-if="assistant.messages.length" type="button" class="btn btn-ghost btn-icon btn-sm"
            title="Clear conversation" aria-label="Clear conversation" :disabled="assistant.loading" @click="clearConversation"
          ><RotateCcw /></button>
          <button type="button" class="btn btn-ghost btn-icon btn-sm" aria-label="Close the guide" @click="open = false"><X /></button>
        </header>

        <div ref="scroller" class="body" aria-live="polite">
          <!-- Welcome -->
          <div class="welcome">
            <p class="small">
              Hi {{ firstName }}! I can explain how to do things in MentorConnect, step by step.
            </p>
            <p v-if="pageLabel" class="tiny muted ctx"><MapPin /> You're on <b>{{ pageLabel }}</b></p>
          </div>
          <div v-if="!assistant.messages.length" class="chips">
            <button v-for="q in suggestions" :key="q" type="button" class="chip" :disabled="assistant.loading" @click="send(q)">
              {{ q }}
            </button>
          </div>

          <!-- Conversation -->
          <TransitionGroup name="ai-msg">
            <div v-for="m in assistant.messages" :key="m.id" class="msg" :class="m.from">
              <div v-if="m.from === 'error'" class="bubble err">
                <CircleAlert />
                <div class="grow">
                  <p class="small">{{ m.text }}</p>
                  <button v-if="m.retry" type="button" class="link-btn small" :disabled="assistant.loading" @click="send(m.retry)">Try again</button>
                </div>
              </div>
              <div v-else class="bubble">
                <FormattedText v-if="m.from === 'assistant'" :text="m.text" />
                <template v-else>{{ m.text }}</template>
                <p v-if="m.sources?.length" class="sources tiny">
                  <BookOpen /> {{ m.sources.map((s) => s.title).join(' · ') }}
                </p>
              </div>
            </div>
          </TransitionGroup>

          <div v-if="assistant.loading" class="msg assistant">
            <div class="bubble typing" aria-label="The guide is typing">
              <span /><span /><span />
              <em class="tiny muted">{{ slow ? 'Still thinking, this can take a little while…' : 'Thinking…' }}</em>
            </div>
          </div>
        </div>

        <!-- Suggestion for the current page, once the conversation has started -->
        <button
          v-if="assistant.messages.length && contextual && !assistant.loading" type="button"
          class="ctx-chip tiny" @click="send(contextual)"
        ><Lightbulb /> {{ contextual }}</button>

        <form class="composer" @submit.prevent="send(draft)">
          <textarea
            ref="input" v-model="draft" class="textarea" rows="1" :maxlength="MAX"
            placeholder="Ask how to do something…" aria-label="Your question"
            @keydown.enter.exact.prevent="send(draft)" @input="grow"
          />
          <button class="btn btn-primary btn-icon" :disabled="!draft.trim() || assistant.loading" aria-label="Send question">
            <SendHorizontal />
          </button>
        </form>
        <p class="foot tiny muted">
          <span v-if="draft.length > MAX - 200">{{ draft.length }}/{{ MAX }} · </span>AI guidance can be imperfect: check the page before acting.
        </p>
      </section>
    </Transition>

    <!-- Floating button -->
    <button
      type="button" class="fab" :class="{ pulse: !seen }" :aria-expanded="open"
      :aria-label="open ? 'Close the MentorConnect Guide' : 'Open the MentorConnect Guide'" @click="toggle"
    >
      <Transition name="ai-icon" mode="out-in">
        <X v-if="open" key="x" />
        <MessageCircleQuestion v-else key="q" />
      </Transition>
    </button>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { BookOpen, CircleAlert, Lightbulb, MapPin, MessageCircleQuestion, RotateCcw, SendHorizontal, Sparkles, X } from '@lucide/vue'
import FormattedText from './FormattedText.vue'
import { pageSuggestion, suggestionsFor } from './suggestions'
import { useAuthStore } from '@/stores/auth'
import { assistant, ask, checkAssistant, clearConversation, loadAssistant } from '@/composables/useAssistant'

const MAX = 1000 // backend AI_MAX_MESSAGE_CHARS
const route = useRoute()
const auth = useAuthStore()

const open = ref(false)
const seen = ref(false)
const draft = ref('')
const scroller = ref(null)
const input = ref(null)
const slow = ref(false)
let slowTimer

watch(() => auth.user?.id, (id) => id && loadAssistant(id), { immediate: true })

const firstName = computed(() => auth.user?.name?.split(' ')[0] || 'there')
const pageName = computed(() => route.name)
const pageLabel = computed(() => route.meta.title)
const suggestions = computed(() =>
  suggestionsFor({ role: auth.role, pageName: pageName.value, needsProfile: auth.needsProfile, needsApproval: auth.needsApproval })
)
// Offer the page's question once the chat has started, unless it was already asked.
const contextual = computed(() => {
  const q = pageSuggestion(pageName.value)
  return q && !assistant.messages.some((m) => m.from === 'user' && m.text === q) ? q : null
})

const statusText = computed(() =>
  assistant.available === false ? 'Offline right now' : assistant.available ? 'Online' : 'Connecting…'
)
const statusClass = computed(() => (assistant.available === false ? 'off' : assistant.available ? 'on' : ''))

function scrollDown() {
  nextTick(() => { if (scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight })
}

function grow() {
  const el = input.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 120) + 'px'
}

async function toggle() {
  open.value = !open.value
  seen.value = true
  if (open.value) {
    if (assistant.available !== true) checkAssistant()
    scrollDown()
    await nextTick()
    input.value?.focus()
  }
}

async function send(text) {
  if (!text?.trim() || assistant.loading) return
  draft.value = ''
  nextTick(grow)
  scrollDown()
  slowTimer = setTimeout(() => (slow.value = true), 8000)
  try {
    await ask(text, pageName.value)
  } finally {
    clearTimeout(slowTimer)
    slow.value = false
    scrollDown()
  }
}

watch(() => assistant.messages.length, scrollDown)
</script>

<style scoped>
.ai { position: fixed; right: 24px; bottom: 24px; z-index: 80; display: flex; flex-direction: column; align-items: flex-end; gap: 14px; pointer-events: none; }
.ai > * { pointer-events: auto; }

/* ---- floating button ---- */
.fab {
  width: 56px; height: 56px; border-radius: 50%; border: 0; display: grid; place-items: center;
  background: var(--primary); color: #fff; box-shadow: 0 12px 24px -8px rgba(var(--primary-rgb), 0.7);
  transition: transform 0.25s var(--ease), background 0.2s;
}
.fab:hover { background: var(--primary-600); transform: translateY(-2px); }
.fab:focus-visible { outline: 3px solid var(--primary-100); outline-offset: 2px; }
.fab svg { width: 26px; height: 26px; }
.fab.pulse { animation: pulseRing 1.8s ease-out 3; }

/* ---- window ---- */
.panel {
  width: 380px; height: min(620px, calc(100vh - 120px)); display: flex; flex-direction: column;
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); box-shadow: var(--shadow-lg);
  overflow: hidden; transform-origin: bottom right;
}
.head { display: flex; align-items: center; gap: 10px; padding: 12px 12px 12px 14px; border-bottom: 1px solid var(--border); background: linear-gradient(135deg, var(--primary-50), #fdf9f1); }
.head b { font-size: 14px; }
.bot { width: 36px; height: 36px; border-radius: 11px; background: var(--primary); color: #fff; }
.bot svg { width: 18px; height: 18px; }
.status { display: flex; align-items: center; gap: 6px; color: var(--muted); }
.status i { width: 7px; height: 7px; border-radius: 50%; background: var(--border-strong); }
.status.on i { background: var(--success); }
.status.off { color: var(--danger); }
.status.off i { background: var(--danger); }

.body { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px; background: var(--bg); }
.welcome { background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 12px 14px; }
.welcome .muted { display: block; margin-top: 4px; }
.ctx { display: flex; align-items: center; gap: 5px; margin-top: 8px; }
.ctx svg { width: 13px; height: 13px; }
.chips { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
.chips .chip { text-align: left; height: auto; padding: 7px 12px; line-height: 1.35; white-space: normal; }

.msg { display: flex; }
.msg.user { justify-content: flex-end; }
.bubble { max-width: 88%; padding: 9px 12px; border-radius: 14px; font-size: 13.5px; line-height: 1.5; overflow-wrap: anywhere; }
.user .bubble { background: var(--primary); color: #fff; border-bottom-right-radius: 4px; white-space: pre-wrap; }
.assistant .bubble { background: var(--surface); border: 1px solid var(--border); border-bottom-left-radius: 4px; }
.sources { display: flex; align-items: flex-start; gap: 5px; margin-top: 8px; padding-top: 7px; border-top: 1px dashed var(--border); color: var(--muted); }
.sources svg { width: 12px; height: 12px; flex-shrink: 0; margin-top: 2px; }
.err { display: flex; gap: 8px; background: var(--danger-bg); color: var(--danger); border-radius: 12px; }
.err svg { width: 16px; height: 16px; flex-shrink: 0; margin-top: 2px; }
.err .link-btn { color: var(--danger); font-weight: 700; margin-top: 4px; }

.typing { display: flex; align-items: center; gap: 4px; }
.typing span { width: 6px; height: 6px; border-radius: 50%; background: var(--primary); animation: aiDot 1.2s infinite ease-in-out; }
.typing span:nth-child(2) { animation-delay: 0.15s; }
.typing span:nth-child(3) { animation-delay: 0.3s; }
.typing em { margin-left: 6px; font-style: normal; }
@keyframes aiDot { 0%, 80%, 100% { opacity: 0.3; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-3px); } }

.ctx-chip {
  display: flex; align-items: center; gap: 6px; margin: 0 12px; padding: 6px 10px; border-radius: 999px;
  border: 1px dashed var(--primary); background: var(--primary-50); color: var(--primary-text); font-weight: 600; text-align: left;
  position: relative; top: 8px;
}
.ctx-chip svg { width: 13px; height: 13px; flex-shrink: 0; }
.composer { display: flex; align-items: flex-end; gap: 8px; padding: 14px 12px 6px; }
.composer .textarea { min-height: 40px; max-height: 120px; resize: none; padding: 9px 12px; line-height: 1.4; }
.composer .btn { --h: 40px; flex-shrink: 0; }
.foot { padding: 0 14px 10px; }

/* ---- transitions ---- */
.ai-panel-enter-active, .ai-panel-leave-active { transition: opacity 0.2s, transform 0.3s var(--ease); }
.ai-panel-enter-from, .ai-panel-leave-to { opacity: 0; transform: translateY(12px) scale(0.96); }
.ai-msg-enter-active { transition: opacity 0.25s, transform 0.3s var(--ease); }
.ai-msg-enter-from { opacity: 0; transform: translateY(6px); }
.ai-icon-enter-active, .ai-icon-leave-active { transition: transform 0.2s, opacity 0.2s; }
.ai-icon-enter-from, .ai-icon-leave-to { opacity: 0; transform: rotate(-45deg) scale(0.6); }

/* ---- phones: full-screen window ---- */
@media (max-width: 560px) {
  .ai { right: 16px; bottom: 16px; }
  .panel { position: fixed; inset: 0; width: auto; height: auto; border-radius: 0; border: 0; }
  .ai.open .fab { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .fab.pulse, .typing span { animation: none; }
}
</style>
