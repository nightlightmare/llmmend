"""`stream_json` and `astream_json`: Partial values of a JSON Reply while it streams."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Awaitable, Callable, Generator
from dataclasses import dataclass, field
from typing import Any, Generic, Literal, TypeAlias, TypeVar, overload

from llmmend._errors import LlmmendError
from llmmend._usage import LlmUsage
from llmmend.json import (
    AdapterLike,
    Expect,
    ExtractResult,
    ModelLike,
    Pick,
    RepairLevel,
    aextract_json,
    extract_json,
)
from llmmend.json._extract import follow_partial
from llmmend.sse._events import LlmEvent, Provider, StopReason
from llmmend.sse._sources import AClosing, AsyncSource, Closing, SyncSource
from llmmend.sse._stream import aevents, events, usage_of

T = TypeVar("T")


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamJsonPartial:
    """The Candidate `pick` would choose from the text so far, as a Partial value."""

    done: Literal[False] = field(default=False, init=False)
    partial: Any
    complete: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamJsonDone(Generic[T]):
    """The last item: the whole Reply, its Extraction in `result`, and why the stream ended."""

    done: Literal[True] = field(default=True, init=False)
    partial: Any = None
    """The last Partial value; None if none was shown."""
    complete: bool
    result: ExtractResult[T]
    """`extract_json` over the whole Reply, with the same options."""
    text: str
    """The whole Reply."""
    stop_reason: StopReason
    raw_stop_reason: str | None = None
    usage: LlmUsage | None = None
    error: str | None = None
    """The message of a Provider error that ended the stream."""


StreamJsonItem: TypeAlias = StreamJsonPartial | StreamJsonDone[T]
"""What `stream_json` yields: Partial values while the Reply arrives, then one final item."""


def _same_json(a: Any, b: Any) -> bool:
    """Whether two parsed JSON values would serialize the same.

    An unchanged Partial value is the same object, and a changed one shares every part that
    ended, so this is usually quick. No recursion: nesting is only bounded by `max_depth`.
    """
    stack = [(a, b)]
    while stack:
        x, y = stack.pop()
        if x is y:
            continue
        if isinstance(x, list):
            if not isinstance(y, list) or len(x) != len(y):
                return False
            # Popped from the end: an array grows there.
            stack.extend(zip(x, y, strict=True))
        elif isinstance(x, dict):
            if not isinstance(y, dict) or len(x) != len(y):
                return False
            for (kx, vx), (ky, vy) in zip(x.items(), y.items(), strict=True):
                if kx != ky:
                    return False
                stack.append((vx, vy))
        elif isinstance(y, list | dict) or isinstance(x, bool) or isinstance(y, bool):
            return False  # `x is y` already matched equal booleans
        elif x != y:
            return False
    return True


class JsonFollower:
    """The sans-I/O core of `stream_json`: LLM events in, items out."""

    __slots__ = (
        "_complete",
        "_error",
        "_follow",
        "_partial",
        "_raw_stop",
        "_shown",
        "_stop",
        "_texts",
        "_usage",
    )

    def __init__(self, pick: Pick, expect: Expect) -> None:
        self._follow = follow_partial(pick=pick, expect=expect)
        self._texts: list[str] = []
        self._partial: Any = None
        self._complete = False
        self._shown = False
        self._stop: StopReason = "unknown"
        self._raw_stop: str | None = None
        self._usage: LlmUsage | None = None
        self._error: str | None = None

    def feed(self, event: LlmEvent) -> StreamJsonPartial | None:
        """Take one event; return a Partial item when the value changed."""
        if event.type == "text":
            self._texts.append(event.text)
            current = self._follow(event.text)
            if current is None:
                return None
            if (
                self._shown
                and current.complete == self._complete
                and _same_json(current.value, self._partial)
            ):
                return None
            self._shown = True
            self._partial, self._complete = current.value, current.complete
            return StreamJsonPartial(partial=self._partial, complete=self._complete)
        if event.type == "usage":
            self._usage = usage_of(event)
        elif event.type == "error":
            self._error = event.message
        elif event.type == "done":
            self._stop, self._raw_stop = event.stop_reason, event.raw_stop_reason
        return None

    @property
    def text(self) -> str:
        """The Reply so far."""
        return "".join(self._texts)

    def done(self, result: ExtractResult[T], text: str) -> StreamJsonDone[T]:
        """The final item."""
        return StreamJsonDone(
            partial=self._partial,
            complete=self._complete,
            result=result,
            text=text,
            stop_reason=self._stop,
            raw_stop_reason=self._raw_stop,
            usage=self._usage,
            error=self._error,
        )


@overload
def stream_json(
    source: SyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: None = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> Generator[StreamJsonItem[Any], None, None]: ...
@overload
def stream_json(
    source: SyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: ModelLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> Generator[StreamJsonItem[T], None, None]: ...
@overload
def stream_json(
    source: SyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: AdapterLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> Generator[StreamJsonItem[T], None, None]: ...
@overload
def stream_json(
    source: SyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: Callable[[Any], T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> Generator[StreamJsonItem[T], None, None]: ...
def stream_json(
    source: SyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: Any = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> Generator[StreamJsonItem[Any], None, None]:
    r"""Stream a Reply that contains JSON.

    While it arrives, yields the Candidate `pick` would choose from the text so far as a Partial
    value (see `parse_partial_json`), each time it changes; then one item with `done=True` and
    the full Extraction in `result` (`extract_json` with the same options). Only text counts;
    reasoning and tool calls are ignored. Raises only what `stream_llm` raises (and
    `async_schema` for a model that validates asynchronously: use `astream_json`).

    Parsing is incremental: a text event costs about its own length. Successive Partial values
    share the parts that ended: treat them as read-only.

    >>> import json
    >>> def anthropic(*texts):
    ...     for t in texts:
    ...         delta = {"type": "text_delta", "text": t}
    ...         yield f"data: {json.dumps({'type': 'content_block_delta', 'delta': delta})}\n\n"
    >>> for item in stream_json(anthropic('{"a": [1,', ' 2]}')):
    ...     print(item.done, item.partial, item.complete)
    False {'a': [1]} False
    False {'a': [1, 2]} True
    True {'a': [1, 2]} True
    """
    stream = events(source, provider, "stream_json", "astream_json")
    return _stream_json(stream, model, pick, repair, expect, coerce)


def _stream_json(
    stream: Generator[LlmEvent, None, None],
    model: Any,
    pick: Pick,
    repair: RepairLevel,
    expect: Expect,
    coerce: bool,
) -> Generator[StreamJsonItem[Any], None, None]:
    follower = JsonFollower(pick, expect)
    with Closing(stream):
        for event in stream:
            item = follower.feed(event)
            if item is not None:
                yield item
    text = follower.text
    try:
        result = extract_json(
            text, model=model, pick=pick, repair=repair, expect=expect, coerce=coerce
        )
    except LlmmendError as error:
        if error.code != "async_schema":
            raise
        raise LlmmendError(
            "async_schema", "The model validates asynchronously: use astream_json"
        ) from None
    yield follower.done(result, text)


@overload
def astream_json(
    source: AsyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: None = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> AsyncGenerator[StreamJsonItem[Any], None]: ...
@overload
def astream_json(
    source: AsyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: ModelLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> AsyncGenerator[StreamJsonItem[T], None]: ...
@overload
def astream_json(
    source: AsyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: AdapterLike[T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> AsyncGenerator[StreamJsonItem[T], None]: ...
@overload
def astream_json(
    source: AsyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: Callable[[Any], Awaitable[T]],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> AsyncGenerator[StreamJsonItem[T], None]: ...
@overload
def astream_json(
    source: AsyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: Callable[[Any], T],
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> AsyncGenerator[StreamJsonItem[T], None]: ...
def astream_json(
    source: AsyncSource,
    /,
    *,
    provider: Provider = "auto",
    model: Any = None,
    pick: Pick = "last",
    repair: RepairLevel = "full",
    expect: Expect = "any",
    coerce: bool = False,
) -> AsyncGenerator[StreamJsonItem[Any], None]:
    """`stream_json` over an async source; the model may validate asynchronously."""
    stream = aevents(source, provider, "astream_json", "stream_json")
    return _astream_json(stream, model, pick, repair, expect, coerce)


async def _astream_json(
    stream: AsyncGenerator[LlmEvent, None],
    model: Any,
    pick: Pick,
    repair: RepairLevel,
    expect: Expect,
    coerce: bool,
) -> AsyncGenerator[StreamJsonItem[Any], None]:
    follower = JsonFollower(pick, expect)
    async with AClosing(stream):
        async for event in stream:
            item = follower.feed(event)
            if item is not None:
                yield item
    text = follower.text
    result = await aextract_json(
        text, model=model, pick=pick, repair=repair, expect=expect, coerce=coerce
    )
    yield follower.done(result, text)
