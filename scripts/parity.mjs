// Writes the parity files the Python package must match exactly (ADR 0005):
// test/fixtures/chunk/estimates.json and test/fixtures/chunk/chunks.json, from the built package.
//   pnpm parity              build, then write both files
//   pnpm parity --check      build, then fail if either file is stale
// test/chunk/parity.test.ts runs the same generator against `src` on every `pnpm test`.
import { readdirSync, readFileSync, writeFileSync } from 'node:fs'
import * as chunk from '../dist/chunk/index.js'
import { chunksFile, estimatesFile } from './parity-files.mjs'

const fixtures = new URL('../test/fixtures/', import.meta.url)

/** Every fixture text, by its path under test/fixtures/. */
function fixtureTexts() {
  const texts = new Map()
  for (const dir of ['chunk/repo', 'chunk/corpus', 'llm-replies']) {
    for (const file of readdirSync(new URL(`${dir}/`, fixtures))) {
      if (file.endsWith('.txt'))
        texts.set(`${dir}/${file}`, readFileSync(new URL(`${dir}/${file}`, fixtures), 'utf8'))
    }
  }
  return texts
}

const texts = fixtureTexts()
const files = {
  'chunk/estimates.json': estimatesFile(texts, chunk),
  'chunk/chunks.json': chunksFile(texts, chunk),
}
const check = process.argv.includes('--check')
let stale = 0
for (const [name, content] of Object.entries(files)) {
  const url = new URL(name, fixtures)
  let current
  try {
    current = readFileSync(url, 'utf8')
  } catch {
    current = undefined
  }
  if (current === content) {
    console.log(`${name}: up to date`)
  } else if (check) {
    console.error(`${name}: stale, run pnpm parity`)
    stale++
  } else {
    writeFileSync(url, content)
    console.log(`${name}: written (${content.length} bytes)`)
  }
}
if (stale) process.exit(1)
