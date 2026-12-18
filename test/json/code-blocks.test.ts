import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import * as api from '../../src/json/index'
import { extractCodeBlocks } from '../../src/json/index'
import { cases, expectCase, named } from '../cases'

// The examples are shared with the Python suite: test/fixtures/cases/json-code-blocks.json.
describe('extractCodeBlocks', () => {
  it.each(named(cases('json-code-blocks')))('%s', (_, c) => expectCase(api, c))

  it('never throws, and code and positions come from the text', () => {
    const fenced = fc
      .tuple(fc.string(), fc.constantFrom('```', '~~~', '````'), fc.string(), fc.string())
      .map(([before, fence, code, after]) => `${before}\n${fence}js\n${code}\n${fence}\n${after}`)
    fc.assert(
      fc.property(fc.oneof(fc.string(), fenced), (text) => {
        for (const b of extractCodeBlocks(text)) {
          expect(text.slice(b.start, b.end)).toContain(b.code)
          expect(b.start).toBeLessThanOrEqual(b.end)
        }
      }),
      { numRuns: 1000 },
    )
  })
})
