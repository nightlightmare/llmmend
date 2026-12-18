// The invariants of spec §2.7 over generated histories in every recognised shape. The generator
// records what each message is (which exchanges it opens and answers, whether it is a system
// message, a turn start or a glued item), so the checks never rely on the code under test to
// recognise a shape.
import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import {
  estimateMessageTokens,
  trimHistory,
  type MessageTokenOptions,
  type TrimStrategy,
} from '../../src/messages/index'

type Shape = 'chat' | 'ollama' | 'anthropic' | 'gemini' | 'gemini-ids' | 'responses' | 'ai-sdk'
const SHAPES: Shape[] = [
  'chat',
  'ollama',
  'anthropic',
  'gemini',
  'gemini-ids',
  'responses',
  'ai-sdk',
]
// Shapes whose calls and results carry no id pair first in, first out, so a call there is only
// left unanswered at the end, as the Providers do.
const NO_IDS = new Set<Shape>(['ollama', 'gemini'])

const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0)
// Typed arrays sort numerically.
const ascending = (xs: number[]) => Array.from(Int32Array.from(xs).sort()) // oxlint-disable-line no-array-sort

type Step =
  | { kind: 'system'; text: string }
  | { kind: 'user'; text: string; image: boolean }
  | { kind: 'assistant'; text: string; reasoning: boolean; calls: number; answered: boolean }
  | { kind: 'orphan' }

interface Meta {
  calls: number[]
  results: number[]
  system: boolean
  turn: boolean
  glued: boolean
}

interface History {
  shape: Shape
  messages: object[]
  meta: Meta[]
}

const word = fc.constantFrom('hello', 'weather', 'Paris', 'tokens', 'да', '你好', 'x'.repeat(40))
const text = fc.array(word, { minLength: 1, maxLength: 6 }).map((w) => w.join(' '))
const step: fc.Arbitrary<Step> = fc.oneof(
  { weight: 1, arbitrary: text.map((t) => ({ kind: 'system' as const, text: t })) },
  {
    weight: 3,
    arbitrary: fc.record({ kind: fc.constant('user' as const), text, image: fc.boolean() }),
  },
  {
    weight: 5,
    arbitrary: fc.record({
      kind: fc.constant('assistant' as const),
      text,
      reasoning: fc.boolean(),
      calls: fc.nat(3),
      answered: fc.constantFrom(true, true, true, false),
    }),
  },
  { weight: 1, arbitrary: fc.constant({ kind: 'orphan' as const }) },
)

const id = (k: number) => `call_${k}`

function render(shape: Shape, steps: Step[]): History {
  const messages: object[] = []
  const meta: Meta[] = []
  let next = 0
  const push = (message: object, m: Partial<Meta> = {}) => {
    messages.push(message)
    meta.push({ calls: [], results: [], system: false, turn: false, glued: false, ...m })
  }
  const ids = shape !== 'ollama' && shape !== 'gemini'
  steps.forEach((s, index) => {
    if (s.kind === 'system') {
      if (shape === 'anthropic' || shape.startsWith('gemini')) return
      push(
        { role: shape === 'responses' ? 'developer' : 'system', content: s.text },
        { system: true },
      )
    } else if (s.kind === 'user') {
      const image = s.image
      const message =
        shape === 'chat'
          ? {
              role: 'user',
              content: image
                ? [
                    { type: 'text', text: s.text },
                    { type: 'image_url', image_url: { url: 'data:image/png;base64,iVBOR' } },
                  ]
                : s.text,
            }
          : shape === 'ollama'
            ? { role: 'user', content: s.text, ...(image ? { images: ['iVBOR'] } : {}) }
            : shape === 'anthropic'
              ? { role: 'user', content: [{ type: 'text', text: s.text }] }
              : shape.startsWith('gemini')
                ? { role: 'user', parts: [{ text: s.text }] }
                : shape === 'responses'
                  ? { role: 'user', content: s.text }
                  : { role: 'user', content: [{ type: 'text', text: s.text }] }
      push(message, { turn: true })
    } else if (s.kind === 'orphan') {
      if (!ids) return
      const gone = `gone_${next++}`
      const message =
        shape === 'chat'
          ? { role: 'tool', tool_call_id: gone, content: 'orphan' }
          : shape === 'anthropic'
            ? { role: 'user', content: [{ type: 'tool_result', tool_use_id: gone, content: 'x' }] }
            : shape === 'gemini-ids'
              ? {
                  role: 'user',
                  parts: [{ functionResponse: { id: gone, name: 'f', response: {} } }],
                }
              : shape === 'responses'
                ? { type: 'function_call_output', call_id: gone, output: 'x' }
                : {
                    role: 'tool',
                    content: [{ type: 'tool-result', toolCallId: gone, toolName: 'f', output: {} }],
                  }
      // The key -1 marks a result whose call is not in the history.
      push(message, { results: [-1] })
    } else {
      const keys = Array.from({ length: s.calls }, () => next++)
      const answered =
        s.answered ||
        (NO_IDS.has(shape) &&
          steps.slice(index + 1).some((later) => later.kind === 'assistant' && later.calls > 0))
      if (shape === 'chat' || shape === 'ollama') {
        push(
          {
            role: 'assistant',
            content: s.calls ? null : s.text,
            ...(s.reasoning ? { reasoning_content: s.text } : {}),
            ...(s.calls
              ? {
                  tool_calls: keys.map((k) =>
                    shape === 'chat'
                      ? { id: id(k), type: 'function', function: { name: 'f', arguments: '{}' } }
                      : { function: { name: 'f', arguments: { k } } },
                  ),
                }
              : {}),
          },
          { calls: keys },
        )
        if (answered)
          for (const k of keys)
            push(
              shape === 'chat'
                ? { role: 'tool', tool_call_id: id(k), content: s.text }
                : { role: 'tool', tool_name: 'f', content: s.text },
              { results: [k] },
            )
      } else if (shape === 'anthropic') {
        push(
          {
            role: 'assistant',
            content: [
              ...(s.reasoning ? [{ type: 'thinking', thinking: s.text, signature: 'Eq' }] : []),
              { type: 'text', text: s.text },
              ...keys.map((k) => ({ type: 'tool_use', id: id(k), name: 'f', input: { k } })),
            ],
          },
          { calls: keys },
        )
        if (answered && keys.length)
          push(
            {
              role: 'user',
              content: [
                ...keys.map((k) => ({ type: 'tool_result', tool_use_id: id(k), content: s.text })),
                ...(s.reasoning ? [{ type: 'text', text: 'And then?' }] : []),
              ],
            },
            { results: keys },
          )
      } else if (shape === 'gemini' || shape === 'gemini-ids') {
        const withId = (k: number) => (shape === 'gemini-ids' ? { id: id(k) } : {})
        push(
          {
            role: 'model',
            parts: [
              ...(s.reasoning ? [{ text: s.text, thought: true }] : []),
              ...(keys.length ? [] : [{ text: s.text }]),
              ...keys.map((k) => ({ functionCall: { ...withId(k), name: 'f', args: { k } } })),
            ],
          },
          { calls: keys },
        )
        if (answered && keys.length)
          push(
            {
              role: 'user',
              parts: keys.map((k) => ({
                functionResponse: { ...withId(k), name: 'f', response: { k } },
              })),
            },
            { results: keys },
          )
      } else if (shape === 'responses') {
        if (s.reasoning)
          push(
            { type: 'reasoning', summary: [{ type: 'summary_text', text: s.text }] },
            { glued: true },
          )
        if (keys.length)
          for (const k of keys)
            push(
              { type: 'function_call', call_id: id(k), name: 'f', arguments: '{}' },
              { calls: [k] },
            )
        else
          push({
            type: 'message',
            role: 'assistant',
            content: [{ type: 'output_text', text: s.text }],
          })
        if (answered)
          for (const k of keys)
            push({ type: 'function_call_output', call_id: id(k), output: s.text }, { results: [k] })
      } else {
        push(
          {
            role: 'assistant',
            content: [
              ...(s.reasoning ? [{ type: 'reasoning', text: s.text }] : []),
              { type: 'text', text: s.text },
              ...keys.map((k) => ({
                type: 'tool-call',
                toolCallId: id(k),
                toolName: 'f',
                input: { k },
              })),
            ],
          },
          { calls: keys },
        )
        if (answered && keys.length)
          push(
            {
              role: 'tool',
              content: keys.map((k) => ({
                type: 'tool-result',
                toolCallId: id(k),
                toolName: 'f',
                output: { type: 'text', value: s.text },
              })),
            },
            { results: keys },
          )
      }
    }
  })
  return { shape, messages, meta }
}

const history = fc
  .tuple(fc.constantFrom(...SHAPES), fc.array(step, { maxLength: 24 }))
  .map(([shape, steps]) => render(shape, steps))

const counting = fc.constantFrom<MessageTokenOptions>(
  {},
  { tokenizer: 'claude', mediaTokens: 50 },
  { tokenizer: 'gemini', countTokens: (t) => Math.ceil(t.length / 4) },
)
const strategies = fc.constantFrom<TrimStrategy>('keep-system', 'drop-oldest')
// A budget: a fraction of the history's total, or the tokens of its last `k` messages plus or
// minus one, which lands on the edges between candidates (fast-check alone favours 0 and 1).
type Budget = { f: number } | { k: number; d: number }
const budgets: fc.Arbitrary<Budget> = fc.oneof(
  fc.noBias(fc.integer({ min: 0, max: 1100 })).map((x) => ({ f: x / 1000 })),
  fc.record({ k: fc.noBias(fc.nat(60)), d: fc.integer({ min: -1, max: 1 }) }),
)
const resolve = (b: Budget, t: number[]) =>
  'f' in b
    ? Math.floor(b.f * sum(t))
    : Math.max(0, sum(t.slice(t.length - (b.k % (t.length + 1)))) + b.d)

// A history, counting options, a strategy, and two budgets.
const input = fc.tuple(history, counting, strategies, budgets, budgets)

const counts = (h: History, options: MessageTokenOptions) =>
  h.messages.map((m) => estimateMessageTokens(m, options))

/** The input indexes `trimHistory` kept. */
function kept(h: History, messages: object[]): number[] {
  return messages.map((m) => h.messages.indexOf(m))
}

/** The candidate sets of spec §2.5, in order, from the generator's own metadata. */
function candidates(h: History, strategy: TrimStrategy): number[][] {
  const { meta } = h
  const n = meta.length
  const callAt = new Map<number, number>()
  meta.forEach((m, i) => m.calls.forEach((k) => callAt.set(k, i)))
  const inside = (i: number) =>
    meta.some((m, r) => r >= i && m.results.some((k) => (callAt.get(k) ?? Infinity) < i))
  const pinned = (i: number) => strategy === 'keep-system' && meta[i]!.system
  // Not right before a tool result, even with pinned messages in between.
  const result = (i: number): boolean =>
    i < n && (pinned(i) ? result(i + 1) : meta[i]!.results.length > 0)
  const cut = (i: number) => i === 0 || (!inside(i) && !result(i) && !meta[i - 1]!.glued)
  const cuts = [...Array(n).keys()].filter(cut)
  const turns = cuts.filter((i) => meta[i]!.turn)
  const L = turns.length ? turns.at(-1)! : -1
  const E = cuts.at(-1)!
  const set = (c: number, withL: boolean) =>
    [...Array(n).keys()].filter((i) => i >= c || pinned(i) || (withL && i === L))
  const list = [0, ...turns].map((c) => set(c, false))
  for (const c of cuts) if (c > L && c <= E) list.push(set(c, L >= 0))
  return list
}

// Histories are cheap to generate and trim, so each property gets more runs than the default.
fc.configureGlobal({ ...fc.readConfigureGlobal(), numRuns: 300 })

function run(h: History, options: MessageTokenOptions, s: TrimStrategy, b: Budget) {
  const t = counts(h, options)
  const budget = resolve(b, t)
  return { t, budget, result: trimHistory(h.messages, { ...options, budget, strategy: s }) }
}

describe('trimHistory properties (spec §2.7)', () => {
  it('1. messages and dropped partition the input, each in input order; input unmutated', () => {
    fc.assert(
      fc.property(input, ([h, options, s, f]) => {
        const before = JSON.stringify(h.messages)
        const copy = [...h.messages]
        const { result } = run(h, options, s, f)
        const k = kept(h, result.messages)
        const d = kept(h, result.dropped)
        expect(ascending([...k, ...d])).toEqual([...h.messages.keys()])
        expect(k).toEqual(ascending(k))
        expect(d).toEqual(ascending(d))
        expect(h.messages).toEqual(copy)
        h.messages.forEach((m, i) => expect(m).toBe(copy[i]))
        expect(JSON.stringify(h.messages)).toBe(before)
      }),
    )
  })

  it('2. tokens is the sum of the kept counts, within budget unless oversized', () => {
    fc.assert(
      fc.property(input, ([h, options, s, f]) => {
        const { t, budget, result } = run(h, options, s, f)
        expect(result.tokens).toBe(sum(kept(h, result.messages).map((i) => t[i]!)))
        expect(result.tokens <= budget || result.oversized === true).toBe(true)
      }),
    )
  })

  it('3. no orphans: calls and results stay together, a glued item with its next item', () => {
    fc.assert(
      fc.property(input, ([h, options, s, f]) => {
        const { result } = run(h, options, s, f)
        const k = kept(h, result.messages)
        const keptSet = new Set(k)
        h.meta.forEach((m, i) => {
          for (const key of m.results)
            h.meta.forEach((other, j) => {
              if (!other.calls.includes(key)) return
              expect(keptSet.has(i)).toBe(keptSet.has(j))
            })
        })
        // Both ways: a glued item is never kept without its next item, nor that item without it.
        k.forEach((i, at) => {
          expect(!h.meta[i]!.glued || k[at + 1] === i + 1).toBe(true)
          expect(i === 0 || !h.meta[i - 1]!.glued || k[at - 1] === i - 1).toBe(true)
        })
      }),
    )
  })

  it('4. the first non-pinned kept message is never a tool result', () => {
    fc.assert(
      fc.property(input, ([h, options, s, f]) => {
        const { result } = run(h, options, s, f)
        const pinned = (i: number) => s === 'keep-system' && h.meta[i]!.system
        const first = kept(h, result.messages).find((i) => !pinned(i))
        const firstInInput = h.meta.findIndex((_m, i) => !pinned(i))
        // Only the input's own first message may be one (a result whose call is missing).
        expect(
          first === undefined || first === firstInInput || !h.meta[first]!.results.length,
        ).toBe(true)
      }),
    )
  })

  it('5. keep-system keeps every system message', () => {
    fc.assert(
      fc.property(input, ([h, options, , f]) => {
        const { result } = run(h, options, 'keep-system', f)
        const k = new Set(kept(h, result.messages))
        h.meta.forEach((m, i) => expect(!m.system || k.has(i)).toBe(true))
      }),
    )
  })

  it('6. the last message and the newest turn start are kept', () => {
    fc.assert(
      fc.property(input, ([h, options, s, f]) => {
        const { result } = run(h, options, s, f)
        const k = new Set(kept(h, result.messages))
        const n = h.messages.length
        expect(n === 0 || k.has(n - 1)).toBe(true)
        const newest = h.meta.map((m) => m.turn).lastIndexOf(true)
        expect(newest < 0 || k.has(newest)).toBe(true)
      }),
    )
  })

  it('7. monotonic: a larger budget never keeps fewer messages', () => {
    fc.assert(
      fc.property(input, ([h, options, s, b1, b2]) => {
        const t = counts(h, options)
        const [low, high] = ascending([resolve(b1, t), resolve(b2, t)])
        const small = trimHistory(h.messages, { ...options, budget: low!, strategy: s })
        const large = trimHistory(h.messages, { ...options, budget: high!, strategy: s })
        const k = new Set(large.messages)
        for (const m of small.messages) expect(k.has(m)).toBe(true)
      }),
    )
  })

  it('8. idempotent: trimming the kept messages again drops nothing', () => {
    fc.assert(
      fc.property(input, ([h, options, s, f]) => {
        const { budget, result } = run(h, options, s, f)
        const again = trimHistory(result.messages, { ...options, budget, strategy: s })
        expect(again.dropped).toEqual([])
        expect(again.messages).toEqual(result.messages)
        expect(again.tokens).toBe(result.tokens)
        expect(again.oversized).toBe(result.oversized)
      }),
    )
  })

  it('9. maximal: the next larger candidate is over budget (and the choice follows §2.5)', () => {
    fc.assert(
      fc.property(input, ([h, options, s, f]) => {
        const { t, budget, result } = run(h, options, s, f)
        if (!h.messages.length) return
        const list = candidates(h, s)
        const cost = (set: number[]) => sum(set.map((i) => t[i]!))
        const fits = list.findIndex((set) => cost(set) <= budget)
        const expected = fits < 0 ? list.at(-1)! : list[fits]!
        expect(kept(h, result.messages)).toEqual(expected)
        expect(result.oversized).toBe(fits < 0 || undefined)
        // Every larger candidate, the next one included, is over budget.
        for (const set of list.slice(0, Math.max(fits, 0)))
          expect(cost(set)).toBeGreaterThan(budget)
      }),
    )
  })

  it('10. a budget at or above the total drops nothing', () => {
    fc.assert(
      fc.property(input, fc.nat(100), ([h, options, s], extra) => {
        const total = sum(counts(h, options))
        for (const budget of [total, total + extra, Infinity]) {
          const result = trimHistory(h.messages, { ...options, budget, strategy: s })
          expect(result).toEqual({ messages: h.messages, dropped: [], tokens: total })
        }
      }),
    )
  })
})
