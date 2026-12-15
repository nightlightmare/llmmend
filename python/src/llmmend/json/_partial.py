"""`parse_partial_json`: JSON that is still arriving, for progressive UIs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from llmmend.json._locate import locate


@dataclass(frozen=True, slots=True, kw_only=True)
class PartialJson:
    """The value so far (None until an object or array starts), and whether it is finished."""

    value: Any = None
    complete: bool


def parse_partial_json(text: str, /) -> PartialJson:
    """Read the first object or array of a Reply as far as it goes.

    A preamble and a code fence are skipped. An unfinished string is returned as is, so it grows
    as text arrives; an unfinished number or literal, and a key without a value, are left out
    until they finish; a value once returned as finished never changes later. Never raises.

    >>> parse_partial_json('Here: {"title": "Hel')
    PartialJson(value={'title': 'Hel'}, complete=False)
    """
    candidates = locate(text, "partial", True).candidates
    if not candidates:
        return PartialJson(value=None, complete=False)
    candidate = candidates[0]
    complete = not any(i.code == "truncated_closed" for i in candidate.issues)
    return PartialJson(value=candidate.value, complete=complete)
