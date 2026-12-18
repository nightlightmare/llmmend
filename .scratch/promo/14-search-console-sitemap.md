# Search Console verification and a dated sitemap

Design: `docs/design/promo.md` Q37, Q42.

## What to build

- `site/public/google<token>.html`, with the exact content Search Console gives for the HTML-file method (Vite copies `site/public/` to `site/dist/` as is, so it is served at `https://nightlightmare.github.io/llmmend/google<token>.html`). Check that `vite.config.mjs` uses `publicDir` relative to the generated root: today `root` is `site/.pages`, so set `publicDir: here('public')` explicitly.
- `sitemap()` in `site/pages.mjs`: `<lastmod>` on every URL, set to the build date (`YYYY-MM-DD`). Articles (slice 09), when present, use their `updated` or `date`.
- A test that `pnpm site:build` output contains the verification file and that every sitemap `<loc>` has a `<lastmod>`.

## Acceptance criteria

- [ ] `test/site/sitemap.test.ts` passes; `pnpm site:build` green
- [ ] After deploy, `https://nightlightmare.github.io/llmmend/google<token>.html` returns the file (checked by the maintainer when verifying)
- [ ] No changeset

## Dependencies

None.

## Needs

- Needs: maintainer — in Google Search Console, add a **URL-prefix** property `https://nightlightmare.github.io/llmmend/`, choose the HTML-file method, and give the implementer the file name and content (not secret). After the deploy, press Verify, then submit `https://nightlightmare.github.io/llmmend/sitemap.xml` under Sitemaps. (A `robots.txt` under `/llmmend/` is not read by crawlers, so the sitemap must be submitted by hand.)
- Needs: maintainer — repository topics: add `gemini` and `structured-output` now (16 total; `ollama`, `llama-cpp`, `vllm` come with slice 12, `python` with slice 16).
