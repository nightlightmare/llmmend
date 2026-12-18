// The "Size of one function" row (ADR 0017): each import is bundled with rolldown, minified and
// compressed with brotli, the way size-limit measures llmmend's own budgets. A range is the
// smallest and the largest import of the package. llmmend is measured from its built `dist`
// (`pnpm build` first), as users get it from npm.
import { brotliCompressSync } from 'node:zlib'
import { rolldown } from 'rolldown'

/** The imports measured, per package column. Two imports make a range. */
export const IMPORTS = {
  llmmend: [
    ['llmmend/sse', 'parseSSE'],
    ['llmmend/sse', 'streamText'],
  ],
  jsonrepair: [['jsonrepair', 'jsonrepair']],
  'partial-json': [['partial-json', 'parse']],
  'best-effort-json-parser': [['best-effort-json-parser', 'parse']],
  'eventsource-parser': [['eventsource-parser', 'createParser']],
  ai: [
    ['ai', 'parsePartialJson'],
    ['ai', 'streamText'],
  ],
  '@langchain/textsplitters': [['@langchain/textsplitters', 'RecursiveCharacterTextSplitter']],
}

const ENTRY = '\0compare-entry'

/**
 * Bytes of `import { name } from specifier`, minified and brotli-compressed. Like size-limit, it
 * counts the entry chunk and the chunks it imports statically, not lazy `import()` chunks.
 * @param {string} specifier
 * @param {string} name
 * @returns {Promise<number>}
 */
export async function measure(specifier, name) {
  const bundle = await rolldown({
    input: ENTRY,
    cwd: import.meta.dirname,
    treeshake: true,
    onLog(level, log) {
      // An unresolved import would be dropped and the size too small.
      if (log.code === 'UNRESOLVED_IMPORT') throw new Error(log.message)
    },
    plugins: [
      {
        name: 'compare-entry',
        resolveId: (id) => (id === ENTRY ? ENTRY : null),
        load: (id) =>
          id === ENTRY ? `export { ${name} } from ${JSON.stringify(specifier)}` : null,
      },
    ],
  })
  const { output } = await bundle.generate({ minify: true, comments: { annotation: false } })
  await bundle.close()
  const chunks = new Map(output.filter((o) => o.type === 'chunk').map((c) => [c.fileName, c]))
  const seen = new Set()
  const visit = (chunk) => {
    if (seen.has(chunk)) return
    seen.add(chunk)
    for (const file of chunk.imports) if (chunks.has(file)) visit(chunks.get(file))
  }
  for (const chunk of chunks.values()) if (chunk.isEntry) visit(chunk)
  return [...seen].reduce((sum, chunk) => sum + brotliCompressSync(chunk.code).length, 0)
}

/** kB (1000 bytes, like size-limit) with one decimal. */
export function formatKb(bytes) {
  return (bytes / 1000).toFixed(1)
}

/**
 * The size cell of every package: "2.7 kB", or "0.9–3.6 kB" for a range.
 * @returns {Promise<Record<string, { cell: string, kb: number[] }>>}
 */
export async function measureAll() {
  const result = {}
  for (const [pkg, imports] of Object.entries(IMPORTS)) {
    const bytes = []
    for (const [specifier, name] of imports) bytes.push(await measure(specifier, name))
    const kb = bytes.map((b) => Number(formatKb(b)))
    const cell =
      bytes.length === 1
        ? `${formatKb(bytes[0])} kB`
        : `${formatKb(Math.min(...bytes))}–${formatKb(Math.max(...bytes))} kB`
    result[pkg] = { cell, kb }
  }
  return result
}
