# PyPI badge in the READMEs after the Python 0.1.0 release

Design: `docs/design/promo.md` Q41, Q42.

## What to build

- After `llmmend` 0.1.0 is on PyPI: a badge `[![PyPI](https://img.shields.io/pypi/v/llmmend)](https://pypi.org/project/llmmend/)` after the npm badge in `README.md`, `docs/README.zh-CN.md`, `docs/README.ru.md`; and at the top of `python/README.md`, `python/docs/README.zh-CN.md`, `python/docs/README.ru.md` (with a `python` versions badge `img.shields.io/pypi/pyversions/llmmend`).
- The root README rides along with the next npm release, the Python README with the next PyPI release. No changeset.

## Acceptance criteria

- [ ] Badges render on GitHub and show 0.1.0 or later (not 0.0.1)
- [ ] `pnpm check:docs` green (absolute links)
- [ ] No changeset

## Dependencies

Depends on #125 being released (`py-v0.1.0` tag pushed and the release workflow green).

## Needs

- Needs: maintainer — add the repository topic `python` (20 topics with slices 12 and 14).
