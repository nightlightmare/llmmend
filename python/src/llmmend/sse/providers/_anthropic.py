"""Adapter for the Anthropic Messages API stream."""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

from llmmend._usage import from_anthropic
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
    map_stop,
    message,
    obj,
    parse_object,
    string,
    text,
    truthy,
    usage_event,
)

_STOP_REASONS: MappingProxyType[str, StopReason] = MappingProxyType(
    {
        "end_turn": "end",
        "max_tokens": "max_tokens",
        "model_context_window_exceeded": "max_tokens",
        "tool_use": "tool_use",
        "stop_sequence": "stop_sequence",
        "refusal": "refused",
        "pause_turn": "paused",
    }
)


class _Stream:
    __slots__ = ("_counts", "_raw_stop", "_response_id", "_tool_blocks")

    def __init__(self) -> None:
        # Blocks started as tool calls, so their argument deltas can be told from unknown Blocks.
        self._tool_blocks: set[int] = set()
        # `message_delta` may repeat only some counts, so each one keeps its latest value.
        self._counts: dict[str, Any] = {}
        self._raw_stop: str | None = None
        self._response_id: str | None = None

    def _usage(self, raw: Any) -> list[LlmEvent]:
        if not truthy(raw):
            return []
        # A count missing from this event (or `null`) keeps its earlier value.
        self._counts.update({k: v for k, v in obj(raw).items() if v is not None})
        return [usage_event(from_anthropic(self._counts))]

    def __call__(self, sse: SSEEvent) -> list[LlmEvent]:
        raw = parse_object(sse.data)
        other: list[LlmEvent] = [OtherEvent(raw=sse)]
        if raw is None:
            return other
        at = index(raw.get("index"))
        kind = raw.get("type")
        if kind == "message_start":
            msg = obj(raw.get("message"))
            self._response_id = string(msg.get("id"))
            return self._usage(msg.get("usage"))
        if kind == "content_block_start":
            return self._block(obj(raw.get("content_block")), at, other)
        if kind == "content_block_delta":
            return self._delta(obj(raw.get("delta")), at, other)
        if kind == "message_delta":
            stop = obj(raw.get("delta")).get("stop_reason")
            if stop is not None:
                self._raw_stop = string(stop)
            return self._usage(raw.get("usage"))
        if kind == "message_stop":
            return done(map_stop(self._raw_stop, _STOP_REASONS), self._raw_stop, self._response_id)
        if kind == "error":
            return [ErrorEvent(message=message(raw.get("error")), raw=raw)]
        if kind in ("ping", "content_block_stop"):
            return []
        return other

    def _block(self, block: Any, at: int, other: list[LlmEvent]) -> list[LlmEvent]:
        kind = block.get("type")
        if kind == "text":
            value = text(block.get("text"))
            return [TextEvent(index=at, text=value)] if value else []
        if kind == "thinking":
            events: list[LlmEvent] = []
            thinking = text(block.get("thinking"))
            if thinking:
                events.append(ReasoningEvent(index=at, text=thinking))
            signature = text(block.get("signature"))
            if signature:
                events.append(ReasoningSignatureEvent(index=at, signature=signature))
            return events
        if kind == "redacted_thinking":
            return [ReasoningEvent(index=at, text="", redacted=text(block.get("data")))]
        if kind == "tool_use":
            self._tool_blocks.add(at)
            return [
                ToolCallStartEvent(index=at, id=text(block.get("id")), name=text(block.get("name")))
            ]
        return other

    def _delta(self, delta: Any, at: int, other: list[LlmEvent]) -> list[LlmEvent]:
        kind = delta.get("type")
        if kind == "text_delta":
            value = text(delta.get("text"))
            return [TextEvent(index=at, text=value)] if value else []
        if kind == "thinking_delta":
            value = text(delta.get("thinking"))
            return [ReasoningEvent(index=at, text=value)] if value else []
        if kind == "signature_delta":
            value = text(delta.get("signature"))
            return [ReasoningSignatureEvent(index=at, signature=value)] if value else []
        if kind == "input_json_delta":
            # Server tools stream arguments too, but their Blocks surface as `other`.
            if at not in self._tool_blocks:
                return other
            value = text(delta.get("partial_json"))
            return [ToolCallDeltaEvent(index=at, args_delta=value)] if value else []
        return other


anthropic = Adapter("anthropic", _Stream)
"""Adapter for the Anthropic Messages API stream."""
