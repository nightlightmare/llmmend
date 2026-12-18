"""Adapter for OpenAI Chat Completions and the OpenAI-compatible APIs that share its format."""

from __future__ import annotations

from types import MappingProxyType

from llmmend._usage import from_chat
from llmmend.sse._events import (
    ErrorEvent,
    LlmEvent,
    OtherEvent,
    ReasoningEvent,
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
        "stop": "end",
        "length": "max_tokens",
        "tool_calls": "tool_use",
        "function_call": "tool_use",
        "content_filter": "refused",
    }
)


class _Stream:
    __slots__ = (
        "_blocks",
        "_raw_stop",
        "_reasoning_block",
        "_refused",
        "_response_id",
        "_text_block",
        "_tool_blocks",
    )

    def __init__(self) -> None:
        # Chat Completions has no Blocks, so they are numbered here in order of first
        # appearance: reasoning, text and each tool call (keyed by its `tool_calls[].index`).
        self._blocks = 0
        self._reasoning_block: int | None = None
        self._text_block: int | None = None
        self._tool_blocks: dict[int, int] = {}
        self._raw_stop: str | None = None
        self._refused = False
        self._response_id: str | None = None

    def _next_block(self) -> int:
        block = self._blocks
        self._blocks += 1
        return block

    def __call__(self, sse: SSEEvent) -> list[LlmEvent]:
        if sse.data == "[DONE]":
            # A refusal (structured outputs) ends with `stop`; it still is a refusal.
            reason: StopReason = (
                "refused"
                if self._refused and self._raw_stop == "stop"
                else map_stop(self._raw_stop, _STOP_REASONS)
            )
            return done(reason, self._raw_stop, self._response_id)
        raw = parse_object(sse.data)
        if raw is not None and truthy(raw.get("error")):
            return [ErrorEvent(message=message(raw.get("error")), raw=raw)]
        if raw is None or (not truthy(raw.get("choices")) and not truthy(raw.get("usage"))):
            return [OtherEvent(raw=sse)]
        if self._response_id is None:
            self._response_id = string(raw.get("id"))

        events: list[LlmEvent] = []
        # Only one answer per stream (ADR 0001): alternative choices are ignored.
        choices = raw.get("choices")
        choice = obj(choices[0] if isinstance(choices, list) and choices else None)
        delta = obj(choice.get("delta"))
        reasoning = text(delta.get("reasoning_content")) or text(delta.get("reasoning"))
        if reasoning:
            if self._reasoning_block is None:
                self._reasoning_block = self._next_block()
            events.append(ReasoningEvent(index=self._reasoning_block, text=reasoning))
        refusal = text(delta.get("refusal"))
        content = text(delta.get("content")) or refusal
        if content:
            if refusal:
                self._refused = True
            if self._text_block is None:
                self._text_block = self._next_block()
            events.append(TextEvent(index=self._text_block, text=content))
        calls = delta.get("tool_calls")
        for i, item in enumerate(calls if isinstance(calls, list) else ()):
            call = obj(item)
            key = index(call.get("index"), i)
            block = self._tool_blocks.get(key)
            fn = obj(call.get("function"))
            if block is None:
                block = self._next_block()
                self._tool_blocks[key] = block
                events.append(
                    ToolCallStartEvent(
                        index=block, id=text(call.get("id")), name=text(fn.get("name"))
                    )
                )
            args = text(fn.get("arguments"))
            if args:
                events.append(ToolCallDeltaEvent(index=block, args_delta=args))
        finish = choice.get("finish_reason")
        if finish is not None:
            self._raw_stop = string(finish)

        if truthy(raw.get("usage")):
            events.append(usage_event(from_chat(raw.get("usage"))))
        return events


openai = Adapter("openai", _Stream)
"""Adapter for OpenAI Chat Completions and the OpenAI-compatible APIs."""
