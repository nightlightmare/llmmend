# llmmend/messages: estimateMessageTokens and the subpath

Part of 0.7.0 (`llmmend/messages`). Design: `docs/design/messages.md` (Q3–Q11, Q25–Q30, spec §2.2–§2.4), ADR 0010.

## What to build

A new subpath `llmmend/messages` with its first export, `estimateMessageTokens(message, { tokenizer?, countTokens?, mediaTokens? })`: the estimated tokens one message takes, in the Provider's own shape (Anthropic, OpenAI Chat Completions and compatible APIs incl. Ollama native, OpenAI Responses input items, Gemini `contents`, AI SDK `ModelMessage`).

- `src/messages/shape.ts`: message classes (system, tool result, turn start, glued, other) and the tool call / tool result table of spec §2.3, returning ids or `null` for id-less calls. Exported internally for slice 02.
- `src/messages/count.ts`: the walk of spec §2.4 (text, tool arguments as JSON, metadata keys skipped, media parts as `mediaTokens`), the `OVERHEAD` table with provisional values (3 / 3 per preset) and the media defaults (`o200k` 765, `claude` 1568, `gemini` 1120). Reuses `estimateTokens` from `src/chunk/tokens.ts`.
- `src/messages/index.ts`, `src/index.ts` re-export; types `MessageTokenOptions`.
- Errors per spec §2.6: `TypeError` for a non-object message or an unknown tokenizer; message contents never throw.
- `package.json` `./messages` export, `tsdown.config.ts` entry, `size-limit` entries `llmmend/messages` and `llmmend/messages (import { trimHistory })` (the latter added with slice 02; this PR adds the full-subpath entry at 2 kB), `vitest.webkit.config.ts` include, `vitest.config.ts` 100 % thresholds for `src/messages/**`.
- Smoke checks for `./messages` in `scripts/smoke-checks.mjs` (Node, Bun, Deno, Workers).

## Acceptance criteria

- [ ] Fixtures `test/fixtures/messages/<shape>/*.json`, language-neutral (`{ message, tokenizer, expected }`), one per shape with text, tool calls, tool results, images and reasoning, each with a `source` link to the documented example it follows.
- [ ] Unit tests: every row of the §2.3 table, every media detection rule, metadata keys skipped, `countTokens` and `mediaTokens` honoured, `tokenizer` still picks overhead and media with `countTokens`.
- [ ] A base64 image counts `mediaTokens`, not its bytes (test with a 1 MB data URL).
- [ ] 100 % coverage of `src/messages/**`, enforced in `vitest.config.ts`.
- [ ] `pnpm size` passes: `llmmend/messages` ≤ 2 kB min+brotli.
- [ ] `docs/api.md` section `## llmmend/messages` with `### estimateMessageTokens` (recognised shapes, what is counted, media constants, "provisional overhead" note), README API and Size rows; all in English, Chinese, Russian (ADR 0003); `pnpm check:docs` passes; `llms.txt` / `llms-full.txt` regenerated.
- [ ] `pnpm smoke` and `pnpm smoke:workers` pass.
- [ ] Minor changeset.

Depends on: none.
