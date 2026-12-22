// CI check: runs the script against a stand-in server (no model, no network). The first reply is
// a stream recorded from the llama.cpp server with a reasoning model; the second is a sloppy JSON
// reply of the kind small models write.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { mockProvider } from '../mock-fetch.ts'

const recorded = readFileSync(
  new URL('../../test/fixtures/sse/llamacpp/reasoning.sse', import.meta.url),
  'utf8',
)
const provider = mockProvider(
  "Sure! Here they are:\n```json\n{'colors': ['red', 'yellow', 'blue',]}\n```",
  { recorded: [recorded] },
)
globalThis.fetch = provider.fetch
process.env.BASE_URL = 'http://localhost:8080/v1'

// Capture what the script prints.
let out = ''
const write = process.stdout.write.bind(process.stdout)
process.stdout.write = ((chunk: string) => ((out += chunk), true)) as typeof process.stdout.write
const log = console.log
console.log = (...args: unknown[]) => {
  out += `${args.map((a) => (typeof a === 'string' ? a : JSON.stringify(a))).join(' ')}\n`
}
try {
  await import('./src/main.ts')
} finally {
  process.stdout.write = write
  console.log = log
}

assert.equal(provider.requests.length, 2)
for (const request of provider.requests) {
  assert.equal(request.url, 'http://localhost:8080/v1/chat/completions')
  const body = (await request.json()) as Record<string, unknown>
  assert.equal(body.model, 'qwen2.5:3b')
  assert.deepEqual(body.stream_options, { include_usage: true })
}
// Reasoning dimmed, the answer plain, usage from the last chunk (llama.cpp's `timings` ignored).
const dim = (text: string) => `\x1b[2m${text}\x1b[0m`
assert.ok(out.startsWith(dim('Okay') + dim(',')))
assert.ok(out.includes(`${dim('.\n')}\n\n391\n`))
assert.match(out, /tokens in: 28, out: 319/)
// The JSON, repaired, and what was repaired.
assert.match(out, /value: \{"colors":\["red","yellow","blue"\]\}/)
for (const code of ['stripped_wrapper', 'single_quotes', 'trailing_comma'])
  assert.match(out, new RegExp(code))

console.log('local example ok: streamed a recorded llama.cpp reasoning reply, repaired the JSON')
