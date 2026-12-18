# Site: Markdown page rendering and the comparison page

Design: `docs/design/promo.md` Q16–Q18; ADR 0015.

## What to build

- Add `marked` as a devDependency (pinned). In `site/pages.mjs`, a `prosePage(lang, slug, { title, description, html, alternates })` built on the existing page shell: header, language menu, footer, canonical URL, `hreflang`, Open Graph and the optional GoatCounter counter with its disclosure sentence. Refactor `page()` so tool pages and prose pages share the shell instead of duplicating it.
- Markdown → HTML with `marked`, with raw HTML in the source escaped (custom `html` renderer). Post-processing for tables: `<caption>`, `scope="col"` on header cells, `scope="row"` on the first cell, section rows ("**JSON**", "**Streams**"…) as `<th colspan=…>`, the table wrapped in `<div class="table-scroll" role="region" aria-label="…" tabindex="0">`. Footnote markers (¹…⁸) link to `#note-N`, and each note links back.
- The comparison page: `compare/` (no tab), from the section "Compared with other packages" of `README.md`, `docs/README.zh-CN.md` and `docs/README.ru.md`, extracted between its `## ` heading and the next one (by heading position, since the headings are translated), written to `/llmmend/compare/`, `/llmmend/ru/compare/`, `/llmmend/zh-CN/compare/`. Above the table, a short introduction (strings in `site/i18n.mjs`, three languages). English title "llmmend vs jsonrepair, partial-json, eventsource-parser, the AI SDK and LangChain splitters" and H1 "llmmend compared with other packages", with translations. JSON-LD `TechArticle` with `dateModified` from the README's "Checked on" date.
- Links: the footer gets "Compare" (all pages, three languages); the README comparison section in all three languages gets one sentence linking to the page in its language (`https://nightlightmare.github.io/llmmend/compare/`, `…/ru/compare/`, `…/zh-CN/compare/`).
- `sitemap.xml` gains the three URLs with their alternates.

## Acceptance criteria

- [ ] `test/site/prose.test.ts`: raw `<script>` in a Markdown source comes out escaped; the table gets caption, scopes and the scroll region; footnote links round-trip; the README section extraction picks the right section in all three languages and fails loudly if a heading count changes
- [ ] `pnpm site:build` produces the three pages, and `sitemap.xml` lists them with `hreflang` alternates
- [ ] By hand in WebKit against `vite preview`, noted in the PR: the table scrolls inside its region at 390 px, keyboard focus reaches the region, footnote links work, no console errors
- [ ] `pnpm check:docs` passes (README link sentence in three languages, absolute links)
- [ ] `pnpm check:publish`, `pnpm size` unchanged; no changeset (the README sentence rides along with the next release)

## Dependencies

None (07 changes the section's content, not its shape). 09 depends on this slice.

## Needs

- Needs: maintainer — after merge, request indexing of `https://nightlightmare.github.io/llmmend/compare/` in Search Console (after slice 14 has verified the property).
