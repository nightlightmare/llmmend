# Site: an articles section (pages, index, Atom feed), with no articles

Design: `docs/design/promo.md` Q44; ADR 0015.

## What to build

The hosting for the maintainer's articles. **This slice writes no article text**: the articles are written by the maintainer by hand.

- `site/articles/<slug>.md` with front matter `title`, `description`, `date` (ISO), optional `updated`, optional `draft: true` (built in `site:dev`, skipped in `site:build`). Parse the front matter with a few lines of code (`---` fenced `key: value` lines), no extra dependency.
- Each article renders through `prosePage` (slice 08) to `/llmmend/articles/<slug>/`, in English only (no `hreflang` alternates; `<html lang="en">`), with `og:type=article`, `article:published_time`/`modified_time`, JSON-LD `TechArticle`, the canonical URL, and a "Published <date>" line.
- `/llmmend/articles/`: an index page listing articles, newest first (English, with the footer and header of every page).
- `/llmmend/articles/feed.xml`: Atom 1.0, full content, `<link rel="alternate">` to each canonical URL, so dev.to's feed import sets `canonical_url` back to the site.
- `sitemap.xml` gains the index and each article. The footer links "Articles" once at least one non-draft article exists.
- `site/articles/README.md` (English): front matter fields, slug rules, how drafts work, how the canonical URL is formed. Not rendered.
- A test fixture article lives under `test/site/__fixtures__/`, never in `site/articles/`.

## Acceptance criteria

- [ ] `test/site/articles.test.ts`: front matter parsing (missing `title`/`date` fails the build with the file name), draft filtering, index order, the feed validates as Atom (required elements, RFC 3339 dates, escaped content), canonical URLs
- [ ] `pnpm site:build` with an empty `site/articles/` produces no index link and an empty-but-valid feed, or no feed. Pick one and test it.
- [ ] `pnpm site:build`, `pnpm lint`, `pnpm typecheck`, `pnpm format:check` green; no changeset

## Dependencies

Depends on 08 (`prosePage` and the Markdown step).
