<script setup lang="ts">
import { computed } from 'vue'
import type { EditorState, Span } from '../../data/demo-scenarios'
import type { DiffRow } from './lineDiff'
import { highlightedLines, withOffsets } from './highlight'
import type { Run } from './highlight'

const props = defineProps<{
  filename: string
  state: EditorState
  /** Spans to underline. Defaults to all of them. */
  activeIds?: Set<string>
  /** Show these rows (removed and added lines) instead of the code. */
  diff?: DiffRow[]
  /** The code before the fix. Its tokens colour the removed lines of the diff. */
  beforeCode?: string
  /** Fade the lines in one after another, as they are replaced by a fix. */
  animateIn?: boolean
  /** Lines to reserve space for, so switching views or tabs never moves the page. */
  minRows: number
}>()

// One Jinja tag: `{{ ... }}`, `{% ... %}` or `{# ... #}`, within a line.
const JINJA_TAG = /\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}/g

const GUTTER = { same: '', del: '-', add: '+' } as const

const isActive = (piece: Piece) => piece.spans.some((s) => !props.activeIds || props.activeIds.has(s.id))

interface Piece {
  text: string
  spans: Span[]
  /** Part of a Jinja tag, shown de-emphasised. */
  tag: boolean
  style?: Record<string, string>
}

const colours = (run?: Run) =>
  run?.light || run?.dark ? { '--tok-light': run.light ?? '', '--tok-dark': run.dark ?? '' } : undefined

// Split a line at every token, span and Jinja tag boundary, so a piece has one colour, one
// set of spans and is either all template or none. Pieces are still the line's own text,
// so underlines cannot drift.
function splitLine(text: string, runs: Run[], spans: Span[], templated: boolean): Piece[] {
  const tags = templated ? [...text.matchAll(JINJA_TAG)].map((m) => [m.index, m.index + m[0].length]) : []
  const cuts = new Set<number>([0, text.length])
  for (const run of runs) cuts.add(run.start)
  for (const s of spans) {
    cuts.add(Math.min(s.col - 1, text.length))
    cuts.add(Math.min(s.col - 1 + s.length, text.length))
  }
  for (const [from, to] of tags) {
    cuts.add(from)
    cuts.add(to)
  }
  const points = [...cuts].sort((a, b) => a - b)
  const pieces: Piece[] = []
  for (let i = 0; i < points.length - 1; i++) {
    const start = points[i]
    const end = points[i + 1]
    const run = runs.findLast((r) => r.start <= start)
    pieces.push({
      text: text.slice(start, end),
      spans: spans.filter((s) => s.col - 1 <= start && s.col - 1 + s.length >= end),
      tag: tags.some(([from, to]) => from <= start && end <= to),
      style: colours(run),
    })
  }
  return pieces
}

const lines = computed<Piece[][]>(() => {
  const spans = props.state.spans ?? []
  const highlighted = highlightedLines(props.state.code)
  return props.state.code.split('\n').map((text, index) =>
    splitLine(
      text,
      withOffsets(highlighted[index]),
      spans.filter((s) => s.line === index + 1),
      !!props.state.templated,
    ),
  )
})

const diffLines = computed<Piece[][] | undefined>(() => {
  if (!props.diff) return undefined
  const before = highlightedLines(props.beforeCode ?? '')
  const after = highlightedLines(props.state.code)
  return props.diff.map((row) =>
    splitLine(
      row.text,
      withOffsets((row.kind === 'del' ? before : after)[row.line] ?? [{ text: row.text }]),
      [],
      !!props.state.templated,
    ),
  )
})
</script>

<template>
  <div class="demo-editor">
    <div class="demo-pane-header">
      <span>{{ filename }}</span>
      <slot name="actions" />
    </div>
    <div class="demo-editor-code" role="region" :aria-label="`${filename} source`" tabindex="0" :style="{ '--demo-min-rows': minRows }">
      <template v-if="diff">
        <div v-for="(row, i) in diff" :key="`diff-${i}`" class="demo-line" :class="`demo-diff-${row.kind}`"><span class="demo-editor-gutter" aria-hidden="true">{{ GUTTER[row.kind] }}</span><span v-for="(piece, j) in diffLines?.[i]" :key="j" class="demo-tok" :class="{ 'demo-jinja': piece.tag }" :style="piece.style">{{ piece.text }}</span></div>
      </template>
      <template v-else>
      <div v-for="(pieces, i) in lines" :key="`${state.code}-${i}`" class="demo-line" :class="{ 'demo-line--enter': animateIn }" :style="{ '--i': i }"><span class="demo-editor-gutter" aria-hidden="true">{{ i + 1 }}</span><template v-for="(piece, j) in pieces" :key="j"><span
        v-if="piece.spans.length"
        class="demo-tok demo-squiggle"
        :class="[`demo-squiggle--${piece.spans[0].kind}`, { 'demo-squiggle--on': isActive(piece), 'demo-jinja': piece.tag }]"
        :style="piece.style"
        :data-spans="piece.spans.map((s) => s.id).join(' ')"
      >{{ piece.text }}</span><span v-else class="demo-tok" :class="{ 'demo-jinja': piece.tag }" :style="piece.style">{{ piece.text }}</span></template></div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.demo-editor {
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
  color: var(--sqlfluff-color-text);
  background: var(--sqlfluff-color-surface);
  border: 1px solid var(--sqlfluff-color-border);
  border-radius: var(--sqlfluff-radius-md);
  box-shadow: var(--sqlfluff-shadow-sm);
}

.demo-editor-gutter {
  display: inline-block;
  width: 2ch;
  margin-right: 2ch;
  color: var(--sqlfluff-color-text-muted);
  text-align: right;
  user-select: none;
}

/* Underlines exist from the start and are only coloured when active, so nothing reflows. */
.demo-squiggle {
  text-decoration: underline wavy transparent;
  text-decoration-skip-ink: none;
  text-underline-offset: 3px;
}

.demo-squiggle--on {
  text-decoration-color: var(--sqlfluff-color-accent);
}

/* Unparsable text is red with a solid underline, so it never reads as an ordinary violation. */
.demo-squiggle--unparsable.demo-squiggle--on {
  background: color-mix(in srgb, var(--demo-unparsable) 8%, transparent);
  text-decoration: underline solid var(--demo-unparsable);
}
</style>
