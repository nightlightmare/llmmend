// The parity files the Python package must match exactly (ADR 0005): generated from `src` here
// and compared with the checked-in test/fixtures/chunk/{estimates,chunks}.json. A stale file
// fails; `pnpm parity` rewrites both.
import { describe, expect, it } from 'vitest'
import {
  CHUNK_TEXTS,
  chunksFile,
  estimatesFile,
  isEstimated,
  windows,
} from '../../scripts/parity-files.mjs'
import * as chunk from '../../src/chunk/index'
import { fixtureDir } from '../fixtures'

const texts = new Map<string, string>()
for (const dir of ['chunk/repo', 'chunk/corpus', 'llm-replies']) {
  for (const [name, text] of fixtureDir(dir)) {
    if (name.endsWith('.txt')) texts.set(`${dir}/${name}`, text)
  }
}
const generated = fixtureDir('chunk')

describe('parity files', () => {
  it('cover the corpus and every Reply', () => {
    expect([...texts.keys()].filter(isEstimated)).toHaveLength(texts.size)
    expect(texts.size).toBeGreaterThan(190)
    for (const name of CHUNK_TEXTS) expect(texts.has(name)).toBe(true)
  })

  it('cut windows in code points, every half window', () => {
    expect(windows('a😀bcd', 2)).toEqual(['a😀', '😀b', 'bc', 'cd'])
    expect(windows('abc', 4)).toEqual([])
  })

  // Seconds of work in Node, more in WebKit.
  it('estimates.json is current (pnpm parity)', { timeout: 60_000 }, () => {
    expect(generated.get('estimates.json')).toBe(estimatesFile(texts, chunk))
  })

  it('chunks.json is current (pnpm parity)', { timeout: 60_000 }, () => {
    expect(generated.get('chunks.json')).toBe(chunksFile(texts, chunk))
  })
})
