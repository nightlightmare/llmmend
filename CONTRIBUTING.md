# Contributing to llmmend

Thanks for helping. The most useful contribution is often the smallest: a real model reply or stream that `llmmend` gets wrong. Every accepted one becomes a test fixture, so it stays fixed in both the TypeScript and the Python package.

## Reporting a broken reply or stream

1. Paste the reply into the [playground](https://nightlightmare.github.io/llmmend/) (the SSE tab for a stream) and check what `llmmend` does with it. Everything runs in your browser.
2. Open an issue:
   - a **reply** that is extracted or repaired wrongly: the [Broken reply](https://github.com/nightlightmare/llmmend/issues/new?template=broken-reply.yml) form. Give the raw reply exactly as the model returned it, the call and options, the value you expected and what `llmmend` returned. The playground's Share button makes a link you can paste into the issue;
   - a **stream** that is parsed wrongly, or anything else that does not work as documented: the [Bug report](https://github.com/nightlightmare/llmmend/issues/new?template=bug.md) template, with the raw SSE bytes (as `curl -N` prints them) in a code block, the Provider or server, the model, and the events you expected.

Accepted replies and streams are committed to this public repository: remove keys, personal data and anything private first.

## Development setup

You need Node 22 or later and [pnpm](https://pnpm.io/) (the version in `package.json` `packageManager`).

```sh
pnpm i              # install
pnpm test           # the test suites in Node
pnpm test:webkit    # the same suites in WebKit (Safari's engine)
pnpm site:dev       # the playground at http://localhost:5173/llmmend/
```

`pnpm test:webkit` needs Playwright's WebKit once: `pnpm exec playwright install webkit` (on Linux, `pnpm exec playwright install --with-deps webkit` also installs the system libraries).

The Python package lives in `python/` and uses [uv](https://docs.astral.sh/uv/):

```sh
cd python
uv sync             # create the virtual environment with the dev tools
uv run pytest       # the Python suite
```

Before you open a pull request, run what CI runs: `pnpm lint`, `pnpm format:check`, `pnpm typecheck`, `pnpm check:docs`, `pnpm coverage`, `pnpm build`, `pnpm smoke`, `pnpm check:publish` and `pnpm size`. For changes in `python/`, also `uv run ruff check`, `uv run ruff format --check`, `uv run mypy` and `uv run pyright tests/typing` there (see `.github/workflows/python.yml`).

## The parity rule

Both packages must behave the same, and the proof is that both test suites pass the same fixtures ([ADR 0005](https://github.com/nightlightmare/llmmend/blob/main/docs/adr/0005-shared-fixtures-parity-contract.md)). The Python suite reads `test/fixtures/` in place: replies with their `.expected.json`, recorded and synthetic `.sse` streams, error responses, the chunk corpus, and the table-like cases in `test/fixtures/cases/`.

So a new or changed fixture changes both suites. Run `pnpm test` and `uv run pytest` (in `python/`) before you push it. If a fixture can only be expressed in one language, it stays in that suite with a comment saying why.

## Fixtures

- **Replies** for `extractJson` live in `test/fixtures/llm-replies/`: a `.txt` with the raw reply and an `.expected.json` with the value and its `issues`. Name it after what it covers (`extract-…` for extraction, `repair-…` for repair).
- **Streams** live in `test/fixtures/sse/<provider>/`. Recorded ones are made by `pnpm record` from the request descriptions in `fixtures/requests/`; see [fixtures/requests/README.md](https://github.com/nightlightmare/llmmend/blob/main/fixtures/requests/README.md) for recording, keys and the drift check. Recording needs API keys and costs a few cents, so a maintainer usually records; you can propose the request file.
- **Reported** replies and streams become fixtures through `node scripts/fixture-from-issue.mjs <issue number>` (maintainers: it needs `gh`). It writes `test/fixtures/llm-replies/real-issue-<n>.*` or `test/fixtures/sse/contrib/issue-<n>.*` from the issue form and prints what to check before committing; see [test/fixtures/README.md](https://github.com/nightlightmare/llmmend/blob/main/test/fixtures/README.md#reported-cases).
- Recorded fixtures (streams, and replies named `real-…`) have a `.meta.json` sidecar with the model and date (`synthetic: false`). A hand-written stream has one too, with `synthetic: true` and a `source` link.

## Changesets

The npm package is released with [changesets](https://github.com/changesets/changesets). Add one (`pnpm changeset`) when a change reaches users through the published package, which means anything under `src/`: a patch for a fix, a minor for a new feature.

Docs, the site, CI, scripts, tests and fixtures need none. The Python package is versioned by hand: its changes go into `python/CHANGELOG.md` instead ([ADR 0009](https://github.com/nightlightmare/llmmend/blob/main/docs/adr/0009-python-release-and-docs.md)).

## Languages

Only the READMEs and `docs/api.md` exist in three languages: English, Simplified Chinese and Russian. English is the source of truth, and a change to one of them changes all three in the same pull request: `README.md` with `docs/README.zh-CN.md` and `docs/README.ru.md`, `docs/api.md` with `docs/api.zh-CN.md` and `docs/api.ru.md`, `python/README.md` with the two files in `python/docs/`. `pnpm check:docs` checks that headings and code blocks match. If you cannot write one of the languages, say so in the pull request and a maintainer will translate.

Everything else is English only: code, comments, error messages, issues, pull requests, commits and changesets ([ADR 0003](https://github.com/nightlightmare/llmmend/blob/main/docs/adr/0003-docs-languages.md)).

## How issues are triaged

A new issue gets `needs-triage`. A maintainer then moves it to `needs-info` (waiting for you), `ready-for-human` or `ready-for-agent` (specified well enough to implement), or `wontfix`, with a comment saying why. The labels are listed in [docs/agents/triage-labels.md](https://github.com/nightlightmare/llmmend/blob/main/docs/agents/triage-labels.md). Domain terms (Reply, Candidate, Issue, Provider) are defined in [GLOSSARY.md](https://github.com/nightlightmare/llmmend/blob/main/GLOSSARY.md).

## Good first issues

Issues labelled [`good first issue`](https://github.com/nightlightmare/llmmend/labels/good%20first%20issue) are small and self-contained: each says what to change, in which files, and which test proves it works, so you need no knowledge of the rest of the code. Typical ones add a fixture for a case the corpus lacks, a playground example, a missing keyword in the playground's JSON Schema subset, or fix a translation. [`help wanted`](https://github.com/nightlightmare/llmmend/labels/help%20wanted) marks larger ones where help is welcome.

Comment on the issue before you start, so two people do not do the same work. Questions are welcome in the issue too.
