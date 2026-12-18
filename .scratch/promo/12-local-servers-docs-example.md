# Docs and a runnable example for local OpenAI-compatible servers

Design: `docs/design/promo.md` Q23, Q26, Q27, Q42; ADR 0018.

## What to build

- `docs/api.md`, `docs/api.zh-CN.md`, `docs/api.ru.md`: a section "Local models (OpenAI-compatible servers)" under `llmmend/sse`, with a table of Server / default base URL / reasoning field / usage note / recorded: Ollama `http://localhost:11434/v1`; llama.cpp server `http://localhost:8080/v1` (`reasoning_content`, adds `timings`, which is ignored); vLLM `http://localhost:8000/v1` (`reasoning`); LM Studio `http://localhost:1234/v1` (what the recording showed). Each needs `stream_options: { include_usage: true }` for usage. Then one TypeScript example: `streamLlm(await fetch('http://localhost:8080/v1/chat/completions', …))` printing text and reasoning, type-checked by `check-examples.mjs`. Where ADR 0018 says a server is not yet recorded, its row says "from its source; not yet recorded".
- `README.md` (+ zh-CN, ru), section "One stream format for every provider": the supported-list sentence names exactly the servers the evidence allows (Ollama, llama.cpp server, LM Studio, plus vLLM as above) and links the api section. `llms.txt` / `llms-full.txt` regenerated (`node scripts/llms.mjs`).
- `examples/local/` (workspace member `llmmend-example-local`): `src/main.ts`, ~40 lines, Node. It reads `BASE_URL` (default `http://localhost:11434/v1`) and `MODEL` (default `qwen2.5:3b`), streams one reply printing reasoning dimmed and text plainly, then asks for JSON, runs `extractJson` and prints the value and `issues`. `check.ts` runs it against `examples/mock-fetch.ts` fed the recorded `llamacpp/reasoning.sse`, as the other examples do. A row in `examples/README.md` and a "Running one" line for llama.cpp server, LM Studio and vLLM base URLs.
- The README ships with npm: rides along with the next release; no changeset.

## Acceptance criteria

- [ ] `pnpm check:docs` green (headings and code blocks identical across languages, examples type-check, `llms.txt` fresh)
- [ ] `pnpm examples:check` runs the new example against the mock and passes in CI
- [ ] Every server named in the README and api docs as working has a `synthetic: false` fixture in `test/fixtures/sse/<server>/` (a test in `test/docs/claims.test.ts` maps README names to fixture directories and fails on a name without a recording, except where the text says "not yet recorded")
- [ ] No changeset

## Dependencies

Depends on 10 and 11 (the docs state what the recordings showed). The r/LocalLLaMA post is gated on this slice merged (design Q27).

## Needs

- Needs: maintainer — after merge, add the repository topics `ollama` and `llama-cpp`, and `vllm` once vLLM is recorded (Settings → About → Topics; with `gemini`, `structured-output` and later `python` that makes 20).
