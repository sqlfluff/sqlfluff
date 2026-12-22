/**
 * Headline numbers used by the home page demo and hero. Keep each number here only, so
 * no component or scenario carries its own copy.
 *
 * Verified against SQLFluff 4.6.0 (`sqlfluff rules` and `sqlfluff dialects`). Re-check at each
 * minor release. The home page hero reads these too, through `transformPageData` in `config.ts`.
 */

/** Number of rules listed by `sqlfluff rules`. */
export const RULE_COUNT = 81

/** Number of dialects listed by `sqlfluff dialects`, including `ansi`. */
export const DIALECT_COUNT = 28
