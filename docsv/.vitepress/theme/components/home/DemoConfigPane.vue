<script setup lang="ts">
import { computed } from 'vue'
import { highlightedLines, withOffsets } from './highlight'

const props = defineProps<{
  filename: string
  text: string
}>()

const lines = computed(() => highlightedLines(props.text).map(withOffsets))
</script>

<template>
  <div class="demo-config">
    <div class="demo-pane-header">
      <span>{{ filename }}</span>
    </div>
    <div class="demo-config-code" role="region" :aria-label="`${filename} source`" tabindex="0"><div v-for="(runs, i) in lines" :key="i" class="demo-line"><span v-for="(run, j) in runs" :key="j" class="demo-tok" :style="run.light || run.dark ? { '--tok-light': run.light ?? '', '--tok-dark': run.dark ?? '' } : undefined">{{ run.text }}</span></div></div>
  </div>
</template>

<style scoped>
.demo-config {
  min-width: 0;
  overflow: hidden;
  color: var(--sqlfluff-color-text);
  background: var(--sqlfluff-color-surface);
  border: 1px solid var(--sqlfluff-color-border);
  border-radius: var(--sqlfluff-radius-md);
  box-shadow: var(--sqlfluff-shadow-sm);
}

.demo-config-code {
  padding: 0.75rem 1.25rem;
  overflow-x: scroll;
  scrollbar-width: thin;
  scrollbar-color: var(--sqlfluff-color-border-strong) transparent;
  font-family: var(--sqlfluff-font-mono);
  font-size: var(--demo-code-size);
  line-height: 1.5;
}
</style>
