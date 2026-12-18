// Compares the English README's comparison section with what the probes measured (ADR 0017).
// Pure: `index.mjs` does the measuring, the tests feed it edited READMEs.
import { readSection } from '../scripts/markdown.mjs'

export const HEADING = 'Compared with other packages'

const SUPERSCRIPTS = '⁰¹²³⁴⁵⁶⁷⁸⁹'

/** `3` → `³`, `12` → `¹²`. */
export const superscript = (n) => [...String(n)].map((d) => SUPERSCRIPTS[Number(d)]).join('')

/** A probed cell as the README writes it: `Partly ¹`. */
export const cellText = ({ value, note }) => (note ? `${value} ${superscript(note)}` : value)

/**
 * @typedef {{ value: string, note?: number, count?: number }} Cell
 * @typedef {{
 *   packages: string[],
 *   sections: { section: string, rows: { label: string, cells: Record<string, Cell> }[] }[],
 *   dependencies: Record<string, string>,
 *   sizes: Record<string, { cell: string, kb: number[] }>,
 *   versions: Record<string, string>,
 * }} Measured
 */

export const DEPENDENCIES_ROW = 'Dependencies'
export const SIZE_ROW = 'Size of one function, min+brotli'

/** The table's rows as `[label, ...cells]`, section rows included, in the README's order. */
export function tableRows(measured) {
  const rows = []
  for (const { section, rows: sectionRows } of measured.sections) {
    rows.push([`**${section}**`, ...measured.packages.map(() => '')])
    for (const { label, cells } of sectionRows)
      rows.push([label, ...measured.packages.map((pkg) => cellText(cells[pkg]))])
  }
  rows.push(['**Package**', ...measured.packages.map(() => '')])
  rows.push([DEPENDENCIES_ROW, ...measured.packages.map((pkg) => measured.dependencies[pkg])])
  rows.push([SIZE_ROW, ...measured.packages.map((pkg) => measured.sizes[pkg].cell)])
  return rows
}

/** The competitors as the date line lists them: `jsonrepair 3.15.0, partial-json 0.1.7, …`. */
export const versionList = (measured) =>
  Object.entries(measured.versions)
    .map(([pkg, version]) => `${pkg} ${version}`)
    .join(', ')

/** The numbers of a size cell: `0.9–3.6 kB` → `[0.9, 3.6]`. */
const kilobytes = (cell) => (cell.match(/\d+(?:\.\d+)?/g) ?? []).map(Number)

/**
 * The differences between the README and the measurement; empty when they agree.
 * @param {string} markdown the English README
 * @param {Measured} measured
 * @returns {string[]}
 */
export function checkReadme(markdown, measured) {
  const section = readSection(markdown, HEADING)
  if (!section?.table) return [`README: no table under "## ${HEADING}"`]
  const problems = []
  const { header, rows } = section.table

  const columns = header.slice(1)
  if (columns.join('|') !== measured.packages.join('|'))
    problems.push(
      `columns: README has ${columns.join(', ')}; probes ${measured.packages.join(', ')}`,
    )

  const expected = tableRows(measured)
  const byLabel = new Map(rows.map((row) => [row[0], row]))
  const labels = expected.map((row) => row[0])
  for (const row of rows) {
    if (!labels.includes(row[0])) problems.push(`row "${row[0]}": in the README, but no probe`)
  }
  for (const want of expected) {
    const label = want[0]
    const have = byLabel.get(label)
    if (!have) {
      problems.push(`row "${label}": missing from the README`)
      continue
    }
    measured.packages.forEach((pkg, i) => {
      const [a, b] = [have[i + 1] ?? '', want[i + 1] ?? '']
      if (label === SIZE_ROW) {
        const [x, y] = [kilobytes(a), kilobytes(b)]
        const off = x.length !== y.length || x.some((kb, j) => Math.abs(kb - y[j]) > 0.1 + 1e-9)
        if (off) problems.push(`"${label}", ${pkg}: README "${a}", measured "${b}" (±0.1 kB)`)
      } else if (a !== b) problems.push(`"${label}", ${pkg}: README "${a}", probe "${b}"`)
    })
  }
  if (labels.join('\n') !== rows.map((row) => row[0]).join('\n') && !problems.length)
    problems.push('rows: the README has them in another order than the probes')

  // A footnote that quotes a number ("in 23") must quote the measured one.
  const footnotes = new Map(
    [...section.text.matchAll(/^(\d+)\. (.*)$/gm)].map((m) => [Number(m[1]), m[2]]),
  )
  for (const { rows: sectionRows } of measured.sections) {
    for (const { label, cells } of sectionRows) {
      for (const [pkg, cell] of Object.entries(cells)) {
        if (cell.count === undefined || cell.note === undefined) continue
        const text = footnotes.get(cell.note)
        if (!text?.match(/\d+/g)?.includes(String(cell.count)))
          problems.push(`footnote ${cell.note} ("${label}", ${pkg}): should say ${cell.count}`)
      }
    }
  }

  const dated = section.text.match(/^Checked on (\d{4}-\d{2}-\d{2}) with (.+?)\. /m)
  if (!dated) problems.push('no "Checked on <YYYY-MM-DD> with <versions>." line')
  else if (dated[2] !== versionList(measured))
    problems.push(`versions: README "${dated[2]}", compare/package.json "${versionList(measured)}"`)
  return problems
}
