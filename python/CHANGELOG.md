# Changelog

The Python package `llmmend` is versioned independently of the npm package of the same name (see
[ADR 0009](https://github.com/nightlightmare/llmmend/blob/main/docs/adr/0009-python-release-and-docs.md)).
Each release states which npm version its behaviour matches. This file is written by hand.

## Unreleased

Matches the behaviour of `llmmend` 0.6.0 on npm.

### Added

- `llmmend.json`: `extract_json`, `aextract_json`, `extract_json_or_raise`, `extract_all_json`,
  `repair_json`, `parse_partial_json`, `extract_tag`, `extract_all_tags` and
  `extract_code_blocks`, with validation through `model=` (Pydantic models, `TypeAdapter`s or any
  callable), `coerce`, and error positions in code points.
- `LlmmendError`, `LlmmendJsonError` and `LlmmendErrorCode`.
