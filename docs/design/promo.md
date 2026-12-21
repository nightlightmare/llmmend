# Design: repo-side preparation for promoting llmmend

Status: design pass, 2026-12-18. Every recommended answer below is adopted (pre-approved by the maintainer) unless the entry says it was replaced to keep a library principle. ADRs: [0015](../adr/0015-site-markdown-pages.md), [0016](../adr/0016-corpus-contributions-through-issue-forms.md), [0017](../adr/0017-tested-comparison-table.md), [0018](../adr/0018-compatibility-claims-need-recordings.md). Issue drafts: `.scratch/promo/`.

Input: the portfolio research `docs/research/promotion.md` in `nightlightmare/packages-portfolio` (2026-12-15), sections 0, 1.10–1.13, 3 and 5. This pass covers the repo side only: code, docs, the site, CI and generated files. Launch posts, articles, Show HN/Reddit/Habr texts and awesome-list PR texts are written by the maintainer by hand (Habr bans AI-written posts, awesome-typescript blocks AI PRs, Show HN rejects generated one-offs), so no slice drafts or plans them. Where the site _hosts_ an article, the slice builds the page shell; the text is the maintainer's. The Python 0.1.0 release is #125 and is not duplicated here.

Library principles this design is checked against (the repo has no `docs/spec.md`; they come from the README, `docs/api.md` and ADRs 0001–0014): zero runtime dependencies; one subpath per module; Node 20+, Bun, Deno, browsers and edge runtimes from one build; size limits per subpath in `package.json`; the published package is `dist`, `llms.txt` and `llms-full.txt` only (`files`); README and `docs/api.md` in three languages, everything else in English (ADR 0003, ADR 0009 for `python/`); the TypeScript and Python suites pass the same fixtures (ADR 0005); closed unions where adding a member is a minor release (ADR 0002).

Facts looked up for this pass (2026-12-18):

- **GitHub issue URLs** ([docs](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/creating-an-issue#creating-an-issue-from-a-url-query)): `title`, `body`, `labels`, `assignees`, `milestone`, `projects`, `template`. "You must have the proper permissions for any action to use the equivalent query parameter", otherwise the URL returns 404, so `labels` breaks the link for outside contributors. "If you create a URL that exceeds the server limit, the URL will return a `414 URI Too Long`"; no number is documented. Issue forms: "you can also use URL query parameters to fill custom text fields that you have defined in issue form templates", keyed by the field's `id`. How `body` combines with `template` is not documented.
- **Context7** ([claiming](https://context7.com/docs/howto/claiming-libraries), [library owners](https://context7.com/docs/library-owners)): two ways to claim. (A) on `context7.com/owners`, "Add and claim" through the Context7 GitHub App, no file needed; (B) a `context7.json` at the repo root on the default branch holding the modal's generated `url` and `public_key`. The same file configures parsing: `$schema`, `projectTitle` (≤ 100 chars), `description` (≤ 500), `branch`, `folders`, `excludeFolders`, `excludeFiles` (file names, not paths; setting it replaces the defaults), `includeExtensions`, `rules` (all rejected if one is), `previousVersions`. Titles, descriptions and rules are reviewed and promotional text is rejected.
- **vLLM** (source on `main`, 2026-12-18): stream chunks are `data: {json}`, the stream always ends with `data: [DONE]` (`vllm/entrypoints/openai/chat_completion/serving.py`); a mid-stream error is `data: {"error": {"message", "type", "param", "code"}}` (`ErrorResponse` in `vllm/entrypoints/serve/engine/protocol.py`), then `[DONE]`; usage comes in a final chunk with `choices: []` when `stream_options.include_usage` is set (or per chunk with `continuous_usage_stats`); reasoning is `delta.reasoning`, renamed from `reasoning_content` ([docs](https://docs.vllm.ai/en/latest/features/reasoning_outputs.html)). The streamed tool-call delta shape is not documented.
- **llama.cpp server** (source on `master`, `tools/server/`): chunks via `format_oai_sse`, a final chunk with `finish_reason` and an empty `delta`, then with `include_usage` a chunk with `choices: []` and `usage`; `timings` is added to the last chunk (a non-standard field); a mid-stream error is `data: {"error": {...}}`; the stream ends with `data: [DONE]`. Reasoning is `reasoning_content` under `--reasoning-format` (default `auto`). Tool calls use the chat template (`--jinja`, now on by default); `parallel_tool_calls` is off by default.
- **LM Studio** ([OpenAI compatibility docs](https://lmstudio.ai/docs/developer/openai-compat)): base URL `http://localhost:1234/v1`; streamed tool calls follow OpenAI's delta shape (`index`, `id`, `function.name`, then argument fragments). The reasoning field, `stream_options`, usage in streams and the mid-stream error shape are **not documented**. It also serves `/v1/responses`. It runs headless on Linux (`llmster`, `lms daemon up`), installed by `curl … | bash`.
- **Ollama**: already recorded (`test/fixtures/sse/ollama/`, `ollama-responses/`) and replayed weekly by `drift.yml`.
- **The llmmend adapter** (`src/sse/providers/openai.ts`) reads both `reasoning_content` and `reasoning`, `usage` on a chunk without `choices`, `{"error": {...}}` as an `error` event, and `[DONE]`. Based on the sources above, vLLM and llama.cpp should parse without code changes. LM Studio is unknown until recorded.
- **Existing site**: Vite multi-page site in `site/`, pages generated by `site/pages.mjs` in `en`, `ru`, `zh-CN`, deployed by `pages.yml`; `sitemap.xml`, `llms.txt`, `llms-full.txt` copied in. A cookie-free GoatCounter counter is enabled through the `GOATCOUNTER` repository variable (set to `llmmend` since 2026-10-25, decision 7 of #23) and disclosed on the page.
- **Repo settings**: homepage `https://nightlightmare.github.io/llmmend/`, 14 topics (`anthropic, chunking, json, json-repair, llm, openai, partial-json, rag, server-sent-events, sse, standard-schema, streaming, text-splitter, zod`). Labels include `good first issue`, `help wanted`, `drift` and the five triage labels. No `CONTRIBUTING.md`.

---

## A. Playground: a broken reply becomes a corpus case (scope item 1)

**Q1. What does the action do: download a fixture, open a PR, or open an issue?**
Options: (a) a "Report this reply" button that opens a prefilled GitHub issue; (b) download a `.txt` + `.expected.json` pair the user commits in a PR; (c) a backend or GitHub App that opens the issue or PR for the user.
Adopted: **(a)**, plus a maintainer script that turns an accepted issue into fixture files (Q9). See ADR 0016.
Rationale: an issue needs only a GitHub account; a PR asks a stranger to fork and learn the fixture layout; a backend breaks "everything runs in your browser" and needs a token.

**Q2. Which tabs get it?**
Options: (a) JSON only; (b) JSON and SSE; (c) every tab.
Adopted: **(b)**, in two slices: JSON first, SSE second.
Rationale: the corpus is `test/fixtures/llm-replies/` (JSON) and `test/fixtures/sse/` (streams). A stream from a local server that fails to parse is exactly the evidence section 3's r/LocalLLaMA angle needs. Chunks, prompt, cost, errors and history have no "broken input" corpus.

**Q3. Plain issue template (`.md`) or issue form (`.yml`)?**
Options: (a) keep `broken-reply.md` and pass `template=broken-reply.md&body=…`; (b) pass only `title` and `body`, no template; (c) convert to an issue form `broken-reply.yml` whose fields have `id`s and prefill them by query parameters.
Adopted: **(c)**.
Rationale: field prefill by `id` is documented, and so is the form's own `labels` (applied for anyone, unlike the `labels` query parameter, which turns the link into a 404 for users without triage rights). How `body` combines with `template` is undocumented, so (a) is a guess. A form with `render: text` also wraps the reply in a code block itself, so a reply that contains backticks cannot break out of the fence.

**Q4. Which fields, and which are prefilled?**
Adopted: the form `broken-reply.yml` (title `Broken reply: `, labels `needs-triage`) with:

- `reply` (textarea, `render: text`, required): the input, prefilled;
- `call` (textarea, `render: json`): the options as JSON (`pick`, `repair`, `expect`, and `schema` when set), prefilled;
- `actual` (textarea, `render: json`): what llmmend returned (`ok`, `value` or `error`, `issues`), prefilled;
- `expected` (textarea, `render: json`, required): left empty, the reporter's job;
- `model` (input): empty, with a placeholder (`qwen2.5:3b, gpt-5-mini, claude-opus-5-5`);
- `version` (input): prefilled with the package version the site was built from;
- `link` (input): the playground share link when it fits (Q5), else empty;
- `consent` (checkboxes, required): "I removed anything private, and the reply may be added to the public test fixtures under the MIT license."
  The README "Contributing" link changes from `template=broken-reply.md` to `template=broken-reply.yml` in all three languages.
  Rationale: the fields of today's Markdown template, with the parts the page knows filled in and the parts only the reporter knows left empty.

**Q5. Size limit, and what happens above it?**
Options: (a) no limit; (b) a cap on the whole URL, above it open the form without the reply and copy the reply to the clipboard; (c) a cap and refuse.
Adopted: **(b)**: the whole issue URL is capped at **8,000 characters** after encoding. Above it, the page copies the reply to the clipboard, opens the form with every field except `reply` (and `link`, which would be too long anyway) prefilled, and the status line says "Too long for a link: the reply is in your clipboard, paste it into the form". If the clipboard is refused, the page says so and the user copies from the input.
Rationale: GitHub documents a 414 but no number; 8,000 matches the share links' existing `MAX_HASH` (8,192) and stays under the 8 KiB request-line limits common in front-end proxies. Replies that break JSON extraction are usually short, so the fallback is rare and never loses the report.

**Q6. Privacy: how is the user warned that the text becomes public?**
Options: (a) a note under the button; (b) a confirmation dialog before leaving the page; (c) (b) plus a check for obvious secrets.
Adopted: **(c)**. The button opens a native `<dialog>` (focus moves into it, Escape closes it, focus returns to the button) saying: the reply and the result will be sent to GitHub and become a **public** issue; accepted replies become test fixtures in the public repo under MIT; remove keys, names, emails and anything private first. "Open the issue" and "Cancel" buttons. If the input matches simple secret patterns (`sk-`, `sk-ant-`, `AKIA`, `AIza`, `ghp_`/`github_pat_`, `-----BEGIN`, an e-mail address), the dialog adds a warning naming the kind of match (never the match itself). It does not block.
Rationale: the page promises "what you paste is never sent anywhere". This action is the one exception, so the user must confirm it explicitly. The pattern check is a few regexes on input the page already holds, and nothing is sent anywhere.

**Q7. Does the privacy sentence on the page change?**
Adopted: yes, in all three languages: "Everything runs in your browser: what you paste is never sent anywhere, unless you choose to report it as a GitHub issue."
Rationale: the sentence must stay true.

**Q8. How does the button look and behave (accessibility)?**
Adopted: a text button "Report as a test case" next to Share in the input pane's header (icon plus visible text, since it is a consequential action). It is disabled while the input is empty. It opens the dialog (Q6), and "Open the issue" opens `github.com` in a new tab (`window.open` with `noopener`). Status goes to the existing `role="status"` region, and every string comes from `site/i18n.mjs` in `en`, `ru`, `zh-CN`. The issue form itself is English (GitHub content is English only, ADR 0003).
Rationale: the same pattern as Share, which is already keyboard-usable and announced.

**Q9. How does an accepted issue become a fixture ("save as test case")?**
Options: (a) by hand; (b) `scripts/fixture-from-issue.mjs <number>` reads the issue through `gh issue view --json body`, parses the form's sections, and writes `test/fixtures/llm-replies/real-issue-<number>.txt`, `.expected.json` (from `expected` and `call`'s options) and `.meta.json` (`source`: the issue URL, `model`, `synthetic: false`); (c) a workflow that opens the PR when a label is added.
Adopted: **(b)**. The maintainer reviews the expectation and commits it with the fix.
Rationale: the `real-*` prefix already routes a reply through `extractJson` in both suites (ADR 0005), so no suite changes. A workflow would need write tokens, and the content still needs a human to check privacy and the expected value. The issue form puts each field under a `### <label>` heading, so parsing is stable.

**Q10. Line endings and exact bytes?**
Adopted: the fixture holds the reply as GitHub stores it (form text normalised to `\n`), and `meta.json` records `"lineEndings": "as submitted"` only when the reporter says CRLF matters. CRLF cases stay hand-written (`extract-fence-crlf`).
Rationale: browsers normalise textarea newlines on submit; pretending otherwise would make fixtures lie.

**Q11. SSE tab: same mechanism?**
Adopted: yes. A second form `broken-stream.yml` (title `Broken stream: `, labels `needs-triage`) with fields `stream` (`render: text`), `server` (dropdown: Anthropic, OpenAI, OpenAI Responses, Gemini, OpenRouter, Ollama, vLLM, llama.cpp server, LM Studio, Other), `provider` (the option chosen), `actual` (stop reason, the event-type counts and the first `error`/`other` event), `expected`, `version`, `link`, `consent`. The dialog adds: "A stream can contain your prompt's echo, ids and tool arguments." `fixture-from-issue.mjs` writes `test/fixtures/sse/contrib/issue-<number>.sse` + `.meta.json`, which the openai/auto tests and their snapshots pick up.
Rationale: the same flow. A separate form keeps each one's fields meaningful.

**Q12. Tests?**
Adopted: unit tests in `test/site/report.test.ts` for the URL builder (field encoding, Unicode, the 8,000 cap and the fallback, no `labels` parameter ever, the secret patterns), and in the WebKit run (`vitest.webkit.config.ts`) that the dialog opens, traps focus and closes on Escape; `scripts/fixture-from-issue.mjs` tested against a saved form body (`test/scripts/`); the issue forms validated by loading them as YAML in a test (required keys, every `id` the page uses exists). After merge, the maintainer opens one prefilled link on github.com to confirm the prefill.
Rationale: everything except GitHub's rendering runs offline.

## B. Comparison page (scope item 2)

**Q13. What is the source of truth for the comparison?**
Options: (a) the README section "Compared with other packages" in each language, and the page renders it; (b) a data file (`site/compare.mjs`) from which both the README tables and the page are generated; (c) a separate hand-written page.
Adopted: **(a)**.
Rationale: the README is already translated and checked by `check-i18n.mjs`; (b) adds a generator for three READMEs; (c) drifts. The page adds the method and context, not other claims.

**Q14. How is the table kept true, re-dated and reproducible?**
Options: (a) re-check by hand before launch and change the date; (b) a `compare/` workspace package with the competitors pinned, a probe per cell, and a check that the README cells, versions and sizes match the probes; (c) the same, run only on a schedule.
Adopted: **(b)**, see ADR 0017. `compare/package.json` (private, `"name": "llmmend-compare"`) pins jsonrepair, partial-json, best-effort-json-parser, eventsource-parser, ai, @langchain/textsplitters (+ its peer `@langchain/core`). `compare/cells.ts` has one probe per row and package that returns `Yes`/`No`/`Partly`/empty from real calls on fixed inputs (the inputs that justify each footnote). `compare/sizes.mjs` bundles one import per package with rolldown (minified, brotli). `pnpm compare` prints the table, and `pnpm compare --check` fails if the English README's cells, its "Checked on … with <versions>" line or a size (±0.1 kB) disagree. CI runs `--check` in its own job. Dependabot gets a monthly `compare/` entry, so a new competitor version fails CI until the table is re-run and re-dated.
Rationale: research §1.10 asks for "a real benchmark", "dated, reproducible". Without probes, the next version of a competitor silently falsifies a "No". The table is checked in English only, and `check-i18n.mjs` keeps the translations' tables and code in step structurally. Translated cells are words, so a changed cell is a visible diff a reviewer must carry into ru and zh-CN in the same PR (ADR 0003).

**Q15. Does the method text live on the page only or in the README?**
Options: (a) a "Method" paragraph in the README comparison section (all three languages) that the page also shows; (b) an English-only `docs/comparison.md`.
Adopted: **(a)**: the existing "Checked on …" paragraph grows into a short method (what each row's probe does, how sizes are measured, `pnpm compare` to reproduce, a link to `compare/`).
Rationale: a `docs/comparison.md` would be English-only on a page served in three languages; the README is the translated doc (ADR 0003).

**Q16. Where is the page, and what is it titled?**
Adopted: `/llmmend/compare/`, `/llmmend/ru/compare/`, `/llmmend/zh-CN/compare/`, generated by `pages.mjs` like the tool pages (canonical, `hreflang`, Open Graph, sitemap). English title: "llmmend vs jsonrepair, partial-json, eventsource-parser, the AI SDK and LangChain splitters", H1 "llmmend compared with other packages". It is linked from the footer and from the README section ("also on the site"). It is not a tab: tabs are tools.
Rationale: research §1.10 says to title the page for the search query. The URL scheme matches the existing pages.

**Q17. How is Markdown turned into HTML on the site?**
Options: (a) a Markdown renderer as a devDependency of the site build (`marked`); (b) extend `scripts/markdown.mjs` to tables, inline code, links and footnote lists; (c) move the site to an SSG (Astro, VitePress).
Adopted: **(a)**, see ADR 0015. `marked` (zero dependencies of its own) runs at build time in `pages.mjs`, and only its output HTML ships. Raw HTML in the source is escaped (the sources are ours, but the README is edited by PRs).
Rationale: (b) means maintaining a Markdown parser for two pages; (c) rewrites a working site with seven tools and a share format. A devDependency does not touch the zero-dependency rule, which is about the published package.

**Q18. Accessibility of the table page?**
Adopted: the table gets a `<caption>`, `scope="col"`/`scope="row"` headers, and footnote markers become links to the footnotes and back. It is wrapped in a focusable, labelled scroll container (`tabindex="0"`, `role="region"`, `aria-label`) so it scrolls horizontally at 390 px without the page scrolling. The section rows ("JSON", "Streams") become `<th colspan>` rows.
Rationale: an eight-column table is unusable on a phone or by a screen reader without these.

## C. OpenAI-compatible local servers (scope item 3)

**Q19. Which servers, and through which endpoint?**
Adopted: Ollama (done), llama.cpp `llama-server`, vLLM and LM Studio, each through `/v1/chat/completions` with `stream: true` and `stream_options: { include_usage: true }`. Plus LM Studio's `/v1/responses` with the `openai-responses` adapter, since Ollama's is already covered.
Rationale: the four servers section 3 and the README name; Chat Completions is what r/LocalLLaMA users point clients at.

**Q20. Fixtures from the docs or recorded?**
Options: (a) synthetic fixtures written from the docs and sources; (b) recorded from real servers; (c) recorded where we can, synthetic (marked `synthetic: true` with a `source` link to the exact source file) for the cases a server cannot easily produce (a mid-stream error).
Adopted: **(c)**, see ADR 0018. Each server gets the cases `text`, `reasoning`, `tool-calls`, plus a synthetic `error-mid-stream` built from the source's error shape, and one non-streaming `broken-json-*` reply (`save: "reply"`) for the JSON corpus where the model produces one.
Rationale: the docs of vLLM and LM Studio do not show a full stream, and LM Studio documents neither its reasoning field nor usage in streams. Only a recording settles what a client sees. Errors mid-stream are hard to trigger on demand, and the sources show their exact shape.

**Q21. Who records, and where?**
Options: (a) the maintainer on their machine; (b) a `workflow_dispatch` workflow that runs the server in GitHub Actions and uploads the recorded files as an artifact; (c) both, by server.
Adopted: **(c)**:

- **llama.cpp**: in Actions, `docker run ghcr.io/ggml-org/llama.cpp:server` with a small GGUF fetched by `-hf` (Qwen2.5 3B Instruct Q4_K_M, the model the Ollama fixtures use, with `--jinja` and `--reasoning-format deepseek`; a small reasoning model such as Qwen3 1.7B for `reasoning`). Recorded by a new `record-local.yml` (`workflow_dispatch`, uploads `test/fixtures/sse/llamacpp/` as an artifact the implementer commits).
- **LM Studio**: by the maintainer (desktop app or `llmster`), since installing it in CI means running `curl … | bash` from a third party on every run.
- **vLLM**: by the maintainer on a machine that can run it (GPU, or vLLM's CPU build). Until then only the synthetic error case exists, and the claim follows Q23.
  Rationale: everything that can run free and unattended does; the rest is a one-time recording, and its date goes in the meta files.

**Q22. How does CI keep them fresh?**
Adopted: `drift.yml` gains a `llamacpp` job next to `ollama`: it starts `ghcr.io/ggml-org/llama.cpp:server` (with `docker run` in a step, since a service container cannot take the server's arguments), waits for `/health`, and replays the `llamacpp` cases through `scripts/drift.mjs`, which gets a `--suite` argument and a base-URL map (`LLAMACPP_BASE_URL`, default `http://localhost:8080`). The `timings` field llama.cpp adds goes through the existing "field not in the recorded fixture" check like any other. vLLM and LM Studio are not replayed in CI; the maintainer re-records them before a release, like the Anthropic cases.
Rationale: the drift check already exists and costs nothing; llama.cpp changes its server often.

**Q23. What may the docs claim?**
Options: (a) keep today's list (README: "Ollama, vLLM, LM Studio") as is; (b) name a server only when a recorded fixture backs it; (c) name all of them with "untested" next to the unrecorded ones.
Adopted: **(b)**, see ADR 0018. Until vLLM is recorded, the README sentence and `docs/api.md` list say "vLLM (from its source; not yet recorded)"; LM Studio, which has no public source, says "(from its docs; not yet recorded)" until its recording lands. After that, plain. `test/docs/claims.test.ts` enforces it.
Rationale: the README already names vLLM and LM Studio without evidence, which is what research §3 flags as **unverified**. A wrong compatibility claim in a launch post is the first comment.

**Q24. If a server's stream does not parse (e.g. LM Studio uses a reasoning field the adapter does not read)?**
Adopted: the fix goes in `src/sse/providers/openai.ts` with its fixture, as a separate PR with a **patch** changeset (it is a bug fix in an existing adapter, no new union member). Size limits must still pass; the Python `sse` port, when it lands, reads the same fixtures (ADR 0005).
Rationale: the normal bug-fix path; this design does not pre-empt a change no recording has shown yet.

**Q25. Fixture layout and naming?**
Adopted: request files in `fixtures/requests/llamacpp/`, `vllm/`, `lmstudio/`, `lmstudio-responses/`; recordings in `test/fixtures/sse/<same>/`; `scripts/record-fixture.mjs` learns their base URLs (`LLAMACPP_BASE_URL` → `http://localhost:8080`, `VLLM_BASE_URL` → `http://localhost:8000`, `LMSTUDIO_BASE_URL` → `http://localhost:1234`) and skips a server that does not answer, as it skips a Provider without a key. `test/sse/openai.test.ts` adds the directories to its fixture list, and `auto.test.ts` checks detection on each.
Rationale: the layout and skipping rules the existing providers use.

**Q26. The example in the docs?**
Options: (a) a section in `docs/api.md` (three languages); (b) a runnable `examples/local/`; (c) both.
Adopted: **(c)**. `docs/api.md` gets "Local models (OpenAI-compatible servers)": a table of server / default base URL / reasoning field / usage note, and one `streamLlm` example against `http://localhost:8080/v1/chat/completions`, type-checked by `check-examples.mjs`. `examples/local/` is a ~40-line Node script: base URL and model from the environment (defaulting to Ollama), streams text and reasoning to stdout, then extracts JSON from a second reply. It is checked in CI against `mock-fetch.ts` fed one recorded local stream. The README "One stream format" sentence links to the api section.
Rationale: research §1.11: "small, precise README examples and an `examples/` folder are what an assistant (or a human) copies"; the post links to one runnable file.

**Q27. Is the r/LocalLLaMA post gated by all of it?**
Adopted: it is gated by slices 10–12 merged (recorded llama.cpp and LM Studio streams, drift job, docs and example), with vLLM either recorded or marked as in Q23. This design records the gate; the post itself is the maintainer's.
Rationale: research §5: "Verify Ollama/vLLM OpenAI-compatible streams and add an example. Only then post the r/LocalLLaMA angle."

## D. `context7.json` (scope item 4)

**Q28. Claim route?**
Options: (a) the GitHub App route ("Add and claim" on `context7.com/owners`), no keys in the repo; (b) commit the generated `url` + `public_key`.
Adopted: **(a)**; the committed file holds configuration only. If the App route is unavailable to the account, (b) as a follow-up commit with the modal's values.
Rationale: both are documented. (a) keeps a generated key out of the repo and needs nothing from an agent.

**Q29. Contents?**
Adopted:

```json
{
  "$schema": "https://context7.com/schema/context7.json",
  "projectTitle": "llmmend",
  "description": "Extract and repair JSON from LLM replies, parse streaming responses from Anthropic, OpenAI, Gemini and OpenAI-compatible servers into one event format, split text into token-sized chunks, escape prompt input, price calls from usage, classify provider errors, trim chat histories to a token budget. TypeScript and Python, zero dependencies.",
  "folders": ["docs", "examples", "python"],
  "excludeFolders": [
    "docs/adr",
    "docs/design",
    "docs/agents",
    "python/src",
    "python/tests",
    "python/scripts",
    "**/node_modules"
  ],
  "excludeFiles": [
    "CHANGELOG.md",
    "LICENSE.md",
    "README.ru.md",
    "README.zh-CN.md",
    "api.ru.md",
    "api.zh-CN.md"
  ],
  "rules": [
    "Import from subpaths such as llmmend/json and llmmend/sse; the root re-exports everything and is tree-shakeable.",
    "extractJson does not throw on bad input: check res.ok, then read res.value or res.error and res.issues.",
    "Pass a fetch Response to streamLlm; the Provider is detected from the stream, or pass { provider } to skip detection.",
    "For OpenAI-compatible servers send stream_options: { include_usage: true } or the stream has no usage.",
    "In Python, import from llmmend.json and llmmend.chunk; extract_json returns JsonOk, JsonSchemaMismatch or JsonFailure."
  ]
}
```

The root `README.md` is always included. `excludeFiles` replaces Context7's defaults, so `CHANGELOG.md` and `LICENSE.md` are listed again. Translations are excluded by file name, which also covers `python/docs/`.
Rationale: assistants need the English API reference, the examples and the Python README, not ADRs, tests or translations. The rules are facts from `docs/api.md`, not instructions to the agent about the user, so they pass Context7's review. The description is factual (Context7 rejects promotional text).

**Q30. Kept correct how?**
Adopted: `scripts/check-context7.mjs`, part of `pnpm check:docs`: the file parses; every `folders` entry exists; `projectTitle` ≤ 100 and `description` ≤ 500 characters; `rules` ≤ 50, each ≤ 255 characters; every module named in a rule exists as a subpath in `package.json` `exports` (or a Python package under `python/src/llmmend/`). No network call to the schema.
Rationale: a renamed folder or a removed export would silently misconfigure Context7. These are the limits the owners page documents.

**Q31. Does it ship in the package?**
Adopted: no. `files` already lists only `dist`, `llms.txt`, `llms-full.txt`; `check:publish` stays as is. No changeset.

## E. "More from nightlightmare" (scope item 5)

**Q32. Where in the READMEs?**
Adopted: a `## More from nightlightmare` section between "Contributing" and "License" in `README.md`, `docs/README.zh-CN.md` (`## nightlightmare 的其他库`), `docs/README.ru.md` (`## Другие библиотеки nightlightmare`), and the same in `python/README.md` and `python/docs/README.{zh-CN,ru}.md` (between "Python-specific rules" and "License"). Three lines (promisepilot, frontstash, russkit) with absolute links, the English text from the shared brief and translations in the slice.
Rationale: near the end, as the brief says. Every language gets the same heading, so `check-i18n.mjs` (heading count and order) passes.

**Q33. Does the README change ship in a package?**
Adopted: yes. npm always packs `README.md`, so the root section rides along with the next npm release (0.7.0, already prepared), and the Python section with the next PyPI release (0.1.0, #125). No changeset and no version bump of its own.

**Q34. Site footer?**
Adopted: a second footer line, `<nav aria-label="More from nightlightmare">`, with a `<ul>` of three links. Each link's visible text is the library name followed by its short description, translated in `site/i18n.mjs` (`more.title`, `more.promisepilot`, `more.frontstash`, `more.russkit`). Every generated page has it, including the comparison and article pages.
Rationale: a labelled navigation landmark, one per page, readable without hover.

**Q35. Translation consistency across the four repos?**
Adopted: the slice fixes the zh-CN and ru wording of the three lines here; the other repos copy it from llmmend's READMEs. No shared package or generator.
Rationale: the brief says not to redesign the shared section; four copies of three lines do not justify tooling.

## F. What the research's "Repo prep" list still lacks for llmmend (scope item 6)

**Q36. Which "Repo prep" items are already done?**
Adopted, checked 2026-12-18: README first screen (problem line, short example, comparison): done. Badges: done, except PyPI. Homepage and topics: set. Docs site on Pages: live. `llms.txt` / `llms-full.txt`: generated and checked. Not done: Search Console, Context7 (D), the cross-link section (E), CONTRIBUTING, the PyPI badge, and the metrics Action (which lives in the portfolio repo, Q43).

**Q37. Google Search Console: how is the site verified?**
Options: (a) an HTML verification file in `site/public/`; (b) a `<meta name="google-site-verification">` tag from a repository variable, like `GOATCOUNTER`; (c) DNS (not possible on `github.io`).
Adopted: **(a)**: a URL-prefix property for `https://nightlightmare.github.io/llmmend/`, verified by `site/public/google<token>.html` (Vite copies `public/` as is). The sitemap is submitted in Search Console. The slice also adds `<lastmod>` to `sitemap.xml` (the build date of the package version).
Rationale: the token is not secret, a committed file is visible and survives a variable being deleted, and a URL-prefix property is what a project site under `github.io` can verify. A `robots.txt` under `/llmmend/` is not read by crawlers (only the host root's is), so the sitemap has to be submitted by hand.

**Q38. Analytics on the site?**
Options: (a) keep the existing cookie-free GoatCounter counter and its disclosure, on the new pages too; (b) remove it; (c) add a fuller analytics tool.
Adopted: **(a)**, unchanged. The new pages (comparison, articles) get the same counter and disclosure sentence when `GOATCOUNTER` is set.
Rationale: the brief allows a tracking script only where the research gives a reason, and it does. Section 3 links the playground "from every post", and section 4's question "which channel worked" can be answered for github.com by the traffic API but not for the Pages site: Search Console only covers Google Search. A counter that records page views and referrers, without cookies and never the input, is the smallest tool that answers it. It already exists and is disclosed (decision 7 of #23). Nothing new is added.

**Q39. CONTRIBUTING.md?**
Adopted: a root `CONTRIBUTING.md` (English only, ADR 0003): reporting a broken reply or stream (the playground button and the forms); setup (`pnpm i`, `pnpm test`, `uv sync` in `python/`); the parity rule (ADR 0005: fixtures change both suites); recording fixtures (`fixtures/requests/README.md`); changesets (when one is needed and when not); the languages rule; what a good first issue looks like. The `good first issue` and `help wanted` labels already exist. The maintainer picks 3–5 issues to label before launch: the slice proposes candidates (Q40).
Rationale: research Repo prep: "CONTRIBUTING with good first issue labels". `docs/agents/triage-labels.md` already defines the triage vocabulary.

**Q40. Which good first issues?**
Adopted: the CONTRIBUTING slice lists candidate issue texts for the maintainer to file and label. Each is a self-contained fixture-backed task: a new `broken-json` reply case for an existing Issue code, a playground example for a recorded local stream, a missing JSON Schema keyword in the playground's subset (`site/src/json-schema.ts`: `minItems`/`maxItems`, `pattern`), a translation fix.
Rationale: filing issues is outward-facing and the maintainer's call. The slice proposes, the maintainer files.

**Q41. PyPI badge and `project_urls`?**
Adopted: two parts. (1) Now: `python/pyproject.toml` `[project.urls]` gains `Documentation = "https://github.com/nightlightmare/llmmend/tree/main/python#readme"`, and `Homepage` becomes the site `https://nightlightmare.github.io/llmmend/`. The well-known labels (homepage, documentation, repository → source, issues, changelog) all appear on PyPI with 0.1.0, if merged before #125's tag. (2) After 0.1.0 is on PyPI: a `pypi` badge (`img.shields.io/pypi/v/llmmend`) in the root README trio and in `python/README.md` trio, and repo topics as in Q42.
Rationale: research Repo prep and the llmmend checklist (`project_urls` "homepage, docs, changelog, issues"). #125 does not touch `project_urls`, so this does not duplicate it. The badge would show 0.0.1 until the release.

**Q42. Repository topics?**
Adopted: add six to reach the limit of 20: `python`, `gemini`, `structured-output`, `ollama`, `llama-cpp`, `vllm`. `python` comes with the badge slice (after 0.1.0). `ollama`, `llama-cpp` and `vllm` come with the local-servers docs slice, only once the claims in Q23 hold. `gemini` and `structured-output` can be added now.
Rationale: GitHub allows 20 topics; these are the queries research §1.10 and §3 target ("json repair llm", local servers). LM Studio loses to vLLM for the last slot, since vLLM is the more common search term.

**Q43. The metrics Action?**
Adopted: not a llmmend slice. Research §4 places it in `packages-portfolio`. The only llmmend-side need is a token that can read llmmend's traffic, which is a maintainer setting in that repo.

**Q44. Articles on the site (llmmend checklist: "articles 1–2 from section 3")?**
Adopted: a slice builds the hosting only: `site/articles/<slug>.md` (front matter `title`, `description`, `date`, optional `updated`), rendered by the same Markdown step as the comparison page into `/llmmend/articles/<slug>/` with canonical URLs, plus an index page `/llmmend/articles/`, an Atom feed `/llmmend/articles/feed.xml` (dev.to imports feeds and sets the canonical URL back), the sitemap, and Open Graph `article` tags. English only, with no `hreflang` alternates. The slice ships with no article: the maintainer writes and commits them.
Rationale: research says the docs site hosts "the articles (canonical URLs)"; the texts must be human-written (Habr, HN rules in the brief). English only, because ADR 0003 translates only the README and `docs/api.md`, and the articles are for HN and dev.to.

**Q45. Python comparison with `json-repair` (research §3, "Python port")?**
Adopted: a slice after #125: a "Compared with json-repair" section in `python/README.md` (three languages), with a probe script in `python/compare/` that pins `json-repair` and checks the cells like Q14. Rows: extraction from prose and fences, Issue report, schema validation (`model=`), truncated JSON, Python literals, dependencies, import time. It is listed for completeness; it gates the r/Python showcase, not the HN launch.
Rationale: research: "Compare honestly with `json-repair` … The differentiator is extraction from prose plus schema plus repair report, not raw repair."

**Q46. Open Graph images, a custom domain, a docs framework?**
Adopted: none.
Rationale: none appears in the research. A custom domain would change every canonical URL just before a launch, and the site already has OG text tags.

## G. Cross-cutting

**Q47. What must stay out of the npm and PyPI packages?**
Adopted: everything in this design except the two README sections (Q33) and `pyproject.toml` URLs (Q41). `compare/`, `site/`, `context7.json`, `CONTRIBUTING.md`, the issue forms, the new fixtures and scripts are outside `files` (npm) and outside `python/src` (the wheel). `pnpm check:publish` and `python/scripts/wheel_size.sh` stay green unchanged.

**Q48. Size budgets?**
Adopted: unaffected. No slice changes `src/` except a possible adapter fix (Q24), which must pass `pnpm size` as is. The site's own bundle has no budget today. The report button is loaded with each tab's tool (JSON and SSE only), so the other tabs do not grow.

**Q49. Changesets?**
Adopted: none for site, docs, CI, fixtures, `compare/` or `context7.json`. A patch changeset only for an adapter fix (Q24). README sections ride along with the next releases (Q33).

**Q50. Slice order?**
Adopted: independent first, in parallel: 01 (cross-links), 02 (context7), 03 (issue forms), 07 (compare probes), 08 (Markdown pages + comparison page), 10 (llama.cpp recording + drift), 13 (CONTRIBUTING), 14 (Search Console), 15 (`project_urls`). Then 04 (JSON report button, after 03), 05 (fixture-from-issue, after 03), 06 (SSE report, after 04 and 05), 09 (articles, after 08), 11 (vLLM and LM Studio, after 10), 12 (local-server docs and example, after 10 and 11), 16 (PyPI badge, after #125's release), 17 (json-repair comparison, after #125 and 07).
