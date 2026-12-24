export interface DiffRow {
  kind: 'same' | 'del' | 'add'
  text: string
  /** Zero-based line in the "before" code for removed lines, otherwise in the "after" code. */
  line: number
}

/** Line-based diff (longest common subsequence). Inputs are a handful of lines. */
export function lineDiff(before: string, after: string): DiffRow[] {
  const a = before.split('\n')
  const b = after.split('\n')

  // lcs[i][j] is the common length of a[i:] and b[j:].
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0))
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1])
    }
  }

  const rows: DiffRow[] = []
  let i = 0
  let j = 0
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      rows.push({ kind: 'same', text: b[j], line: j })
      i++
      j++
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      rows.push({ kind: 'del', text: a[i], line: i++ })
    } else {
      rows.push({ kind: 'add', text: b[j], line: j++ })
    }
  }
  while (i < a.length) rows.push({ kind: 'del', text: a[i], line: i++ })
  while (j < b.length) rows.push({ kind: 'add', text: b[j], line: j++ })
  return rows
}
