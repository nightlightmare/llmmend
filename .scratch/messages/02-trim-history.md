# llmmend/messages: trimHistory with drop-oldest and keep-system

Part of 0.7.0 (`llmmend/messages`). Design: `docs/design/messages.md` (Q12–Q24, Q31–Q37, spec §2.1, §2.5–§2.8), ADRs 0011 and 0012.

## What to build

`trimHistory(messages, { budget, strategy?, tokenizer?, countTokens?, mediaTokens?, countMessage? })` returning `{ messages, dropped, tokens, oversized? }`, in `src/messages/trim.ts`:

- Pairing calls and results (ids, FIFO for id-less), cut points, turn starts (spec §2.3).
- The algorithm of spec §2.5: whole turns oldest first; then the newest turn's oldest tool exchanges, keeping its opening user message; then the minimal set with `oversized: true`.
- `keep-system` (default) pins every `system` / `developer` message in place; `drop-oldest` pins nothing.
- Same objects back, new arrays, input never mutated; never throws on message contents; `TypeError` / `RangeError` per spec §2.6.
- Types `TrimStrategy`, `TrimHistoryOptions<M>`, `TrimmedHistory<M>`; root re-export.

## Acceptance criteria

- [ ] Unit tests per shape (fixtures in `test/fixtures/messages/`, language-neutral JSON with expected `kept` indexes): parallel tool calls, Anthropic tool results followed by text in the same user message, Gemini calls without ids, Ollama native, Responses `reasoning` + `function_call` + `function_call_output`, AI SDK `tool` messages, an agent loop as one turn, a system prompt over budget under both strategies, a result whose call is missing, a call without a result, empty input, `budget: 0`, `budget: Infinity`.
- [ ] Property tests with `fast-check` (generators for every shape with random tool exchanges, system messages and reasoning items) for all ten invariants of spec §2.7.
- [ ] `test/messages/trim.perf.test.ts`: 2,000 messages, 1 MB of text, under 50 ms on Node.
- [ ] 100 % coverage of `src/messages/**`.
- [ ] `size-limit` entry `llmmend/messages (import { trimHistory })` ≤ 2 kB; full subpath still ≤ 2 kB.
- [ ] Docs, all in English, Chinese, Russian: README section "History that fits the context window" (one example) and API row; `docs/api.md` `### trimHistory` (options table, guarantees, what is never dropped, `oversized`, budget = context window − output − system − tools − margin, the summarize recipe of spec §2.8); `pnpm check:docs` passes; `llms.txt` regenerated.
- [ ] `GLOSSARY.md`: **Message**, **Turn**, **Tool exchange** (English only).
- [ ] Smoke check calls `trimHistory`.
- [ ] Minor changeset.

Depends on 01.
