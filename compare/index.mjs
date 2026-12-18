// `pnpm compare`: runs the probes behind the README's comparison table and prints the table's
// rows, the versions line and the sizes. `pnpm compare --check` fails when the English README
// disagrees (ADR 0017). Run `pnpm build` first: llmmend is probed and measured from its `dist`.
//
//   pnpm compare                     print the table
//   pnpm compare --check             compare it with README.md
//   pnpm compare --check --readme F  compare it with another copy of the README
//   pnpm compare --json              print the measurement as JSON (for the tests)
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { PACKAGES, TABLE_ROWS } from './cells.ts'
import { checkReadme, HEADING, tableRows, versionList } from './check.mjs'
import { measureAll } from './sizes.mjs'

const here = new URL('./', import.meta.url)
const readJson = (url) => JSON.parse(readFileSync(url, 'utf8'))

/** The package.json of an installed package, from compare/node_modules. */
const installed = (pkg) => readJson(new URL(`node_modules/${pkg}/package.json`, here))

/** Dependencies, plus the peer dependencies npm installs with it: `1 + \`@langchain/core\``. */
function dependencies(pkg) {
  const json = installed(pkg)
  const count = Object.keys(json.dependencies ?? {}).length
  const optional = json.peerDependenciesMeta ?? {}
  const peers = Object.keys(json.peerDependencies ?? {}).filter((p) => !optional[p]?.optional)
  return [String(count), ...peers.map((p) => `\`${p}\``)].join(' + ')
}

/**
 * The competitors' versions as pinned in compare/package.json; fails when the installed one
 * differs (run `pnpm install`).
 */
function versions() {
  const pins = readJson(new URL('package.json', here)).dependencies
  const result = {}
  for (const pkg of PACKAGES.slice(1)) {
    const version = installed(pkg).version
    if (pins[pkg] !== version)
      throw new Error(`${pkg}: compare/package.json pins ${pins[pkg]}, ${version} is installed`)
    result[pkg] = pins[pkg]
  }
  return result
}

/** @returns {Promise<import('./check.mjs').Measured>} */
export async function measure() {
  const sections = []
  for (const { section, rows } of TABLE_ROWS) {
    const probed = []
    for (const { label, probes } of rows) {
      const cells = {}
      for (const pkg of PACKAGES) cells[pkg] = await probes[pkg]()
      probed.push({ label, cells })
    }
    sections.push({ section, rows: probed })
  }
  return {
    packages: [...PACKAGES],
    sections,
    dependencies: Object.fromEntries(PACKAGES.map((pkg) => [pkg, dependencies(pkg)])),
    sizes: await measureAll(),
    versions: versions(),
  }
}

/** A Markdown table with padded columns. */
function markdownTable(header, rows) {
  const widths = header.map((_, i) =>
    Math.max(3, ...[header, ...rows].map((row) => [...(row[i] ?? '')].length)),
  )
  const line = (cells) =>
    `| ${cells.map((cell, i) => cell + ' '.repeat(widths[i] - [...cell].length)).join(' | ')} |`
  return [line(header), line(widths.map((w) => '-'.repeat(w))), ...rows.map(line)].join('\n')
}

function print(measured) {
  console.log(`## ${HEADING}\n`)
  console.log(markdownTable(['', ...measured.packages], tableRows(measured)))
  const counts = measured.sections
    .flatMap(({ rows }) => rows.flatMap(({ cells }) => Object.values(cells)))
    .filter((cell) => cell.count !== undefined)
  for (const cell of counts) console.log(`\nFootnote ${cell.note} quotes: ${cell.count}`)
  const today = new Date().toISOString().slice(0, 10)
  console.log(`\nChecked on ${today} with ${versionList(measured)}.`)
  console.log('\nSizes (min+brotli):')
  for (const [pkg, { cell }] of Object.entries(measured.sizes)) console.log(`  ${pkg}: ${cell}`)
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { values } = parseArgs({
    options: {
      check: { type: 'boolean', default: false },
      json: { type: 'boolean', default: false },
      readme: { type: 'string', default: new URL('../README.md', here).pathname },
    },
  })
  const measured = await measure()
  if (values.json) console.log(JSON.stringify(measured, null, 2))
  else if (values.check) {
    const problems = checkReadme(readFileSync(values.readme, 'utf8'), measured)
    if (problems.length) {
      for (const problem of problems) console.error(problem)
      console.error(
        '\nRe-run `pnpm compare`, then update the cells, the sizes and the "Checked on" line ' +
          'in README.md, docs/README.zh-CN.md and docs/README.ru.md.',
      )
      process.exit(1)
    }
    console.log('compare ok: the README table matches the probes')
  } else print(measured)
}
