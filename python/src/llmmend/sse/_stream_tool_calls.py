"""`stream_tool_calls` and `astream_tool_calls`: text and Partial tool calls while they stream."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator, Generator, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, TypeAlias

from llmmend.json import Validator
from llmmend.json._parser import ParseFailure, parse_json
from llmmend.json._validate import AsyncValidator
from llmmend.sse._events import LlmEvent, Provider
from llmmend.sse._sources import AClosing, AsyncSource, Closing, SyncSource
from llmmend.sse._stream import CollectedText, Collector, aevents, events
from llmmend.sse._tool_calls import afinish_tool_calls, finish_tool_calls


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallTextItem:
    """A piece of the answer's text."""

    done: Literal[False] = field(default=False, init=False)
    type: Literal["text"] = field(default="text", init=False)
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallPartialItem:
    """A tool call while its arguments stream.

    `partial` is the arguments so far, read as `parse_partial_json` reads them (a custom tool's:
    its text so far).
    """

    done: Literal[False] = field(default=False, init=False)
    type: Literal["tool_call"] = field(default="tool_call", init=False)
    index: int
    """The call's Block."""
    id: str
    name: str
    custom: bool = False
    partial: Any


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallsDone(CollectedText):
    """The last item: everything `collect_text` returns."""

    done: Literal[True] = field(default=True, init=False)


StreamToolCallsItem: TypeAlias = ToolCallTextItem | ToolCallPartialItem | ToolCallsDone
"""What `stream_tool_calls` yields: text and Partial tool calls as they arrive, then the result."""


class ToolCallFollower:
    """The sans-I/O core of `stream_tool_calls`: LLM events in, items out."""

    __slots__ = ("_shown", "_tools", "collector")

    def __init__(self, tools: Mapping[str, Any] | None) -> None:
        self.collector = Collector()
        self._tools = tools
        # What was last yielded per call, serialized, so an unchanged Partial value is not repeated.
        self._shown: dict[int, str] = {}

    def feed(self, event: LlmEvent) -> ToolCallTextItem | ToolCallPartialItem | None:
        """Take one event; return the item it gives, if any."""
        call = self.collector.feed(event)
        if event.type == "text":
            return ToolCallTextItem(text=event.text)
        # A call to an unlisted tool ends as unknown_tool: nothing to render meanwhile.
        if call is None or (self._tools is not None and call.name not in self._tools):
            return None
        partial: Any = call.args_text
        if not call.custom:
            parsed = parse_json(partial, repair="partial")
            if isinstance(parsed, ParseFailure):
                return None
            partial = parsed.value
        key = json.dumps(partial, ensure_ascii=False)
        if self._shown.get(call.index) == key:
            return None
        self._shown[call.index] = key
        return ToolCallPartialItem(
            index=call.index, id=call.id, name=call.name, custom=call.custom, partial=partial
        )


def stream_tool_calls(
    source: SyncSource,
    /,
    *,
    provider: Provider = "auto",
    tools: Mapping[str, Validator[Any] | None] | None = None,
    coerce: bool = False,
) -> Generator[StreamToolCallsItem, None, None]:
    """Stream an answer with tool calls, for UIs that render a call while the model writes it.

    Yields each piece of text, and a tool call's Partial value each time it changes; then one
    `ToolCallsDone` with everything `collect_text` returns (`tools` and `coerce` as there). Each
    delta re-parses that call's arguments.
    """
    stream = events(source, provider, "stream_tool_calls", "astream_tool_calls")
    return _stream_tool_calls(stream, tools, coerce)


def _stream_tool_calls(
    stream: Generator[LlmEvent, None, None],
    tools: Mapping[str, Any] | None,
    coerce: bool,
) -> Generator[StreamToolCallsItem, None, None]:
    follower = ToolCallFollower(tools)
    with Closing(stream):
        for event in stream:
            item = follower.feed(event)
            if item is not None:
                yield item
    collector = follower.collector
    calls = finish_tool_calls(collector.calls.values(), tools, coerce, "astream_tool_calls")
    yield ToolCallsDone(**collector.fields(calls))


def astream_tool_calls(
    source: AsyncSource,
    /,
    *,
    provider: Provider = "auto",
    tools: Mapping[str, AsyncValidator[Any] | None] | None = None,
    coerce: bool = False,
) -> AsyncGenerator[StreamToolCallsItem, None]:
    """`stream_tool_calls` over an async source; tool models may validate asynchronously."""
    stream = aevents(source, provider, "astream_tool_calls", "stream_tool_calls")
    return _astream_tool_calls(stream, tools, coerce)


async def _astream_tool_calls(
    stream: AsyncGenerator[LlmEvent, None],
    tools: Mapping[str, Any] | None,
    coerce: bool,
) -> AsyncGenerator[StreamToolCallsItem, None]:
    follower = ToolCallFollower(tools)
    async with AClosing(stream):
        async for event in stream:
            item = follower.feed(event)
            if item is not None:
                yield item
    collector = follower.collector
    calls = await afinish_tool_calls(collector.calls.values(), tools, coerce)
    yield ToolCallsDone(**collector.fields(calls))
