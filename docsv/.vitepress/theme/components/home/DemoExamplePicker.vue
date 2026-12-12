<script setup lang="ts">
import type { ControlOption } from './DemoConfigControls.vue'

/** A dropdown that picks one of several examples. A native select, so keyboard and screen reader support is built in. */
defineProps<{
  /** Visible and accessible name of the dropdown. */
  label: string
  options: ControlOption[]
  /** Index of the selected option. */
  modelValue: number
}>()

const emit = defineEmits<{ 'update:modelValue': [index: number] }>()

function onChange(event: Event) {
  emit('update:modelValue', (event.target as HTMLSelectElement).selectedIndex)
}
</script>

<template>
  <label class="demo-picker">
    <span class="demo-picker-label">{{ label }}</span>
    <select class="demo-picker-select" :value="options[modelValue].id" @change="onChange">
      <option v-for="option in options" :key="option.id" :value="option.id">{{ option.label }}</option>
    </select>
  </label>
</template>

<style scoped>
.demo-picker {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  font-size: 0.8rem;
}

.demo-picker-label {
  color: var(--sqlfluff-color-text-muted);
}

.demo-picker-select {
  flex: 1;
  min-width: 0;
  padding: 0.35rem 0.6rem;
  color: var(--sqlfluff-color-text);
  font: inherit;
  cursor: pointer;
  background: var(--sqlfluff-color-surface);
  border: 1px solid var(--sqlfluff-color-border);
  border-radius: var(--sqlfluff-radius-md);
}

.demo-picker-select:hover {
  border-color: var(--sqlfluff-color-accent);
}

.demo-picker-select:focus-visible {
  outline: 2px solid var(--sqlfluff-color-focus);
  outline-offset: 2px;
}
</style>
