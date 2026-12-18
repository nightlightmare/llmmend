# Design: `llmmend/messages` (0.7.0)

Status: design pass, 2026-12-15. Every recommended answer below is adopted (pre-approved by the maintainer). The repo has no `docs/spec.md`, so this file is the specification: part 1 is the decision log, part 2 the spec an implementer works from. ADRs: [0010](../adr/0010-messages-in-provider-shapes.md), [0011](../adr/0011-history-cut-rules.md), [0012](../adr/0012-no-summarize-hook.md). Issue drafts: `.scratch/messages/`.

Fixed at the plan level by the maintainer, not reopened here: a new subpath `llmmend/messages` with history trimming only; `trimHistory(messages, { budget, strategy })`; strategies `drop-oldest` and `keep-system`; tokens counted with the existing `chunk` tokenizer presets; no conversion between Provider message formats (the AI SDK and LiteLLM do that). Background: #22 listed `messages` in Stage 3 with conversion and a `summarize-hook` strategy, then deferred it because conversion overlaps the AI SDK and LiteLLM.

Library principles this design is checked against (from the README, `docs/api.md`, ADRs 0001–0003 and the existing modules; there is no `docs/spec.md`): zero dependencies; one subpath per module, every name unique so the root re-exports everything; tree-shakeable; Node 20+, Bun, Deno, browsers and edge runtimes from one build; data in, plain data out, never mutate input; functions that read untrusted data don't throw on odd data (`estimateCost`, `toUsage`, `classifyError`), programmer errors throw built-in errors (`safePrompt`'s `TypeError`); closed unions where adding a member is a minor release (ADR 0002); README and `docs/api.md` in three languages in the same PR (ADR 0003); size limits per subpath in `package.json`.

## Part 1: decision log

### Scope and shape of the API

**Q1. Where does the code live?**
Options: (a) new subpath `llmmend/messages`; (b) inside `llmmend/chunk`, which already owns token counting; (c) a separate package.
Adopted: **(a)**, plus the root re-export like every module.
Rationale: decided at plan level; `chunk` is about text, a message list is a different input, and a subpath keeps `chunk`'s size limit honest.

**Q2. Synchronous or asynchronous?**
Options: (a) synchronous pure function; (b) `async`, to leave room for async counters and a summarize hook.
Adopted: **(a)**.
Rationale: counting is CPU-only (`estimateTokens`, or a user `countTokens` that is synchronous in `chunk` too); an async API would force `await` on every request for no gain, and Q31 drops the only async need.

**Q3. What does the subpath export?**
Options: (a) `trimHistory` only; (b) `trimHistory` and `estimateMessageTokens(message, options)`; (c) also a `splitTurns` helper.
Adopted: **(b)**.
Rationale: the per-message count exists anyway inside `trimHistory`; callers need it to show a context gauge, to decide when to summarize, and to size a summary message (Q31). Turn splitting stays internal until someone asks.

### Message shape

**Q4. Provider-neutral message type, or the Providers' own shapes?**
Options: (a) a neutral `Message` type that callers convert into and out of; (b) accept the shapes each Provider's API takes, as they are, recognised by their fields; (c) a neutral core plus accessor callbacks (`getRole`, `getToolCalls`…).
Adopted: **(b)**, generic over the caller's type: `trimHistory<M extends object>(messages: readonly M[], …)` returns `M[]` holding the same objects. See ADR 0010.
Rationale: (a) is the conversion the maintainer ruled out, and would make every caller convert twice per request; (c) pushes the hard part (which fields mean a tool call) onto every caller. The recognisers are a handful of field checks, the same approach `toUsage` and `classifyError` take.

**Q5. Which shapes are recognised?**
Options: (a) Anthropic, OpenAI Chat Completions, Gemini; (b) those plus OpenAI Responses input items and the AI SDK's `ModelMessage`; (c) also LangChain message classes.
Adopted: **(b)**. Chat Completions recognition also covers OpenAI-compatible APIs (Mistral, OpenRouter, Ollama's `/v1`) and Ollama's native `/api/chat` (tool calls without ids).
Rationale: these are the Providers `llmmend/sse` already reads, and the AI SDK's `ModelMessage` is what most TypeScript apps keep their history in (its own `pruneMessages` strips reasoning and tool parts but has no token budget, so it does not overlap). LangChain messages are class instances with their own trimmer (`trimMessages`); out of scope.

**Q6. How is a message's role read?**
Options: (a) from `role` only; (b) from `role`, plus `type` for Responses items that have no role.
Adopted: **(b)**: `system` and `developer` are system messages; `user` is a user message; `assistant` and `model` are model messages; `tool` and `function` are tool results; a Responses item without `role` is classified by its `type` (Q9). Missing or unknown role: an "other" message, never a turn start, never pinned.
Rationale: OpenAI's `developer` replaced `system` for reasoning models, so both must be pinned by `keep-system`; Gemini says `model`; anything unrecognised must still be counted and kept in order, but never chosen as a place to start the history.

**Q7. What about system prompts that live outside the message list (Anthropic `system`, Gemini `systemInstruction`, Responses `instructions`) and tool definitions?**
Options: (a) a `system` / `reserve` option that `trimHistory` subtracts; (b) the caller subtracts them from `budget`; (c) accept the whole request body.
Adopted: **(b)**. The docs show `budget = contextWindow − maxOutputTokens − estimateTokens(system) − toolTokens − margin`.
Rationale: one number keeps the API minimal and honest about what is being counted; (c) would bring Provider request formats into scope.

**Q8. Can one list mix shapes?**
Options: (a) reject mixed lists; (b) recognise per message, no check.
Adopted: **(b)**, documented as unsupported-but-harmless.
Rationale: per-message recognition costs nothing extra, and detecting "mixed" would need a notion of the list's format that nothing else needs.

**Q9. Which fields mark tool calls, tool results and glued items?**
Options: (a) a fixed per-Provider table; (b) a generic rule over common id field names.
Adopted: **(a)**, spelled out in spec §2.3, small enough to stay a table: Chat `tool_calls[].id`; Anthropic `tool_use.id` / `tool_result.tool_use_id`; Gemini `functionCall` / `functionResponse` (id optional); Responses items whose `type` ends in `_call` / `_call_output` with `call_id`; AI SDK `tool-call` / `tool-result` with `toolCallId`. A Responses `reasoning` item is glued to the item after it.
Rationale: a generic "any `*_id`" rule would misfire on ids of messages, files and responses; the table is explicit and testable per shape.

**Q10. How are calls and results paired when ids are missing (Gemini without `id`, Ollama native)?**
Options: (a) by tool name; (b) first in, first out: a result without id answers the oldest open call without id; (c) treat them as unpaired.
Adopted: **(b)**.
Rationale: both Providers answer calls in order in the next message; names repeat in parallel calls, so (a) is ambiguous; (c) would let a cut separate them.

**Q11. What is a non-object entry, or an object no recogniser knows?**
Options: (a) throw for both; (b) throw `TypeError` for a non-object entry (programmer error), count an unknown object generically and keep it in place.
Adopted: **(b)**: `TypeError('trimHistory: message 3 is not an object')`.
Rationale: an unknown object is data (a new Provider part type); a string or `null` in the list is a bug the caller should see at once, as `safePrompt` does for `undefined`.

### Keeping tool calls with their results

**Q12. Where may the history be cut?**
Options: (a) anywhere between messages; (b) only before a user message that carries no tool result ("turn start"); (c) at "cut points": between messages, except inside a tool exchange, right before a tool result, or right after a glued item.
Adopted: **(c)** for the definition, used with turn starts as in Q16. See ADR 0011.
Rationale: (a) orphans tool results, which every Provider rejects with a 400; (b) alone cannot shorten a long agent loop, which is one turn; (c) is the weakest rule that keeps every Provider's pairing constraints (Anthropic `tool_result` after its `tool_use`, Chat `tool` after `tool_calls`, Gemini function response after its call, Responses `reasoning` followed by its item).

**Q13. A tool call with no result anywhere in the input (the model's last message asked for a tool; or a broken history)?**
Options: (a) it blocks every later cut; (b) it constrains nothing.
Adopted: **(b)**.
Rationale: nothing can be orphaned; with (a) one stray call would freeze the whole history after it.

**Q14. A tool result whose call is not in the input (the input is already broken)?**
Options: (a) throw; (b) drop it; (c) leave it where it is, but never cut right before it.
Adopted: **(c)**.
Rationale: `trimHistory` does not repair input (that is conversion territory), and it must not make things worse by starting the history with a result.

**Q15. May `trimHistory` edit messages: strip old tool outputs, images, reasoning, or truncate a long one?**
Options: (a) yes, as extra strategies; (b) never: messages are kept whole or dropped whole.
Adopted: **(b)**. See ADR 0011.
Rationale: editing needs Provider knowledge (Anthropic thinking signatures, Gemini thought signatures, Responses encrypted reasoning must come back byte-identical), and returning the caller's own objects is what makes the generic `M[]` type honest. The AI SDK's `pruneMessages` and `truncateToTokens` already edit content for those who want it.

### Strategies and the algorithm

**Q16. What is dropped first?**
Options: (a) whole messages, oldest first, at cut points; (b) whole turns oldest first, then, when only the newest turn is left, its oldest tool exchanges while keeping the message that opened it; (c) a best-fit choice of any subset.
Adopted: **(b)**.
Rationale: whole turns keep the dialogue coherent and every Provider happy about the first message; an agent loop is one long turn, and in it the user's request is the one message that must survive while old tool exchanges are the cheapest loss. (c) leaves gaps the model cannot make sense of and is not monotonic.

**Q17. What do the two strategies mean exactly?**
Options: as named, with the system message question open.
Adopted: `keep-system`: every system or developer message is pinned, wherever it is, and keeps its position; everything else follows Q16. `drop-oldest`: no message is pinned; a system message is history like any other and goes when the part of the history it is in goes (a leading system message goes with the first cut).
Rationale: the names say it; pinning mid-history system messages too matches what "keep system" means to a reader and is the same code.

**Q18. Default strategy?**
Options: (a) required; (b) `keep-system`; (c) `drop-oldest`.
Adopted: **(b)**.
Rationale: losing the system prompt silently is the worse surprise; for Anthropic, Gemini and Responses (system outside the list) both strategies behave the same.

**Q19. What is never dropped (the minimal set)?**
Options: (a) nothing: an empty list if nothing fits; (b) pinned system messages, the newest turn's opening user message, and the last segment (the last message together with the tool exchange or glued items it belongs to).
Adopted: **(b)**.
Rationale: a request without the newest user message, or without a last message at all, is useless or invalid on every Provider; the caller gets it back flagged (Q21) and decides.

**Q20. What happens when the system prompt alone exceeds the budget?**
Options: (a) throw; (b) drop the system prompt anyway; (c) truncate it with `truncateToTokens`; (d) return the minimal set and flag the result `oversized`.
Adopted: **(d)**. Under `drop-oldest` the system prompt is not pinned, so it simply goes like any other old message.
Rationale: never throwing on data matches `estimateCost` and `classifyError`; never editing matches Q15; `chunkText` already returns an `oversized` chunk instead of failing. The docs show the fix: `truncateToTokens(system, …)` and trim again.

**Q21. How is "did not fit" reported?**
Options: (a) `fits: boolean`; (b) `oversized?: true`, absent when it fits; (c) `over: number`.
Adopted: **(b)**, plus `tokens` always present.
Rationale: the same word and form as `Chunk['oversized']`; `tokens − budget` gives the excess when needed.

**Q22. Strictly oldest first, or skip a big old turn to keep a smaller older one?**
Options: (a) strictly oldest first: the kept history is a contiguous tail (plus pinned messages and the newest turn's opening message); (b) best fit.
Adopted: **(a)**.
Rationale: predictable, monotonic in `budget` (a larger budget never keeps fewer messages), and the model never sees an old turn without what followed it.

**Q23. Edge cases: empty input, zero budget, infinite budget?**
Adopted: `[]` gives `{ messages: [], dropped: [], tokens: 0 }`. `budget: 0` gives the minimal set, `oversized` unless it is empty. `budget: Infinity` keeps everything. A budget at or above the total keeps everything and drops nothing.
Rationale: each follows from Q19–Q21 without special cases.

**Q24. Invalid options?**
Options: (a) never throw, clamp; (b) throw built-in errors for programmer errors.
Adopted: **(b)**: `messages` not an array → `TypeError`; a non-object entry → `TypeError` (Q11); `budget` not a number, `NaN` or negative → `RangeError('trimHistory: budget must be a number ≥ 0')`; unknown `strategy` or `tokenizer` → `TypeError`. These are plain `TypeError`/`RangeError`, not `LlmmendError`, like `safePrompt`.
Rationale: a `NaN` budget would silently return the minimal set; better to fail where the bug is. Data (message contents) never throws.

### Counting

**Q25. Which counter?**
Options: (a) `estimateTokens` with `tokenizer` presets, `countTokens` override, the same option names as `chunk`; (b) a new counter.
Adopted: **(a)**: `tokenizer?: 'o200k' | 'claude' | 'gemini'` (default `'o200k'`), `countTokens?: (text) => number`.
Rationale: decided at plan level; same names as `chunkText` and `truncateToTokens`. Unlike `chunk`, `tokenizer` still matters with `countTokens`: it picks the per-message overhead and media constants (Q27, Q29). The docs say so.

**Q26. Which parts of a message are counted?**
Options: (a) `JSON.stringify(message)`; (b) a walk over the message: text counted as text, tool arguments and structured tool results as their JSON, metadata and binary payloads skipped, media as a constant.
Adopted: **(b)**, rules in spec §2.4.
Rationale: (a) counts quotes, keys and escapes the model never sees (about 10–20 tokens per message too many) and counts base64 images as megabytes of text.

**Q27. Per-message overhead per preset?**
Options: (a) none; (b) a measured constant per preset for each message, plus one for each tool call and tool result part; (c) a user option.
Adopted: **(b)**, internal constants, measured against the Providers' free counting endpoints by slice 03. Until measured: `o200k` 3 per message (OpenAI's documented `num_tokens_from_messages` framing for current chat models), all other values provisional at 3. No option: `countMessage` (Q30) covers exact needs.
Rationale: overhead is a property of the tokenizer family, not a user setting; 3 tokens × hundreds of messages is real budget.

**Q28. Request-level overhead (reply priming, framing)?**
Options: (a) add it to `tokens`; (b) leave it out and say so.
Adopted: **(b)**.
Rationale: it is a few tokens per request, belongs with the system prompt and tool definitions the caller already subtracts (Q7), and keeping `tokens` = sum of kept messages makes it checkable against `estimateMessageTokens`.

**Q29. How are images, audio and files counted?**
Options: (a) decode image headers for dimensions and apply each Provider's formula; (b) a constant per media part per preset, overridable; (c) zero.
Adopted: **(b)**: `mediaTokens` defaults per preset to a full-size image: `o200k` 765 (a 1024×1024 image at high detail on tile-based models: 85 + 4 × 170), `claude` 1568 (the standard tier's image token cap), `gemini` 1120 (Gemini 3's default image resolution). Option `mediaTokens?: number` replaces it. Audio, video and PDFs count the same constant: the docs say to pass `countMessage` for them.
Rationale: (a) costs header parsers for PNG, JPEG, GIF, WebP, does nothing for URLs and file ids, and each Provider's formula changes per model (OpenAI tiles vs patches, Claude's 28-px patches and two tiers, Gemini's `media_resolution`); (c) under-counts badly. A full-size constant errs high, the safe side for a budget.

**Q30. Exact counts?**
Options: (a) only `countTokens` for text; (b) also `countMessage?: (message: M) => number`, replacing the estimate (overhead included) for every message.
Adopted: **(b)**.
Rationale: lets a caller plug in real counts (a cached `count_tokens` result per message, a known image size) without the library learning each Provider's media rules.

### Return value and hooks

**Q31. A `summarize` hook?**
Options: (a) `summarize: (dropped) => Promise<M>` as a third strategy; (b) no hook: return `dropped`, and document the recipe; (c) a separate `summarizeHistory` helper.
Adopted: **(b)**. See ADR 0012.
Rationale: a hook makes `trimHistory` async and pulls a model call (retries, aborts, errors, cost) into a pure function; `dropped` plus `estimateMessageTokens` is all a caller needs to summarize and insert the summary, and the recipe in the docs shows it in ten lines.

**Q32. Return shape?**
Options: (a) the trimmed array; (b) `{ messages, dropped, tokens, oversized? }`.
Adopted: **(b)**.
Rationale: decided at plan level ("trimmed list plus what was dropped"); `tokens` saves a recount.

**Q33. Identity and order?**
Adopted: `messages` and `dropped` are new arrays of the input's own objects, each in input order; together they hold every input message exactly once. The input array and its messages are never mutated.
Rationale: callers compare by identity (`dropped.includes(m)`) and persist either list as is.

**Q34. `AbortSignal`, cleanup?**
Adopted: none: synchronous, no I/O, no timers, no listeners, no module state.
Rationale: nothing to abort or clean up; stated so nobody adds one "for consistency" with `parseSSE`.

**Q35. Caching counts between calls?**
Options: (a) a `WeakMap` cache per message; (b) none.
Adopted: **(b)**.
Rationale: counts depend on options (a `countTokens` closure), so a correct cache key is awkward; one pass over 1 MB of history takes milliseconds (perf test in slice 02). Callers with exact counters cache in `countMessage`. Amended in slice 02 ([ADR 0013](../adr/0013-trim-timing.md)): trimming itself takes a few milliseconds over 1 MB, but the default `estimateTokens` reads about 4–5 MB/s, so 1 MB of history costs ~0.2 s with the default counter. Still no cache: a long-running agent loop caches in `countMessage` (a `WeakMap` by message), which knows its own options.

### Types and names

**Q36. Type names?**
Adopted: `TrimStrategy = 'drop-oldest' | 'keep-system'`, `MessageTokenOptions`, `TrimHistoryOptions<M>`, `TrimmedHistory<M>`. All unique across the package (root re-export).
Rationale: no `Message` type, because there is no neutral message (Q4), and `SSEMessage` already exists.

**Q37. Is `TrimStrategy` a closed union?**
Adopted: yes; adding a strategy is a minor release (ADR 0002).
Rationale: same rule as every public union.

### Runtimes and size

**Q38. Runtime support?**
Adopted: plain ES2022 with no Web or Node APIs (no `Intl`, no `TextEncoder`): Node 20+, Bun, Deno, browsers, Cloudflare Workers, SSR. A smoke check per runtime as for every subpath.
Rationale: nothing in the job needs a platform API.

**Q39. Size budget?** ("typical import + full subpath" rule: one `size-limit` entry for the import most people write and one for the whole subpath.)
Adopted: `llmmend/messages (import { trimHistory })` ≤ **2 kB** and `llmmend/messages` ≤ **2 kB** min+brotli. Expected ~1.5 kB: `estimateTokens` (~0.7 kB, shared with `chunk`) plus recognition, counting and trimming. The root entry is unchanged.
Rationale: the two entries nearly coincide because `trimHistory` needs the whole counter; both stay to catch a future export that bloats the subpath. 2 kB keeps it under `chunk`. Amended in slice 02 ([ADR 0014](../adr/0014-messages-size-budget.md)): both limits are **2.2 kB**; measured 2.08 kB and 2.13 kB, since `estimateMessageTokens` alone already took ~1.55 kB.

### Tests

**Q40. Test strategy?**
Adopted:

- Unit tests per shape (Anthropic, Chat Completions, Ollama native, Responses, Gemini with and without ids, AI SDK), from documented examples, as JSON fixtures in `test/fixtures/messages/` so the Python port can reuse them.
- Property tests with `fast-check` (already a dev dependency) over generated histories in every shape, for the invariants in spec §2.7.
- A counting accuracy test against recorded exact counts (slice 03).
- A one-off validity check: trimmed histories sent to Anthropic's `count_tokens`, Gemini's `countTokens` and OpenAI's `responses/input_tokens`, which reject orphaned tool results without generating anything (slice 03).
- A `*.perf.test.ts`: 2,000 messages, 1 MB of text, trimmed in under 50 ms on Node besides the text counter (with a cheap `countTokens`); with the default estimator, trimming adds little to `estimateTokens` on the same texts (amended in slice 02, ADR 0013).
  Rationale: the invariants are the product; property tests find the orphan cases hand-written ones miss.
  Amended in slice 03 (`scripts/record-message-counts.mjs`): each endpoint takes only its own shape, so the script converts every trim fixture through a neutral form (role, texts, tool calls, tool results) into Anthropic messages, Gemini `contents` and Responses input items. This is test tooling, not library API (ADR 0010). Reasoning is left out because the fixtures' signatures are made up. The trimmed histories are the fixtures' `kept` sets, which `trim.test.ts` checks against `trimHistory`. Two fixtures have orphans in their input on purpose (`call-without-result`, `result-without-call`), and an endpoint rightly rejects those, so the script skips and logs any history with orphans in it and fails on a 4xx for all the rest. A trimmed history with an orphan its whole history lacks is a cut-rule bug and fails without any API (unit-tested). The overheads are least-squares slopes over N = 1…8 probes, so the request's framing falls into the intercept. A history's exact count takes off a one-word base request with the same tools; a history that ends with the model's message gets that word appended, because some models reject a trailing assistant message as a prefill.

**Q41. Coverage?**
Options: (a) the global thresholds (95/90); (b) 100 % for `src/messages/**`, like the scanner and decoder.
Adopted: **(b)**.
Rationale: a missed branch here is a 400 from a Provider in someone's agent loop.

**Q42. WebKit?**
Adopted: `test/messages/**` joins `vitest.webkit.config.ts`, perf tests excluded as elsewhere.

### Package layout and docs

**Q43. Files?**
Adopted: `src/messages/shape.ts` (recognise role, calls, results, glue, media), `count.ts` (`estimateMessageTokens`, overhead and media constants), `trim.ts` (`trimHistory`), `index.ts`; imports `../chunk/tokens`. Plus the `./messages` export in `package.json`, `tsdown.config.ts` entry, `src/index.ts` re-export, smoke checks in `scripts/smoke-checks.mjs` and the Workers smoke worker.

**Q44. Docs?**
Adopted: README section "History that fits the context window" with one example, the API and Size table rows; `docs/api.md` section `## llmmend/messages` (`trimHistory`, `estimateMessageTokens`, the recognised shapes, the summarize recipe); all in English, Chinese and Russian in the same PR (ADR 0003); `llms.txt` regenerated; `GLOSSARY.md` gains **Message**, **Turn**, **Tool exchange** (English only). No new column in "Compared with other packages": that table is dated and re-checked as a whole.

**Q45. Playground tab?**
Options: (a) none; (b) a "History" tab: paste a message array, set budget, strategy, tokenizer, see kept and dropped messages with their counts.
Adopted: **(b)**, its own slice; strings in three languages in `site/i18n.mjs`.
Rationale: the site has a tab per module (`json`, `sse`, `chunk`, `prompt`, `cost`, `retry`).

**Q46. Release?**
Adopted: minor changesets in each slice's PR; 0.7.0 ships when slices 01–04 are merged. Measured overheads (slice 03) are not a blocker: provisional values ship if the measurement is not done, and the docs say they are provisional.

**Q47. Python port?**
Adopted: nothing in this stage; the fixtures in `test/fixtures/messages/` are language-neutral JSON with expected results so the port (designed in parallel, #20) can reuse them.

## Part 2: specification

### 2.1 API

```ts
import { trimHistory, estimateMessageTokens } from 'llmmend/messages'

type TrimStrategy = 'drop-oldest' | 'keep-system'

interface MessageTokenOptions {
  /** The tokenizer `estimateTokens` imitates, and whose overhead and media constants apply. Default `'o200k'`. */
  tokenizer?: Tokenizer
  /** Counts text exactly; the tokenizer's overhead and media constants still apply. */
  countTokens?: (text: string) => number
  /** Tokens per image, audio or file part. Default per tokenizer: 765, 1568, 1120. */
  mediaTokens?: number
}

interface TrimHistoryOptions<M> extends MessageTokenOptions {
  /** The most tokens the kept messages may take. Required. */
  budget: number
  /** Default `'keep-system'`. */
  strategy?: TrimStrategy
  /** Exact tokens of one message, overhead included; replaces the estimate. */
  countMessage?: (message: M) => number
}

interface TrimmedHistory<M> {
  messages: M[] // kept, in input order
  dropped: M[] // dropped, in input order
  tokens: number // sum of the kept messages' counts
  oversized?: true // the minimal set is over budget; absent otherwise
}

function trimHistory<M extends object>(
  messages: readonly M[],
  options: TrimHistoryOptions<M>,
): TrimmedHistory<M>
function estimateMessageTokens(message: object, options?: MessageTokenOptions): number
```

### 2.2 Message classes

For message `m` (an object; anything else throws `TypeError`):

| Class       | When                                                                                      |
| ----------- | ----------------------------------------------------------------------------------------- |
| system      | `m.role` is `'system'` or `'developer'`                                                   |
| tool result | it holds at least one tool result (§2.3), or `m.role` is `'tool'` or `'function'`         |
| turn start  | `m.role === 'user'` and not a tool result                                                 |
| glued       | `m.type === 'reasoning'` (Responses): cannot be separated from the message after it       |
| other       | anything else (assistant / model messages, unknown objects, Responses items without role) |

### 2.3 Tool calls and results

Calls (id may be `null` where marked):

| Shape            | Call                                                    | Result                                                    |
| ---------------- | ------------------------------------------------------- | --------------------------------------------------------- |
| Chat Completions | `m.tool_calls[i].id` (absent in Ollama native → `null`) | `m.role === 'tool'`: `m.tool_call_id` (absent → `null`)   |
| Anthropic        | `m.content[i]` with `type: 'tool_use'`: `.id`           | `m.content[i]` with `type: 'tool_result'`: `.tool_use_id` |
| Gemini           | `m.parts[i].functionCall`: `.id` (absent → `null`)      | `m.parts[i].functionResponse`: `.id` (absent → `null`)    |
| Responses        | item `m.type` ending in `_call` with string `m.call_id` | item `m.type` ending in `_call_output`: `m.call_id`       |
| AI SDK           | `m.content[i]` with `type: 'tool-call'`: `.toolCallId`  | `m.content[i]` with `type: 'tool-result'`: `.toolCallId`  |

The Chat Completions result applies only to a `role: 'tool'` message that holds no result part: an AI SDK tool message is also `role: 'tool'`, and its results are its `tool-result` parts (amended in slice 01, see ADR 0010).

Server-side tools that return in the same message (Anthropic `server_tool_use`, Responses `web_search_call`, `mcp_call`) are not calls: nothing to pair.

Pairing, in one pass in order: a call with an id opens it; a call with `null` joins a FIFO queue. A result with an id closes the open call with that id; a result with `null` closes the oldest queued call. A result that closes nothing is unmatched. Each closed pair `(c, r)` with `c < r` marks positions `c + 1 … r` as inside an exchange.

**Cut point**: position `i` (0 < i < n; the kept tail is `messages[i…]`) is a cut point iff `i` is not inside an exchange, the first message from `i` on that is not pinned (§2.5) is not a tool result, and `messages[i − 1]` is not glued. Position 0 is always a cut point. Without pinned messages the middle condition is "`messages[i]` is not a tool result"; under `keep-system` it also keeps a pinned system message from hiding a result whose call is missing (Q14), which would otherwise become the first unpinned kept message and break invariant 4 (amended in slice 02, see ADR 0011).

### 2.4 Counting one message

`estimateMessageTokens(m) = OVERHEAD[tokenizer].message + Σ over tool call and result parts OVERHEAD[tokenizer].toolPart + walk(m)`, where `walk(v)`:

- string: `countTokens(v)` (default `estimateTokens(v, { tokenizer })`);
- number, boolean: `countTokens(String(v))`; `null`, `undefined`: 0;
- array: sum of `walk` over elements;
- media part: `mediaTokens`. A part is media when its `type` is `image`, `image_url`, `input_image`, `input_audio`, `file`, `input_file`, the AI SDK's tool-output media parts (`media`, `image-data`, `file-data`, `image-url`, `file-url`), or `document` with a `source` whose `type` is neither `text` nor `content` (those two hold text and are walked); or it has `inlineData` or `fileData`. Ollama's native `images` (a list of base64 strings) counts `mediaTokens` per entry;
- other object: for each own enumerable `[key, value]`: skip metadata keys (`type`, `role`, `id`, keys ending in `_id` or `Id`, `call_id`, `status`, `signature`, `thoughtSignature`, `encrypted_content`, `cache_control`, `providerOptions`, `providerMetadata`, `mimeType`, `media_type`, `mediaType`, `detail`); for tool arguments and structured results (`input`, `args`, `arguments`, `response`, `output` when the value is an object or array) count `countTokens(JSON.stringify(value))`; otherwise `walk(value)`; media parts inside that value count `mediaTokens` and are left out of the JSON (a Responses `function_call_output` may hold `input_image` parts).
- an object already on the current path (a cycle) counts 0; a value `JSON.stringify` rejects (a cycle, a `BigInt`) is walked instead; other types (`bigint`, functions, symbols) count 0. Message contents never throw.

Reasoning text (`thinking`, Responses `summary`, AI SDK `reasoning` text) counts as text. Anthropic drops earlier turns' thinking from the context, so the estimate errs high there; the docs say so.

| Tokenizer | `message` overhead | `toolPart` overhead | `mediaTokens` default |
| --------- | ------------------ | ------------------- | --------------------- |
| `o200k`   | 3                  | 3 (provisional)     | 765                   |
| `claude`  | 3 (provisional)    | 3 (provisional)     | 1568                  |
| `gemini`  | 3 (provisional)    | 3 (provisional)     | 1120                  |

Slice 03 replaces the provisional values with measured ones. With `countMessage`, its value is the whole count for that message.

### 2.5 Trimming

Inputs: `n` messages with counts `t[i]`; pinned set `P` = system messages under `keep-system`, empty under `drop-oldest`; cut points `C`; turn starts that are cut points `T`; `L = max T` (may be undefined); `E = max (C ∩ [0, n − 1])`, the start of the last segment. `cost(K) = Σ t[i] for i ∈ K`.

1. If `n = 0`: return `{ messages: [], dropped: [], tokens: 0 }`.
2. **Whole turns.** For `c` in `{0} ∪ { x ∈ T : x ≤ L }`, ascending: `K = P ∪ [c, n)`. The first with `cost(K) ≤ budget` wins.
3. **Exchanges in the newest turn.** Let `O = {L}` if `L` is defined, else `∅`; lower bound `s = L + 1` if defined, else `0`. For `c` in `{ x ∈ C : s ≤ x ≤ E }`, ascending (a candidate giving the same `K` as one tried in step 2 may be skipped): `K = P ∪ O ∪ [c, n)`. The first with `cost(K) ≤ budget` wins.
4. **Minimal set.** `K = P ∪ O ∪ [E, n)`, `oversized: true`.

Return `messages` = `K` in input order, `dropped` = the rest in input order, `tokens = cost(K)`. Counting is one pass; prefix sums make each step O(n).

### 2.6 Errors

| Condition                                      | Error                                                    |
| ---------------------------------------------- | -------------------------------------------------------- |
| `messages` is not an array                     | `TypeError('trimHistory: messages must be an array')`    |
| an entry is not a non-null object              | `TypeError('trimHistory: message 3 is not an object')`   |
| `budget` is not a number, is `NaN` or negative | `RangeError('trimHistory: budget must be a number ≥ 0')` |
| `strategy` / `tokenizer` not one of the names  | `TypeError('trimHistory: unknown strategy "x"')`         |

`estimateMessageTokens` throws the same `TypeError`s for a non-object message and an unknown tokenizer. Nothing else throws; a throwing `countTokens` or `countMessage` propagates.

### 2.7 Invariants (property tests)

For every generated history `H` in any shape, budget `b ≥ 0` and strategy:

1. `messages` and `dropped` partition `H`: every object exactly once, each list in input order, input unmutated.
2. `tokens = Σ count(m) for m in messages`; `tokens ≤ b` or `oversized`.
3. No orphans: every result in `messages` that has a call in `H` has that call in `messages`; every call in `messages` whose result is in `H` has that result in `messages`; a glued item and the item after it are both kept or both dropped, adjacent in `messages`.
4. The first non-pinned kept message is never a tool result.
5. `keep-system`: every system message of `H` is kept.
6. The last message of a non-empty `H` is kept; the newest turn start is kept.
7. Monotonic: `b1 ≤ b2` ⇒ kept(b1) ⊆ kept(b2).
8. Idempotent: trimming `messages` again with `b` drops nothing.
9. Maximal: if not `oversized` and something was dropped, the next larger candidate `K` (§2.5 order) exceeds `b`.
10. `b ≥ Σ count(H)` ⇒ nothing dropped.

### 2.8 The summarize recipe (docs)

```ts
const { messages, dropped } = trimHistory(history, { budget, tokenizer: 'claude' })
if (dropped.length) {
  const summary = {
    role: 'user',
    content: `Summary of the earlier conversation: ${await summarize(dropped)}`,
  }
  const rest = trimHistory(messages, {
    budget: budget - estimateMessageTokens(summary, { tokenizer: 'claude' }),
    tokenizer: 'claude',
  })
  request.messages = [summary, ...rest.messages]
}
```

Where the summary goes depends on the Provider (a user message, or appended to the system prompt); the docs show the Anthropic form and say so.
