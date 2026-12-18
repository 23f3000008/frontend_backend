// State of the AI guidance assistant (the floating "MentorConnect Guide" chat).
// The conversation survives page changes and reloads in this browser tab (sessionStorage) and is
// cleared on logout. The backend keeps its own short memory per conversation id for follow-ups.
import { reactive } from 'vue'
import { aiApi } from '@/api'

const KEY = 'mc_ai_chat'
const MAX_MESSAGES = 40

export const assistant = reactive({
  userId: null,
  conversationId: null,
  messages: [], // { id, from: 'user' | 'assistant' | 'error', text, sources?, retry? }
  loading: false,
  available: null // null = unknown, true / false from GET /ai/status
})

let nextId = 1

function persist() {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({
      userId: assistant.userId,
      conversationId: assistant.conversationId,
      messages: assistant.messages.filter((m) => m.from !== 'error').slice(-MAX_MESSAGES)
    }))
  } catch { /* storage unavailable: the chat just isn't kept */ }
}

/** Load this user's saved chat (a chat saved for another account is discarded). */
export function loadAssistant(userId) {
  if (assistant.userId === userId) return
  Object.assign(assistant, { userId, conversationId: null, messages: [], loading: false })
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY) || 'null')
    if (saved && saved.userId === userId) {
      assistant.conversationId = saved.conversationId || null
      assistant.messages = (saved.messages || []).map((m) => ({ ...m, id: nextId++ }))
    }
  } catch { /* ignore a damaged entry */ }
}

/** Forget the conversation everywhere (logout). */
export function resetAssistant() {
  Object.assign(assistant, { userId: null, conversationId: null, messages: [], loading: false, available: null })
  try { sessionStorage.removeItem(KEY) } catch { /* ignore */ }
}

export async function checkAssistant() {
  try {
    assistant.available = (await aiApi.status()).available
  } catch {
    assistant.available = false
  }
}

export async function ask(text, page) {
  const question = text.trim()
  if (!question || assistant.loading) return
  // a failed attempt of the same question is replaced by the new one
  assistant.messages = assistant.messages.filter((m) => m.from !== 'error')
  assistant.messages.push({ id: nextId++, from: 'user', text: question })
  assistant.loading = true
  persist()
  try {
    const res = await aiApi.chat(question, assistant.conversationId, page)
    assistant.conversationId = res.conversationId
    assistant.messages.push({ id: nextId++, from: 'assistant', text: res.response, sources: res.sources || [] })
    assistant.available = true
  } catch (e) {
    if (e.status === 503) assistant.available = false
    // drop the unanswered question from the history; the error offers to send it again
    assistant.messages.pop()
    assistant.messages.push({ id: nextId++, from: 'error', text: e.message, retry: question })
  } finally {
    assistant.loading = false
    if (assistant.messages.length > MAX_MESSAGES) assistant.messages.splice(0, assistant.messages.length - MAX_MESSAGES)
    persist()
  }
}

export async function clearConversation() {
  const id = assistant.conversationId
  assistant.conversationId = null
  assistant.messages = []
  persist()
  if (id) {
    try { await aiApi.clear(id) } catch { /* it expires on the server anyway */ }
  }
}
