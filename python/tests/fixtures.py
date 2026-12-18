"""Reads the shared fixture corpus (ADR 0005) and runs its call cases.

The corpus is read where the TypeScript suite reads it: `test/fixtures/` and
`test/sse/__snapshots__/` at the repository root. The case format is described in
`test/fixtures/README.md`.
"""

from __future__ import annotations

import asyncio
import builtins
import importlib
import json
import math
import re
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from pathlib import Path
from typing import Any, TypeVar

import pytest

from llmmend import LlmmendHttpError, SchemaIssue, SchemaMismatch, to_wire
from llmmend._text import utf16_len

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "test" / "fixtures"
SNAPSHOTS = ROOT / "test" / "sse" / "__snapshots__"
SSE = FIXTURES / "sse"

Case = dict[str, Any]
T = TypeVar("T")

# TypeScript names whose Python name is not their snake_case (ADR 0006).
RENAMES = {"extractJsonOrThrow": "extract_json_or_raise"}
# TypeScript option names whose Python name is not their snake_case.
OPTION_RENAMES = {"schema": "model", "from": "cut"}
# TypeScript errors raised as another Python exception.
ERRORS = {"RangeError": "ValueError"}
# Fields that hold offsets into the case's text: UTF-16 in the files, code points in Python.
OFFSETS = frozenset({"at", "start", "end"})


def run(coroutine: Coroutine[Any, Any, T]) -> T:
    """Run a coroutine to completion in a fresh event loop."""
    return asyncio.run(coroutine)


def snake(name: str) -> str:
    """`extractAllJson` → `extract_all_json`; a trailing `Async` becomes the `a` prefix."""
    if name in RENAMES:
        return RENAMES[name]
    prefix = ""
    if name.endswith("Async"):
        name = name[: -len("Async")]
        prefix = "a"
    # `parseSSE` → `parse_sse`, `encodeSSEMessage` → `encode_sse_message`.
    return prefix + re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()


def load(name: str) -> list[Case]:
    """The cases of `test/fixtures/cases/<name>.json`."""
    cases: list[Case] = json.loads((FIXTURES / "cases" / f"{name}.json").read_text("utf-8"))
    return cases


def read(path: Path) -> str:
    """A fixture file as text, line endings untouched."""
    return path.read_bytes().decode("utf-8")


_SPECIAL = {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf, "-0": -0.0}


def _graphemes(text: str) -> int:
    from llmmend.chunk._graphemes import graphemes

    return len(graphemes(text))


# The token counters a `{"$count": ...}` names (format: test/fixtures/README.md).
COUNTERS: dict[str, Callable[[str], int]] = {
    "chars": len,
    "length": utf16_len,
    "graphemes": _graphemes,
}


def decode(value: Any, text: str | None = None) -> Any:
    """Replace `{"$num": ...}` with the number, `{"$at": n}` with an offset into `text`,
    `{"$bytes": hex}` with the bytes, `$shape`, `$count` and `$regex` with a validator,
    a token counter and a pattern, and `$trusted`, `$http` and `$event` with `Trusted`,
    `LlmmendHttpError` and `ErrorEvent`."""
    if isinstance(value, list):
        return [decode(v, text) for v in value]
    if isinstance(value, dict):
        if "$num" in value:
            return _SPECIAL[value["$num"]]
        if "$bytes" in value:
            return bytes.fromhex(value["$bytes"])
        if "$at" in value:
            return code_points(text or "", value["$at"])
        if "$shape" in value:
            return shape_validator(value["$shape"])
        if "$count" in value:
            return COUNTERS[value["$count"]]
        if "$regex" in value:
            return re.compile(value["$regex"])
        if "$trusted" in value:
            from llmmend.prompt import trusted

            return trusted(value["$trusted"])
        if "$http" in value:
            http = value["$http"]
            return LlmmendHttpError(http["status"], http["headers"], http["body"])
        if "$event" in value:
            from llmmend.sse import ErrorEvent

            return ErrorEvent(message=value["$event"]["message"], raw=value["$event"]["raw"])
        return {k: decode(v, text) for k, v in value.items()}
    return value


def _shape_issues(shape: Any, value: Any, path: tuple[str | int, ...]) -> list[SchemaIssue]:
    if isinstance(shape, str):
        ok = {
            "number": isinstance(value, int | float) and not isinstance(value, bool),
            "string": isinstance(value, str),
            "boolean": isinstance(value, bool),
            "null": value is None,
        }[shape]
        return [] if ok else [SchemaIssue(message=f"expected {shape}", path=path)]
    if isinstance(shape, list):
        if not isinstance(value, list):
            return [SchemaIssue(message="expected array", path=path)]
        return [i for k, v in enumerate(value) for i in _shape_issues(shape[0], v, (*path, k))]
    if "$min" in shape:
        number = isinstance(value, int | float) and not isinstance(value, bool)
        if number and value >= shape["$min"]:
            return []
        return [SchemaIssue(message=f"expected number >= {shape['$min']}", path=path)]
    if not isinstance(value, dict):
        return [SchemaIssue(message="expected object", path=path)]
    return [
        i for k, s in shape.items() for i in _shape_issues(s, value.get(k, _MISSING), (*path, k))
    ]


_MISSING = object()


def shape_validator(shape: Any) -> Callable[[Any], Any]:
    """The validator a `{"$shape": ...}` stands for (format: test/fixtures/README.md)."""

    def validate(value: Any) -> Any:
        issues = _shape_issues(shape, value, ())
        if issues:
            raise SchemaMismatch(issues)
        return value

    return validate


def code_points(text: str, utf16: int) -> int:
    """A UTF-16 offset into `text` as a code point offset."""
    units = 0
    for i, ch in enumerate(text):
        if units >= utf16:
            return i
        units += 2 if ch > "\uffff" else 1
    return len(text)


def offsets(value: Any, text: str) -> Any:
    """`value` with every `at`, `start` and `end` converted from UTF-16 to code points.

    Only when `text` has a character above U+FFFF; `value` fields (parsed data) are left alone.
    """
    if not any(ch > "\uffff" for ch in text):
        return value
    if isinstance(value, list):
        return [offsets(v, text) for v in value]
    if isinstance(value, dict):
        return {
            k: (
                code_points(text, v)
                if k in OFFSETS and isinstance(v, int)
                else v
                if k == "value"
                else offsets(v, text)
            )
            for k, v in value.items()
        }
    return value


def kwargs(opts: Mapping[str, Any]) -> dict[str, Any]:
    """An options object as keyword arguments with snake_case names, nested keys included."""
    return {
        OPTION_RENAMES.get(k, snake(k)): kwargs(v) if isinstance(v, dict) else v
        for k, v in opts.items()
    }


def same(actual: Any, expected: Any) -> bool:
    """Deep equality as Vitest's `toEqual`, with NaN equal to itself and bools not numbers."""
    if isinstance(expected, float) and math.isnan(expected):
        return isinstance(actual, float) and math.isnan(actual)
    if isinstance(expected, bool) or isinstance(actual, bool):
        return actual is expected
    if isinstance(expected, dict):
        return (
            isinstance(actual, dict)
            and actual.keys() == expected.keys()
            and all(same(actual[k], v) for k, v in expected.items())
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(same(a, e) for a, e in zip(actual, expected, strict=True))
        )
    return type(actual) in (int, float, str, type(None)) and bool(actual == expected)


def subset(actual: Any, expected: Any) -> bool:
    """`toMatchObject`: every key of `expected` matches; arrays match element by element."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            k in actual and subset(actual[k], v) for k, v in expected.items()
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(subset(a, e) for a, e in zip(actual, expected, strict=True))
        )
    return same(actual, expected)


def title(case: Case) -> str:
    """A readable test id for a case."""
    args = [*case["args"], *([case["opts"]] if "opts" in case else [])]
    shown = ", ".join(json.dumps(a, ensure_ascii=False)[:60] for a in args)
    return f"{snake(case['call'])}({shown})"


def params(cases: list[Case]) -> pytest.MarkDecorator:
    """`pytest.mark.parametrize` arguments for a list of cases."""
    return pytest.mark.parametrize("case", cases, ids=[title(c) for c in cases])


def _error_class(name: str) -> type[BaseException]:
    name = ERRORS.get(name, name)
    llmmend = importlib.import_module("llmmend")
    if name in llmmend.__all__:
        found: type[BaseException] = getattr(llmmend, name)
        return found
    builtin: type[BaseException] = getattr(builtins, name)
    return builtin


def call(fn: Callable[..., Any], args: list[Any], opts: dict[str, Any]) -> Any:
    """Call `fn`, running it to completion if it is a coroutine function."""
    result = fn(*args, **opts)
    if isinstance(result, Awaitable):
        return run(_await(result))
    return result


async def _await(awaitable: Awaitable[T]) -> T:
    return await awaitable


def check(functions: Any, case: Case, *, convert: Callable[[Any], Any] = to_wire) -> None:
    """Run a case against `functions` (a module or namespace) and check its outcome."""
    fn: Callable[..., Any] = getattr(functions, snake(case["call"]))
    text = case["args"][0] if case["args"] and isinstance(case["args"][0], str) else ""
    args = decode(case["args"], text)
    opts = kwargs(decode(case.get("opts", {}), text))
    if "throws" in case:
        throws = case["throws"]
        with pytest.raises(_error_class(throws["name"])) as caught:
            call(fn, args, opts)
        error = caught.value
        for key, want in offsets(throws, text).items():
            if key == "name":
                continue
            got = str(error) if key == "message" else getattr(error, snake(key), None)
            assert same(convert(got), want), f"{key}: {got!r} != {want!r}"
        return
    result = convert(call(fn, args, opts))
    if "returns" in case:
        want = offsets(decode(case["returns"], text), text)
        assert same(result, want), f"\n{result!r}\n!=\n{want!r}"
    if "matches" in case:
        pattern = case["matches"]
        if isinstance(pattern, str):
            assert isinstance(result, str)
            assert re.search(pattern, result), result
        else:
            want = offsets(decode(pattern, text), text)
            assert subset(result, want), f"\n{result!r}\ndoes not match\n{want!r}"


def sse_providers() -> dict[str, str]:
    """The Provider each SSE fixture directory is read with (`sse/providers.json`)."""
    providers: dict[str, str] = json.loads((SSE / "providers.json").read_text("utf-8"))
    return providers


def sse_fixtures() -> list[tuple[str, str, bytes]]:
    """Every recorded and synthetic stream: `(directory/case, provider, bytes)`."""
    return [
        (f"{folder}/{path.stem}", provider, path.read_bytes())
        for folder, provider in sse_providers().items()
        for path in sorted((SSE / folder).glob("*.sse"))
    ]


def sse_snapshot(name: str) -> Any:
    """The events a fixture must give, in the TypeScript JSON shape."""
    return json.loads((SNAPSHOTS / f"{name}.json").read_text("utf-8"))
