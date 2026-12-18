# `llmmend/messages` size limits are 2.2 kB, not 2 kB

The design (Q39) set both `size-limit` entries of `llmmend/messages` at 2 kB min+brotli, expecting ~1.5 kB for the whole subpath. Slice 01 alone (`estimateMessageTokens`: `estimateTokens`, shape recognition, the field walk) came to ~1.55 kB, and `trimHistory` adds ~0.5 kB, about 0.2 kB of it the error messages spec §2.6 fixes. Measured in slice 02: `import { trimHistory }` 2.08 kB, the full subpath 2.13 kB.

Compaction done before raising the limits: the three passes after recognition (lookahead past pinned messages, cut points, tail sums) became one backward pass; the cost of each candidate is the total minus the dropped tokens. Merging one table of per-tokenizer constants in `count.ts` saved another ~35 B but was left out: `count.ts` is slice 01's code, and slice 03 replaces those constants with measured ones anyway. What is left to cut is the spec's error messages or readable code.

Both limits are now **2.2 kB**: still under `llmmend/chunk` (2.5 kB), which was Q39's reason for 2 kB, with room for slice 03's measured constants. The two entries stay, to catch a future export that bloats the subpath.

## Considered Options

- **Shorter error messages**: rejected, spec §2.6 fixes them and they name the function, like every other module's errors.
- **2.5 kB**: rejected, it would leave no margin to notice growth.
