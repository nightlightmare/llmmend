# `trimHistory`'s 50 ms bound excludes the text counter; counting dominates, and stays uncached

The design (Q35, Q40) expected one pass over 1 MB of history to take milliseconds and set a perf test: 2,000 messages, 1 MB of text, trimmed in under 50 ms on Node. Measured in slice 02 on Node 24: recognition, the walk over every field, pairing, cut points and the search take a few milliseconds, but the default counter, `estimateTokens` from `llmmend/chunk`, reads about 4–5 MB/s (~0.2 s per MB of English): one regex match per word. Even a bare regex over the same text takes ~50 ms, so the default path cannot meet 50 ms without replacing the `chunk` estimator, which is outside `llmmend/messages`.

So `test/messages/trim.perf.test.ts` holds `trimHistory` to 50 ms with a cheap `countTokens`, the part the function owns, and checks that with the default estimator trimming takes at most 1.5 × (+10 ms) the time of estimating the same texts on their own (measured: ~5 % more). There is still no count cache (Q35): a correct key depends on the options, and a caller trimming a growing history every step caches per message in `countMessage` with a `WeakMap`, which `docs/api.md` mentions.

## Considered Options

- **A `WeakMap` cache inside `trimHistory`**: rejected, as in Q35; it would also be module state, which the library avoids.
- **A faster `estimateTokens`** (numbered instead of named groups measured ~2× faster, still ~100 ms per MB; a hand-written scanner could reach the bound): left to a `chunk` issue, since it changes another module's code and size budget and must keep its estimates identical.
