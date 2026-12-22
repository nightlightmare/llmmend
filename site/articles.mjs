// The maintainer's articles (promo design Q44, ADR 0015): `site/articles/<slug>.md` with a front
// matter, rendered by pages.mjs to /llmmend/articles/<slug>/, listed on /llmmend/articles/ and in
// the Atom feed /llmmend/articles/feed.xml. English only. See site/articles/README.md.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { escape, renderMarkdown } from './markdown.mjs'

const ORIGIN = 'https://nightlightmare.github.io'
const BASE = '/llmmend/'

/** The canonical URL of an article, or of the index without a slug. */
export const articleUrl = (slug) => `${ORIGIN}${BASE}articles/${slug ? `${slug}/` : ''}`

const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/
const DATE = /^(\d{4}-\d{2}-\d{2})(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2}))?$/
const FIELDS = new Set(['title', 'description', 'date', 'updated', 'draft'])

/**
 * Splits `---` fenced `key: value` lines off the top of a Markdown file. Values may be wrapped
 * in matching single or double quotes, which are removed; there are no other escapes.
 * @param {string} text
 * @param {string} file named in the errors
 * @returns {{ data: Record<string, string>, body: string }}
 */
export function parseFrontMatter(text, file) {
  const lines = text.replace(/^﻿/, '').split(/\r?\n/)
  if (lines[0]?.trim() !== '---') throw new Error(`${file}: no front matter (start with "---")`)
  const end = lines.findIndex((line, i) => i > 0 && line.trim() === '---')
  if (end === -1) throw new Error(`${file}: the front matter has no closing "---"`)
  const data = {}
  lines.slice(1, end).forEach((line, i) => {
    if (!line.trim() || line.trimStart().startsWith('#')) return
    const match = line.match(/^([A-Za-z][\w-]*)\s*:\s*(.*)$/)
    if (!match) throw new Error(`${file}:${i + 2}: expected "key: value", got "${line}"`)
    const [, key, raw] = match
    if (key in data) throw new Error(`${file}:${i + 2}: "${key}" given twice`)
    const value = raw.trim()
    data[key] = /^(["']).*\1$/.test(value) ? value.slice(1, -1) : value
  })
  return { data, body: lines.slice(end + 1).join('\n') }
}

/** A date or date-time as RFC 3339: a bare date is midnight UTC. */
export const rfc3339 = (date) => (date.length === 10 ? `${date}T00:00:00Z` : date)

function checkDate(value, key, file) {
  const match = DATE.exec(value)
  const day = match?.[1]
  const valid =
    day &&
    !Number.isNaN(Date.parse(rfc3339(value))) &&
    new Date(`${day}T00:00:00Z`).toISOString().startsWith(day)
  if (!valid)
    throw new Error(
      `${file}: "${key}" must be an ISO date (2026-12-22) or date-time, got "${value}"`,
    )
}

/**
 * One article from its file's text.
 * @param {string} text
 * @param {string} file the file name, `<slug>.md`
 */
export function readArticle(text, file) {
  const name = file.split(/[\\/]/).pop()
  const slug = name.replace(/\.md$/, '')
  if (!SLUG.test(slug))
    throw new Error(`${file}: the file name must be a slug: lowercase a-z, 0-9 and single hyphens`)
  const { data, body } = parseFrontMatter(text, file)
  for (const key of Object.keys(data))
    if (!FIELDS.has(key))
      throw new Error(`${file}: unknown front matter field "${key}" (${[...FIELDS].join(', ')})`)
  for (const key of ['title', 'description', 'date'])
    if (!data[key]) throw new Error(`${file}: front matter "${key}" is missing`)
  checkDate(data.date, 'date', file)
  if (data.updated !== undefined) checkDate(data.updated, 'updated', file)
  if (data.draft !== undefined && data.draft !== 'true' && data.draft !== 'false')
    throw new Error(`${file}: "draft" must be true or false, got "${data.draft}"`)
  return {
    slug,
    title: data.title,
    description: data.description,
    date: data.date,
    updated: data.updated,
    draft: data.draft === 'true',
    body,
  }
}

/** Newest first; on the same date, by slug, so the order never depends on the file system. */
export const byDate = (a, b) =>
  Date.parse(rfc3339(b.date)) - Date.parse(rfc3339(a.date)) || a.slug.localeCompare(b.slug)

/**
 * The articles in `dir` (every `*.md` but README.md), newest first. Drafts only with `drafts`.
 * @param {string} dir
 * @param {{ drafts?: boolean }} [options]
 */
export function loadArticles(dir, { drafts = false } = {}) {
  let files
  try {
    files = readdirSync(dir)
  } catch {
    return []
  }
  return files
    .filter((file) => file.endsWith('.md') && file !== 'README.md')
    .map((file) => readArticle(readFileSync(join(dir, file), 'utf8'), file))
    .filter((article) => drafts || !article.draft)
    .toSorted(byDate)
}

/** An article's body as HTML, links made absolute so the feed works off the site. */
export const articleHtml = (article) =>
  renderMarkdown(article.body, { base: articleUrl(article.slug) })

/** "December 22, 2026" for the "Published" line. */
export const humanDate = (date) =>
  new Date(rfc3339(date)).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    timeZone: 'UTC',
  })

/**
 * The Atom 1.0 feed of `articles` with their full content. dev.to's feed import takes each
 * entry's `<link rel="alternate">` as the post's canonical URL.
 * @param {ReturnType<typeof readArticle>[]} articles newest first
 */
export function feed(articles) {
  const modified = (a) => rfc3339(a.updated ?? a.date)
  const updated = articles.map(modified).toSorted((a, b) => Date.parse(b) - Date.parse(a))[0]
  const entries = articles.map(
    (a) => `  <entry>
    <id>${articleUrl(a.slug)}</id>
    <title>${escape(a.title)}</title>
    <link rel="alternate" type="text/html" href="${articleUrl(a.slug)}" />
    <published>${rfc3339(a.date)}</published>
    <updated>${modified(a)}</updated>
    <summary>${escape(a.description)}</summary>
    <content type="html">${escape(articleHtml(a))}</content>
  </entry>
`,
  )
  return `<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="en">
  <id>${articleUrl()}</id>
  <title>llmmend articles</title>
  <subtitle>Articles on repairing LLM replies, parsing their streams and fitting text into context windows.</subtitle>
  <link rel="self" type="application/atom+xml" href="${articleUrl()}feed.xml" />
  <link rel="alternate" type="text/html" href="${articleUrl()}" />
  <updated>${updated ?? '1970-01-01T00:00:00Z'}</updated>
  <author>
    <name>nightlightmare</name>
    <uri>https://github.com/nightlightmare</uri>
  </author>
${entries.join('')}</feed>
`
}
