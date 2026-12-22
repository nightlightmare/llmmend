# Articles

Each `site/articles/<slug>.md` becomes a page of the site at
`https://nightlightmare.github.io/llmmend/articles/<slug>/`, an entry on the index
`/llmmend/articles/`, in the Atom feed `/llmmend/articles/feed.xml` and in `sitemap.xml`
(design: `docs/design/promo.md` Q44, ADR 0015). This README is not rendered.

Articles are written in English only (ADR 0003): their pages have no translations and no
`hreflang` alternates.

## Front matter

The file starts with `key: value` lines between two `---` lines. Values may be wrapped in single
or double quotes (needed only to keep leading or trailing spaces); nothing else is parsed, so
there are no lists, nested keys or escapes. Lines starting with `#` are comments.

```markdown
---
title: Repairing JSON from LLM replies without a second request
description: One sentence for search results, link previews and the index.
date: 2027-01-15
updated: 2027-02-01
---

The text, in Markdown.
```

| Field         | Required | Meaning                                                                                   |
| ------------- | -------- | ----------------------------------------------------------------------------------------- |
| `title`       | yes      | The page title, the `<h1>`, the feed entry title.                                         |
| `description` | yes      | The meta description, Open Graph description and feed summary.                            |
| `date`        | yes      | Publication date: `YYYY-MM-DD` (midnight UTC) or an RFC 3339 date-time.                   |
| `updated`     | no       | Last meaningful edit, same format. Sets `article:modified_time` and the feed `<updated>`. |
| `draft`       | no       | `true` keeps the article out of `pnpm site:build`; `pnpm site:dev` still shows it.        |

A missing `title`, `description` or `date`, an unknown field, or a malformed date fails the
build with the file name.

## Slugs

The file name without `.md` is the slug and the last part of the URL: lowercase `a-z`, digits and
single hyphens (`repairing-json-from-llm-replies`). The build rejects anything else. A published
slug is permanent: renaming the file changes the canonical URL and breaks links and feed readers.

## Drafts

`draft: true` articles are built by `pnpm site:dev` only, so you can read them at
`http://localhost:5173/llmmend/articles/<slug>/`. `pnpm site:build` (and the deploy) skips them:
no page, no index entry, no feed entry, no sitemap entry. Remove the line (or set `false`) to
publish.

## The canonical URL

Every article's canonical URL is `https://nightlightmare.github.io/llmmend/articles/<slug>/`. It
is the page's `<link rel="canonical">` and the feed entry's `<id>` and `<link rel="alternate">`.
dev.to's feed import (Settings → Extensions → Publishing to DEV from RSS) takes that link as the
post's `canonical_url`, so a cross-post points search engines back to the site. When posting
somewhere by hand, set its canonical URL to the same address.

Relative links and images in an article are made absolute against the canonical URL, so they
work in the feed too.

## Before the first article

With no published article the site has no index page, no feed and no "Articles" link in the
footer. The first non-draft article adds all three.
