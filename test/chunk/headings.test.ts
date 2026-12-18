// The heading and document cases are shared with the Python suite: test/fixtures/cases/chunk.json
// (run by chunk.test.ts). What stays here is TypeScript-only: the metadata types.
import { describe, expect, expectTypeOf, it } from 'vitest'
import { chunkDocuments } from '../../src/chunk/index'

describe('chunkDocuments', () => {
  const docs = [
    { text: 'First page. It has two sentences.', metadata: { source: 'a.pdf', page: 1 } },
    { text: 'Second page.', metadata: { source: 'a.pdf', page: 2 } },
  ]

  it('types metadata from the input', () => {
    const chunks = chunkDocuments(docs, { maxTokens: 100 })
    expectTypeOf(chunks[0]!.metadata).toEqualTypeOf<{ source: string; page: number }>()
    const bare = chunkDocuments([{ text: 'x' }], { maxTokens: 100 })
    expectTypeOf(bare[0]!.metadata).toEqualTypeOf<unknown>()
    expect(bare[0]!.metadata).toBeUndefined()
  })
})
