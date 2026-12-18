"""The `'auto'` adapter: picks the adapter from the first event that shows the stream's format."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Literal

from llmmend._errors import LlmmendError
from llmmend.sse._events import ErrorEvent, LlmEvent, SSEEvent
from llmmend.sse.providers._anthropic import anthropic
from llmmend.sse.providers._gemini import gemini
from llmmend.sse.providers._openai import openai
from llmmend.sse.providers._openai_responses import openai_responses
from llmmend.sse.providers._shared import Adapter, message, obj, parse_object, truthy

MAX_UNDECIDED = 20
"""How many undecided events to hold before giving up."""


def _detect(raw: dict[str, Any]) -> Adapter | Literal["error"] | None:
    """The adapter a payload's shape belongs to; `error` for an error in any known shape."""
    kind = raw.get("type")
    if kind == "error" or truthy(raw.get("error")):
        return "error"
    if isinstance(kind, str):
        if kind.startswith("response."):
            return openai_responses
        if kind.startswith(("message_", "content_block_")):
            return anthropic
    if truthy(raw.get("choices")):
        return openai
    if truthy(raw.get("candidates")) or truthy(raw.get("promptFeedback")):
        return gemini
    return None


class _Stream:
    __slots__ = ("_adapter", "_undecided")

    def __init__(self) -> None:
        self._adapter: Callable[[SSEEvent], Sequence[LlmEvent]] | None = None
        # Events seen before the format was clear (`ping`, empty or non-JSON data), replayed.
        self._undecided: list[SSEEvent] = []

    def __call__(self, sse: SSEEvent) -> Sequence[LlmEvent]:
        if self._adapter is not None:
            return self._adapter(sse)
        raw = parse_object(sse.data)
        found = None if raw is None else _detect(raw)
        if found == "error":
            # An error before the answer started looks alike for every Provider.
            error = obj(raw).get("error")
            return [ErrorEvent(message=message(error, message(raw)), raw=raw)]
        if found is None:
            self._undecided.append(sse)
            if len(self._undecided) < MAX_UNDECIDED:
                return []
            raise LlmmendError(
                "unknown_provider",
                f"Cannot detect the Provider from the first {MAX_UNDECIDED} events: "
                "pass `provider`",
            )
        adapter = self._adapter = found.create()
        events = [event for held in (*self._undecided, sse) for event in adapter(held)]
        self._undecided.clear()
        return events


auto = Adapter("auto", _Stream)
"""Picks the adapter from the first event that shows the stream's format."""
