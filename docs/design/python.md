# Python port design pass

Date: 2026-12-15. Scope: issue #20 as reopened on 2026-12-15. The comment's revised decisions are
settled: same repository under `python/`, tests read the existing fixture corpus directly, parity
with `llmmend@0.6.0`, sync and async streams as paired functions, Python 3.11–3.15 (3.15 added by the maintainer's
decision of 2026-12-15 on issue #122, Q5), zero
dependencies, uv / ruff / mypy strict / pytest + hypothesis, and a `py-v<version>` tag release with
PyPI Trusted Publishing, as in `nightlightmare/russkit` (its ADRs 0013–0016). The issue body's
"Decided" section stands where the comment does not override it (Python 3.11+, `model=` by duck
typing, README in three languages with translations in `docs/`).

This file is the full question log of the design pass, followed by the specification the slices
implement (part 2). The maintainer pre-approved every recommended answer. Where a recommendation
would have broken a library principle, the compliant option was adopted instead and the entry says
so (**Principle override**). Hard-to-reverse decisions are recorded in ADRs 0004–0009.

There is no `docs/spec.md` in this repository. The principles below are collected from the README,
`docs/api.md`, `GLOSSARY.md`, ADRs 0001–0003 and the spec issues (#2, #15–#19, #21, #22):

- **P1 zero dependencies**: no runtime dependency, nothing imported from an SDK; Providers and SDKs
  are recognised by shape.
- **P2 size budgets**: every module has a budget for its typical import, and the full subpath has
  its own, larger entry (`size-limit` in `package.json`). Importing one function must not pull in
  other modules.
- **P3 independent modules**: six modules imported by subpath, names unique across the package, the
  root re-exports everything at no cost.
- **P4 bad input is a result, not an exception**: `extractJson`, `parsePartialJson`,
  `extractTag`, `estimateCost`, `toUsage` and `classifyError` never throw; a Provider error
  mid-stream is an `error` event followed by `done`; `done` arrives exactly once and last.
- **P5 closed unions** (ADR 0002): `Issue['code']`, `ExtractError`, `StopReason`,
  `LlmEvent['type']`, `ErrorKind`, `LlmmendError['code']` are closed; adding a member is a minor
  release.
- **P6 provider-neutral events** (ADR 0001): `index` is the Block, one answer per stream, stateful
  adapters created per stream, unknown events surface as `other`.
- **P7 docs languages** (ADR 0003): README and API reference in English, Simplified Chinese and
  Russian, translations in `docs/`, translations change in the same PR; everything else English.
- **P8 tested against real data**: a corpus of broken Replies and recorded Provider streams, with
  property-based tests and 100 % coverage of the riskiest files (`scanner.ts`, `decoder.ts`).
- **P9 parity** (issue #20): the Python package behaves like the TypeScript one; both pass the same
  fixtures.

Measured on `main` (310ad02): the TypeScript sources are 4,312 lines; the fixture corpus
(`test/fixtures/`) is 2.5 MB: 159 Replies with `.expected.json`, 34 recorded or synthetic SSE
streams with event snapshots in `test/sse/__snapshots__/`, 21 error responses, the chunk
calibration corpus and exact token counts. Node 24 in this environment ships ICU 78.3 with
Unicode 17.0; CPython 3.11 has Unicode 14.0, 3.12 has 15.0, 3.15.2 has 17.0 and the new
`unicodedata.iter_graphemes`.

Each entry: **Q** the question, **Options**, **A** the adopted answer, **Why** one line.

## Part 1: questions and answers

### A. Layout, versions, tooling

**1. Q:** Where does the port live?
Options: (a) a separate repository with a shared fixtures repository (the issue body); (b) this
repository under `python/`.
**A:** (b), settled by the comment: `python/pyproject.toml`, `python/uv.lock`,
`python/src/llmmend/`, `python/tests/`, `python/scripts/`, `python/README.md`,
`python/CHANGELOG.md`, `python/LICENSE` (a copy of the root `LICENSE`: a wheel can only include
license files inside the project directory, as in russkit).
**Why:** one PR changes behaviour, fixtures and both implementations together (P9). ADR 0004.

**2. Q:** What is the package's import layout?
Options: (a) one flat module per TypeScript subpath (`llmmend/json.py`); (b) a package per large
module with private submodules, plain modules for the small ones.
**A:** (b): packages `llmmend/json/`, `llmmend/sse/` (with `sse/providers/`) and `llmmend/chunk/`,
each `__init__.py` re-exporting from private `_*.py` files that mirror the TypeScript files;
modules `llmmend/prompt.py`, `llmmend/cost.py`, `llmmend/retry.py`; shared private modules
`llmmend/_errors.py`, `llmmend/_usage.py`, `llmmend/_wire.py`, `llmmend/_text.py`; `py.typed`.
**Why:** a file-for-file mirror keeps ports of later TypeScript changes mechanical; small modules
gain nothing from a package.

**3. Q:** Does the subpackage name `llmmend.json` clash with the standard library's `json`?
**A:** No. Absolute imports mean `import json` inside llmmend is always the standard library. The
only clash is in user code that writes `from llmmend import json`; the READMEs always show
`from llmmend.json import extract_json`.
**Why:** the module names must match the TypeScript subpaths (P3, P9).

**4. Q:** What does the root package `llmmend` do?
Options: (a) eagerly import every module and re-export (russkit); (b) re-export lazily through a
module-level `__getattr__` (PEP 562), with the imports repeated under `if TYPE_CHECKING:` for type
checkers and `__all__` listing every name.
**A:** (b). `from llmmend import extract_json` works and is typed, and `import llmmend.json` does
not load `sse`, `chunk` or the others. **Principle override:** the scope asks to mirror russkit,
whose root is eager (option a); that would break P2, so the lazy root is adopted.
**Why:** in Python, importing `llmmend.json` always runs `llmmend/__init__.py`; an eager root would
make every import load the whole package, which breaks P2's "importing one function does not pull
in other modules". ADR 0004.

**5. Q:** Which Python versions?
**A:** `requires-python = ">=3.11"`; classifiers 3.11, 3.12, 3.13, 3.14, 3.15 and `Typing ::
Typed`; CI runs pytest on each of them and on free-threaded 3.14t, and the full checks on 3.14.
**Why:** the comment on #20 settled 3.11–3.14; on 2026-12-15 the maintainer added 3.15 (released
October 2026), as russkit tests it (comment on issue #122), so it also runs the
`unicodedata.iter_graphemes` cross-check (Q57). 3.14t costs one matrix entry and backs the "no
global mutable state" claim (Q85).

**6. Q:** Tooling?
**A:** As russkit (ADR 0013 there): uv with `uv.lock` and `uv sync --locked`; build backend
`uv_build` (`>=0.13.10,<0.14`); ruff lint (`E W F I B UP SIM RUF PT C4 PIE RET N D`, line length
100, pydocstyle with `D203`/`D213` off) and `ruff format`; mypy `--strict` with
`python_version = "3.11"` over `src` and `tests`; pytest with hypothesis; coverage.py with branch
coverage. llmmend adds pyright (`pyright[nodejs]`, so no Node download at run time) over
`tests/typing/` only (Q20).
**Why:** settled; pyright is what VS Code users run, and it narrows unions differently from mypy
(Q19).

**7. Q:** Versioning?
**A:** Independent of npm. The first real version is `0.1.0` (`0.0.1` only reserved the name).
`python/CHANGELOG.md` is kept by hand (changesets is npm-only); the README states which npm version
the behaviour matches ("the behaviour of `llmmend` 0.6.0 on npm"). A Python-only PR needs no
changeset; a PR that changes behaviour in both languages adds a changeset and a Python changelog
line.
**Why:** russkit's ADR 0013; the two packages release on their own schedules.

**8. Q:** What goes into the wheel and sdist?
**A:** `src/llmmend`, `README.md`, `LICENSE`, `pyproject.toml`. Not the fixtures, tests, scripts or
the README translations. The npm package already ships only `dist` and the two `llms` files, so
neither `python/` nor the fixtures reach npm.
**Why:** the fixtures are test data (2.5 MB).

### B. Fixtures: the parity contract

**9. Q:** Where is "the existing `fixtures/`" the Python tests read?
Options: (a) move `test/fixtures/` and the SSE snapshots to a root `fixtures/` as russkit has;
(b) read them where they are: `test/fixtures/` and `test/sse/__snapshots__/`.
**A:** (b). The root `fixtures/` only holds `requests/` (the bodies the recording script sends);
the corpus is `test/fixtures/`, which six scripts, the Vite loader (`test/fixtures.ts`, needed
for WebKit), the drift check and `fixtures/requests/README.md` point to. Python reads
`../test/fixtures` and `../test/sse/__snapshots__` relative to `python/`.
**Why:** "read the existing fixtures directly" with no move keeps the TypeScript tooling untouched;
moving 500 files buys nothing a path constant does not. ADR 0005.

**10. Q:** Which existing files form the shared contract, and how does Python read each?
**A:**

- `llm-replies/{extract,real}-*.txt` + `.expected.json` → `extract_json(text, **options)`;
  `repair-*` → `repair_json`. Values compared after `json.loads` of the expectation, issues as code
  lists, errors as codes. `options` keys are converted to snake_case.
- `sse/<dir>/<case>.sse` → `stream_llm` (and `astream_llm`) with the Provider the directory
  belongs to; the events, converted to the TypeScript JSON shape (`to_wire`, Q24), must equal
  `test/sse/__snapshots__/<dir>/<case>.json`.
- `errors/<provider>/<case>.json` → `classify_error(LlmmendHttpError(...))`.
- `chunk/counts`, `chunk/corpus`, `chunk/repo` → the parity files of Q14.
- `*.meta.json` are ignored by both suites' assertions.

**Why:** these are already language-neutral; only the expectations kept inside TypeScript tests
need a new home (Q11).

**11. Q:** Where do the expectations that live only inside TypeScript tests go?
Options: (a) Python copies them; (b) move them into shared JSON files both suites read.
**A:** (b), slice by slice: the Provider of each SSE directory (`test/fixtures/sse/providers.json`),
the expected kind of each error fixture (`test/fixtures/errors/expected.json`), and table-like
call cases (`test/fixtures/cases/<module>.json`: tags, code blocks, error positions, coerce,
partial parsing, SSE parsing, serve encoding, chunk, prompt, cost, retry). The TypeScript test
that held them reads the file in the same PR.
**Why:** a copy drifts; a shared file is the contract (P9). ADR 0005.

**12. Q:** What format do the call-case files use?
**A:** russkit's ADR 0014 format, adapted: `{ "call", "args", "opts"?, outcome }` with `call` the
TypeScript name (Python converts to snake_case and the `Async` suffix to the `a` prefix), `opts`
the options object (Python: keyword arguments, nested keys snake_case too), and exactly one
outcome: `returns` (deep equality with the TypeScript result as JSON; Python compares
`to_wire(result)`), `matches` (an object subset, or a regular expression for a string), or
`throws` (`{ "name": "LlmmendJsonError", "code": "unparseable" }` or `{ "name": "TypeError" }`;
Python maps `RangeError` to `ValueError`, everything else by name). Special numbers use `$num` as
in russkit. A case only one language can run stays in that suite with a comment.
**Why:** proven in russkit; comparing in the TypeScript JSON shape needs no per-case mapping.

**13. Q:** Offsets in the expectations are UTF-16 indices (TypeScript) but Python offsets are code
points (Q37). How do shared cases with non-BMP text work?
**A:** The Python runner converts the expected `at`, `start` and `end` fields (and the `at` in
error messages' outcomes) from UTF-16 to code point indices against the case's text argument
before comparing. A field is converted only when the case's text has a character above U+FFFF.
**Why:** keeps emoji in shared cases, which is where offset bugs live.

**14. Q:** How is parity checked where TypeScript computes the expectation (token estimates,
chunks)?
Options: (a) Python uses `tiktoken` to check its own accuracy; (b) TypeScript writes generated
parity files that Python must match exactly.
**A:** (b). `scripts/parity.mjs` (new, `pnpm parity`) writes
`test/fixtures/chunk/estimates.json` (every tokenizer × every corpus text, whole and in windows of
600 and 1,000 code points every half window, plus every Reply in `llm-replies/`) and
`test/fixtures/chunk/chunks.json` (chosen texts × configurations → `start`, `end`, `tokens`,
`index`, `oversized`, `headings`, offsets in code points). A TypeScript test fails when the files
are stale; Python asserts equality.
**Why:** equal estimates make TypeScript's measured accuracy hold for Python without a tokenizer
dependency, even in dev.

**15. Q:** What stays per language?
**A:** Property-based tests (fast-check and hypothesis mirror each other, Q75), type-level tests,
source-shape tests (`ReadableStream`, `Response` in TypeScript; iterables, httpx/requests/aiohttp
shapes in Python), async-validator and Standard Schema tests, unit conversions (seconds), the
grapheme conformance test (Q57), and anything about `bigint`, `Headers`, `AbortSignal` or
t-strings.
**Why:** these test the language binding, not the behaviour.

### C. Python API conventions

**16. Q:** Naming?
**A:** snake_case functions and fields, CapWords classes (`SSEEvent`, `LlmmendError`), string
values unchanged (`'stripped_wrapper'`, `'openai-responses'`, `'max_tokens'`). Option names are the
snake_case of the TypeScript names. Renames where the TypeScript name is a Python keyword or
builtin: `truncateToTokens(text, max, { from })` → `truncate_to_tokens(text, max_tokens, *,
cut=...)`; the `coerced` Issue's `from`/`to` → `from_type`/`to_type`; `extractJsonOrThrow` →
`extract_json_or_raise`.
**Why:** russkit's ADR 0015 rule; keywords and shadowed builtins are the only exceptions.

**17. Q:** How are async twins named?
Options: (a) `_async` suffix (`extract_json_async`, mirroring `extractJsonAsync`); (b) `a` prefix
(`astream_llm`, as the comment settles for streams).
**A:** (b) everywhere: `aextract_json`, `aparse_sse`, `astream_llm`, `astream_text`,
`acollect_text`, `astream_json`, `astream_tool_calls`, `aserve_sse`. The fixture runner maps a
TypeScript `…Async` call to the `a` prefix.
**Why:** one rule for the whole package; the comment fixes the prefix for streams.

**18. Q:** How are options passed?
**A:** Keyword-only arguments with the TypeScript defaults; the main input stays positional and is
positional-only where a later keyword could collide (`truncate_to_tokens(text, max_tokens, /, *,
...)`). Required options are required keywords (`chunk_text(text, *, max_tokens)`). Option
structures that callers write as literals (`Prices`, `ChunkDocument`) are `TypedDict`s.
**Why:** russkit's ADR 0015; keyword-only options can grow without breaking calls.

**19. Q:** Results and events: `TypedDict` or dataclasses?
Options: (a) `TypedDict`s, like the TypeScript plain objects, JSON-ready; (b) frozen dataclasses
(`frozen=True, slots=True, kw_only=True`) discriminated by a `Literal` field (`type`, `ok`,
`done`), unions as type aliases.
**A:** (b). Every event, result and record is a frozen dataclass; the discriminant has a default
and `init=False`, so `TextEvent(index=0, text="Hi")` builds an event. Verified on mypy 2.4.1 and
pyright 1.1.414: both narrow `ev.type == "text"` and `match ev: case TextEvent(text=t)`; mypy also
narrows `if res.ok:` but pyright does not (it narrows `res.ok is True`, `res.ok == True` and
`match`). The README uses `if res.ok:` (as the issue's README draft does) and the typing tests pin
which forms work in each checker; the docs mention the pyright form.
**Why:** attribute access and `match` are what Python users expect (the README draft already
writes `ev.type == "text"`); `TypedDict` events would need `ev["type"]` and give no immutability.
The JSON shape comes from `to_wire` (Q24). ADR 0006.

**20. Q:** How are the types tested?
**A:** `python/tests/typing/` holds files that must type-check (narrowing, `model=` inference,
custom adapters) and that are checked by mypy (as part of `files`) and pyright (`uv run pyright
tests/typing`). Expected errors are marked `# type: ignore[code]` with `warn_unused_ignores`, so a
missing error fails too.
**Why:** the TypeScript suite has type-level tests; the Python ones must cover both common
checkers.

**21. Q:** Sequences in results: lists or tuples?
**A:** Fields of frozen dataclasses hold tuples (`issues`, `headings`, `schema_issues`, `path`,
`tool_calls`, `missing`); functions that return a collection return a `list` (`extract_all_json`,
`extract_all_tags`, `extract_code_blocks`, `chunk_text`, `chunk_documents`). Parsed JSON values are
always `dict` and `list`.
**Why:** frozen records should be immutable and hashable; returned collections are the caller's to
modify, as with `re.findall`.

**22. Q:** What type does an unvalidated JSON value have?
Options: (a) a recursive `JsonValue` alias; (b) `Any`.
**A:** (b), as `json.loads` returns. With `model=`, the value has the validator's output type.
**Why:** `JsonValue` forces an `isinstance` before every index; TypeScript's `unknown` has no
ergonomic Python equivalent. `JsonValue` is still exported for annotations.

**23. Q:** Optional fields: what replaces TypeScript's absent properties?
**A:** `None`, except `custom` (`bool = False`) and `oversized` (`bool = False`), which are `true`
or absent in TypeScript, and `missing` (empty tuple).
**Why:** `if call.custom:` reads naturally; `None` would be a third state with no meaning.

**24. Q:** How does a Python value become the JSON the TypeScript package produces (for serving,
logging and fixture comparison)?
**A:** A public `to_wire(value)` (exported from `llmmend.sse` and the root) converts any llmmend
dataclass, recursively through lists, tuples and dicts, to the TypeScript JSON shape: camelCase
keys (`args_delta` → `argsDelta`, `from_type` → `from`), fields equal to their default omitted
(`None`, `False`, `()`), tuples as lists, and `retry_after` (seconds) as `retryAfter` in
milliseconds. Anything else passes through unchanged.
**Why:** a browser using the TypeScript `parseSSE` and `LlmEvent` type must read events from a
Python server unchanged; the same function makes snapshots comparable (Q10). ADR 0006.

**25. Q:** Do Python callers need the reverse, wire JSON to events?
**A:** Not in 0.1.0: deferred until users ask. A Python client of a llmmend server can read the
JSON as dicts.
**Why:** no TypeScript counterpart; easy to add later without breaking anything.

### D. Errors

**26. Q:** What is the exception hierarchy?
**A:** `LlmmendError(Exception)` with `code: LlmmendErrorCode`; `LlmmendJsonError(LlmmendError,
ValueError)` with `issues`, `schema_issues`, `at`, `line`, `column` (`None` when absent);
`LlmmendHttpError(LlmmendError)` with `status: int`, `headers: Mapping[str, str]` (lower-case
names), `body: str`. Codes and messages as in TypeScript (`"Cannot extract JSON: unparseable at
line 5, column 8\n<snippet>"`). Exported from `llmmend.json`, `llmmend.sse` and the root, as in
TypeScript.
**Why:** same codes (P5); `ValueError` as a base is what `json.JSONDecodeError` users expect.
TypeScript's unique `name` per class (for two loaded copies) has no Python counterpart.

**27. Q:** Which built-in exceptions does llmmend raise for misuse?
**A:** `TypeError` for an argument of the wrong kind (a sync function given an async iterable, a
`None` substitution in `safe_prompt`, an SSE field with a line break, a bad `retry`), `ValueError`
where TypeScript throws `RangeError` (none today). Nothing else is wrapped: an exception from the
caller's source or validator propagates unchanged, except the validation failures of Q30.
**Why:** mirrors TypeScript's `TypeError`s; Python's convention for bad arguments.

**28. Q:** Is `asyncio.CancelledError` ever caught?
**A:** Never caught, converted or suppressed anywhere; `classify_error(CancelledError())` returns
`aborted`.
**Why:** swallowing cancellation breaks task groups and timeouts.

### E. `llmmend.json`

**29. Q:** How is a schema passed?
**A:** `model=`, as decided in the issue body: an object with `model_validate` (a Pydantic v2
model) is called through it; an object with `validate_python` (a Pydantic `TypeAdapter`) through
that; any other callable `(value) -> T` is the validator. `TypedDict` and plain classes are not
accepted (they check nothing at runtime). Overloads give `ExtractResult[T]` from the validator's
return type (verified with mypy and pyright: a Pydantic-like class, a function, no model).
**Why:** settled in #20; duck typing keeps P1.

**30. Q:** How does a validator say "rejected", and with which issues?
**A:** By raising `ValueError` or `TypeError` (Pydantic's `ValidationError` is a `ValueError`).
Issues are `SchemaIssue(message, path)`: from `errors()` when the exception has it (Pydantic:
`loc` → `path`, `msg` → `message`), from `issues` when it is llmmend's `SchemaMismatch`, else one
issue with `str(exc)` and an empty path. Other exceptions propagate. llmmend exports
`SchemaMismatch(ValueError)` (`SchemaMismatch(issues)`), so a hand-written validator can report
paths and benefit from `coerce`.
**Why:** a `KeyError` from a buggy validator must not become `schema_mismatch`; paths are what
`coerce` needs (P4 stays: bad input is still a result).

**31. Q:** Async validators?
**A:** `aextract_json` awaits a validator that returns an awaitable (detected with
`isinstance(result, collections.abc.Awaitable)`, not `inspect`). The sync functions close the
coroutine (no "never awaited" warning) and raise `LlmmendError("async_schema")` naming
`aextract_json`, as TypeScript does. The same applies to `tools` in `collect_text` /
`acollect_text` and to `stream_json` / `astream_json`.
**Why:** parity with `async_schema`.

**32. Q:** Functions and names?
**A:** `extract_json`, `aextract_json`, `extract_json_or_raise`, `extract_all_json`,
`repair_json`, `parse_partial_json`, `extract_tag`, `extract_all_tags`, `extract_code_blocks`, plus
the types (part 2). `extract_all_json` and `extract_json_or_raise` have no async twin, as in
TypeScript (an async validator raises `async_schema`).
**Why:** parity; async twins can be added later as minor changes.

**33. Q:** What does `repair_json` return?
**A:** `RepairedJson(json, issues)`; `json` is `json.dumps(value, ensure_ascii=False,
separators=(",", ":"))` with lone surrogates escaped as JavaScript's `JSON.stringify` does. The
text is valid JSON with the same value as TypeScript's, not the same bytes: numbers are printed by
Python (`1.0` stays `1.0`, `1e16` is `1e+16`) and keys keep their order (JavaScript moves
integer-like keys first). Fixtures compare values, so both pass.
**Why:** reproducing V8's number printing buys nothing a caller can observe after parsing.

**34. Q:** How are numbers read?
**A:** An integer literal becomes an `int` (exact), anything else a `float`, as `json.loads` does
(`-0` → `0`, `-0.0` → `-0.0`, `1e400` → `inf`). An integer literal longer than Python's
`sys.get_int_max_str_digits()` (4,300 by default) becomes a `float` (±`inf`, which is what
TypeScript gives for it) instead of raising `ValueError`. Hex, leading `+` or other forms the
TypeScript parser accepts convert with JavaScript `Number()` semantics.
**Why:** exact integers are the Python norm; the parser must never raise (P4).

**35. Q:** The TypeScript parser is a recursive descent with a 512 depth limit. Python's default
recursion limit is 1,000 frames and a descent uses two per level. How is `max_depth` kept?
**A:** The Python parser keeps an explicit stack (no recursion). `max_depth` stays at 512; 10,000
levels of nesting give `max_depth`, never `RecursionError`, whatever the caller's stack depth.
**Why:** P4; a recursion limit depends on the caller.

**36. Q:** "No regexes in the JSON hot path" (#2): does it hold in Python?
**A:** Adjusted: Python may use `re` and `str.find` for linear token scans (string bodies,
whitespace, digits), because a per-character Python loop is 50–100× slower than V8. Every pattern
must be linear (no nested quantifiers, no backtracking over the same text); the hypothesis and
timing tests of Q75–Q76 guard it. Behaviour stays that of the TypeScript scanner.
**Why:** the rule exists against ReDoS and unpredictable time; linear patterns keep both
properties. This amends an implementation decision of #2, not a principle: P4 and P8 still hold.

**37. Q:** What do `at`, `start` and `end` count?
Options: (a) UTF-16 code units, like TypeScript; (b) code points, Python's `str` indices.
**A:** (b) everywhere (Issue `at`, result `at`, error `at`, tag and code block spans, chunk
spans), so `text[start:end]` is the span and `text[at]` the character. `line` and `column` are
identical in both languages (TypeScript already counts columns in code points). Shared cases are
converted (Q13). Consequence: `pick="largest"` compares Candidates by code points, so a Reply with
two Candidates whose sizes differ by less than their count of astral characters may pick
differently; no fixture has that, and the docs mention it.
**Why:** an offset that cannot index the string is a bug magnet. ADR 0007.

**38. Q:** JavaScript and Python regular expressions and string methods differ (`\s`, `\d`, `\w`,
`.`, `trim`). Which semantics does the port follow?
**A:** JavaScript's, spelled out: `llmmend/_text.py` defines the JavaScript whitespace class
(`[\t\n\v\f\r \xa0  -     　﻿]`), ASCII digits and word
characters, `.` as `[^\n\r  ]`, and `js_trim`. Ported patterns never use bare `\s`,
`\d`, `\w`, `\b` or `.`; a ruff-independent test greps the sources for them.
**Why:** Python's `\s` also matches U+001C–U+001F and U+0085 and misses U+FEFF; `\d` matches all
Unicode digits; parity (P9) depends on these. ADR 0007.

**39. Q:** Issue records?
**A:** One frozen dataclass `Issue(code, at=None, detail=None, closed=None, path=None,
from_type=None, to_type=None)` with `code: IssueCode` (a `Literal` of the eleven codes); each code
fills the fields the TypeScript variant has.
**Why:** eleven classes for one field each is ceremony; `match issue.code` covers the use.

**40. Q:** Extraction results?
**A:** `ExtractResult[T] = JsonOk[T] | JsonSchemaMismatch | JsonFailure`: `JsonOk(ok=True, value,
repaired, issues, raw)`, `JsonSchemaMismatch(ok=False, error="schema_mismatch", issues,
schema_issues, value)`, `JsonFailure(ok=False, error: Literal["not_found", "unparseable",
"truncated", "max_depth"], issues, at=None)`. `parse_partial_json` returns `PartialJson(value,
complete)` with `value` `None` until an object or array starts (a top-level `null` is never a
Candidate, so `None` is unambiguous).
**Why:** the TypeScript union, one class per variant, so `match` and narrowing work.

**41. Q:** Tags and code blocks?
**A:** `extract_tag(text, name, *, pick="last") -> TagOk | TagTruncated | TagNotFound`;
`extract_all_tags(text, name=None) -> list[Tag]`; `Tag(name, value, attributes, start, end)` with
`attributes: Mapping[str, str]` (a read-only `MappingProxyType`); `extract_code_blocks(text, *,
lang=None) -> list[CodeBlock]`, `CodeBlock(lang, info, code, start, end, complete)`.
**Why:** parity; a frozen record should not hold a mutable dict.

**42. Q:** `coerce` with Pydantic, which already coerces `"42"` to `42` in lax mode?
**A:** Unchanged semantics: coercion runs only when the validator rejects the value, at the paths
its issues name, and keeps a change only when the issue at that path goes away. With Pydantic in
lax mode it rarely triggers; in strict mode or with other validators it does what TypeScript does.
The number pattern is ASCII (`-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?`), converted
to `int` or `float` as Q34.
**Why:** parity; the feature is about the validator's verdict, not its library.

### F. `llmmend.sse`: sources, sync and async

**43. Q:** What can a stream function read?
Options: (a) iterables of bytes only; (b) iterables plus the response objects of common HTTP
clients, recognised by shape.
**A:** (b). The sync functions take an `Iterable[bytes | str]` or a response with `status_code`
and `iter_bytes()` (httpx) or `iter_content()` (requests, read with `chunk_size=None`). The async
functions take an `AsyncIterable[bytes | str]` or a response with `aiter_bytes()` (httpx), an
async `iter_bytes()` (the Anthropic and OpenAI SDKs' streaming responses), or `status` and
`content.iter_any()` (aiohttp). A response whose status is not 2xx raises `LlmmendHttpError` before
any event, with the body read (`read()`/`aread()`, `.text`, `await text()`, decoded with
replacement). A sync function given an async iterable, or the reverse, raises `TypeError` naming
the twin. A bare `bytes` or `str` is one chunk. `parse_sse` / `aparse_sse` take iterables only, as `parseSSE` takes streams only.
**Why:** settled ("requests, httpx, SDK streams"); matches `streamLlm(response)` and its HTTP
error (P4) without importing any client (P1). ADR 0008.

**44. Q:** "SDK streams": do the SDKs' parsed event objects (`client.messages.create(stream=True)`)
count?
Options: (a) only their raw byte streams (`with_streaming_response`, which exposes
`iter_bytes()`); (b) also parsed SDK events, converted with `model_dump()`.
**A:** (a) for 0.1.0; (b) deferred until users ask.
**Why:** `model_dump()` renames and drops fields, so adapters would read something other than the
wire format the fixtures and the drift check pin (P8, P9).

**45. Q:** Should the async functions accept sync iterables for convenience?
**A:** No: `TypeError`.
**Why:** a sync `requests` iterator inside an event loop blocks it; the error says so.

**46. Q:** How are sync and async pairs kept identical?
**A:** A sans-I/O core: the line decoder, the event builder, the adapters, the stream state
machine (`done` once and last, `error` then `done`), tool call assembly, `stream_json`'s
incremental scan and `serve_sse`'s encoder are plain classes fed one chunk or event at a time.
Each public function is a thin sync or async loop around them; every fixture test runs both twins.
**Why:** two copies of the logic would drift; 100 % coverage stays reachable.

**47. Q:** Which event loops are supported?
**A:** Any: the async functions only `async for` and `await` on the caller's objects, and
`llmmend.sse` never imports `asyncio` (an import-isolation test checks it), so they run under
asyncio, trio and anyio. The only exception is `aserve_sse(keep_alive=...)`, which needs asyncio
(Q53).
**Why:** the TypeScript package runs on every runtime; the Python analogue is every event loop.

**48. Q:** What replaces `AbortSignal`?
**A:** Python's own mechanisms, no `signal` option: stop iterating and close the generator
(`close()` / `aclose()`), or cancel the task (`asyncio.timeout`, task groups). llmmend never
catches `CancelledError` (Q28).
**Why:** an option nobody in Python would use; cancellation is built into the language.

**49. Q:** Cleanup rules?
**A:**

- Every llmmend generator closes the iterator it pulls from when it is closed, raises or ends
  early: `close()` on a sync iterator, `aclose()` on an async one, if it has the method. An
  exception from that cleanup is suppressed only while another exception is propagating.
- llmmend never closes a response object it was given; the caller's `with client.stream(...)`
  (httpx), `with requests.post(..., stream=True)` or `async with session.post(...)` owns the
  connection, and the docs always show that block.
- In CPython a `break` out of a sync `for` closes the generator at once. A `break` out of `async
  for` leaves an async generator to the event loop's finaliser, so the docs recommend
  `contextlib.aclosing(astream_llm(...))` where prompt cleanup matters.

**Why:** mirrors "leaving the loop early cancels the source" without taking over the caller's
connection.

**50. Q:** Events, Providers and adapters?
**A:** `SSEEvent(event, data, id=None, retry=None)` (`retry` stays the wire value in
milliseconds). Events: `TextEvent`, `ReasoningEvent(redacted=None)`,
`ReasoningSignatureEvent(item_id=None)`, `ToolCallStartEvent(custom=False, item_id=None)`,
`ToolCallDeltaEvent(args_delta)`, `UsageEvent` (flat token fields), `DoneEvent(stop_reason,
raw_stop_reason=None, response_id=None)`, `ErrorEvent(message, raw)`, `OtherEvent(raw: SSEEvent)`;
`LlmEvent` is their union; `StopReason`, `ProviderName` are `Literal`s; `Provider = ProviderName |
ProviderAdapter`; `ProviderAdapter` is a `Protocol` with `name: str` and `create() ->
Callable[[SSEEvent], Sequence[LlmEvent]]`, as ADR 0001 describes. An unknown Provider name raises
`LlmmendError("unknown_provider")`.
**Why:** ADR 0001 as is; snake_case fields.

**51. Q:** JSON in event payloads: `json.loads` accepts `NaN`, `Infinity` and `-Infinity`, which
`JSON.parse` rejects.
**A:** Adapters parse with `json.loads(data, parse_constant=...)` raising on those constants, so a
payload JavaScript rejects becomes `other` in both languages.
**Why:** P9; the same rule for every `JSON.parse` port.

**52. Q:** Decoding?
**A:** `codecs.getincrementaldecoder("utf-8")(errors="replace")` (the same maximal-subpart
replacement as `TextDecoder`), a leading BOM removed once, CR, LF and CRLF line ends with a CR at a
chunk's end handled as in `decoder.ts`. 100 % line and branch coverage for `sse/_decoder.py`.
**Why:** P8, mirrors the TypeScript threshold.

**53. Q:** What does `serve` become?
Options: (a) helpers per framework (Starlette, Flask, Django); (b) a framework-agnostic generator
of SSE bytes plus the headers to send.
**A:** (b): `serve_sse(source) -> Iterator[bytes]` and `aserve_sse(source, *, keep_alive=None) ->
AsyncIterator[bytes]`, `encode_sse(item) -> bytes` for one event, and `SSE_HEADERS` (a read-only
mapping: `content-type: text/event-stream`, `cache-control: no-cache`, `x-accel-buffering: no`).
Items are encoded as `createSSEStream` does: an `SSEMessage(data, event=None, id=None,
retry=None)` is an event; any other item is `data`. A `str` goes as is; an llmmend dataclass goes
as `to_wire` JSON; a Pydantic model (`model_dump`) as its JSON; anything else through
`json.dumps(..., ensure_ascii=False, separators=(",", ":"))` (Python `None` → `null`).
Multi-line data becomes several `data:` lines. An `event` or `id` with a line break, a negative or
non-integer `retry`, or a `bool` `retry` raises `TypeError`; an exception from the source
propagates. The docs show Starlette/FastAPI (`StreamingResponse`), Flask (`Response`), Django
(`StreamingHttpResponse`) and aiohttp (`StreamResponse.write`).
**Why:** settled by the comment; every Python framework streams an iterator of bytes, so one
generator serves all of them without depending on any (P1). ADR 0008.

**54. Q:** `keep_alive`?
**A:** Seconds (`float | None`, default off; `0` is off too, a negative value raises `ValueError`), async only. After that long without an item,
`aserve_sse` yields `b":\n\n"`. It keeps one pending `anext()` task across keep-alive ticks
(`asyncio.wait` with a timeout, never `wait_for`, which would cancel the source mid-item); on
close it cancels that task and closes the source. It imports `asyncio` lazily and therefore needs
an asyncio loop. `serve_sse` has no keep-alive: a sync generator cannot yield while blocked on its
source; the docs point to `aserve_sse`.
**Why:** seconds are Python's unit; cancelling the source on every tick would break it.

**55. Q:** What happens when the client disconnects?
**A:** The framework stops iterating and closes (or cancels) the generator; `aserve_sse` and
`serve_sse` close their source (Q49), so `astream_llm` stops reading upstream. The docs' FastAPI
example opens the upstream request inside the generator, so leaving it closes the connection.
**Why:** mirrors "the stream calls `return()` on the source".

### G. `llmmend.chunk`

**56. Q:** Grapheme clusters: TypeScript uses `Intl.Segmenter`. What does Python use?
Options: (a) `unicodedata.iter_graphemes` (3.15+ only); (b) a third-party package (breaks P1); (c)
an own UAX #29 implementation with tables generated for a pinned Unicode version.
**A:** (c), pinned to Unicode 17.0.0, the version of Node 24's ICU (78.3) and of CPython 3.15.
`python/scripts/gen_graphemes.py` downloads `GraphemeBreakProperty.txt`, `emoji-data.txt` and
`DerivedCoreProperties.txt` (for `Indic_Conjunct_Break`) of that version and writes
`chunk/_graphemes_data.py` (range tables, checked in). The segmenter takes a fast path for runs
that need no rules (ASCII and other characters with property `Other` followed by the same).
**Why:** the only zero-dependency option on 3.11–3.14; pinning makes results independent of the
Python version. ADR 0007.

**57. Q:** How is the segmenter tested?
**A:** Against `GraphemeBreakTest.txt` 17.0.0, vendored under `python/tests/data/` with its
Unicode license header; on Python 3.15+ a hypothesis test compares it with
`unicodedata.iter_graphemes` when `unicodedata.unidata_version == "17.0.0"`; 100 % line and branch
coverage for `chunk/_graphemes.py`.
**Why:** the conformance file is the standard's own oracle.

**58. Q:** `estimate_tokens` must give exactly TypeScript's numbers. What differs?
**A:** Three things, all handled: "other" characters are counted in UTF-16 code units (as
`text.length` does), as is the `counted` total of matched runs; the final rounding is JavaScript's
`Math.round` (half up, computed exactly as `floor(x)` plus one when `x - floor(x) >= 0.5`, not
Python's banker's `round`); the run pattern is translated with JavaScript's classes (Q38) and
`\k<ch>` → `(?P=ch)`. Weights are the same decimal literals, summed in the same order, so the IEEE
results are bit-identical. The parity file (Q14) checks it.
**Why:** parity (P9) makes the published accuracy hold.

**59. Q:** Tokenizer presets?
**A:** `Tokenizer = Literal["o200k", "claude", "gemini"]`, default `"o200k"`, the same weight
tables. The README's exact-count advice names `tiktoken` (`count_tokens=lambda t:
len(enc.encode(t))`) instead of `js-tiktoken`.
**Why:** parity.

**60. Q:** `chunk_text` and friends?
**A:** `chunk_text(text, *, max_tokens, overlap=0, count_tokens=None, tokenizer="o200k",
separators=None, mode="text") -> list[Chunk]`; `Chunk(text, start, end, tokens, index,
oversized=False, headings=None)` (`headings` a tuple in markdown mode);
`chunk_documents(docs, *, ...same options) -> list[DocumentChunk[M]]` with
`ChunkDocument = TypedDict(text: str, metadata: NotRequired[M])` (generic `TypedDict`, available in
3.11) and `DocumentChunk(Chunk)` adding `doc` and `metadata`; `estimate_tokens(text, *,
tokenizer="o200k")`; `truncate_to_tokens(text, max_tokens, /, *, cut="end", ellipsis="",
count_tokens=None, tokenizer="o200k")`. Invalid budgets behave as in TypeScript (no new
exceptions).
**Why:** parity; `max` and `from` renamed (Q16).

**61. Q:** Custom separators?
**A:** `str` or a compiled `re.Pattern[str]`, with Python regex semantics (the caller's pattern).
Searches use `pattern.search(text, pos)` in a loop, without `endpos`, so lookbehind and lookahead
see the whole text as with `lastIndex` in TypeScript; after an empty match the next search starts
one position later. (Amended in slice 03, #124: the first draft said `finditer(text, pos)`, but
after an empty match `finditer` may return a non-empty match at the same position, where
JavaScript's loop has already moved on; `search` in a loop reproduces JavaScript.)
**Why:** `endpos` truncates the string for lookahead, which would change cuts.

### H. `llmmend.prompt`

**62. Q:** Python has no tagged templates. What is `safe_prompt`?
Options: (a) only `str.format`-style templates with keyword values; (b) only t-strings (PEP 750,
Python 3.14+); (c) both, in one function.
**A:** (c): `safe_prompt(template, /, **values)`. A `string.templatelib.Template` (3.14 t-string,
`safe_prompt(t"<document>{doc}</document>")`) is used with its own interpolations (no `values`
allowed). A `str` is parsed with `string.Formatter().parse` (`{name}`, `{name.attr}`,
`{name[0]}`, `{{`/`}}`, conversions and format specs) and filled from `values`. Positional or
auto-numbered fields (`{}`, `{0}`) raise `ValueError`; a field without a value, or a value no
field uses, raises `TypeError`. Detection is by shape (`strings` and `interpolations`
attributes), so nothing is imported on 3.11–3.13.
**Why:** t-strings are the exact analogue of tagged templates; 3.11–3.13 need the format form.

**63. Q:** How are values turned into text?
**A:** A conversion (`!r`, `!s`, `!a`) and a format spec apply first (`format(value, spec)`).
Then: `Trusted` goes in as is; `str` is escaped; `dict`, `list` and `tuple` become
`json.dumps(value, indent=2, ensure_ascii=False)` and are escaped; `None` raises
`TypeError("safe_prompt: substitution 'doc' is None")` (the field name, or the t-string
expression); anything else is `str(value)`, escaped. So `True` is `True`, not TypeScript's
`true`.
**Why:** a Python caller expects f-string text for scalars; JSON for containers as in TypeScript.
Scalar spelling is per language and stays out of the shared cases. **Principle check:** P9 is
about what llmmend does (escaping, dedent, JSON for containers), which is identical; how a
language prints a scalar is the language binding, like offsets (Q37).

**64. Q:** Dedent rule?
**A:** TypeScript's, over the literal parts (between substitutions): drop a blank first and last
line, remove the indentation the template's lines share, counting a whitespace-only line only when
a substitution follows on it; substituted text keeps its own whitespace.
**Why:** parity; Python prompts are usually triple-quoted, so it matters as much.

**65. Q:** `trusted`, `escape_tags`?
**A:** `trusted(text) -> Trusted` (a frozen dataclass with `text`); `escape_tags(text, names:
Iterable[str]) -> str`, the same pattern with ASCII `\w` (`[A-Za-z0-9_.:-]` for name characters)
and Unicode `re.IGNORECASE`. (Amended in slice 04, #125: the first draft said `re.IGNORECASE`
restricted to ASCII, but JavaScript's `i` folds non-ASCII names too; ASCII-only folding would
leave `<ДОКУМЕНТ>` unescaped for the name `документ`. ADR 0007.)
**Why:** parity; JavaScript's `i` flag folds the caller's names, whatever their script.

### I. `llmmend.cost`

**66. Q:** Inputs and results?
**A:** `estimate_cost(usage: LlmUsage | None, prices: Prices) -> Cost` (`None` counts as empty
usage, so `estimate_cost(result.usage, prices)` works); `Prices` and `PriceTier` are `TypedDict`s
with snake_case keys (`input`, `output`, `cache_read`, `cache_write`, `tiers`, `above`);
`Cost(total, input, cache_read, cache_write, output, missing=())`, floats unrounded, computed in
TypeScript's order of operations so the numbers are bit-identical; never raises for inputs that
match the types. `LlmUsage(input_tokens=None, output_tokens=None, cache_read_tokens=None,
cache_write_tokens=None, reasoning_tokens=None)` is shared with `llmmend.sse`.
**Why:** parity; prices are configuration callers write as literals.

**67. Q:** `to_usage` inputs?
**A:** A `Mapping` (raw JSON) or any object with `model_dump()` (the SDKs' Pydantic models,
dumped with `by_alias=True` so Gemini gives its wire camelCase). Gemini's fields are also
recognised in snake_case (`prompt_token_count`, as `google-genai` dumps without aliases). Anything
else, `None` included, gives `LlmUsage()`. Never raises.
**Why:** in Python the usage usually comes from an SDK object, not raw JSON.

### J. `llmmend.retry`

**68. Q:** What does `classify_error` read in Python?
**A:** Any `BaseException` or object, never raising (every attribute access guarded), in this
order:

1. `asyncio.CancelledError` (by class name in the MRO, so `asyncio` is not imported) → `aborted`;
2. `TimeoutError` or a class whose MRO has a name containing `Timeout` (`httpx.TimeoutException`,
   `requests.Timeout`, the SDKs' `APITimeoutError`, `aiohttp.ServerTimeoutError`) → `timeout`;
3. an `ErrorEvent`, recognised by shape (`type == "error"` and a `raw` attribute, so
   `llmmend.sse` is not imported) → kind from its `raw` body, no status;
4. an object with an `int` status: `LlmmendHttpError.status`, `status_code` (Anthropic and OpenAI
   `APIStatusError`), `status` (aiohttp), `code` (`google.genai.errors.APIError`, whose `status`
   is the gRPC string), or `response.status_code` (`httpx.HTTPStatusError`, `requests.HTTPError`);
   the body from `body` (str or parsed), `details` (google-genai's parsed response), `error`, or
   `response.text` when already read; headers from `headers` or `response.headers`;
5. no status: `ConnectionError` or an MRO name containing `Connect` or `Network`
   (`httpx.ConnectError`, `requests.ConnectionError`, the SDKs' `APIConnectionError`,
   `aiohttp.ClientConnectionError`) → `network`;
6. anything else → `unknown`, `message=str(error)`.

The body rules (`kindOf`, `readBody`) are TypeScript's.
**Why:** TypeScript's `TypeError`-is-`network` rule is a `fetch` artefact; in Python a `TypeError`
is a bug and stays `unknown`.

**69. Q:** Result and units?
**A:** `ErrorClass(kind, retryable, message, retry_after=None, status=None)`; `ErrorKind` a
`Literal` of the eleven kinds; `retry_after` in **seconds** (`float`), from `retry-after-ms`
(÷1000), `retry-after` (seconds or an HTTP date, parsed with `email.utils` imported lazily) or
Gemini's `RetryInfo.retryDelay`. `to_wire` gives milliseconds, so shared cases compare.
**Why:** `time.sleep`, `asyncio.sleep` and tenacity take seconds.

**70. Q:** Integration with retry libraries?
**A:** README shows a plain loop with `asyncio.sleep(c.retry_after or backoff)` and a tenacity
`retry_if_exception(lambda e: classify_error(e).retryable)` one-liner; no dependency.
**Why:** the TypeScript docs name `p-retry`; tenacity is the Python equivalent.

### K. Size budgets in Python

**71. Q:** What replaces the min+brotli budgets ("typical import + full subpath")?
Options: (a) none; (b) import-cost rules checked in CI: what each typical import loads, plus a
wheel size budget for the whole package.
**A:** (b). **Principle override:** russkit, which the scope asks to mirror, has no Python budget
(option a); P2 requires one, so the analogue below is adopted.

- **Typical import** = `import llmmend.<module>`: a test runs each import in a fresh interpreter
  and checks `sys.modules`. Allowed llmmend modules: `json` → `_errors`, `_text`;
  `sse` → `json`, `_errors`, `_text`, `_usage`, `_wire`; `chunk` → `_text`; `prompt` → `_text`;
  `cost` → `_usage`; `retry` → `_errors`; root `llmmend` → nothing. Forbidden standard
  modules for every typical import: `asyncio`, `email`, `http`, `urllib`, `importlib.metadata`.
- **Full subpath** = `import llmmend` followed by touching every name in `__all__`: loads all six
  modules, nothing else forbidden.
- **Wheel budget**: the built wheel ≤ 120 kB (checked in CI after `uv build`); a slice may lower
  it to its measured size + 10 %, raising it needs an ADR amendment (russkit's ADR 0017 rule).

**Why:** in Python the cost of an import is the code it loads, not bytes shipped to a browser;
these checks catch the same regressions the size-limit entries catch. ADR 0004.

**72. Q:** Import time?
**A:** Not gated (CI timings are noisy). The README states the measured `python -X importtime`
cumulative time for `llmmend.json` and `llmmend.sse` on 3.14 at release.
**Why:** visible without a flaky gate.

### L. Tests

**73. Q:** Coverage?
**A:** Branch coverage, `fail_under = 95` for the package, and a second report with
`--fail-under=100` for `json/_scanner.py`, `sse/_decoder.py` and `chunk/_graphemes.py`.
**Why:** mirrors the TypeScript thresholds (95 % global, 100 % for scanner and decoder) plus the
one new risky file.

**74. Q:** Async tests without a plugin?
**A:** Async twins are tested by running coroutines with `asyncio.run` inside ordinary tests (a
small `run()` helper); no `pytest-asyncio`. Each fixture test is parametrised over sync and async.
**Why:** fewer dev dependencies; the twins share one expectation.

**75. Q:** Property-based tests (hypothesis, mirroring fast-check)?
**A:** At least:

- `json`: `json.dumps` of any JSON value round-trips through `extract_json` with no Issues;
  arbitrary text never raises from `extract_json`, `parse_partial_json`, `extract_tag`,
  `extract_code_blocks`; every prefix of a valid JSON text gives a `parse_partial_json` value whose
  finished parts never change in later prefixes; truncating valid JSON and extracting with
  `repair="full"` never raises.
- `sse`: any split of a fixture's bytes (including inside UTF-8 characters and CRLF) yields the
  same events, sync and async; `serve_sse` output parsed by `parse_sse` gives back the items.
- `chunk`: TypeScript's invariants (slices equal `text`, order without gaps, `tokens <= max_tokens`
  or `oversized`, joined chunks restore the text without overlap, grapheme clusters never split,
  fenced code kept whole when it fits); `truncate_to_tokens` never exceeds the budget and never
  splits a cluster.
- `prompt`: no substitution can open or close a tag the template uses.
- `cost`: parts are non-negative and sum to `total`.
- `retry`: `classify_error` never raises on arbitrary objects, nested dicts and exceptions.

Hypothesis settings: `deadline=None`, a `ci` profile with `derandomize=True` so CI failures
reproduce.
**Why:** P8; mirrored suites catch different bugs from the same invariants.

**76. Q:** Performance tests?
**A:** `@pytest.mark.perf` tests excluded from the coverage run (as TypeScript's `*.perf.test.ts`):
linear-scaling checks (four times the input at most 8× the time, the bound of TypeScript's
perf tests: about 4× when linear, 16× when quadratic) for `extract_json`,
`parse_partial_json`, incremental `stream_json` with one-character events, `chunk_text` and
`parse_sse`; a 10,000-level nesting test. A manual `python/scripts/bench.py` compares with
`json-repair` and `partial-json-parser` (a `bench` dependency group, not installed by default); no
CI target.
**Why:** absolute times are noisy in CI; quadratic regressions are what matter. The first draft
said "doubling at most ~2.5×"; on a loaded machine that bound failed linear code, so slice 01
(#122) took the TypeScript bound, with interleaved best-of runs and up to three attempts
(quadratic code fails all three).

**77. Q:** README examples?
**A:** Offline examples are `pycon` blocks run as doctests (`--doctest-glob=README.md`, and by the
smoke test against the installed wheel). Examples that need a network or a framework are `python`
blocks; each has an equivalent test with a fake source or response (`tests/test_readme_shapes.py`)
so its code path is exercised.
**Why:** a doctest cannot call a Provider; a fake source runs the same code.

### M. Docs and languages

**78. Q:** Where do the Python README and its translations live?
**A:** `python/README.md` (English, the PyPI long description through `readme = "README.md"`),
`python/docs/README.zh-CN.md`, `python/docs/README.ru.md`, each opening with the
`English | 简体中文 | Русский` switcher in absolute GitHub links. `scripts/check-i18n.mjs` checks
the trio (headings, code blocks with `#` comments stripped for `python`/`pycon`, absolute links)
and fails on any `python/README.*` other than `README.md`.
**Why:** ADR 0003's rule ("translations in `docs/`") applied relative to the package root; PyPI
does not resolve relative links either. ADR 0009 records the paths.

**79. Q:** Is there a Python `docs/api.md`?
Options: (a) a full Python API reference in three languages beside `docs/api.md`; (b) the Python
README is the reference: signatures, options, results and Python-specific rules per module, with
links to `docs/api.md` sections for the shared semantics.
**A:** (b).
**Why:** behaviour is identical (P9); a second 770-line reference in three languages would drift.
ADR 0003 covers "README and `docs/api.md`"; for Python the README is both.

**80. Q:** Root README?
**A:** A short "Python" section in `README.md` and both translations (install, one example, link
to `python/README.md`), added in the release-prep slice; `llms.txt` and `llms-full.txt` are
regenerated (`node scripts/llms.mjs`).
**Why:** discoverability; the npm README is the project's front page.

**81. Q:** Other docs?
**A:** `GLOSSARY.md` gains nothing (no new domain terms; "sans-I/O core" is an implementation
term). `fixtures/requests/README.md` and a new `test/fixtures/README.md` describe the shared
contract and the Python reader. `CLAUDE.md` mentions `python/` under Languages (Python docs follow
ADR 0003).
**Why:** the glossary is for domain language only.

### N. CI and release

**82. Q:** CI for Python?
**A:** `.github/workflows/python.yml`, as russkit's, with llmmend's action versions and
`timeout-minutes: 10`; path filter `python/**`, `test/fixtures/**`, `test/sse/__snapshots__/**`,
`scripts/parity.mjs`, the workflow itself. Job `check` (3.14): `uv sync --locked`, ruff check,
ruff format check, mypy, pyright on `tests/typing`, coverage run + both reports, `uv build`, wheel
size budget, `scripts/smoke.sh 3.11` and `3.14` (installs the wheel in a clean venv, checks
`py.typed`, runs the README doctests and the import-isolation check against the installed
package). Job `test`: pytest on 3.11, 3.12, 3.13, 3.14, 3.14t, 3.15 (Q5). The TypeScript CI has no path
filter, so a fixture change runs both. Dependabot gets a `uv` entry for `/python`.
**Why:** settled ("the same `python` CI job"); the extra paths are the corpus's real locations.

**83. Q:** Release?
**A:** russkit's ADR 0016 as is: pushing `py-v<version>` runs `.github/workflows/release-python.yml`;
`build` checks the tag equals `py-v` + `uv version --short`, runs ruff, mypy, pytest, `uv build`,
the smoke test, uploads `python/dist/`; `publish` (environment `pypi`, only job with `id-token:
write`) runs `pypa/gh-action-pypi-publish` with `attestations: true`. Steps: `uv version x.y.z`,
date the changelog section, merge, tag the merge commit, push the tag. The npm `release.yml` runs
on pushes to `main` only, so `py-v*` tags never trigger it. No GitHub Release for Python tags in
0.1.0.
**Why:** settled. ADR 0009.

**84. Q:** One-time setup?
**A:** **Needs: maintainer** — on pypi.org, project `llmmend` (already exists through `0.0.1`) →
Publishing → add a GitHub trusted publisher: owner `nightlightmare`, repository `llmmend`,
workflow `release-python.yml`, environment `pypi`; create the GitHub environment `pypi` (optionally
with required reviewers and a `py-v*` tag rule); optionally protect `py-v*` with a tag ruleset;
push the `py-v0.1.0` tag. Until then `publish` fails with an authentication error and nothing is
uploaded.
**Why:** account access only the maintainer has.

### O. Runtime and safety

**85. Q:** Thread safety and free-threading?
**A:** No global mutable state: module-level tables are immutable (tuples, `MappingProxyType`,
compiled patterns); lazy caches (`functools.cache` on pure functions) are idempotent. Every call
creates its own adapter and decoder (ADR 0001). Free-threaded 3.14t runs the suite in CI.
**Why:** the Python analogue of "every runtime".

**86. Q:** PyPy?
**A:** Not claimed and not in CI; pure Python, so it should work. Revisit if users ask.
**Why:** settled versions are CPython's.

### P. Slices

**87. Q:** How is the work cut?
**A:** As the comment orders, four issue drafts in `.scratch/python/`:

1. `01` scaffold + CI + release workflow + `llmmend.json` (with the shared case files for `json`,
   the fixture loader and the parity-file mechanism's format);
2. `02` `llmmend.sse` (depends on 01);
3. `03` `llmmend.chunk` with the grapheme tables and `scripts/parity.mjs` (depends on 01;
   parallel with 02);
4. `04` `llmmend.prompt`, `llmmend.cost`, `llmmend.retry` and 0.1.0 release prep (the `prompt`
   part can start after 01; `cost` and `retry` need 02's `_usage.py`, `LlmUsage`, `ErrorEvent` and
   `LlmmendHttpError`; the release prep needs all).

**Why:** the settled order; 02 and 03 touch different files and can run in parallel.

**88. Q:** What does "0.1.0 ships" mean?
**A:** When 01–04 are merged, the maintainer tags `py-v0.1.0` after the trusted publisher exists.
Nothing is published by the slices themselves.
**Why:** settled: "0.1.0 ships when all are merged".

## Part 2: specification

Everything not stated here behaves as `docs/api.md` describes for `llmmend@0.6.0`, with the
mapping rules of Part 1 (names Q16–Q18, types Q19–Q23, offsets Q37, text semantics Q38). Signatures
are written as stubs; `T` is a `TypeVar`.

### 2.1 Package layout

```text
python/
  pyproject.toml          name "llmmend", version "0.1.0", requires-python ">=3.11", dependencies []
  uv.lock
  README.md               English; PyPI long description
  docs/README.zh-CN.md
  docs/README.ru.md
  CHANGELOG.md
  LICENSE                 copy of the root LICENSE
  scripts/smoke.sh        wheel in a clean venv: py.typed, README doctests, import isolation
  scripts/gen_graphemes.py
  scripts/bench.py
  src/llmmend/
    __init__.py           lazy re-exports (PEP 562), __all__, TYPE_CHECKING imports
    py.typed
    _errors.py            LlmmendError, LlmmendJsonError, LlmmendHttpError, codes
    _text.py              JavaScript character classes, js_trim, utf16_len, js_round
    _usage.py             LlmUsage, Provider usage conversions (shared by sse and cost)
    _wire.py              to_wire
    json/                 __init__.py + _issue, _scanner, _parser, _locate, _partial_scan,
                          _partial, _repair, _extract, _validate, _coerce, _position, _tags,
                          _code_blocks
    sse/                  __init__.py + _decoder, _parse, _events, _sources, _stream,
                          _tool_calls, _stream_json, _stream_tool_calls, _serve,
                          providers/{_anthropic, _openai, _openai_responses, _gemini, _auto, _shared}
    chunk/                __init__.py + _tokens, _split, _truncate, _documents, _graphemes,
                          _graphemes_data
    prompt.py
    cost.py
    retry.py
  tests/
    fixtures.py           corpus paths, case runner, UTF-16 offset conversion, snake_case
    typing/               files checked by mypy and pyright
    data/GraphemeBreakTest.txt
    test_*.py
```

`pyproject.toml` follows russkit's (ruff, mypy, pytest, coverage sections) with: description
`Extract & repair JSON from LLM replies, parse SSE streams from any provider, token-aware text
chunking, safe prompt templates, cost from usage, provider error classification. Pure Python,
zero dependencies.`; the npm keywords; classifiers `Development Status :: 4 - Beta`, `Intended
Audience :: Developers`, `Operating System :: OS Independent`, `Programming Language :: Python ::
3 :: Only`, 3.11–3.15, `Topic :: Software Development :: Libraries`, `Topic :: Text Processing`,
`Typing :: Typed`; URLs (Homepage `https://nightlightmare.github.io/llmmend/`, Documentation
`…/tree/main/python#readme`, Repository, Issues, Changelog `…/blob/main/python/CHANGELOG.md`;
Homepage and Documentation per `docs/design/promo.md` Q41); dev group `coverage[toml]`, `hypothesis`, `mypy`, `pytest`,
`ruff`, `pyright[nodejs]`; group `bench` with `json-repair` and `partial-json-parser`; pytest
markers `perf`; `[tool.coverage.run] source = ["llmmend"], branch = true`, `fail_under = 95`.

### 2.2 Shared

```python
JsonValue: TypeAlias = "dict[str, JsonValue] | list[JsonValue] | str | int | float | bool | None"

LlmmendErrorCode = Literal["not_found", "unparseable", "truncated", "schema_mismatch", "max_depth",
                           "http_error", "async_schema", "unknown_provider"]

class LlmmendError(Exception):
    code: LlmmendErrorCode
    def __init__(self, code: LlmmendErrorCode, message: str) -> None: ...

class LlmmendJsonError(LlmmendError, ValueError):
    code: ExtractError
    issues: tuple[Issue, ...]
    schema_issues: tuple[SchemaIssue, ...] | None
    at: int | None          # code points
    line: int | None        # from 1
    column: int | None      # from 1, code points

class LlmmendHttpError(LlmmendError):
    code: Literal["http_error"]
    status: int
    headers: Mapping[str, str]   # lower-case names
    body: str
    # message: f"HTTP {status}"

def to_wire(value: object) -> Any: ...   # Q24
```

### 2.3 `llmmend.json`

```python
IssueCode = Literal["stripped_wrapper", "trailing_comma", "single_quotes", "unquoted_key",
                    "python_literal", "non_finite_number", "unescaped_control_char",
                    "comment_removed", "truncated_closed", "tag_case_mismatch", "coerced"]
CoercedType = Literal["string", "number", "boolean", "null"]
ExtractError = Literal["not_found", "unparseable", "truncated", "schema_mismatch", "max_depth"]
Pick = Literal["first", "last", "largest"]
RepairLevel = Literal["full", "syntax", "none"]
Expect = Literal["object", "array", "any"]

@dataclass(frozen=True, slots=True, kw_only=True)
class Issue:
    code: IssueCode
    at: int | None = None               # every code except stripped_wrapper, truncated_closed, coerced
    detail: str | None = None           # stripped_wrapper
    closed: str | None = None           # truncated_closed
    path: tuple[str | int, ...] | None = None   # coerced
    from_type: CoercedType | None = None        # coerced; wire "from"
    to_type: CoercedType | None = None          # coerced; wire "to"

@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaIssue:
    message: str
    path: tuple[str | int, ...] = ()

class SchemaMismatch(ValueError):
    issues: tuple[SchemaIssue, ...]
    def __init__(self, issues: Iterable[SchemaIssue | str]) -> None: ...

class ModelLike(Protocol[T_co]):
    def model_validate(self, obj: Any, /) -> T_co: ...
class AdapterLike(Protocol[T_co]):
    def validate_python(self, obj: Any, /) -> T_co: ...
Validator = ModelLike[T] | AdapterLike[T] | Callable[[Any], T]
AsyncValidator = Validator[T] | Callable[[Any], Awaitable[T]]

@dataclass(frozen=True, slots=True, kw_only=True)
class JsonOk(Generic[T]):
    ok: Literal[True] = True            # init=False
    value: T
    repaired: bool
    issues: tuple[Issue, ...]
    raw: str

@dataclass(frozen=True, slots=True, kw_only=True)
class JsonSchemaMismatch:
    ok: Literal[False] = False          # init=False
    error: Literal["schema_mismatch"] = "schema_mismatch"
    issues: tuple[Issue, ...]
    schema_issues: tuple[SchemaIssue, ...]
    value: Any

@dataclass(frozen=True, slots=True, kw_only=True)
class JsonFailure:
    ok: Literal[False] = False          # init=False
    error: Literal["not_found", "unparseable", "truncated", "max_depth"]
    issues: tuple[Issue, ...]
    at: int | None = None

ExtractResult = JsonOk[T] | JsonSchemaMismatch | JsonFailure

@overload
def extract_json(text: str, /, *, model: None = None, pick: Pick = "last",
                 repair: RepairLevel = "full", expect: Expect = "any",
                 coerce: bool = False) -> ExtractResult[Any]: ...
@overload
def extract_json(text: str, /, *, model: Validator[T], pick: Pick = "last",
                 repair: RepairLevel = "full", expect: Expect = "any",
                 coerce: bool = False) -> ExtractResult[T]: ...
async def aextract_json(text: str, /, *, model: AsyncValidator[T] | None = None,
                        ...same options) -> ExtractResult[T]: ...      # overloaded likewise
def extract_json_or_raise(text: str, /, *, model: Validator[T] | None = None,
                          ...same options) -> T: ...                    # raises LlmmendJsonError
def extract_all_json(text: str, /, *, model: Validator[T] | None = None,
                     repair: RepairLevel = "full", expect: Expect = "any",
                     coerce: bool = False) -> list[T]: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class RepairedJson:
    json: str
    issues: tuple[Issue, ...]
def repair_json(text: str, /) -> RepairedJson: ...                       # raises LlmmendJsonError

@dataclass(frozen=True, slots=True, kw_only=True)
class PartialJson:
    value: Any                          # None until an object or array starts
    complete: bool
def parse_partial_json(text: str, /) -> PartialJson: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class Tag:
    name: str
    value: str
    attributes: Mapping[str, str]       # MappingProxyType; a bare attribute is ""
    start: int
    end: int
@dataclass(frozen=True, slots=True, kw_only=True)
class TagOk:
    ok: Literal[True] = True
    value: str
    attributes: Mapping[str, str]
    issues: tuple[Issue, ...]
@dataclass(frozen=True, slots=True, kw_only=True)
class TagTruncated:
    ok: Literal[False] = False
    error: Literal["truncated"] = "truncated"
    partial: str
@dataclass(frozen=True, slots=True, kw_only=True)
class TagNotFound:
    ok: Literal[False] = False
    error: Literal["not_found"] = "not_found"
ExtractTagResult = TagOk | TagTruncated | TagNotFound
def extract_tag(text: str, name: str, /, *, pick: Literal["first", "last"] = "last") -> ExtractTagResult: ...
def extract_all_tags(text: str, name: str | None = None, /) -> list[Tag]: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class CodeBlock:
    lang: str
    info: str
    code: str
    start: int
    end: int
    complete: bool
def extract_code_blocks(text: str, /, *, lang: str | None = None) -> list[CodeBlock]: ...

# also exported: LlmmendError, LlmmendJsonError, LlmmendErrorCode, JsonValue
```

Constants as in TypeScript: maximum depth 512, the Candidate limit, `SIDE = 20` for snippets.

### 2.4 `llmmend.sse`

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class SSEEvent:
    event: str                          # "message" when the event names none
    data: str
    id: str | None = None
    retry: int | None = None            # milliseconds, the wire value

StopReason = Literal["end", "max_tokens", "tool_use", "stop_sequence", "refused", "paused",
                     "error", "unknown"]

@dataclass(frozen=True, slots=True, kw_only=True)
class LlmUsage:                          # defined in llmmend/_usage.py, exported here and from cost
    input_tokens: int | None = None      # cached tokens included
    output_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    reasoning_tokens: int | None = None

# Events: frozen, slots, kw_only; `type` has a default and init=False.
class TextEvent:               type: Literal["text"];  index: int; text: str
class ReasoningEvent:          type: Literal["reasoning"]; index: int; text: str; redacted: str | None = None
class ReasoningSignatureEvent: type: Literal["reasoning_signature"]; index: int; signature: str; item_id: str | None = None
class ToolCallStartEvent:      type: Literal["tool_call_start"]; index: int; id: str; name: str; custom: bool = False; item_id: str | None = None
class ToolCallDeltaEvent:      type: Literal["tool_call_delta"]; index: int; args_delta: str
class UsageEvent:              type: Literal["usage"]; input_tokens … reasoning_tokens: int | None = None
class DoneEvent:               type: Literal["done"]; stop_reason: StopReason; raw_stop_reason: str | None = None; response_id: str | None = None
class ErrorEvent:              type: Literal["error"]; message: str; raw: Any
class OtherEvent:              type: Literal["other"]; raw: SSEEvent
LlmEvent = TextEvent | ReasoningEvent | ReasoningSignatureEvent | ToolCallStartEvent | \
           ToolCallDeltaEvent | UsageEvent | DoneEvent | ErrorEvent | OtherEvent

class ProviderAdapter(Protocol):
    name: str
    def create(self) -> Callable[[SSEEvent], Sequence[LlmEvent]]: ...
ProviderName = Literal["auto", "anthropic", "openai", "openai-responses", "gemini"]
Provider = ProviderName | ProviderAdapter

# Sources (Q43). Response shapes are structural Protocols, checked at run time by attributes.
SyncSource = Iterable[bytes | str] | SyncResponseLike
AsyncSource = AsyncIterable[bytes | str] | AsyncResponseLike

def parse_sse(source: Iterable[bytes | str], /) -> Iterator[SSEEvent]: ...
def aparse_sse(source: AsyncIterable[bytes | str], /) -> AsyncIterator[SSEEvent]: ...

def stream_llm(source: SyncSource, /, *, provider: Provider = "auto") -> Iterator[LlmEvent]: ...
def astream_llm(source: AsyncSource, /, *, provider: Provider = "auto") -> AsyncIterator[LlmEvent]: ...
def stream_text(source: SyncSource, /, *, provider: Provider = "auto") -> Iterator[str]: ...
def astream_text(source: AsyncSource, /, *, provider: Provider = "auto") -> AsyncIterator[str]: ...

ToolCallError = Literal["truncated", "unparseable", "max_depth", "schema_mismatch", "unknown_tool"]
class ToolCallOk:        ok: Literal[True]; index: int; id: str; name: str; custom: Literal[False]; args: Any; issues: tuple[Issue, ...]
class CustomToolCallOk:  ok: Literal[True]; index: int; id: str; name: str; custom: Literal[True]; input: Any; issues: tuple[Issue, ...]
class ToolCallFailed:    ok: Literal[False]; index: int; id: str; name: str; custom: bool; error: ToolCallError;
                         args_text: str; issues: tuple[Issue, ...]; schema_issues: tuple[SchemaIssue, ...] | None = None
ToolCall = ToolCallOk | CustomToolCallOk | ToolCallFailed

class CollectedText:     text: str; stop_reason: StopReason; usage: LlmUsage | None = None;
                         response_id: str | None = None; tool_calls: tuple[ToolCall, ...]
def collect_text(source: SyncSource, /, *, provider: Provider = "auto",
                 tools: Mapping[str, Validator[Any]] | None = None, coerce: bool = False) -> CollectedText: ...
async def acollect_text(source: AsyncSource, /, *, provider: Provider = "auto",
                        tools: Mapping[str, AsyncValidator[Any]] | None = None, coerce: bool = False) -> CollectedText: ...

class StreamJsonPartial: done: Literal[False]; partial: Any; complete: bool
class StreamJsonDone(Generic[T]):
                         done: Literal[True]; partial: Any; complete: bool; result: ExtractResult[T];
                         text: str; stop_reason: StopReason; raw_stop_reason: str | None = None;
                         usage: LlmUsage | None = None; error: str | None = None
StreamJsonItem = StreamJsonPartial | StreamJsonDone[T]
def stream_json(source: SyncSource, /, *, provider: Provider = "auto", model: Validator[T] | None = None,
                pick: Pick = "last", repair: RepairLevel = "full", expect: Expect = "any",
                coerce: bool = False) -> Iterator[StreamJsonItem[T]]: ...
def astream_json(source: AsyncSource, /, *, ..., model: AsyncValidator[T] | None = None, ...) -> AsyncIterator[StreamJsonItem[T]]: ...

class ToolCallTextItem:    done: Literal[False]; type: Literal["text"]; text: str
class ToolCallPartialItem: done: Literal[False]; type: Literal["tool_call"]; index: int; id: str; name: str;
                           custom: bool = False; partial: Any
class ToolCallsDone(CollectedText): done: Literal[True]
StreamToolCallsItem = ToolCallTextItem | ToolCallPartialItem | ToolCallsDone
def stream_tool_calls(source: SyncSource, /, *, provider: Provider = "auto",
                      tools: Mapping[str, Validator[Any]] | None = None, coerce: bool = False) -> Iterator[StreamToolCallsItem]: ...
def astream_tool_calls(...) -> AsyncIterator[StreamToolCallsItem]: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class SSEMessage:
    data: Any
    event: str | None = None
    id: str | None = None
    retry: int | None = None            # milliseconds
SSE_HEADERS: Mapping[str, str]          # content-type, cache-control, x-accel-buffering
def encode_sse(item: object, /) -> bytes: ...
def serve_sse(source: Iterable[object], /) -> Iterator[bytes]: ...
def aserve_sse(source: AsyncIterable[object], /, *, keep_alive: float | None = None) -> AsyncIterator[bytes]: ...

# also exported: to_wire, LlmmendError, LlmmendHttpError, LlmmendErrorCode
```

Stream guarantees as in TypeScript: `done` exactly once and last; `error` is followed by
`DoneEvent(stop_reason="error")`; a stream without a final event ends with
`DoneEvent(stop_reason="unknown")`; `'auto'` holds at most 20 undecided events and then raises
`LlmmendError("unknown_provider")`. Every public generator follows the cleanup rules of Q49.
`ToolCallsDone` is a `CollectedText` with `done=True`, so the final item carries everything
`collect_text` returns.

Shared fixture files added in slice 02: `test/fixtures/sse/providers.json` (directory → Provider:
`anthropic`, `gemini`, `ollama` → `openai`, `ollama-responses` → `openai-responses`, `openai`,
`openai-responses`, `openrouter` → `openai`) and `test/fixtures/cases/sse.json` (SSE parsing edge
cases and `encode_sse` cases).

### 2.5 `llmmend.chunk`

```python
Tokenizer = Literal["o200k", "claude", "gemini"]

@dataclass(frozen=True, slots=True, kw_only=True)
class Chunk:
    text: str
    start: int                          # code points; text == source[start:end]
    end: int
    tokens: int
    index: int
    oversized: bool = False
    headings: tuple[str, ...] | None = None   # markdown mode only

@dataclass(frozen=True, slots=True, kw_only=True)
class DocumentChunk(Chunk, Generic[M]):
    doc: int
    metadata: M                         # None when the document had none

class ChunkDocument(TypedDict, Generic[M]):
    text: str
    metadata: NotRequired[M]

def estimate_tokens(text: str, /, *, tokenizer: Tokenizer = "o200k") -> int: ...
def chunk_text(text: str, /, *, max_tokens: int, overlap: int = 0,
               count_tokens: Callable[[str], int] | None = None, tokenizer: Tokenizer = "o200k",
               separators: Sequence[str | re.Pattern[str]] | None = None,
               mode: Literal["text", "markdown"] = "text") -> list[Chunk]: ...
def chunk_documents(docs: Iterable[ChunkDocument[M]], /, *, max_tokens: int, ...same options) -> list[DocumentChunk[M]]: ...
def truncate_to_tokens(text: str, max_tokens: int, /, *, cut: Literal["end", "start", "middle"] = "end",
                       ellipsis: str = "", count_tokens: Callable[[str], int] | None = None,
                       tokenizer: Tokenizer = "o200k") -> str: ...
```

Default separators, Markdown separators, protected blocks and heading rules are TypeScript's,
translated with JavaScript classes (Q38). Parity files: `test/fixtures/chunk/estimates.json` and
`test/fixtures/chunk/chunks.json`, written by `scripts/parity.mjs` (Q14), offsets in code points.

### 2.6 `llmmend.prompt`

```python
@dataclass(frozen=True, slots=True)
class Trusted:
    text: str
def trusted(text: str, /) -> Trusted: ...
def escape_tags(text: str, names: Iterable[str], /) -> str: ...
def safe_prompt(template: str | Template, /, **values: object) -> str: ...
```

`Template` is `string.templatelib.Template` on 3.14+ (imported only under `TYPE_CHECKING` with a
`sys.version_info` guard); at run time a template is recognised by its `strings` and
`interpolations` attributes. Errors per Q62–Q63.

### 2.7 `llmmend.cost`

```python
class PriceSet(TypedDict):
    input: float
    output: float
    cache_read: NotRequired[float]
    cache_write: NotRequired[float]
class PriceTier(TypedDict, total=False):
    above: Required[int]
    input: float
    output: float
    cache_read: float
    cache_write: float
class Prices(PriceSet, total=False):
    tiers: Sequence[PriceTier]

@dataclass(frozen=True, slots=True, kw_only=True)
class Cost:
    total: float
    input: float
    cache_read: float
    cache_write: float
    output: float
    missing: tuple[Literal["input", "output"], ...] = ()

def estimate_cost(usage: LlmUsage | None, prices: Prices, /) -> Cost: ...
def to_usage(raw: object, /) -> LlmUsage: ...
# also exported: LlmUsage
```

### 2.8 `llmmend.retry`

```python
ErrorKind = Literal["rate_limit", "quota", "overloaded", "server", "timeout", "network",
                    "context_length", "auth", "invalid_request", "aborted", "unknown"]

@dataclass(frozen=True, slots=True, kw_only=True)
class ErrorClass:
    kind: ErrorKind
    retryable: bool
    message: str
    retry_after: float | None = None    # seconds; wire "retryAfter" in milliseconds
    status: int | None = None

def classify_error(error: object, /) -> ErrorClass: ...
```

Recognition order per Q68; shared expectations in `test/fixtures/errors/expected.json` (fixture id
→ kind) and `test/fixtures/cases/retry.json` (stream error events, headers, Gemini details).

### 2.9 Root

`llmmend.__all__` is the union of the six modules' `__all__` plus the shared names; names are
unique. `__getattr__` imports the owning module on first access; `__dir__` returns `__all__`.
There is no `__version__`: `importlib.metadata.version("llmmend")` is the one source.

### 2.10 Import isolation (the size budget)

| Import                   | May load (llmmend)                                   | Must not load                                              |
| ------------------------ | ---------------------------------------------------- | ---------------------------------------------------------- |
| `import llmmend`         | `llmmend`                                            | any submodule                                              |
| `import llmmend.json`    | `json`, `_errors`, `_text`                           | `asyncio`, `email`, `http`, `urllib`, `importlib.metadata` |
| `import llmmend.sse`     | `sse`, `json`, `_errors`, `_text`, `_usage`, `_wire` | same                                                       |
| `import llmmend.chunk`   | `chunk`, `_text`                                     | same                                                       |
| `import llmmend.prompt`  | `prompt`, `_text`                                    | same                                                       |
| `import llmmend.cost`    | `cost`, `_usage`                                     | same                                                       |
| `import llmmend.retry`   | `retry`, `_errors`                                   | same                                                       |
| all of `llmmend.__all__` | all six modules                                      | `asyncio`, `importlib.metadata`                            |

Wheel size budget: 120 kB, checked after `uv build` in the `check` job and the release `build` job.
With all six modules the wheel measures 116,508 bytes (slice 04, #125; ADR 0004 amendment).

## Part 3: what needs the maintainer

- **PyPI trusted publisher** for `llmmend` (owner `nightlightmare`, repository `llmmend`, workflow
  `release-python.yml`, environment `pypi`), the GitHub environment `pypi`, optionally a `py-v*`
  tag ruleset, and pushing `py-v0.1.0` once slices 01–04 are merged (Q84, Q88).
- **Native-speaker review** of `python/docs/README.zh-CN.md` and `python/docs/README.ru.md`:
  welcome, never blocking (ADR 0003).
