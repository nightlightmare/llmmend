// The probes behind the README's "Compared with other packages" table (ADR 0017). Every cell
// calls the package on the fixed inputs that the footnotes describe and returns what the
// README says: `Yes`, `No`, `Partly` (with the footnote it justifies) or, for a row the package
// does not try, an empty cell. A probe that finds the footnote's claim no longer true returns
// the cell without the footnote, so `pnpm compare --check` fails until the README is updated.
import {
  MarkdownTextSplitter,
  RecursiveCharacterTextSplitter,
  TokenTextSplitter,
} from '@langchain/textsplitters'
import * as ai from 'ai'
import { MockLanguageModelV4, convertArrayToReadableStream } from 'ai/test'
import * as bejp from 'best-effort-json-parser'
import { EventSourceParserStream } from 'eventsource-parser/stream'
import { jsonrepair } from 'jsonrepair'
import { chunkText } from 'llmmend/chunk'
import { extractJson } from 'llmmend/json'
import { parseSSE, streamJson, streamLlm, streamText } from 'llmmend/sse'
import * as partialJson from 'partial-json'

/** The package columns, in the README's order. */
export const PACKAGES = [
  'llmmend',
  'jsonrepair',
  'partial-json',
  'best-effort-json-parser',
  'eventsource-parser',
  'ai',
  '@langchain/textsplitters',
] as const

export type Package = (typeof PACKAGES)[number]
export type Value = 'Yes' | 'No' | 'Partly' | ''

/**
 * One cell: its value and the footnote that explains it. `count` is a number the footnote
 * quotes ("in 23"), which the check finds in the footnote's text.
 */
export interface Cell {
  value: Value
  note?: number
  count?: number
}

type Probe = () => Cell | Promise<Cell>

export interface Row {
  label: string
  probes: Record<Package, Probe>
}

export interface Section {
  section: string
  rows: Row[]
}

/** Deep equality for parsed JSON, whose key order follows the input. */
const same = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b)

const yes: Cell = { value: 'Yes' }
const no: Cell = { value: 'No' }
/** The package does not try: a declared cell, not a probe (see `NOT_TRIED`). */
const empty: Cell = { value: '' }

/** `Yes` when every input passed, `No` when none did, `Partly` with the footnote in between. */
function grade(passed: boolean[], note?: number): Cell {
  if (passed.every(Boolean)) return yes
  if (!passed.some(Boolean)) return no
  return note === undefined ? { value: 'Partly' } : { value: 'Partly', note }
}

/** The value, or `undefined` when the call throws: a rejected input fails its probe. */
async function attempt<T>(fn: () => T | Promise<T>): Promise<T | undefined> {
  try {
    return await fn()
  } catch {
    return undefined
  }
}

// The packages' own entry points, each reading a whole reply or JSON text.
bejp.disableErrorLogging()
const readers = {
  llmmend: (text: string) => {
    const res = extractJson(text)
    return res.ok ? res.value : undefined
  },
  jsonrepair: (text: string) => JSON.parse(jsonrepair(text)) as unknown,
  'partial-json': (text: string) => partialJson.parse(text) as unknown,
  'best-effort-json-parser': (text: string) => bejp.parse(text) as unknown,
  ai: async (text: string) => (await ai.parsePartialJson(text)).value,
}
type Reader = keyof typeof readers
const read = (pkg: Reader, text: string) => attempt(() => readers[pkg](text))

// --- JSON ---------------------------------------------------------------------------------------

const CITY = { city: 'Paris', temp: 21 }

/** A reply that is all one fence, one with text around the fence, JSON inside a sentence, and
 * JSON after a `<think>` block that holds a draft. */
const FIND = {
  wholeFence: '```json\n{"city": "Paris", "temp": 21}\n```',
  aroundFence: 'Here it is:\n```json\n{"city": "Paris", "temp": 21}\n```\nAnything else?',
  sentence: 'The weather is {"city": "Paris", "temp": 21} as requested.',
  think: '<think>Maybe {"city": "Rome"}?</think>\n{"city": "Paris", "temp": 21}',
}

async function finds(pkg: Reader): Promise<Cell> {
  const results = await Promise.all(Object.values(FIND).map((text) => read(pkg, text)))
  const passed = results.map((value) => same(value, CITY))
  const [, around, sentence] = results
  // ¹ Text around the fence gives an array that mixes the text and the value.
  if (pkg === 'jsonrepair' && Array.isArray(around) && around.some((x) => typeof x === 'string'))
    return grade(passed, 1)
  // ² For JSON inside a sentence it returns the first word.
  if (pkg === 'best-effort-json-parser' && sentence === 'The') return grade(passed, 2)
  return grade(passed)
}

/** Single quotes, a `//` comment, a trailing comma inside the value, Python constants. */
const REPAIR: [text: string, value: unknown][] = [
  ["{'city': 'Paris', 'temp': 21}", CITY],
  ['{\n  "city": "Paris", // the capital\n  "temp": 21\n}', CITY],
  ['{"tags": ["a", "b",], "temp": 21}', { tags: ['a', 'b'], temp: 21 }],
  ['{"sunny": True, "rain": None, "snow": False}', { sunny: true, rain: null, snow: false }],
]

async function repairs(pkg: Reader): Promise<Cell> {
  const results = await Promise.all(REPAIR.map(([text]) => read(pkg, text)))
  const passed = results.map((value, i) => same(value, REPAIR[i]?.[1]))
  const [quotes, comment, , python] = results
  // ³ Trailing commas only: a `//` comment ends the object, single quotes give `{}`.
  if (pkg === 'partial-json' && same(comment, { city: 'Paris' }) && same(quotes, {}))
    return grade(passed, 3)
  // ⁴ Python's `True`, `None` and `False` come back as strings.
  const constants = python as Record<string, unknown> | undefined
  if (pkg === 'best-effort-json-parser' && typeof constants?.['sunny'] === 'string')
    return grade(passed, 4)
  return grade(passed)
}

/** Cut off inside a string inside an array. */
async function truncated(pkg: Reader): Promise<Cell> {
  const value = (await read(pkg, '{"city": "Paris", "tags": ["a", "bc')) as
    | { city?: unknown; tags?: unknown[] }
    | undefined
  return value?.city === 'Paris' && value.tags?.[0] === 'a' ? yes : no
}

const BROKEN = '{"city": "Paris", // the capital\n"temp": 21,}'

const reports: Record<Reader, Probe> = {
  llmmend: () => {
    const res = extractJson(BROKEN)
    const codes = new Set(res.issues.map((issue) => issue.code))
    return codes.has('comment_removed') && codes.has('trailing_comma') ? yes : no
  },
  // A string and nothing else.
  jsonrepair: () => (typeof jsonrepair(BROKEN) === 'string' ? no : yes),
  // The value and nothing else.
  'partial-json': () => (same(partialJson.parse(BROKEN), { city: 'Paris' }) ? no : yes),
  // Its logger reports extra text after the value, not the repairs.
  'best-effort-json-parser': () => {
    const logged: unknown[] = []
    bejp.setErrorLogger((...args: unknown[]) => logged.push(args))
    try {
      const value = bejp.parse(BROKEN)
      return same(value, CITY) && logged.length === 0 ? no : yes
    } finally {
      bejp.disableErrorLogging()
    }
  },
  // ⁵ `parsePartialJson` says `repaired-parse`, not what changed.
  ai: async () => {
    const res = await ai.parsePartialJson('{"city": "Paris", "temp": 2')
    return res.state === 'repaired-parse' && same(Object.keys(res), ['value', 'state'])
      ? { value: 'Partly', note: 5 }
      : { value: 'Partly' }
  },
}

/** A Standard Schema (with the JSON Schema that the AI SDK asks for) that counts its calls. */
function citySchema() {
  const schema = {
    calls: 0,
    '~standard': {
      version: 1 as const,
      vendor: 'compare',
      validate(value: unknown) {
        schema.calls++
        const city = (value as { city?: unknown } | null)?.city
        return typeof city === 'string' ? { value } : { issues: [{ message: 'city: string' }] }
      },
      jsonSchema: {
        input: () => ({ type: 'object' }),
        output: () => ({ type: 'object' }),
      },
    },
  }
  return schema
}

/** Calls every function the package exports with a reply and the schema, as an argument and as
 * the `schema` option: `No` when none of them validates with it. */
async function neverValidates(exports: Record<string, unknown>): Promise<Cell> {
  const schema = citySchema()
  for (const fn of Object.values(exports)) {
    if (typeof fn !== 'function') continue
    await attempt(() => fn('{"city": 1}', schema))
    await attempt(() => fn('{"city": 1}', { schema }))
  }
  return schema.calls === 0 ? no : yes
}

const validates: Record<Reader, Probe> = {
  llmmend: () => {
    const schema = citySchema()
    const good = extractJson('Sure: {"city": "Paris"}', { schema })
    const bad = extractJson('Sure: {"city": 1}', { schema })
    return good.ok && !bad.ok && bad.error === 'schema_mismatch' ? yes : no
  },
  jsonrepair: () => neverValidates({ jsonrepair }),
  'partial-json': () => neverValidates(partialJson),
  'best-effort-json-parser': () => neverValidates(bejp),
  // ⁶ `Output.object` validates the text of its own model calls, which must be strict JSON: a
  // reply you already have with any text around the JSON is rejected before the schema runs.
  ai: async () => {
    const schema = citySchema()
    const output = ai.Output.object({ schema: schema as never })
    const parse = (text: string) => attempt(() => output.parseCompleteOutput({ text }, {} as never))
    const strict = await parse('{"city": "Paris"}')
    const strictCalls = schema.calls
    const prose = await parse('Sure: {"city": "Paris"}')
    return same(strict, { city: 'Paris' }) &&
      strictCalls === 1 &&
      prose === undefined &&
      schema.calls === 1
      ? { value: 'Partly', note: 6 }
      : { value: 'Partly' }
  },
}

// --- Streams ------------------------------------------------------------------------------------

const encoder = new TextEncoder()

/** The bytes of a stream in chunks of 3 bytes, so lines and UTF-8 characters split. */
function bytes(text: string): Uint8Array[] {
  const all = encoder.encode(text)
  const chunks: Uint8Array[] = []
  for (let i = 0; i < all.length; i += 3) chunks.push(all.slice(i, i + 3))
  return chunks
}

const body = (text: string) =>
  new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of bytes(text)) controller.enqueue(chunk)
      controller.close()
    },
  })

const response = (text: string) => new Response(body(text))

async function collect<T>(iterable: AsyncIterable<T> | ReadableStream<T>): Promise<T[]> {
  const items: T[] = []
  for await (const item of iterable as AsyncIterable<T>) items.push(item)
  return items
}

/** Two events whose data hold multi-byte characters, split across chunks. */
const UTF8_SSE = 'data: {"text": "héllo"}\n\nevent: message\ndata: {"text": "日本語"}\n\n'
const UTF8_DATA = ['{"text": "héllo"}', '{"text": "日本語"}']

/** The same reply, "Hi there", from Anthropic and from OpenAI Chat Completions. */
const ANTHROPIC = [
  'event: message_start',
  'data: {"type":"message_start","message":{"id":"msg_1","role":"assistant","content":[]}}',
  '',
  'event: content_block_start',
  'data: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}',
  '',
  'event: content_block_delta',
  'data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Hi"}}',
  '',
  'event: content_block_delta',
  'data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":" there"}}',
  '',
  'event: content_block_stop',
  'data: {"type":"content_block_stop","index":0}',
  '',
  'event: message_delta',
  'data: {"type":"message_delta","delta":{"stop_reason":"end_turn"}}',
  '',
  'event: message_stop',
  'data: {"type":"message_stop"}',
  '',
  '',
].join('\n')

const openai = (pieces: string[]) =>
  [
    ...pieces.map(
      (content) =>
        `data: ${JSON.stringify({ id: 'c1', choices: [{ index: 0, delta: { content } }] })}\n\n`,
    ),
    'data: {"id":"c1","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n',
    'data: [DONE]\n\n',
  ].join('')

const OPENAI = openai(['Hi', ' there'])
const STREAMS = [ANTHROPIC, OPENAI]

/** A UTF-8 decoder stream, typed for `pipeThrough` on a byte stream. */
const decoder = () => new TextDecoderStream() as unknown as ReadableWritablePair<string, Uint8Array>

/** eventsource-parser's documented pipeline: the platform decodes the bytes, then its parser. */
const eventsourceData = (text: string) =>
  collect(body(text).pipeThrough(decoder()).pipeThrough(new EventSourceParserStream())).then(
    (events) => events.map((event) => event.data),
  )

/** The AI SDK's own SSE reader: each event's data, parsed as JSON. */
const aiData = async (text: string) =>
  (await collect(ai.parseJsonEventStream({ stream: body(text), schema: undefined as never }))).map(
    (result) => (result as { success: boolean; value?: unknown }).value,
  )

/** The text that the provider-specific events spell, read the same way for every stream. */
const sameText = (events: unknown[]) => events.map((event) => (event as { text?: unknown }).text)

/** A model for the AI SDK's own calls, which streams `pieces` as text. */
function mockModel(pieces: string[]) {
  return new MockLanguageModelV4({
    doStream: async () => ({
      stream: convertArrayToReadableStream([
        { type: 'stream-start', warnings: [] },
        { type: 'text-start', id: '1' },
        ...pieces.map((delta) => ({ type: 'text-delta', id: '1', delta })),
        { type: 'text-end', id: '1' },
        {
          type: 'finish',
          finishReason: { unified: 'stop', raw: 'stop' },
          usage: { inputTokens: { total: 1 }, outputTokens: { total: 1 } },
        },
      ] as never),
    }),
  })
}

const parsesSse: Partial<Record<Package, Probe>> = {
  llmmend: async () => {
    const events = await collect(parseSSE(body(UTF8_SSE)))
    return same(
      events.map((event) => event.data),
      UTF8_DATA,
    )
      ? yes
      : no
  },
  'eventsource-parser': async () => (same(await eventsourceData(UTF8_SSE), UTF8_DATA) ? yes : no),
  ai: async () =>
    same(
      await aiData(UTF8_SSE),
      UTF8_DATA.map((data) => JSON.parse(data)),
    )
      ? yes
      : no,
}

/** The text of both streams, read without naming the provider. */
async function llmmendText(): Promise<string[]> {
  return Promise.all(
    STREAMS.map(async (text) => (await collect(streamText(response(text)))).join('')),
  )
}

const oneFormat: Partial<Record<Package, Probe>> = {
  llmmend: async () => (same(await llmmendText(), ['Hi there', 'Hi there']) ? yes : no),
  // Each provider's own JSON, as text: the caller must know every format.
  'eventsource-parser': async () => {
    const data = await Promise.all(STREAMS.map(eventsourceData))
    return data.every((events) => events.every((event) => typeof event === 'string')) ? no : yes
  },
  // ⁷ Its parser returns each provider's own JSON; one event format comes from its own model
  // calls (`streamText` with a provider package), not from a stream you fetch.
  ai: async () => {
    const raw = await Promise.all(STREAMS.map(aiData))
    const unified = raw.some((events) => sameText(events).some((text) => typeof text === 'string'))
    const viaModel = await collect(
      ai.streamText({ model: mockModel(['Hi', ' there']), prompt: '' }).textStream,
    )
    return !unified && viaModel.join('') === 'Hi there' ? { value: 'Partly', note: 7 } : no
  },
}

const detects: Partial<Record<Package, Probe>> = {
  llmmend: async () => {
    // No `provider` option: the adapter is picked from the stream.
    const types = await Promise.all(
      STREAMS.map(async (text) => (await collect(streamLlm(response(text)))).map((e) => e.type)),
    )
    return types.every((list) => list.includes('text') && list.at(-1) === 'done') ? yes : no
  },
  // Events are `{ event, data, id }`: nothing says which provider sent them.
  'eventsource-parser': async () => {
    const events = await collect(
      body(ANTHROPIC).pipeThrough(decoder()).pipeThrough(new EventSourceParserStream()),
    )
    return events.every((event) =>
      Object.keys(event).every((k) => ['event', 'data', 'id'].includes(k)),
    )
      ? no
      : yes
  },
  // Its parser returns the provider's JSON unchanged; a model call names its provider up front.
  ai: async () => {
    const [anthropic, openaiEvents] = await Promise.all(STREAMS.map(aiData))
    return same(
      anthropic,
      ANTHROPIC.split('\n')
        .filter((line) => line.startsWith('data: '))
        .map((line) => JSON.parse(line.slice(6))),
    ) && openaiEvents?.length === 3
      ? no
      : yes
  },
}

/** `{"city": "Paris", "temp": 21}`, arriving in three pieces. */
const JSON_PIECES = ['{"city": "Pa', 'ris", "temp": 2', '1}']

const partials: Partial<Record<Package, Probe>> = {
  llmmend: async () => {
    const items = await collect(streamJson(response(openai(JSON_PIECES))))
    const partial = items.filter((item) => !item.done)
    return partial.length >= 2 && same(partial[0]?.partial, { city: 'Pa' }) ? yes : no
  },
  // Its data are strings: a partial value would need another package.
  'eventsource-parser': async () => {
    const data = await eventsourceData(openai(JSON_PIECES))
    return data.every((event) => typeof event === 'string') ? no : yes
  },
  // ⁷ Partial values come from its own model calls (`Output.object`), not from a fetched stream.
  ai: async () => {
    const result = ai.streamText({
      model: mockModel(JSON_PIECES),
      prompt: '',
      output: ai.Output.object({ schema: citySchema() as never }),
    })
    const values = await collect(result.partialOutputStream)
    return same(values[0], { city: 'Pa' }) ? { value: 'Partly', note: 7 } : no
  },
}

// --- Chunks -------------------------------------------------------------------------------------

const PROSE =
  'One two three four five six seven eight nine ten. Eleven twelve thirteen fourteen fifteen.\n\n' +
  'Sixteen seventeen eighteen nineteen twenty. Twenty-one twenty-two twenty-three twenty-four.'

/** Runs `fn` with a `fetch` that records each URL and fails, as if offline. */
async function offline<T>(
  fn: () => Promise<T>,
): Promise<{ result: T | undefined; urls: string[] }> {
  const urls: string[] = []
  const real = globalThis.fetch
  globalThis.fetch = (async (url: string | URL | Request) => {
    urls.push(String(url instanceof Request ? url.url : url))
    throw new TypeError('offline')
  }) as typeof fetch
  try {
    return { result: await attempt(fn), urls }
  } finally {
    globalThis.fetch = real
  }
}

const tokenChunks: Partial<Record<Package, Probe>> = {
  llmmend: async () => {
    const { result, urls } = await offline(async () => chunkText(PROSE, { maxTokens: 12 }))
    return urls.length === 0 && result !== undefined && result.every((c) => c.tokens <= 12)
      ? yes
      : no
  },
  // ⁸ `TokenTextSplitter` fetches the tokenizer from `tiktoken.pages.dev` at run time;
  // `RecursiveCharacterTextSplitter` counts characters.
  '@langchain/textsplitters': async () => {
    const { result, urls } = await offline(() =>
      new TokenTextSplitter({ chunkSize: 12, chunkOverlap: 0 }).splitText(PROSE),
    )
    const characters = await new RecursiveCharacterTextSplitter({
      chunkSize: 12,
      chunkOverlap: 0,
    }).splitText(PROSE)
    const fetches = result === undefined && urls.some((url) => url.includes('tiktoken.pages.dev'))
    return fetches && characters.every((chunk) => chunk.length <= 12)
      ? { value: 'Partly', note: 8 }
      : { value: 'Partly' }
  },
}

const TABLE =
  '| Model | Context | Price |\n| --- | --- | --- |\n| small | 32k | $0.10 |\n' +
  '| medium | 128k | $0.50 |\n| large | 1M | $2.00 |\n'
const FENCE = '```ts\nconst res = extractJson(reply)\nif (res.ok) console.log(res.value)\n```\n'
const MARKDOWN =
  '# Models\n\nPick a model by the size of your documents and by price. Larger contexts cost ' +
  `more per token.\n\n${TABLE}\nPrices are per million input tokens. Output tokens cost about ` +
  'four times as much.\n\n## Usage\n\nCall the function on the reply and check the result ' +
  `before you use the value.\n\n${FENCE}\nThat is all you need.\n`

/** 42 chunk sizes, in characters, from the larger block's size (with its line break) up. */
export const CHUNK_SIZES: number[] = Array.from(
  { length: 42 },
  (_, i) => Math.max(TABLE.length, FENCE.length) + 3 * i,
)

/** How many of the chunk sizes cut the table or the fence, although each fits in one chunk. */
async function cuts(split: (size: number) => Promise<string[]> | string[]): Promise<number> {
  let count = 0
  for (const size of CHUNK_SIZES) {
    const chunks = await split(size)
    // Splitters may trim a chunk: the block's own text is what must stay together.
    const whole = [TABLE, FENCE].every((block) => chunks.some((c) => c.includes(block.trimEnd())))
    if (!whole) count++
  }
  return count
}

const keepsBlocks: Partial<Record<Package, Probe>> = {
  llmmend: async () => {
    const count = await cuts((size) =>
      chunkText(MARKDOWN, { maxTokens: size, mode: 'markdown', countTokens: (t) => t.length }).map(
        (c) => c.text,
      ),
    )
    return count === 0 ? yes : no
  },
  // ⁹ In our test of 42 chunk sizes, its Markdown splitter cut a block that fit in `count`.
  '@langchain/textsplitters': async (): Promise<Cell> => {
    const count = await cuts((size) =>
      new MarkdownTextSplitter({ chunkSize: size, chunkOverlap: 0 }).splitText(MARKDOWN),
    )
    if (count === 0) return yes
    if (count === CHUNK_SIZES.length) return no
    return { value: 'Partly', note: 9, count }
  },
}

/** Whether some chunk starts with text (three characters or more) that ends the one before. */
const overlaps = (chunks: string[]) =>
  chunks.slice(1).some((chunk, i) => {
    const previous = chunks[i] ?? ''
    for (let k = Math.min(chunk.length, previous.length); k >= 3; k--)
      if (previous.endsWith(chunk.slice(0, k))) return true
    return false
  })

const overlap: Partial<Record<Package, Probe>> = {
  llmmend: () =>
    overlaps(chunkText(PROSE, { maxTokens: 12, overlap: 4 }).map((c) => c.text)) ? yes : no,
  '@langchain/textsplitters': async () =>
    overlaps(
      await new RecursiveCharacterTextSplitter({ chunkSize: 40, chunkOverlap: 15 }).splitText(
        PROSE,
      ),
    )
      ? yes
      : no,
}

// --- The table ----------------------------------------------------------------------------------

/**
 * The cells of packages that do not try a row: a JSON parser does not parse SSE, an SSE parser
 * does not read JSON, a text splitter does neither, and so on. They are declared, not probed:
 * there is nothing to call.
 */
export const NOT_TRIED: Record<'json' | 'streams' | 'chunks', readonly Package[]> = {
  json: ['eventsource-parser', '@langchain/textsplitters'],
  streams: ['jsonrepair', 'partial-json', 'best-effort-json-parser', '@langchain/textsplitters'],
  chunks: ['jsonrepair', 'partial-json', 'best-effort-json-parser', 'eventsource-parser', 'ai'],
}

/** A row whose probes cover the packages that try it; the others get the empty cell. */
function row(
  label: string,
  group: keyof typeof NOT_TRIED,
  probes: Partial<Record<Package, Probe>>,
): Row {
  const all = {} as Record<Package, Probe>
  for (const pkg of PACKAGES) {
    const probe = probes[pkg]
    if (NOT_TRIED[group].includes(pkg)) {
      if (probe) throw new Error(`${label}: ${pkg} is declared as not trying this row`)
      all[pkg] = () => empty
    } else if (probe) all[pkg] = probe
    else throw new Error(`${label}: no probe for ${pkg}`)
  }
  return { label, probes: all }
}

const forReaders = (fn: (pkg: Reader) => Promise<Cell>): Record<Reader, Probe> => ({
  llmmend: () => fn('llmmend'),
  jsonrepair: () => fn('jsonrepair'),
  'partial-json': () => fn('partial-json'),
  'best-effort-json-parser': () => fn('best-effort-json-parser'),
  ai: () => fn('ai'),
})

/** The feature rows of the README table, by section, in order. */
export const TABLE_ROWS: Section[] = [
  {
    section: 'JSON',
    rows: [
      row('Finds JSON in prose, code fences and `<think>` blocks', 'json', forReaders(finds)),
      row(
        'Repairs quotes, comments, trailing commas, Python constants',
        'json',
        forReaders(repairs),
      ),
      row('Reads truncated JSON as a partial value', 'json', forReaders(truncated)),
      row('Reports what was repaired', 'json', reports),
      row('Validates with Zod, Valibot, ArkType (Standard Schema)', 'json', validates),
    ],
  },
  {
    section: 'Streams',
    rows: [
      row('Parses SSE', 'streams', parsesSse),
      row('One event format for Anthropic, OpenAI, Gemini, any `fetch`', 'streams', oneFormat),
      row('Detects the provider', 'streams', detects),
      row('Partial JSON values while the reply streams', 'streams', partials),
    ],
  },
  {
    section: 'Chunks',
    rows: [
      row('Token-sized chunks without downloading a tokenizer', 'chunks', tokenChunks),
      row('Keeps code fences and tables whole when they fit', 'chunks', keepsBlocks),
      row('Overlap between chunks', 'chunks', overlap),
    ],
  },
]
