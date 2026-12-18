import { describe, expect, it } from 'vitest'
import { estimateMessageTokens, trimHistory } from '../../src/messages'
import { analyse, BUDGET, tool } from '../../site/src/messages'

const defaults = { budget: String(BUDGET), strategy: 'keep-system', tokenizer: 'o200k' }

const groups = (name: string) => {
  const result = analyse(tool.samples[name]!, defaults)
  if ('error' in result) throw new Error(result.error)
  return result.rows.map((row) => row.group ?? null)
}

const history = (name: string) => JSON.parse(tool.samples[name]!) as object[]

describe('playground History tab', () => {
  it('has the five examples of the issue', () => {
    expect(Object.keys(tool.samples)).toEqual([
      'anthropic-agent',
      'openai-parallel',
      'gemini-no-ids',
      'responses-reasoning',
      'system-over-budget',
    ])
  })

  for (const name of Object.keys(tool.samples))
    for (const strategy of ['keep-system', 'drop-oldest'])
      for (const tokenizer of ['o200k', 'claude', 'gemini'])
        it(`analyses ${name} (${strategy}, ${tokenizer}) as trimHistory does`, () => {
          const messages = history(name)
          const options = { ...defaults, strategy, tokenizer }
          const result = analyse(tool.samples[name]!, options)
          if ('error' in result) throw new Error(result.error)
          const trimmed = trimHistory(messages, {
            budget: BUDGET,
            strategy: strategy as 'keep-system',
            tokenizer: tokenizer as 'o200k',
          })
          expect(result.rows.map((row) => row.kept)).toEqual(
            messages.map((m) => trimmed.messages.includes(m)),
          )
          expect(result.rows.map((row) => row.tokens)).toEqual(
            messages.map((m) => estimateMessageTokens(m, { tokenizer: tokenizer as 'o200k' })),
          )
          expect(result.tokens).toBe(trimmed.tokens)
          expect(result.oversized).toBe(trimmed.oversized === true)
          expect(result.total).toBe(result.rows.reduce((sum, row) => sum + row.tokens, 0))
        })

  it('drops something in every example at the default budget', () => {
    for (const name of Object.keys(tool.samples)) {
      const result = analyse(tool.samples[name]!, defaults)
      if ('error' in result) throw new Error(result.error)
      expect(result.rows.some((row) => !row.kept) ? name : `${name} drops nothing`).toBe(name)
    }
  })

  it('flags the system prompt over budget as oversized under keep-system only', () => {
    const sample = tool.samples['system-over-budget']!
    expect(analyse(sample, defaults)).toMatchObject({ oversized: true })
    expect(analyse(sample, { ...defaults, strategy: 'drop-oldest' })).toMatchObject({
      oversized: false,
    })
  })

  it('groups tool exchanges, with and without ids', () => {
    // user, assistant tool_use, user tool_result, assistant tool_use, user tool_result, assistant
    expect(groups('anthropic-agent')).toEqual([null, 0, 0, 1, 1, null, null, 2, 2, null])
    // system, user, assistant with two calls, two tool messages, assistant, user, assistant
    expect(groups('openai-parallel')).toEqual([null, null, 0, 0, 0, null, null, null])
    // Gemini pairs calls and responses in order without ids.
    expect(groups('gemini-no-ids')).toEqual([null, 0, 0, null, null, 1, 1, null])
    // A reasoning item stays with the call after it.
    expect(groups('responses-reasoning')).toEqual([null, null, 0, 0, 0, null, null, 1, 1, 1, null])
  })

  it('labels a message by its role, else its type', () => {
    const result = analyse(
      '[{"role":"user","content":"hi"},{"type":"reasoning","summary":[]},{}]',
      {
        ...defaults,
        budget: '1000',
      },
    )
    if ('error' in result) throw new Error(result.error)
    expect(result.rows.map((row) => row.label)).toEqual(['user', 'reasoning', '?'])
  })

  it('shortens long previews', () => {
    const long = JSON.stringify([{ role: 'user', content: 'x'.repeat(500) }])
    const result = analyse(long, defaults)
    if ('error' in result) throw new Error(result.error)
    expect(result.rows[0]!.preview.length).toBeLessThanOrEqual(161)
    expect(result.rows[0]!.preview.endsWith('…')).toBe(true)
  })

  it('reports invalid JSON, a non-array and what trimHistory rejects', () => {
    expect(analyse('[{', defaults)).toEqual({ error: 'invalid' })
    expect(analyse('{"role":"user"}', defaults)).toEqual({ error: 'notArray' })
    expect(analyse('[1]', defaults)).toEqual({
      error: 'trimHistory: message 0 is not an object',
    })
    expect(analyse('[]', { ...defaults, budget: '-1' })).toEqual({
      error: 'trimHistory: budget must be a number ≥ 0',
    })
    // An empty budget field reads as 0, not as an error.
    expect(analyse('[]', { ...defaults, budget: '' })).toMatchObject({ rows: [], tokens: 0 })
  })
})
