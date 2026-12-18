# Playground: report a broken JSON reply as a prefilled issue

Design: `docs/design/promo.md` Q1, Q2, Q4–Q8, Q12; ADR 0016.

## What to build

- `site/src/report.ts`:
  - `reportUrl(form, fields, { max = 8000 })` builds `https://github.com/nightlightmare/llmmend/issues/new?template=<form>.yml&<id>=<value>…`. It never sets `labels`. If the URL exceeds `max`, it drops `reply`/`stream` and `link`, reports `{ url, omitted: ['reply', 'link'] }`, and the caller copies the input to the clipboard.
  - `secretKinds(text)` returns which of `openai-key` (`sk-`), `anthropic-key` (`sk-ant-`), `aws-key` (`AKIA[0-9A-Z]{16}`), `google-key` (`AIza[0-9A-Za-z_-]{35}`), `github-token` (`ghp_`, `github_pat_`), `private-key` (`-----BEGIN`), `email` occur. Never the matched text.
  - It exports the field ids the forms must have (used by the slice 03 test).
- The JSON tab (`site/src/json.ts`) exposes what the report needs: options as JSON (`pick`, `repair`, `expect`, `schema` when set) and the result as JSON (`ok`, `value` or `error`, `issues`, `schemaIssues`). `version` is the package version `pages.mjs` already embeds. `link` is the share URL when `encodeState` returns one.
- UI in `site/pages.mjs` and `site/src/main.ts`: a text button "Report as a test case" (icon + visible text) in the input pane header, on the JSON tab only (the SSE tab comes in slice 06). It is disabled while the input is empty. It opens a native `<dialog>` (`showModal`; focus goes to the dialog heading; Escape and "Cancel" close it; focus returns to the button). The dialog says what is sent and where, that the issue is **public**, that accepted replies become MIT-licensed fixtures, and to remove anything private; plus a warning line per `secretKinds` result. "Open the issue" calls `window.open(url, '_blank', 'noopener')`. On the fallback, it copies the input first and the status region says so (or that copying failed).
- The privacy sentence (`privacy` in `site/i18n.mjs`) in all three languages: "Everything runs in your browser: what you paste is never sent anywhere, unless you choose to report it as a GitHub issue." Plus the new strings (`report.button`, `report.title`, `report.body`, `report.secrets.<kind>`, `report.open`, `report.cancel`, `report.tooLong`, `report.copyFailed`) in `en`, `ru`, `zh-CN`.
- The report code is imported by the JSON tool module only, so the other tabs' bundles do not grow.

## Acceptance criteria

- [ ] `test/site/report.test.ts`: field encoding round-trips Unicode, newlines and backticks through `URLSearchParams`; a URL never contains `labels=`; the 8,000 cap drops exactly `reply` and `link`; every secret kind is detected and a clean reply gives none; the ids match the forms (shared constant)
- [ ] WebKit test (`pnpm test:webkit`): the dialog opens from the button, Escape closes it and focus returns to the button
- [ ] By hand against `vite preview`, noted in the PR: a short reply opens a prefilled form on github.com; a reply over the cap copies to the clipboard and opens the form without it; no console errors; no horizontal scroll at 390 px
- [ ] `pnpm site:build`, `pnpm lint`, `pnpm typecheck`, `pnpm format:check` green; `pnpm size` unchanged (no `src/` change)
- [ ] No changeset

## Dependencies

Depends on 03 (the form must exist on `main` for the prefill to work).
