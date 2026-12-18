// Measures the per-message overheads of `estimateMessageTokens` and records exact counts of the trim
// fixtures' histories, into test/fixtures/messages/counts/<tokenizer>.json, for
// test/messages/accuracy.test.ts. Each tokenizer is measured on its Provider's free counting
// endpoint: `claude` on Anthropic's count_tokens (Bedrock, AWS CLI login), `gemini` on Gemini's
// countTokens (GEMINI_API_KEY), `o200k` on OpenAI's responses/input_tokens (OPENAI_API_KEY). Keys
// come from the environment or .env. Rerun after changing the trim fixtures:
//   pnpm build && node scripts/record-message-counts.mjs [claude] [gemini] [o200k]
//
// - Overheads: N user/model exchanges of one word (then one user word), N = 1…8, counted whole
//   minus their text; the least-squares slope over the number of messages is the `message`
//   overhead. Then N tool calls with their results: the slope of what is left after the text and
//   the rounded `message` overhead, over the number of tool parts, is the `toolPart` overhead.
// - Histories: every trim fixture whole and as each case keeps it (the fixtures' `kept`, which
//   test/messages/trim.test.ts checks against trimHistory), converted into the endpoint's shape
//   (scripts/message-counts.mjs). The count is the history's tokens without the request's framing
//   and tool definitions: the same request with only a one-word user message is taken off.
// - Validity: the endpoints reject orphaned tool calls and results, so every trimmed history
//   accepted proves the cut rules on the real APIs. Any 4xx fails the run and writes nothing.
//   Histories with orphans in the fixture's own input (on purpose) are skipped and logged.
import { readdir, readFile, writeFile, mkdir } from 'node:fs/promises'
import { getEncoding } from 'js-tiktoken'
import { estimateMessageTokens } from '../dist/messages/index.js'
import {
  TAIL,
  TARGETS,
  exactTokens,
  exchanges,
  fitLine,
  fromNeutral,
  histories,
  needsTail,
  requestBody,
  textTokens,
  textsOf,
  toNeutral,
  toolExchanges,
  toolsOf,
} from './message-counts.mjs'
import {
  CLAUDE_MODEL,
  GEMINI_MODEL,
  OPENAI_MODEL,
  claude,
  countClaude,
  countGemini,
  countOpenAI,
  gemini,
  pool,
} from './token-apis.mjs'

const fixtures = new URL('../test/fixtures/messages/', import.meta.url)
const o200k = getEncoding('o200k_base')

// Per tokenizer: the model, a counter of request bodies and an exact counter of one text.
const tokenizers = {
  claude: [CLAUDE_MODEL, countClaude, claude],
  gemini: [GEMINI_MODEL, countGemini, gemini],
  o200k: [OPENAI_MODEL, countOpenAI, async (text) => o200k.encode(text).length],
}
const chosen = process.argv.slice(2)
for (const name of chosen)
  if (!Object.hasOwn(tokenizers, name)) throw new Error(`unknown tokenizer: ${name}`)

const trim = []
for (const file of (await readdir(new URL('trim/', fixtures))).toSorted())
  trim.push([file, JSON.parse(await readFile(new URL(`trim/${file}`, fixtures), 'utf8'))])
const byName = new Map(
  trim.map(([file, f]) => [file.replace(/\.json$/, ''), toNeutral(f.messages)]),
)

const records = new Map()
const failures = []

for (const [tokenizer, [model, countRequest, countText]] of Object.entries(tokenizers)) {
  if (chosen.length && !chosen.includes(tokenizer)) continue
  const target = TARGETS[tokenizer]
  const count = (neutral, tools) =>
    countRequest(requestBody(target, fromNeutral(neutral, target), tools, model))

  /** The exact tokens of each message's text as the estimate walks it, summed. */
  const text = async (messages) => {
    const texts = [
      ...new Set(messages.flatMap((m) => textsOf(m, estimateMessageTokens, tokenizer))),
    ]
    const counts = await pool(texts, 8, countText)
    const exact = new Map(texts.map((t, i) => [t, counts[i]]))
    return messages.reduce(
      (sum, m) => sum + textTokens(m, estimateMessageTokens, tokenizer, exact),
      0,
    )
  }

  /** Points (x, count − text − x0 · perMessage) of a probe for N = 1…8; x0 = its messages. */
  const probe = (make, x, perMessage) =>
    pool([1, 2, 3, 4, 5, 6, 7, 8], 4, async (n) => {
      const neutral = make(n)
      const messages = fromNeutral(neutral, target)
      const [total, words] = await Promise.all([count(neutral, toolsOf(neutral)), text(messages)])
      return [x(messages, n), total - words - messages.length * perMessage]
    })

  const messageFit = fitLine(await probe(exchanges, (messages) => messages.length, 0))
  const message = Math.round(messageFit.slope)
  const toolFit = fitLine(await probe(toolExchanges, (_, n) => 2 * n, message))
  const toolPart = Math.round(toolFit.slope)
  console.log(
    `${tokenizer}: message ${messageFit.slope.toFixed(2)}, toolPart ${toolFit.slope.toFixed(2)}`,
  )
  if (toolPart < 0) console.warn(`${tokenizer}: negative toolPart overhead, check the walk`)

  // The count of the one-word base request, per fixture, with the fixture's tools.
  const bases = new Map()
  const base = (fixture) => {
    if (!bases.has(fixture)) bases.set(fixture, count([TAIL], toolsOf(byName.get(fixture))))
    return bases.get(fixture)
  }

  const recorded = await pool(histories(trim), 4, async (history) => {
    if (history.skip) {
      console.log(`${tokenizer}: ${history.name}: skipped (${history.skip})`)
      return
    }
    const neutral = byName.get(history.fixture)
    const kept = history.kept.map((i) => neutral[i])
    const tailed = needsTail(kept)
    let total
    try {
      total = await count(tailed ? [...kept, TAIL] : kept, toolsOf(neutral))
    } catch (error) {
      if (!(error.status >= 400 && error.status < 500)) throw error
      failures.push(`${tokenizer}: ${history.name}: ${error.message}`)
      console.log(`${tokenizer}: ${history.name}: REJECTED`)
      return
    }
    const tokens = exactTokens(total, await base(history.fixture), tailed, message)
    console.log(`${tokenizer}: ${history.name}: accepted, ${tokens} tokens`)
    return { name: history.name, tokens, messages: fromNeutral(kept, target) }
  })

  records.set(tokenizer, {
    model,
    date: new Date().toISOString().slice(0, 10),
    overhead: { message, toolPart },
    fit: { message: messageFit, toolPart: toolFit },
    histories: recorded.filter(Boolean),
  })
}

if (failures.length) {
  console.error(`\n${failures.length} histories rejected, nothing written:\n${failures.join('\n')}`)
  process.exit(1)
}
await mkdir(new URL('counts/', fixtures), { recursive: true })
for (const [tokenizer, record] of records) {
  await writeFile(
    new URL(`counts/${tokenizer}.json`, fixtures),
    JSON.stringify(record, null, 1) + '\n',
  )
  console.log(`wrote test/fixtures/messages/counts/${tokenizer}.json`)
}
