"""The exceptions llmmend raises, with the codes of the TypeScript package."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Literal, TypeAlias

if TYPE_CHECKING:
    from llmmend.json._issue import ExtractError, Issue
    from llmmend.json._validate import SchemaIssue

LlmmendErrorCode: TypeAlias = Literal[
    "not_found",
    "unparseable",
    "truncated",
    "schema_mismatch",
    "max_depth",
    "http_error",
    "async_schema",
    "unknown_provider",
]
"""Every code an `LlmmendError` can carry. Closed: adding a code is a minor release."""


class LlmmendError(Exception):
    """Base class of every error llmmend raises; `code` says what went wrong."""

    code: LlmmendErrorCode

    def __init__(self, code: LlmmendErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code


class LlmmendJsonError(LlmmendError, ValueError):
    """Raised by `extract_json_or_raise` and `repair_json` when no usable value was found.

    `at` (code points), `line` and `column` (from 1) say where parsing failed, for `unparseable`
    and `truncated`, and for `max_depth` from `repair_json`; otherwise they are `None`.
    `schema_issues` holds what the validator rejected when `code` is `schema_mismatch`.
    """

    code: ExtractError
    issues: tuple[Issue, ...]
    schema_issues: tuple[SchemaIssue, ...] | None
    at: int | None
    line: int | None
    column: int | None

    def __init__(
        self,
        code: ExtractError,
        message: str,
        issues: Iterable[Issue] = (),
        schema_issues: Iterable[SchemaIssue] | None = None,
        *,
        at: int | None = None,
        line: int | None = None,
        column: int | None = None,
    ) -> None:
        super().__init__(code, message)
        self.issues = tuple(issues)
        self.schema_issues = None if schema_issues is None else tuple(schema_issues)
        self.at = at
        self.line = line
        self.column = column


class LlmmendHttpError(LlmmendError):
    """A response whose status is not 2xx, raised before streaming starts."""

    code: Literal["http_error"]
    status: int
    headers: Mapping[str, str]
    """Header names in lower case."""
    body: str

    def __init__(self, status: int, headers: Mapping[str, str], body: str) -> None:
        super().__init__("http_error", f"HTTP {status}")
        self.status = status
        self.headers = {name.lower(): value for name, value in headers.items()}
        self.body = body
