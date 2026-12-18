import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import * as api from '../../src/json/index'
import { lineAndColumn, snippet } from '../../src/json/position'
import { cases, expectCase, named } from '../cases'

// The examples are shared with the Python suite: test/fixtures/cases/json-position.json. They
// cover lineAndColumn, snippet, the `at` of extraction failures and LlmmendJsonError's position
// and message.
describe('positions: shared cases', () => {
  it.each(named(cases('json-position')))('%s', (_, c) =>
    expectCase({ ...api, lineAndColumn, snippet }, c),
  )
})

/** Characters that move the ^: astral ones, newlines of every kind, tabs. */
const char = fc.constantFrom('a', 'é', '😀', '\n', '\r', '\r\n', '\t', '{')

describe('snippet', () => {
  it('always has the ^ under the position', () => {
    fc.assert(
      fc.property(fc.array(char, { maxLength: 80 }), fc.nat(), (chars, n) => {
        const text = chars.join('')
        // A position at a character boundary, as parsing reports.
        const at = chars.slice(0, n % (chars.length + 1)).join('').length
        const [line, caret] = snippet(text, at).split('\n')
        const point = text.codePointAt(at)
        const expected = point === undefined ? undefined : String.fromCodePoint(point)
        // The character above the ^ is the one at `at`, as shown; past the end there is none.
        expect(Array.from(line!)[caret!.length - 1]).toBe(
          expected === '\n' || expected === '\r' ? '⏎' : expected === '\t' ? ' ' : expected,
        )
      }),
    )
  })
})
