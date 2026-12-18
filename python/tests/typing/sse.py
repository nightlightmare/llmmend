"""How `llmmend.sse` types narrow and check in mypy and pyright (ADR 0006); never run as a test."""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from typing import Any, assert_type

from llmmend.sse import (
    CollectedText,
    DoneEvent,
    LlmEvent,
    OtherEvent,
    ProviderAdapter,
    SSEEvent,
    StopReason,
    StreamJsonDone,
    StreamJsonPartial,
    TextEvent,
    ToolCall,
    ToolCallFailed,
    ToolCallOk,
    ToolCallPartialItem,
    ToolCallsDone,
    ToolCallStartEvent,
    ToolCallTextItem,
    UsageEvent,
    astream_llm,
    collect_text,
    stream_json,
    stream_llm,
    stream_tool_calls,
)


def by_type(ev: LlmEvent) -> str:
    if ev.type == "text":
        assert_type(ev, TextEvent)
        return ev.text
    if ev.type == "tool_call_start":
        assert_type(ev, ToolCallStartEvent)
        return ev.name
    if ev.type == "usage":
        assert_type(ev, UsageEvent)
        return str(ev.output_tokens)
    if ev.type == "done":
        assert_type(ev, DoneEvent)
        assert_type(ev.stop_reason, StopReason)
        return ev.stop_reason
    return ev.type


def by_match(ev: LlmEvent) -> str | None:
    match ev:
        case TextEvent(text=text):
            assert_type(text, str)
            return text
        case DoneEvent(stop_reason=reason, response_id=response_id):
            assert_type(reason, StopReason)
            return response_id
        case OtherEvent(raw=raw):
            assert_type(raw, SSEEvent)
            return raw.data
        case _:
            return None


def tool_calls(calls: tuple[ToolCall, ...]) -> list[str]:
    out: list[str] = []
    for call in calls:
        if call.ok is True:
            if call.custom is True:
                out.append(str(call.input))
            else:
                assert_type(call, ToolCallOk)
                out.append(str(call.args))
        else:
            assert_type(call, ToolCallFailed)
            out.append(call.error)
    return out


def streamed_json(chunks: list[bytes]) -> int:
    def model(value: Any) -> int:
        return int(value)

    for item in stream_json(chunks, model=model):
        if item.done is True:
            assert_type(item, StreamJsonDone[int])
            if item.result.ok is True:
                return item.result.value
        else:
            assert_type(item, StreamJsonPartial)
    return 0


def streamed_tool_calls(chunks: list[bytes]) -> None:
    for item in stream_tool_calls(chunks):
        if item.done is True:
            assert_type(item, ToolCallsDone)
            final: CollectedText = item
            print(final.tool_calls)
        elif item.type == "text":
            assert_type(item, ToolCallTextItem)
        else:
            assert_type(item, ToolCallPartialItem)


class Upper:
    """A custom adapter: a class with `name` and `create()`."""

    name = "upper"

    def create(self) -> Callable[[SSEEvent], Sequence[LlmEvent]]:
        def map_event(event: SSEEvent) -> list[LlmEvent]:
            return [TextEvent(index=0, text=event.data.upper())]

        return map_event


def custom_adapter(chunks: list[bytes]) -> Iterator[LlmEvent]:
    adapter: ProviderAdapter = Upper()
    print(collect_text(chunks, provider=adapter).text)
    return stream_llm(chunks, provider=Upper())


async def closing(source: AsyncIterator[bytes]) -> None:
    async with contextlib.aclosing(astream_llm(source, provider="anthropic")) as events:
        async for ev in events:
            assert_type(ev, LlmEvent)


def wrong_provider(chunks: list[bytes]) -> None:
    stream_llm(chunks, provider="nope")  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]
