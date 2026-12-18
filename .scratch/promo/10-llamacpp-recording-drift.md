# Record llama.cpp server streams in CI and add them to the drift check

Design: `docs/design/promo.md` Q19–Q22, Q25; ADR 0018.

## What to build

- `fixtures/requests/llamacpp/`: `text.json` (with `stream_options.include_usage`, `expectEvents: ["text", "usage"]`, the same prompt as `ollama/text`), `reasoning.json` (a small reasoning model, e.g. Qwen3 1.7B GGUF; `expectEvents: ["reasoning", "text"]`), `tool-calls.json` (two tools, `parallel_tool_calls: true`; `expectEvents: ["tool_call_start", "tool_call_delta"]`), `broken-json-*.json` (`save: "reply"`) reusing the Ollama prompts that produce broken JSON. Each names the GGUF model it needs (a `server` key: `{ "hf": "<repo>:<quant>", "args": ["--jinja", "--reasoning-format", "deepseek"] }`) so CI can start the right server per case group.
- `scripts/record-fixture.mjs`: a base-URL map for local servers (`LLAMACPP_BASE_URL` → `http://localhost:8080`, `VLLM_BASE_URL` → `http://localhost:8000`, `LMSTUDIO_BASE_URL` → `http://localhost:1234`; Ollama unchanged). A server that does not answer `GET /v1/models` is skipped with a message, like a Provider without a key. `fixtures/requests/README.md` documents it.
- `.github/workflows/record-local.yml` (`workflow_dispatch`, input `suite`, default `llamacpp`): per model group, `docker run -d -p 8080:8080 ghcr.io/ggml-org/llama.cpp:server -hf <model> <args>`, wait for `GET /health` to return 200 (timeout 10 min), `pnpm record llamacpp/<case>`, then upload `test/fixtures/sse/llamacpp/` and `test/fixtures/llm-replies/real-llamacpp-*` as an artifact. Permissions `contents: read`. Pin the image by digest, with a comment naming the tag.
- Commit the recorded files from the artifact: `.sse` + `.meta.json` per case, the replies with hand-written `.expected.json`. Add a synthetic `error-mid-stream.sse` + meta (`synthetic: true`, `source`: the permalink to `format_oai_sse(json {{ "error", res_json }})` in `tools/server/server-context.cpp` at the commit read) with one text chunk, then `data: {"error": {"code": 500, "message": "…", "type": "server_error"}}`, then `data: [DONE]`.
- Tests: add `llamacpp` to the fixture list in `test/sse/openai.test.ts` (snapshots, invariants); `test/sse/auto.test.ts` detects each as `openai`; reasoning arrives as `reasoning` events (`reasoning_content`); usage from the `choices: []` chunk; the error case ends with an `error` event and one `done`. Run `pnpm parity` for the new replies (`chunk/estimates.json` covers `llm-replies/*.txt`).
- Drift: `scripts/drift.mjs` gets `--suite <dir>` and the same base-URL map; `drift.yml` gains a `llamacpp` job (the same `docker run` and health wait, then `pnpm drift --suite llamacpp`). The issue-reporting step is shared, and the title names the suite.
- If a recording does not parse cleanly, stop and open the adapter fix as a separate PR with a patch changeset (design Q24). This slice adds no `src/` change.

## Acceptance criteria

- [ ] `record-local.yml` runs green from the Actions tab and its artifact holds every case (the run URL in the PR)
- [ ] `pnpm test` and `pnpm test:webkit` green with the new fixtures and snapshots; `pnpm parity --check` green
- [ ] `drift.yml` run by `workflow_dispatch` passes for both `ollama` and `llamacpp`, and `force_failure` opens or updates the drift issue naming the suite
- [ ] Python: the fixtures are read by `python/tests` once `llmmend.sse` exists (ADR 0005). Until then no Python change, but the replies' `real-*` cases pass `extract_json` now
- [ ] No changeset (fixtures, scripts and CI only)

## Dependencies

None. 11 and 12 depend on it.
