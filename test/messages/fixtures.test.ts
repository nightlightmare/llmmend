import { describe, expect, it } from 'vitest'
import { estimateTokens, type Tokenizer } from '../../src/chunk/index'
import { estimateMessageTokens } from '../../src/messages/index'
import { fixtureDir } from '../fixtures'

// Language-neutral fixtures, one directory per shape, each following a documented example
// (`source`): `counted` lists the texts the walk counts, `media` the media parts, `toolParts` the
// tool calls and results; `expected` is the estimate with the `tokenizer` preset.
interface Fixture {
  source: string
  tokenizer: Tokenizer
  message: object
  counted: string[]
  media: number
  toolParts: number
  expected: number
}

const SHAPES = ['ai-sdk', 'anthropic', 'chat', 'gemini', 'ollama', 'responses']
const MEDIA: Record<Tokenizer, number> = { o200k: 765, claude: 1568, gemini: 1120 }

describe.each(SHAPES)('fixtures: %s', (shape) => {
  const files = [...fixtureDir(`messages/${shape}`)]

  it('has fixtures with a tool call, a tool result, an image and reasoning', () => {
    const fixtures = files.map(([, text]) => JSON.parse(text) as Fixture)
    expect(fixtures.some((f) => f.media > 0)).toBe(true)
    expect(fixtures.filter((f) => f.toolParts > 0).length).toBeGreaterThanOrEqual(2)
    expect(
      fixtures.some((f) => /thinking|reasoning|"thought"/.test(JSON.stringify(f.message))),
    ).toBe(true)
  })

  it.each(files)('%s', (_, text) => {
    const f = JSON.parse(text) as Fixture
    expect(f.source).toMatch(/^https:\/\//)
    const texts: string[] = []
    const record = (t: string) => {
      texts.push(t)
      return 0
    }
    expect(estimateMessageTokens(f.message, { tokenizer: f.tokenizer, countTokens: record })).toBe(
      3 + 3 * f.toolParts + MEDIA[f.tokenizer] * f.media,
    )
    expect(texts).toEqual(f.counted)
    const words = f.counted.reduce((n, t) => n + estimateTokens(t, { tokenizer: f.tokenizer }), 0)
    expect(f.expected).toBe(3 + 3 * f.toolParts + MEDIA[f.tokenizer] * f.media + words)
    expect(estimateMessageTokens(f.message, { tokenizer: f.tokenizer })).toBe(f.expected)
  })
})
