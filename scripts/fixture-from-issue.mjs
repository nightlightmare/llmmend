// Turns an accepted "Broken reply" or "Broken stream" issue into fixture files (promo design
// Q9–Q11, ADR 0016). A maintainer tool: it reads the issue with `gh`, splits the form's body by
// its `### <label>` headings (the labels come from .github/ISSUE_TEMPLATE/<form>.yml), and writes
//
//   Broken reply:  test/fixtures/llm-replies/real-issue-<n>.txt, .expected.json, .meta.json
//   Broken stream: test/fixtures/sse/contrib/issue-<n>.sse, .meta.json
//
// It never overwrites a file without --force. A person still reviews every case for private data
// and for the expected value before it is committed.
//
//   node scripts/fixture-from-issue.mjs <number> [--force]
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parse } from 'yaml'

const ROOT = fileURLToPath(new URL('../', import.meta.url))

/** The forms by the title prefix GitHub gives their issues. */
export const FORMS = {
  'Broken reply: ': 'broken-reply',
  'Broken stream: ': 'broken-stream',
}

/** The values of the stream form's `provider` field that streamLlm accepts. */
const PROVIDERS = new Set(['auto', 'anthropic', 'openai', 'openai-responses', 'gemini'])

/** extractJson's defaults, left out of a fixture's `options`. */
const DEFAULTS = { pick: 'last', repair: 'full', expect: 'any' }

/** The form's fields that have a heading in an issue body, in order: `{ id, label, fenced }`. */
export function formFields(form, root = ROOT) {
  const yaml = parse(readFileSync(join(root, '.github/ISSUE_TEMPLATE', `${form}.yml`), 'utf8'))
  return yaml.body
    .filter((element) => element.type !== 'markdown')
    .map((element) => ({
      id: element.id,
      label: element.attributes.label,
      fenced: Boolean(element.attributes.render),
    }))
}

/**
 * The field values of an issue-form body, by id. Headings are found from the end, so a `### `
 * line inside the reply (the first field) cannot cut it short. Fenced fields lose the fence GitHub
 * adds for `render:`; `_No response_` is empty. A checkboxes field gives its lines as they are.
 */
export function parseBody(body, fields) {
  const text = `\n${body.replace(/\r\n?/g, '\n')}`
  const values = {}
  let end = text.length
  for (const { id, label, fenced } of fields.toReversed()) {
    const heading = `\n### ${label}\n`
    const start = text.lastIndexOf(heading, end - heading.length)
    if (start === -1) throw new Error(`The issue has no "### ${label}" section`)
    let value = text.slice(start + heading.length, end).replace(/^\n+|\n+$/g, '')
    end = start
    if (value === '_No response_') value = ''
    else if (fenced) value = unfence(value)
    values[id] = value
  }
  return values
}

function unfence(value) {
  const lines = value.split('\n')
  const fence = /^(`{3,}|~{3,})[^`]*$/.exec(lines[0] ?? '')?.[1]
  if (!fence || lines.length < 2 || lines.at(-1) !== fence) return value
  return lines.slice(1, -1).join('\n')
}

const checked = (value) => /^- \[[xX]\] /m.test(value)

const json = (value) => `${JSON.stringify(value, null, 2)}\n`

function parseJson(text, what) {
  try {
    return JSON.parse(text)
  } catch (error) {
    throw new Error(`${what} is not valid JSON: ${error.message}`, { cause: error })
  }
}

/**
 * The fixture files for an issue (`{ number, title, body, url }`), by path from the repo root,
 * with notes for the maintainer. Throws when the issue cannot become a fixture.
 */
export function fixtureFiles(issue, root = ROOT) {
  const prefix = Object.keys(FORMS).find((p) => issue.title.startsWith(p))
  if (!prefix)
    throw new Error(
      `#${issue.number} is not a report: its title starts with neither "Broken reply: " nor "Broken stream: "`,
    )
  const form = FORMS[prefix]
  const values = parseBody(issue.body, formFields(form, root))
  if (!checked(values.consent ?? ''))
    throw new Error(`#${issue.number}: the consent box is not checked`)
  const notes = []
  const n = issue.number

  if (form === 'broken-reply') {
    if (!values.reply) throw new Error(`#${n}: the reply is empty`)
    if (!values.expected) throw new Error(`#${n}: the expected value is empty`)
    const expected = { value: parseJson(values.expected, 'The expected value'), issues: [] }
    if (values.call) {
      const call = parseJson(values.call, 'The options')
      const options = {}
      for (const [key, value] of Object.entries(call ?? {})) {
        if (key === 'schema') notes.push('The call had a JSON Schema: a fixture cannot hold one.')
        else if (key in DEFAULTS && DEFAULTS[key] !== value) options[key] = value
      }
      if (Object.keys(options).length) expected.options = options
    }
    const meta = { source: issue.url, model: values.model, version: values.version }
    const base = `test/fixtures/llm-replies/real-issue-${n}`
    notes.push(
      `Fill in the "issues" codes in ${base}.expected.json once the fix lands.`,
      'Run `pnpm parity`: test/fixtures/chunk/estimates.json covers every llm-replies/*.txt.',
    )
    return {
      files: {
        [`${base}.txt`]: values.reply,
        [`${base}.expected.json`]: json(expected),
        [`${base}.meta.json`]: json({ ...clean(meta), synthetic: false }),
      },
      notes,
    }
  }

  if (!values.stream) throw new Error(`#${n}: the stream is empty`)
  const provider = values.provider.trim().toLowerCase()
  if (provider && !PROVIDERS.has(provider))
    notes.push(`"${values.provider}" is not a provider: the tests detect it ('auto').`)
  const meta = {
    source: issue.url,
    server: values.server,
    provider: PROVIDERS.has(provider) ? provider : '',
    version: values.version,
  }
  const base = `test/fixtures/sse/contrib/issue-${n}`
  notes.push(
    `Run \`pnpm vitest run test/sse -u\` to write the snapshot, and check it event by event.`,
  )
  return {
    files: { [`${base}.sse`]: values.stream, [`${base}.meta.json`]: json(clean(meta)) },
    notes,
  }
}

/** Without empty fields, with `synthetic: false` last. */
const clean = (meta) =>
  Object.fromEntries([...Object.entries(meta).filter(([, value]) => value), ['synthetic', false]])

const ghView = (number) =>
  JSON.parse(
    execFileSync('gh', ['issue', 'view', String(number), '--json', 'number,title,body,url'], {
      encoding: 'utf8',
    }),
  )

/** The command line. Returns the exit code; `gh` and `root` are for the tests. */
export function main(argv, { gh = ghView, root = ROOT, log = console.log } = {}) {
  const force = argv.includes('--force')
  const args = argv.filter((arg) => arg !== '--force')
  const number = Number(args[0])
  if (args.length !== 1 || !Number.isInteger(number) || number <= 0) {
    log('Usage: node scripts/fixture-from-issue.mjs <issue number> [--force]')
    return 2
  }
  let result
  try {
    result = fixtureFiles(gh(number), root)
  } catch (error) {
    log(error.message)
    return 1
  }
  const paths = Object.keys(result.files)
  const existing = paths.filter((path) => existsSync(join(root, path)))
  if (existing.length && !force) {
    log(`Already there (use --force to overwrite):\n  ${existing.join('\n  ')}`)
    return 1
  }
  for (const [path, content] of Object.entries(result.files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true })
    writeFileSync(join(root, path), content)
  }
  log(
    [
      'Wrote:',
      ...paths.map((path) => `  ${path}`),
      '',
      'Before you commit:',
      '  - Check every file for keys, names, emails and anything else private.',
      ...result.notes.map((note) => `  - ${note}`),
      '  - Run `pnpm format`, `pnpm test` and, in python/, `uv run pytest`.',
    ].join('\n'),
  )
  return 0
}

if (resolve(process.argv[1] ?? '') === fileURLToPath(import.meta.url))
  process.exitCode = main(process.argv.slice(2))
