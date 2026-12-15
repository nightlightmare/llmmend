"""Issues: what Extraction or Repair did to get from the Reply to the value."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

IssueCode: TypeAlias = Literal[
    "stripped_wrapper",
    "trailing_comma",
    "single_quotes",
    "unquoted_key",
    "python_literal",
    "non_finite_number",
    "unescaped_control_char",
    "comment_removed",
    "truncated_closed",
    "tag_case_mismatch",
    "coerced",
]
"""Every Issue code. Closed: adding a code is a minor release."""

CoercedType: TypeAlias = Literal["string", "number", "boolean", "null"]
"""The types `coerce` converts between."""

ExtractError: TypeAlias = Literal[
    "not_found", "unparseable", "truncated", "schema_mismatch", "max_depth"
]
"""Why `extract_json` found no usable value."""

JsonValue: TypeAlias = "dict[str, JsonValue] | list[JsonValue] | str | int | float | bool | None"
"""A parsed JSON value, for annotations (unvalidated values are typed `Any`)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Issue:
    """One thing Extraction or Repair did; each code fills the fields it uses.

    `at` (code points) for every code except `stripped_wrapper` (`detail`), `truncated_closed`
    (`closed`: the characters appended) and `coerced` (`path`, `from_type`, `to_type`).
    """

    code: IssueCode
    at: int | None = None
    detail: str | None = None
    closed: str | None = None
    path: tuple[str | int, ...] | None = None
    from_type: CoercedType | None = None
    to_type: CoercedType | None = None
