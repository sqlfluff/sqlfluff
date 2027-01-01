<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { scenarios } from '../../data/demo-scenarios'
import { DIALECT_COUNT } from '../../data/demo-stats'
import DemoConfigControls from './DemoConfigControls.vue'
import DemoConfigPane from './DemoConfigPane.vue'
import DemoEditor from './DemoEditor.vue'
import DemoExamplePicker from './DemoExamplePicker.vue'
import DemoTerminal from './DemoTerminal.vue'
import { lineDiff } from './lineDiff'
import { useDemoPlayback } from './useDemoPlayback'

type View = 'before' | 'after' | 'diff'

const VIEWS: { id: View; label: string }[] = [
  { id: 'before', label: 'Before' },
  { id: 'after', label: 'After' },
  { id: 'diff', label: 'Diff' },
]

const PANEL_ID = 'sqlfluff-demo-panel'
const tabId = (id: string) => `sqlfluff-demo-tab-${id}`

const rowsOf = (code: string) => code.split('\n').length
type Scenario = (typeof scenarios)[number]
type Step = Scenario['steps'][number]
const beforeOf = (sc: Scenario, st: Step) => st.editorBefore ?? sc.editorBefore
const isFixStep = (sc: Scenario, st: Step) => st.editorAfter.code !== beforeOf(sc, st).code

// Every tab reserves the room of the largest one, so switching never moves the page.
const editorRows = Math.max(
  ...scenarios.map((sc) =>
    Math.max(
      rowsOf(sc.editorBefore.code),
      ...sc.steps.map((st) =>
        Math.max(
          rowsOf(st.editorAfter.code),
          isFixStep(sc, st) ? lineDiff(beforeOf(sc, st).code, st.editorAfter.code).length : 0,
        ),
      ),
    ),
  ),
)
// The left column of a config tab stacks the control, the config pane and the SQL pane. The
// terminal is what sets the row height, so it also reserves room for that stack. The constant
// is the control, two pane headers, the gaps and the paddings, in rows of code.
const CONFIG_CHROME_ROWS = 13
const configStackRows = (sc: (typeof scenarios)[number]) =>
  sc.config
    ? rowsOf(sc.editorBefore.code) +
      Math.max(...sc.config.variants.map((v) => rowsOf(v.text))) +
      CONFIG_CHROME_ROWS
    : 0
// The left column of the dialects tab stacks the control, the picker, the SQL pane and the footer.
const DIALECT_CHROME_ROWS = 11
const dialectStackRows = (sc: (typeof scenarios)[number]) =>
  sc.dialects
    ? Math.max(...sc.steps.map((st) => rowsOf(st.editorAfter.code))) + DIALECT_CHROME_ROWS
    : 0
// The terminal is the tallest thing in a tab when the panes sit side by side...
const outputRows = Math.max(...scenarios.flatMap((sc) => sc.steps.map((st) => 1 + st.lines.length)))
const leftStackRows = Math.max(...scenarios.map(configStackRows), ...scenarios.map(dialectStackRows))
const terminalRows = Math.max(outputRows, leftStackRows)
// ...and when they are stacked, the SQL column is the part that differs between tabs. It reserves
// the tallest stack, so the page below the demo stays put when the tab changes.
// On a narrow screen the control labels wrap onto extra lines, hence the spare rows.
const STACK_CHROME_ROWS = 5
const STACK_WRAP_ROWS = 4
const leftRows = Math.max(editorRows + STACK_CHROME_ROWS, leftStackRows + STACK_WRAP_ROWS)

const active = ref(0)
// Which configuration variant of the active tab is selected. The first is the default.
const variant = ref(0)
// Which example of the active dialects tab is selected. The first is the default.
const example = ref(0)
const view = ref<View>('after')
// Any interaction turns this off for good.
const autoPlay = ref(true)
const root = ref<HTMLElement | null>(null)
const tabs = ref<HTMLElement[]>([])

const scenario = computed(() => scenarios[active.value])
// Dialect steps are stored as an `ansi` then a `native` step per example.
const step = computed(() => scenario.value.steps[scenario.value.dialects ? example.value * 2 + variant.value : variant.value])
const config = computed(() => scenario.value.config)
const dialects = computed(() => scenario.value.dialects)
const dialectExample = computed(() => dialects.value?.examples[example.value])
const dialectOptions = computed(() =>
  dialectExample.value
    ? [
        { id: 'ansi', label: '--dialect ansi' },
        { id: dialectExample.value.dialect, label: `--dialect ${dialectExample.value.dialect}` },
      ]
    : [],
)
const exampleOptions = computed(() => dialects.value?.examples ?? [])
const variantText = computed(() => config.value?.variants[variant.value].text ?? '')
const lineDelay = computed(() => scenario.value.lineDelay)
const editorBefore = computed(() => beforeOf(scenario.value, step.value))
const isFix = computed(() => isFixStep(scenario.value, step.value))

const { typedChars, visibleLines, activeSpanIds, playing, applying, canReplay, play } = useDemoPlayback(
  step,
  lineDelay,
  root,
  advance,
)

// Autoplay walks through the variants of a tab (each config, then `ansi` and the native dialect)
// before it moves on to the next tab.
function advance() {
  if (!autoPlay.value) return
  const sc = scenario.value
  if (sc.config && variant.value < sc.config.variants.length - 1) {
    variant.value += 1
    run()
  } else if (sc.dialects && variant.value === 0) {
    variant.value = 1
    run()
  } else if (active.value < scenarios.length - 1) {
    select(active.value + 1)
  }
}

// A fix shows the file as it was until the command has printed everything.
const effectiveView = computed<View>(() => {
  if (!isFix.value) return 'after'
  if (playing.value && visibleLines.value < step.value.lines.length) return 'before'
  return view.value
})
const editorState = computed(() =>
  effectiveView.value === 'before' ? editorBefore.value : step.value.editorAfter,
)
const diffRows = computed(() =>
  effectiveView.value === 'diff'
    ? lineDiff(editorBefore.value.code, step.value.editorAfter.code)
    : undefined,
)
// Underlines follow the output while it prints; the fixed code keeps its own.
const activeIds = computed(() => (isFix.value && effectiveView.value !== 'before' ? undefined : activeSpanIds.value))

function run() {
  view.value = 'after'
  play()
}

function select(index: number) {
  active.value = index
  variant.value = 0
  example.value = 0
  run()
}

function onVariantChange(index: number) {
  stopAutoPlay()
  variant.value = index
  run()
}

function onExampleChange(index: number) {
  stopAutoPlay()
  example.value = index
  variant.value = 0
  run()
}

function stopAutoPlay() {
  autoPlay.value = false
}

function onTabClick(index: number) {
  stopAutoPlay()
  if (index === active.value) run()
  else select(index)
}

function onTabKeydown(event: KeyboardEvent) {
  const last = scenarios.length - 1
  const target =
    event.key === 'ArrowRight' ? (active.value + 1) % scenarios.length
    : event.key === 'ArrowLeft' ? (active.value + last) % scenarios.length
    : event.key === 'Home' ? 0
    : event.key === 'End' ? last
    : undefined
  if (target === undefined) return
  event.preventDefault()
  stopAutoPlay()
  if (target !== active.value) select(target)
  nextTick(() => tabs.value[target]?.focus())
}

function onReplay() {
  stopAutoPlay()
  run()
}

function setView(next: View) {
  stopAutoPlay()
  view.value = next
}
</script>

<template>
  <section
    ref="root"
    class="sqlfluff-demo"
    aria-label="SQLFluff demo"
    @mouseenter="stopAutoPlay"
    @focusin="stopAutoPlay"
  >
    <div class="sqlfluff-demo-header">
      <div class="sqlfluff-demo-tabs" role="tablist" aria-label="Demo scenarios" @keydown="onTabKeydown">
        <button
          v-for="(sc, i) in scenarios"
          :id="tabId(sc.id)"
          :key="sc.id"
          :ref="(el) => { if (el) tabs[i] = el as HTMLElement }"
          type="button"
          role="tab"
          class="sqlfluff-demo-tab"
          :class="{ 'sqlfluff-demo-tab--active': i === active }"
          :aria-selected="i === active"
          :aria-controls="PANEL_ID"
          :tabindex="i === active ? 0 : -1"
          @click="onTabClick(i)"
        >{{ sc.label }}</button>
      </div>
      <button v-if="canReplay" type="button" class="sqlfluff-demo-replay" @click="onReplay">Replay</button>
    </div>
    <div :id="PANEL_ID" role="tabpanel" :aria-labelledby="tabId(scenario.id)">
      <h2 class="sqlfluff-demo-title">{{ scenario.title }}</h2>
      <div class="sqlfluff-demo-split">
        <div class="sqlfluff-demo-left" :style="{ '--demo-left-rows': leftRows }">
          <template v-if="config">
            <DemoConfigControls
              :label="config.label"
              :options="config.variants"
              :model-value="variant"
              @update:model-value="onVariantChange"
            />
            <DemoConfigPane :filename="config.filename" :text="variantText" />
          </template>
          <template v-else-if="dialects">
            <DemoConfigControls
              :label="dialects.label"
              :options="dialectOptions"
              :model-value="variant"
              @update:model-value="onVariantChange"
            />
            <DemoExamplePicker
              :label="dialects.exampleLabel"
              :options="exampleOptions"
              :model-value="example"
              @update:model-value="onExampleChange"
            />
          </template>
          <DemoEditor
            class="sqlfluff-demo-grow"
            :filename="scenario.filename"
            :state="editorState"
            :active-ids="activeIds"
            :diff="diffRows"
            :before-code="editorBefore.code"
            :animate-in="applying"
            :min-rows="config || dialects ? rowsOf(step.editorAfter.code) : editorRows"
          >
            <template v-if="isFix" #actions>
              <div class="sqlfluff-demo-views" role="group" aria-label="Compare the file">
                <button
                  v-for="v in VIEWS"
                  :key="v.id"
                  type="button"
                  class="sqlfluff-demo-view"
                  :class="{ 'sqlfluff-demo-view--active': effectiveView === v.id }"
                  :aria-pressed="effectiveView === v.id"
                  :disabled="playing"
                  @click="setView(v.id)"
                >{{ v.label }}</button>
              </div>
            </template>
          </DemoEditor>
          <p v-if="dialects" class="sqlfluff-demo-footer">
            SQLFluff supports {{ DIALECT_COUNT }} dialects. Run <code>sqlfluff dialects</code> to list them.
          </p>
        </div>
        <DemoTerminal :step="step" :typed-chars="typedChars" :visible-lines="visibleLines" :min-rows="terminalRows" :stacked-rows="outputRows" :playing="playing" />
      </div>
    </div>
  </section>
</template>

<style scoped>
.sqlfluff-demo {
  max-width: var(--sqlfluff-content-width);
  margin: 2rem auto;
}

.sqlfluff-demo-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  margin: 0 0 1rem;
}

.sqlfluff-demo-replay {
  padding: 0.25rem 0.75rem;
  color: var(--sqlfluff-color-text);
  font-size: 0.8rem;
  cursor: pointer;
  background: var(--sqlfluff-color-surface);
  border: 1px solid var(--sqlfluff-color-border);
  border-radius: var(--sqlfluff-radius-md);
}

.sqlfluff-demo-replay:hover {
  border-color: var(--sqlfluff-color-accent);
}

/* Narrow screens scroll the tabs sideways rather than push the page wider. The padding keeps the focus ring inside the scroll area. */
.sqlfluff-demo-tabs {
  display: flex;
  gap: 0.25rem;
  min-width: 0;
  padding: 3px;
  overflow-x: auto;
}

.sqlfluff-demo-tab {
  flex: none;
  padding: 0.3rem 0.9rem;
  color: var(--sqlfluff-color-text-muted);
  font-family: var(--sqlfluff-font-mono);
  font-size: 0.85rem;
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--sqlfluff-radius-md);
}

.sqlfluff-demo-tab:hover {
  color: var(--sqlfluff-color-text);
}

.sqlfluff-demo-tab--active {
  color: var(--sqlfluff-color-text);
  background: var(--sqlfluff-color-surface);
  border-color: var(--sqlfluff-color-border);
}

.sqlfluff-demo-tab:focus-visible,
.sqlfluff-demo-view:focus-visible,
.sqlfluff-demo-replay:focus-visible {
  outline: 2px solid var(--sqlfluff-color-focus);
  outline-offset: 2px;
}

.sqlfluff-demo-views {
  display: flex;
  gap: 0.15rem;
}

.sqlfluff-demo-view {
  padding: 0.1rem 0.5rem;
  color: var(--sqlfluff-color-text-muted);
  font-size: 0.72rem;
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--sqlfluff-radius-sm);
}

.sqlfluff-demo-view:hover:not(:disabled) {
  color: var(--sqlfluff-color-text);
}

.sqlfluff-demo-view--active {
  color: var(--sqlfluff-color-text);
  border-color: var(--sqlfluff-color-border-strong);
}

.sqlfluff-demo-view:disabled {
  cursor: default;
  opacity: 0.5;
}

.sqlfluff-demo-title {
  margin: 0 0 1rem;
  padding: 0;
  border: 0;
  font-size: 1.25rem;
  font-weight: 600;
  color: var(--sqlfluff-color-text);
}

.sqlfluff-demo-left {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  min-width: 0;
}

.sqlfluff-demo-grow {
  flex: 1;
}

.sqlfluff-demo-footer {
  margin: 0;
  color: var(--sqlfluff-color-text-muted);
  font-size: 0.8rem;
}

.sqlfluff-demo-footer code {
  color: var(--sqlfluff-color-text);
  background: var(--sqlfluff-color-surface-muted);
}

.sqlfluff-demo-split {
  display: grid;
  grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
  gap: 1rem;
  align-items: stretch;
}

@media (max-width: 479px) {
  .sqlfluff-demo-tabs {
    gap: 0.125rem;
  }

  .sqlfluff-demo-tab {
    padding: 0.3rem 0.45rem;
    font-size: 0.8rem;
  }
}

@media (max-width: 959px) {
  .sqlfluff-demo-split {
    grid-template-columns: minmax(0, 1fr);
  }

  .sqlfluff-demo-left {
    min-height: calc(var(--demo-left-rows) * 1.5 * var(--demo-code-size));
  }
}
</style>
