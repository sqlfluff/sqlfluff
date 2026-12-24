/**
 * Where a rule code lives in the rules reference. Each page of
 * `reference/rules/` is one rule category, named after the code prefix.
 * A code with an unknown prefix (such as the `PRS` parse error) has no page.
 */
const RULE_PAGES: Record<string, string> = {
  AL: 'aliasing',
  AM: 'ambiguous',
  BQ: 'bigquery',
  CP: 'capitalisation',
  CV: 'convention',
  JJ: 'jinja',
  LT: 'layout',
  OR: 'oracle',
  PG: 'postgres',
  RF: 'references',
  ST: 'structure',
  TQ: 'tsql',
}

/**
 * The docs-relative path of a rule's section, such as
 * `/reference/rules/layout.html#lt01`. Pass it through `withBase` so the link
 * follows the version the page is published under.
 */
export function rulePath(code: string): string | undefined {
  const page = RULE_PAGES[code.slice(0, 2)]
  return page && /^[A-Z]{2}\d{2}$/.test(code)
    ? `/reference/rules/${page}.html#${code.toLowerCase()}`
    : undefined
}
