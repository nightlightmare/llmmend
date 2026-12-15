# No summarize hook: `trimHistory` stays synchronous and returns what it dropped

#22 planned three strategies for `llmmend/messages`, including `summarize-hook`. 0.7.0 ships `drop-oldest` and `keep-system` only. `trimHistory` returns `{ messages, dropped, tokens, oversized? }`, and `estimateMessageTokens` is exported, so a caller summarizes `dropped` with their own model call, sizes the summary, and trims again with the remaining budget; `docs/api.md` shows the recipe.

A hook would make `trimHistory` async on every request, and bring a model call into a pure function: its retries, aborts (`AbortSignal`), errors, cost and the Provider-specific place a summary goes (a user message, the system prompt, a Responses item). Every one of those is the caller's decision already, with tools they already use.

## Considered Options

- **`summarize: (dropped) => Promise<M>` as a strategy**: rejected for the reasons above.
- **A separate `summarizeHistory` helper**: rejected for now, it would need a model client interface the package does not have. Revisit if users ask; adding a function is a minor release.
