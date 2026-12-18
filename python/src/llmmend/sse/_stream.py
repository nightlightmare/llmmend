"""`stream_llm`, `stream_text`, `collect_text` and their async twins (ADR 0008).

Each function is a thin sync or async loop around the same sans-I/O core: `LlmCore` turns
chunks into LLM events and keeps the stream guarantees, `Collector` gathers what
`collect_text` returns.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Generator, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from llmmend._usage import LlmUsage
from llmmend.json import Validator
from llmmend.json._validate import AsyncValidator
from llmmend.sse._events import (
    DoneEvent,
    LlmEvent,
    Provider,
    ProviderAdapter,
    StopReason,
    ToolCallDeltaEvent,
    UsageEvent,
)
from llmmend.sse._parse import EventParser
from llmmend.sse._sources import (
    AClosing,
    AOpen,
    AsyncSource,
    Chunk,
    Closing,
    Open,
    SyncSource,
    async_source,
    sync_source,
)
from llmmend.sse._tool_calls import (
    PendingToolCall,
    ToolCall,
    afinish_tool_calls,
    finish_tool_calls,
)
from llmmend.sse.providers import resolve


class LlmCore:
    """Chunks in, LLM events out, with the guarantees: `done` exactly once and always last.

    After a Provider error, `done` follows the `error` event with `stop_reason="error"`; a stream
    that ends without a final event gets `stop_reason="unknown"`.
    """

    __slots__ = ("_map", "_parser", "finished")

    def __init__(self, adapter: ProviderAdapter) -> None:
        self._parser = EventParser()
        self._map = adapter.create()
        self.finished = False

    def push(self, chunk: Chunk) -> Iterator[LlmEvent]:
        """Feed a chunk; yield its events. After `done`, `finished` is true: stop reading."""
        for sse in self._parser.push(chunk):
            for event in self._map(sse):
                yield event
                if event.type == "done":
                    self.finished = True
                    return
                if event.type == "error":
                    self.finished = True
                    yield DoneEvent(stop_reason="error")
                    return

    def end(self) -> Iterator[LlmEvent]:
        """The source ended: the final `done` if no event gave one."""
        if not self.finished:
            self.finished = True
            yield DoneEvent(stop_reason="unknown")


def stream_llm(
    source: SyncSource, /, *, provider: Provider = "auto"
) -> Generator[LlmEvent, None, None]:
    r"""Turn a Provider's server-sent event stream into LLM events.

    `source` is an iterable of `bytes` or `str`, or an httpx, requests or SDK streaming
    response; a response that is not 2xx raises `LlmmendHttpError` before any event. `provider`
    is a built-in name or a custom adapter; `'auto'` picks the adapter from the stream itself.
    Closing the generator (or leaving a `for` loop) closes the source's iterator, never the
    response.

    >>> chunks = [b'data: {"choices":[{"delta":{"content":"Hi"}}]}\n\n', b"data: [DONE]\n\n"]
    >>> [ev.type for ev in stream_llm(chunks)]
    ['text', 'done']
    """
    return events(source, provider, "stream_llm", "astream_llm")


def events(
    source: SyncSource, provider: Provider, name: str, twin: str
) -> Generator[LlmEvent, None, None]:
    """`stream_llm` for the function `name`, whose async twin is `twin` (for `TypeError`)."""
    adapter = resolve(provider)
    return _stream(sync_source(source, name, twin), adapter)


def _stream(open_chunks: Open, adapter: ProviderAdapter) -> Generator[LlmEvent, None, None]:
    chunks = open_chunks()
    core = LlmCore(adapter)
    with Closing(chunks):
        for chunk in chunks:
            yield from core.push(chunk)
            if core.finished:
                return
    yield from core.end()


def astream_llm(
    source: AsyncSource, /, *, provider: Provider = "auto"
) -> AsyncGenerator[LlmEvent, None]:
    """`stream_llm` over an async source: an async iterable, or an httpx, SDK or aiohttp response.

    Runs under any event loop. A `break` out of `async for` leaves the cleanup to the loop's
    finaliser: wrap the call in `contextlib.aclosing(...)` where prompt cleanup matters.
    """
    return aevents(source, provider, "astream_llm", "stream_llm")


def aevents(
    source: AsyncSource, provider: Provider, name: str, twin: str
) -> AsyncGenerator[LlmEvent, None]:
    """`astream_llm` for the function `name`, whose sync twin is `twin` (for `TypeError`)."""
    adapter = resolve(provider)
    return _astream(async_source(source, name, twin), adapter)


async def _astream(open_chunks: AOpen, adapter: ProviderAdapter) -> AsyncGenerator[LlmEvent, None]:
    chunks = await open_chunks()
    core = LlmCore(adapter)
    async with AClosing(chunks):
        async for chunk in chunks:
            for event in core.push(chunk):
                yield event
            if core.finished:
                return
    for event in core.end():
        yield event


def stream_text(
    source: SyncSource, /, *, provider: Provider = "auto"
) -> Generator[str, None, None]:
    """Yield only the answer's text. Use `stream_llm` or `collect_text` to learn why it stopped."""
    return _text(events(source, provider, "stream_text", "astream_text"))


def _text(stream: Generator[LlmEvent, None, None]) -> Generator[str, None, None]:
    with Closing(stream):
        for event in stream:
            if event.type == "text":
                yield event.text


def astream_text(
    source: AsyncSource, /, *, provider: Provider = "auto"
) -> AsyncGenerator[str, None]:
    """`stream_text` over an async source."""
    return _atext(aevents(source, provider, "astream_text", "stream_text"))


async def _atext(stream: AsyncGenerator[LlmEvent, None]) -> AsyncGenerator[str, None]:
    async with AClosing(stream):
        async for event in stream:
            if event.type == "text":
                yield event.text


@dataclass(frozen=True, slots=True, kw_only=True)
class CollectedText:
    """What `collect_text` returns."""

    text: str
    stop_reason: StopReason
    usage: LlmUsage | None = None
    """The last usage snapshot, if the Provider sent one."""
    response_id: str | None = None
    """The Provider's id of the response, from the `done` event."""
    tool_calls: tuple[ToolCall, ...]
    """The answer's tool calls in Block order, each usable (`ok`) or with why it is not."""


def usage_of(event: UsageEvent) -> LlmUsage:
    """The counts of a usage event."""
    return LlmUsage(
        input_tokens=event.input_tokens,
        output_tokens=event.output_tokens,
        cache_read_tokens=event.cache_read_tokens,
        cache_write_tokens=event.cache_write_tokens,
        reasoning_tokens=event.reasoning_tokens,
    )


class Collector:
    """Gathers text, Stop reason, last usage, response id and tool calls from LLM events."""

    __slots__ = ("calls", "response_id", "stop_reason", "texts", "usage")

    def __init__(self) -> None:
        self.texts: list[str] = []
        self.stop_reason: StopReason = "unknown"
        self.usage: LlmUsage | None = None
        self.response_id: str | None = None
        self.calls: dict[int, PendingToolCall] = {}

    def feed(self, event: LlmEvent) -> PendingToolCall | None:
        """Take one event; return the call a `tool_call_delta` added to, if it has one."""
        if event.type == "text":
            self.texts.append(event.text)
        elif event.type == "tool_call_start":
            self.calls[event.index] = PendingToolCall(
                index=event.index, id=event.id, name=event.name, custom=event.custom
            )
        elif event.type == "tool_call_delta":
            return self._delta(event)
        elif event.type == "done":
            self.stop_reason = event.stop_reason
            self.response_id = event.response_id
        elif event.type == "usage":
            self.usage = usage_of(event)
        return None

    def _delta(self, event: ToolCallDeltaEvent) -> PendingToolCall | None:
        call = self.calls.get(event.index)
        if call is not None:
            call.parts.append(event.args_delta)
        return call

    @property
    def text(self) -> str:
        """The text so far."""
        if len(self.texts) > 1:
            self.texts[:] = ["".join(self.texts)]
        return self.texts[0] if self.texts else ""

    def fields(self, tool_calls: tuple[ToolCall, ...]) -> dict[str, Any]:
        """What `CollectedText` holds, as keyword arguments."""
        return {
            "text": self.text,
            "stop_reason": self.stop_reason,
            "usage": self.usage,
            "response_id": self.response_id,
            "tool_calls": tool_calls,
        }


def collect_text(
    source: SyncSource,
    /,
    *,
    provider: Provider = "auto",
    tools: Mapping[str, Validator[Any] | None] | None = None,
    coerce: bool = False,
) -> CollectedText:
    """Read the whole stream: the answer's text, Stop reason, last usage and tool calls.

    Tool call arguments get syntax Repair; cut-off arguments are reported, never completed.
    With `tools` (a model per tool name, as `extract_json`'s `model=` takes), each call's
    arguments are validated by its tool's model, and a call to a tool not listed fails with
    `unknown_tool`; `coerce` retries what the model rejects, as `extract_json` does. A model
    that validates asynchronously raises `LlmmendError("async_schema")`: use `acollect_text`.
    """
    collector = Collector()
    stream = events(source, provider, "collect_text", "acollect_text")
    with Closing(stream):
        for event in stream:
            collector.feed(event)
    calls = finish_tool_calls(collector.calls.values(), tools, coerce, "acollect_text")
    return CollectedText(**collector.fields(calls))


async def acollect_text(
    source: AsyncSource,
    /,
    *,
    provider: Provider = "auto",
    tools: Mapping[str, AsyncValidator[Any] | None] | None = None,
    coerce: bool = False,
) -> CollectedText:
    """`collect_text` over an async source; tool models may validate asynchronously."""
    collector = Collector()
    stream = aevents(source, provider, "acollect_text", "collect_text")
    async with AClosing(stream):
        async for event in stream:
            collector.feed(event)
    calls = await afinish_tool_calls(collector.calls.values(), tools, coerce)
    return CollectedText(**collector.fields(calls))
