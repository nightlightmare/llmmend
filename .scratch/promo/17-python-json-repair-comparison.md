# Python: a tested comparison with json-repair

Design: `docs/design/promo.md` Q45; the pattern of ADR 0017.

## What to build

- `python/compare/` (not part of the wheel; excluded from `uv_build`'s package and from `wheel_size.sh`'s scope): a `uv` script project pinning `json-repair` (current release) that probes rows on fixed inputs: finds JSON in prose, code fences and `<think>` blocks; repairs quotes, comments, trailing commas, Python constants; reads truncated JSON; reports what was repaired; validates with a model (`model=` / pydantic); dependencies; import time (`python -X importtime`, median of 5 runs on 3.14). `uv run python/compare/check.py --check` fails when the English table in `python/README.md` disagrees.
- `python/README.md` (+ `python/docs/README.zh-CN.md`, `python/docs/README.ru.md`): a "Compared with json-repair" section before "More from nightlightmare", with the table, a dated versions line and a method paragraph. It is honest about where json-repair is stronger: raw repair breadth and its streaming/file APIs, if the probes show it.
- `python.yml`: a step running the check. `.github/dependabot.yml`: a `uv` entry for `/python/compare`, monthly.

## Acceptance criteria

- [ ] The check passes, and fails when a cell or the version line is edited
- [ ] `node scripts/check-i18n.mjs` passes for the Python READMEs
- [ ] The wheel contains no `compare` file (`python/scripts/wheel_size.sh` and a `zipinfo` listing in the PR)
- [ ] No changeset; the Python README rides along with the next PyPI release

## Dependencies

Depends on #125 (released Python API and README structure) and 07 (the probe pattern to copy).
