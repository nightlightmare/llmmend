# Cross-link the other nightlightmare libraries in the READMEs and the site footer

Design: `docs/design/promo.md` Q32–Q35.

## What to build

**READMEs.** A section between "Contributing" and "License" in `README.md`, `docs/README.zh-CN.md` and `docs/README.ru.md`, and between "Python-specific rules" and "License" in `python/README.md`, `python/docs/README.zh-CN.md` and `python/docs/README.ru.md`. Absolute links only (`check-i18n.mjs` enforces this, since npm and PyPI do not resolve relative ones). llmmend's own line is omitted.

English (`## More from nightlightmare`):

```markdown
- [promisepilot](https://github.com/nightlightmare/promisepilot): retry, limiter, debounce, circuit breaker and fetch, AbortSignal-first, zero dependencies
- [frontstash](https://github.com/nightlightmare/frontstash): typed browser storage, CSV and XLSX export that opens correctly in Excel, downloads
- [russkit](https://github.com/nightlightmare/russkit): Russian requisites, amounts in words, plurals, phones and name declension (TypeScript and Python)
```

Simplified Chinese (`## nightlightmare 的其他库`):

```markdown
- [promisepilot](https://github.com/nightlightmare/promisepilot)：重试、限流、防抖、熔断器和 fetch，以 AbortSignal 为核心，零依赖
- [frontstash](https://github.com/nightlightmare/frontstash)：类型化的浏览器存储，在 Excel 中正确打开的 CSV 和 XLSX 导出，文件下载
- [russkit](https://github.com/nightlightmare/russkit)：俄罗斯企业与银行要素（ИНН、КПП、ОГРН 等）、金额大写、复数形式、电话号码和姓名变格（TypeScript 与 Python）
```

Russian (`## Другие библиотеки nightlightmare`):

```markdown
- [promisepilot](https://github.com/nightlightmare/promisepilot): повторы, лимиты, debounce, circuit breaker и fetch, с AbortSignal в основе, без зависимостей
- [frontstash](https://github.com/nightlightmare/frontstash): типизированное хранилище в браузере, экспорт в CSV и XLSX, который правильно открывается в Excel, скачивание файлов
- [russkit](https://github.com/nightlightmare/russkit): российские реквизиты, суммы прописью, склонение по числам, телефоны и склонение ФИО (TypeScript и Python)
```

For the other repos to copy, llmmend's own line: EN "repair JSON and parse streams from any LLM provider (TypeScript and Python)", ZH "修复 JSON，解析任意 LLM 提供商的流式响应（TypeScript 与 Python）", RU "чинит JSON и разбирает потоки любого LLM-провайдера (TypeScript и Python)". Put them in the PR description, not in this repo's files.

**Site footer.** In `site/pages.mjs`, a second footer line on every generated page: `<nav aria-label="…">` holding `<ul role="list">` with the three links, each with visible text "name: description". Strings go in `site/i18n.mjs` for `en`, `ru`, `zh-CN` (`more.title` as the `aria-label`, `more.promisepilot`, `more.frontstash`, `more.russkit`), with the wording above. Style it in `site/style.css` so it wraps on narrow screens.

**Shipping.** `README.md` is always packed by npm, so the root section rides along with the next npm release (0.7.0). The Python section rides along with PyPI 0.1.0 (#125). No changeset, no version bump of its own.

## Acceptance criteria

- [ ] The six READMEs have the section in the place above; `node scripts/check-i18n.mjs` passes (same heading count and order, absolute links)
- [ ] Every page from `pnpm site:build` (all languages and tabs) has the footer nav with the three links. Checked by a test that renders `writePages` into a temp dir and greps the HTML
- [ ] New `test/site/i18n.test.ts`: every language in `STRINGS` has exactly the same keys as `en` (no such check exists yet)
- [ ] No horizontal scroll at 390 px; the nav is reachable by keyboard and announced as a navigation landmark (checked by hand in WebKit, noted in the PR)
- [ ] `pnpm check:docs`, `pnpm format:check`, `pnpm site:build` green; `pnpm check:publish` unchanged
- [ ] No changeset

## Dependencies

None. Can run in parallel with every other slice. If 08 merges first, its pages get the footer automatically through the shared page shell.
