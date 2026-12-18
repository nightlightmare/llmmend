"""Serving server-sent events, the other direction of `parse_sse` (ADR 0008).

`serve_sse` and `aserve_sse` turn items into SSE bytes, which every Python framework streams
(Starlette and FastAPI `StreamingResponse`, Flask `Response`, Django `StreamingHttpResponse`,
aiohttp `StreamResponse.write`), so no framework is needed here.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
from collections.abc import AsyncGenerator, AsyncIterable, Generator, Iterable, Mapping
from types import MappingProxyType
from typing import Any

from llmmend._wire import to_wire
from llmmend.sse._sources import AClosing, AOpen, Closing, Open, async_iterable, sync_iterable

SSE_HEADERS: Mapping[str, str] = MappingProxyType(
    {
        "content-type": "text/event-stream",
        "cache-control": "no-cache",
        # nginx buffers responses unless told not to, which would hold events back.
        "x-accel-buffering": "no",
    }
)
"""The headers to send with an SSE response (read-only)."""

KEEP_ALIVE = b":\n\n"

_LINES = re.compile("\r\n|\r|\n")
_BREAK = re.compile("[\r\n]")
_SURROGATE = re.compile("[\ud800-\udfff]")


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class SSEMessage:
    """One event to send. A `data` that is not a `str` is sent as JSON."""

    data: Any
    event: str | None = None
    id: str | None = None
    retry: int | None = None
    """The reconnection time the client should use, in milliseconds."""


def _field(name: str, value: object) -> str:
    """A field whose value must stay on one line, or the event would break apart."""
    if not isinstance(value, str):
        raise TypeError(f"An SSE {name} must be a str, not {type(value).__name__}")
    if _BREAK.search(value):
        raise TypeError(f"An SSE {name} cannot contain a line break")
    return f"{name}: {value}\n"


def _default(value: Any) -> Any:
    """What `json.dumps` cannot write itself: Pydantic models through `model_dump`."""
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        return dump(mode="json")
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _finite(value: Any) -> Any:
    """A copy with NaN and infinities as None, as `JSON.stringify` writes them (`null`)."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_finite(item) for item in value]
    dump = getattr(value, "model_dump", None)
    return _finite(dump(mode="json")) if callable(dump) else value


def _escape(match: re.Match[str]) -> str:
    return f"\\u{ord(match.group()):04x}"


def _json(value: Any) -> str:
    """Compact JSON as `JSON.stringify` writes it: llmmend dataclasses in their wire form."""
    wire = to_wire(value)
    try:
        text = json.dumps(
            wire, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=_default
        )
    except ValueError:  # NaN or an infinity somewhere
        text = json.dumps(_finite(wire), ensure_ascii=False, separators=(",", ":"))
    # Lone surrogates escaped, as the well-formed `JSON.stringify` escapes them.
    return _SURROGATE.sub(_escape, text)


def encode_sse(item: object, /) -> bytes:
    r"""The wire form of one event, as UTF-8 bytes.

    An `SSEMessage` is an event with its fields; any other item is its `data`: a `str` as is,
    llmmend dataclasses as the JSON the TypeScript package writes (`to_wire`), Pydantic models
    through `model_dump`, anything else through `json.dumps`. Multi-line data becomes several
    `data:` lines. An `event` or `id` with a line break, or a `retry` that is not a whole
    number of milliseconds, raises `TypeError`.

    >>> encode_sse(SSEMessage(data={"a": 1}, event="update"))
    b'event: update\ndata: {"a":1}\n\n'
    >>> encode_sse("two\nlines")
    b'data: two\ndata: lines\n\n'
    """
    message = item if isinstance(item, SSEMessage) else SSEMessage(data=item)
    out: list[str] = []
    if message.event is not None:
        out.append(_field("event", message.event))
    if message.id is not None:
        out.append(_field("id", message.id))
    retry = message.retry
    if retry is not None:
        if not isinstance(retry, int) or isinstance(retry, bool) or retry < 0:
            raise TypeError("An SSE retry must be a whole number of milliseconds")
        out.append(f"retry: {retry}\n")
    data = message.data if isinstance(message.data, str) else _json(message.data)
    out.extend(f"data: {line}\n" for line in _LINES.split(data))
    out.append("\n")
    text = "".join(out)
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:  # lone surrogates in a str: U+FFFD, as `TextEncoder` writes them
        return _SURROGATE.sub("�", text).encode("utf-8")


def serve_sse(source: Iterable[object], /) -> Generator[bytes, None, None]:
    """Turn items into an SSE byte stream, one `encode_sse` chunk per item.

    Hand the generator to the framework with `SSE_HEADERS`. When the client goes away the
    framework closes the generator, which closes the source (so a `stream_llm` source stops
    reading upstream). An exception from the source propagates. There is no keep-alive: a sync
    generator cannot write while it waits on its source; `aserve_sse` has one.
    """
    return _serve(sync_iterable(source, "serve_sse", "aserve_sse"))


def _serve(open_items: Open) -> Generator[bytes, None, None]:
    items = open_items()
    with Closing(items):
        for item in items:
            yield encode_sse(item)


def aserve_sse(
    source: AsyncIterable[object], /, *, keep_alive: float | None = None
) -> AsyncGenerator[bytes, None]:
    r"""`serve_sse` over an async iterable.

    `keep_alive` (seconds, off by default): after that long without an item, send the comment
    `b":\n\n"`, so that proxies do not drop a quiet connection. The wait for the next item goes
    on across comments (the source is never cancelled mid-item); closing the generator cancels
    it and closes the source. `keep_alive` needs asyncio; without it any event loop works.
    """
    if keep_alive is not None and not keep_alive >= 0:
        raise ValueError("keep_alive must be a number of seconds, not negative")
    open_items = async_iterable(source, "aserve_sse", "serve_sse")
    if keep_alive:
        return _aserve_keep_alive(open_items, keep_alive)
    return _aserve(open_items)


async def _aserve(open_items: AOpen) -> AsyncGenerator[bytes, None]:
    items = await open_items()
    async with AClosing(items):
        async for item in items:
            yield encode_sse(item)


async def _aserve_keep_alive(open_items: AOpen, keep_alive: float) -> AsyncGenerator[bytes, None]:
    import asyncio  # only here: everything else runs under any event loop

    items = await open_items()
    # One `anext()` at a time, kept across keep-alive comments: never cancelled to send one.
    pending: asyncio.Future[Any] | None = None
    async with AClosing(items):
        try:
            while True:
                if pending is None:
                    pending = asyncio.ensure_future(items.__anext__())
                finished, _ = await asyncio.wait((pending,), timeout=keep_alive)
                if not finished:
                    yield KEEP_ALIVE
                    continue
                task, pending = pending, None
                try:
                    item = task.result()
                except StopAsyncIteration:
                    return
                yield encode_sse(item)
        finally:
            if pending is not None:
                # Closed or cancelled while waiting: stop the wait, so the source can be closed.
                pending.cancel()
                await asyncio.wait((pending,))
