# Fixture requests

Each `<provider>/<case>.json` describes one real request that `scripts/record-fixture.mjs` sends to record a fixture.

```json
{
  "description": "What this case covers",
  "save": "sse",
  "body": { "model": "...", "stream": true }
}
```

- `body` is sent as-is, except that `{{filler:N}}` inside any string becomes N deterministic words (used to get a prompt long enough to cache).
- `save: "sse"` (default) writes the raw response bytes to `test/fixtures/sse/<provider>/<case>.sse`.
- `save: "reply"` sends a non-streaming request and writes the reply text to `test/fixtures/llm-replies/real-<provider>-<case>.txt` for the `json` corpus; write its `.expected.json` by hand.
- Every recording gets a sidecar `.meta.json` (model, date, `synthetic: false`). Hand-written fixtures set `synthetic: true` and a `source` link.

Cases run in alphabetical order, so `cache-1-write` runs before `cache-2-read`.

## Recording

```sh
# keys in the environment or in .env (git-ignored)
ANTHROPIC_API_KEY=... OPENAI_API_KEY=... OPENROUTER_API_KEY=... GEMINI_API_KEY=... pnpm record
pnpm record --list            # show all cases
pnpm record anthropic         # one provider
pnpm record openai/text       # one case
```

Without an Anthropic key, record the `anthropic` cases through Claude in Amazon Bedrock, which serves the same Messages API and SSE: `ANTHROPIC_VIA=bedrock pnpm record anthropic`. The script takes temporary credentials from the AWS CLI (`aws configure export-credentials`, so `aws login`, SSO or a profile all work), signs with `curl --aws-sigv4`, and marks the fixtures `via: "bedrock"`. `AWS_REGION` defaults to `us-east-1`.

Gemini takes a free Google AI Studio key (`GEMINI_API_KEY`); the free tier does not reproduce implicit caching, so `gemini/cache-read` is synthetic.

The `ollama-responses` cases record Ollama's OpenAI Responses API (`/v1/responses`) for the `'openai-responses'` adapter; what Ollama does not produce (`encrypted_content` as real ciphertext, refusals, `response.incomplete`, built-in tools) is in the synthetic `openai-responses/` fixtures.

Ollama needs no key; it must be running locally with the models named in `ollama/*.json` pulled (`OLLAMA_BASE_URL` overrides `http://localhost:11434`). A provider whose key is missing is skipped.

### Local OpenAI-compatible servers

The `llamacpp`, `vllm` and `lmstudio` cases go to `/v1/chat/completions` of a server on this machine. No key is needed; each base URL can be overridden:

| Directory  | Variable            | Default                 |
| ---------- | ------------------- | ----------------------- |
| `llamacpp` | `LLAMACPP_BASE_URL` | `http://localhost:8080` |
| `vllm`     | `VLLM_BASE_URL`     | `http://localhost:8000` |
| `lmstudio` | `LMSTUDIO_BASE_URL` | `http://localhost:1234` |

A server that does not answer `GET /v1/models` is skipped with a message, like a Provider without a key. The recorded `.meta.json` keeps the request's `server` key.

Each `llamacpp/*.json` names the GGUF model it needs in a `server` key, `{ "hf": "<repo>:<quant>", "args": [...] }`; the arguments go to `llama-server` after `-hf`. Cases with the same `server` form a model group. `scripts/local-server.mjs` starts `ghcr.io/ggml-org/llama.cpp:server` in Docker once per group, waits for `GET /health`, runs a command with the group's cases, and stops the container:

```sh
node scripts/local-server.mjs llamacpp -- pnpm record   # LLAMACPP_CACHE=<dir> keeps the models between runs
```

`.github/workflows/record-local.yml` does the same in Actions (run it from the Actions tab, input `suite`) with the image pinned by digest, and uploads `test/fixtures/sse/llamacpp/` and `test/fixtures/llm-replies/real-llamacpp-*` as an artifact. Review the files and commit them; write the `.expected.json` of each reply by hand. `llamacpp/error-mid-stream` is synthetic: llama.cpp sends an error mid-stream only when decoding fails, so the fixture is written from the server's source.

Recording costs a few cents per run. Re-record a case when a Provider changes its format, and review the diff of the `.sse` file before committing.

## Drift check

`pnpm drift` (weekly in CI, `.github/workflows/drift.yml`) sends every streaming `ollama/*` and `ollama-responses/*` case to a local Ollama again and compares the fresh stream with the recorded fixture. A case may set `expectEvents`, the LLM event types its stream must contain. The check fails when:

- the stream breaks an invariant (one final `done`, tool call deltas after their start), stops with `error` or `unknown`, or has an `other` event;
- an event type from `expectEvents` is missing;
- a chunk carries a JSON field the recorded fixture does not have, a hint that the format grew.

`pnpm drift --suite llamacpp` replays the `llamacpp` cases instead (`--suite` can repeat; the base URLs are those of the table above). The workflow runs it through `scripts/local-server.mjs` with `--append`, so each model group adds its part to one report, against the latest `llama.cpp:server` image rather than the pinned one.

It writes `drift-report.md` and exits non-zero; the workflow then opens an issue labelled `drift` titled after the suite (`Provider format drift: llamacpp`), or comments on the open one. Cloud Providers are not called from CI: before each release, re-record the Anthropic cases by hand and review the diff.
