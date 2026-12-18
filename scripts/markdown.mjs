// Just enough Markdown for the docs checks: headings, fenced code blocks and one table.

/**
 * @param {string} text
 * @returns {{
 *   headings: { level: number, text: string, line: number }[],
 *   blocks: { lang: string, code: string, line: number }[],
 * }}
 */
export function parseMarkdown(text) {
  const headings = []
  const blocks = []
  let fence
  let lines = []
  text.split(/\r?\n/).forEach((line, i) => {
    if (fence) {
      const close = line.match(/^ {0,3}(`{3,}|~{3,})\s*$/)
      if (close && close[1][0] === fence.marker[0] && close[1].length >= fence.marker.length) {
        blocks.push({ lang: fence.lang, code: lines.join('\n'), line: fence.line })
        fence = undefined
      } else lines.push(line)
      return
    }
    const open = line.match(/^ {0,3}(`{3,}|~{3,})\s*([\w-]*)/)
    if (open) {
      fence = { marker: open[1], lang: open[2], line: i + 1 }
      lines = []
      return
    }
    const heading = line.match(/^(#{1,6})\s+(.*)$/)
    if (heading) headings.push({ level: heading[1].length, text: heading[2].trim(), line: i + 1 })
  })
  return { headings, blocks }
}

/** The cells of a table row: `| a | b |` gives `['a', 'b']`. */
const tableCells = (line) =>
  line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim())

/**
 * The section under the heading whose text is `heading` (up to the next heading of the same
 * level or higher, fenced code aside), with its first table: the header cells and the body rows.
 * Undefined when there is no such heading.
 * @param {string} text
 * @param {string} heading
 * @returns {{ text: string, table?: { header: string[], rows: string[][] } } | undefined}
 */
export function readSection(text, heading) {
  const lines = text.split(/\r?\n/)
  const { headings } = parseMarkdown(text)
  const index = headings.findIndex((h) => h.text === heading)
  if (index === -1) return undefined
  const { level, line } = headings[index]
  const next = headings.slice(index + 1).find((h) => h.level <= level)
  const section = lines.slice(line, next ? next.line - 1 : lines.length)
  const start = section.findIndex(
    (row, i) => row.trim().startsWith('|') && /^\s*\|?\s*:?-{3,}/.test(section[i + 1] ?? ''),
  )
  if (start === -1) return { text: section.join('\n') }
  const rows = []
  for (const row of section.slice(start + 2)) {
    if (!row.trim().startsWith('|')) break
    rows.push(tableCells(row))
  }
  return { text: section.join('\n'), table: { header: tableCells(section[start]), rows } }
}
