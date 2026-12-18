// scripts/check-context7.mjs against temp copies of the repo files it reads (promo design Q30).
import { afterEach, describe, expect, it } from 'vitest'
import {
  check,
  makeRepo,
  readJson,
  remove,
  rename,
  writeJson,
  writeText,
} from './context7-repo.mjs'

let dir: string
afterEach(() => remove(dir, '.'))

function withConfig(change: (config: Record<string, any>) => void) {
  dir = makeRepo()
  const config = readJson(dir, 'context7.json')
  change(config)
  writeJson(dir, 'context7.json', config)
}

describe('check-context7', () => {
  it('passes on the committed context7.json', () => {
    dir = makeRepo()
    expect(check(dir)).toMatchObject({ code: 0 })
  })

  it('fails when a listed folder is renamed', () => {
    dir = makeRepo()
    rename(dir, 'examples', 'samples')
    const { code, output } = check(dir)
    expect(code).toBe(1)
    expect(output).toContain('examples')
  })

  it('fails when an export named in a rule is removed', () => {
    dir = makeRepo()
    const pkg = readJson(dir, 'package.json')
    delete pkg.exports['./sse']
    writeJson(dir, 'package.json', pkg)
    const { code, output } = check(dir)
    expect(code).toBe(1)
    expect(output).toContain('llmmend/sse')
  })

  it('fails when a Python module named in a rule is missing', () => {
    dir = makeRepo()
    remove(dir, 'python/src/llmmend/chunk')
    const { code, output } = check(dir)
    expect(code).toBe(1)
    expect(output).toContain('llmmend.chunk')
  })

  it('accepts a Python module that is a single file', () => {
    withConfig((config) => config.rules.push('llmmend.cost prices a call from its usage.'))
    expect(check(dir)).toMatchObject({ code: 0 })
  })

  it.each([
    ['projectTitle', (c: Record<string, any>) => (c.projectTitle = 'x'.repeat(101))],
    ['description', (c: Record<string, any>) => (c.description = 'x'.repeat(501))],
    ['rule', (c: Record<string, any>) => c.rules.push('x'.repeat(256))],
    ['rules', (c: Record<string, any>) => (c.rules = Array.from({ length: 51 }, () => 'x'))],
  ])('fails when %s is too long', (what, change) => {
    withConfig(change)
    const { code, output } = check(dir)
    expect(code).toBe(1)
    expect(output).toMatch(new RegExp(what))
  })

  it('accepts values at the limits', () => {
    withConfig((config) => {
      config.projectTitle = 'x'.repeat(100)
      config.description = 'x'.repeat(500)
      config.rules = [...Array.from({ length: 49 }, () => 'x'), 'y'.repeat(255)]
    })
    expect(check(dir)).toMatchObject({ code: 0 })
  })

  it('fails when a field has the wrong type', () => {
    withConfig((config) => (config.rules = 'one rule'))
    expect(check(dir).code).toBe(1)
  })

  it('fails when the file does not parse', () => {
    dir = makeRepo()
    writeText(dir, 'context7.json', '{"projectTitle": "llmmend",')
    const { code, output } = check(dir)
    expect(code).toBe(1)
    expect(output).toContain('context7.json')
  })
})
