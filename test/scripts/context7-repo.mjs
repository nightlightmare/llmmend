// A throwaway copy of the files scripts/check-context7.mjs reads (context7.json, package.json, the
// listed folders and the Python modules), so a test can break one and run the check against it.
// Kept in .mjs because the tests' TypeScript has no Node types.
import { execFileSync } from 'node:child_process'
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../../', import.meta.url))
const script = join(root, 'scripts/check-context7.mjs')

export function makeRepo() {
  const dir = mkdtempSync(join(tmpdir(), 'llmmend-context7-'))
  cpSync(join(root, 'context7.json'), join(dir, 'context7.json'))
  cpSync(join(root, 'package.json'), join(dir, 'package.json'))
  const config = JSON.parse(readFileSync(join(root, 'context7.json'), 'utf8'))
  for (const folder of config.folders) mkdirSync(join(dir, folder), { recursive: true })
  const python = join(root, 'python/src/llmmend')
  mkdirSync(join(dir, 'python/src/llmmend'), { recursive: true })
  for (const entry of readdirSync(python)) {
    const from = join(python, entry)
    if (existsSync(join(from, '__init__.py'))) {
      mkdirSync(join(dir, 'python/src/llmmend', entry))
      writeFileSync(join(dir, 'python/src/llmmend', entry, '__init__.py'), '')
    } else if (entry.endsWith('.py')) writeFileSync(join(dir, 'python/src/llmmend', entry), '')
  }
  return dir
}

export const readJson = (dir, file) => JSON.parse(readFileSync(join(dir, file), 'utf8'))
export const writeJson = (dir, file, value) =>
  writeFileSync(join(dir, file), `${JSON.stringify(value, null, 2)}\n`)
export const writeText = (dir, file, text) => writeFileSync(join(dir, file), text)
export const remove = (dir, path) => rmSync(join(dir, path), { recursive: true, force: true })
export const rename = (dir, from, to) => {
  cpSync(join(dir, from), join(dir, to), { recursive: true })
  rmSync(join(dir, from), { recursive: true, force: true })
}

/** Runs the check against `dir`: its exit code and output. */
export function check(dir) {
  try {
    const out = execFileSync(process.execPath, [script, dir], { encoding: 'utf8', stdio: 'pipe' })
    return { code: 0, output: out }
  } catch (error) {
    return { code: error.status, output: `${error.stdout}${error.stderr}` }
  }
}
