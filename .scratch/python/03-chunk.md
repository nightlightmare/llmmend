# Python port: llmmend.chunk with grapheme tables and TypeScript parity files

Part of #20. Design: `docs/design/python.md` (Part 1 G, Q14, Q58; Part 2 §2.5), ADRs 0005, 0007.

## What to build

**Grapheme segmentation** (ADR 0007)

- `python/scripts/gen_graphemes.py --unicode 17.0.0`: downloads `GraphemeBreakProperty.txt`, `emoji-data.txt` and `DerivedCoreProperties.txt` of that version from unicode.org and writes `src/llmmend/chunk/_graphemes_data.py` (sorted range tables, a header naming the version and the command). The generated file is checked in; CI never downloads.
- `src/llmmend/chunk/_graphemes.py`: UAX #29 extended grapheme cluster boundaries (GB1–GB999 including GB9c `Indic_Conjunct_Break` and GB11/GB12/GB13), with a fast path for runs that need no rules. Internal API: `grapheme_boundaries(text, start, end) -> list[int]` and `graphemes(text) -> list[str]`.
- `python/tests/data/GraphemeBreakTest.txt` (17.0.0, with its Unicode license header) and a conformance test; on Python 3.15+ with `unicodedata.unidata_version == "17.0.0"`, a hypothesis comparison with `unicodedata.iter_graphemes` (skipped below).

**`llmmend.chunk`** (design §2.5): port `src/chunk/` file for file: `estimate_tokens` (JavaScript classes, UTF-16 counting of "other" characters and of matched runs, `js_round`; design Q58), `chunk_text` (separators, Markdown mode, protected blocks, overlap, headings), `chunk_documents` (`ChunkDocument` generic `TypedDict`, `DocumentChunk`), `truncate_to_tokens` (`cut=`, `ellipsis`, binary search over graphemes). Custom separators are `str` or `re.Pattern[str]`, searched with `finditer(text, pos)` without `endpos` (design Q61). Add the names to the lazy root.

**TypeScript parity files** (ADR 0005): new `scripts/parity.mjs` (`pnpm parity`, and `--check`) writing `test/fixtures/chunk/estimates.json` (every tokenizer × every text in `chunk/repo`, `chunk/corpus` and `llm-replies/*.txt`: the whole text and windows of 600 and 1,000 code points every half window) and `test/fixtures/chunk/chunks.json` (at least: three corpus texts × `maxTokens` 40 and 300 × `overlap` 0 and 20 × `mode` text and markdown × tokenizer `o200k` and `claude`, plus `chunkDocuments` and `truncateToTokens` cases for each `from`; offsets converted to code points, chunk text omitted since it is the slice). A Vitest test runs the generator in check mode and fails when either file is stale. Move the table-like cases of `test/chunk/{chunk,headings,truncate}.test.ts` into `test/fixtures/cases/chunk.json` and make the TypeScript tests read them.

**Docs**: the `llmmend.chunk` section of `python/README.md` and both translations: options table, guarantees, heading paths, documents, presets and their measured accuracy (copied from the root README, since estimates are identical), exact counts with `tiktoken` via `count_tokens`, the Unicode 17.0 note.

## Acceptance criteria

- [ ] `estimate_tokens` equals every number in `test/fixtures/chunk/estimates.json` for all three presets.
- [ ] `chunk_text`, `chunk_documents` and `truncate_to_tokens` equal every case in `test/fixtures/chunk/chunks.json` and `test/fixtures/cases/chunk.json`; the TypeScript suite reads `cases/chunk.json` and checks that both parity files are current (`pnpm test`, `pnpm test:webkit` green).
- [ ] `GraphemeBreakTest.txt` 17.0.0 passes in full; the 3.15 cross-check exists and is skipped on 3.11–3.14.
- [ ] Hypothesis invariants (design Q75): `chunk.text == text[chunk.start:chunk.end]`, order without gaps, `tokens <= max_tokens or oversized`, joining chunks restores the text without overlap, no grapheme cluster split, fenced code whole when it fits; `truncate_to_tokens` never exceeds the budget and never splits a cluster.
- [ ] `chunk_text` on a 1 MB text scales linearly (`-m perf`); graphemes of 1 MB of ASCII take the fast path.
- [ ] Coverage: package ≥ 95 % (branch); 100 % lines and branches for `chunk/_graphemes.py`.
- [ ] Import isolation (design §2.10): `import llmmend.chunk` loads only `chunk` and `_text`.
- [ ] Wheel stays within the budget (the grapheme tables are the largest new file; report their size in the PR).
- [ ] README section in English, Simplified Chinese and Russian; `node scripts/check-i18n.mjs` passes; examples are doctests.
- [ ] `python/CHANGELOG.md` `Unreleased` lists `llmmend.chunk` and the Unicode version.
- [ ] No changeset: the npm package does not change.

## Dependencies

Depends on 01. Independent of 02: can run in parallel.
