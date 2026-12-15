# The fixture corpus is the parity contract, read in place by both suites

The TypeScript and Python packages must behave the same (issue #20), and the proof is that both test suites pass the same fixtures. The Python suite reads the existing corpus where it is: `test/fixtures/` (Replies with `.expected.json`, recorded and synthetic `.sse` streams, error responses, the chunk calibration corpus) and the event snapshots in `test/sse/__snapshots__/`. Nothing moves: six recording and measuring scripts, the Vite loader that also serves the WebKit run, the drift check and `fixtures/requests/README.md` all point there. `python/tests/fixtures.py` resolves the paths relative to the repository root, and the Python workflow runs on changes to `test/fixtures/**` and `test/sse/__snapshots__/**` as well as `python/**`.

Expectations that today live only inside TypeScript tests move into shared files in the same PR that ports their module, and the TypeScript test reads the file from then on:

- `test/fixtures/sse/providers.json`: the Provider each SSE directory is read with;
- `test/fixtures/errors/expected.json`: the error kind of each error fixture;
- `test/fixtures/cases/<module>.json`: table-like call cases, in russkit's format (its ADR 0014): `{ "call", "args", "opts"?, "returns" | "matches" | "throws" }`. `call` is the TypeScript name; Python converts it to snake_case and a trailing `Async` to the `a` prefix. `opts` becomes keyword arguments with snake_case names, nested keys included. `returns` is the TypeScript result as JSON; Python compares `to_wire(result)` (ADR 0006). `throws` is `{ "name", "code"? }`; `RangeError` maps to `ValueError`. `{ "$num": "NaN" | "Infinity" | "-Infinity" | "-0" }` writes numbers JSON cannot.

Offsets in expectations are UTF-16 indices, as TypeScript reports them, while Python reports code points (ADR 0007). The Python runner converts the expected `at`, `start` and `end` against the case's text before comparing, so shared cases keep their emoji.

Where TypeScript computes the expectation itself, it writes generated parity files: `scripts/parity.mjs` (`pnpm parity`) writes `test/fixtures/chunk/estimates.json` (every token-estimate preset on every corpus text, whole and in windows, and on every Reply) and `test/fixtures/chunk/chunks.json` (chunk boundaries for chosen texts and options, in code points). A TypeScript test fails when they are stale; Python must match them exactly. Equal estimates mean the accuracy TypeScript measures against real tokenizers holds for Python without a tokenizer, even as a dev dependency.

What stays per language: property-based tests (fast-check and hypothesis mirror each other), type-level tests, source and response shapes, validator libraries, unit conversions, the grapheme conformance test, and any case that only one language can express; such a case stays in its suite with a comment saying why.

## Considered Options

- **Move the corpus to a root `fixtures/`**, as russkit has: rejected, it rewrites every path in the TypeScript tooling for no behavioural gain.
- **A separate `llmmend-fixtures` repository as a git submodule** (the original plan): rejected when #20 was reopened.
- **Python keeps its own copies of the inline expectations**: rejected, copies drift; a shared file is the contract.
- **Python checks token estimates against `tiktoken`**: rejected, it would test accuracy again rather than parity, and adds a heavy dev dependency.
