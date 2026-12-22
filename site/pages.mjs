// Writes the playground's static pages: one per language and tab, each with its own title,
// description and links to its translations, so search engines index every tool in every
// language. vite.config.mjs calls it before building; the output (site/.pages/) is not committed.
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { LANGS, STRINGS, TABS } from './i18n.mjs'
import { icon, THEMES } from './icons.mjs'

export const ORIGIN = 'https://nightlightmare.github.io'
export const BASE = '/llmmend/'
const REPO = 'https://github.com/nightlightmare/llmmend'

/** The tabs with a "Report as a test case" button (promo design Q2, ADR 0016). */
export const REPORT_TABS = ['json', 'sse']

/** The page's path below BASE: English at the root, tabs other than JSON in subfolders. */
export const pagePath = (lang, tab) =>
  `${lang === 'en' ? '' : `${lang}/`}${tab === 'json' ? '' : `${tab}/`}`

const url = (lang, tab) => `${ORIGIN}${BASE}${pagePath(lang, tab)}`

const escape = (text) =>
  String(text).replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  )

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

function page(lang, tab, { version, goatcounter }) {
  const t = STRINGS[lang]
  const depth = pagePath(lang, tab).split('/').length - 1
  const up = '../'.repeat(depth + 1)
  const alternates = LANGS.map(
    (l) => `<link rel="alternate" hreflang="${l}" href="${url(l, tab)}" />`,
  ).join('\n    ')
  const strings = JSON.stringify({ ...t, lang, tab, version }).replace(/</g, '\\u003c')
  const jsonLd = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'SoftwareApplication',
    name: `llmmend: ${t.h1[tab]}`,
    applicationCategory: 'DeveloperApplication',
    operatingSystem: 'Any (runs in the browser)',
    offers: { '@type': 'Offer', price: '0' },
    url: url(lang, tab),
  }).replace(/</g, '\\u003c')
  return `<!doctype html>
<html lang="${lang}">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>${escape(t.title[tab])} · llmmend</title>
    <meta name="description" content="${escape(t.description[tab])}" />
    <link rel="canonical" href="${url(lang, tab)}" />
    ${alternates}
    <link rel="alternate" hreflang="x-default" href="${url('en', tab)}" />
    <meta property="og:type" content="website" />
    <meta property="og:title" content="${escape(t.title[tab])}" />
    <meta property="og:description" content="${escape(t.description[tab])}" />
    <meta property="og:url" content="${url(lang, tab)}" />
    <script>
      // The saved style, applied before the first paint so the page does not flash another one.
      try {
        const theme = localStorage.getItem('llmmend-theme')
        if (theme) document.documentElement.dataset.theme = theme
      } catch {}
    </script>
    <script type="application/ld+json">${jsonLd}</script>
    <script type="application/json" id="strings">${strings}</script>
    <script type="module" src="${up}src/main.ts"></script>${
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
              : `<li><a href="${BASE}${pagePath(l, tab)}" hreflang="${l}" lang="${l}">${escape(STRINGS[l].langName)}</a></li>`,
          ).join('')}</ul>
        </details>
      </div>
    </header>
    <nav class="tabs">${TABS.map((tb) =>
      tb === tab
        ? `<span aria-current="page">${escape(t.tabs[tb])}</span>`
        : `<a href="${BASE}${pagePath(lang, tb)}">${escape(t.tabs[tb])}</a>`,
    ).join('')}</nav>
    <main>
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
      <p class="note">${escape(t.privacy)}${goatcounter ? ` ${escape(t.analytics)}` : ''}</p>
    </main>
    <footer>
      <a href="${REPO}">${escape(t.footer)}</a> ·
      <a href="https://www.npmjs.com/package/llmmend">npm i llmmend@${escape(version)}</a> ·
      <a href="${BASE}llms.txt">llms.txt</a>
      ${more(t)}
    </footer>
  </body>
</html>
`
}

/** Writes every page into `dir` and returns their paths, for Vite's `build.rollupOptions.input`. */
export function writePages(dir, options) {
  rmSync(dir, { recursive: true, force: true })
  const inputs = {}
  for (const lang of LANGS) {
    for (const tab of TABS) {
      const path = pagePath(lang, tab)
      mkdirSync(`${dir}/${path}`, { recursive: true })
      writeFileSync(`${dir}/${path}index.html`, page(lang, tab, options))
      inputs[`${lang}-${tab}`] = `${dir}/${path}index.html`
    }
  }
  return inputs
}

/**
 * sitemap.xml with every page and its translations, each dated `date` (YYYY-MM-DD, the build
 * date by default): the pages change only when a build deploys them.
 */
export function sitemap({ date = new Date().toISOString().slice(0, 10) } = {}) {
  const entries = LANGS.flatMap((lang) =>
    TABS.map(
      (tab) => `  <url>
    <loc>${url(lang, tab)}</loc>
    <lastmod>${date}</lastmod>
${LANGS.map((l) => `    <xhtml:link rel="alternate" hreflang="${l}" href="${url(l, tab)}" />`).join('\n')}
  </url>`,
    ),
  )
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">
${entries.join('\n')}
</urlset>
`
}
