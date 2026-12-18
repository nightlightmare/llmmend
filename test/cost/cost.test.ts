import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import { estimateCost, type Prices, toUsage } from '../../src/cost/index'
import { cases, expectCase, named } from '../cases'

// `estimateCost` and `toUsage` cases with exact floats, shared with the Python suite
// (test/fixtures/cases/cost.json); `undefined` and the property test stay here.
describe('shared cases', () => {
  it.each(named(cases('cost')))('%s', (_, c) => expectCase({ estimateCost, toUsage }, c))
})

const sonnet: Prices = { input: 3, output: 15, cacheRead: 0.3, cacheWrite: 3.75 }

describe('estimateCost', () => {
  it('reports both counts missing for the usage of an unknown shape', () => {
    expect(toUsage(undefined)).toEqual({})
    expect(estimateCost(toUsage(undefined), sonnet).missing).toEqual(['input', 'output'])
  })

  it('gives non-negative parts that sum to the total', () => {
    const count = fc.nat({ max: 10_000_000 })
    const price = fc.double({ min: 0, max: 1000, noNaN: true })
    const tier = fc.record(
      { above: fc.nat({ max: 10_000_000 }), input: price, output: price, cacheRead: price },
      { requiredKeys: ['above'] },
    )
    fc.assert(
      fc.property(
        fc.record(
          {
            inputTokens: count,
            outputTokens: count,
            cacheReadTokens: count,
            cacheWriteTokens: count,
          },
          { requiredKeys: [] },
        ),
        fc.record(
          {
            input: price,
            output: price,
            cacheRead: price,
            cacheWrite: price,
            tiers: fc.array(tier),
          },
          { requiredKeys: ['input', 'output'] },
        ),
        (usage, prices) => {
          const cost = estimateCost(usage, prices)
          for (const part of [cost.input, cost.cacheRead, cost.cacheWrite, cost.output])
            expect(part).toBeGreaterThanOrEqual(0)
          expect(cost.total).toBe(cost.input + cost.cacheRead + cost.cacheWrite + cost.output)
        },
      ),
    )
  })
})
