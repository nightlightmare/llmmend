"""`repair_json`: JSON text the way models break it, made valid."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any

from llmmend.json._issue import Issue
from llmmend.json._parser import ParseFailure, parse_json
from llmmend.json._position import json_error

_SURROGATE = re.compile("[\ud800-\udfff]")


@dataclass(frozen=True, slots=True, kw_only=True)
class RepairedJson:
    """Valid JSON text and the Issues fixed to get it."""

    json: str
    issues: tuple[Issue, ...]


def _finite(value: Any) -> Any:
    """Replace infinite numbers with None, as `JSON.stringify` does; no recursion."""
    if isinstance(value, float):
        return None if math.isinf(value) else value
    if not isinstance(value, dict | list):
        return value
    stack = [value]
    while stack:
        container = stack.pop()
        keys = container.keys() if isinstance(container, dict) else range(len(container))
        for key in keys:
            item = container[key]
            if isinstance(item, float) and math.isinf(item):
                container[key] = None
            elif isinstance(item, dict | list):
                stack.append(item)
    return value


def _stringify(value: Any) -> str:
    """`JSON.stringify` of a parsed value: compact, lone surrogates escaped."""
    text = json.dumps(_finite(value), ensure_ascii=False, separators=(",", ":"))
    return _SURROGATE.sub(lambda m: f"\\u{ord(m.group()):04x}", text)


def repair_json(text: str, /) -> RepairedJson:
    """Repair JSON text and return valid JSON plus the Issues fixed.

    Fixes trailing commas, single quotes, unquoted keys, Python literals, `NaN`, raw control
    characters, comments and Truncation. The whole text must be one value: use `extract_json`
    for a Reply with text around it. Raises `LlmmendJsonError` when the text cannot be repaired.

    >>> repair_json("{'a': True, b: [1, 2,]").json
    '{"a":true,"b":[1,2]}'
    """
    result = parse_json(text, repair="full")
    if isinstance(result, ParseFailure):
        raise json_error(result.error, "Cannot repair JSON", text, result.issues, result.at)
    return RepairedJson(json=_stringify(result.value), issues=tuple(result.issues))
