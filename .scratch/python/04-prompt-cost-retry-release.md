# Python port: llmmend.prompt, llmmend.cost, llmmend.retry and 0.1.0 release prep

Part of #20. Design: `docs/design/python.md` (Part 1 H–J, Q80, Q83–Q88; Part 2 §2.6–2.8, Part 3), ADRs 0006, 0009.

## What to build

**`llmmend.prompt`** (design §2.6, Q62–Q65): `safe_prompt(template, /, **values)` for `str` templates (`string.Formatter().parse`: named fields, attribute and index access, `{{`/`}}`, conversions, format specs; positional fields `ValueError`; missing or unused values `TypeError`) and 3.14 t-strings (recognised by `strings` and `interpolations`; no `values` allowed with them); `trusted`, `Trusted`, `escape_tags`; TypeScript's dedent rule; containers as `json.dumps(indent=2, ensure_ascii=False)`; `None` raises `TypeError` naming the field or expression. t-string tests run only on 3.14 (`pytest.mark.skipif`), and their source lives in a file only compiled on 3.14 so 3.11–3.13 can import the test module.

**`llmmend.cost`** (design §2.7, Q66–Q67): `estimate_cost(usage | None, prices)` with TypeScript's order of operations, `to_usage` for mappings and `model_dump()` objects (`by_alias=True`; Gemini also in snake_case), `Prices`, `PriceSet`, `PriceTier`, `Cost`, re-exported `LlmUsage` from `llmmend/_usage.py` (slice 02).

**`llmmend.retry`** (design §2.8, Q68–Q70): `classify_error` with the recognition order of Q68 (class names in the MRO, no imports; stream `error` events by shape; status from `status`, `status_code`, `code`, `response.status_code`; body from `body`, `details`, `error`, `response.text` when already read; headers from `headers` or `response.headers`), TypeScript's body rules, `retry_after` in seconds (`retry-after-ms`, `retry-after` seconds or HTTP date via a lazy `email.utils` import, Gemini `RetryInfo`), `ErrorClass`, `ErrorKind`. Never raises: every attribute access guarded.

**Shared expectations** (ADR 0005): `test/fixtures/errors/expected.json` (fixture id → kind, moved from `test/retry/classify.test.ts`), `test/fixtures/cases/prompt.json` (escaping and dedent cases whose substitutions are strings, so scalar spelling never matters), `test/fixtures/cases/cost.json` (`estimateCost` and `toUsage`, exact floats), `test/fixtures/cases/retry.json` (stream error events, headers, Gemini details, given as `LlmmendHttpError` inputs or event payloads); the TypeScript tests read them.

**0.1.0 release prep**

- `python/README.md` and both translations complete: `prompt`, `cost` and `retry` sections (with t-string and `str.format` examples, a retry loop with `asyncio.sleep(c.retry_after or backoff)` and a tenacity `retry_if_exception` one-liner), the full module table, "the behaviour of `llmmend` 0.6.0 on npm", measured `python -X importtime` figures for `llmmend.json` and `llmmend.sse` on 3.14, and a parity note linking ADR 0005.
- Root `README.md`, `docs/README.zh-CN.md`, `docs/README.ru.md`: a short Python section (install, one example, link to `python/README.md`); regenerate `llms.txt` and `llms-full.txt`.
- `python/CHANGELOG.md`: turn `Unreleased` into `## 0.1.0`, describing all six modules and noting `0.0.1` only reserved the name (dated by the release PR, see below).
- Confirm the version in `python/pyproject.toml` is `0.1.0` and that `release-python.yml` would accept `py-v0.1.0` (`uv version --short`).

## Acceptance criteria

- [ ] Every error fixture in `test/fixtures/errors/` gets its kind from `test/fixtures/errors/expected.json` in both suites; every case in `test/fixtures/cases/{prompt,cost,retry}.json` passes in both suites (`pnpm test`, `pnpm test:webkit` green).
- [ ] `classify_error` tests with fake exceptions shaped like the Anthropic and OpenAI SDKs (`APIStatusError`, `APIConnectionError`, `APITimeoutError`), `google.genai.errors.APIError`, `httpx.HTTPStatusError` / `ConnectError` / `TimeoutException`, `requests.HTTPError` / `ConnectionError` / `Timeout`, `aiohttp.ClientResponseError` / `ClientConnectionError`, builtin `TimeoutError` and `ConnectionError`, `asyncio.CancelledError`, a `TypeError` (`unknown`), and `ErrorEvent`s from the sse fixtures.
- [ ] Hypothesis: `classify_error` never raises on arbitrary objects, nested dicts and exceptions with hostile properties; no substitution can open or close a tag the template uses; cost parts are non-negative and sum to `total`.
- [ ] Typing tests: `Prices` literals type-check; `safe_prompt` accepts `str` and (on 3.14) `Template`.
- [ ] Coverage: package ≥ 95 % (branch), the three 100 % files still at 100 %.
- [ ] Import isolation (design §2.10): `prompt` loads only `_text`; `cost` only `_usage`; `retry` only `_errors`, and not `email` until a `retry-after` date is parsed; the full-package row passes.
- [ ] Wheel ≤ the budget; the final measured size is recorded in the PR and the limit lowered to measured + 10 % if far below.
- [ ] `scripts/smoke.sh` passes on 3.11 and 3.14 with every README doctest.
- [ ] READMEs (Python trio and root trio) updated; `node scripts/check-i18n.mjs` and `node scripts/llms.mjs --check` pass.
- [ ] No changeset for the npm package unless the root README change should appear in its changelog (docs-only: none).

## Dependencies

Depends on 01 (the `prompt` part can start right after it), 02 (`_usage.py`, `LlmUsage`, `LlmmendHttpError`, the sse error fixtures) and 03 (release prep needs every module merged).

## Needs

- Needs: maintainer — configure the PyPI trusted publisher for `llmmend` on pypi.org (owner `nightlightmare`, repository `llmmend`, workflow `release-python.yml`, environment `pypi`), create the GitHub environment `pypi` (optionally with required reviewers and a `py-v*` tag rule), then, after this PR is merged, date the `0.1.0` changelog section if it was merged undated, tag the merge commit `py-v0.1.0` and push the tag.
- Needs: maintainer — decide whether to add Python 3.15 (released October 2026) to the classifiers and the CI matrix before 0.1.0; the settled scope is 3.11–3.14.
