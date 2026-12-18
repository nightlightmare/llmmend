// Time to trim a long agent history. Kept out of coverage runs (see vitest.config.ts), where
// instrumentation makes timings meaningless.
import { describe, expect, it } from 'vitest'
import { estimateTokens } from '../../src/chunk/index'
import { trimHistory } from '../../src/messages/index'

// 2,000 Chat Completions messages, 500 characters of text each (1 MB): turns of a user message,
// a tool call, its result and an answer.
const words = 'The quick brown fox jumps over the lazy dog, then reads a file: src/index.ts. '
const text = words.repeat(Math.ceil(500 / words.length)).slice(0, 500)
const args = JSON.stringify({ q: text.slice(0, 480) })
const history: object[] = []
for (let i = 0; history.length < 2000; i++) {
  const call = { id: `call_${i}`, type: 'function', function: { name: 'read', arguments: args } }
  history.push(
    { role: 'user', content: text },
    { role: 'assistant', content: null, tool_calls: [call] },
    { role: 'tool', tool_call_id: `call_${i}`, content: text },
    { role: 'assistant', content: text },
  )
}

const cheap = (s: string) => Math.ceil(s.length / 4)

/** Best of a few runs after a warm-up, in ms: the bound is for the code, not for JIT tiers. */
function best(run: () => unknown, runs = 5): number {
  run()
  let fastest = Infinity
  for (let i = 0; i < runs; i++) {
    const start = performance.now()
    run()
    fastest = Math.min(fastest, performance.now() - start)
  }
  return fastest
}

describe('trimHistory timing', () => {
  it('has 2,000 messages and 1 MB of text', () => {
    expect(history).toHaveLength(2000)
    expect(JSON.stringify(history).length).toBeGreaterThan(1_000_000)
  })

  // Recognition, the walk over every field, pairing, cut points and the search; the counter is
  // the caller's (an exact tokenizer, or a cache in `countMessage`).
  it('trims them in under 50 ms besides the text counter', () => {
    const time = best(() => {
      const result = trimHistory(history, { budget: 100_000, countTokens: cheap })
      expect(result.dropped.length).toBeGreaterThan(0)
    })
    expect(time).toBeLessThan(50)
  })

  // With the default estimator, `estimateTokens` (a few MB/s) is most of the time: trimming adds
  // little to estimating the same texts on their own.
  it('adds little to the default estimate', () => {
    const texts = history.flatMap((m) => {
      const { content, tool_calls: calls } = m as {
        content: string | null
        tool_calls?: { function: { name: string; arguments: string } }[]
      }
      return [
        content ?? '',
        ...(calls ?? []).flatMap((c) => [c.function.name, c.function.arguments]),
      ]
    })
    // Interleaved, so both see the same load from parallel test files. The bound is loose: shared CI
    // runners measured 1.6–1.7× here; the 50 ms test above is what catches superlinear trimming.
    let estimate = Infinity
    let trim = Infinity
    for (let i = 0; i < 5; i++) {
      estimate = Math.min(
        estimate,
        best(() => texts.reduce((n, t) => n + estimateTokens(t), 0), 1),
      )
      trim = Math.min(
        trim,
        best(() => trimHistory(history, { budget: 100_000 }), 1),
      )
    }
    expect(trim).toBeLessThan(estimate * 2.5 + 10)
  }, 30_000)
})
