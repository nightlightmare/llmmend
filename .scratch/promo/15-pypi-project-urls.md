# PyPI project URLs: Documentation, and Homepage to the site

Design: `docs/design/promo.md` Q41.

## What to build

In `python/pyproject.toml` `[project.urls]`:

```toml
[project.urls]
Homepage = "https://nightlightmare.github.io/llmmend/"
Documentation = "https://github.com/nightlightmare/llmmend/tree/main/python#readme"
Repository = "https://github.com/nightlightmare/llmmend"
Issues = "https://github.com/nightlightmare/llmmend/issues"
Changelog = "https://github.com/nightlightmare/llmmend/blob/main/python/CHANGELOG.md"
```

These are the well-known labels PyPI shows with icons (homepage, documentation, repository/source, issues, changelog). Merge before #125 tags `py-v0.1.0`, so 0.1.0 carries them. No CHANGELOG entry needed (packaging metadata). If #125's PR has not been merged yet, this can instead be a commit on that PR's branch, as the maintainer prefers.

## Acceptance criteria

- [ ] `uv build` in `python/` succeeds, and the built wheel's `METADATA` has five `Project-URL` lines with these labels
- [ ] `python.yml` CI green; `python/scripts/wheel_size.sh` unchanged
- [ ] No npm changeset

## Dependencies

None, but must merge before the `py-v0.1.0` tag (#125).
