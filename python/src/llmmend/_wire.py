"""`to_wire`: llmmend values as the JSON the TypeScript package produces (ADR 0006)."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from typing import Any

# Python names that differ from the wire names by more than case.
_RENAMES = {"from_type": "from", "to_type": "to"}


def _camel(name: str) -> str:
    renamed = _RENAMES.get(name)
    if renamed is not None:
        return renamed
    head, *rest = name.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in rest)


def _omitted(field: dataclasses.Field[Any], value: object) -> bool:
    """A field left out of the wire form: equal to its default (absent in TypeScript)."""
    if not field.init:
        return False  # a discriminant (`ok`, `type`, `error`): always present
    if field.default is not dataclasses.MISSING:
        return bool(value == field.default)
    if field.default_factory is not dataclasses.MISSING:
        return bool(value == field.default_factory())
    return False


def to_wire(value: object) -> Any:
    """Convert llmmend dataclasses, recursively, to the JSON shape of the TypeScript package.

    Keys become camelCase, fields equal to their default are left out, tuples become lists and
    `retry_after` (seconds) becomes `retryAfter` in milliseconds. Anything else passes through.

    >>> from llmmend.json import Issue
    >>> to_wire([Issue(code="trailing_comma", at=5)])
    [{'code': 'trailing_comma', 'at': 5}]
    """
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        out: dict[str, Any] = {}
        for field in dataclasses.fields(value):
            item = getattr(value, field.name)
            if _omitted(field, item):
                continue
            if field.name == "retry_after" and isinstance(item, int | float):
                ms = item * 1000
                item = int(ms) if float(ms).is_integer() else ms
            out[_camel(field.name)] = to_wire(item)
        return out
    if isinstance(value, list | tuple):
        return [to_wire(item) for item in value]
    if isinstance(value, Mapping):
        return {key: to_wire(item) for key, item in value.items()}
    return value
