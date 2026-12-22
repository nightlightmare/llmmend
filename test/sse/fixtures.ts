import { expect } from 'vitest'
import { fixtureDir } from '../fixtures'
import { type LlmEvent, type Provider, type StreamLlmOptions, streamLlm } from '../../src/sse/index'

const encoder = new TextEncoder()

/**
 * The Provider each fixture directory is read with (`test/fixtures/sse/providers.json`, shared
 * with the Python suite: ADR 0005).
 */
export const PROVIDERS: Record<string, Exclude<Provider, object>> = JSON.parse(
  fixtureDir('sse').get('providers.json') ?? '{}',
) as Record<string, Exclude<Provider, object>>

/** The fixture directories read with `provider`. */
export const dirsOf = (provider: string): string[] =>
  Object.keys(PROVIDERS).filter((dir) => PROVIDERS[dir] === provider)

/**
 * The recorded and synthetic streams of one fixture directory, by case name, with the Provider
 * each is read with. A directory mapped to 'auto' (`contrib/`, streams from report issues, ADR
 * 0016) holds streams of any Provider: each is read with its meta's `provider`, else detected.
 */
export function sseFixtures(
  dir: string,
): { name: string; provider: Exclude<Provider, object>; bytes: Uint8Array }[] {
  const files = fixtureDir(`sse/${dir}`)
  return [...files]
    .filter(([f]) => f.endsWith('.sse'))
    .map(([f, text]) => {
      const name = f.slice(0, -'.sse'.length)
      let provider = PROVIDERS[dir] ?? 'auto'
      if (provider === 'auto') {
        const meta = JSON.parse(files.get(`${name}.meta.json`) ?? '{}') as {
          provider?: Exclude<Provider, object>
        }
        provider = meta.provider ?? 'auto'
      }
      return { name, provider, bytes: encoder.encode(text) }
    })
}

/**
 * Every stream read with `provider`, named `<directory>/<case>`: those of its directories and
 * those of `contrib/` whose meta names it.
 */
export const fixturesOf = (
  provider: string,
): { name: string; provider: Exclude<Provider, object>; bytes: Uint8Array }[] =>
  Object.keys(PROVIDERS).flatMap((dir) =>
    sseFixtures(dir)
      .filter((f) => f.provider === provider)
      .map((f) => ({ ...f, name: `${dir}/${f.name}` })),
  )

export function byteStream(chunks: Uint8Array[]): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      for (const c of chunks) controller.enqueue(c)
      controller.close()
    },
  })
}

export async function collectEvents(
  source: Parameters<typeof streamLlm>[0],
  options: StreamLlmOptions,
): Promise<LlmEvent[]> {
  const events: LlmEvent[] = []
  for await (const event of streamLlm(source, options)) events.push(event)
  return events
}

const USAGE_KEYS = [
  'inputTokens',
  'outputTokens',
  'cacheReadTokens',
  'cacheWriteTokens',
  'reasoningTokens',
] as const

/** The guarantees every stream must keep, whatever the Provider. */
export function expectInvariants(events: LlmEvent[]): void {
  const done = events.filter((e) => e.type === 'done')
  expect(done).toHaveLength(1)
  expect(events.at(-1)?.type).toBe('done')

  const started = new Set<number>()
  const last: Partial<Record<(typeof USAGE_KEYS)[number], number>> = {}
  for (const event of events) {
    if (event.type === 'tool_call_start') {
      expect(started.has(event.index)).toBe(false)
      started.add(event.index)
    }
    if (event.type === 'tool_call_delta') expect(started.has(event.index)).toBe(true)
    if (event.type === 'usage') {
      // Cumulative: a count once reported never disappears or shrinks.
      for (const key of USAGE_KEYS) {
        const previous = last[key]
        if (previous !== undefined) expect(event[key]).toBeGreaterThanOrEqual(previous)
        const value = event[key]
        if (value !== undefined) last[key] = value
      }
    }
  }
}
