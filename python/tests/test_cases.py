"""The shared call cases of test/fixtures/cases/*.json (ADR 0005)."""

from __future__ import annotations

from types import SimpleNamespace

from fixtures import Case, check, load, params

import llmmend.chunk
import llmmend.json
from llmmend.json._position import line_and_column, snippet

JSON = SimpleNamespace(
    **{name: getattr(llmmend.json, name) for name in llmmend.json.__all__},
    line_and_column=line_and_column,
    snippet=snippet,
)


@params(load("json-tags"))
def test_tags(case: Case) -> None:
    check(JSON, case)


@params(load("json-code-blocks"))
def test_code_blocks(case: Case) -> None:
    check(JSON, case)


@params(load("json-position"))
def test_position(case: Case) -> None:
    check(JSON, case)


@params(load("json-coerce"))
def test_coerce(case: Case) -> None:
    check(JSON, case)


@params(load("json-partial"))
def test_partial(case: Case) -> None:
    check(JSON, case)


@params(load("chunk"))
def test_chunk(case: Case) -> None:
    check(llmmend.chunk, case)
