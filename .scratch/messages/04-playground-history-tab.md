# Playground: History tab for trimHistory

Part of 0.7.0 (`llmmend/messages`). Design: `docs/design/messages.md` (Q45).

## What to build

A **History** tab on the playground, like the Cost and Errors tabs:

- `site/src/messages.ts` (a `Tool` as in `site/src/cost.ts`): the input is a JSON message array; controls for `budget` (number), `strategy` (`keep-system` / `drop-oldest`), `tokenizer` (`o200k` / `claude` / `gemini`).
- Output: every message with its estimated tokens, kept or dropped, tool exchanges visibly grouped, the total, and an `oversized` note when it applies. Invalid JSON or a non-array shows the error, as other tabs do.
- Examples (the `sample` select): an Anthropic agent loop with tool use, an OpenAI Chat history with parallel tool calls and a system message, a Gemini history without call ids, a Responses history with reasoning items, a system prompt over budget.
- `site/i18n.mjs`: `TABS` gains `messages`; title, description, labels and notes in English, Chinese and Russian. `site/pages.mjs` controls, `site/src/main.ts` loader, `site/vite.config.mjs` page.
- README intro sentence listing the playground's tabs, in three languages.

## Acceptance criteria

- [ ] `pnpm site:build` passes; the tab works with share links (`site/src/share.ts`), state restored.
- [ ] Every example renders without error (a test in `test/site/` if the other tabs have one, else a build-time check).
- [ ] Strings in three languages; `pnpm check:docs` passes.
- [ ] No changeset (the site is not published to npm).

Depends on 02.
