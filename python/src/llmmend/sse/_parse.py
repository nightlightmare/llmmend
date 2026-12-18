"""`parse_sse` and `aparse_sse`: server-sent events per the WHATWG spec, from chunks."""

from __future__ import annotations

from collections.abc import AsyncGenerator, AsyncIterable, Generator, Iterable, Iterator
from contextlib import suppress

from llmmend.sse._decoder import LineDecoder
from llmmend.sse._events import SSEEvent
from llmmend.sse._sources import AClosing, AOpen, Chunk, Closing, async_iterable, sync_iterable


class EventBuilder:
    """Builds events from lines, following the WHATWG "interpret an event stream" rules."""

    __slots__ = ("_data", "_id", "_retry", "_type")

    def __init__(self) -> None:
        # The data lines so far; None until the event has a data line.
        self._data: list[str] | None = None
        self._type = ""
        self._id = ""
        self._retry: int | None = None

    def line(self, line: str) -> SSEEvent | None:
        """Feed one line; return the event it dispatches, if any."""
        if not line:
            # A block without data dispatches nothing but still resets the event type.
            data, kind = self._data, self._type
            self._data = None
            self._type = ""
            if data is None:
                return None
            return SSEEvent(
                event=kind or "message",
                data="\n".join(data),
                id=self._id or None,
                retry=self._retry,
            )
        colon = line.find(":")
        if colon == 0:
            return None  # a comment
        if colon == -1:
            name, value = line, ""
        else:
            name = line[:colon]
            value = line[colon + 2 :] if line.startswith(" ", colon + 1) else line[colon + 1 :]
        if name == "data":
            if self._data is None:
                self._data = [value]
            else:
                self._data.append(value)
        elif name == "event":
            self._type = value
        elif name == "id":
            if "\0" not in value:
                self._id = value
        elif name == "retry" and value.isascii() and value.isdigit():
            # Longer than Python's integer string limit: no usable delay, ignored.
            with suppress(ValueError):
                self._retry = int(value)
        return None


class EventParser:
    """Chunks in, events out: the line decoder and the event builder together."""

    __slots__ = ("_build", "_lines")

    def __init__(self) -> None:
        self._lines = LineDecoder()
        self._build = EventBuilder()

    def push(self, chunk: Chunk) -> Iterator[SSEEvent]:
        """Feed a chunk; yield the events it completes."""
        for line in self._lines.push(chunk):
            event = self._build.line(line)
            if event is not None:
                yield event


def parse_sse(source: Iterable[bytes] | Iterable[str], /) -> Generator[SSEEvent, None, None]:
    r"""Parse a server-sent event stream into events, per the WHATWG spec.

    Chunks (`bytes` or `str`) may split lines and UTF-8 characters anywhere. An event still
    incomplete when the stream ends is not dispatched. A single `str` or `bytes` is one chunk.

    >>> [e.data for e in parse_sse([b"data: hel", b"lo\n\ndata: [DONE]\n\n"])]
    ['hello', '[DONE]']
    """
    return _parse(sync_iterable(source, "parse_sse", "aparse_sse")())


def _parse(chunks: Iterator[Chunk]) -> Generator[SSEEvent, None, None]:
    parser = EventParser()
    with Closing(chunks):
        for chunk in chunks:
            yield from parser.push(chunk)


def aparse_sse(
    source: AsyncIterable[bytes] | AsyncIterable[str], /
) -> AsyncGenerator[SSEEvent, None]:
    """`parse_sse` over an async iterable of `bytes` or `str`."""
    return _aparse(async_iterable(source, "aparse_sse", "parse_sse"))


async def _aparse(open_chunks: AOpen) -> AsyncGenerator[SSEEvent, None]:
    chunks = await open_chunks()
    parser = EventParser()
    async with AClosing(chunks):
        async for chunk in chunks:
            for event in parser.push(chunk):
                yield event
