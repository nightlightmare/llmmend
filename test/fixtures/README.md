# Test fixtures: the parity contract

The TypeScript package and the Python package in `python/` must behave the same; the proof is that
both test suites pass the files in this directory ([ADR 0005](../../docs/adr/0005-shared-fixtures-parity-contract.md)).
Both read them in place: the TypeScript suite through `test/fixtures.ts` (a Vite loader, so the
WebKit run reads them too), the Python suite through `python/tests/fixtures.py`, which resolves
the paths from the repository root. A change here runs both CI workflows (`ci.yml` and
`python.yml`).

## What is here

| Path           | What                                                                                  |
| -------------- | ------------------------------------------------------------------------------------- |
| `llm-replies/` | Replies (`*.txt`) with their expected outcome (`*.expected.json`)                     |
| `cases/`       | Table-like call cases shared by both suites (format below)                            |
| `sse/`         | Recorded and synthetic SSE streams, one directory per Provider (`contrib/`: reported) |
| `errors/`      | Recorded provider error responses and the kind each must get                          |
| `chunk/`       | The chunk calibration corpus, token counts, and the generated parity files            |
| `messages/`    | Message shapes of each provider (TypeScript only for now)                             |

The SSE event snapshots live next to their test, in `test/sse/__snapshots__/`; Python reads them
there too.

### Replies

`llm-replies/<prefix>-<name>.txt` is a Reply byte for byte (line endings included);
`<prefix>-<name>.expected.json` is what it must give:

- `extract-*` and `real-*` (recorded from real models) go through `extractJson` (Python:
  `extract_json` and `aextract_json`): `{ "value", "issues" }` with the Issue codes in order, or
  `{ "error" }`. An optional `"options"` object holds the call's options (Python converts the
  names to snake_case).
- `repair-*` go through `repairJson` (Python: `repair_json`): `{ "value", "issues" }`, where
  `value` is the repaired JSON parsed back, or `{ "error" }` for the code of the error raised.

### Reported cases

An accepted "Broken reply" or "Broken stream" issue (the playground's "Report as a test case"
button, [ADR 0016](../../docs/adr/0016-corpus-contributions-through-issue-forms.md)) becomes
fixture files with a maintainer script:

```sh
node scripts/fixture-from-issue.mjs <issue number> [--force]
```

It reads the issue with `gh issue view`, splits the form's body by its `### <label>` headings and
writes:

- for a reply: `llm-replies/real-issue-<n>.txt` (the reply as GitHub stores it, `\n` line
  endings), `.expected.json` (`{ "value", "issues": [] }` from the expected value, with the
  `options` that differ from the defaults; fill in the Issue codes once the fix lands) and
  `.meta.json` (`source`: the issue, `model`, `version`, `synthetic: false`). The `real-` prefix
  puts it through both suites as it is;
- for a stream: `sse/contrib/issue-<n>.sse` and `.meta.json` (`source`, `server`, `provider`,
  `synthetic: false`). `providers.json` maps `contrib` to `auto`: the TypeScript suite reads each
  stream with its meta's `provider` (detected when there is none) and snapshots it; the Python
  suite reads it with `auto`, which `test/sse/auto.test.ts` keeps equal.

It refuses to overwrite files without `--force`, an issue whose consent box is unchecked, and a
reply without an expected value. Before committing, check every file for private data, then run
`pnpm parity` (a new reply makes `chunk/estimates.json` stale), `pnpm format` and both suites.

### Error responses

`errors/<provider>/<case>.json` is a recorded error response, `{ "status", "headers", "body" }`
(`scripts/record-errors.mjs`), read as an `LlmmendHttpError` and given to `classifyError` (Python:
`classify_error`). `errors/expected.json` maps every `<provider>/<case>` to the `kind` it must get;
both suites fail on a fixture missing from it.

### Parity files

Where TypeScript computes the expectation itself, `scripts/parity.mjs` (`pnpm parity`) writes it
into `chunk/`, and the Python suite must reproduce every number:

- `chunk/estimates.json`: `estimateTokens` with every preset on every text in `chunk/repo/`,
  `chunk/corpus/` and `llm-replies/*.txt`, whole and in windows of 600 and 1,000 code points
  every half window.
- `chunk/chunks.json`: `chunkText` on four texts with every combination of budget, overlap, mode
  and preset, `chunkDocuments` on all four, and `truncateToTokens` from each side. Offsets are in
  code points; a chunk's text is left out, since it is the slice.

Don't edit them by hand: `test/chunk/parity.test.ts` regenerates both from `src` and fails when
either is stale (`pnpm parity --check` does the same against the build). They are excluded from
`oxfmt`, which would spread every number over its own line.

## Call cases

`cases/<module>.json` is an array of cases, each one call and its outcome:

```json
{
  "call": "extractTag",
  "args": ["<a>x</a>", "a"],
  "opts": { "pick": "first" },
  "returns": { "ok": true, "value": "x", "attributes": {}, "issues": [] },
  "comment": "why this case exists (optional)"
}
```

- `call`: the TypeScript name. Python converts it to snake_case (`extractAllJson` →
  `extract_all_json`), a trailing `Async` to the `a` prefix (`extractJsonAsync` →
  `aextract_json`), and `extractJsonOrThrow` to `extract_json_or_raise`.
- `args`: the positional arguments.
- `opts` (optional): the options object, passed last in TypeScript and as keyword arguments in
  Python, with snake_case names (nested keys included); `schema` becomes `model`.
- One outcome:
  - `returns`: the result as JSON, compared with `toEqual` in TypeScript; Python compares
    `to_wire(result)` (ADR 0006), so keys are camelCase and fields left at their default are
    absent.
  - `matches`: a string is a regular expression the result must match; an object must match as
    `toMatchObject` does (every key given, arrays element by element).
  - `throws`: `{ "name", "code"?, ... }`: the error class (`RangeError` is `ValueError` in
    Python) and the properties the error must have; `null` means the property is absent.
    `message` is compared with the error message.

Special values, anywhere in `args`, `opts` and the outcome:

- `{ "$num": "NaN" | "Infinity" | "-Infinity" | "-0" }`: numbers JSON cannot write.
- `{ "$at": n }`: an offset into the case's text (the first argument), in UTF-16 code units.
- `{ "$shape": shape }`: a schema both suites can build, for cases that need a validator.
  `shape` is `"number"`, `"string"`, `"boolean"` or `"null"`, `[shape]` for an array of it,
  `{ "key": shape, ... }` for an object, or `{ "$min": n }` for a number at least `n`. A mismatch
  is an issue `expected <shape>` at the value's path. TypeScript builds a Standard Schema from it
  (`test/shape.ts`), Python a validator function that raises `SchemaMismatch`.

- `{ "$count": "chars" | "length" | "graphemes" }`: a `countTokens` function counting code points,
  UTF-16 code units (`text.length`; Python: `utf16_len`) or grapheme clusters, so chunk cases have
  exact budgets.
- `{ "$regex": source }`: a regular expression (`new RegExp(source)`, Python
  `re.compile(source)`); only syntax both languages read the same way.
- `{ "$trusted": text }`: `trusted(text)`, for `safePrompt` substitutions.
- `{ "$http": { "status", "headers", "body" } }`: an `LlmmendHttpError` with that response, as the
  error fixtures are read.
- `{ "$event": { "message", "raw" } }`: a stream `error` event (Python: `ErrorEvent`).

`safePrompt` cases give the template as its first argument, an array of the literal parts (what a
tag function receives), and the substitutions after it. Python runs each case twice: as a
`str.format` template with the parts joined by numbered fields, and on 3.14 as a t-string
(`string.templatelib.Template`).

Offsets (`at`, `start`, `end`, and `$at`) are written as TypeScript reports them, in UTF-16 code
units. Python reports code points (ADR 0007), so its runner converts them against the case's text
before comparing; cases keep their emoji.

A case only one language can express (a validator library, a type-level check, a property test)
stays in that language's suite, with a comment saying why.

### Readers

- TypeScript: `test/cases.ts` (`cases(name)`, `expectCase(fns, case)`, `named(list)` for
  `it.each`).
- Python: `python/tests/fixtures.py` (`load(name)`, `check(module, case)`, `params(list)` for
  `pytest.mark.parametrize`).
