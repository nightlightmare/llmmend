// `pnpm compare --check` (ADR 0017) against edited copies of the English README. It probes the
// built package, so it runs where `dist` exists: the CI `compare` job runs it after `pnpm build`.
import { beforeAll, describe, expect, test } from 'vitest'
import { checkReadme, type Measured } from '../../compare/check.mjs'
import { checkCopy, isBuilt, measureJson, readReadme } from '../../compare/run.mjs'

const readme = readReadme()

/** The README with one occurrence of `from` replaced, which must exist. */
function edit(from: string | RegExp, to: string): string {
  const edited = readme.replace(from, to)
  expect(edited).not.toBe(readme)
  return edited
}

describe.skipIf(!isBuilt())('pnpm compare --check', () => {
  let measured: Measured

  beforeAll(() => {
    measured = measureJson()
  }, 60_000)

  test('the README matches the probes', () => {
    expect(checkReadme(readme, measured)).toEqual([])
  })

  test('an edited cell fails', () => {
    const edited = edit(/(\| Detects the provider +\| Yes +\|(?: +\|){3} +)No/, '$1Yes')
    expect(checkReadme(edited, measured)).toEqual([
      '"Detects the provider", eventsource-parser: README "Yes", probe "No"',
    ])
  })

  test('a footnote number on a cell is part of the cell', () => {
    expect(checkReadme(edit('Partly ³', 'Partly ⁴'), measured)).toHaveLength(1)
  })

  test('a version in the date line that differs from compare/package.json fails', () => {
    const problems = checkReadme(edit(/(ai )\d+\.\d+\.\d+/, '$10.0.1'), measured)
    expect(problems).toHaveLength(1)
    expect(problems[0]).toMatch(/^versions: /)
  })

  test('a size off by more than 0.1 kB fails; 0.1 kB passes', () => {
    const [kb] = measured.sizes['jsonrepair']?.kb ?? []
    const cell = `| ${kb?.toFixed(1)} kB `
    const near = edit(cell, `| ${((kb ?? 0) + 0.1).toFixed(1)} kB `)
    const far = edit(cell, `| ${((kb ?? 0) + 0.2).toFixed(1)} kB `)
    expect(checkReadme(near, measured)).toEqual([])
    expect(checkReadme(far, measured)).toEqual([
      expect.stringMatching(/^"Size of one function, min\+brotli", jsonrepair: /),
    ])
  })

  test('a footnote that quotes another count fails', () => {
    const problems = checkReadme(edit(/fit in \d+\./, 'fit in 99.'), measured)
    expect(problems).toEqual([expect.stringMatching(/^footnote 9 /)])
  })

  test('a missing row fails', () => {
    const problems = checkReadme(edit(/^\| Overlap between chunks .*\n/m, ''), measured)
    expect(problems).toEqual(['row "Overlap between chunks": missing from the README'])
  })

  test('the command exits with 1 on an edited copy', () => {
    const run = checkCopy(edit(/(\| Detects the provider +\| Yes +\|(?: +\|){3} +)No/, '$1Yes'))
    expect(run.status).toBe(1)
    expect(run.stderr).toContain('"Detects the provider", eventsource-parser')
  }, 60_000)
})
