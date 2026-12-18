<template>
  <!-- The assistant answers in light markdown (numbered steps, bullets, **bold**). It is rendered as
       plain Vue text nodes, never as HTML, so an answer can't inject markup or scripts. -->
  <div class="fmt">
    <template v-for="(b, i) in blocks" :key="i">
      <ol v-if="b.type === 'ol'" :start="b.start">
        <li v-for="(item, j) in b.items" :key="j">
          <Inline :parts="item.parts" />
          <ul v-if="item.sub.length">
            <li v-for="(s, k) in item.sub" :key="k"><Inline :parts="s" /></li>
          </ul>
        </li>
      </ol>
      <ul v-else-if="b.type === 'ul'">
        <li v-for="(item, j) in b.items" :key="j"><Inline :parts="item.parts" /></li>
      </ul>
      <p v-else :class="{ heading: b.heading }"><Inline :parts="b.parts" /></p>
    </template>
  </div>
</template>

<script setup>
import { computed, h } from 'vue'

const props = defineProps({ text: { type: String, default: '' } })

// **bold** and `code` -> [{ kind, text }]
function inline(text) {
  return text
    .split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
    .filter(Boolean)
    .map((t) =>
      t.startsWith('**') && t.endsWith('**') && t.length > 4 ? { kind: 'b', text: t.slice(2, -2) }
        : t.startsWith('`') && t.endsWith('`') && t.length > 2 ? { kind: 'code', text: t.slice(1, -1) }
          : { kind: 't', text: t }
    )
}

const Inline = (p) => p.parts.map((x) => (x.kind === 'b' ? h('strong', x.text) : x.kind === 'code' ? h('code', x.text) : x.text))
Inline.props = ['parts']

const blocks = computed(() => {
  const out = []
  let list = null
  for (const raw of props.text.replace(/\r/g, '').split('\n')) {
    const line = raw.replace(/\s+$/, '')
    const ol = line.match(/^\s*(\d+)[.)]\s+(.*)$/)
    const ul = line.match(/^(\s*)[-*•]\s+(.*)$/)
    if (ol) {
      if (!list || list.type !== 'ol') out.push((list = { type: 'ol', start: Number(ol[1]), items: [] }))
      list.items.push({ parts: inline(ol[2]), sub: [] })
    } else if (ul && list?.type === 'ol' && ul[1].length > 0) {
      list.items.at(-1).sub.push(inline(ul[2])) // indented bullet under a numbered step
    } else if (ul) {
      if (!list || list.type !== 'ul') out.push((list = { type: 'ul', items: [] }))
      list.items.push({ parts: inline(ul[2]) })
    } else if (!line.trim()) {
      if (list?.type === 'ul') list = null // a blank line ends a bullet list; numbered steps may continue
    } else {
      list = null
      const heading = line.match(/^#{1,6}\s+(.*)$/)
      out.push({ type: 'p', heading: !!heading, parts: inline(heading ? heading[1] : line) })
    }
  }
  return out
})
</script>

<style scoped>
.fmt { display: flex; flex-direction: column; gap: 6px; }
.fmt p { margin: 0; }
.fmt .heading { font-weight: 700; }
.fmt ol, .fmt ul { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 4px; }
.fmt ul ul { margin-top: 4px; }
.fmt li::marker { color: var(--primary-text); font-weight: 700; }
.fmt :deep(strong) { font-weight: 700; color: var(--text); }
.fmt :deep(code) { font-size: 0.92em; padding: 1px 5px; border-radius: 5px; background: var(--surface-2); }
</style>
