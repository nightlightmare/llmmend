"""Where in a text a JSON error happened, for a person reading a log: line, column and a snippet."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from llmmend._errors import LlmmendJsonError

if TYPE_CHECKING:
    from llmmend.json._issue import ExtractError, Issue
    from llmmend.json._validate import SchemaIssue

SIDE = 20
"""Characters shown on each side of the position."""

_BREAK = re.compile("\n|\r(?!\n)")
_SHOW_BREAK = re.compile("\r\n|\r|\n")


@dataclass(frozen=True, slots=True)
class LineAndColumn:
    """Both count from 1; columns count characters (code points)."""

    line: int
    column: int


def line_and_column(text: str, at: int) -> LineAndColumn:
    r"""Line and column of `at`; `\n`, `\r\n` and `\r` end a line."""
    line = 1
    line_start = 0
    for m in _BREAK.finditer(text):
        if m.start() >= at:
            break
        line += 1
        line_start = m.end()
    return LineAndColumn(line, at - line_start + 1)


def _show(part: str) -> str:
    return _SHOW_BREAK.sub("⏎", part).replace("\t", " ")


def snippet(text: str, at: int) -> str:
    """One line of text around `at` (newlines as `⏎`, tabs as spaces), and a `^` under `at`."""
    before = text[max(0, at - SIDE) : at]
    after = text[at : at + SIDE]
    head = ("…" if len(before) < at else "") + _show(before)
    tail = _show(after) + ("…" if at + len(after) < len(text) else "")
    return f"{head}{tail}\n{' ' * len(head)}^"


def json_error(
    code: ExtractError,
    what: str,
    text: str,
    issues: Sequence[Issue],
    at: int | None = None,
    schema_issues: Sequence[SchemaIssue] | None = None,
) -> LlmmendJsonError:
    """`LlmmendJsonError` for `text`; with `at`, the message says where, with a snippet."""
    if at is None:
        return LlmmendJsonError(code, f"{what}: {code}", issues, schema_issues)
    pos = line_and_column(text, at)
    message = f"{what}: {code} at line {pos.line}, column {pos.column}\n{snippet(text, at)}"
    return LlmmendJsonError(
        code, message, issues, schema_issues, at=at, line=pos.line, column=pos.column
    )
