// Writes the playground's static pages: one per language and tab, each with its own title,
// description and links to its translations, so search engines index every tool in every
// language. vite.config.mjs calls it before building; the output (site/.pages/) is not committed.
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { LANGS, STRINGS, TABS } from './i18n.mjs'
import { icon, THEMES } from './icons.mjs'
import { articleHtml, articleUrl, humanDate, rfc3339 } from './articles.mjs'
import { checkedOn, escape, readComparison, renderMarkdown } from './markdown.mjs'

export const ORIGIN = 'https://nightlightmare.github.io'
export const BASE = '/llmmend/'
const REPO = 'https://github.com/nightlightmare/llmmend'

/** The tabs with a "Report as a test case" button (promo design Q2, ADR 0016). */
export const REPORT_TABS = ['json', 'sse']

/** The page's path below BASE: English at the root, tabs other than JSON in subfolders. */
export const pagePath = (lang, tab) =>
  `${lang === 'en' ? '' : `${lang}/`}${tab === 'json' ? '' : `${tab}/`}`

const url = (lang, tab) => `${ORIGIN}${BASE}${pagePath(lang, tab)}`

const select = (id, label, options) => `
        <label>${escape(label)}
          <select id="${id}">${options
            .map(([value, text]) => `<option value="${escape(value)}">${escape(text)}</option>`)
            .join('')}</select>
        </label>`

const number = (id, label, value, min) => `
        <label>${escape(label)}
          <input id="${id}" type="number" min="${min}" value="${value}" />
        </label>`

const textarea = (id, label, value) => `
        <label class="wide">${escape(label)}
          <textarea id="${id}" rows="5" spellcheck="false">${escape(value)}</textarea>
        </label>`

// A number field that may stay empty.
const price = (id, label, value) => `
        <label>${escape(label)}
          <input id="${id}" type="number" min="0" step="any" value="${value}" />
        </label>`

const TEMPLATE = `<document>
{{input}}
</document>
<instructions>Summarize the document in one sentence.</instructions>`

const tools = {
  json: (t) => `
      <div class="controls">${select('sample', t.sample, Object.entries(t.json.samples))}${select(
        'pick',
        t.json.pick,
        [
          ['last', 'last'],
          ['first', 'first'],
          ['largest', 'largest'],
        ],
      )}${select('repair', t.json.repair, [
        ['full', 'full'],
        ['syntax', 'syntax'],
        ['none', 'none'],
      ])}${select('expect', t.json.expect, [
        ['any', 'any'],
        ['object', 'object'],
        ['array', 'array'],
      ])}
      </div>
      <details>
        <summary>${escape(t.json.schema)}</summary>
        <textarea id="schema" rows="6" spellcheck="false" placeholder='{"type": "object", "required": ["city"]}'></textarea>
        <p class="note">${escape(t.json.schemaNote)}</p>
      </details>`,
  sse: (t) => `
      <div class="controls">${select('sample', t.sample, [
        ['anthropic-thinking', 'Anthropic: thinking, cut off by max_tokens'],
        ['anthropic-tools', 'Anthropic: parallel tool calls'],
        ['openai-tools', 'OpenAI Chat Completions (Ollama): tool calls'],
        ['openrouter-reasoning', 'OpenRouter: reasoning'],
        ['responses-refusal', 'OpenAI Responses: refusal'],
        ['gemini-max-tokens', 'Gemini: cut off by max tokens'],
        ['llamacpp-reasoning', 'llama.cpp server: reasoning'],
      ])}${select('provider', t.sse.provider, [
        ['auto', t.sse.auto],
        ['anthropic', 'anthropic'],
        ['openai', 'openai'],
        ['openai-responses', 'openai-responses'],
        ['gemini', 'gemini'],
      ])}
      </div>`,
  chunk: (t) => `
      <div class="controls">${select('sample', t.sample, [
        ['readme', 'README.md'],
        ['ja', '日本語 (ja.txt)'],
      ])}${number('max-tokens', t.chunk.maxTokens, 120, 1)}${number(
        'overlap',
        t.chunk.overlap,
        20,
        0,
      )}${select('mode', t.chunk.mode, [
        ['markdown', t.chunk.markdown],
        ['text', t.chunk.text],
      ])}${select('tokenizer', t.chunk.tokenizer, [
        ['o200k', 'OpenAI (o200k)'],
        ['claude', 'Claude'],
        ['gemini', 'Gemini'],
      ])}
      </div>`,
  prompt: (t) => `
      <div class="controls">${select('sample', t.sample, Object.entries(t.prompt.samples))}${textarea(
        'template',
        t.prompt.template,
        TEMPLATE,
      )}
      </div>`,
  cost: (t) => `
      <div class="controls">${select('sample', t.sample, Object.entries(t.cost.samples))}
      </div>
      <fieldset class="controls">
        <legend>${escape(t.cost.prices)}</legend>${price('price-input', t.cost.input, 3)}${price(
          'price-output',
          t.cost.output,
          15,
        )}${price('price-cache-read', t.cost.cacheRead, 0.3)}${price('price-cache-write', t.cost.cacheWrite, 3.75)}${price(
          'price-tier-above',
          t.cost.tier,
          '',
        )}${price('price-tier-input', t.cost.tierInput, '')}${price('price-tier-output', t.cost.tierOutput, '')}
      </fieldset>`,
  retry: (t) => `
      <div class="controls">${select('sample', t.sample, Object.entries(t.retry.samples))}
      </div>`,
  messages: (t) => `
      <div class="controls">${select('sample', t.sample, Object.entries(t.messages.samples))}${number(
        'budget',
        t.messages.budget,
        150,
        0,
      )}${select('strategy', t.messages.strategy, [
        ['keep-system', 'keep-system'],
        ['drop-oldest', 'drop-oldest'],
      ])}${select('tokenizer', t.messages.tokenizer, [
        ['o200k', 'OpenAI (o200k)'],
        ['claude', 'Claude'],
        ['gemini', 'Gemini'],
      ])}
      </div>`,
}

/** The other nightlightmare libraries, a second footer line on every page (promo design Q34). */
const LIBRARIES = ['promisepilot', 'frontstash', 'russkit']
const more = (t) => `<nav class="more" aria-label="${escape(t.more.title)}">
        <ul role="list">${LIBRARIES.map(
          (name) =>
            `<li><a href="https://github.com/nightlightmare/${name}">${escape(t.more[name])}</a></li>`,
        ).join('')}</ul>
      </nav>`

const json = (value) => JSON.stringify(value).replace(/</g, '\\u003c')

/** A prose page's path below BASE: `compare/`, `ru/compare/`, `articles/<slug>/`. */
export const prosePath = (lang, slug) => `${lang === 'en' ? '' : `${lang}/`}${slug}/`

/**
 * The page shell every page shares: head (canonical URL, `hreflang` alternates, Open Graph,
 * JSON-LD, the optional GoatCounter counter), header with the style and language menus, the
 * tabs, and the footer. `alternates` maps each language with a version of the page to its path;
 * the language menu sends the others to their home page.
 */
function shell(lang, path, options) {
  const {
    title,
    description,
    alternates,
    jsonLd,
    main,
    tab,
    ogType = 'website',
    head = '',
  } = options
  const { version, goatcounter, articles = [], script = 'prose.ts' } = options
  const t = STRINGS[lang]
  const up = '../'.repeat(path.split('/').length)
  const href = (p) => `${ORIGIN}${BASE}${p}`
  const translated = Object.keys(alternates)
  const links = [
    ...(translated.length > 1
      ? [
          ...translated.map(
            (l) => `<link rel="alternate" hreflang="${l}" href="${href(alternates[l])}" />`,
          ),
          `<link rel="alternate" hreflang="x-default" href="${href(alternates.en ?? path)}" />`,
        ]
      : []),
    ...(articles.length
      ? [
          `<link rel="alternate" type="application/atom+xml" title="llmmend articles" href="${BASE}articles/feed.xml" />`,
        ]
      : []),
  ]
  return `<!doctype html>
<html lang="${lang}">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>${escape(title)} · llmmend</title>
    <meta name="description" content="${escape(description)}" />
    <link rel="canonical" href="${href(path)}" />${links.map((l) => `\n    ${l}`).join('')}
    <meta property="og:type" content="${ogType}" />
    <meta property="og:title" content="${escape(title)}" />
    <meta property="og:description" content="${escape(description)}" />
    <meta property="og:url" content="${href(path)}" />${head}
    <script>
      // The saved style, applied before the first paint so the page does not flash another one.
      try {
        const theme = localStorage.getItem('llmmend-theme')
        if (theme) document.documentElement.dataset.theme = theme
      } catch {}
    </script>
    <script type="application/ld+json">${json(jsonLd)}</script>${
      tab
        ? `\n    <script type="application/json" id="strings">${json({ ...t, lang, tab, version })}</script>`
        : ''
    }
    <script type="module" src="${up}src/${script}"></script>${
      goatcounter
        ? `\n    <script data-goatcounter="https://${goatcounter}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>`
        : ''
    }
  </head>
  <body>
    <header>
      <a class="brand" href="${BASE}${pagePath(lang, 'json')}">llmmend</a>
      <span class="tagline">${escape(t.tagline)}</span>
      <div class="actions">
        <details class="menu" id="theme-menu">
          <summary aria-label="${escape(t.style)}" title="${escape(t.style)}">
            <span class="theme-current">${THEMES.map((th) => icon(th.id, `mark-${th.id}`)).join('')}</span>${icon('chevron', 'chevron')}
          </summary>
          <ul role="list">${THEMES.map(
            (th) =>
              `<li><button type="button" data-theme-choice="${th.id}">${icon(th.id)}<span>${th.name}</span></button></li>`,
          ).join('')}</ul>
        </details>
        <details class="menu">
          <summary aria-label="${escape(t.language)}" title="${escape(t.language)}">${icon('globe')}${icon('chevron', 'chevron')}</summary>
          <ul role="list">${LANGS.map((l) =>
            l === lang
              ? `<li><span aria-current="page" lang="${l}">${escape(STRINGS[l].langName)}</span></li>`
              : `<li><a href="${BASE}${alternates[l] ?? pagePath(l, 'json')}" hreflang="${l}" lang="${l}">${escape(STRINGS[l].langName)}</a></li>`,
          ).join('')}</ul>
        </details>
      </div>
    </header>
    <nav class="tabs">${TABS.map((tb) =>
      tb === tab
        ? `<span aria-current="page">${escape(t.tabs[tb])}</span>`
        : `<a href="${BASE}${pagePath(lang, tb)}">${escape(t.tabs[tb])}</a>`,
    ).join('')}</nav>
    ${main}
    <footer>
      <a href="${REPO}">${escape(t.footer)}</a> ·
      <a href="${BASE}${prosePath(lang, 'compare')}">${escape(t.compare.footer)}</a> ·${
        articles.length ? `\n      <a href="${BASE}articles/">${escape(t.articles)}</a> ·` : ''
      }
      <a href="https://www.npmjs.com/package/llmmend">npm i llmmend@${escape(version)}</a> ·
      <a href="${BASE}llms.txt">llms.txt</a>
      ${more(t)}
    </footer>
  </body>
</html>
`
}

function page(lang, tab, site) {
  const t = STRINGS[lang]
  return shell(lang, pagePath(lang, tab), {
    ...site,
    tab,
    script: 'main.ts',
    title: t.title[tab],
    description: t.description[tab],
    alternates: Object.fromEntries(LANGS.map((l) => [l, pagePath(l, tab)])),
    jsonLd: {
      '@context': 'https://schema.org',
      '@type': 'SoftwareApplication',
      name: `llmmend: ${t.h1[tab]}`,
      applicationCategory: 'DeveloperApplication',
      operatingSystem: 'Any (runs in the browser)',
      offers: { '@type': 'Offer', price: '0' },
      url: url(lang, tab),
    },
    main: `<main>
      <h1>${escape(t.h1[tab])}</h1>
      <p class="lead">${escape(t.description[tab])}</p>
      ${tools[tab](t)}
      <div class="panes">
        <section>
          <div class="pane-head">
            <h2><label for="input">${escape(t.input)}</label></h2>
            <button id="share" class="icon-button" type="button" aria-label="${escape(t.share)}" title="${escape(t.share)}">${icon('share', 'i-share')}${icon('check', 'i-check')}</button>${
              REPORT_TABS.includes(tab)
                ? `
            <button id="report-button" class="text-button" type="button" disabled>${icon('flag')}<span>${escape(t.report.button)}</span></button>`
                : ''
            }
            <span id="share-status" role="status"></span>
          </div>
          <textarea id="input" rows="18" spellcheck="false"></textarea>
        </section>
        <section>
          <div class="pane-head"><h2>${escape(t.output)}</h2></div>
          <div id="output" aria-live="polite"></div>
        </section>
      </div>
      <p class="note">${escape(t.privacy)}${site.goatcounter ? ` ${escape(t.analytics)}` : ''}</p>
    </main>`,
  })
}

/**
 * A page of prose rendered from Markdown, in the shell of the tool pages but with no tab.
 * @param {string} lang
 * @param {string} slug the path below the language's root, without slashes around it
 * @param {{
 *   title: string, description: string, html: string, alternates: Record<string, string>,
 *   h1?: string, lead?: string, jsonLd?: object, ogType?: string, head?: string,
 *   version: string, goatcounter: string, articles?: unknown[],
 * }} options `alternates` maps languages to their version's path; `html` is the rendered body
 */
export function prosePage(lang, slug, options) {
  const { h1 = options.title, lead, html } = options
  const path = prosePath(lang, slug)
  return shell(lang, path, {
    ...options,
    jsonLd: options.jsonLd ?? {
      '@context': 'https://schema.org',
      '@type': 'WebPage',
      name: options.title,
      url: `${ORIGIN}${BASE}${path}`,
    },
    main: `<main class="prose">
      <h1>${escape(h1)}</h1>${lead ? `\n      ${lead}` : ''}
      ${html}${
        options.goatcounter ? `\n      <p class="note">${escape(STRINGS[lang].analytics)}</p>` : ''
      }
    </main>`,
  })
}

/** The comparison page in `lang`, from the README section of that language (promo design Q16). */
function comparePage(lang, section, site) {
  const c = STRINGS[lang].compare
  const path = prosePath(lang, 'compare')
  return prosePage(lang, 'compare', {
    ...site,
    title: c.title,
    h1: c.h1,
    description: c.description,
    lead: `<p class="lead">${escape(c.intro)}</p>`,
    alternates: Object.fromEntries(LANGS.map((l) => [l, prosePath(l, 'compare')])),
    html: renderMarkdown(section, {
      caption: c.caption,
      label: c.region,
      note: c.note,
      back: c.back,
    }),
    jsonLd: {
      '@context': 'https://schema.org',
      '@type': 'TechArticle',
      headline: c.h1,
      name: c.title,
      description: c.description,
      inLanguage: lang,
      dateModified: checkedOn(section),
      url: `${ORIGIN}${BASE}${path}`,
      author: {
        '@type': 'Person',
        name: 'nightlightmare',
        url: 'https://github.com/nightlightmare',
      },
    },
  })
}

const AUTHOR = {
  '@type': 'Person',
  name: 'nightlightmare',
  url: 'https://github.com/nightlightmare',
}

/** An article, in English only (promo design Q44): no `hreflang`, Open Graph `article`. */
function articlePage(article, site) {
  const { slug, title, description, date, updated } = article
  const modified = updated ?? date
  const time = (d) => `<time datetime="${escape(d)}">${escape(humanDate(d))}</time>`
  return prosePage('en', `articles/${slug}`, {
    ...site,
    title,
    description,
    alternates: { en: `articles/${slug}/` },
    ogType: 'article',
    head: `
    <meta property="article:published_time" content="${escape(rfc3339(date))}" />
    <meta property="article:modified_time" content="${escape(rfc3339(modified))}" />`,
    lead: `<p class="published">Published ${time(date)}${updated ? ` · Updated ${time(updated)}` : ''}</p>`,
    html: articleHtml(article),
    jsonLd: {
      '@context': 'https://schema.org',
      '@type': 'TechArticle',
      headline: title,
      description,
      inLanguage: 'en',
      datePublished: rfc3339(date),
      dateModified: rfc3339(modified),
      url: articleUrl(slug),
      mainEntityOfPage: articleUrl(slug),
      author: AUTHOR,
    },
  })
}

/** /llmmend/articles/: every article, newest first. */
function articlesIndex(articles, site) {
  const items = articles.map(
    (a) => `<li>
          <a href="${BASE}articles/${a.slug}/">${escape(a.title)}</a>
          <time datetime="${escape(a.date)}">${escape(humanDate(a.date))}</time>
          <p>${escape(a.description)}</p>
        </li>`,
  )
  return prosePage('en', 'articles', {
    ...site,
    title: 'Articles',
    description:
      'Articles on repairing LLM replies, parsing their streams and fitting text into context windows.',
    alternates: { en: 'articles/' },
    html: `<ul class="article-list" role="list">
        ${items.join('\n        ')}
      </ul>
      <p><a href="${BASE}articles/feed.xml">Atom feed</a></p>`,
    jsonLd: {
      '@context': 'https://schema.org',
      '@type': 'CollectionPage',
      name: 'llmmend articles',
      inLanguage: 'en',
      url: articleUrl(),
    },
  })
}

/** Writes every page into `dir` and returns their paths, for Vite's `build.rollupOptions.input`. */
export function writePages(dir, options) {
  rmSync(dir, { recursive: true, force: true })
  const inputs = {}
  const write = (key, path, html) => {
    mkdirSync(`${dir}/${path}`, { recursive: true })
    writeFileSync(`${dir}/${path}index.html`, html)
    inputs[key] = `${dir}/${path}index.html`
  }
  const sections = readComparison()
  for (const lang of LANGS) {
    for (const tab of TABS) write(`${lang}-${tab}`, pagePath(lang, tab), page(lang, tab, options))
    write(`${lang}-compare`, prosePath(lang, 'compare'), comparePage(lang, sections[lang], options))
  }
  // No index without an article: the footer links it only then, and the feed is left out too.
  const articles = options.articles ?? []
  if (articles.length) write('articles', 'articles/', articlesIndex(articles, options))
  for (const article of articles)
    write(`article-${article.slug}`, `articles/${article.slug}/`, articlePage(article, options))
  return inputs
}

/** Every translated page: its path in each language. */
const translatedPages = () => [
  ...TABS.map((tab) => Object.fromEntries(LANGS.map((l) => [l, pagePath(l, tab)]))),
  Object.fromEntries(LANGS.map((l) => [l, prosePath(l, 'compare')])),
]

/**
 * sitemap.xml with every page and its translations, each dated `date` (YYYY-MM-DD, the build
 * date by default): the pages change only when a build deploys them. Articles are dated by
 * their own `updated` or `date`, and the index by the newest of them.
 */
export function sitemap({ date = new Date().toISOString().slice(0, 10), articles = [] } = {}) {
  const entry = (path, lastmod, alternates = {}) => `  <url>
    <loc>${ORIGIN}${BASE}${path}</loc>
    <lastmod>${lastmod}</lastmod>
${Object.entries(alternates)
  .map(
    ([l, p]) => `    <xhtml:link rel="alternate" hreflang="${l}" href="${ORIGIN}${BASE}${p}" />\n`,
  )
  .join('')}  </url>`
  const entries = translatedPages().flatMap((paths) =>
    LANGS.map((lang) => entry(paths[lang], date, paths)),
  )
  const day = (a) => (a.updated ?? a.date).slice(0, 10)
  if (articles.length) {
    const newest = articles.map(day).toSorted().at(-1)
    entries.push(entry('articles/', newest))
    for (const a of articles) entries.push(entry(`articles/${a.slug}/`, day(a)))
  }
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">
${entries.join('\n')}
</urlset>
`
}
