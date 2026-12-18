# Test the comparison table: probes against pinned competitors, re-dated

Design: `docs/design/promo.md` Q13–Q15; ADR 0017.

## What to build

- `compare/` workspace package (add `compare` to `pnpm-workspace.yaml`): `package.json` with `"private": true`, `"name": "llmmend-compare"`, `llmmend: workspace:*` and exact pins of the current releases of jsonrepair, partial-json, best-effort-json-parser, eventsource-parser, ai, @langchain/textsplitters (+ `@langchain/core` as its peer). Move the root devDependency pins of `jsonrepair`, `partial-json` and `eventsource-parser` only if the benches (`test/bench/`) can import them from `compare/`. Otherwise leave the root pins alone.
- `compare/cells.ts`: for every row of the README table and every package column, a probe that calls the package on fixed inputs and returns `'Yes' | 'No' | 'Partly' | ''`, plus the footnote number it justifies. The inputs are the ones the footnotes describe: text around a single fence, JSON inside a sentence, a `//` comment, `parsePartialJson`'s report, a split UTF-8 byte in SSE, Markdown with a table at each of 42 chunk sizes, etc. Rows that ask "does the package try" (empty cells) are a declared constant with a comment, not a probe.
- `compare/sizes.mjs`: bundles one import per package with rolldown (already present through tsdown; pin it in `compare/`), minifies it, compresses it with brotli (`node:zlib`) and reports kB with one decimal. llmmend's range is `parseSSE` to `streamText`, ai's `parsePartialJson` to `streamText`, as the README says.
- `compare/index.mjs` behind `pnpm compare` (root script): prints the English table rows, the versions line and the sizes. `pnpm compare --check` parses the English README section (via `scripts/markdown.mjs`, extended only as far as reading one table) and fails on any differing cell, a version that differs from `compare/package.json`, or a size off by more than 0.1 kB.
- Re-run now: update the cells that changed, the sizes and the line "Checked on <today> with <versions>" in `README.md`, `docs/README.zh-CN.md` and `docs/README.ru.md`. Expand that paragraph into a short method: what the probes do, how sizes are measured, `pnpm compare` to reproduce, a link to `https://github.com/nightlightmare/llmmend/tree/main/compare`. Same paragraph structure in all three languages.
- CI: a `compare` job in `ci.yml` (`pnpm install`, `pnpm build`, `pnpm compare --check`).
- `.github/dependabot.yml`: an `npm` entry for `directory: /compare`, `interval: monthly`, grouped. A bump fails `compare --check` until the table is re-run and re-dated in all three languages.
- `compare/README.md` (English): what it is, how to run it, how to add a package or a row.

## Acceptance criteria

- [ ] `pnpm compare --check` passes on the updated README and fails when one cell, the date line's versions or a size is edited (`test/scripts/compare-check.test.ts` on a temp copy)
- [ ] The `compare` job is green in CI; the existing jobs are unaffected (the root install still works with the new workspace member)
- [ ] `node scripts/check-i18n.mjs` passes; the three READMEs carry the same cells and date
- [ ] `npm pack --dry-run` lists no `compare/` file; `pnpm check:publish` and `pnpm size` unchanged
- [ ] The README ships in the npm package: the re-dated table rides along with the next release; no changeset

## Dependencies

None. Can run in parallel with 08, which renders whatever the README section holds; merge order between them does not matter.
