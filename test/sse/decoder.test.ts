import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import { createLineDecoder } from '../../src/sse/decoder'
import { splitAt } from './split'

const bytes = (text: string): Uint8Array => new TextEncoder().encode(text)

function decodeAll(chunks: (Uint8Array | string)[]): string[] {
  const decoder = createLineDecoder()
  return chunks.flatMap((c) => decoder.push(c))
}

describe('createLineDecoder', () => {
  // The table-like cases are shared with the Python suite: test/fixtures/cases/sse.json.

  it('decodes UTF-8 split anywhere, including inside a character', () => {
    const text = 'data: Привет 🌊 中文\r\ndata: é\n\n'
    const data = bytes(text)
    const whole = decodeAll([data])
    expect(whole).toEqual(['data: Привет 🌊 中文', 'data: é', ''])
    for (let i = 0; i <= data.length; i++) {
      expect(decodeAll([data.subarray(0, i), data.subarray(i)])).toEqual(whole)
    }
    fc.assert(
      fc.property(fc.array(fc.nat(), { maxLength: data.length }), (cuts) => {
        expect(decodeAll(splitAt(data, cuts))).toEqual(whole)
      }),
    )
  })
})
