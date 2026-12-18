"""What the adapters share: JSON payloads read as JavaScript reads them, and the final event."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from llmmend._text import js_number_str
from llmmend._usage import LlmUsage
from llmmend.sse._events import DoneEvent, LlmEvent, SSEEvent, StopReason, UsageEvent


def _reject(constant: str) -> Any:
    raise ValueError(constant)


def parse_object(data: str) -> dict[str, Any] | None:
    """An event's `data` as a JSON object, as `JSON.parse` reads it; anything else gives None.

    `NaN`, `Infinity` and `-Infinity` are rejected, as `JSON.parse` rejects them (design Q51). An
    array is an object without the keys an adapter reads, as in JavaScript.
    """
    try:
        value = json.loads(data, parse_constant=_reject)
    except (ValueError, RecursionError):
        return None
    if isinstance(value, dict):
        return value
    return {} if isinstance(value, list) else None


def truthy(value: Any) -> bool:
    """JavaScript truthiness: an empty object or array is true, `0`, `""` and `NaN` are false."""
    if value is None or value is False:
        return False
    if isinstance(value, str):
        return value != ""
    if isinstance(value, int | float):
        return value == value and value != 0
    return True


def obj(value: Any) -> Mapping[str, Any]:
    """`value` if it is an object, else an empty one: `value?.key` is `obj(value).get(key)`."""
    return value if isinstance(value, dict) else {}


def text(value: Any) -> str:
    """`value` if it is a string, else `""`."""
    return value if isinstance(value, str) else ""


def string(value: Any) -> str | None:
    """`value` if it is a string, else None."""
    return value if isinstance(value, str) else None


def index(value: Any, default: int = 0) -> int:
    """A Block or tool call index: an integer, else `default` (`raw.index ?? 0`)."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return default


def message(raw: Any, default: str = "Provider error") -> str:
    """An error's `message`, or `default`."""
    found = obj(raw).get("message")
    return found if isinstance(found, str) else default


def done(stop_reason: StopReason, raw: str | None, response_id: str | None) -> list[LlmEvent]:
    """The final event, with the raw stop reason and the response id when there are any."""
    return [DoneEvent(stop_reason=stop_reason, raw_stop_reason=raw, response_id=response_id)]


def usage_event(usage: LlmUsage) -> UsageEvent:
    """A usage snapshot as an event."""
    return UsageEvent(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_write_tokens=usage.cache_write_tokens,
        reasoning_tokens=usage.reasoning_tokens,
    )


def map_stop(raw: str | None, reasons: Mapping[str, StopReason]) -> StopReason:
    """The Stop reason of a Provider's raw stop reason, mapped through `reasons`."""
    return (reasons.get(raw) if raw is not None else None) or "unknown"


_SURROGATE = re.compile("[\ud800-\udfff]")


def _escape(match: re.Match[str]) -> str:
    return f"\\u{ord(match.group()):04x}"


def stringify(value: Any) -> str:
    """`JSON.stringify` of a parsed JSON value, byte for byte (numbers printed as JavaScript)."""
    if value is None or isinstance(value, bool):
        return "null" if value is None else "true" if value else "false"
    if isinstance(value, str):
        # Lone surrogates are escaped, as the well-formed `JSON.stringify` escapes them.
        return _SURROGATE.sub(_escape, json.dumps(value, ensure_ascii=False))
    if isinstance(value, int | float):
        number = float(value) if isinstance(value, float) or abs(value) > 2**53 else value
        if isinstance(number, float):
            return js_number_str(number) if math.isfinite(number) else "null"
        return str(number)
    if isinstance(value, dict):
        items = (f"{stringify(str(k))}:{stringify(v)}" for k, v in value.items())
        return "{" + ",".join(items) + "}"
    if isinstance(value, list | tuple):
        return "[" + ",".join(stringify(v) for v in value) + "]"
    return "null"


@dataclass(frozen=True, slots=True)
class Adapter:
    """A built-in adapter: `create()` makes the per-stream mapper."""

    name: str
    factory: Callable[[], Callable[[SSEEvent], Sequence[LlmEvent]]]

    def create(self) -> Callable[[SSEEvent], Sequence[LlmEvent]]:
        """A fresh mapper for one stream (ADR 0001)."""
        return self.factory()
