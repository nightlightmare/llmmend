"""Adapter for Google Gemini `streamGenerateContent` (`?alt=sse`)."""

from __future__ import annotations

from typing import Literal

from llmmend._usage import from_gemini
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
    message,
    obj,
    parse_object,
    string,
    stringify,
    text,
    truthy,
    usage_event,
)

_REFUSED = frozenset(
    {
        "SAFETY",
        "RECITATION",
        "LANGUAGE",
        "BLOCKLIST",
        "PROHIBITED_CONTENT",
        "SPII",
        "IMAGE_SAFETY",
        "IMAGE_PROHIBITED_CONTENT",
        "IMAGE_RECITATION",
        "ESCALATION",
        "PUP_LIMITED_DISABLED",
    }
)
_FAILED = frozenset(
    {
        "MALFORMED_FUNCTION_CALL",
        "UNEXPECTED_TOOL_CALL",
        "TOO_MANY_TOOL_CALLS",
        "MISSING_THOUGHT_SIGNATURE",
        "MALFORMED_RESPONSE",
    }
)


def _stop_reason(raw: str, called_tools: bool) -> StopReason:
    # Gemini ends an answer with function calls as `STOP` too.
    if raw == "STOP":
        return "tool_use" if called_tools else "end"
    if raw == "MAX_TOKENS":
        return "max_tokens"
    if raw == "CONTINUATION":
        return "paused"
    if raw in _REFUSED:
        return "refused"
    return "error" if raw in _FAILED else "unknown"


class _Stream:
    __slots__ = ("_blocks", "_called_tools", "_index", "_kind", "_response_id")

    def __init__(self) -> None:
        # Blocks follow Gemini's part order: a new one starts whenever the kind of part changes,
        # and every function call is its own, so a signature points at exactly one part.
        self._blocks = 0
        self._kind: Literal["text", "reasoning"] | None = None
        self._index = 0
        self._called_tools = False
        self._response_id: str | None = None

    def _next_block(self) -> int:
        self._index = self._blocks
        self._blocks += 1
        return self._index

    def __call__(self, sse: SSEEvent) -> list[LlmEvent]:
        raw = parse_object(sse.data)
        if raw is not None and truthy(raw.get("error")):
            return [ErrorEvent(message=message(raw.get("error")), raw=raw)]
        if raw is None or not any(
            truthy(raw.get(key)) for key in ("candidates", "usageMetadata", "promptFeedback")
        ):
            return [OtherEvent(raw=sse)]

        if self._response_id is None:
            self._response_id = string(raw.get("responseId"))
        events: list[LlmEvent] = []
        # Only one answer per stream (ADR 0001): alternative candidates are ignored.
        candidates = raw.get("candidates")
        found = candidates[0] if isinstance(candidates, list) and candidates else None
        candidate = obj(found)
        parts = obj(candidate.get("content")).get("parts")
        unknown_part = False
        for item in parts if isinstance(parts, list) else ():
            part = obj(item)
            signature = text(part.get("thoughtSignature"))
            call = part.get("functionCall")
            if truthy(call):
                fields = obj(call)
                at = self._next_block()
                self._kind = None
                self._called_tools = True
                args = fields.get("args")
                events.append(
                    ToolCallStartEvent(
                        index=at, id=text(fields.get("id")), name=text(fields.get("name"))
                    )
                )
                events.append(
                    ToolCallDeltaEvent(index=at, args_delta=stringify({} if args is None else args))
                )
            elif isinstance(part.get("text"), str):
                value: str = part["text"]
                # Gemini ends a stream with an empty text part; only a signature gives it a meaning.
                if not value and not signature:
                    continue
                kind: Literal["text", "reasoning"] = (
                    "reasoning" if truthy(part.get("thought")) else "text"
                )
                if kind != self._kind:
                    self._kind = kind
                    self._next_block()
                if value:
                    events.append(
                        ReasoningEvent(index=self._index, text=value)
                        if kind == "reasoning"
                        else TextEvent(index=self._index, text=value)
                    )
            elif not signature:
                unknown_part = True
                continue
            if signature:
                events.append(ReasoningSignatureEvent(index=self._index, signature=signature))
        if unknown_part:
            events.append(OtherEvent(raw=sse))

        usage = raw.get("usageMetadata")
        if truthy(usage):
            events.append(usage_event(from_gemini(usage)))

        # The stream has no final event: the chunk with the finish reason is the last one.
        blocked = obj(raw.get("promptFeedback")).get("blockReason")
        finish = candidate.get("finishReason")
        if truthy(finish):
            raw_finish = text(finish)
            reason = _stop_reason(raw_finish, self._called_tools)
            events.extend(done(reason, raw_finish, self._response_id))
        elif truthy(blocked) and not truthy(found):
            events.extend(done("refused", text(blocked), self._response_id))
        return events


gemini = Adapter("gemini", _Stream)
"""Adapter for Google Gemini `streamGenerateContent`."""
