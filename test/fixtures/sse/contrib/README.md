# Reported streams

Streams from accepted "Broken stream" issues, written by `node scripts/fixture-from-issue.mjs <number>` ([ADR 0016](../../../../docs/adr/0016-corpus-contributions-through-issue-forms.md)): `issue-<number>.sse` and its `.meta.json` (`source`: the issue, `server`, `provider`, `synthetic: false`).

`providers.json` maps this directory to `auto`: the TypeScript suite reads each stream with its meta's `provider` (detected when there is none), and the Python suite reads them with `auto`. `test/sse/auto.test.ts` checks that detection gives the same events as the named provider, so both read the same events.
