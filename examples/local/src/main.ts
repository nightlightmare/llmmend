// A local model behind an OpenAI-compatible server (Ollama by default): stream one reply with its
// reasoning dimmed, then ask for JSON and extract it, with a report of what was repaired.
//   BASE_URL=http://localhost:8080/v1 MODEL=qwen3-1.7b node src/main.ts    (llama.cpp server)
import { extractJson } from 'llmmend/json'
import { collectText, streamLlm } from 'llmmend/sse'

const BASE_URL = process.env.BASE_URL ?? 'http://localhost:11434/v1'
const MODEL = process.env.MODEL ?? 'qwen2.5:3b'

async function chat(content: string): Promise<Response> {
  const response = await fetch(`${BASE_URL}/chat/completions`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      model: MODEL,
      stream: true,
      // Without this, the servers send no token usage.
      stream_options: { include_usage: true },
      messages: [{ role: 'user', content }],
    }),
  })
  if (!response.ok) throw new Error(`${BASE_URL} answered ${response.status}`)
  return response
}

// 1. One stream, whichever server: reasoning arrives as `reasoning` events, the answer as `text`.
const stream = await chat('What is 17 * 23? Think briefly, then answer with the number only.')
let thinking = false
for await (const ev of streamLlm(stream)) {
  if (ev.type === 'reasoning') process.stdout.write(`\x1b[2m${ev.text}\x1b[0m`)
  if (ev.type === 'text') process.stdout.write(`${thinking ? '\n\n' : ''}${ev.text}`)
  thinking = ev.type === 'reasoning'
  if (ev.type === 'usage') console.log(`\n\ntokens in: ${ev.inputTokens}, out: ${ev.outputTokens}`)
  if (ev.type === 'error') console.error(`\nerror: ${ev.message}`)
}

// 2. Small models wrap JSON in prose or fences and slip on commas and quotes: extractJson repairs
// that and says what it fixed.
const { text } = await collectText(
  await chat('The three primary colors as JSON: {"colors": [...]}'),
)
const result = extractJson(text)
if (result.ok) console.log('value:', JSON.stringify(result.value), '\nissues:', result.issues)
else console.log(`no JSON (${result.error}) in:\n${text}`)
