// The pure parts of record-message-counts.mjs, kept free of Node APIs so the unit tests (and the
// accuracy test, which names the histories it expects) also run in WebKit.
//
// Each counting endpoint takes only its own Provider's shape, while the trim fixtures come in six.
// So every history goes through a neutral form (role, texts, tool calls, tool results) into the
// endpoint's shape: Anthropic for `claude`, Gemini `contents` for `gemini`, OpenAI Responses input
// items for `o200k`. Reasoning is left out: the fixtures' signatures and encrypted contents are
// made up, and an endpoint may reject them. This is test tooling only; the library itself never
// converts between shapes (ADR 0010).

/** The endpoint shape each tokenizer is measured with. */
export const TARGETS = { claude: 'anthropic', gemini: 'gemini', o200k: 'responses' }

/** Short one-token words for the overhead probes. */
export const WORDS = [
  'apple',
  'river',
  'stone',
  'cloud',
  'green',
  'table',
  'water',
  'light',
  'house',
  'bread',
  'music',
  'paper',
  'night',
  'plant',
  'chair',
  'smile',
]

const isObject = (value) => typeof value === 'object' && value !== null
const list = (value) => (Array.isArray(value) ? value.filter(isObject) : [])
const parseArgs = (value) => (typeof value === 'string' ? (value ? JSON.parse(value) : {}) : value)

/** The text of a content value: a string, or the `text` of its text parts. */
function texts(content) {
  if (typeof content === 'string') return content ? [content] : []
  return list(content)
    .filter((p) => /^(?:text|input_text|output_text)$/.test(p.type) && p.text)
    .map((p) => p.text)
}

/** A tool result's output: a string or a JSON value (AI SDK `{ type, value }` unwrapped). */
function output(value) {
  if (Array.isArray(value)) return texts(value).join('\n')
  if (isObject(value) && /^(?:text|json)$/.test(value.type) && 'value' in value) return value.value
  return value ?? ''
}

const MEDIA = /image|audio|file|document|media/

/** One message in any recognised shape, as `{ role, text, calls, results }`; ids may be null. */
function parse(m) {
  const n = { role: m.role === 'model' ? 'assistant' : m.role, text: [], calls: [], results: [] }
  if (n.role === 'developer') n.role = 'system'
  const call = (id, name, args) => n.calls.push({ id: id ?? null, name, args: parseArgs(args) })
  const result = (id, name, out) =>
    n.results.push({ id: id ?? null, name: name ?? null, output: output(out) })
  switch (m.type) {
    case 'function_call':
      n.role = 'assistant'
      call(m.call_id, m.name, m.arguments)
      return n
    case 'function_call_output':
      n.role = 'tool'
      result(m.call_id, null, m.output)
      return n
    case 'reasoning':
      n.role = 'assistant'
      return n
  }
  for (const c of list(m.tool_calls)) call(c.id, c.function.name, c.function.arguments)
  for (const p of list(m.parts)) {
    if (p.functionCall) call(p.functionCall.id, p.functionCall.name, p.functionCall.args)
    else if (p.functionResponse)
      result(p.functionResponse.id, p.functionResponse.name, p.functionResponse.response)
    else if (p.inlineData || p.fileData) throw new Error('media is not supported')
    else if (typeof p.text === 'string' && !p.thought && p.text) n.text.push(p.text)
  }
  if (typeof m.content === 'string') {
    if (m.role === 'tool') result(m.tool_call_id, m.tool_name, m.content)
    else if (m.content) n.text.push(m.content)
    return n
  }
  for (const p of list(m.content)) {
    if (p.type === 'tool_use') call(p.id, p.name, p.input)
    else if (p.type === 'tool_result') result(p.tool_use_id, null, p.content)
    else if (p.type === 'tool-call') call(p.toolCallId, p.toolName, p.input)
    else if (p.type === 'tool-result') result(p.toolCallId, p.toolName, p.output)
    else if (MEDIA.test(p.type)) throw new Error(`media is not supported: ${p.type}`)
    else n.text.push(...texts([p]))
  }
  return n
}

/**
 * A history in neutral form, one entry per message. Calls without an id get `call_<n>`; results
 * without one answer the oldest unanswered such call, first in, first out, as `trimHistory` pairs
 * them. Results get their call's tool name. Converting the whole history once and then picking the
 * kept entries gives a trimmed history the same ids.
 */
export function toNeutral(messages) {
  const out = messages.map(parse)
  const pending = []
  const names = new Map()
  let next = 0
  for (const n of out) {
    for (const c of n.calls) {
      if (c.id === null) pending.push((c.id = `call_${++next}`))
      names.set(c.id, c.name)
    }
    for (const r of n.results) {
      r.id ??= pending.shift() ?? `orphan_${++next}`
      r.name ??= names.get(r.id) ?? 'unknown'
    }
  }
  return out
}

/** The orphans of a neutral history: calls without a result in it, results without a call. */
export function orphans(neutral) {
  const calls = new Set(neutral.flatMap((n) => n.calls.map((c) => c.id)))
  const results = new Set(neutral.flatMap((n) => n.results.map((r) => r.id)))
  return [
    ...[...calls].filter((id) => !results.has(id)).map((id) => `call ${id} without a result`),
    ...[...results].filter((id) => !calls.has(id)).map((id) => `result ${id} without a call`),
  ]
}

const isEmpty = (n) => !n.text.length && !n.calls.length && !n.results.length
const asString = (value) => (typeof value === 'string' ? value : JSON.stringify(value))

/** Concatenates consecutive messages of the same role (Anthropic, Gemini), results first. */
function merge(messages, key, isResult) {
  const out = []
  for (const m of messages) {
    const last = out.at(-1)
    if (m.role === 'system') out.push(m)
    else if (last?.role === m.role) last[key].push(...m[key])
    else out.push({ ...m, [key]: [...m[key]] })
  }
  for (const m of out)
    if (m.role !== 'system')
      m[key] = [...m[key].filter(isResult), ...m[key].filter((p) => !isResult(p))]
  return out
}

const CONVERT = {
  anthropic: (neutral) =>
    merge(
      neutral.map((n) =>
        n.role === 'system'
          ? { role: 'system', content: n.text.join('\n') }
          : {
              role: n.role === 'assistant' ? 'assistant' : 'user',
              content: [
                ...n.results.map((r) => ({
                  type: 'tool_result',
                  tool_use_id: r.id,
                  content: asString(r.output),
                })),
                ...n.text.map((text) => ({ type: 'text', text })),
                ...n.calls.map((c) => ({
                  type: 'tool_use',
                  id: c.id,
                  name: c.name,
                  input: c.args,
                })),
              ],
            },
      ),
      'content',
      (p) => p.type === 'tool_result',
    ),
  gemini: (neutral) =>
    merge(
      neutral.map((n) =>
        n.role === 'system'
          ? { role: 'system', content: n.text.join('\n') }
          : {
              role: n.role === 'assistant' ? 'model' : 'user',
              parts: [
                ...n.results.map((r) => ({
                  functionResponse: {
                    name: r.name,
                    response: isObject(r.output) ? r.output : { result: r.output },
                  },
                })),
                ...n.text.map((text) => ({ text })),
                // Gemini 3 wants a thought signature on function calls; this documented value
                // skips its check for histories that come from elsewhere.
                ...n.calls.map((c) => ({
                  functionCall: { name: c.name, args: c.args },
                  thoughtSignature: 'skip_thought_signature_validator',
                })),
              ],
            },
      ),
      'parts',
      (p) => !!p.functionResponse,
    ),
  responses: (neutral) =>
    neutral.flatMap((n) => [
      ...n.results.map((r) => ({
        type: 'function_call_output',
        call_id: r.id,
        output: asString(r.output),
      })),
      ...(n.text.length
        ? [{ role: n.role === 'tool' ? 'user' : n.role, content: n.text.join('\n') }]
        : []),
      ...n.calls.map((c) => ({
        type: 'function_call',
        call_id: c.id,
        name: c.name,
        arguments: JSON.stringify(c.args),
      })),
    ]),
}

/**
 * A neutral history in an endpoint's shape. System messages stay `{ role: 'system', content }`
 * messages, which `estimateMessageTokens` counts like any other; `requestBody` moves them to the
 * request's own system field where the endpoint has one. Empty messages (reasoning only) go.
 */
export function fromNeutral(neutral, target) {
  return CONVERT[target](neutral.filter((n) => !isEmpty(n)))
}

const JSON_TYPE = (value) =>
  Array.isArray(value) ? 'array' : value === null ? 'null' : typeof value

/** The tools a history calls, each with the argument names and types seen, for the request. */
export function toolsOf(neutral) {
  const tools = new Map()
  for (const c of neutral.flatMap((n) => n.calls)) {
    const properties = tools.get(c.name) ?? {}
    for (const [key, value] of Object.entries(c.args ?? {}))
      properties[key] = { type: JSON_TYPE(value) }
    tools.set(c.name, properties)
  }
  return [...tools].map(([name, properties]) => ({ name, properties }))
}

const schema = (properties) => ({ type: 'object', properties })

/** The request body that counts `messages` (from `fromNeutral`) with `tools` (from `toolsOf`). */
export function requestBody(target, messages, tools, model) {
  const system = messages.filter((m) => m.role === 'system').map((m) => m.content)
  const rest = messages.filter((m) => m.role !== 'system')
  switch (target) {
    case 'anthropic':
      return {
        model,
        ...(system.length && { system: system.join('\n') }),
        messages: rest,
        ...(tools.length && {
          tools: tools.map((t) => ({ name: t.name, input_schema: schema(t.properties) })),
        }),
      }
    case 'gemini':
      return {
        generateContentRequest: {
          model: `models/${model}`,
          contents: rest,
          ...(system.length && { systemInstruction: { parts: [{ text: system.join('\n') }] } }),
          ...(tools.length && {
            tools: [
              {
                // An object schema without properties is rejected: leave a tool without
                // arguments without parameters.
                functionDeclarations: tools.map((t) => ({
                  name: t.name,
                  description: t.name,
                  ...(Object.keys(t.properties).length && { parameters: schema(t.properties) }),
                })),
              },
            ],
          }),
        },
      }
    default:
      return {
        model,
        input: messages,
        ...(tools.length && {
          tools: tools.map((t) => ({
            type: 'function',
            name: t.name,
            parameters: schema(t.properties),
            strict: false,
          })),
        }),
      }
  }
}

/** A one-word user message: the base every count is measured against, and the tail below. */
export const TAIL = { role: 'user', text: ['a'], calls: [], results: [] }

/**
 * Whether the history needs `TAIL` after it: when it ends with the model's message, which some
 * models reject as a prefill. A history ending with a user message or tool results needs none.
 */
export const needsTail = (neutral) => neutral.findLast((n) => !isEmpty(n))?.role === 'assistant'

/**
 * The exact tokens of a history's messages, without the request's framing and tool definitions:
 * `count` is the history's request (with `TAIL` when `tailed`), `base` the same request with only
 * `TAIL`, which holds one token of text and one `overhead` (the measured per-message overhead).
 */
export const exactTokens = (count, base, tailed, overhead) =>
  count - base + (tailed ? 0 : 1 + overhead)

/**
 * The histories to count for each trim fixture: the whole and each case's distinct kept set, named
 * `<fixture>: <kept indices>`. `skip` says why one is not sent: empty, or orphans in it. A trimmed
 * history with orphans its whole history does not have would be a cut-rule bug, so it throws.
 */
export function histories(fixtures) {
  const out = []
  for (const [file, fixture] of fixtures) {
    const fixtureName = file.replace(/\.json$/, '')
    const neutral = toNeutral(fixture.messages)
    const whole = orphans(neutral)
    const sets = new Map()
    for (const kept of [fixture.messages.map((_, i) => i), ...fixture.cases.map((c) => c.kept)])
      sets.set(kept.join(','), kept)
    for (const [key, kept] of sets) {
      const name = `${fixtureName}: ${key}`
      const found = orphans(kept.map((i) => neutral[i]))
      if (found.some((o) => !whole.includes(o)))
        throw new Error(`${name}: trimming made orphans: ${found.join('; ')}`)
      const skip = !kept.length ? 'empty' : found.length ? `input orphans: ${found.join('; ')}` : ''
      out.push({ name, fixture: fixtureName, kept, ...(skip && { skip }) })
    }
  }
  return out
}

const message = (role, word) => ({ role, text: [word], calls: [], results: [] })

/**
 * The probe for the `message` overhead: `n` user and model exchanges of one word each, then
 * `TAIL`, so it starts and ends with a user message on every endpoint. 2n + 1 messages.
 */
export const exchanges = (n) => [
  ...Array.from({ length: n }, (_, i) => [
    message('user', WORDS[i % 8]),
    message('assistant', WORDS[8 + (i % 8)]),
  ]).flat(),
  TAIL,
]

/**
 * The probe for the `toolPart` overhead: a user message, then `n` tool calls of `lookup` with a
 * one-word argument, each answered by a one-word result. 2n + 1 messages, 2n tool parts.
 */
export const toolExchanges = (n) => [
  message('user', 'Go.'),
  ...Array.from({ length: n }, (_, i) => {
    const id = `call_${i + 1}`
    return [
      {
        role: 'assistant',
        text: [],
        calls: [{ id, name: 'lookup', args: { q: WORDS[i] } }],
        results: [],
      },
      {
        role: 'tool',
        text: [],
        calls: [],
        results: [{ id, name: 'lookup', output: WORDS[8 + i] }],
      },
    ]
  }).flat(),
]

/** The least-squares line through `points` (`[x, y]` pairs). */
export function fitLine(points) {
  const n = points.length
  const mx = points.reduce((s, [x]) => s + x, 0) / n
  const my = points.reduce((s, [, y]) => s + y, 0) / n
  const sxy = points.reduce((s, [x, y]) => s + (x - mx) * (y - my), 0)
  const sxx = points.reduce((s, [x]) => s + (x - mx) ** 2, 0)
  const slope = sxy / sxx
  return { slope, intercept: my - slope * mx }
}

/**
 * The texts `estimate` (`estimateMessageTokens`) counts in a message, through a `countTokens`
 * that records them.
 */
export function textsOf(m, estimate, tokenizer) {
  const found = []
  estimate(m, { tokenizer, countTokens: (t) => (found.push(t), 0) })
  return found
}

/**
 * The exact tokens of a message's text as the estimate walks it: the estimate with `exact` (a map
 * from each text of `textsOf` to its exact count) minus the estimate with every text at 0, which
 * leaves the library's own overhead out.
 */
export const textTokens = (m, estimate, tokenizer, exact) =>
  estimate(m, { tokenizer, countTokens: (t) => exact.get(t) }) -
  estimate(m, { tokenizer, countTokens: () => 0 })
