# The comparison table is tested against pinned competitor versions

The README's "Compared with other packages" table (and the site page rendered from it, ADR 0015) is backed by probes. `compare/` is a private workspace package that pins each compared package. Every cell has a probe that calls the package on fixed inputs (the ones that justify each footnote) and returns `Yes`, `No`, `Partly` or empty, and the sizes are measured by bundling one import with rolldown, minified and brotli-compressed. `pnpm compare` prints the table. `pnpm compare --check` runs in CI in its own job and fails when the English README's cells, its "Checked on <date> with <versions>" line or a size (±0.1 kB) disagree with the probes. Dependabot bumps `compare/` monthly, so a new competitor release fails CI until someone re-runs the comparison, updates the cells in all three languages and re-dates the line.

The comparison is a public claim about other people's work, and a launch puts it in front of their users. A claim that went stale when a competitor shipped a feature is worse than no claim. The probes make every "No" reproducible by anyone with `pnpm compare`.

None of this reaches the package: `compare/` is outside `files`, and its dependencies are its own.

## Considered Options

- **Re-checking by hand before each launch and changing the date**: rejected. Nothing tells us when a cell becomes false between launches, and the method is not reproducible by readers.
- **Running the probes only on a schedule**: rejected, Dependabot already signals new versions, and a probe run is fast and offline once installed.
- **Checking the translated tables against the probes too**: rejected. Cells are translated words; `check-i18n.mjs` keeps the three files structurally in step, and a changed English cell must change the translations in the same PR (ADR 0003).
