import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build, resolveConfig } from 'vite'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { loadArticles } from '../../site/articles.mjs'
import { sitemap } from '../../site/pages.mjs'

const site = (path: string) => fileURLToPath(new URL(`../../site/${path}`, import.meta.url))
const publicFiles = existsSync(site('public')) ? readdirSync(site('public')) : []
// Search Console's HTML-file method (docs/design/promo.md Q37): the file name is the token.
const verification = publicFiles.find((name) => /^google[0-9a-f]+\.html$/.test(name))

const urls = (xml: string) => [...xml.matchAll(/<url>([\s\S]*?)<\/url>/g)].map((m) => m[1] ?? '')

describe('sitemap()', () => {
  it('dates every URL with the given build date', () => {
    const xml: string = sitemap({ date: '2026-12-18' })
    const entries = urls(xml)
    expect(entries.length).toBeGreaterThan(0)
    for (const entry of entries) expect(entry).toMatch(/<\/loc>\s*<lastmod>2026-12-18<\/lastmod>/)
  })

  it("defaults to today's date, YYYY-MM-DD", () => {
    const today = new Date().toISOString().slice(0, 10)
    expect(sitemap()).toContain(`<lastmod>${today}</lastmod>`)
  })
})

describe('pnpm site:build output', () => {
  const outDir = mkdtempSync(join(tmpdir(), 'llmmend-site-'))
  const dist = (name: string) => join(outDir, name)

  beforeAll(async () => {
    await build({
      configFile: site('vite.config.mjs'),
      logLevel: 'silent',
      build: { outDir, emptyOutDir: true },
    })
  }, 120_000)
  afterAll(() => rmSync(outDir, { recursive: true, force: true }))

  it('has a <lastmod> for every sitemap <loc>', () => {
    const xml = readFileSync(dist('sitemap.xml'), 'utf8')
    const entries = urls(xml)
    expect(entries.length).toBe(xml.match(/<loc>/g)?.length)
    for (const entry of entries) expect(entry).toMatch(/<lastmod>\d{4}-\d{2}-\d{2}<\/lastmod>/)
  })

  it('gives every page its styles and the script of its kind', () => {
    const pages = [
      'index.html',
      'ru/sse/index.html',
      'compare/index.html',
      'zh-CN/compare/index.html',
    ]
    for (const name of pages) {
      const html = readFileSync(dist(name), 'utf8')
      expect(html).toMatch(
        /<link rel="stylesheet" crossorigin href="\/llmmend\/assets\/[^"]+\.css">/,
      )
      expect(html).toMatch(
        name.includes('compare') ? /assets\/prose-[^"]+\.js/ : /assets\/main-[^"]+\.js/,
      )
    }
  })

  // site/articles/ holds only its README until the maintainer publishes an article: then the
  // build has no articles index, no feed and no "Articles" link (docs/design/promo.md Q44).
  it.skipIf(loadArticles(site('articles')).length > 0)(
    'builds no articles index or feed while site/articles/ has no article',
    () => {
      expect(existsSync(dist('articles'))).toBe(false)
      expect(readFileSync(dist('index.html'), 'utf8')).not.toContain('/llmmend/articles/')
      expect(readFileSync(dist('sitemap.xml'), 'utf8')).not.toContain('/articles/')
    },
  )

  it('takes public files from site/public/, not from the generated root', async () => {
    const config = await resolveConfig({ configFile: site('vite.config.mjs') }, 'build')
    expect(config.publicDir).toBe(site('public'))
  })

  it('copies site/public/ as is, though the root is the generated site/.pages/', () => {
    for (const name of publicFiles)
      expect(readFileSync(dist(name))).toEqual(readFileSync(site(`public/${name}`)))
  })

  it.skipIf(!verification)('serves the Search Console verification file', () => {
    expect(readFileSync(dist(verification ?? ''), 'utf8')).toBe(
      `google-site-verification: ${verification}`,
    )
  })
})
