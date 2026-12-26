<script setup lang="ts">
import { nextTick, ref } from 'vue'

export interface ControlOption {
  id: string
  label: string
}

/** A segmented control that picks one of a few options. Used by every tab that switches a configuration. */
const props = defineProps<{
  /** Accessible name of the group. Also shown in the announcement. */
  label: string
  options: ControlOption[]
  /** Index of the selected option. */
  modelValue: number
}>()

const emit = defineEmits<{ 'update:modelValue': [index: number] }>()

const buttons = ref<HTMLElement[]>([])
const announcement = ref('')

function choose(index: number) {
  if (index !== props.modelValue) emit('update:modelValue', index)
  announcement.value = `${props.label}: ${props.options[index].label}`
}

// Arrow keys select as they move, like native radio buttons.
function onKeydown(event: KeyboardEvent) {
  const count = props.options.length
  const current = props.modelValue
  const target =
    event.key === 'ArrowRight' || event.key === 'ArrowDown' ? (current + 1) % count
    : event.key === 'ArrowLeft' || event.key === 'ArrowUp' ? (current + count - 1) % count
    : event.key === 'Home' ? 0
    : event.key === 'End' ? count - 1
    : undefined
  if (target === undefined) return
  event.preventDefault()
  choose(target)
  nextTick(() => buttons.value[target]?.focus())
}
</script>

<template>
  <div class="demo-controls">
    <div class="demo-controls-group" role="radiogroup" :aria-label="label" @keydown="onKeydown">
      <button
        v-for="(option, i) in options"
        :key="option.id"
        :ref="(el) => { if (el) buttons[i] = el as HTMLElement }"
        type="button"
        role="radio"
        class="demo-controls-option"
        :class="{ 'demo-controls-option--active': i === modelValue }"
        :aria-checked="i === modelValue"
        :tabindex="i === modelValue ? 0 : -1"
        @click="choose(i)"
      >{{ option.label }}</button>
    </div>
    <span class="sqlfluff-visually-hidden" role="status" aria-live="polite">{{ announcement }}</span>
  </div>
</template>

<style scoped>
.demo-controls-group {
  display: flex;
  flex-wrap: wrap;
  gap: 0.15rem;
  padding: 0.15rem;
  background: var(--sqlfluff-color-surface);
  border: 1px solid var(--sqlfluff-color-border);
  border-radius: var(--sqlfluff-radius-md);
}

.demo-controls-option {
  flex: 1 1 auto;
  padding: 0.3rem 0.75rem;
  color: var(--sqlfluff-color-text-muted);
  font-size: 0.8rem;
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--sqlfluff-radius-sm);
}

.demo-controls-option:hover {
  color: var(--sqlfluff-color-text);
}

.demo-controls-option--active {
  color: var(--sqlfluff-color-text);
  border-color: var(--sqlfluff-color-border-strong);
}

.demo-controls-option:focus-visible {
  outline: 2px solid var(--sqlfluff-color-focus);
  outline-offset: 2px;
}
</style>
