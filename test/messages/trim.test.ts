import { describe, expect, it } from 'vitest'
import { estimateMessageTokens, trimHistory, type TrimStrategy } from '../../src/messages/index'
import { fixtureDir } from '../fixtures'

// Language-neutral fixtures: each message's count is fixed (`tokens`), so they test trimming and
// not the estimate; `budget` is a number or "Infinity"; `kept` lists the kept input indexes.
interface Fixture {
  description: string
  messages: object[]
  tokens: number[]
  cases: {
    strategy: TrimStrategy
    budget: number | 'Infinity'
    kept: number[]
    tokens: number
    oversized: boolean
  }[]
}

const fixtures = [...fixtureDir('messages/trim')]

describe('trimHistory fixtures', () => {
  it('covers every shape and edge case the issue lists', () => {
    expect(new Set(fixtures.map(([name]) => name))).toEqual(
      new Set([
        'agent-loop.json',
        'ai-sdk-tool-messages.json',
        'anthropic-results-then-text.json',
        'budget-infinity.json',
        'budget-zero.json',
        'call-without-result.json',
        'chat-parallel-tool-calls.json',
        'empty.json',
        'gemini-no-ids.json',
        'ollama-native.json',
        'responses-reasoning-function-call.json',
        'result-without-call.json',
        'system-over-budget.json',
      ]),
    )
  })

  describe.each(fixtures)('%s', (_, text) => {
    const f = JSON.parse(text) as Fixture
    it.each(f.cases)('$strategy, budget $budget', (c) => {
      const before = JSON.stringify(f.messages)
      const input = [...f.messages]
      const result = trimHistory(input, {
        budget: c.budget === 'Infinity' ? Infinity : c.budget,
        strategy: c.strategy,
        countMessage: (m) => f.tokens[f.messages.indexOf(m)]!,
      })
      expect(result.messages).toEqual(c.kept.map((i) => f.messages[i]))
      result.messages.forEach((m, i) => expect(m).toBe(f.messages[c.kept[i]!]))
      expect(result.dropped).toEqual(f.messages.filter((_m, i) => !c.kept.includes(i)))
      expect(result.tokens).toBe(c.tokens)
      expect('oversized' in result).toBe(c.oversized)
      expect(result.oversized).toBe(c.oversized || undefined)
      expect(input).toEqual(f.messages)
      expect(JSON.stringify(f.messages)).toBe(before)
    })
  })
})

const user = (content: string) => ({ role: 'user', content })
const assistant = (content: string) => ({ role: 'assistant', content })
const one = () => 1
const use = (id: string) => ({
  role: 'assistant',
  content: [{ type: 'tool_use', id, name: 'f', input: {} }],
})
const call = (id: string) => ({
  role: 'assistant',
  tool_calls: [{ id, type: 'function', function: { name: 'f', arguments: '{}' } }],
})
const boom = () => {
  throw new Error('boom')
}
const bad = (messages: unknown, options: object) => () =>
  trimHistory(messages as object[], options as { budget: number })

describe('trimHistory', () => {
  it('counts with estimateMessageTokens and its options by default', () => {
    const history = [{ role: 'system', content: 'Be brief.' }, user('Hello there'), assistant('Hi')]
    const options = { tokenizer: 'claude' as const, mediaTokens: 7 }
    const total = history.reduce((n, m) => n + estimateMessageTokens(m, options), 0)
    expect(trimHistory(history, { budget: total, ...options })).toEqual({
      messages: history,
      dropped: [],
      tokens: total,
    })
    const exact = trimHistory(history, { budget: 100, countTokens: (t) => t.length })
    expect(exact.tokens).toBe(3 + 9 + 3 + 11 + 3 + 2)
  })

  it('defaults to keep-system and pins system messages wherever they are', () => {
    const history = [
      user('one'),
      assistant('two'),
      { role: 'developer', content: 'mid' },
      user('three'),
      assistant('four'),
    ]
    expect(trimHistory(history, { budget: 3, countMessage: one }).messages).toEqual([
      history[2],
      history[3],
      history[4],
    ])
    expect(
      trimHistory(history, { budget: 3, countMessage: one, strategy: 'drop-oldest' }).messages,
    ).toEqual([history[3], history[4]])
  })

  it('returns new arrays even when nothing is dropped', () => {
    const history = [user('a')]
    const result = trimHistory(history, { budget: Infinity })
    expect(result.messages).not.toBe(history)
    expect(result.messages[0]).toBe(history[0])
  })

  it('pairs a repeated call id with its first call, so the exchange covers both', () => {
    const history = [
      user('a'),
      call('x'),
      call('x'),
      { role: 'tool', tool_call_id: 'x' },
      user('b'),
    ]
    const result = trimHistory(history, { budget: 4, countMessage: () => 1 })
    expect(result.messages).toEqual([history[4]])
    // Cutting at 2 would separate call 1 from its result.
    expect(trimHistory(history.slice(0, 4), { budget: 3, countMessage: () => 1 })).toMatchObject({
      messages: history.slice(0, 4),
      oversized: true,
    })
  })

  it('keeps a message that answers calls from two messages with the earlier one', () => {
    const results = {
      role: 'user',
      content: [
        { type: 'tool_result', tool_use_id: 'x', content: '1' },
        { type: 'tool_result', tool_use_id: 'y', content: '2' },
      ],
    }
    const history = [user('a'), use('x'), use('y'), results, assistant('b')]
    // Cutting at 2 would keep the result of x without its call.
    expect(trimHistory(history, { budget: 4, countMessage: one }).messages).toEqual([
      history[0],
      history[4],
    ])
  })

  it('leaves a result without id unmatched when no call without id is open', () => {
    const history = [user('a'), { role: 'tool', content: '?' }, assistant('b'), assistant('c')]
    expect(trimHistory(history, { budget: 2, countMessage: () => 1 }).messages).toEqual([
      history[0],
      history[3],
    ])
  })

  it('never lets a pinned message hide a result whose call is missing', () => {
    // Found by the property tests: cutting before the system message would make the orphan
    // result the first message the Provider sees after the system prompt.
    const history = [
      assistant('a'),
      { role: 'system', content: 's' },
      { role: 'tool', content: '?' },
    ]
    expect(trimHistory(history, { budget: 0, countMessage: one })).toMatchObject({
      messages: history,
      oversized: true,
    })
    expect(
      trimHistory(history, { budget: 0, countMessage: one, strategy: 'drop-oldest' }).messages,
    ).toEqual(history.slice(1))
  })

  it('starts at a model message when there is no turn start (Responses items)', () => {
    const history = [
      { type: 'reasoning', summary: [] },
      { type: 'message', role: 'assistant', content: 'a' },
      { type: 'message', role: 'assistant', content: 'b' },
    ]
    const result = trimHistory(history, { budget: 1, countMessage: () => 1 })
    expect(result).toEqual({ messages: [history[2]], dropped: history.slice(0, 2), tokens: 1 })
  })

  it('accepts unknown objects and counts them, never as a turn start', () => {
    const history = [user('a'), { kind: 'note' }, { foo: 1 }]
    expect(trimHistory(history, { budget: 1, countMessage: () => 1 })).toMatchObject({
      messages: [history[0], history[2]],
      tokens: 2,
      oversized: true,
    })
  })

  it('propagates an error thrown by countMessage or countTokens', () => {
    expect(() => trimHistory([user('a')], { budget: 1, countMessage: boom })).toThrow('boom')
    expect(() => trimHistory([user('a')], { budget: 1, countTokens: boom })).toThrow('boom')
  })

  it('throws TypeError and RangeError for programmer errors (spec §2.6)', () => {
    expect(bad('x', { budget: 1 })).toThrow(new TypeError('trimHistory: messages must be an array'))
    expect(bad([user('a'), null], { budget: 1 })).toThrow(
      new TypeError('trimHistory: message 1 is not an object'),
    )
    expect(bad([user('a'), 'b', user('c')], { budget: 1 })).toThrow('message 1 is not an object')
    for (const budget of [undefined, '10', NaN, -1])
      expect(bad([], { budget })).toThrow(
        new RangeError('trimHistory: budget must be a number ≥ 0'),
      )
    expect(bad([], { budget: 1, strategy: 'summarize' })).toThrow(
      new TypeError('trimHistory: unknown strategy "summarize"'),
    )
    expect(bad([], { budget: 1, tokenizer: 'cl100k' })).toThrow(
      new TypeError('trimHistory: unknown tokenizer "cl100k"'),
    )
    expect(bad([], { budget: 1, tokenizer: 'cl100k', countMessage: () => 1 })).toThrow(TypeError)
  })

  it('never throws on message contents', () => {
    const cyclic: Record<string, unknown> = { role: 'user', content: 'a' }
    cyclic.self = cyclic
    const odd = [cyclic, { role: 'assistant', content: [null, 1, 2n, () => 0] }, []]
    expect(trimHistory(odd, { budget: Infinity }).messages).toEqual(odd)
  })
})
