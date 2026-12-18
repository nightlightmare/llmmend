# CONTRIBUTING.md and good-first-issue candidates

Design: `docs/design/promo.md` Q39, Q40.

## What to build

- `CONTRIBUTING.md` at the root, English only (ADR 0003): reporting a broken reply or stream (the playground's "Report as a test case" button and the two issue forms; or the forms directly); development setup (`pnpm i`, `pnpm test`, `pnpm test:webkit`, `pnpm site:dev`; Python: `uv sync` and `uv run pytest` in `python/`); the parity rule (fixtures in `test/fixtures/` are read by both suites, ADR 0005); recording fixtures (`fixtures/requests/README.md`); when a change needs a changeset (anything published under `src/`: yes; docs, site, CI, fixtures: no); the languages rule (README and `docs/api.md` change in three languages in the same PR); how issues are triaged (`docs/agents/triage-labels.md`); what makes a good first issue. Link it from the README "Contributing" section in all three languages (absolute URL).
- A list in the PR description, not in the repo, of 3–5 candidate good first issues for the maintainer to file: (1) the playground's JSON Schema subset gains `minItems`/`maxItems` and `pattern` (`site/src/json-schema.ts` + its test); (2) a new `extract-*` fixture for an Issue code with only one case today (the implementer finds which by counting `issues` codes across `*.expected.json`); (3) a playground SSE example for a recorded local stream (once slice 10 lands); (4) a translation review of the playground strings in `site/i18n.mjs` (ru or zh-CN). Each with what to change, where, and how to test.

## Acceptance criteria

- [ ] `CONTRIBUTING.md` exists; every command in it runs as written on a fresh clone (checked by hand, noted in the PR)
- [ ] `pnpm check:docs` green (README link in three languages, absolute)
- [ ] No changeset

## Dependencies

None. If 03 and 05 have not merged yet, describe the current Markdown template and add the forms and `fixture-from-issue.mjs` in those slices' PRs instead.

## Needs

- Needs: maintainer — file the candidate issues and label them `good first issue` (and `help wanted` where fitting); both labels already exist.
