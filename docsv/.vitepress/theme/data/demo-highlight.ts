/** A highlighted run of text. Colours are CSS values for the light and dark site themes. */
export interface HighlightToken {
  text: string
  light?: string
  dark?: string
}

/** Highlighted lines for each SQL string and config text in the demo data, keyed by the code itself. */
export type HighlightedCode = Record<string, HighlightToken[][]>
