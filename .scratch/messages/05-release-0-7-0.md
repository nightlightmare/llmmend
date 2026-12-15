# Release llmmend 0.7.0 with llmmend/messages

Part of 0.7.0 (`llmmend/messages`). Design: `docs/design/messages.md` (Q46).

Needs: maintainer — merge the Changesets release PR, which publishes to npm with provenance through the Release workflow.

## What to build

- Check that the changesets of 01–03 read well together as the 0.7.0 changelog entry; edit them if not.
- README "Size" row for `llmmend/messages` with the measured size from `pnpm size`, in three languages.
- If slice 03 did not land, `docs/api.md` keeps the "provisional overhead" note (all three languages), and a follow-up issue is opened for it.

## Acceptance criteria

- [ ] CI green on `main`: tests, coverage, WebKit, size, publint / attw, smoke on Node, Bun, Deno and Workers, `check:docs`.
- [ ] `npm pack` contents include `dist/messages/*` and nothing new besides.
- [ ] 0.7.0 on npm; `import { trimHistory } from 'llmmend/messages'` works in a fresh project (ESM and CJS).
- [ ] Playground deployed with the History tab.

Depends on 01, 02, 04 (and 03 if it is ready).
