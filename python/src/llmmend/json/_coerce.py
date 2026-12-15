"""Schema-guided coercion, the opt-in `coerce` option.

When a validator rejects a value, try the type slips models make (`"42"` for 42, `"true"` for
true, and back) at the paths its issues name. Messages are never read, so it works the same for
every validator.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Generator
from dataclasses import dataclass
from typing import Any

from llmmend._text import js_number_str
from llmmend.json._issue import CoercedType, Issue
from llmmend.json._scanner import to_number
from llmmend.json._validate import SchemaIssue, Validated

Key = str | int

MAX_PASSES = 32
"""Upper bound on passes, whatever the number of issues."""

_NUMBER = re.compile("-?(?:0|[1-9][0-9]*)(?:\\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_CANONICAL_INDEX = re.compile("0|[1-9][0-9]*")
_ABSENT: Any = object()


def _same_path(a: tuple[Key, ...], b: tuple[Key, ...]) -> bool:
    return len(a) == len(b) and all(str(x) == str(y) for x, y in zip(a, b, strict=True))


def _index(container: list[Any], key: Key) -> int | None:
    """`key` as an index of `container`, as JavaScript reads `array[key]`, or None."""
    if isinstance(key, str):
        if _CANONICAL_INDEX.fullmatch(key) is None:
            return None
        key = int(key)
    return key if 0 <= key < len(container) else None


def _get(value: Any, path: tuple[Key, ...]) -> Any:
    for key in path:
        if isinstance(value, dict):
            value = value.get(str(key), _ABSENT)
        elif isinstance(value, list) and (index := _index(value, key)) is not None:
            value = value[index]
        else:
            return _ABSENT
        if value is _ABSENT:
            return _ABSENT
    return value


def _set(value: Any, path: tuple[Key, ...], new: Any) -> Any:
    """`value` with `new` at `path`, copying the containers on the way: `value` is not changed."""
    if not path:
        return new
    key, rest = path[0], path[1:]
    if isinstance(value, list):
        copy = list(value)
        index = _index(copy, key)
        assert index is not None  # _get found it
        copy[index] = _set(copy[index], rest, new)
        return copy
    out = dict(value)
    out[str(key)] = _set(out[str(key)], rest, new)
    return out


def _alternatives(value: Any) -> list[Any]:
    """What a model may have meant instead of `value`."""
    if isinstance(value, bool):
        return ["true" if value else "false"]
    if isinstance(value, int):
        return [str(value)]
    if isinstance(value, float):
        return [js_number_str(value)]
    if not isinstance(value, str):
        return []
    if _NUMBER.fullmatch(value):
        return [to_number(value)]
    if value in ("true", "false"):
        return [value == "true"]
    return [None] if value == "null" else []


def _type_of(value: Any) -> CoercedType:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    return "string" if isinstance(value, str) else "number"


@dataclass(slots=True)
class Coerced:
    """The value after coercion, its verdict, and one `coerced` Issue per change kept."""

    value: Any
    result: Validated
    issues: list[Issue]


def _keys(issue: SchemaIssue) -> tuple[Key, ...]:
    return issue.path


def coercion(value: Any, result: Validated) -> Generator[Any, Validated, Coerced]:
    """The steps of coercing `value`, which `result` rejected.

    Yields each value to validate and takes its verdict back, so one loop serves sync and async
    validators. A pass keeps the first change that makes the issue at its path go away; there are
    at most as many passes as issues, and at most 32.
    """
    issues: list[Issue] = []
    passes = min(len(result.issues or ()), MAX_PASSES)
    while result.issues and passes > 0:
        passes -= 1
        kept = False
        for issue in result.issues:
            path = _keys(issue)
            before = _get(value, path)
            for after in _alternatives(before):
                candidate = _set(value, path, after)
                tried = yield candidate
                if tried.issues and any(_same_path(_keys(i), path) for i in tried.issues):
                    continue
                value = candidate
                result = tried
                issues.append(
                    Issue(
                        code="coerced",
                        path=path,
                        from_type=_type_of(before),
                        to_type=_type_of(after),
                    )
                )
                kept = True
                break
            if kept:
                break
        if not kept:
            break
    return Coerced(value, result, issues)


def coerce_sync(value: Any, result: Validated, validate: Callable[[Any], Validated]) -> Coerced:
    """Run `coercion` with a validator that answers synchronously."""
    steps = coercion(value, result)
    try:
        candidate = next(steps)
        while True:
            candidate = steps.send(validate(candidate))
    except StopIteration as done:
        coerced: Coerced = done.value
        return coerced


async def coerce_async(
    value: Any, result: Validated, validate: Callable[[Any], Awaitable[Validated]]
) -> Coerced:
    """Run `coercion` with any validator."""
    steps = coercion(value, result)
    try:
        candidate = next(steps)
        while True:
            candidate = steps.send(await validate(candidate))
    except StopIteration as done:
        coerced: Coerced = done.value
        return coerced
