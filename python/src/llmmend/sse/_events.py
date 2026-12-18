"""SSE events, the provider-neutral LLM events, and the adapter protocol (ADR 0001)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, TypeAlias


@dataclass(frozen=True, slots=True, kw_only=True)
class SSEEvent:
    """One dispatched server-sent event."""

    event: str
    """The `event` field, or `"message"` when the event names none."""
    data: str
    """The `data` lines joined with `\\n`."""
    id: str | None = None
    """The last event ID seen on the stream; it persists across events."""
    retry: int | None = None
    """The last valid `retry` value seen on the stream, in milliseconds (the wire value)."""


StopReason: TypeAlias = Literal[
    "end", "max_tokens", "tool_use", "stop_sequence", "refused", "paused", "error", "unknown"
]
"""Why the model stopped. `refused` covers Anthropic `refusal` and OpenAI `content_filter`;
`paused` is Anthropic `pause_turn`. Closed: adding a member is a minor release (ADR 0002)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TextEvent:
    """A piece of the answer's text, in Block `index`."""

    type: Literal["text"] = field(default="text", init=False)
    index: int
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ReasoningEvent:
    """A piece of the model's reasoning; `redacted` carries an Anthropic `redacted_thinking`."""

    type: Literal["reasoning"] = field(default="reasoning", init=False)
    index: int
    text: str
    redacted: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReasoningSignatureEvent:
    """The signature of a reasoning Block; `item_id` is the OpenAI Responses item (`rs_…`)."""

    type: Literal["reasoning_signature"] = field(default="reasoning_signature", init=False)
    index: int
    signature: str
    item_id: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallStartEvent:
    """A tool call starts in Block `index`.

    `custom` marks a tool whose input is free-form text, not JSON (OpenAI Responses custom
    tools); `item_id` is the OpenAI Responses function call item (`fc_…`).
    """

    type: Literal["tool_call_start"] = field(default="tool_call_start", init=False)
    index: int
    id: str
    name: str
    custom: bool = False
    item_id: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallDeltaEvent:
    """A piece of a tool call's arguments, always after its `tool_call_start`."""

    type: Literal["tool_call_delta"] = field(default="tool_call_delta", init=False)
    index: int
    args_delta: str


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageEvent:
    """Token counts so far: a cumulative snapshot, the latest one wins (see `LlmUsage`)."""

    type: Literal["usage"] = field(default="usage", init=False)
    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    reasoning_tokens: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DoneEvent:
    """Arrives exactly once, always last.

    `response_id` is the Provider's id of the response (Anthropic `msg_…`, Chat Completions
    `chatcmpl-…`, Responses `resp_…`, Gemini `responseId`), when the Provider sent one and ended
    the stream.
    """

    type: Literal["done"] = field(default="done", init=False)
    stop_reason: StopReason
    raw_stop_reason: str | None = None
    response_id: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ErrorEvent:
    """A Provider error inside the stream; a `DoneEvent(stop_reason="error")` follows."""

    type: Literal["error"] = field(default="error", init=False)
    message: str
    raw: Any


@dataclass(frozen=True, slots=True, kw_only=True)
class OtherEvent:
    """An event the adapter does not recognise, passed through instead of dropped."""

    type: Literal["other"] = field(default="other", init=False)
    raw: SSEEvent


LlmEvent: TypeAlias = (
    TextEvent
    | ReasoningEvent
    | ReasoningSignatureEvent
    | ToolCallStartEvent
    | ToolCallDeltaEvent
    | UsageEvent
    | DoneEvent
    | ErrorEvent
    | OtherEvent
)
"""One provider-neutral unit of a streamed answer; narrow it by `type` or with `match`. `index`
is always the Block's position in the answer (ADR 0001). Closed: adding a member is a minor
release (ADR 0002)."""


class ProviderAdapter(Protocol):
    """Turns one Provider's events into LLM events.

    `create` is called once per stream; per-stream state lives in what it returns.
    """

    @property
    def name(self) -> str: ...

    def create(self) -> Callable[[SSEEvent], Sequence[LlmEvent]]: ...


ProviderName: TypeAlias = Literal["auto", "anthropic", "openai", "openai-responses", "gemini"]
"""A built-in Provider. `'auto'` (the default) detects the format; `'openai'` is Chat Completions,
shared by OpenAI-compatible APIs (OpenRouter, Groq, Ollama, vLLM, LM Studio)."""

Provider: TypeAlias = ProviderName | ProviderAdapter
"""A built-in Provider name, or a custom adapter."""
