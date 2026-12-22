// The generated playground pages: every language and tab carries the cross-links footer
// (docs/design/promo.md Q34).
import { describe, expect, it } from 'vitest'
import { LANGS, STRINGS, TABS } from '../../site/i18n.mjs'
import { renderPages } from './render-pages.mjs'

const pages = renderPages()
const LIBRARIES = ['promisepilot', 'frontstash', 'russkit']

describe('playground pages', () => {
  it('are written for every language and tab, and the comparison page', () => {
    expect(Object.keys(pages).length).toBe(LANGS.length * (TABS.length + 1))
  })

  it.each(Object.entries(pages))('%s has the "More from nightlightmare" nav', (_key, html) => {
    const lang = html.match(/<html lang="([^"]+)"/)![1]!
    const more = STRINGS[lang]!.more as Record<string, string>
    const nav = html.match(/<nav class="more" aria-label="([^"]+)">([\s\S]*?)<\/nav>/)
    expect(nav).not.toBeNull()
    const [, label, list] = nav!
    expect(label).toBe(more.title)
    expect(list).toContain('<ul role="list">')
    for (const name of LIBRARIES) {
      expect(more[name]).toMatch(new RegExp(`^${name}[:：]`))
      expect(list).toContain(
        `<li><a href="https://github.com/nightlightmare/${name}">${more[name]}</a></li>`,
      )
    }
    expect(list).not.toContain('nightlightmare/llmmend')
  })

  it.each(Object.entries(pages))(
    '%s has the report button on the JSON and SSE tabs only (ADR 0016)',
    (key, html) => {
      const lang = html.match(/<html lang="([^"]+)"/)![1]!
      const t = STRINGS[lang]! as { report: { button: string }; privacy: string }
      const button = html.match(/<button id="report-button"[^>]*disabled>(.*?)<\/button>/)
      const wanted = key.endsWith('-json') || key.endsWith('-sse')
      expect(button?.[1]?.endsWith(`<span>${t.report.button}</span>`) ?? false).toBe(wanted)
      expect(html.includes('id="report-button"')).toBe(wanted)
      // The privacy note sits under the playground's input, so only tool pages carry it.
      expect(html.includes(t.privacy)).toBe(!key.endsWith('-compare'))
    },
  )
})
