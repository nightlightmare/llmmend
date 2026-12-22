// Renders every playground page with writePages into a temp dir and returns the HTML by page key
// (`en-json`, `ru-sse`, ...). Kept in .mjs because the tests' TypeScript has no Node types.
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { writePages } from '../../site/pages.mjs'

export function renderPages(articles = []) {
  const dir = mkdtempSync(join(tmpdir(), 'llmmend-pages-'))
  try {
    const inputs = writePages(join(dir, 'pages'), {
      version: '0.0.0-test',
      goatcounter: '',
      articles,
    })
    return Object.fromEntries(
      Object.entries(inputs).map(([key, file]) => [key, readFileSync(file, 'utf8')]),
    )
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}
