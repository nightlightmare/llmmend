# Script: turn an accepted report issue into fixture files

Design: `docs/design/promo.md` Q9, Q10, Q11; ADR 0016.

## What to build

`scripts/fixture-from-issue.mjs <number> [--force]` (maintainer tool, documented in `test/fixtures/README.md` and `CONTRIBUTING.md` when it exists):

- It reads the issue with `gh issue view <n> --json number,title,body,url` and recognises the form by its title prefix (`Broken reply: ` or `Broken stream: `). It splits the body into sections by the form's `### <label>` headings and strips the code fences GitHub adds for `render:` fields. `_No response_` means empty.
- Broken reply: writes `test/fixtures/llm-replies/real-issue-<n>.txt` (the reply, `\n` line endings, no added trailing newline beyond what was submitted), `real-issue-<n>.expected.json` (`{ "value", "issues": [] }` from `expected`, with `options` from `call` when present; the maintainer fills in the `issues` codes after the fix) and `real-issue-<n>.meta.json` (`source`: issue URL, `model`, `version`, `synthetic: false`).
- Broken stream: writes `test/fixtures/sse/contrib/issue-<n>.sse` and `.meta.json` (`source`, `server`, `provider`, `synthetic: false`). Add `contrib` to the fixture directories `test/sse/openai.test.ts` / `auto.test.ts` iterate (by the meta's `provider`, defaulting to auto-detection), so the snapshot and invariant tests pick it up.
- It refuses to overwrite existing files without `--force`, and refuses when the `consent` box is unchecked or the `expected` field is empty (reply form).
- It prints the files written and reminds the maintainer to check for private data and to run `pnpm parity`: `test/fixtures/chunk/estimates.json` covers every `llm-replies/*.txt`, so a new reply makes it stale and `test/chunk/parity.test.ts` fails until it is regenerated.

## Acceptance criteria

- [ ] `test/scripts/fixture-from-issue.test.ts` runs the parser on saved form bodies (`test/scripts/__fixtures__/broken-reply-issue.md`, `broken-stream-issue.md`, including a reply containing backticks and a `### ` line) and checks the files written; the `gh` call is injectable, so tests need no network
- [ ] A `real-issue-*` fixture written by the script is picked up by the TypeScript suite and, through ADR 0005, by `python/tests` without changes to either loader (proven with a sample fixture in the test's temp dir, not committed)
- [ ] `pnpm lint`, `pnpm typecheck`, `pnpm format:check` green; no changeset

## Dependencies

Depends on 03 (the form's headings are the parser's input).
