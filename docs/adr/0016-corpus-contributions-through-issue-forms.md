# Playground reports become corpus cases through prefilled GitHub issue forms

The playground's JSON and SSE tabs get a "Report as a test case" button. After a confirmation dialog warns that the text will become a public GitHub issue and may join the MIT-licensed test fixtures, it opens `github.com/nightlightmare/llmmend/issues/new?template=broken-reply.yml` (or `broken-stream.yml`) with the form's fields prefilled by their `id`: the input, the options, what llmmend returned, the package version and the share link. The fields only the reporter knows (expected value, model) are left empty. The whole URL is capped at 8,000 characters. Above the cap, the reply is copied to the clipboard and the form opens without it. The URL never carries the `labels` parameter: GitHub returns 404 to users without triage rights when it does, so the forms apply `needs-triage` themselves.

An accepted report becomes fixture files through `scripts/fixture-from-issue.mjs <number>`, run by the maintainer: `test/fixtures/llm-replies/real-issue-<n>.*` for replies (the `real-*` prefix both suites already read, ADR 0005) or `test/fixtures/sse/contrib/issue-<n>.*` for streams, with the issue URL as `source`. A person reviews every case for private data and for the expected value before it is committed.

This is the only path by which pasted text leaves the browser. The page's privacy sentence says so in all three languages.

## Considered Options

- **A Markdown template with `template=…&body=…`**: rejected, GitHub does not document how `body` and `template` combine, while issue-form field prefill by `id` is documented. Forms also fence the reply themselves (`render: text`), so backticks in a reply cannot break the issue.
- **Downloading fixture files for the user to commit in a PR**: rejected, it asks a stranger to fork the repo and learn the fixture layout to report one reply.
- **A backend or GitHub App that files the issue or opens the PR**: rejected. The site is static and promises that nothing leaves the browser, and it would need a token.
- **A workflow that turns a labelled issue into a PR**: rejected for now. It needs write tokens, and every case still needs a human privacy and correctness review.
