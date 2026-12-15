"""The `model=` validator protocol (ADR 0006).

A model is an object with `model_validate` (a Pydantic model), an object with `validate_python`
(a Pydantic `TypeAdapter`), or any callable. It rejects a value by raising `ValueError` or
`TypeError`; any other exception propagates.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any, Protocol, TypeAlias, TypeVar

from llmmend._errors import LlmmendError

T = TypeVar("T")
T_co = TypeVar("T_co", covariant=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaIssue:
    """One thing a validator rejected, at `path` in the value."""

    message: str
    path: tuple[str | int, ...] = ()


class SchemaMismatch(ValueError):
    """Raise it from a validator to reject a value with paths, which `coerce` follows.

    >>> SchemaMismatch(["expected a number"]).issues
    (SchemaIssue(message='expected a number', path=()),)
    """

    issues: tuple[SchemaIssue, ...]

    def __init__(self, issues: Iterable[SchemaIssue | str]) -> None:
        self.issues = tuple(SchemaIssue(message=i) if isinstance(i, str) else i for i in issues)
        super().__init__("; ".join(i.message for i in self.issues))


class ModelLike(Protocol[T_co]):
    """A Pydantic model class, or anything with `model_validate`."""

    def model_validate(self, obj: Any, /) -> T_co: ...


class AdapterLike(Protocol[T_co]):
    """A Pydantic `TypeAdapter`, or anything with `validate_python`."""

    def validate_python(self, obj: Any, /) -> T_co: ...


Validator: TypeAlias = ModelLike[T] | AdapterLike[T] | Callable[[Any], T]
"""What `model=` takes."""

AsyncValidator: TypeAlias = Validator[T] | Callable[[Any], Awaitable[T]]
"""What `model=` takes in `aextract_json`."""


@dataclass(slots=True)
class Validated:
    """A validator's verdict: the output value, or the issues (Standard Schema's result)."""

    value: Any = None
    issues: tuple[SchemaIssue, ...] | None = None


def _path(loc: Any) -> tuple[str | int, ...]:
    if isinstance(loc, str | int):
        loc = (loc,)
    try:
        return tuple(p if isinstance(p, str | int) else str(p) for p in loc)
    except TypeError:
        return ()


def schema_issues(error: Exception) -> tuple[SchemaIssue, ...]:
    """The issues of a rejection: from `SchemaMismatch`, `errors()` (Pydantic) or the message."""
    if isinstance(error, SchemaMismatch):
        return error.issues
    errors = getattr(error, "errors", None)
    if callable(errors):
        try:
            found = [
                SchemaIssue(message=str(e.get("msg", "")), path=_path(e.get("loc", ())))
                for e in errors()
            ]
        except Exception:  # a foreign `errors` that does not look like Pydantic's
            found = []
        if found:
            return tuple(found)
    return (SchemaIssue(message=str(error)),)


def _resolve(model: Any) -> Callable[[Any], Any]:
    """The function that validates with `model`; `TypeError` if it is none of the three kinds."""
    validate = getattr(model, "model_validate", None)
    if validate is None:
        validate = getattr(model, "validate_python", None)
    if validate is None:
        if not callable(model):
            raise TypeError(
                "model must have model_validate or validate_python, or be callable, "
                f"not {type(model).__name__}"
            )
        validate = model
    return validate  # type: ignore[no-any-return]


def _async_schema(result: Awaitable[Any]) -> LlmmendError:
    close = getattr(result, "close", None)
    if callable(close):
        close()  # no "coroutine was never awaited" warning
    return LlmmendError("async_schema", "The schema validates asynchronously: use aextract_json")


def sync_validator(model: Any) -> Callable[[Any], Validated]:
    """The model as a function returning a verdict; raises `async_schema` for an awaitable."""
    call = _resolve(model)

    def validate(value: Any) -> Validated:
        try:
            out = call(value)
        except (ValueError, TypeError) as error:
            return Validated(issues=schema_issues(error))
        if isinstance(out, Awaitable):
            raise _async_schema(out)
        return Validated(value=out)

    return validate


def async_validator(model: Any) -> Callable[[Any], Awaitable[Validated]]:
    """The model as a coroutine function returning a verdict; awaits an awaitable result."""
    call = _resolve(model)

    async def validate(value: Any) -> Validated:
        try:
            out = call(value)
            if isinstance(out, Awaitable):
                out = await out
        except (ValueError, TypeError) as error:
            return Validated(issues=schema_issues(error))
        return Validated(value=out)

    return validate
