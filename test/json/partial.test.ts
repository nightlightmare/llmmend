import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import * as api from '../../src/json/index'
import { parsePartialJson } from '../../src/json/index'
import { cases, expectCase, named } from '../cases'

// The examples are shared with the Python suite: test/fixtures/cases/json-partial.json.
describe('parsePartialJson', () => {
  it.each(named(cases('json-partial')))('%s', (_, c) => expectCase(api, c))

  // Kept here rather than in the shared file, which would have to hold the 10,000 brackets; the
  // Python suite has the same test.
  it('never throws on pathological input', () => {
    expect(parsePartialJson('['.repeat(10_000))).toEqual({ value: undefined, complete: false })
  })
})

/** True if `next` could follow `prev`: nothing shown is removed or changed, strings only grow. */
function canFollow(prev: unknown, next: unknown): boolean {
  if (typeof prev === 'string') return typeof next === 'string' && next.startsWith(prev)
  if (Array.isArray(prev)) {
    return (
      Array.isArray(next) &&
      next.length >= prev.length &&
      prev.every((p, i) => canFollow(p, next[i]))
    )
  }
  if (prev !== null && typeof prev === 'object') {
    if (next === null || typeof next !== 'object' || Array.isArray(next)) return false
    const n = next as Record<string, unknown>
    return Object.entries(prev).every(([k, v]) => Object.hasOwn(n, k) && canFollow(v, n[k]))
  }
  return Object.is(prev, next)
}

describe('parsePartialJson: properties', () => {
  // Small values: every prefix is parsed from scratch, so the test is quadratic in their size.
  const small = fc.jsonValue({ maxDepth: 3 })
  const container = fc.oneof(
    fc.array(small, { maxLength: 6 }),
    fc.dictionary(fc.string(), small, { maxKeys: 6 }),
  )
  const wrapper = fc.constantFrom('', 'Here is the result:\n```json\n', 'Output: ')

  it('reads every prefix monotonically, and is complete only at the end', () => {
    fc.assert(
      fc.property(container, wrapper, fc.boolean(), (value, before, indent) => {
        const json = JSON.stringify(value, null, indent ? 2 : undefined)
        const reply = before + json
        let prev: unknown
        for (let length = before.length; length <= reply.length; length++) {
          const { value: current, complete } = parsePartialJson(reply.slice(0, length))
          expect(complete).toBe(length === reply.length)
          expect(prev === undefined || canFollow(prev, current)).toBe(true)
          prev = current
        }
        expect(prev).toEqual(JSON.parse(json))
      }),
      { numRuns: 200 },
    )
    // A rare large value under coverage instrumentation has taken over the 5 s default in CI.
  }, 30_000)

  it('never throws', () => {
    fc.assert(
      fc.property(fc.string({ unit: 'binary' }), (text) => {
        expect(() => parsePartialJson(text)).not.toThrow()
      }),
      { numRuns: 1000 },
    )
  })
})
