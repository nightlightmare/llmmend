// The shared SSE cases of test/fixtures/cases/sse.json (ADR 0005): parsing edge cases, the line
// decoder, and how one item is encoded. The Python suite runs the same file.
import { describe, it } from 'vitest'
import { cases, expectCase, named } from '../cases'
import { createSSEStream, parseSSE, type SSEEvent } from '../../src/sse/index'
import { createLineDecoder } from '../../src/sse/decoder'

type Chunk = Uint8Array | string

async function* iterate<T>(...items: T[]): AsyncIterable<T> {
  yield* items
}

/** Everything a stream sends, as text. */
async function wire(stream: ReadableStream<Uint8Array>): Promise<string> {
  const decoder = new TextDecoder()
  let out = ''
  for await (const chunk of stream) out += decoder.decode(chunk, { stream: true })
  return out
}

const api = {
  async parseSSE(chunks: Chunk[]): Promise<SSEEvent[]> {
    const events: SSEEvent[] = []
    for await (const event of parseSSE(iterate(...chunks))) events.push(event)
    return events
  },
  decodeLines(chunks: Chunk[]): string[] {
    const decoder = createLineDecoder()
    return chunks.flatMap((chunk) => decoder.push(chunk))
  },
  /** One value sent as `data`, whatever its keys. */
  encodeSSE: (value: unknown): Promise<string> => wire(createSSEStream(iterate({ data: value }))),
  /** One event with its fields. */
  encodeSSEMessage: (message: unknown): Promise<string> => wire(createSSEStream(iterate(message))),
}

describe('shared SSE cases', () => {
  it.each(named(cases('sse')))('%s', (_, c) => expectCase(api, c))
})
