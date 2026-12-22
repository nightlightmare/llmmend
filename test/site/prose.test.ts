// Prose pages from Markdown (docs/design/promo.md Q16–Q18, ADR 0015): escaping, the accessible
// table, footnote links, and the comparison page cut from the three READMEs.
import { describe, expect, it } from 'vitest'
import { LANGS, STRINGS, TABS } from '../../site/i18n.mjs'
import {
  checkedOn,
  comparisonSections,
  readComparison,
  renderMarkdown,
} from '../../site/markdown.mjs'
import { prosePage, sitemap } from '../../site/pages.mjs'
import { renderPages } from './render-pages.mjs'
import { readmes } from './readmes.mjs'

const TABLE = `| | a | b |
| --- | --- | --- |
| **Group one** | | |
| First row | Yes | Partly ¹ |
| Second row | No ² | Partly ¹ |
| **Group two** | | |
| Third row | \`code\` | |

1. The first note.
2. The second note.
`

const ids = (html: string) => new Set([...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]))
const hrefs = (html: string) =>
  [...html.matchAll(/href="#([^"]+)"/g)].map((m) => m[1] ?? '').filter(Boolean)

describe('renderMarkdown', () => {
  it('escapes raw HTML, block and inline', () => {
    const html = renderMarkdown(
      '<script>alert(1)</script>\n\nText <script>alert(2)</script> and <img src=x onerror=alert(3)>.',
    )
    expect(html).not.toMatch(/<script|<img/)
    expect(html).toContain('&lt;script&gt;alert(1)&lt;/script&gt;')
    expect(html).toContain('&lt;script&gt;alert(2)&lt;/script&gt;')
    expect(html).toContain('&lt;img src=x onerror=alert(3)&gt;')
  })

  it('keeps web, mail and in-page links, and turns other schemes into text', () => {
    const html = renderMarkdown(
      '[a](https://example.com) [b](mailto:x@example.com) [c](#top) [d](javascript:alert(1)) [e](rel/path)',
    )
    expect(html).toContain('<a href="https://example.com">a</a>')
    expect(html).toContain('<a href="mailto:x@example.com">b</a>')
    expect(html).toContain('<a href="#top">c</a>')
    expect(html).not.toContain('javascript:')
    expect(html).not.toContain('rel/path')
    expect(html).toMatch(/ d /)
  })

  it('resolves relative links and images against `base`', () => {
    const html = renderMarkdown('[x](../compare/) ![alt](img.png "T")', {
      base: 'https://nightlightmare.github.io/llmmend/articles/post/',
    })
    expect(html).toContain('href="https://nightlightmare.github.io/llmmend/articles/compare/"')
    expect(html).toContain(
      '<img src="https://nightlightmare.github.io/llmmend/articles/post/img.png" alt="alt" title="T" />',
    )
  })

  it('gives the table a caption, scopes, row groups and a focusable labelled scroll region', () => {
    const html = renderMarkdown(TABLE, { caption: 'The caption', label: 'Scrolls sideways' })
    expect(html).toContain(
      '<div class="table-scroll" role="region" aria-label="Scrolls sideways" tabindex="0">',
    )
    expect(html).toContain('<caption>The caption</caption>')
    expect(html).toContain('<th scope="col">a</th><th scope="col">b</th>')
    expect(html).toContain('<tr><th scope="rowgroup" colspan="3">Group one</th></tr>')
    expect(html).toContain('<tr><th scope="rowgroup" colspan="3">Group two</th></tr>')
    expect(html).toContain('<th scope="row">First row</th>')
    expect(html).toContain('<th scope="row">Third row</th><td><code>code</code></td><td></td>')
    expect(html.match(/<tbody>/g)).toHaveLength(2)
    expect(html).not.toContain('<strong>Group')
  })

  it('labels the region with the caption when no label is given', () => {
    expect(renderMarkdown(TABLE, { caption: 'Cap' })).toContain('aria-label="Cap"')
  })

  it('links footnote markers to the notes and each note back', () => {
    const html = renderMarkdown(TABLE, { note: 'Note', back: 'Back to the table' })
    const found = ids(html)
    const links = hrefs(html)
    expect(links.filter((h) => h.startsWith('note-')).sort()).toEqual([
      'note-1',
      'note-1',
      'note-2',
    ])
    expect(links.filter((h) => h.startsWith('ref-')).sort()).toEqual(['ref-1', 'ref-2'])
    for (const target of links) expect(found).toContain(target)
    expect(found).toContain('ref-1-2')
    expect(html).toContain('aria-label="Note 1">¹</a>')
    expect(html).toContain('<ol class="notes">')
    expect(html).toContain('aria-label="Back to the table">↩</a>')
  })

  it('leaves numbered lists alone when no table referred to them', () => {
    const html = renderMarkdown('1. one\n2. two\n')
    expect(html).not.toContain('note-')
    expect(html).toContain('<ol>')
  })
})

describe('the comparison section of the READMEs', () => {
  const sections = readComparison()

  it('is cut from all three languages, between its heading and the next', () => {
    expect(Object.keys(sections).sort()).toEqual([...LANGS].sort())
    const words: Record<string, [string, string]> = {
      en: ['Checked on', 'Partly ¹'],
      ru: ['Проверено', 'Частично ¹'],
      'zh-CN': ['检查', '部分 ¹'],
    }
    for (const lang of LANGS) {
      const section = sections[lang]!
      expect(section.startsWith('|')).toBe(true)
      for (const word of words[lang]!) expect(section).toContain(word)
      expect(section).not.toMatch(/^## /m)
      expect(checkedOn(section)).toMatch(/^\d{4}-\d{2}-\d{2}$/)
    }
  })

  it("leaves out the README's link to the page itself", () => {
    for (const section of Object.values(sections))
      expect(section).not.toContain('nightlightmare.github.io/llmmend')
    for (const text of Object.values(readmes()))
      expect(text).toMatch(/nightlightmare\.github\.io\/llmmend\/(ru\/|zh-CN\/)?compare\//)
  })

  it('fails loudly when a translation has another number of "## " headings', () => {
    const texts = readmes()
    expect(() =>
      comparisonSections({ ...texts, ru: texts.ru!.replace(/^## [^\n]*\n/m, '') }),
    ).toThrow(/docs\/README\.ru\.md: \d+ "## " headings, README\.md has \d+/)
    expect(() =>
      comparisonSections({ ...texts, 'zh-CN': `${texts['zh-CN']}\n## Extra\n` }),
    ).toThrow(/docs\/README\.zh-CN\.md/)
  })

  it('fails when the English heading is gone', () => {
    const texts = readmes()
    expect(() =>
      comparisonSections({ ...texts, en: texts.en!.replace('Compared with other', 'Versus') }),
    ).toThrow(/no "## Compared with other packages" heading/)
  })

  it('ignores "## " lines inside code blocks', () => {
    const en =
      '## A\n\n```md\n## not a heading\n```\n\n## Compared with other packages\n\nx\n\n## B\n'
    expect(comparisonSections({ en }).en).toBe('x')
  })

  it('takes the section to the end when it is the last one', () => {
    expect(comparisonSections({ en: '## Compared with other packages\n\nlast\n' }).en).toBe('last')
  })

  it('fails when the section has no date', () => {
    expect(() => checkedOn('no date here')).toThrow(/Checked on/)
  })
})

describe('the comparison pages', () => {
  const pages = renderPages()

  it('are written once per language, after the tool pages', () => {
    expect(Object.keys(pages).length).toBe(LANGS.length * (TABS.length + 1))
  })

  it.each(LANGS)('%s: title, H1, canonical, hreflang, table and TechArticle', (lang) => {
    const html = pages[`${lang}-compare`]!
    const c = STRINGS[lang]!.compare as Record<string, string>
    const path = lang === 'en' ? 'compare/' : `${lang}/compare/`
    expect(html).toContain(`<html lang="${lang}">`)
    expect(html).toContain(
      `<link rel="canonical" href="https://nightlightmare.github.io/llmmend/${path}" />`,
    )
    for (const l of LANGS)
      expect(html).toContain(
        `<link rel="alternate" hreflang="${l}" href="https://nightlightmare.github.io/llmmend/${l === 'en' ? '' : `${l}/`}compare/" />`,
      )
    expect(html).toContain(
      '<link rel="alternate" hreflang="x-default" href="https://nightlightmare.github.io/llmmend/compare/" />',
    )
    expect(html).toContain(`<h1>${c.h1}</h1>`)
    expect(html).toContain(`<p class="lead">${c.intro}</p>`)
    expect(html).toContain(`aria-label="${c.region}" tabindex="0"`)
    expect(html).toContain(`<caption>${c.caption}</caption>`)
    expect(html).toContain('<meta property="og:type" content="website" />')
    expect(html).toContain(`src="${'../'.repeat(path.split('/').length)}src/prose.ts"`)
    expect(html).not.toContain('id="strings"')
    expect(html).not.toContain('<span aria-current="page">')
    const ld = JSON.parse(html.match(/<script type="application\/ld\+json">(.*?)<\/script>/)![1]!)
    expect(ld['@type']).toBe('TechArticle')
    expect(ld.headline).toBe(c.h1)
    expect(ld.inLanguage).toBe(lang)
    expect(ld.dateModified).toBe(checkedOn(readComparison()[lang]!))
    for (const target of hrefs(html)) expect(ids(html)).toContain(target)
  })

  it('has the English title the design asks for', () => {
    expect(pages['en-compare']).toContain(
      '<title>llmmend vs jsonrepair, partial-json, eventsource-parser, the AI SDK and LangChain splitters · llmmend</title>',
    )
    expect(pages['en-compare']).toContain('<h1>llmmend compared with other packages</h1>')
  })

  it.each(Object.entries(pages))('%s links "Compare" in its footer', (_key, html) => {
    const lang = html.match(/<html lang="([^"]+)"/)![1]!
    const c = STRINGS[lang]!.compare as Record<string, string>
    const footer = html.match(/<footer>([\s\S]*?)<\/footer>/)![1]!
    expect(footer).toContain(
      `<a href="/llmmend/${lang === 'en' ? '' : `${lang}/`}compare/">${c.footer}</a>`,
    )
  })
})

describe('prosePage', () => {
  const base = { version: '1.0.0', html: '<p>Body</p>', description: 'D' }

  it('shows the counter and its disclosure only with a GoatCounter code', () => {
    const plain = prosePage('en', 'x', {
      ...base,
      title: 'T',
      alternates: { en: 'x/' },
      goatcounter: '',
    })
    expect(plain).not.toContain('goatcounter')
    expect(plain).not.toContain(STRINGS.en!.analytics as string)
    const counted = prosePage('ru', 'x', {
      ...base,
      title: 'T',
      alternates: { ru: 'ru/x/' },
      goatcounter: 'llmmend',
    })
    expect(counted).toContain('data-goatcounter="https://llmmend.goatcounter.com/count"')
    expect(counted).toContain(`<p class="note">${STRINGS.ru!.analytics as string}</p>`)
  })

  it('has no hreflang for a page in one language, and a WebPage JSON-LD by default', () => {
    const html = prosePage('en', 'only', {
      ...base,
      title: 'T',
      alternates: { en: 'only/' },
      goatcounter: '',
    })
    expect(html).not.toContain('hreflang="x-default"')
    expect(html).not.toMatch(/<link rel="alternate" hreflang/)
    expect(html).toContain('"@type":"WebPage"')
    expect(html).toContain('<h1>T</h1>')
    // The language menu sends the other languages to their home page.
    expect(html).toContain('<a href="/llmmend/ru/" hreflang="ru"')
  })
})

describe('sitemap() and the comparison page', () => {
  it('lists the three URLs, each with its alternates', () => {
    const xml: string = sitemap({ date: '2026-12-22' })
    for (const lang of LANGS) {
      const loc = `https://nightlightmare.github.io/llmmend/${lang === 'en' ? '' : `${lang}/`}compare/`
      const entry = xml.match(new RegExp(`<url>\\s*<loc>${loc}</loc>[\\s\\S]*?</url>`))
      expect(entry).not.toBeNull()
      for (const l of LANGS)
        expect(entry![0]).toContain(
          `<xhtml:link rel="alternate" hreflang="${l}" href="https://nightlightmare.github.io/llmmend/${l === 'en' ? '' : `${l}/`}compare/" />`,
        )
    }
  })
})
