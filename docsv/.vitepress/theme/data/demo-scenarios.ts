/**
 * Content for the home page demo. This is a simulation: SQLFluff does not run
 * in the browser, so everything here is hand-written data.
 *
 * Terminal output was captured from a real run with SQLFluff 4.6.0 (the
 * current stable release when written). Never invent or reword output. Trim
 * it, or re-capture it with the current release. Re-capture at each minor
 * release.
 *
 * Squiggle spans use 1-based line and column numbers, so each one can be
 * checked against the `L:P` values printed in the terminal output.
 */

export type Tone = 'base' | 'muted' | 'brand' | 'accent' | 'success' | 'warning' | 'error'

export interface Segment {
  text: string
  tone?: Tone
  bold?: boolean
  /** A rule code, such as `LT01`. The terminal links it to the rules reference when the code has a page. */
  rule?: string
}

export interface TermLine {
  segments: Segment[]
  /** Id of the editor span this line describes. */
  marker?: string
}

export interface Span {
  id: string
  line: number
  col: number
  length: number
  kind: 'violation' | 'unparsable'
}

export interface EditorState {
  code: string
  spans?: Span[]
  /** The code contains Jinja tags, which the editor shows de-emphasised. */
  templated?: boolean
}

export interface Step {
  command: string
  lines: TermLine[]
  /** The file before the command runs, when this step needs its own underlines. Defaults to the scenario's `editorBefore`. */
  editorBefore?: EditorState
  /** What the SQL pane shows once the output has printed. */
  editorAfter: EditorState
}

/** One switchable `.sqlfluff` configuration, paired with the run it produces. */
export interface ConfigVariant {
  id: string
  /** Short name shown on the control. */
  label: string
  /** Contents of the `.sqlfluff` file. */
  text: string
  step: Step
}

/** One query that is run under `ansi` and under the dialect it needs. */
export interface DialectExample {
  id: string
  /** Name shown in the example picker. */
  label: string
  /** The dialect the query is written for, as passed to `--dialect`. */
  dialect: string
  /** The run under `--dialect ansi`. */
  ansi: Step
  /** The run under `--dialect <dialect>`. */
  native: Step
}

export interface Scenario {
  id: string
  label: string
  title: string
  filename: string
  /** Milliseconds between output lines (violations) during playback. */
  lineDelay: number
  /**
   * The file as it is before the command runs. A step whose `editorAfter` has
   * different code is a fix: the pane animates from this state to that one,
   * and the before/after toggle and diff view become available.
   */
  editorBefore: EditorState
  /**
   * Every step of the scenario. For a scenario with variants, one per variant, in the same order.
   * For a scenario with dialect examples, the `ansi` then the `native` step of each example, in order.
   */
  steps: Step[]
  /** Present on scenarios whose result depends on a configuration the reader can switch. */
  config?: {
    filename: string
    /** Accessible name of the control that switches the variants. */
    label: string
    variants: ConfigVariant[]
  }
  /** Present on scenarios that run the same query under different dialects. */
  dialects?: {
    /** Accessible name of the control that switches between `ansi` and the example's dialect. */
    label: string
    /** Accessible name of the example picker. */
    exampleLabel: string
    examples: DialectExample[]
  }
}

const seg = (text: string, tone?: Tone, bold?: boolean): Segment => ({ text, tone, bold })

const CONTINUATION = ' '.repeat(23) + '| '

/** One violation as printed by `sqlfluff lint`, wrapped as the CLI wraps it. */
function violation(
  line: number,
  pos: number,
  code: string,
  messageLines: string[],
  marker: string,
): TermLine[] {
  const where = `L:${String(line).padStart(4)} | P:${String(pos).padStart(4)} | `
  return messageLines.map((text, i) => ({
    marker,
    segments:
      i === 0
        ? [seg(where, 'muted'), { ...seg(code.padStart(4), 'warning', true), rule: code }, seg(` | ${text}`)]
        : [seg(CONTINUATION, 'muted'), seg(text)],
  }))
}

const ORDERS_SQL = [
  'select o.id,o.customer_id,Sum(o.amount) total',
  'from orders as o  join customers c on o.customer_id=c.id',
  "where o.status = 'shipped'",
  'group by 1,2',
].join('\n')

const lintSpans: Span[] = [
  { id: 'v1', line: 1, col: 1, length: 6, kind: 'violation' },
  { id: 'v2', line: 1, col: 13, length: 13, kind: 'violation' },
  { id: 'v3', line: 1, col: 27, length: 3, kind: 'violation' },
  { id: 'v4', line: 1, col: 41, length: 5, kind: 'violation' },
  { id: 'v5', line: 2, col: 17, length: 2, kind: 'violation' },
  { id: 'v6', line: 2, col: 19, length: 4, kind: 'violation' },
  { id: 'v7', line: 2, col: 34, length: 1, kind: 'violation' },
]

const lint: Scenario = {
  id: 'lint',
  label: 'lint',
  title: 'Find problems',
  filename: 'orders.sql',
  lineDelay: 200,
  editorBefore: { code: ORDERS_SQL },
  steps: [
    {
      command: 'sqlfluff lint orders.sql --dialect ansi',
      lines: [
        { segments: [seg('== [orders.sql] FAIL', 'error', true)] },
        ...violation(1, 1, 'LT09', [
          'Select targets should be on a new line unless there is',
          'only one select target. [layout.select_targets]',
        ], 'v1'),
        ...violation(1, 13, 'LT01', [
          "Expected single whitespace between comma ',' and naked",
          'identifier. [layout.spacing]',
        ], 'v2'),
        ...violation(1, 27, 'LT01', [
          "Expected single whitespace between comma ',' and",
          'function name identifier. [layout.spacing]',
        ], 'v3'),
        ...violation(1, 41, 'AL02', [
          'Implicit/explicit aliasing of columns. [aliasing.column]',
        ], 'v4'),
        ...violation(2, 17, 'LT01', [
          "Expected only single space before 'join' keyword. Found",
          "'  '. [layout.spacing]",
        ], 'v5'),
        ...violation(2, 19, 'AM05', [
          'Join clauses should be fully qualified. [ambiguous.join]',
        ], 'v6'),
        ...violation(2, 34, 'AL01', [
          'Implicit/explicit aliasing of table. [aliasing.table]',
        ], 'v7'),
        { segments: [seg('...', 'muted')] },
        { segments: [seg('All Finished!', 'success', true)] },
      ],
      editorAfter: { code: ORDERS_SQL, spans: lintSpans },
    },
  ],
}

// Real `sqlfluff fix` result for ORDERS_SQL. Do not tidy it by hand. Every violation is
// fixable, so a second `sqlfluff lint` of this file is clean.
const FIXED_SQL = [
  'select',
  '    o.id,',
  '    o.customer_id,',
  '    Sum(o.amount) as total',
  'from orders as o inner join customers as c on o.customer_id = c.id',
  "where o.status = 'shipped'",
  'group by 1, 2',
].join('\n')

// Positions in ORDERS_SQL, taken from the `L:P` values `sqlfluff fix` prints.
const fixSpansBefore: Span[] = [
  { id: 'f1', line: 1, col: 1, length: 6, kind: 'violation' },
  { id: 'f2', line: 1, col: 13, length: 13, kind: 'violation' },
  { id: 'f3', line: 1, col: 27, length: 3, kind: 'violation' },
  { id: 'f4', line: 1, col: 41, length: 5, kind: 'violation' },
  { id: 'f5', line: 2, col: 17, length: 2, kind: 'violation' },
  { id: 'f6', line: 2, col: 19, length: 4, kind: 'violation' },
  { id: 'f7', line: 2, col: 34, length: 1, kind: 'violation' },
  { id: 'f8', line: 2, col: 52, length: 1, kind: 'violation' },
  { id: 'f9', line: 2, col: 53, length: 1, kind: 'violation' },
  { id: 'f10', line: 4, col: 12, length: 1, kind: 'violation' },
]

const fix: Scenario = {
  id: 'fix',
  label: 'fix',
  title: 'Fix them automatically',
  filename: 'orders.sql',
  lineDelay: 200,
  editorBefore: { code: ORDERS_SQL, spans: fixSpansBefore },
  steps: [
    {
      command: 'sqlfluff fix orders.sql --dialect ansi',
      lines: [
        { segments: [seg('==== finding fixable violations ====', 'muted')] },
        { segments: [seg('== [orders.sql] FAIL', 'error', true)] },
        ...violation(1, 1, 'LT09', [
          'Select targets should be on a new line unless there is',
          'only one select target. [layout.select_targets]',
        ], 'f1'),
        ...violation(1, 13, 'LT01', [
          "Expected single whitespace between comma ',' and naked",
          'identifier. [layout.spacing]',
        ], 'f2'),
        ...violation(1, 27, 'LT01', [
          "Expected single whitespace between comma ',' and",
          'function name identifier. [layout.spacing]',
        ], 'f3'),
        ...violation(1, 41, 'AL02', [
          'Implicit/explicit aliasing of columns. [aliasing.column]',
        ], 'f4'),
        ...violation(1, 41, 'CP01', [
          'Keywords must be consistently lower case.',
          '[capitalisation.keywords]',
        ], 'f4'),
        ...violation(2, 17, 'LT01', [
          "Expected only single space before 'inner' keyword. Found",
          "'  '. [layout.spacing]",
        ], 'f5'),
        { segments: [seg('...', 'muted')] },
        { segments: [seg('== [orders.sql] FIXED', 'success', true)] },
        { segments: [seg('12 fixable linting violations found')] },
      ],
      editorAfter: { code: FIXED_SQL },
    },
  ],
}

const USERS_SQL = ['SELECT', '    id,', '    name', 'FROM users'].join('\n')

// Each variant is a separate real `sqlfluff fix` run, in its own directory, with the `.sqlfluff`
// file shown. The command is the same; only the configuration differs.
const USERS_COMMAND = 'sqlfluff fix users.sql'

const KEYWORDS_LOWER = ['[sqlfluff:rules:capitalisation.keywords]', 'capitalisation_policy = lower']
const COMMAS_LEADING = ['[sqlfluff:layout:type:comma]', 'line_position = leading']

const FIXING = seg('==== finding fixable violations ====', 'muted')
const FAILED = seg('== [users.sql] FAIL', 'error', true)
const FIXED = seg('== [users.sql] FIXED', 'success', true)

const LOWER_SQL = ['select', '    id,', '    name', 'from users'].join('\n')
const LEADING_SQL = ['SELECT', '    id', '    , name', 'FROM users'].join('\n')
const BOTH_SQL = ['select', '    id', '    , name', 'from users'].join('\n')

const k1: Span = { id: 'k1', line: 1, col: 1, length: 6, kind: 'violation' }
const k2: Span = { id: 'k2', line: 4, col: 1, length: 4, kind: 'violation' }
const c1: Span = { id: 'c1', line: 2, col: 7, length: 1, kind: 'violation' }

const rulesVariants: ConfigVariant[] = [
  {
    id: 'lowercase',
    label: 'Lowercase keywords',
    text: ['[sqlfluff]', 'dialect = ansi', '', ...KEYWORDS_LOWER].join('\n'),
    step: {
      command: USERS_COMMAND,
      editorBefore: { code: USERS_SQL, spans: [k1, k2] },
      lines: [
        { segments: [FIXING] },
        { segments: [FAILED] },
        ...violation(1, 1, 'CP01', [
          'Keywords must be consistently lower case.',
          '[capitalisation.keywords]',
        ], 'k1'),
        ...violation(4, 1, 'CP01', [
          'Keywords must be consistently lower case.',
          '[capitalisation.keywords]',
        ], 'k2'),
        { segments: [FIXED] },
        { segments: [seg('2 fixable linting violations found')] },
      ],
      editorAfter: { code: LOWER_SQL },
    },
  },
  {
    id: 'leading-commas',
    label: 'Leading commas',
    text: ['[sqlfluff]', 'dialect = ansi', '', ...COMMAS_LEADING].join('\n'),
    step: {
      command: USERS_COMMAND,
      editorBefore: { code: USERS_SQL, spans: [c1] },
      lines: [
        { segments: [FIXING] },
        { segments: [FAILED] },
        ...violation(2, 7, 'LT04', [
          "Found trailing comma ','. Expected only leading near",
          'line breaks. [layout.commas]',
        ], 'c1'),
        { segments: [FIXED] },
        { segments: [seg('1 fixable linting violations found')] },
      ],
      editorAfter: { code: LEADING_SQL },
    },
  },
  {
    id: 'both',
    label: 'Both',
    text: ['[sqlfluff]', 'dialect = ansi', '', ...KEYWORDS_LOWER, '', ...COMMAS_LEADING].join('\n'),
    step: {
      command: USERS_COMMAND,
      editorBefore: { code: USERS_SQL, spans: [k1, c1, k2] },
      lines: [
        { segments: [FIXING] },
        { segments: [FAILED] },
        ...violation(1, 1, 'CP01', [
          'Keywords must be consistently lower case.',
          '[capitalisation.keywords]',
        ], 'k1'),
        ...violation(2, 7, 'LT04', [
          "Found trailing comma ','. Expected only leading near",
          'line breaks. [layout.commas]',
        ], 'c1'),
        ...violation(4, 1, 'CP01', [
          'Keywords must be consistently lower case.',
          '[capitalisation.keywords]',
        ], 'k2'),
        { segments: [FIXED] },
        { segments: [seg('3 fixable linting violations found')] },
      ],
      editorAfter: { code: BOTH_SQL },
    },
  },
]

const rules: Scenario = {
  id: 'rules',
  label: 'rules',
  title: 'Configure to your standards',
  filename: 'users.sql',
  lineDelay: 200,
  editorBefore: { code: USERS_SQL },
  steps: rulesVariants.map((v) => v.step),
  config: { filename: '.sqlfluff', label: 'Team standard', variants: rulesVariants },
}

const DIALECT_FILE = 'query.sql'
const WARNING =
  "WARNING: Parsing errors found and dialect is set to 'ansi'. Have you configured your dialect correctly?"

const lintCommand = (dialect: string) => `sqlfluff lint ${DIALECT_FILE} --dialect ${dialect}`

/** The two runs of one query: `ansi` cannot parse part of it, the right dialect can. */
function dialectExample(
  id: string,
  label: string,
  dialect: string,
  code: string,
  /** The `PRS` violations `ansi` reports, each with the span it marks. */
  unparsable: { line: number; col: number; length: number; message: string[] }[],
): DialectExample {
  const spans: Span[] = unparsable.map((u, i) => ({
    id: `p${i + 1}`,
    line: u.line,
    col: u.col,
    length: u.length,
    kind: 'unparsable',
  }))
  return {
    id,
    label,
    dialect,
    ansi: {
      command: lintCommand('ansi'),
      lines: [
        { segments: [seg(`== [${DIALECT_FILE}] FAIL`, 'error', true)] },
        ...unparsable.flatMap((u, i) => violation(u.line, u.col, 'PRS', u.message, `p${i + 1}`)),
        { segments: [seg(WARNING, 'warning')] },
        { segments: [seg('All Finished!', 'success', true)] },
      ],
      // The query differs per example, so it is not a fix of the scenario's `editorBefore`.
      editorBefore: { code },
      editorAfter: { code, spans },
    },
    native: {
      command: lintCommand(dialect),
      lines: [{ segments: [seg('All Finished!', 'success', true)] }],
      editorBefore: { code },
      editorAfter: { code },
    },
  }
}

const QUALIFY_SQL = [
  'SELECT name',
  'FROM users',
  'QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY ts DESC) = 1',
].join('\n')

const ARRAY_AGG_SQL = ['SELECT ARRAY_AGG(`user id` IGNORE NULLS) AS ids', 'FROM `shop.users`'].join('\n')

const SEMI_STRUCTURED_SQL = ['SELECT data:user.name::string AS user_name', 'FROM events'].join('\n')

// Each pair is two real runs of the same file. The spans are the `PRS` positions, and the
// length of each is the unparsable text quoted in the message.
const dialectExamples: DialectExample[] = [
  dialectExample('qualify', 'Snowflake: QUALIFY', 'snowflake', QUALIFY_SQL, [
    {
      line: 3,
      col: 1,
      length: 64,
      message: [
        "Line 3, Position 1: Found unparsable section: 'QUALIFY",
        "ROW_NUMBER() OVER (PARTITION BY id ORDER BY ts DESC) =",
        "1'. Expected: Nothing here. Found <WordSegment: ([L:  3,",
        "P:  1]) 'QUALIFY'>",
      ],
    },
  ]),
  dialectExample('array-agg', 'BigQuery: IGNORE NULLS', 'bigquery', ARRAY_AGG_SQL, [
    {
      line: 1,
      col: 17,
      length: 31,
      message: [
        "Line 1, Position 17: Found unparsable section: '(`user",
        "id` IGNORE NULLS) AS ids'. Expected: Nothing here. Found",
        "<CodeSegment: ([L:  1, P: 17]) '('>",
      ],
    },
    {
      line: 2,
      col: 1,
      length: 17,
      message: [
        "Line 2, Position 1: Found unparsable section: 'FROM",
        "`shop.users`'. Expected: Nothing here. Found",
        "<WordSegment: ([L:  2, P:  1]) 'FROM'>",
      ],
    },
  ]),
  dialectExample('semi-structured', 'Snowflake: data:user.name', 'snowflake', SEMI_STRUCTURED_SQL, [
    {
      line: 1,
      col: 12,
      length: 31,
      message: [
        "Line 1, Position 12: Found unparsable section:",
        "':user.name::string AS user_name'. Expected: Nothing",
        "here. Found <CodeSegment: ([L:  1, P: 12]) ':'>",
      ],
    },
  ]),
]

const dialects: Scenario = {
  id: 'dialects',
  label: 'dialects',
  title: 'Speaks your dialect',
  filename: DIALECT_FILE,
  lineDelay: 200,
  editorBefore: { code: QUALIFY_SQL },
  steps: dialectExamples.flatMap((e) => [e.ansi, e.native]),
  dialects: { label: 'Dialect', exampleLabel: 'Example query', examples: dialectExamples },
}

// Jinja is rendered before linting, but positions in the output are in this source file, so
// each span below is where the `L:P` in the output points, with the tags still in place.
const TEMPLATED_SQL = [
  'select id,amount',
  "from {{ ref('orders') }}",
  "{% if var('only_paid', true) %}where paid{% endif %}",
].join('\n')

// Real `sqlfluff fix` result for TEMPLATED_SQL: the tags are untouched.
const TEMPLATED_FIXED_SQL = [
  'select',
  '    id,',
  '    amount',
  "from {{ ref('orders') }}",
  "{% if var('only_paid', true) %}where paid{% endif %}",
].join('\n')

const templating: Scenario = {
  id: 'templating',
  label: 'templating',
  title: 'Understands Jinja and dbt',
  filename: 'm.sql',
  lineDelay: 200,
  editorBefore: {
    code: TEMPLATED_SQL,
    templated: true,
    spans: [
      { id: 't1', line: 1, col: 1, length: 6, kind: 'violation' },
      { id: 't2', line: 1, col: 11, length: 6, kind: 'violation' },
    ],
  },
  steps: [
    {
      command: 'sqlfluff fix m.sql --dialect ansi',
      lines: [
        { segments: [seg('==== finding fixable violations ====', 'muted')] },
        { segments: [seg('== [m.sql] FAIL', 'error', true)] },
        ...violation(1, 1, 'LT09', [
          'Select targets should be on a new line unless there is',
          'only one select target. [layout.select_targets]',
        ], 't1'),
        ...violation(1, 11, 'LT01', [
          "Expected single whitespace between comma ',' and naked",
          'identifier. [layout.spacing]',
        ], 't2'),
        { segments: [seg('== [m.sql] FIXED', 'success', true)] },
        { segments: [seg('2 fixable linting violations found')] },
      ],
      editorAfter: { code: TEMPLATED_FIXED_SQL, templated: true },
    },
  ],
}

export const scenarios: Scenario[] = [lint, fix, rules, dialects, templating]
