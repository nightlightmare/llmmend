// The articles section (docs/design/promo.md Q44, ADR 0015): front matter, drafts, the index,
// the article pages, the Atom feed and the sitemap. The fixtures live in __fixtures__/articles/;
// site/articles/ holds only the maintainer's own articles.
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import {
  type Article,
  articleUrl,
  byDate,
  feed,
  loadArticles,
  parseFrontMatter,
  readArticle,
} from '../../site/articles.mjs'
import { sitemap } from '../../site/pages.mjs'
import { renderPages } from './render-pages.mjs'

const FIXTURES = fileURLToPath(new URL('./__fixtures__/articles/', import.meta.url))
const SITE_ARTICLES = fileURLToPath(new URL('../../site/articles/', import.meta.url))

const article = (front: string, body = 'Text.') => `---\n${front}\n---\n${body}\n`
const MINIMAL = 'title: T\ndescription: D\ndate: 2026-12-01'

/** The text of every `<tag>…</tag>` in `xml`. */
const all = (xml: string, tag: string) =>
  [...xml.matchAll(new RegExp(`<${tag}(?:\\s[^>]*)?>([\\s\\S]*?)</${tag}>`, 'g'))].map(
    (m) => m[1] ?? '',
  )

/** Checks tags nest and close; enough to catch a broken feed without an XML parser. */
function wellFormed(xml: string) {
  const body = xml.replace(/^<\?xml[^>]*\?>\s*/, '')
  const stack: string[] = []
  const mismatches: string[] = []
  for (const [tag = '', close, name = '', selfClosing] of body.matchAll(
    /<(\/?)([A-Za-z][\w:.-]*)(?:\s[^<>]*?)?(\/?)>/g,
  )) {
    if (selfClosing) continue
    if (!close) stack.push(name)
    else if (stack.pop() !== name) mismatches.push(tag)
  }
  expect(mismatches).toEqual([])
  expect(stack).toEqual([])
  // Every & starts an entity, and no raw < sits in text.
  expect(body).not.toMatch(/&(?!(?:amp|lt|gt|quot|#39);)/)
}

const RFC3339 = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/

describe('front matter', () => {
  it('reads key: value lines and strips matching quotes', () => {
    const { data, body } = parseFrontMatter(
      '---\ntitle: "A: b"\n# a comment\n\ndescription: \'c\'\ndate: 2026-12-01\n---\n# Heading\n',
      'x.md',
    )
    expect(data).toEqual({ title: 'A: b', description: 'c', date: '2026-12-01' })
    expect(body).toBe('# Heading\n')
  })

  it('accepts CRLF line ends and a byte order mark', () => {
    const { data } = parseFrontMatter('﻿---\r\ntitle: T\r\n---\r\nText', 'x.md')
    expect(data).toEqual({ title: 'T' })
  })

  it.each([
    ['no front matter', 'Text only', /x\.md: no front matter/],
    ['no closing fence', '---\ntitle: T\n', /x\.md: the front matter has no closing/],
    ['a line that is not key: value', '---\njust words\n---\n', /x\.md:2: expected "key: value"/],
    ['a key given twice', '---\ntitle: a\ntitle: b\n---\n', /x\.md:3: "title" given twice/],
  ])('fails on %s, naming the file', (_, text, message) => {
    expect(() => parseFrontMatter(text, 'x.md')).toThrow(message)
  })

  it.each(['title', 'description', 'date'])(
    'fails the build without %s, naming the file',
    (key) => {
      const front = MINIMAL.split('\n')
        .filter((line) => !line.startsWith(`${key}:`))
        .join('\n')
      expect(() => readArticle(article(front), 'my-article.md')).toThrow(
        `my-article.md: front matter "${key}" is missing`,
      )
    },
  )

  it.each([
    ['an unknown field', `${MINIMAL}\ntags: a`, /unknown front matter field "tags"/],
    ['a malformed date', 'title: T\ndescription: D\ndate: 01.12.2026', /"date" must be an ISO/],
    ['an impossible date', 'title: T\ndescription: D\ndate: 2026-02-30', /"date" must be an ISO/],
    ['a malformed updated', `${MINIMAL}\nupdated: yesterday`, /"updated" must be an ISO/],
    ['a draft that is not a boolean', `${MINIMAL}\ndraft: yes`, /"draft" must be true or false/],
  ])('rejects %s', (_, front, message) => {
    expect(() => readArticle(article(front), 'a.md')).toThrow(message)
  })

  it.each(['Upper.md', 'two--hyphens.md', '-lead.md', 'under_score.md', 'space here.md'])(
    'rejects the file name %s, which is not a slug',
    (file) => {
      expect(() => readArticle(article(MINIMAL), file)).toThrow(/must be a slug/)
    },
  )

  it('returns the fields, the slug from the file name and the body', () => {
    const a = readArticle(
      article(`${MINIMAL}\nupdated: 2026-12-02T08:00:00+04:00\ndraft: false`),
      'dir/my-article-2.md',
    )
    expect(a).toEqual({
      slug: 'my-article-2',
      title: 'T',
      description: 'D',
      date: '2026-12-01',
      updated: '2026-12-02T08:00:00+04:00',
      draft: false,
      body: 'Text.\n',
    })
  })
})

describe('loadArticles', () => {
  it('skips drafts by default (site:build) and README.md always', () => {
    expect(loadArticles(FIXTURES).map((a) => a.slug)).toEqual(['fixture-article', 'older-one'])
  })

  it('includes drafts on request (site:dev), newest first', () => {
    expect(loadArticles(FIXTURES, { drafts: true }).map((a) => a.slug)).toEqual([
      'draft-one',
      'fixture-article',
      'older-one',
    ])
  })

  it('orders articles of the same date by slug', () => {
    const at = (slug: string, date: string) =>
      readArticle(article(`title: T\ndescription: D\ndate: ${date}`), `${slug}.md`)
    const list = [at('b', '2026-01-01'), at('c', '2026-03-01'), at('a', '2026-01-01')]
    expect([...list].sort(byDate).map((a) => a.slug)).toEqual(['c', 'a', 'b'])
  })

  it('returns nothing for a missing directory', () => {
    expect(loadArticles(`${FIXTURES}/nope`)).toEqual([])
  })

  it('finds no test fixture in site/articles/', () => {
    for (const a of loadArticles(SITE_ARTICLES, { drafts: true }))
      expect(a.title).not.toMatch(/fixture/i)
  })
})

describe('article pages', () => {
  const articles = loadArticles(FIXTURES)
  const pages = renderPages(articles)
  const page = pages['article-fixture-article'] ?? ''

  it('renders each article at /llmmend/articles/<slug>/ with its canonical URL', () => {
    expect(articleUrl('fixture-article')).toBe(
      'https://nightlightmare.github.io/llmmend/articles/fixture-article/',
    )
    expect(page).toContain(
      '<link rel="canonical" href="https://nightlightmare.github.io/llmmend/articles/fixture-article/" />',
    )
    expect(page).toContain(
      '<meta property="og:url" content="https://nightlightmare.github.io/llmmend/articles/fixture-article/" />',
    )
  })

  it('is English only, with no hreflang alternates', () => {
    expect(page).toContain('<html lang="en">')
    expect(page).not.toContain('<link rel="alternate" hreflang')
  })

  it('has Open Graph article tags and a TechArticle', () => {
    expect(page).toContain('<meta property="og:type" content="article" />')
    expect(page).toContain(
      '<meta property="article:published_time" content="2026-12-01T00:00:00Z" />',
    )
    expect(page).toContain(
      '<meta property="article:modified_time" content="2026-12-15T10:30:00Z" />',
    )
    const ld = JSON.parse(
      /<script type="application\/ld\+json">(.*?)<\/script>/.exec(page)?.[1] ?? '{}',
    ) as Record<string, unknown>
    expect(ld).toMatchObject({
      '@type': 'TechArticle',
      headline: 'A fixture article: <tags> & quotes',
      datePublished: '2026-12-01T00:00:00Z',
      dateModified: '2026-12-15T10:30:00Z',
      url: articleUrl('fixture-article'),
    })
  })

  it('shows a "Published <date>" line and escapes the title', () => {
    expect(page).toMatch(/Published <time datetime="2026-12-01">December 1, 2026<\/time>/)
    expect(page).toContain('<h1>A fixture article: &lt;tags&gt; &amp; quotes</h1>')
    expect(page).not.toContain('<script>alert(1)')
  })

  it('lists articles on the index, newest first, with the shared header and footer', () => {
    const index = pages.articles ?? ''
    const links = [...index.matchAll(/<a href="\/llmmend\/articles\/([a-z0-9-]+)\/">/g)].map(
      (m) => m[1],
    )
    expect(links).toEqual(['fixture-article', 'older-one'])
    expect(index).toContain(
      '<link rel="canonical" href="https://nightlightmare.github.io/llmmend/articles/" />',
    )
    expect(index).toContain('<header>')
    expect(index).toContain('<footer>')
    expect(index).not.toContain('<link rel="alternate" hreflang')
  })

  it('links "Articles" and the feed from every page once an article exists', () => {
    for (const key of ['en-json', 'ru-sse', 'zh-CN-compare', 'articles']) {
      expect(pages[key]).toContain('<a href="/llmmend/articles/">')
      expect(pages[key]).toContain('type="application/atom+xml"')
    }
  })

  it('has no index, no article page and no "Articles" link without articles', () => {
    const bare = renderPages()
    expect(Object.keys(bare).filter((key) => key.startsWith('article'))).toEqual([])
    for (const html of Object.values(bare)) {
      expect(html).not.toContain('/llmmend/articles/')
      expect(html).not.toContain('application/atom+xml')
    }
  })
})

describe('Atom feed', () => {
  const articles = loadArticles(FIXTURES)
  const xml = feed(articles)

  it('is well-formed, with the feed-level required elements', () => {
    wellFormed(xml)
    expect(xml).toMatch(
      /^<\?xml version="1.0" encoding="utf-8"\?>\n<feed xmlns="http:\/\/www.w3.org\/2005\/Atom"/,
    )
    const head = xml.slice(0, xml.indexOf('<entry>'))
    expect(all(head, 'id')).toEqual([articleUrl()])
    expect(all(head, 'title')).toEqual(['llmmend articles'])
    expect(all(head, 'updated')).toEqual(['2026-12-15T10:30:00Z'])
    expect(all(head, 'name')).toEqual(['nightlightmare'])
    expect(head).toContain(
      '<link rel="self" type="application/atom+xml" href="https://nightlightmare.github.io/llmmend/articles/feed.xml" />',
    )
  })

  it('has one entry per article with id, title, updated and the canonical alternate link', () => {
    const entries = all(xml, 'entry')
    expect(entries).toHaveLength(2)
    entries.forEach((entry, i) => {
      const url = articleUrl(articles[i]?.slug)
      expect(all(entry, 'id')).toEqual([url])
      expect(all(entry, 'title')).toHaveLength(1)
      expect(all(entry, 'updated')).toHaveLength(1)
      expect(entry).toContain(`<link rel="alternate" type="text/html" href="${url}" />`)
    })
  })

  it('dates everything in RFC 3339', () => {
    const dates = [...all(xml, 'updated'), ...all(xml, 'published')]
    expect(dates.length).toBe(5)
    for (const date of dates) expect(date).toMatch(RFC3339)
  })

  it('carries the full content, escaped, with absolute links', () => {
    const [entry = ''] = all(xml, 'entry')
    expect(all(entry, 'title')).toEqual(['A fixture article: &lt;tags&gt; &amp; quotes'])
    const [content = ''] = all(entry, 'content')
    expect(entry).toContain('<content type="html">')
    expect(content).not.toMatch(/</)
    const html = content
      .replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>')
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'")
      .replace(/&amp;/g, '&')
    expect(html).toContain('<h2')
    expect(html).toContain('<table')
    expect(html).toContain('href="https://nightlightmare.github.io/llmmend/compare/"')
    expect(html).toContain('&lt;script&gt;alert(1)&lt;/script&gt;')
  })

  it('is valid with no entries, dated by the epoch (the build emits none then)', () => {
    const empty = feed([])
    wellFormed(empty)
    expect(all(empty, 'entry')).toEqual([])
    expect(all(empty, 'updated')).toEqual(['1970-01-01T00:00:00Z'])
  })
})

describe('sitemap with articles', () => {
  const articles: Article[] = loadArticles(FIXTURES)

  it('lists the index and each article, dated by their own dates, with no alternates', () => {
    const xml = sitemap({ date: '2026-12-22', articles })
    const entry = (path: string) =>
      new RegExp(
        `<loc>https://nightlightmare.github.io/llmmend/${path}</loc>\\s*<lastmod>([\\d-]+)</lastmod>\\s*</url>`,
      ).exec(xml)?.[1]
    expect(entry('articles/')).toBe('2026-12-15')
    expect(entry('articles/fixture-article/')).toBe('2026-12-15')
    expect(entry('articles/older-one/')).toBe('2026-11-02')
  })

  it('lists no article URL without articles', () => {
    expect(sitemap({ date: '2026-12-22' })).not.toContain('/articles/')
  })
})
