# Trimming drops whole messages at cut points, oldest turns first, and never edits or fails

`trimHistory` keeps or drops whole messages; it never strips a part, shortens a text or rewrites a message. It cuts only at **cut points**: never inside a tool exchange (between a tool call and the message holding its result), never right before a tool result, never right after a Responses `reasoning` item. Whole turns (a user message without tool results and everything up to the next one) go first, oldest first. When only the newest turn is left, its oldest tool exchanges go, but the user message that opened it stays. The **minimal set** is never dropped: pinned system messages (`keep-system`), the newest turn's opening message and the last segment. If the minimal set is over budget, it is returned with `oversized: true`; `trimHistory` does not throw and does not truncate, not even a system prompt that alone exceeds the budget.

The rules are the weakest ones that keep every Provider's pairing constraints, so the result is a valid request wherever the input was. Keeping messages whole is what lets the function return the caller's own objects (ADR 0010) and leave signatures and encrypted reasoning untouched. Dropping inside the newest turn exists for agent loops, which are one long turn: the user's request is the message that must survive, old tool exchanges are the cheapest loss.

Do not "improve" this into best-fit selection (skipping a large old turn to keep a smaller older one): the kept history would have gaps and would no longer grow monotonically with the budget, which the property tests assert.

## Considered Options

- **Cut anywhere between messages**: rejected, it orphans tool results, a 400 on every Provider.
- **Cut only at turn starts**: rejected, it cannot shorten an agent loop.
- **Edit messages** (drop old tool outputs, images, reasoning; truncate long texts): rejected, needs Provider knowledge of which fields must come back unchanged; `pruneMessages` (AI SDK) and `truncateToTokens` exist for that.
- **Throw when the minimal set doesn't fit**: rejected, data never throws in llmmend (`estimateCost`, `classifyError`), and `chunkText` already reports `oversized` the same way.

## Amendments

- **Slice 02 (`trimHistory`)**: "never right before a tool result" looks past pinned messages. The property tests found `[assistant, system, tool result without its call]` under `keep-system`: cutting before the system message kept it (pinned) and left the orphan result as the first unpinned message. A position is now no cut point when the first unpinned message from it on is a tool result; with valid input nothing changes, since a result's call sits before any message between them. Invariant 3 also reads both ways for glued items: a Responses `reasoning` item and the item after it are kept or dropped together.
