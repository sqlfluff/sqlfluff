<script setup lang="ts">
import { computed } from 'vue'
import { withBase } from 'vitepress'
import type { Segment, Step } from '../../data/demo-scenarios'
import { rulePath } from '../../data/rule-links'

const props = defineProps<{
  step: Step
  /** How much of the command is typed. Defaults to all of it. */
  typedChars?: number
  /** How many output lines are shown. Defaults to all of them. */
  visibleLines?: number
  /** Lines to reserve space for, so switching tabs never moves the page. */
  minRows: number
  /** Lines to reserve space for when the panes are stacked and the terminal no longer sets the row height. */
  stackedRows?: number
  /** The animation is running. Assistive tech skips the animated text and reads the final text instead. */
  playing?: boolean
}>()

const typed = computed(() => props.step.command.slice(0, props.typedChars ?? props.step.command.length))
const untyped = computed(() => props.step.command.slice(typed.value.length))
// The base keeps the link inside the version this page is published under.
function ruleHref(s: Segment): string | undefined {
  const path = s.rule ? rulePath(s.rule) : undefined
  return path ? withBase(path) : undefined
}
// The finished text, for assistive tech while the animation runs.
const finalLines = computed(() => [
  `$ ${props.step.command}`,
  ...props.step.lines.map((line) => line.segments.map((s) => s.text).join('')),
])
</script>

<template>
  <div class="demo-terminal sqlfluff-terminal">
    <div class="sqlfluff-terminal-header">terminal</div>
    <div class="sqlfluff-visually-hidden" role="group" aria-label="Terminal output" :aria-hidden="!playing">
      <p v-for="(text, i) in finalLines" :key="i">{{ text }}</p>
    </div>
    <div
      class="demo-terminal-body"
      role="region"
      aria-label="Terminal"
      :tabindex="playing ? -1 : 0"
      :aria-hidden="playing"
      :style="{ '--demo-min-rows': minRows, '--demo-stacked-rows': stackedRows ?? minRows }"
    >
      <div class="demo-line"><span class="demo-tone-muted">$ </span><span class="demo-tone-accent">{{ typed }}</span><span v-if="untyped" class="demo-pending" aria-hidden="true">{{ untyped }}</span></div>
      <div
        v-for="(line, i) in step.lines"
        :key="i"
        class="demo-line"
        :class="{ 'demo-pending': i >= (visibleLines ?? step.lines.length) }"
        :data-marker="line.marker"
      ><template v-for="(s, j) in line.segments" :key="j"><a
        v-if="ruleHref(s)"
        :href="ruleHref(s)"
        class="demo-rule-link"
        :class="[`demo-tone-${s.tone ?? 'base'}`, { 'demo-bold': s.bold }]"
        :tabindex="playing ? -1 : undefined"
        :title="`Read the ${s.rule} rule`"
      >{{ s.text }}</a><span
        v-else
        :class="[`demo-tone-${s.tone ?? 'base'}`, { 'demo-bold': s.bold }]"
      >{{ s.text }}</span></template></div>
    </div>
  </div>
</template>

<style scoped>
/* The surface comes from the shared `.sqlfluff-terminal`, which stays dark in both themes. */
.demo-terminal {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
}
</style>
