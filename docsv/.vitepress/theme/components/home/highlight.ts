import { data } from '../../data/demo-highlight.data'
import type { HighlightToken } from '../../data/demo-highlight'

/**
 * Highlighted tokens for one line of `code`, as a list of runs that always
 * concatenate back to the line. Falls back to one plain run if the build-time
 * tokens are missing or do not match, so the text itself is never wrong.
 */
export function highlightedLines(code: string): HighlightToken[][] {
  const lines = code.split('\n')
  const tokens = data[code]
  return lines.map((text, i) => {
    const row = tokens?.[i] ?? []
    return row.map((t) => t.text).join('') === text ? row : [{ text }]
  })
}

export interface Run extends HighlightToken {
  start: number
}

/** The same runs with their column offset in the line, skipping empty runs. */
export function withOffsets(tokens: HighlightToken[]): Run[] {
  const runs: Run[] = []
  let start = 0
  for (const t of tokens) {
    if (t.text) runs.push({ ...t, start })
    start += t.text.length
  }
  return runs
}
