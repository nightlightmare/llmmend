import type { Tokenizer } from 'llmmend/chunk'
// From src by path, not `llmmend/messages`, so test/site runs this file in Node as Vite builds it.
import { estimateMessageTokens, trimHistory, type TrimStrategy } from '../../src/messages'
// Internal, for the grouping only: the playground pairs tool calls by trimHistory's own table.
import { messageClass, toolParts } from '../../src/messages/shape'
import { block, h, type Tool } from './dom'

/** The budget field's default: every example drops something at it. */
export const BUDGET = 150

const anthropicAgent = [
  {
    role: 'user',
    content: 'Find me a flight from Lisbon to Berlin on 12 March, morning if possible.',
  },
  {
    role: 'assistant',
    content: [
      { type: 'text', text: 'Let me search the flights for that day.' },
      {
        type: 'tool_use',
        id: 'toolu_01A',
        name: 'search_flights',
        input: { from: 'LIS', to: 'BER', date: '2027-03-12' },
      },
    ],
  },
  {
    role: 'user',
    content: [
      {
        type: 'tool_result',
        tool_use_id: 'toolu_01A',
        content:
          '[{"flight":"TP 552","departs":"07:05","arrives":"11:20","price":189},{"flight":"LH 1167","departs":"09:40","arrives":"13:55","price":214},{"flight":"FR 1832","departs":"16:15","arrives":"20:30","price":96}]',
      },
    ],
  },
  {
    role: 'assistant',
    content: [{ type: 'tool_use', id: 'toolu_01B', name: 'seat_map', input: { flight: 'TP 552' } }],
  },
  {
    role: 'user',
    content: [
      {
        type: 'tool_result',
        tool_use_id: 'toolu_01B',
        content: 'Window seats left: 4A, 9F, 21A. Aisle seats left: 3C, 12D, 14C, 22D.',
      },
    ],
  },
  {
    role: 'assistant',
    content:
      'TP 552 leaves at 07:05 and lands at 11:20 for €189; window seats 4A, 9F and 21A are still free. LH 1167 at 09:40 costs €214.',
  },
  { role: 'user', content: 'Book TP 552, seat 4A.' },
  {
    role: 'assistant',
    content: [
      {
        type: 'tool_use',
        id: 'toolu_01C',
        name: 'book',
        input: { flight: 'TP 552', seat: '4A' },
      },
    ],
  },
  {
    role: 'user',
    content: [
      {
        type: 'tool_result',
        tool_use_id: 'toolu_01C',
        content: '{"booking":"X7K2QP","status":"confirmed"}',
      },
    ],
  },
  { role: 'assistant', content: 'Booked: TP 552 on 12 March, seat 4A, reference X7K2QP.' },
]

const openaiParallel = [
  {
    role: 'system',
    content: 'You are a weather assistant. Answer in one or two sentences, in the user’s units.',
  },
  { role: 'user', content: 'Is it warmer in Oslo or in Madrid right now?' },
  {
    role: 'assistant',
    content: null,
    tool_calls: [
      {
        id: 'call_oslo',
        type: 'function',
        function: { name: 'get_weather', arguments: '{"city":"Oslo","unit":"celsius"}' },
      },
      {
        id: 'call_madrid',
        type: 'function',
        function: { name: 'get_weather', arguments: '{"city":"Madrid","unit":"celsius"}' },
      },
    ],
  },
  {
    role: 'tool',
    tool_call_id: 'call_oslo',
    content: '{"city":"Oslo","temp":-3,"conditions":"light snow","wind_kmh":14}',
  },
  {
    role: 'tool',
    tool_call_id: 'call_madrid',
    content: '{"city":"Madrid","temp":17,"conditions":"clear","wind_kmh":6}',
  },
  {
    role: 'assistant',
    content: 'Madrid is much warmer: 17 °C and clear, against −3 °C with light snow in Oslo.',
  },
  { role: 'user', content: 'And what should I pack for a weekend in Oslo then?' },
  {
    role: 'assistant',
    content:
      'A warm coat, a hat, gloves and waterproof boots; layers help, since indoors is well heated.',
  },
]

const geminiNoIds = [
  { role: 'user', parts: [{ text: 'What time is it in Tokyo and in New York?' }] },
  {
    role: 'model',
    parts: [
      { functionCall: { name: 'get_time', args: { timezone: 'Asia/Tokyo' } } },
      { functionCall: { name: 'get_time', args: { timezone: 'America/New_York' } } },
    ],
  },
  {
    role: 'user',
    parts: [
      { functionResponse: { name: 'get_time', response: { time: '2027-03-12T22:14:00+09:00' } } },
      { functionResponse: { name: 'get_time', response: { time: '2027-03-12T09:14:00-04:00' } } },
    ],
  },
  {
    role: 'model',
    parts: [{ text: 'It is 22:14 in Tokyo and 09:14 in New York: Tokyo is 13 hours ahead.' }],
  },
  { role: 'user', parts: [{ text: 'Convert 5,000 yen to dollars.' }] },
  {
    role: 'model',
    parts: [{ functionCall: { name: 'convert', args: { amount: 5000, from: 'JPY', to: 'USD' } } }],
  },
  {
    role: 'user',
    parts: [{ functionResponse: { name: 'convert', response: { amount: 33.4, currency: 'USD' } } }],
  },
  { role: 'model', parts: [{ text: '5,000 yen is about 33.40 US dollars.' }] },
]

const responsesReasoning = [
  {
    type: 'message',
    role: 'developer',
    content: 'You help with the user’s calendar. Never book anything without asking first.',
  },
  { role: 'user', content: 'Am I free on Friday afternoon?' },
  {
    type: 'reasoning',
    id: 'rs_01',
    summary: [
      { type: 'summary_text', text: 'I need the calendar for Friday to see the afternoon slots.' },
    ],
    encrypted_content: 'gAAAAABn…',
  },
  {
    type: 'function_call',
    id: 'fc_01',
    call_id: 'call_cal1',
    name: 'list_events',
    arguments: '{"date":"2027-03-12"}',
  },
  {
    type: 'function_call_output',
    call_id: 'call_cal1',
    output:
      '[{"title":"Design review","start":"10:00","end":"11:00"},{"title":"1:1","start":"16:30","end":"17:00"}]',
  },
  {
    type: 'message',
    role: 'assistant',
    content: [
      {
        type: 'output_text',
        text: 'Mostly: you have nothing from 12:00 to 16:30, then a 1:1 until 17:00.',
      },
    ],
  },
  { role: 'user', content: 'Put a dentist appointment at 14:00, one hour.' },
  {
    type: 'reasoning',
    id: 'rs_02',
    summary: [{ type: 'summary_text', text: 'The user asked for it explicitly, so I can book.' }],
    encrypted_content: 'gAAAAABo…',
  },
  {
    type: 'function_call',
    id: 'fc_02',
    call_id: 'call_cal2',
    name: 'create_event',
    arguments: '{"title":"Dentist","date":"2027-03-12","start":"14:00","end":"15:00"}',
  },
  { type: 'function_call_output', call_id: 'call_cal2', output: '{"ok":true,"id":"evt_88"}' },
  {
    type: 'message',
    role: 'assistant',
    content: [{ type: 'output_text', text: 'Done: Dentist on Friday from 14:00 to 15:00.' }],
  },
]

const SYSTEM_PROMPT = `You are the support assistant of an online bookshop.

Tone: friendly, brief, no marketing language. Answer in the customer's language.

What you can do: look up orders by number, explain delivery times (2–4 working days in the EU, 5–10 elsewhere), explain the return policy (30 days, unread books, refund to the original payment method within 5 working days of receiving the parcel), recommend books from the catalogue only.

What you must not do: promise delivery dates the carrier has not confirmed, give discounts, discuss other customers' orders, or invent books, authors or prices.

When a customer is angry, acknowledge the problem first, then give the next concrete step. When you do not know, say so and offer to pass the question to a human colleague; their hours are 9:00–18:00 CET, Monday to Friday.

Format: plain text, no headings; lists only for three or more steps.`

const systemOverBudget = [
  { role: 'system', content: SYSTEM_PROMPT },
  { role: 'user', content: 'Where is my order 10443?' },
  {
    role: 'assistant',
    content: 'Order 10443 left our warehouse yesterday; expect it by Thursday.',
  },
  { role: 'user', content: 'Can I still return the other book from last month?' },
]

const text = (value: unknown) => JSON.stringify(value, null, 2)

/** One message of the result: what it is, its estimate, whether it stays, its tool exchange. */
export interface Row {
  label: string
  preview: string
  tokens: number
  kept: boolean
  /** The index of the tool exchange the message belongs to, in order; absent outside one. */
  group?: number
}

export interface Analysis {
  rows: Row[]
  /** The kept messages' tokens, as trimHistory returns them. */
  tokens: number
  /** Every message's tokens. */
  total: number
  oversized: boolean
}

const PREVIEW = 160

const fields = (m: object) => m as Record<string, unknown>

function label(m: object): string {
  const { role, type } = fields(m)
  return typeof role === 'string' ? role : typeof type === 'string' ? type : '?'
}

function preview(m: object): string {
  const all = JSON.stringify(m) ?? ''
  return all.length > PREVIEW ? `${all.slice(0, PREVIEW)}…` : all
}

/**
 * The tool exchange of each message: from the call to its last result, paired as trimHistory pairs
 * them (ids, or in order without ids). Overlapping exchanges are one group; a reasoning item glued
 * to the call after it joins that call's group.
 */
function groups(messages: readonly object[]): (number | undefined)[] {
  const end: number[] = messages.map((_, i) => i)
  const open = new Map<string, number>()
  const queue: number[] = []
  messages.forEach((m, i) => {
    const [calls, results] = toolParts(m)
    for (const id of results) {
      const call = id === null ? queue.shift() : open.get(id)
      if (id !== null) open.delete(id)
      if (call !== undefined) end[call] = Math.max(end[call]!, i)
    }
    for (const id of calls) {
      if (id === null) queue.push(i)
      else if (!open.has(id)) open.set(id, i)
    }
  })
  const result: (number | undefined)[] = []
  let count = 0
  for (let i = 0; i < messages.length; i++) {
    let last = end[i]!
    if (last === i) {
      const m = messages[i]!
      // Reasoning glued to a call that opens an exchange.
      if (messageClass(m, toolParts(m)[1]) === 'glued' && (end[i + 1] ?? i + 1) > i + 1)
        last = end[i + 1]!
      else continue
    }
    for (let j = i; j <= last; j++) last = Math.max(last, end[j]!)
    for (let j = i; j <= last; j++) result[j] = count
    count++
    i = last
  }
  return result
}

/** The tab's result as data, or the reason there is none: `invalid`, `notArray` or an error message. */
export function analyse(
  input: string,
  options: Record<string, string>,
): Analysis | { error: string } {
  let raw: unknown
  try {
    raw = JSON.parse(input)
  } catch {
    return { error: 'invalid' }
  }
  if (!Array.isArray(raw)) return { error: 'notArray' }
  const tokenizer: Tokenizer =
    options.tokenizer === 'claude' || options.tokenizer === 'gemini' ? options.tokenizer : 'o200k'
  const strategy: TrimStrategy = options.strategy === 'drop-oldest' ? 'drop-oldest' : 'keep-system'
  const messages = raw as object[]
  let trimmed
  try {
    trimmed = trimHistory(messages, { budget: Number(options.budget), strategy, tokenizer })
  } catch (error) {
    return { error: (error as Error).message }
  }
  const kept = new Set(trimmed.messages)
  const group = groups(messages)
  const rows = messages.map((m, i): Row => {
    const row: Row = {
      label: label(m),
      preview: preview(m),
      tokens: estimateMessageTokens(m, { tokenizer }),
      kept: kept.has(m),
    }
    if (group[i] !== undefined) row.group = group[i]
    return row
  })
  return {
    rows,
    tokens: trimmed.tokens,
    total: rows.reduce((sum, row) => sum + row.tokens, 0),
    oversized: trimmed.oversized === true,
  }
}

function message(row: Row, t: Parameters<Tool['render']>[2]) {
  return h(
    'article',
    { class: row.kept ? 'message' : 'message dropped' },
    h(
      'header',
      {},
      h('strong', {}, row.label),
      ` · ${row.tokens} ${t.messages.tokens} · `,
      h(
        'span',
        { class: row.kept ? 'ok' : 'failed' },
        row.kept ? t.messages.kept : t.messages.dropped,
      ),
    ),
    h('pre', {}, row.preview),
  )
}

export const tool: Tool = {
  samples: {
    'anthropic-agent': text(anthropicAgent),
    'openai-parallel': text(openaiParallel),
    'gemini-no-ids': text(geminiNoIds),
    'responses-reasoning': text(responsesReasoning),
    'system-over-budget': text(systemOverBudget),
  },
  render(input, options, t) {
    const result = analyse(input, options)
    if ('error' in result) {
      const { error } = result
      return h(
        'p',
        { class: 'status failed' },
        error === 'invalid' || error === 'notArray' ? t.messages[error] : error,
      )
    }
    const { rows } = result
    const keptCount = rows.filter((row) => row.kept).length
    // Consecutive messages of one exchange share a frame.
    const items: HTMLElement[] = []
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i]!
      if (row.group === undefined) {
        items.push(message(row, t))
        continue
      }
      const members: HTMLElement[] = []
      for (; i < rows.length && rows[i]!.group === row.group; i++)
        members.push(message(rows[i]!, t))
      i--
      items.push(
        h(
          'div',
          { class: 'exchange' },
          h('span', { class: 'exchange-label' }, t.messages.exchange),
          ...members,
        ),
      )
    }
    return h(
      'div',
      {},
      h(
        'p',
        { class: result.oversized ? 'status failed' : 'status ok' },
        `${t.messages.kept}: ${keptCount} / ${rows.length} · ${result.tokens} / ${Number(options.budget) || 0} ${t.messages.tokens}`,
      ),
      result.oversized && h('p', { class: 'status failed' }, t.messages.oversized),
      h('p', {}, `${t.messages.total}: ${result.total} ${t.messages.tokens}`),
      block(t.messages.messages, ...items),
      h('p', { class: 'note' }, t.messages.note),
    )
  },
}
