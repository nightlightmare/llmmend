"""How results narrow in each checker (ADR 0006); never run as a test.

Both narrow `match` and `res.ok is True`; mypy also narrows `if res.ok:`, pyright does not,
which is why the README mentions the pyright forms. The `pyright: ignore` comments pin that:
pyright reports an unnecessary one as an error, so the day it narrows `if res.ok:` this fails.
"""

from __future__ import annotations

from typing import Literal, assert_type

from llmmend.json import (
    ExtractResult,
    ExtractTagResult,
    JsonFailure,
    JsonOk,
    JsonSchemaMismatch,
    TagOk,
    TagTruncated,
)


def truthiness(res: ExtractResult[int]) -> None:
    if res.ok:
        assert_type(res, JsonOk[int])  # pyright: ignore[reportAssertTypeFailure]
    else:
        assert_type(res, JsonSchemaMismatch | JsonFailure)  # pyright: ignore[reportAssertTypeFailure]


def identity(res: ExtractResult[int]) -> None:
    if res.ok is True:
        assert_type(res, JsonOk[int])
        print(res.value + 1)
    else:
        assert_type(res, JsonSchemaMismatch | JsonFailure)
        print(res.error)


def matching(res: ExtractResult[int]) -> int | None:
    match res:
        case JsonOk(value=value):
            assert_type(value, int)
            return value
        case JsonSchemaMismatch(schema_issues=issues):
            return len(issues)
        case JsonFailure(error=error, at=at):
            assert_type(error, Literal["not_found", "unparseable", "truncated", "max_depth"])
            return at


def errors(res: ExtractResult[int]) -> None:
    if res.ok is False and res.error == "schema_mismatch":
        assert_type(res, JsonSchemaMismatch)


def tags(res: ExtractTagResult) -> str:
    if res.ok is True:
        assert_type(res, TagOk)
        return res.value
    if res.error == "truncated":
        assert_type(res, TagTruncated)
        return res.partial
    return ""
