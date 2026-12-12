import { computed, onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import type { Step } from '../../data/demo-scenarios'

/** Typing speed for the command, in milliseconds per character. */
const CHAR_DELAY = 18
/** Pause between the command finishing and the first output line. */
const COMMAND_PAUSE = 250
/** Pause between a scenario finishing and the next tab starting. */
const ADVANCE_DELAY = 1500
/** How long the fix animation runs, after which its animation class is dropped. */
const APPLY_ANIMATION = 1000
/** Share of the demo that must be visible before playback starts. */
const VISIBLE_THRESHOLD = 0.2

/**
 * Drives the typed-command / staggered-output playback of one step.
 *
 * The state starts at "everything shown", so server-rendered HTML, no-JS
 * readers, reduced-motion readers and a failed observer all see the final
 * state. Playback only ever resets that state from the client.
 *
 * Output lines that belong to one violation (same marker) appear together.
 * `onComplete` runs `ADVANCE_DELAY` after playback ends, and never when motion
 * is reduced. Starting another playback cancels it.
 */
export function useDemoPlayback(
  step: Ref<Step>,
  lineDelay: Ref<number>,
  root: Ref<HTMLElement | null>,
  onComplete?: () => void,
) {
  const lineCount = computed(() => step.value.lines.length)

  // Number of lines at which a new group of output starts.
  const groupEnds = computed(() => {
    const lines = step.value.lines
    const ends: number[] = []
    lines.forEach((line, i) => {
      const next = lines[i + 1]
      if (!next || next.marker === undefined || next.marker !== line.marker) ends.push(i + 1)
    })
    return ends
  })

  const typedChars = ref(step.value.command.length)
  const visibleLines = ref(lineCount.value)
  const playing = ref(false)
  const canReplay = ref(false)
  /** True while the fixed code is fading in, after the output has finished. */
  const applying = ref(false)

  const activeSpanIds = computed<Set<string> | undefined>(() => {
    if (!playing.value) return undefined
    const ids = new Set<string>()
    step.value.lines.slice(0, visibleLines.value).forEach((l) => l.marker && ids.add(l.marker))
    return ids
  })

  let timers: ReturnType<typeof setTimeout>[] = []
  let observer: IntersectionObserver | undefined
  let started = false

  function clearTimers() {
    timers.forEach(clearTimeout)
    timers = []
  }

  function later(fn: () => void, ms: number) {
    timers.push(setTimeout(fn, ms))
  }

  function showFinal() {
    clearTimers()
    typedChars.value = step.value.command.length
    visibleLines.value = lineCount.value
    playing.value = false
    applying.value = false
  }

  function prefersReducedMotion() {
    return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  }

  function play() {
    // A deliberate play makes the scroll trigger redundant.
    started = true
    observer?.disconnect()
    observer = undefined
    if (prefersReducedMotion()) {
      showFinal()
      return
    }
    clearTimers()
    playing.value = true
    applying.value = false
    typedChars.value = 0
    visibleLines.value = 0

    const command = step.value.command
    for (let i = 1; i <= command.length; i++) {
      later(() => {
        typedChars.value = i
      }, i * CHAR_DELAY)
    }

    const outputStart = command.length * CHAR_DELAY + COMMAND_PAUSE
    groupEnds.value.forEach((end, i) => {
      later(() => {
        visibleLines.value = end
        if (end === lineCount.value) {
          applying.value = true
          later(() => {
            applying.value = false
          }, APPLY_ANIMATION)
        }
      }, outputStart + i * lineDelay.value)
    })

    // Leave "playing" mode once everything is shown; the final state is the resting state.
    const done = outputStart + groupEnds.value.length * lineDelay.value
    later(() => {
      playing.value = false
    }, done)
    if (onComplete) later(onComplete, done + ADVANCE_DELAY)
  }

  onMounted(() => {
    if (prefersReducedMotion() || !('IntersectionObserver' in window) || !root.value) return
    canReplay.value = true
    observer = new IntersectionObserver(
      (entries) => {
        if (started || !entries.some((e) => e.isIntersecting)) return
        started = true
        observer?.disconnect()
        observer = undefined
        play()
      },
      { threshold: VISIBLE_THRESHOLD },
    )
    observer.observe(root.value)
  })

  onBeforeUnmount(() => {
    observer?.disconnect()
    observer = undefined
    clearTimers()
  })

  return { typedChars, visibleLines, activeSpanIds, playing, applying, canReplay, play }
}
