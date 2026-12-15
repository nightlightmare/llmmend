# llmmend/messages: measure per-message overhead and check trimmed histories against real APIs

Part of 0.7.0 (`llmmend/messages`). Design: `docs/design/messages.md` (Q27, Q40, spec §2.4).

Needs: maintainer — AWS CLI login for Claude's `count_tokens` on Bedrock, `GEMINI_API_KEY` for Gemini's `countTokens`, and an `OPENAI_API_KEY` for `POST /v1/responses/input_tokens` (all free to call); run the script and commit its output.

## What to build

- `scripts/record-message-counts.mjs`, reusing `scripts/token-apis.mjs` (extend it with a function that counts a whole `messages` array, and an OpenAI counter):
  - Per tokenizer, measure the `message` overhead (count of N short messages minus their text, divided by N, for N = 1…8) and the `toolPart` overhead (same with tool call / result pairs), and record them in `test/fixtures/messages/counts/<tokenizer>.json` with the model and date.
  - Count every history fixture of slice 02 whole and after trimming, recording exact counts for an accuracy test.
  - Send every trimmed fixture history to the counting endpoints and fail on any 4xx: these endpoints reject orphaned tool results, so this proves the cut rules on the real APIs.
- Replace the provisional `OVERHEAD` values in `src/messages/count.ts` with the measured ones (rounded to whole tokens).
- `test/messages/accuracy.test.ts`: `estimateMessageTokens` summed over each recorded history is within ±15 % of the exact count (the `chunk` presets' bound), media-free histories only.

## Acceptance criteria

- [ ] Script runs end to end with the three credentials and writes the counts files; documented at the top of the script like `record-token-counts.mjs`.
- [ ] Measured overheads in `src/messages/count.ts`, with a comment naming the model and date.
- [ ] Accuracy test passes within ±15 %; "provisional" removed from `docs/api.md` in all three languages.
- [ ] Every trimmed history accepted by all three endpoints (log in the PR).
- [ ] Patch changeset if 01 has already been released, else folded into the 0.7.0 minor.

Depends on 01. Runs in parallel with 02 (the validity check uses 02's fixtures: rerun it once 02 is merged if it lands first).
