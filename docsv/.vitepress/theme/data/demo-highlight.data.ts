/**
 * Build-time syntax highlighting for the home page demo. Runs in Node only, so
 * the highlighter never reaches the browser: the page receives plain per-line
 * tokens. Every SQL string and `.sqlfluff` text (as INI) in `demo-scenarios.ts`
 * is highlighted, so adding a scenario needs no change here.
 */
import { resolve } from 'node:path'
import { createMarkdownRenderer } from 'vitepress'
import { CODE_THEMES } from '../../code-themes.ts'
import { scenarios } from './demo-scenarios.ts'
import type { HighlightedCode, HighlightToken } from './demo-highlight'

const ENTITIES: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" }

function decode(text: string): string {
  return text.replace(/&(?:#x([0-9a-f]+)|#(\d+)|(\w+));/gi, (match, hex, dec, name) => {
    if (hex) return String.fromCodePoint(parseInt(hex, 16))
    if (dec) return String.fromCodePoint(parseInt(dec, 10))
    return ENTITIES[name] ?? match
  })
}

function parseLine(lineHtml: string): HighlightToken[] {
  const tokens: HighlightToken[] = []
  for (const [, style, text] of lineHtml.matchAll(/<span style="([^"]*)">([^<]*)<\/span>/g)) {
    tokens.push({
      text: decode(text),
      light: /--shiki-light:([^;"]+)/.exec(style)?.[1],
      dark: /--shiki-dark:([^;"]+)/.exec(style)?.[1],
    })
  }
  return tokens
}

/** Every string to highlight, with its language. The result is keyed by the text alone. */
function allCode(): Map<string, string> {
  const codes = new Map<string, string>()
  for (const sc of scenarios) {
    codes.set(sc.editorBefore.code, 'sql')
    for (const step of sc.steps) {
      if (step.editorBefore) codes.set(step.editorBefore.code, 'sql')
      codes.set(step.editorAfter.code, 'sql')
    }
    // `.sqlfluff` files are INI.
    for (const variant of sc.config?.variants ?? []) codes.set(variant.text, 'ini')
  }
  return codes
}

declare const data: HighlightedCode

export { data }

export default {
  // Edits to the scenarios re-run the loader in dev.
  watch: ['./demo-scenarios.ts'],
  async load(): Promise<HighlightedCode> {
    const md = await createMarkdownRenderer(resolve(process.cwd()), { theme: CODE_THEMES })
    const result: HighlightedCode = {}
    for (const [code, lang] of allCode()) {
      const html = await md.renderAsync(`\`\`\`${lang}\n${code}\n\`\`\``)
      const lines = [...html.matchAll(/<span class="line">(.*?)<\/span>(?=\n<span class="line">|<\/code>)/g)]
      result[code] = lines.map((m) => parseLine(m[1]))
    }
    return result
  },
}
