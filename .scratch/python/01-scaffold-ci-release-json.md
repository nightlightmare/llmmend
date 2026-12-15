# Python port: scaffold, CI, release workflow and llmmend.json

Part of #20. Design: `docs/design/python.md` (Part 1 A–E, K–N; Part 2 §2.1–2.3, §2.9–2.10), ADRs 0004, 0005, 0006, 0007, 0009.

## What to build

**Scaffold (`python/`)**

- `pyproject.toml` as in design §2.1 (name `llmmend`, version `0.1.0`, `requires-python = ">=3.11"`, `dependencies = []`, description, keywords, classifiers 3.11–3.14 and `Typing :: Typed`, URLs, `uv_build>=0.13.10,<0.14`, dev group `coverage[toml]`, `hypothesis`, `mypy`, `pytest`, `ruff`, `pyright[nodejs]`, group `bench`, ruff/mypy/pytest/coverage sections as russkit's with `markers = ["perf"]`), `uv.lock`, `LICENSE` (copy of the root one), `CHANGELOG.md` with an `## Unreleased` section and the independent-versioning note.
- `src/llmmend/__init__.py`: lazy re-exports through `__getattr__` and `__dir__`, `__all__`, `TYPE_CHECKING` imports (ADR 0004). No `__version__`. `py.typed`.
- Shared private modules: `_errors.py` (`LlmmendError`, `LlmmendJsonError(LlmmendError, ValueError)`, `LlmmendHttpError`, `LlmmendErrorCode`), `_text.py` (JavaScript whitespace/digit/word classes, `.` class, `js_trim`, `utf16_len`, `js_round`; ADR 0007), `_wire.py` (`to_wire`; ADR 0006).
- `tests/fixtures.py`: corpus paths (`../test/fixtures`, `../test/sse/__snapshots__`), `snake()` (also `…Async` → `a…`), the call-case runner (`returns` via `to_wire`, `matches`, `throws` with name mapping, `$num`), UTF-16 → code point conversion of expected `at`/`start`/`end` (ADR 0005), and a `run()` helper for coroutines.
- `tests/test_isolation.py`: import isolation per design §2.10 in a fresh interpreter (only the `llmmend` and `llmmend.json` rows apply yet; later slices add theirs), and a test that greps `src/` for bare `\s`, `\d`, `\w`, `\b` and `.` in patterns (ADR 0007).
- `scripts/smoke.sh`: as russkit's, for `llmmend`, plus running the isolation check against the installed wheel.

**`llmmend.json`** (design §2.3): `extract_json`, `aextract_json`, `extract_json_or_raise`, `extract_all_json`, `repair_json`, `parse_partial_json`, `extract_tag`, `extract_all_tags`, `extract_code_blocks`, the `model=` validator protocol (`model_validate`, `validate_python`, callables; `SchemaMismatch`; `async_schema`), `coerce`, error positions and snippets, the incremental partial scan (`PartialScan`, needed by slice 02), all result types. Port file for file from `src/json/`. The parser keeps an explicit stack (no recursion; `max_depth` at 512). Linear `re` scans are allowed in the hot path (design Q36). Offsets are code points.

**Shared expectations** (ADR 0005): move the table-like cases of `test/json/{tags,code-blocks,position,coerce,partial}.test.ts` into `test/fixtures/cases/json-tags.json`, `json-code-blocks.json`, `json-position.json`, `json-coerce.json`, `json-partial.json` (coerce cases use a JSON-describable schema stand-in only where both suites can build it; otherwise they stay per language with a comment), and make the TypeScript tests read them. Add `test/fixtures/README.md` describing the corpus, the case format and both readers.

**CI and release**

- `.github/workflows/python.yml` (design Q82): `check` job on 3.14 (ruff check, ruff format check, mypy, pyright on `tests/typing`, coverage run + report + the 100 % report for `json/_scanner.py`, `uv build`, wheel ≤ 120 kB, `scripts/smoke.sh 3.11` and `3.14`), `test` job on 3.11, 3.12, 3.13, 3.14, 3.14t; path filter `python/**`, `test/fixtures/**`, `test/sse/__snapshots__/**`, `scripts/parity.mjs`, the workflow; `timeout-minutes: 10`; the action versions the TypeScript workflows use.
- `.github/workflows/release-python.yml` per ADR 0009 (tag check, checks, build, size budget, smoke, artifact; `publish` in environment `pypi` with `id-token: write` and `attestations: true`).
- `.github/dependabot.yml`: a `uv` entry for `/python`.
- `scripts/check-i18n.mjs`: check `python/README.md` with `python/docs/README.{zh-CN,ru}.md`, strip `#` comments in `python`/`pycon` blocks, fail on any other `python/README.*`.

**Docs**: `python/README.md` with the switcher, install, the module table (only `llmmend.json` filled; the others listed as "coming in 0.1.0"), the `llmmend.json` reference with `pycon` doctest examples, Python-specific rules (offsets, `model=`, async validators, pyright narrowing note), and its two translations in `python/docs/`. `CLAUDE.md`: mention `python/` under Languages.

## Acceptance criteria

- [ ] `uv sync --locked`, `ruff check`, `ruff format --check`, `mypy` (strict) and `pyright tests/typing` pass.
- [ ] Every `extract-*`, `real-*` and `repair-*` Reply in `test/fixtures/llm-replies/` passes through `extract_json` / `repair_json` with the expected value, issue codes or error; both `extract_json` and `aextract_json` are run.
- [ ] Every case in the new `test/fixtures/cases/json-*.json` passes in both suites; the TypeScript tests read them (`pnpm test` and `pnpm test:webkit` green).
- [ ] Hypothesis tests from design Q75 for `json` (round trip, never raises, partial monotonicity, truncation) and a 10,000-level nesting test (`max_depth`, no `RecursionError`).
- [ ] Typing tests in `tests/typing/`: `model=` inference (Pydantic-like class, `TypeAdapter`-like object, function, async function in `aextract_json`, no model), `if res.ok:` under mypy, `res.ok is True` and `match` under pyright.
- [ ] Perf tests (`-m perf`, excluded from coverage): linear scaling of `extract_json` and `parse_partial_json`.
- [ ] Coverage: branch, ≥ 95 % for the package, 100 % lines and branches for `json/_scanner.py`.
- [ ] Import isolation: `import llmmend` loads no submodule; `import llmmend.json` loads only `_errors` and `_text`, and none of `asyncio`, `email`, `http`, `urllib`, `importlib.metadata`.
- [ ] Wheel ≤ 120 kB (lower the limit to measured + 10 % if far below).
- [ ] `scripts/smoke.sh` passes on 3.11 and 3.14: wheel installed outside the tree, `py.typed` present, README doctests pass.
- [ ] `python/README.md` and both translations; `node scripts/check-i18n.mjs` passes.
- [ ] `python/CHANGELOG.md` `Unreleased` lists `llmmend.json`.
- [ ] No changeset: the npm package does not change (only TypeScript tests and scripts do).
- [ ] `release-python.yml` is valid (`actionlint` clean) but not triggered: no tag is pushed.

## Dependencies

None.

## Needs

- Needs: maintainer — configure the PyPI trusted publisher for `llmmend` (owner `nightlightmare`, repository `llmmend`, workflow `release-python.yml`, environment `pypi`) and create the GitHub environment `pypi`, before the 0.1.0 tag (not before merging this PR).
