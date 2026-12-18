// The pure parts of scripts/record-message-counts.mjs: converting the trim fixtures into each
// counting endpoint's shape, the histories it sends, the overhead probes and the line fit.
import { describe, expect, it } from 'vitest'
import { estimateMessageTokens } from '../../src/messages/index'
import {
  TAIL,
  TARGETS,
  exactTokens,
  exchanges,
  fitLine,
  fromNeutral,
  histories,
  needsTail,
  orphans,
  requestBody,
  textTokens,
  textsOf,
  toNeutral,
  toolExchanges,
  toolsOf,
  type Target,
  type TrimFixture,
} from '../../scripts/message-counts.mjs'
import { fixtureDir } from '../fixtures'

const fixtures = [...fixtureDir('messages/trim')].map(([file, text]): [string, TrimFixture] => [
  file,
  JSON.parse(text) as TrimFixture,
])
const fixture = (name: string): TrimFixture => fixtures.find(([f]) => f === `${name}.json`)![1]
const targets = Object.values(TARGETS)

describe('toNeutral', () => {
  it('reads every trim fixture without orphans, except the two that have them on purpose', () => {
    const withOrphans = fixtures
      .filter(([, f]) => orphans(toNeutral(f.messages)).length)
      .map(([file]) => file)
    expect(withOrphans).toEqual(['call-without-result.json', 'result-without-call.json'])
  })

  it('reads Chat Completions tool calls and tool messages', () => {
    const [, , , , call, result] = toNeutral(fixture('chat-parallel-tool-calls').messages)
    expect(call).toEqual({
      role: 'assistant',
      text: [],
      calls: [
        { id: 'call_1', name: 'get_weather', args: { city: 'Paris' } },
        { id: 'call_2', name: 'get_weather', args: { city: 'Tokyo' } },
      ],
      results: [],
    })
    expect(result!.results).toEqual([{ id: 'call_1', name: 'get_weather', output: '18°C, cloudy' }])
  })

  it('pairs calls and results without ids first in, first out (Gemini, Ollama)', () => {
    for (const name of ['gemini-no-ids', 'ollama-native']) {
      const neutral = toNeutral(fixture(name).messages)
      const calls = neutral.flatMap((n) => n.calls.map((c) => c.id))
      const results = neutral.flatMap((n) => n.results.map((r) => r.id))
      expect(calls.length).toBeGreaterThan(1)
      expect(results).toEqual(calls)
    }
    const gemini = toNeutral(fixture('gemini-no-ids').messages)
    expect(gemini[1]!.role).toBe('assistant')
    expect(gemini[2]!.results[1]).toEqual({
      id: 'call_2',
      name: 'get_weather',
      output: { temp: 24 },
    })
  })

  it('reads Anthropic blocks, dropping thinking, results before text', () => {
    const neutral = toNeutral(fixture('anthropic-results-then-text').messages)
    expect(neutral[1]!.text).toEqual([])
    expect(neutral[1]!.calls.map((c) => c.args)).toEqual([
      { location: 'Paris' },
      { location: 'London' },
    ])
    expect(neutral[2]).toMatchObject({ role: 'user', text: ['Also, which one is warmer?'] })
    expect(neutral[2]!.results.map((r) => r.output)).toEqual(['18°C', '15°C'])
  })

  it('reads Responses items, dropping reasoning, developer as system', () => {
    const neutral = toNeutral(fixture('responses-reasoning-function-call').messages)
    expect(neutral[0]).toMatchObject({ role: 'system', text: ['Use the tools.'] })
    expect(neutral[2]).toEqual({ role: 'assistant', text: [], calls: [], results: [] })
    expect(neutral[3]!.calls).toEqual([
      { id: 'call_1', name: 'get_weather', args: { city: 'Paris' } },
    ])
    expect(neutral[4]).toMatchObject({ role: 'tool', results: [{ id: 'call_1', output: '18°C' }] })
    expect(neutral[5]!.text).toEqual(['18°C in Paris.'])
  })

  it('reads AI SDK parts, unwrapping tool output', () => {
    const neutral = toNeutral(fixture('ai-sdk-tool-messages').messages)
    expect(neutral[2]!.calls).toEqual([{ id: 'call_1', name: 'weather', args: { city: 'Paris' } }])
    expect(neutral[3]!.results).toEqual([{ id: 'call_1', name: 'weather', output: '18°C' }])
  })

  it('reads the odd cases: json output, text blocks as a result, empty arguments, orphans', () => {
    const neutral = toNeutral([
      { role: 'assistant', tool_calls: [{ id: 'a', function: { name: 'f', arguments: '' } }] },
      {
        role: 'tool',
        content: [{ type: 'tool-result', toolCallId: 'a', output: { type: 'json', value: [1] } }],
      },
      {
        role: 'user',
        content: [
          { type: 'tool_result', tool_use_id: 'b', content: [{ type: 'text', text: 'x' }] },
        ],
      },
      { role: 'user', parts: [{ functionResponse: { name: 'g' } }, { text: 'hm', thought: true }] },
    ])
    expect(neutral[0]!.calls).toEqual([{ id: 'a', name: 'f', args: {} }])
    expect(neutral[1]!.results).toEqual([{ id: 'a', name: 'f', output: [1] }])
    expect(neutral[2]!.results).toEqual([{ id: 'b', name: 'unknown', output: 'x' }])
    expect(neutral[3]!.results).toEqual([{ id: 'orphan_1', name: 'g', output: '' }])
    expect(neutral[3]!.text).toEqual([])
    expect(orphans(neutral)).toEqual(['result b without a call', 'result orphan_1 without a call'])
  })

  it('rejects media: the accuracy test is media-free', () => {
    expect(() => toNeutral([{ role: 'user', content: [{ type: 'image', source: {} }] }])).toThrow(
      /media/,
    )
    expect(() => toNeutral([{ role: 'user', parts: [{ inlineData: {} }] }])).toThrow(/media/)
  })
})

describe('fromNeutral', () => {
  // Every converted history, read back, has the same calls and results: no orphans appear. (A
  // stray call breaks first in, first out pairing without ids, so the two fixtures with orphans
  // are only checked for their number; the script never sends them.)
  it.each(targets)('keeps every tool pairing in %s', (target) => {
    for (const [, f] of fixtures) {
      const neutral = toNeutral(f.messages)
      expect(orphans(toNeutral(fromNeutral(neutral, target)))).toHaveLength(orphans(neutral).length)
    }
    for (const [, f] of fixtures.filter(([, g]) => !orphans(toNeutral(g.messages)).length)) {
      const neutral = toNeutral(f.messages)
      const back = toNeutral(fromNeutral(neutral, target))
      // Ids as the order they first appear in: Gemini's are renumbered, the pairing is not.
      const pairing = (list: typeof neutral) => {
        const ids = list.flatMap((n) => [
          ...n.calls.map((c) => `call ${c.id}`),
          ...n.results.map((r) => `result ${r.id}`),
        ])
        const order = [...new Set(ids.map((id) => id.split(' ')[1]))]
        return ids.map((id) => `${id.split(' ')[0]} ${order.indexOf(id.split(' ')[1]!)}`)
      }
      expect(pairing(back)).toEqual(pairing(neutral))
    }
  })

  it('merges consecutive results into one user message for Anthropic, results first', () => {
    const neutral = toNeutral(fixture('chat-parallel-tool-calls').messages)
    const messages = fromNeutral(neutral, 'anthropic')
    expect(messages).toHaveLength(7)
    expect(messages[0]).toEqual({ role: 'system', content: 'You are a weather assistant.' })
    expect(messages[5]).toEqual({
      role: 'user',
      content: [
        { type: 'tool_result', tool_use_id: 'call_1', content: '18°C, cloudy' },
        { type: 'tool_result', tool_use_id: 'call_2', content: '24°C, sunny' },
      ],
    })
    const merged = fromNeutral(
      [
        { role: 'user', text: ['x'], calls: [], results: [] },
        { role: 'tool', text: [], calls: [], results: [{ id: 'a', name: 'f', output: { n: 1 } }] },
      ],
      'anthropic',
    )
    expect(merged).toEqual([
      {
        role: 'user',
        content: [
          { type: 'tool_result', tool_use_id: 'a', content: '{"n":1}' },
          { type: 'text', text: 'x' },
        ],
      },
    ])
  })

  it('writes Gemini contents with skipped signatures and object responses', () => {
    const neutral = toNeutral(fixture('ollama-native').messages)
    const messages = fromNeutral(neutral, 'gemini')
    expect(messages[0]).toEqual({ role: 'system', content: 'Answer briefly.' })
    expect(messages[2]).toEqual({
      role: 'model',
      parts: [
        {
          functionCall: { name: 'get_weather', args: { city: 'Toronto' } },
          thoughtSignature: 'skip_thought_signature_validator',
        },
        {
          functionCall: { name: 'get_weather', args: { city: 'Paris' } },
          thoughtSignature: 'skip_thought_signature_validator',
        },
      ],
    })
    expect(messages[3]).toEqual({
      role: 'user',
      parts: [
        { functionResponse: { name: 'get_weather', response: { result: '11°C' } } },
        { functionResponse: { name: 'get_weather', response: { result: '18°C' } } },
      ],
    })
  })

  it('writes Responses items, dropping empty reasoning', () => {
    const neutral = toNeutral(fixture('responses-reasoning-function-call').messages)
    const messages = fromNeutral(neutral, 'responses')
    expect(messages).toHaveLength(9)
    expect(messages.slice(0, 4)).toEqual([
      { role: 'system', content: 'Use the tools.' },
      { role: 'user', content: 'Weather in Paris?' },
      {
        type: 'function_call',
        call_id: 'call_1',
        name: 'get_weather',
        arguments: '{"city":"Paris"}',
      },
      { type: 'function_call_output', call_id: 'call_1', output: '18°C' },
    ])
    const tool = fromNeutral(
      [{ role: 'tool', text: ['and'], calls: [], results: [{ id: 'a', name: 'f', output: 1 }] }],
      'responses',
    )
    expect(tool).toEqual([
      { type: 'function_call_output', call_id: 'a', output: '1' },
      { role: 'user', content: 'and' },
    ])
  })

  it('leaves the text and tool parts as estimateMessageTokens reads them', () => {
    for (const target of targets) {
      const neutral = toNeutral(fixture('agent-loop').messages)
      const texts = fromNeutral(neutral, target).flatMap((m) =>
        textsOf(m, estimateMessageTokens, 'o200k'),
      )
      expect(texts).toEqual(
        expect.arrayContaining(['You are a coding agent.', 'Fix the failing test.', 'read_file']),
      )
      // Gemini's results are objects, so their text is in JSON.
      expect(texts.some((t) => t.includes('…1 failed…'))).toBe(true)
    }
  })
})

describe('requestBody', () => {
  const neutral = toNeutral(fixture('agent-loop').messages)
  const tools = toolsOf(neutral)

  it('collects the tools and their argument types', () => {
    expect(tools).toEqual([
      { name: 'read_file', properties: { path: { type: 'string' } } },
      { name: 'run_tests', properties: {} },
    ])
    const odd = toolsOf([
      {
        role: 'assistant',
        text: [],
        calls: [{ id: 'a', name: 'f', args: { a: [1], b: null, c: 1, d: {} } }],
        results: [],
      },
    ])
    expect(odd[0]!.properties).toEqual({
      a: { type: 'array' },
      b: { type: 'null' },
      c: { type: 'number' },
      d: { type: 'object' },
    })
  })

  it('moves the system prompt to Anthropic `system` and declares the tools', () => {
    const body = requestBody('anthropic', fromNeutral(neutral, 'anthropic'), tools, 'claude-x')
    expect(body).toMatchObject({ model: 'claude-x', system: 'You are a coding agent.' })
    expect((body.messages as object[])[0]).toEqual({
      role: 'user',
      content: [{ type: 'text', text: 'Fix the failing test.' }],
    })
    expect(body.tools).toEqual([
      {
        name: 'read_file',
        input_schema: { type: 'object', properties: { path: { type: 'string' } } },
      },
      { name: 'run_tests', input_schema: { type: 'object', properties: {} } },
    ])
    expect(requestBody('anthropic', [{ role: 'user', content: 'a' }], [], 'm')).toEqual({
      model: 'm',
      messages: [{ role: 'user', content: 'a' }],
    })
  })

  it('wraps a Gemini request with systemInstruction, no parameters for a tool without arguments', () => {
    const body = requestBody('gemini', fromNeutral(neutral, 'gemini'), tools, 'gemini-x')
    const request = body.generateContentRequest as Record<string, unknown>
    expect(request.model).toBe('models/gemini-x')
    expect(request.systemInstruction).toEqual({ parts: [{ text: 'You are a coding agent.' }] })
    expect(request.tools).toEqual([
      {
        functionDeclarations: [
          {
            name: 'read_file',
            description: 'read_file',
            parameters: { type: 'object', properties: { path: { type: 'string' } } },
          },
          { name: 'run_tests', description: 'run_tests' },
        ],
      },
    ])
    expect(requestBody('gemini', [{ role: 'user', parts: [] }], [], 'g')).toEqual({
      generateContentRequest: { model: 'models/g', contents: [{ role: 'user', parts: [] }] },
    })
  })

  it('keeps Responses system messages in the input', () => {
    const body = requestBody('responses', fromNeutral(neutral, 'responses'), tools, 'gpt-x')
    expect((body.input as object[])[0]).toEqual({
      role: 'system',
      content: 'You are a coding agent.',
    })
    expect((body.tools as object[])[1]).toEqual({
      type: 'function',
      name: 'run_tests',
      parameters: { type: 'object', properties: {} },
      strict: false,
    })
    expect(requestBody('responses', [], [], 'm')).toEqual({ model: 'm', input: [] })
  })
})

describe('histories', () => {
  const all = histories(fixtures)

  it('lists the whole and each distinct trimmed history of every fixture', () => {
    expect(new Set(all.map((h) => h.name)).size).toBe(all.length)
    expect(all.filter((h) => h.fixture === 'agent-loop').map((h) => h.kept)).toEqual([
      [0, 1, 2, 3, 4, 5, 6, 7, 8],
      [0, 1, 4, 5, 6, 7, 8],
      [0, 1, 8],
      [1, 4, 5, 6, 7, 8],
    ])
  })

  it('skips only empty histories and ones with orphans in them', () => {
    const skipped = all.filter((h) => h.skip).map((h) => `${h.name} (${h.skip})`)
    expect(skipped).toEqual([
      'call-without-result: 0,1,2,3,4,5 (input orphans: call call_lost without a result; call call_2 without a result)',
      'call-without-result: 2,3,4,5 (input orphans: call call_2 without a result)',
      'call-without-result: 2,5 (input orphans: call call_2 without a result)',
      'empty:  (empty)',
      'result-without-call: 0,1,2,3,4 (input orphans: result call_gone without a call)',
    ])
    expect(all.filter((h) => !h.skip).length).toBeGreaterThan(25)
  })

  it('fails when a cut makes an orphan the whole history does not have', () => {
    const f = fixture('agent-loop')
    expect(() => histories([['bad.json', { ...f, cases: [{ kept: [0, 1, 2] }] }]])).toThrow(
      'bad: 0,1,2: trimming made orphans: call call_1 without a result',
    )
  })
})

describe('probes', () => {
  it.each([1, 4, 8])('exchanges(%i) alternates user and model and ends with a user', (n) => {
    const probe = exchanges(n)
    expect(probe).toHaveLength(2 * n + 1)
    expect(probe.map((m) => m.role)).toEqual([
      ...Array.from({ length: n }, () => ['user', 'assistant']).flat(),
      'user',
    ])
    expect(probe.at(-1)).toBe(TAIL)
    for (const target of targets) expect(fromNeutral(probe, target)).toHaveLength(2 * n + 1)
  })

  it.each([1, 8])('toolExchanges(%i) has n answered calls', (n) => {
    const probe = toolExchanges(n)
    expect(probe).toHaveLength(2 * n + 1)
    expect(orphans(probe)).toEqual([])
    expect(toolsOf(probe)).toEqual([{ name: 'lookup', properties: { q: { type: 'string' } } }])
    for (const target of targets) {
      const messages = fromNeutral(probe, target)
      expect(messages).toHaveLength(2 * n + 1)
      const parts = messages.reduce(
        (sum, m) =>
          sum +
          estimateMessageTokens(m, { countTokens: () => 0 }) -
          estimateMessageTokens({}, { countTokens: () => 0 }),
        0,
      )
      expect(parts).toBe(2 * n * 3)
    }
  })

  it('needs a tail only after the model', () => {
    expect(needsTail(exchanges(1).slice(0, 2))).toBe(true)
    expect(needsTail(exchanges(1))).toBe(false)
    expect(needsTail(toolExchanges(1))).toBe(false)
    expect(needsTail([])).toBe(false)
    expect(needsTail(toNeutral(fixture('responses-reasoning-function-call').messages))).toBe(true)
  })

  it('takes the framing off a count', () => {
    // Framing 10, overhead 3: a 5-token history counts 10 + 5 (+ 4 for the tail).
    const base = 10 + 3 + 1
    expect(exactTokens(10 + 5 + 4, base, true, 3)).toBe(5)
    expect(exactTokens(10 + 5, base, false, 3)).toBe(5)
  })
})

describe('fitLine', () => {
  it('recovers a line', () => {
    const points = [1, 2, 3, 4, 5, 6, 7, 8].map((n): [number, number] => [n, 7 + 3 * n])
    expect(fitLine(points)).toEqual({ slope: 3, intercept: 7 })
  })

  it('fits noisy points by least squares', () => {
    const { slope, intercept } = fitLine([
      [1, 10],
      [2, 13],
      [3, 15],
      [4, 19],
    ])
    expect(slope).toBeCloseTo(2.9)
    expect(intercept).toBeCloseTo(7)
  })
})

describe('textTokens', () => {
  it('is the walked text at exact counts, without the overhead', () => {
    const message = {
      role: 'assistant',
      content: [{ type: 'tool_use', id: 'x', name: 'lookup', input: { q: 'apple' } }],
    }
    const texts = textsOf(message, estimateMessageTokens, 'claude')
    expect(texts).toEqual(['lookup', '{"q":"apple"}'])
    const exact = new Map([
      ['lookup', 2],
      ['{"q":"apple"}', 5],
    ])
    expect(textTokens(message, estimateMessageTokens, 'claude', exact)).toBe(7)
  })
})

it('measures each tokenizer on its own endpoint', () => {
  expect(TARGETS).toEqual({ claude: 'anthropic', gemini: 'gemini', o200k: 'responses' })
  expect(new Set<Target>(targets).size).toBe(3)
})
