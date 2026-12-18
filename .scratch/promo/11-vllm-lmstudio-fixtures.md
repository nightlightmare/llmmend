# vLLM and LM Studio fixtures: synthetic error cases now, recordings by the maintainer

Design: `docs/design/promo.md` Q19–Q21, Q23–Q25; ADR 0018.

## What to build

- `fixtures/requests/vllm/` and `fixtures/requests/lmstudio/`: `text`, `reasoning`, `tool-calls`, `broken-json-*` (as in slice 10; vLLM's tool case needs the server started with `--enable-auto-tool-choice --tool-call-parser <parser>`, so record the flags in the request file's `server` key). `fixtures/requests/lmstudio-responses/`: `text`, `tool-calls` against `/v1/responses` (adapter `openai-responses`).
- Synthetic fixtures, written now from the sources (`synthetic: true`, `source` permalinks at the commit read):
  - `test/fixtures/sse/vllm/error-mid-stream.sse`: one text chunk, then `data: {"error": {"message": "…", "type": "InternalServerError", "param": null, "code": 500}}` (`ErrorResponse`/`ErrorInfo` in `vllm/entrypoints/serve/engine/protocol.py`, emitted by `chat_completion/serving.py`), then `data: [DONE]`.
  - `test/fixtures/sse/vllm/reasoning-usage.sse`: a stream with `delta.reasoning` (the field renamed from `reasoning_content`, per vLLM's reasoning docs), then `delta.content`, a `finish_reason: "stop"` chunk and a final `choices: []` chunk with `usage` including `completion_tokens_details.reasoning_tokens`.
  - LM Studio: none. Its docs do not show the stream, and a guess would not be evidence.
- Tests: add `vllm`, `lmstudio`, `lmstudio-responses` to the fixture lists (`openai.test.ts`, `openai-responses.test.ts`, `auto.test.ts`). A directory with no `.sse` yet is allowed (skipped with a note), so this slice can merge before the recordings.
- When the maintainer's recordings arrive (see Needs), commit them in this slice's PR or a follow-up: `.sse` + `.meta.json` (`synthetic: false`, model, server version in `description`), the replies with `.expected.json`, `pnpm parity`. If a recording does not parse (e.g. LM Studio's reasoning field is neither `reasoning_content` nor `reasoning`), the adapter fix is a separate PR with a **patch** changeset and must pass `pnpm size` unchanged in limits (design Q24).

## Acceptance criteria

- [ ] Synthetic vLLM fixtures pass: `error` event then exactly one `done`; reasoning arrives as `reasoning` events; usage carries `reasoningTokens`
- [ ] `pnpm test`, `pnpm test:webkit`, `pnpm parity --check` green
- [ ] Once recorded: each server has `text`, `reasoning` and `tool-calls` recordings that pass the invariants, and the meta files carry the server version
- [ ] No changeset for fixtures; patch changeset only with an adapter fix

## Dependencies

Depends on 10 (`record-fixture.mjs` base URLs and the `server` key in request files).

## Needs

- Needs: maintainer — record LM Studio: install LM Studio 0.4+ (or `llmster`: `lms daemon up`), `lms get qwen/qwen3-1.7b` and `lms get qwen2.5-3b-instruct`, `lms server start` (port 1234), enable separate reasoning output if LM Studio offers it (note the setting in the meta `description`), then `pnpm record lmstudio` and `pnpm record lmstudio-responses`. Send the files (or push them to the slice branch).
- Needs: maintainer — record vLLM on a machine that runs it (GPU, or vLLM's CPU build): `vllm serve Qwen/Qwen3-1.7B --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser hermes` (port 8000), then `pnpm record vllm`. Until then the docs follow design Q23 ("from its source; not yet recorded").
