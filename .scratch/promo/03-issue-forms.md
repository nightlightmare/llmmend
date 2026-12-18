# Turn the broken-reply template into issue forms the playground can prefill

Design: `docs/design/promo.md` Q3, Q4, Q11; ADR 0016.

## What to build

- Replace `.github/ISSUE_TEMPLATE/broken-reply.md` with `broken-reply.yml` (issue form): `name: Broken reply`, `description`, `title: "Broken reply: "`, `labels: [needs-triage]`. Fields, in order, with these `id`s:
  - `reply`: textarea, `render: text`, required, label "Raw reply (exactly as the model returned it)"
  - `call`: textarea, `render: json`, label "Options passed to extractJson"
  - `actual`: textarea, `render: json`, label "What llmmend returned"
  - `expected`: textarea, `render: json`, required, label "Expected value"
  - `model`: input, placeholder `qwen2.5:3b, gpt-5-mini, claude-opus-5-5`
  - `version`: input, label "llmmend version"
  - `link`: input, label "Playground link (optional)"
  - `consent`: checkboxes, one required option: "I removed anything private. The reply may be added to the public test fixtures under the MIT license."
  - a leading `markdown` element: "Accepted replies become test fixtures in the public repository."
- Add `broken-stream.yml`: `title: "Broken stream: "`, `labels: [needs-triage]`; fields `stream` (textarea, `render: text`, required), `server` (dropdown: Anthropic, OpenAI, OpenAI Responses, Gemini, OpenRouter, Ollama, vLLM, llama.cpp server, LM Studio, Other), `provider` (input: the `provider` option used), `actual` (textarea, `render: text`), `expected` (textarea), `version`, `link`, `consent` (same as above, with "stream" for "reply").
- README "Contributing" in all three languages: link `…/issues/new?template=broken-reply.yml`, and mention streams (`template=broken-stream.yml`). The README ships with npm, so this rides along with the next release; no changeset.
- `test/site/issue-forms.test.ts`: parse both forms with `yaml` (2.9.1 is already in the lockfile as a transitive dependency; add it as a direct devDependency, never import it transitively) and assert: required top-level keys, unique `id`s matching `^[A-Za-z0-9_-]+$`, and the exact id set the playground will use (export the list from `site/src/report.ts` in slice 04; until then, a constant in the test).

## Acceptance criteria

- [ ] Both forms render on github.com (the maintainer checks after merge, see Needs); the old `.md` template is gone
- [ ] The test above passes; `pnpm check:docs` passes (README links absolute, headings unchanged)
- [ ] No changeset

## Dependencies

None.

## Needs

- Needs: maintainer — after merge, open `https://github.com/nightlightmare/llmmend/issues/new?template=broken-reply.yml&reply=%7B%22a%22%3A1&version=0.6.0` while logged in as an account **without** write access (or in a private window, then log in), and confirm the `reply` and `version` fields are prefilled and the `needs-triage` label is applied on submit. Report the result in the slice 04 issue.
