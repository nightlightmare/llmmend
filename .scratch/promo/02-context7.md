# Add context7.json and a check that keeps it valid

Design: `docs/design/promo.md` Q28–Q31.

## What to build

- `context7.json` at the repo root with exactly the content of design Q29: `$schema`, `projectTitle`, `description`, `folders` (`docs`, `examples`, `python`), `excludeFolders`, `excludeFiles` (this list replaces Context7's defaults, so `CHANGELOG.md` and `LICENSE.md` are listed again), and five `rules`. No `url` or `public_key`: the claim goes through the GitHub App (see Needs).
- `scripts/check-context7.mjs`, appended to `check:docs` in `package.json`. It checks that the file parses; every `folders` entry exists; `projectTitle` ≤ 100 and `description` ≤ 500 characters; at most 50 `rules`, each ≤ 255 characters; every `llmmend/<name>` in a rule is a key of `package.json` `exports`; every `llmmend.<name>` is a package under `python/src/llmmend/`. No network.
- `context7.json` is not in `files`, so it does not ship. No changeset.

## Acceptance criteria

- [ ] `pnpm check:docs` passes, and fails when a test fixture renames a folder, removes an export named in a rule, or exceeds a length limit (`test/scripts/check-context7.test.ts` runs the script against temp copies)
- [ ] `pnpm check:publish` and `npm pack --dry-run` show no `context7.json` in the tarball
- [ ] `pnpm format:check` green

## Dependencies

None.

## Needs

- Needs: maintainer — after merge, on https://context7.com/owners: "Claim library", connect GitHub, then "Add and claim" for `nightlightmare/llmmend` (library ID `/nightlightmare/llmmend`). Check the library page and logs at https://context7.com/nightlightmare/llmmend for rejected rules or a rejected description. If the GitHub App route is not offered, use "Claim" on the library page and commit the modal's `{"url": "https://context7.com/nightlightmare/llmmend", "public_key": "pk_…"}` fields into `context7.json` in a follow-up PR.
