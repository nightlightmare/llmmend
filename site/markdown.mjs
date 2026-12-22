// Markdown to HTML for the site's prose pages (ADR 0015): the comparison page from the README's
// "Compared with other packages" section, and the articles. `marked` runs at build time only.
// Raw HTML in a source is escaped, tables get a caption, header scopes and a focusable scroll
// region, and footnote markers (¹, ², …) link to the notes and back.
import { readFileSync } from 'node:fs'
import { Marked } from 'marked'
import { parseMarkdown } from '../scripts/markdown.mjs'

export const escape = (text) =>
  String(text).replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  )

const SUPERSCRIPTS = '⁰¹²³⁴⁵⁶⁷⁸⁹'
const MARKER = /[⁰¹²³⁴⁵⁶⁷⁸⁹]+/g
const markerNumber = (marker) => Number([...marker].map((c) => SUPERSCRIPTS.indexOf(c)).join(''))

/** Links that may stay: web, mail and in-page. Anything else (`javascript:`) becomes text. */
const SAFE_HREF = /^(https?:|mailto:|#)/

/**
 * Renders `markdown` to HTML.
 * @param {string} markdown
 * @param {{
 *   caption?: string, label?: string, note?: string, back?: string, base?: string,
 * }} [options] `caption` and `label` (the scroll region's name) for tables; `note` and `back`
 *   name the footnote links for screen readers; `base` resolves relative links and images to
 *   absolute URLs (the Atom feed is read off the site).
 */
export function renderMarkdown(markdown, options = {}) {
  const { caption, label, note = 'Note', back = 'Back to the reference', base } = options
  // Footnote number -> how many references to it the tables made so far.
  const refs = new Map()
  let notesDone = false
  const resolve = (href) => {
    if (base && !SAFE_HREF.test(href)) {
      try {
        return new URL(href, base).href
      } catch {
        return undefined
      }
    }
    return SAFE_HREF.test(href) ? href : undefined
  }
  const markers = (html) =>
    html.replace(MARKER, (marker) => {
      const n = markerNumber(marker)
      const count = (refs.get(n) ?? 0) + 1
      refs.set(n, count)
      const id = count === 1 ? `ref-${n}` : `ref-${n}-${count}`
      return `<a class="ref" href="#note-${n}" id="${id}" aria-label="${escape(`${note} ${n}`)}">${marker}</a>`
    })

  const marked = new Marked({
    gfm: true,
    renderer: {
      html: ({ text, block }) => (block ? `<p>${escape(text.trim())}</p>\n` : escape(text)),
      link({ href, title, tokens }) {
        const text = this.parser.parseInline(tokens)
        const target = resolve(href)
        if (!target) return text
        return `<a href="${escape(target)}"${title ? ` title="${escape(title)}"` : ''}>${text}</a>`
      },
      image({ href, title, text }) {
        const target = resolve(href)
        if (!target) return escape(text)
        return `<img src="${escape(target)}" alt="${escape(text)}"${title ? ` title="${escape(title)}"` : ''} />`
      },
      table({ header, rows }) {
        const cell = (c) => markers(this.parser.parseInline(c.tokens))
        const width = header.length
        const head = `<thead>\n<tr>${header
          .map((c) => (c.text.trim() ? `<th scope="col">${cell(c)}</th>` : '<td></td>'))
          .join('')}</tr>\n</thead>\n`
        // A row with only a bold first cell ("**JSON**") opens a group of rows.
        const groups = [[]]
        const headings = []
        for (const row of rows) {
          const [first, ...rest] = row
          const bold = first.tokens.length === 1 && first.tokens[0].type === 'strong'
          if (bold && rest.every((c) => !c.text.trim())) {
            groups.push([])
            headings[groups.length - 1] = this.parser.parseInline(first.tokens[0].tokens)
          } else groups.at(-1).push(row)
        }
        const body = groups
          .map((group, i) => {
            if (!group.length && headings[i] === undefined) return ''
            const title =
              headings[i] === undefined
                ? ''
                : `<tr><th scope="rowgroup" colspan="${width}">${headings[i]}</th></tr>\n`
            const lines = group.map(
              ([first, ...rest]) =>
                `<tr><th scope="row">${cell(first)}</th>${rest.map((c) => `<td>${cell(c)}</td>`).join('')}</tr>\n`,
            )
            return `<tbody>\n${title}${lines.join('')}</tbody>\n`
          })
          .join('')
        const table = `<table>\n${caption ? `<caption>${escape(caption)}</caption>\n` : ''}${head}${body}</table>`
        return `<div class="table-scroll" role="region" aria-label="${escape(label ?? caption ?? '')}" tabindex="0">\n${table}\n</div>\n`
      },
      list(token) {
        // The first numbered list after a table with markers is that table's notes.
        if (!token.ordered || notesDone || !refs.size) return false
        notesDone = true
        const start = token.start === '' ? 1 : Number(token.start)
        const items = token.items.map((item, i) => {
          const n = start + i
          const content = this.parser.parse(item.tokens, !!item.loose)
          const link = refs.has(n)
            ? ` <a class="back" href="#ref-${n}" aria-label="${escape(back)}">↩</a>`
            : ''
          return `<li id="note-${n}">${content}${link}</li>\n`
        })
        return `<ol class="notes"${start === 1 ? '' : ` start="${start}"`}>\n${items.join('')}</ol>\n`
      },
    },
  })
  return marked.parse(markdown, { async: false })
}

// The comparison section of the three READMEs (promo design Q13, Q16).

export const README_FILES = {
  en: 'README.md',
  ru: 'docs/README.ru.md',
  'zh-CN': 'docs/README.zh-CN.md',
}
export const COMPARE_HEADING = 'Compared with other packages'

/** A paragraph linking to the comparison page itself, which the page leaves out. */
const SELF_LINK = /nightlightmare\.github\.io\/llmmend\/(?:ru\/|zh-CN\/)?compare\//

/**
 * The comparison section of each README, by language: what lies between its `## ` heading and
 * the next one. The headings are translated, so the section is found by position: the English
 * heading's index among the `## ` headings. Throws when a translation has another number of
 * `## ` headings than English, since the position would then point at another section.
 * @param {Record<string, string>} readmes Markdown by language, English included
 * @returns {Record<string, string>}
 */
export function comparisonSections(readmes) {
  const level2 = (text) => parseMarkdown(text).headings.filter((h) => h.level === 2)
  const english = level2(readmes.en)
  const index = english.findIndex((h) => h.text === COMPARE_HEADING)
  if (index === -1) throw new Error(`README.md: no "## ${COMPARE_HEADING}" heading`)
  const sections = {}
  for (const [lang, text] of Object.entries(readmes)) {
    const headings = level2(text)
    if (headings.length !== english.length)
      throw new Error(
        `${README_FILES[lang] ?? lang}: ${headings.length} "## " headings, README.md has ` +
          `${english.length}; the comparison section is found by position, so they must match`,
      )
    const lines = text.split(/\r?\n/)
    const next = headings[index + 1]
    sections[lang] = lines
      .slice(headings[index].line, next ? next.line - 1 : lines.length)
      .filter((line) => !SELF_LINK.test(line))
      .join('\n')
      .trim()
  }
  return sections
}

/** The three READMEs' comparison sections, read from the repository. */
export function readComparison() {
  const root = new URL('../', import.meta.url)
  return comparisonSections(
    Object.fromEntries(
      Object.entries(README_FILES).map(([lang, file]) => [
        lang,
        readFileSync(new URL(file, root), 'utf8'),
      ]),
    ),
  )
}

/** The "Checked on" date of a comparison section: its first YYYY-MM-DD. */
export function checkedOn(section) {
  const date = section.match(/\b\d{4}-\d{2}-\d{2}\b/)
  if (!date) throw new Error('comparison section: no "Checked on" date (YYYY-MM-DD)')
  return date[0]
}
