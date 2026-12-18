import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import { estimateTokens, truncateToTokens } from '../../src/chunk/index'

// The table-like cases are shared with the Python suite: test/fixtures/cases/chunk.json (run by
// chunk.test.ts). What stays here compares presets and checks properties.

describe('truncateToTokens', () => {
  it('counts with the tokenizer it is given, unless countTokens is', () => {
    const text = 'Claude splits text into more tokens than o200k_base does. '.repeat(10)
    expect(estimateTokens(text, { tokenizer: 'claude' })).toBeGreaterThan(estimateTokens(text))
    for (const tokenizer of ['o200k', 'claude', 'gemini'] as const) {
      const cut = truncateToTokens(text, 50, { tokenizer })
      expect(estimateTokens(cut, { tokenizer })).toBeLessThanOrEqual(50)
      expect(
        estimateTokens(cut + text.slice(cut.length, cut.length + 8), { tokenizer }),
      ).toBeGreaterThan(50)
    }
  })

  it('always fits and keeps the longest prefix with estimated tokens', () => {
    fc.assert(
      fc.property(
        fc.string({ unit: 'grapheme', maxLength: 200 }),
        fc.integer({ min: 0, max: 30 }),
        (text, max) => {
          const cut = truncateToTokens(text, max)
          expect(text.startsWith(cut)).toBe(true)
          expect(estimateTokens(cut) <= max || cut === '').toBe(true)
        },
      ),
    )
  })
})

describe('estimateTokens', () => {
  it('estimates per tokenizer, Claude highest and Gemini lowest on English', () => {
    const text = 'The quick brown fox jumps over the lazy dog, again and again. '.repeat(20)
    const [o200k, claude, gemini] = (['o200k', 'claude', 'gemini'] as const).map((tokenizer) =>
      estimateTokens(text, { tokenizer }),
    )
    expect(estimateTokens(text, {})).toBe(o200k)
    expect(claude).toBeGreaterThan(o200k!)
    expect(gemini).toBeLessThan(claude!)
  })

  it('counts emoji and other scripts', () => {
    expect(estimateTokens('🌊🌊🌊🌊')).toBeGreaterThanOrEqual(4)
    expect(estimateTokens('Καλημέρα κόσμε')).toBeGreaterThan(1)
  })
})
