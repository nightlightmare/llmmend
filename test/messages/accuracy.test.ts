import { describe, expect, it } from 'vitest'
import type { Tokenizer } from '../../src/chunk/index'
import { estimateMessageTokens } from '../../src/messages/index'
import { histories, type TrimFixture } from '../../scripts/message-counts.mjs'
import { fixtureDir } from '../fixtures'

// Exact counts of the trim fixtures' histories from each Provider's counting endpoint, and the
// overheads measured there (scripts/record-message-counts.mjs). Skipped until they are recorded.
interface Counts {
  model: string
  date: string
  overhead: { message: number; toolPart: number }
  histories: { name: string; tokens: number; messages: object[] }[]
}

const recorded = [...fixtureDir('messages/counts')].map(([file, text]): [Tokenizer, Counts] => [
  file.replace(/\.json$/, '') as Tokenizer,
  JSON.parse(text) as Counts,
])

const expected = histories(
  [...fixtureDir('messages/trim')].map(([file, text]): [string, TrimFixture] => [
    file,
    JSON.parse(text) as TrimFixture,
  ]),
)
  .filter((h) => !h.skip)
  .map((h) => h.name)

/** Whether a message holds media: its estimate then depends on `mediaTokens`. */
const hasMedia = (m: object, tokenizer: Tokenizer): boolean =>
  estimateMessageTokens(m, { tokenizer, mediaTokens: 0 }) !==
  estimateMessageTokens(m, { tokenizer, mediaTokens: 1 })

describe.skipIf(!recorded.length)('estimateMessageTokens against recorded counts', () => {
  it('has counts for every tokenizer', () => {
    expect(new Set(recorded.map(([tokenizer]) => tokenizer))).toEqual(
      new Set(['claude', 'gemini', 'o200k']),
    )
  })

  describe.each(recorded)('%s', (tokenizer, counts) => {
    it('has a count for every trimmed history of the trim fixtures', () => {
      const names = counts.histories.map((h) => h.name)
      expect(names).toHaveLength(expected.length)
      expect(new Set(names)).toEqual(new Set(expected))
    })

    it('uses the measured overheads', () => {
      const zero = { tokenizer, countTokens: () => 0 }
      expect(estimateMessageTokens({ role: 'user', content: '' }, zero)).toBe(
        counts.overhead.message,
      )
      expect(estimateMessageTokens({ role: 'tool', tool_call_id: 'a', content: '' }, zero)).toBe(
        counts.overhead.message + counts.overhead.toolPart,
      )
    })

    // The `chunk` presets' bound, on whole histories without media.
    it('is within ±15 % on every media-free history', () => {
      const outside = counts.histories
        .filter((h) => !h.messages.some((m) => hasMedia(m, tokenizer)))
        .map((h) => {
          const estimate = h.messages.reduce(
            (sum, m) => sum + estimateMessageTokens(m, { tokenizer }),
            0,
          )
          return { name: h.name, error: (estimate - h.tokens) / h.tokens }
        })
        .filter(({ error }) => Math.abs(error) > 0.15)
        .map(({ name, error }) => `${name}: ${(error * 100).toFixed(1)} %`)
      expect(outside).toEqual([])
    })
  })
})
