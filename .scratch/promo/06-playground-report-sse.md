# Playground: report a broken stream from the SSE tab

Design: `docs/design/promo.md` Q2, Q11; ADR 0016.

## What to build

- The SSE tab (`site/src/sse.ts`) gets the "Report as a test case" button and dialog from slice 04, using `broken-stream.yml` and the fields `stream`, `provider` (the selected option), `actual` (stop reason, `rawStopReason`, counts per event type, the first `error` or `other` event's text), `version`, `link`. `server` stays empty for the reporter to pick.
- The dialog adds one sentence for streams (new string `report.streamNote` in three languages): "A stream can contain an echo of your prompt, ids and tool arguments."
- `secretKinds` also runs on the stream.
- New SSE examples in the tab's example picker for each recorded local server (from slices 10 and 11, as they land): "llama.cpp server: reasoning", "LM Studio: tool calls". Labels in `site/pages.mjs`, texts from the fixtures, like the existing Ollama example.

## Acceptance criteria

- [ ] `test/site/report.test.ts` gains stream cases (field set, cap fallback drops `stream` and `link`)
- [ ] WebKit: the button exists on the SSE tab and opens the dialog; the JSON tab still works
- [ ] By hand, noted in the PR: a recorded Ollama stream opens a prefilled `broken-stream.yml`
- [ ] `pnpm site:build`, `pnpm lint`, `pnpm typecheck` green; no changeset

## Dependencies

Depends on 04 (shared report code) and 05 (so a filed stream can become a fixture). The new examples depend on 10/11 only for their content: add those that exist when this slice runs.
