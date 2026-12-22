# Changelog

The Python package `llmmend` is versioned independently of the npm package of the same name (see
[ADR 0009](https://github.com/nightlightmare/llmmend/blob/main/docs/adr/0009-python-release-and-docs.md)).
Each release states which npm version its behaviour matches. This file is written by hand.

## 0.1.1 — 2026-12-23

README only, no code changes: a tested comparison with json-repair, links to the local
OpenAI-compatible servers docs and to the other nightlightmare libraries. Behaviour still matches
`llmmend` 0.6.0 on npm.

## 0.1.0 — 2026-12-18

The first release, with six modules: `json`, `sse`, `chunk`, `prompt`, `cost` and `retry`
(`llmmend/messages` is TypeScript only for now). It has the behaviour of `llmmend` 0.6.0 on npm;
both packages pass the same fixtures (ADR 0005). Version `0.0.1` on PyPI only reserved the name
and contains no code.

### Added

- `llmmend.json`: `extract_json`, `aextract_json`, `extract_json_or_raise`, `extract_all_json`,
  `repair_json`, `parse_partial_json`, `extract_tag`, `extract_all_tags` and
  `extract_code_blocks`, with validation through `model=` (Pydantic models, `TypeAdapter`s or any
  callable), `coerce`, and error positions in code points.
- `llmmend.chunk`: `chunk_text`, `chunk_documents`, `estimate_tokens` and `truncate_to_tokens`,
  with the `o200k`, `claude` and `gemini` presets giving exactly the TypeScript package's
  estimates, Markdown mode with heading paths, and offsets in code points.
- Grapheme clusters from an own implementation of UAX #29 with Unicode 17.0.0 tables, the same
  on every Python version.
- `LlmmendError`, `LlmmendJsonError` and `LlmmendErrorCode`.
- `llmmend.sse`: `stream_llm`, `stream_text`, `collect_text`, `stream_json`, `stream_tool_calls`,
  `parse_sse` and `serve_sse`, each with an async twin (`astream_llm`, …, `aserve_sse` with
  `keep_alive`), over one sans-I/O core; adapters for Anthropic, OpenAI Chat Completions, the
  OpenAI Responses API and Gemini, format detection, and custom adapters. They read iterables of
  bytes or text and httpx, requests, aiohttp and Anthropic / OpenAI SDK raw streaming responses;
  `encode_sse` and `SSE_HEADERS` serve SSE from any framework. The async twins run under any
  event loop.
- `LlmmendHttpError` (code `http_error`) for a response whose status is not 2xx, `LlmUsage`, and
  `to_wire` for the events and results of `llmmend.sse`.
- `llmmend.prompt`: `safe_prompt` for `str.format` templates (named fields, attribute and index
  access, conversions and format specs) and Python 3.14 t-strings, escaping every substitution
  for the tag names the template uses; `trusted`, `Trusted` and `escape_tags`. Containers go in
  as indented JSON, other values as `str(value)`; `None` raises `TypeError`.
- `llmmend.cost`: `estimate_cost` with `Prices`, `PriceSet` and `PriceTier` (`TypedDict`s with
  snake_case keys) and `Cost`, giving TypeScript's numbers to the last bit; `to_usage` for raw
  usage mappings and SDK objects with `model_dump()`, Gemini's in camelCase or snake_case.
- `llmmend.retry`: `classify_error`, `ErrorClass` and `ErrorKind`. Reads `LlmmendHttpError`,
  stream `ErrorEvent`s, the Anthropic, OpenAI and Google Gen AI SDKs' errors, httpx, requests
  and aiohttp errors, `TimeoutError`, `ConnectionError` and `asyncio.CancelledError`, all by
  shape, and never raises; `retry_after` is in seconds.
