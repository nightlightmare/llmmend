# Python port: llmmend.sse with sync and async twins

Part of #20. Design: `docs/design/python.md` (Part 1 F, Q24, Q49–Q55; Part 2 §2.4), ADRs 0001, 0006, 0008.

## What to build

Port `src/sse/` to `python/src/llmmend/sse/` as a sans-I/O core with thin sync and async loops (ADR 0008):

- `_decoder.py`: incremental UTF-8 (`errors="replace"`), BOM once, CR/LF/CRLF across chunk boundaries; `_parse.py`: the WHATWG event builder; `parse_sse` / `aparse_sse` over iterables of `bytes | str`.
- `_events.py`: `SSEEvent`, the nine event dataclasses, `LlmEvent`, `StopReason`, `ProviderName`, `Provider`, the `ProviderAdapter` protocol.
- `providers/`: `anthropic`, `openai`, `openai-responses`, `gemini`, `auto` (20 undecided events, then `unknown_provider`), `_shared` (`json.loads` rejecting `NaN`/`Infinity`, design Q51).
- `_usage.py` at the package root (`llmmend/_usage.py`): `LlmUsage` and the four Provider conversions from `src/shared/usage.ts`, shared with `llmmend.cost` (slice 04).
- `_sources.py`: sync and async source resolution by shape (iterables; httpx, requests, aiohttp, SDK streaming responses), `LlmmendHttpError` for non-2xx with the body read, `TypeError` for a sync/async mismatch naming the twin, closing pulled iterators per the cleanup rules (design Q49).
- `_stream.py`: `stream_llm` / `astream_llm`, `stream_text` / `astream_text`, `collect_text` / `acollect_text` (with `tools` and `coerce`, sync validators only in the sync twin, `async_schema` otherwise).
- `_tool_calls.py`, `_stream_json.py` (incremental, reusing `llmmend.json`'s partial scan), `_stream_tool_calls.py` and their twins.
- `_serve.py`: `encode_sse`, `serve_sse`, `aserve_sse(keep_alive=...)` (lazy `asyncio`, one pending `anext()` task across ticks), `SSEMessage`, `SSE_HEADERS` (read-only).
- Export `to_wire`, `LlmmendError`, `LlmmendHttpError`, `LlmmendErrorCode` from `llmmend.sse`; add the sse names to the lazy root.

**Shared expectations** (ADR 0005): add `test/fixtures/sse/providers.json` (directory → Provider) and make the TypeScript adapter tests read it; move the table-like cases of `test/sse/{parse,decoder,serve}.test.ts` into `test/fixtures/cases/sse.json` (SSE parsing edge cases, `encodeSSE`-level encoding cases) and make the TypeScript tests read them.

**Docs**: the `llmmend.sse` section of `python/README.md` and both translations: sources table (iterables, httpx, requests, aiohttp, SDK raw streams), `stream_llm` with httpx sync and async, events table, stop reasons (link to `docs/api.md`), `collect_text` and tool calls with Pydantic, `stream_json`, `stream_tool_calls`, custom adapters, serving with FastAPI/Starlette, Flask, Django and aiohttp (upstream opened inside the generator), cancellation and `contextlib.aclosing`, `keep_alive` needing asyncio.

## Acceptance criteria

- [ ] Every `.sse` file in `test/fixtures/sse/*/`, read with its directory's Provider, gives events whose `to_wire` form equals `test/sse/__snapshots__/<dir>/<case>.json`, through both `stream_llm` and `astream_llm`, and keeps the stream invariants (one final `done`, `tool_call_delta` after its start, cumulative usage).
- [ ] `'auto'` gives the same events as the explicit Provider on every fixture.
- [ ] Every case in `test/fixtures/cases/sse.json` passes in both suites; TypeScript reads `providers.json` and `cases/sse.json` (`pnpm test`, `pnpm test:webkit` green).
- [ ] Hypothesis: any split of each fixture's bytes (inside UTF-8 characters and CRLF included) gives the same events, sync and async; `serve_sse` output read back by `parse_sse` gives the items back.
- [ ] Source tests with fake objects shaped like httpx (sync and async), requests, aiohttp and an SDK streaming response: events, `LlmmendHttpError` with status, lower-cased headers and body on non-2xx, `TypeError` on a sync/async mismatch, the source iterator closed on `break` (sync), `aclose()` (async), an exception, and normal end; a response object is never closed.
- [ ] `aserve_sse(keep_alive=0.05)` yields `b":\n\n"` while the source is quiet, does not cancel the source between ticks, and cancels and closes it on `aclose()`; `CancelledError` propagates unchanged everywhere.
- [ ] `stream_json` with one-character text events scales linearly (`-m perf`).
- [ ] Typing tests: narrowing `LlmEvent` by `ev.type ==` and `match` under mypy and pyright; a custom `ProviderAdapter` type-checks.
- [ ] Coverage: package ≥ 95 % (branch); 100 % lines and branches for `sse/_decoder.py`.
- [ ] Import isolation (design §2.10): `import llmmend.sse` loads only `sse`, `json`, `_errors`, `_text`, `_usage` and `_wire`, and not `asyncio`. A loop-free test drives `astream_llm` and `aserve_sse` (without `keep_alive`) over a plain async generator by calling `send(None)` on the coroutines directly, proving they need no event loop (design Q47).
- [ ] Wheel stays within the budget set by slice 01.
- [ ] README section in English, Simplified Chinese and Russian; `node scripts/check-i18n.mjs` passes; doctests pass where examples are offline; network examples have equivalent fake-source tests (`tests/test_readme_shapes.py`).
- [ ] `python/CHANGELOG.md` `Unreleased` lists `llmmend.sse`.
- [ ] No changeset: the npm package does not change.

## Dependencies

Depends on 01.
