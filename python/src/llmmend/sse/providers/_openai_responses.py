"""Adapter for the OpenAI Responses API stream."""

from __future__ import annotations

from typing import Any

from llmmend._usage import from_responses
from llmmend.sse._events import (
    ErrorEvent,
    LlmEvent,
    OtherEvent,
    ReasoningEvent,
    ReasoningSignatureEvent,
    SSEEvent,
    StopReason,
    TextEvent,
    ToolCallDeltaEvent,
    ToolCallStartEvent,
)
from llmmend.sse.providers._shared import (
    Adapter,
    done,
    index,
    message,
    obj,
    parse_object,
    string,
    text,
    truthy,
    usage_event,
)

# Events that carry nothing an LLM event needs: lifecycle, and `*.done` repeats of deltas.
_IGNORED = frozenset(
    {
        "response.created",
        "response.in_progress",
        "response.queued",
        "response.content_part.added",
        "response.content_part.done",
        "response.output_text.done",
        "response.refusal.done",
        "response.reasoning_summary_part.added",
        "response.reasoning_summary_part.done",
        "response.reasoning_summary_text.done",
        "response.reasoning_text.done",
        "response.function_call_arguments.done",
        "response.custom_tool_call_input.done",
    }
)

_ARGUMENTS = ("response.function_call_arguments.delta", "response.custom_tool_call_input.delta")

_MISSING: Any = object()


def _usage(raw: Any) -> list[LlmEvent]:
    return [usage_event(from_responses(raw))] if truthy(raw) else []


class _Stream:
    __slots__ = ("_refused", "_response_id", "_summary_parts", "_tools")

    def __init__(self) -> None:
        # Every output item is one Block and keeps its `output_index`, so only the tool call
        # items and the last summary part per reasoning item need remembering.
        self._tools: set[int] = set()
        self._summary_parts: dict[int, Any] = {}
        self._refused = False
        self._response_id: str | None = None

    def __call__(self, sse: SSEEvent) -> list[LlmEvent]:
        raw = parse_object(sse.data)
        other: list[LlmEvent] = [OtherEvent(raw=sse)]
        if raw is None:
            return other
        kind = raw.get("type")
        if kind is None:
            kind = sse.event
        response = obj(raw.get("response"))
        # `response.created` has the id already; later events with `response` repeat it.
        if self._response_id is None:
            self._response_id = string(response.get("id"))
        if not isinstance(kind, str):
            return other
        if kind in _IGNORED:
            return []
        at = index(raw.get("output_index"))
        delta = text(raw.get("delta"))
        if kind == "response.output_item.added":
            return self._added(obj(raw.get("item")), at, other)
        if kind == "response.output_item.done":
            item = obj(raw.get("item"))
            kind = item.get("type")
            signature = text(item.get("encrypted_content"))
            if kind == "reasoning" and signature:
                item_id = text(item.get("id")) or None
                return [ReasoningSignatureEvent(index=at, signature=signature, item_id=item_id)]
            return [] if kind in ("message", "reasoning") or at in self._tools else other
        if kind == "response.refusal.delta":
            self._refused = True
            return [TextEvent(index=at, text=delta)] if delta else []
        if kind == "response.output_text.delta":
            return [TextEvent(index=at, text=delta)] if delta else []
        if kind in ("response.reasoning_summary_text.delta", "response.reasoning_text.delta"):
            return self._reasoning(raw, at, delta)
        if kind in _ARGUMENTS:
            if at not in self._tools:
                return other
            return [ToolCallDeltaEvent(index=at, args_delta=delta)] if delta else []
        if kind == "response.completed":
            reason: StopReason = (
                "tool_use" if self._tools else "refused" if self._refused else "end"
            )
            return [*_usage(response.get("usage")), *done(reason, "completed", self._response_id)]
        if kind == "response.incomplete":
            found = obj(response.get("incomplete_details")).get("reason")
            raw_reason = "incomplete" if found is None else text(found)
            reason = (
                "max_tokens"
                if raw_reason == "max_output_tokens"
                else "refused"
                if raw_reason == "content_filter"
                else "unknown"
            )
            return [*_usage(response.get("usage")), *done(reason, raw_reason, self._response_id)]
        if kind == "response.failed":
            return [ErrorEvent(message=message(response.get("error")), raw=raw)]
        if kind == "error":
            return [ErrorEvent(message=message(raw), raw=raw)]
        # Built-in tools (web search, file search, code interpreter, …) and anything new.
        return other

    def _added(self, item: Any, at: int, other: list[LlmEvent]) -> list[LlmEvent]:
        kind = item.get("type")
        if kind in ("function_call", "custom_tool_call"):
            self._tools.add(at)
            return [
                ToolCallStartEvent(
                    index=at,
                    id=text(item.get("call_id")),
                    name=text(item.get("name")),
                    custom=kind == "custom_tool_call",
                    item_id=text(item.get("id")) or None,
                )
            ]
        return [] if kind in ("message", "reasoning") else other

    def _reasoning(self, raw: Any, at: int, delta: str) -> list[LlmEvent]:
        if not delta:
            return []
        # Summary parts of one reasoning item form one Block, a blank line apart.
        part = raw.get("summary_index", _MISSING)
        last = self._summary_parts.get(at, _MISSING)
        if part is not _MISSING:
            self._summary_parts[at] = part
        changed = last is not _MISSING and part is not _MISSING and part != last
        return [ReasoningEvent(index=at, text=f"\n\n{delta}" if changed else delta)]


openai_responses = Adapter("openai-responses", _Stream)
"""Adapter for the OpenAI Responses API stream."""
