// Format drift check: replays the streaming cases of local servers against a running server and
// compares the fresh streams with the recorded fixtures. See fixtures/requests/README.md.
//   node scripts/drift.mjs [--suite <dir>]... [--append] [<suite>/<case>...]
// Without --suite it runs the Ollama suites. Case filters match `<suite>/<case>` by prefix.
// --append adds to drift-report.md instead of replacing it (one run per llama.cpp model group).
import { existsSync } from 'node:fs'
import { appendFile, readdir, readFile, writeFile } from 'node:fs/promises'
import { streamLlm } from '../dist/sse/index.js'
import { knownFields, newFields, payloadPaths } from './drift-fields.mjs'

const root = new URL('../', import.meta.url)
const ollama = ['OLLAMA_BASE_URL', 'http://localhost:11434']
const ollamaVersion = async (base) =>
  `Ollama ${(await fetch(`${base}/api/version`).then((r) => r.json())).version}`
// Each API the fixtures were recorded from, where its server listens, and the adapter that reads it.
const suites = {
  ollama: {
    path: '/v1/chat/completions',
    provider: 'openai',
    base: ollama,
    version: ollamaVersion,
  },
  'ollama-responses': {
    path: '/v1/responses',
    provider: 'openai-responses',
    base: ollama,
    version: ollamaVersion,
  },
  llamacpp: {
    path: '/v1/chat/completions',
    provider: 'openai',
    base: ['LLAMACPP_BASE_URL', 'http://localhost:8080'],
    version: async (base) => {
      const props = await fetch(`${base}/props`).then((r) => r.json())
      return `llama.cpp ${props.build_info}, ${props.model_path?.split('/').at(-1)}`
    },
  },
  vllm: {
    path: '/v1/chat/completions',
    provider: 'openai',
    base: ['VLLM_BASE_URL', 'http://localhost:8000'],
  },
  lmstudio: {
    path: '/v1/chat/completions',
    provider: 'openai',
    base: ['LMSTUDIO_BASE_URL', 'http://localhost:1234'],
  },
}
const baseUrl = (suite) => process.env[suite.base[0]] ?? suite.base[1]

const args = process.argv.slice(2)
const selected = args.flatMap((a, i) => (args[i - 1] === '--suite' ? [a] : []))
const filters = args.filter((a, i) => !a.startsWith('--') && args[i - 1] !== '--suite')
const append = args.includes('--append')
for (const dir of selected) if (!suites[dir]) throw new Error(`unknown suite "${dir}"`)

function check(events, expectEvents) {
  const problems = []
  const done = events.filter((e) => e.type === 'done')
  if (done.length !== 1 || events.at(-1)?.type !== 'done')
    problems.push('`done` is not once and last')
  const stop = done[0]?.stopReason
  if (stop === 'error' || stop === 'unknown') problems.push(`stopped with \`${stop}\``)
  const started = new Set()
  for (const e of events) {
    if (e.type === 'tool_call_start') started.add(e.index)
    if (e.type === 'tool_call_delta' && !started.has(e.index))
      problems.push(`\`tool_call_delta\` for Block ${e.index} before its start`)
    if (e.type === 'other') problems.push(`\`other\` event: \`${e.raw.data.slice(0, 200)}\``)
    if (e.type === 'error') problems.push(`\`error\` event: ${e.message}`)
  }
  const types = new Set(events.map((e) => e.type))
  for (const type of expectEvents ?? []) if (!types.has(type)) problems.push(`no \`${type}\` event`)
  return problems
}

// Per API: the fields of all its recorded fixtures, read once.
const knownBySuite = {}

async function run({ suite, request }) {
  const response = await fetch(`${baseUrl(suite)}${suite.path}`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(request.body),
    signal: AbortSignal.timeout(600_000),
  })
  if (!response.ok) return [`HTTP ${response.status}: ${await response.text()}`]
  const [forEvents, forPaths] = response.body.tee()
  const fresh = payloadPaths(forPaths)
  const events = []
  for await (const event of streamLlm(forEvents, { provider: suite.provider })) events.push(event)
  const problems = check(events, request.expectEvents)

  knownBySuite[suite.dir] ??= knownFields(new URL(`test/fixtures/sse/${suite.dir}/`, root))
  const known = await knownBySuite[suite.dir]
  for (const path of newFields(await fresh, known)) problems.push(`new field \`${path}\``)
  return problems
}

const cases = []
for (const dirName of selected.length ? selected : ['ollama', 'ollama-responses']) {
  const suite = { dir: dirName, ...suites[dirName] }
  const dir = new URL(`fixtures/requests/${dirName}/`, root)
  for (const file of (await readdir(dir)).filter((f) => f.endsWith('.json')).toSorted()) {
    const request = JSON.parse(await readFile(new URL(file, dir), 'utf8'))
    const name = file.slice(0, -'.json'.length)
    const id = `${dirName}/${name}`
    if (filters.length && !filters.some((f) => id.startsWith(f))) continue
    if (request.save !== 'reply') cases.push({ suite, name, request })
  }
}

const report = []
for (const suite of new Set(cases.map((c) => c.suite.version && c.suite)))
  if (suite)
    report.push(await suite.version(baseUrl(suite)).catch((e) => `${suite.dir}: ${e.message}`))
report.push('')
let failed = false
for (const c of cases) {
  const id = `${c.suite.dir}/${c.name}`
  const problems = await run(c).catch((error) => [`request failed: ${error.message}`])
  if (process.env.DRIFT_FORCE_FAILURE === 'true' && c === cases[0])
    problems.push('forced failure (`workflow_dispatch` input)')
  failed ||= problems.length > 0
  report.push(`- **${id}**: ${problems.length ? 'drift' : 'ok'}`)
  for (const problem of problems) report.push(`  - ${problem}`)
  console.log(`${problems.length ? 'drift' : 'ok   '} ${id}`)
  for (const problem of problems) console.log(`      ${problem}`)
}
const out = new URL('drift-report.md', root)
const text = report.join('\n') + '\n'
if (append && existsSync(out)) await appendFile(out, '\n' + text)
else await writeFile(out, text)
if (failed) process.exitCode = 1
