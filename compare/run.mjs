// Node helpers for test/scripts/compare-check.test.ts, which runs where no Node types are
// installed (the package is runtime-neutral): run the CLI and read the README.
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const root = new URL('../', import.meta.url)
const cli = new URL('index.mjs', import.meta.url).pathname

/** Whether llmmend is built: the probes and the sizes use its `dist`. */
export const isBuilt = () => existsSync(new URL('dist/sse/index.js', root))

/** The English README. */
export const readReadme = () => readFileSync(new URL('README.md', root), 'utf8')

/** `pnpm compare --json`, parsed. */
export const measureJson = () =>
  JSON.parse(execFileSync('node', [cli, '--json'], { encoding: 'utf8' }))

/** `pnpm compare --check` on a temporary copy of the README with the given text. */
export function checkCopy(markdown) {
  const dir = mkdtempSync(join(tmpdir(), 'llmmend-compare-'))
  try {
    const file = join(dir, 'README.md')
    writeFileSync(file, markdown)
    const run = spawnSync('node', [cli, '--check', '--readme', file], { encoding: 'utf8' })
    return { status: run.status, stdout: run.stdout, stderr: run.stderr }
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}
