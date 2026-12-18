# The comparison table is tested against pinned competitor versions

The README's "Compared with other packages" table (and the site page rendered from it, ADR 0015) is backed by probes. `compare/` is a private workspace package that pins each compared package. Every cell has a probe that calls the package on fixed inputs (the ones that justify each footnote) and returns `Yes`, `No`, `Partly` or empty, and the sizes are measured by bundling one import with rolldown, minified and brotli-compressed. `pnpm compare` prints the table. `pnpm compare --check` runs in CI in its own job and fails when the English README's cells, its "Checked on <date> with <versions>" line or a size (±0.1 kB) disagree with the probes. Dependabot bumps `compare/` monthly, so a new competitor release fails CI until someone re-runs the comparison, updates the cells in all three languages and re-dates the line.

The comparison is a public claim about other people's work, and a launch puts it in front of their users. A claim that went stale when a competitor shipped a feature is worse than no claim. The probes make every "No" reproducible by anyone with `pnpm compare`.

None of this reaches the package: `compare/` is outside `files`, and its dependencies are its own.

## Considered Options

- **Re-checking by hand before each launch and changing the date**: rejected. Nothing tells us when a cell becomes false between launches, and the method is not reproducible by readers.
- **Running the probes only on a schedule**: rejected, Dependabot already signals new versions, and a probe run is fast and offline once installed.
- **Checking the translated tables against the probes too**: rejected. Cells are translated words; `check-i18n.mjs` keeps the three files structurally in step, and a changed English cell must change the translations in the same PR (ADR 0003).

## Implementation notes (2026-12-18)

- **Sizes** are measured the way size-limit measures llmmend's own budgets: rolldown with `minify`, no annotation comments, tree-shaking, then `brotliCompressSync` at its default quality, counting the entry chunk and the chunks it imports statically. `compare/` pins rolldown 1.4.0, the version `@size-limit/rolldown` already uses, rather than tsdown's 1.3.4: pinning tsdown's would make pnpm deduplicate size-limit onto it and change `pnpm size`. Every size has one decimal, in kB of 1,000 bytes (so "31–81 kB" became "4.8–81.3 kB"; ai's `parsePartialJson` now bundles to 4.8 kB).
- **Dependencies** count `dependencies` plus the peer dependencies npm installs with the package (not marked optional), named: `1 + @langchain/core`, and, by the same rule, `3 + zod` for ai, whose `zod` peer is required.
- **Footnotes that quote a number** ("cut a block that fit in 23") are checked too: the probe returns the count and `--check` looks for it in the footnote's text.
- **The check's test** (`test/scripts/compare-check.test.ts`) needs llmmend's `dist`, which the `check` and `test-node` jobs do not build before their tests, so it is skipped without `dist` and the `compare` job runs it after `pnpm build`. Node helpers live in `compare/run.mjs` because the repo has no Node types.
- The benches keep their own root pins of jsonrepair, partial-json and eventsource-parser: Node resolves `test/bench/` imports from the root `node_modules`, not from `compare/`.
