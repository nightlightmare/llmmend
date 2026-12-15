import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import * as api from '../../src/json/index'
import { extractAllTags, extractTag } from '../../src/json/index'
import { cases, expectCase, named } from '../cases'

// The examples are shared with the Python suite: test/fixtures/cases/json-tags.json.
describe('extractTag and extractAllTags: shared cases', () => {
  it.each(named(cases('json-tags')))('%s', (_, c) => expectCase(api, c))
})

describe('tags: properties', () => {
  const tagged = fc
    .tuple(fc.string(), fc.constantFrom('answer', 'Answer', 'step'), fc.string(), fc.string())
    .map(([before, name, value, after]) => `${before}<${name}>${value}</${name}>${after}`)

  it('never throws, and values are substrings of the reply', () => {
    fc.assert(
      fc.property(fc.oneof(fc.string(), tagged), (text) => {
        const result = extractTag(text, 'answer')
        expect(!result.ok || text.includes(result.value)).toBe(true)
        for (const tag of extractAllTags(text)) {
          expect(text).toContain(tag.value)
          expect(tag.start).toBeLessThan(tag.end)
        }
      }),
      { numRuns: 1000 },
    )
  })
})
