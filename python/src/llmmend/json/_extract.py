"""`extract_json` and friends: find the JSON in a Reply, repair it, validate it."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Generic, Literal, TypeAlias, TypeVar, overload

from llmmend._text import js_trim_end, js_trim_start
from llmmend.json._coerce import Coerced, coerce_async, coerce_sync
from llmmend.json._issue import Issue
from llmmend.json._locate import Candidate, locate
from llmmend.json._partial_scan import PartialCandidate, PartialScan
from llmmend.json._position import json_error
from llmmend.json._validate import (
    AdapterLike,
    ModelLike,
    SchemaIssue,
    Validated,
    async_validator,
    sync_validator,
)

T = TypeVar("T")

Pick: TypeAlias = Literal["first", "last", "largest"]
RepairLevel: TypeAlias = Literal["full", "syntax", "none"]
Expect: TypeAlias = Literal["object", "array", "any"]


@dataclass(frozen=True, slots=True, kw_only=True)
class JsonOk(Generic[T]):
    """The value found; `repaired` is true when Repair (not only Extraction) was needed."""

    ok: Literal[True] = field(default=True, init=False)
    value: T
    repaired: bool
    issues: tuple[Issue, ...]
    raw: str
    """The Candidate's text, as it was in the Reply."""


@dataclass(frozen=True, slots=True, kw_only=True)
class JsonSchemaMismatch:
    """The validator rejected the value; `value` is what was parsed (after coercion)."""

    ok: Literal[False] = field(default=False, init=False)
    error: Literal["schema_mismatch"] = field(default="schema_mismatch", init=False)
    issues: tuple[Issue, ...]
    schema_issues: tuple[SchemaIssue, ...]
    value: Any


@dataclass(frozen=True, slots=True, kw_only=True)
class JsonFailure:
    """No usable value; `at` is where parsing failed, for `unparseable` and `truncated`."""

    ok: Literal[False] = field(default=False, init=False)
    error: Literal["not_found", "unparseable", "truncated", "max_depth"]
    issues: tuple[Issue, ...]
    at: int | None = None


ExtractResult: TypeAlias = JsonOk[T] | JsonSchemaMismatch | JsonFailure
"""What `extract_json` returns."""


@dataclass(slots=True)
class _Selected:
    candidate: Candidate
    issues: tuple[Issue, ...]
    raw: str


_FENCE = "```"
_WORD = re.compile("[A-Za-z0-9_-]*")


def _wrapper_detail(text: str, c: Candidate) -> str | None:
    """Describe the text around the Candidate, or None if there is none."""
    before = js_trim_end(text[: c.start])
    after = js_trim_start(text[c.end :])
    fence = False
    opening = before.rfind(_FENCE)
    if opening != -1:
        i = _WORD.match(before, opening + len(_FENCE)).end()  # type: ignore[union-attr]
        if i == len(before):
            fence = True
            before = js_trim_end(before[:opening])
    if after.startswith(_FENCE):
        fence = True
        after = js_trim_start(after[len(_FENCE) :])
    parts = []
    if fence:
        parts.append("code fence")
    if before:
        parts.append("text before")
    if after:
        parts.append("text after")
    return ", ".join(parts) if parts else None


def _matches(value: Any, expect: Expect) -> bool:
    if expect == "object":
        return not isinstance(value, list)
    if expect == "array":
        return isinstance(value, list)
    return True


C = TypeVar("C", Candidate, PartialCandidate)


def _choose(wanted: Sequence[C], pick: Pick) -> C:
    """The Candidate `pick` chooses; `wanted` must not be empty."""
    candidate = wanted[0] if pick == "first" else wanted[-1]
    if pick == "largest":
        for c in wanted:
            if c.end - c.start > candidate.end - candidate.start:
                candidate = c
    return candidate


def follow_partial(
    *, pick: Pick = "last", expect: Expect = "any"
) -> Callable[[str], PartialCandidate | None]:
    """Follow a Reply that arrives in pieces.

    After each piece, returns the Candidate `pick` would choose from the text so far, parsed the
    way `parse_partial_json` parses; None while no object or array (of the `expect`ed kind) has
    started. `stream_json` shows it as `partial`.
    """
    scan = PartialScan()
    seen = 0
    # Among the complete Candidates that match, the ones some `pick` chooses: `_choose` over
    # these and the open Candidate gives what it would give over all of them.
    first: PartialCandidate | None = None
    largest: PartialCandidate | None = None
    last: PartialCandidate | None = None

    def follow(piece: str) -> PartialCandidate | None:
        nonlocal seen, first, largest, last
        scan.push(piece)
        while seen < len(scan.complete):
            c = scan.complete[seen]
            seen += 1
            if not _matches(c.value, expect):
                continue
            if first is None:
                first = c
            if largest is None or c.end - c.start > largest.end - largest.start:
                largest = c
            last = c
        is_open = scan.open is not None and _matches(scan.open.value, expect)
        wanted: list[PartialCandidate] = []
        for option in (first, largest, last, scan.open if is_open else None):
            if option is not None and all(option is not w for w in wanted):
                wanted.append(option)
        return _choose(wanted, pick) if wanted else None

    return follow


def _select(text: str, pick: Pick, repair: RepairLevel, expect: Expect) -> _Selected | JsonFailure:
    located = locate(text, repair)
    failure = located.failure
    # A value the Reply cuts off after the last Candidate is the real answer, cut short: never
    # fall back to an earlier Candidate (often a format example from the preamble).
    if failure is not None and failure.error == "truncated":
        return JsonFailure(error="truncated", issues=tuple(failure.issues), at=failure.at)
    candidates = located.candidates
    wanted = [c for c in candidates if _matches(c.value, expect)]
    if not wanted:
        if failure is not None and not candidates:
            at = failure.at if failure.error == "unparseable" else None
            return JsonFailure(error=failure.error, issues=tuple(failure.issues), at=at)
        return JsonFailure(error="not_found", issues=())
    candidate = _choose(wanted, pick)
    detail = _wrapper_detail(text, candidate)
    issues = tuple(candidate.issues)
    if detail is not None:
        issues = (Issue(code="stripped_wrapper", detail=detail), *issues)
    return _Selected(candidate, issues, text[candidate.start : candidate.end])


def _finish(
    selected: _Selected, validated: Validated | None = None, coerced: Coerced | None = None
) -> ExtractResult[Any]:
    issues = selected.issues if coerced is None else (*selected.issues, *coerced.issues)
    if validated is not None and validated.issues is not None:
        return JsonSchemaMismatch(
            issues=issues,
            schema_issues=validated.issues,
            value=selected.candidate.value if coerced is None else coerced.value,
        )
    value = selected.candidate.value if validated is None else validated.value
    return JsonOk(
        value=value,
        repaired=any(i.code != "stripped_wrapper" for i in issues),
        issues=issues,
        raw=selected.raw,
    )


@overload
def extract_json(
    text: str,
    /,
    *,
    model: None = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[Any]: ...
@overload
def extract_json(
    text: str,
    /,
    *,
    model: ModelLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[T]: ...
@overload
def extract_json(
    text: str,
    /,
    *,
    model: AdapterLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[T]: ...
@overload
def extract_json(
    text: str,
    /,
    *,
    model: Callable[[Any], T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[T]: ...
def extract_json(
    text: str,
    /,
    *,
    model: Any = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[Any]:
    r"""Find the JSON in a model Reply, repair it and optionally validate it with `model`.

    Never raises for bad input; raises `LlmmendError("async_schema")` if the validator returns
    an awaitable (use `aextract_json`).

    >>> extract_json('Sure! ```json\n{"a": 1,}\n```').value
    {'a': 1}
    """
    selected = _select(text, pick, repair, expect)
    if isinstance(selected, JsonFailure):
        return selected
    if model is None:
        return _finish(selected)
    validate = sync_validator(model)
    value = selected.candidate.value
    validated = validate(value)
    if validated.issues is None or not coerce:
        return _finish(selected, validated)
    coerced = coerce_sync(value, validated, validate)
    return _finish(selected, coerced.result, coerced)


@overload
async def aextract_json(
    text: str,
    /,
    *,
    model: None = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[Any]: ...
@overload
async def aextract_json(
    text: str,
    /,
    *,
    model: ModelLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[T]: ...
@overload
async def aextract_json(
    text: str,
    /,
    *,
    model: AdapterLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[T]: ...
@overload
async def aextract_json(
    text: str,
    /,
    *,
    model: Callable[[Any], Awaitable[T]],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[T]: ...
@overload
async def aextract_json(
    text: str,
    /,
    *,
    model: Callable[[Any], T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[T]: ...
async def aextract_json(
    text: str,
    /,
    *,
    model: Any = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> ExtractResult[Any]:
    """`extract_json` for validators that return an awaitable (and any other validator)."""
    selected = _select(text, pick, repair, expect)
    if isinstance(selected, JsonFailure):
        return selected
    if model is None:
        return _finish(selected)
    validate = async_validator(model)
    value = selected.candidate.value
    validated = await validate(value)
    if validated.issues is None or not coerce:
        return _finish(selected, validated)
    coerced = await coerce_async(value, validated, validate)
    return _finish(selected, coerced.result, coerced)


_CANNOT_EXTRACT = "Cannot extract JSON"


@overload
def extract_json_or_raise(
    text: str,
    /,
    *,
    model: None = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> Any: ...
@overload
def extract_json_or_raise(
    text: str,
    /,
    *,
    model: ModelLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> T: ...
@overload
def extract_json_or_raise(
    text: str,
    /,
    *,
    model: AdapterLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> T: ...
@overload
def extract_json_or_raise(
    text: str,
    /,
    *,
    model: Callable[[Any], T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> T: ...
def extract_json_or_raise(
    text: str,
    /,
    *,
    model: Any = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> Any:
    """`extract_json` that returns the value or raises `LlmmendJsonError` (`code` says why)."""
    result = extract_json(text, model=model, pick=pick, repair=repair, expect=expect, coerce=coerce)
    if isinstance(result, JsonOk):
        return result.value
    if isinstance(result, JsonSchemaMismatch):
        raise json_error(
            result.error, _CANNOT_EXTRACT, text, result.issues, None, result.schema_issues
        )
    raise json_error(result.error, _CANNOT_EXTRACT, text, result.issues, result.at)


@overload
def extract_all_json(
    text: str,
    /,
    *,
    model: None = None,
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> list[Any]: ...
@overload
def extract_all_json(
    text: str,
    /,
    *,
    model: ModelLike[T],
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> list[T]: ...
@overload
def extract_all_json(
    text: str,
    /,
    *,
    model: AdapterLike[T],
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> list[T]: ...
@overload
def extract_all_json(
    text: str,
    /,
    *,
    model: Callable[[Any], T],
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> list[T]: ...
def extract_all_json(
    text: str,
    /,
    *,
    model: Any = None,
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> list[Any]:
    """Every Candidate in the Reply, in order; with `model`, only the values that pass it.

    >>> extract_all_json('A: {"id": 1} B: [2]')
    [{'id': 1}, [2]]
    """
    values = [c.value for c in locate(text, repair).candidates if _matches(c.value, expect)]
    if model is None:
        return values
    validate = sync_validator(model)
    out: list[Any] = []
    for value in values:
        validated = validate(value)
        if validated.issues is not None and coerce:
            validated = coerce_sync(value, validated, validate).result
        if validated.issues is None:
            out.append(validated.value)
    return out
