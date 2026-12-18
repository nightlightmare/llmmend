# compare

The probes behind the "Compared with other packages" table in the [README](../README.md) (and its
[Chinese](../docs/README.zh-CN.md) and [Russian](../docs/README.ru.md) translations). See
[ADR 0017](../docs/adr/0017-tested-comparison-table.md) for why it exists.

This is a private workspace package (`llmmend-compare`): it is never published, and nothing here
reaches the llmmend package. It pins the exact versions of the packages it compares in
`package.json`.

## Running it

From the repository root:

```bash
pnpm install
pnpm build            # llmmend is probed and measured from its dist
pnpm compare          # prints the table rows, the versions line and the sizes
pnpm compare --check  # fails when README.md disagrees
```

`--check` reads the English README's section and fails on any cell that differs from its probe,
on a "Checked on <date> with <versions>" line whose versions differ from `package.json`, on a size
more than 0.1 kB away from the measured one, and on a footnote that quotes another count than the
probe found. CI runs it in the `compare` job. The translations are not checked against the probes:
`scripts/check-i18n.mjs` keeps their structure in step, and a changed English cell must change in
`docs/README.zh-CN.md` and `docs/README.ru.md` in the same PR.

## Files

- `cells.ts`: one probe per row and package. Each calls the package on fixed inputs (the ones the
  footnotes describe) and returns `Yes`, `No` or `Partly`, with the footnote number it justifies.
  Cells of packages that do not try a row (a JSON parser on SSE rows) are declared in `NOT_TRIED`.
- `sizes.mjs`: bundles one import per package with rolldown, minified, compresses it with brotli
  and reports kB (1,000 bytes) with one decimal. Two imports make a range.
- `check.mjs`: compares the README section with the measurement.
- `index.mjs`: the command line.

## When Dependabot bumps a package

Dependabot updates `package.json` here monthly. The bump fails `pnpm compare --check` when a cell,
a size or the versions line changes. Then run `pnpm compare`, copy the changed cells and sizes
into the three READMEs (translating the words in the cells and footnotes), set the "Checked on"
line to today's date and the new versions in all three, and commit with the bump.

## Adding a package

1. Pin it in `package.json` (an exact version) and run `pnpm install`.
2. Add its name to `PACKAGES` in `cells.ts`, in the README's column order, and to the rows of
   `NOT_TRIED` it does not try.
3. Give it a probe in every other row, and its import(s) in `IMPORTS` in `sizes.mjs`.
4. Add the column, its footnotes and its version to the three READMEs, then run
   `pnpm compare --check`.

## Adding a row

1. Write the probe for every package that tries it: call the package on a fixed input and grade
   the result (`grade()` turns several inputs into `Yes`, `Partly` or `No`). A `Partly` or a `No`
   that needs an explanation gets a footnote number; return the cell without it when the
   footnote's claim no longer holds, so the check fails until the footnote is fixed.
2. Add the row to `TABLE_ROWS` with its README label, under its section.
3. Add the row and its footnotes to the three READMEs and run `pnpm compare --check`.
