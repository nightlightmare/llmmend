"""Helpers for the llmmend.sse tests: collecting events, invariants, fake sources and responses.

The fakes are shaped like httpx, requests, aiohttp and the Anthropic / OpenAI SDK streaming
responses (only the attributes llmmend reads), so the source tests need none of them installed.
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator, AsyncIterator, Iterable, Iterator
from typing import Any, TypeVar

from fixtures import run

from llmmend.sse import LlmEvent

T = TypeVar("T")


def split_at(data: bytes, cuts: Iterable[int]) -> list[bytes]:
    """`data` in pieces at the given offsets (modulo the length, deduplicated), as in split.ts."""
    points = sorted({c % (len(data) + 1) for c in cuts})
    pieces, start = [], 0
    for point in [*points, len(data)]:
        pieces.append(data[start:point])
        start = point
    return pieces


async def aiterate(items: Iterable[T]) -> AsyncGenerator[T, None]:
    """An async generator over `items`."""
    for item in items:
        yield item


async def _alist(source: AsyncIterator[T]) -> list[T]:
    return [item async for item in source]


def alist(source: AsyncIterator[T]) -> list[T]:
    """Everything an async iterator yields, run in a fresh event loop."""
    return run(_alist(source))


def sse(*payloads: object) -> bytes:
    """A stream of `data:` events, one per payload (a str is sent as is)."""
    return "".join(
        f"data: {p if isinstance(p, str) else json.dumps(p)}\n\n" for p in payloads
    ).encode()


USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "reasoning_tokens",
)


def check_invariants(events: list[LlmEvent]) -> None:
    """The guarantees every stream keeps, whatever the Provider."""
    assert [e.type for e in events].count("done") == 1
    assert events[-1].type == "done"
    started: set[int] = set()
    last: dict[str, int] = {}
    for event in events:
        if event.type == "tool_call_start":
            assert event.index not in started
            started.add(event.index)
        if event.type == "tool_call_delta":
            assert event.index in started
        if event.type == "usage":
            # Cumulative: a count once reported never disappears or shrinks.
            for key in USAGE_KEYS:
                value = getattr(event, key)
                if key in last:
                    assert value is not None
                    assert value >= last[key]
                if value is not None:
                    last[key] = value


class Tracked:
    """A sync iterator over chunks that records whether it was closed."""

    def __init__(self, chunks: Iterable[Any], fail: BaseException | None = None) -> None:
        self._chunks = iter(chunks)
        self._fail = fail
        self.closed = 0
        self.pulled = 0

    def __iter__(self) -> Tracked:
        return self

    def __next__(self) -> Any:
        try:
            chunk = next(self._chunks)
        except StopIteration:
            if self._fail is not None:
                raise self._fail from None
            raise
        self.pulled += 1
        return chunk

    def close(self) -> None:
        self.closed += 1


class ATracked:
    """An async iterator over chunks that records whether it was closed."""

    def __init__(self, chunks: Iterable[Any], fail: BaseException | None = None) -> None:
        self._chunks = iter(chunks)
        self._fail = fail
        self.closed = 0
        self.pulled = 0

    def __aiter__(self) -> ATracked:
        return self

    async def __anext__(self) -> Any:
        try:
            chunk = next(self._chunks)
        except StopIteration:
            if self._fail is not None:
                raise self._fail from None
            raise StopAsyncIteration from None
        self.pulled += 1
        return chunk

    async def aclose(self) -> None:
        self.closed += 1


class _Response:
    """What every fake response has: a status, headers and a `close()` that must stay unused."""

    def __init__(
        self, body: bytes, status: int = 200, headers: dict[str, str] | None = None
    ) -> None:
        self.body = body
        self.headers = headers or {}
        self.closed = 0
        self.iterator: Any = None

    def close(self) -> None:
        self.closed += 1


class FakeHttpx(_Response):
    """`httpx.Client().stream(...)`: `status_code`, `iter_bytes()`, `read()`, a sync `stream`."""

    class _SyncStream:
        def __iter__(self) -> Iterator[bytes]:
            return iter(())

    def __init__(self, body: bytes, status: int = 200, **kwargs: Any) -> None:
        super().__init__(body, status, **kwargs)
        self.status_code = status
        self.stream = self._SyncStream()

    def iter_bytes(self, chunk_size: int | None = None) -> Tracked:
        iterator = Tracked(split_at(self.body, [7, 50, 51]))
        self.iterator = iterator
        return iterator

    def aiter_bytes(self) -> AsyncIterator[bytes]:
        raise RuntimeError("Attempted to call an async iterator on a sync stream.")

    def read(self) -> bytes:
        return self.body


class FakeAsyncHttpx(_Response):
    """`httpx.AsyncClient().stream(...)`: `aiter_bytes()`, `aread()`, an async `stream`."""

    class _AsyncStream:
        def __aiter__(self) -> AsyncIterator[bytes]:
            return aiterate(())

    def __init__(self, body: bytes, status: int = 200, **kwargs: Any) -> None:
        super().__init__(body, status, **kwargs)
        self.status_code = status
        self.stream = self._AsyncStream()

    def aiter_bytes(self, chunk_size: int | None = None) -> ATracked:
        iterator = ATracked(split_at(self.body, [7, 50, 51]))
        self.iterator = iterator
        return iterator

    def iter_bytes(self) -> Iterator[bytes]:
        raise RuntimeError("Attempted to call a sync iterator on an async stream.")

    def read(self) -> bytes:
        raise RuntimeError("Attempted to call a sync read on an async stream.")

    async def aread(self) -> bytes:
        return self.body


class FakeRequests(_Response):
    """`requests.post(..., stream=True)`: `iter_content(chunk_size=None)`, `.text`, `__iter__`."""

    def __init__(self, body: bytes, status: int = 200, **kwargs: Any) -> None:
        super().__init__(body, status, **kwargs)
        self.status_code = status
        self.chunk_sizes: list[int | None] = []

    def iter_content(self, chunk_size: int | None = 1, decode_unicode: bool = False) -> Tracked:
        self.chunk_sizes.append(chunk_size)
        iterator = Tracked(split_at(self.body, [3, 30]))
        self.iterator = iterator
        return iterator

    def __iter__(self) -> Iterator[bytes]:
        raise AssertionError("llmmend must read iter_content(chunk_size=None)")

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


class FakeAiohttp(_Response):
    """`aiohttp.ClientSession().post(...)`: `status`, `content.iter_any()`, `await text()`."""

    class _Content:
        def __init__(self, owner: FakeAiohttp) -> None:
            self._owner = owner

        def iter_any(self) -> ATracked:
            iterator = ATracked(split_at(self._owner.body, [5, 9]))
            self._owner.iterator = iterator
            return iterator

    def __init__(self, body: bytes, status: int = 200, **kwargs: Any) -> None:
        super().__init__(body, status, **kwargs)
        self.status = status
        self.content = self._Content(self)

    async def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


class FakeSdk(_Response):
    """An SDK's `with_streaming_response` response (sync): `iter_bytes()`, `read()`."""

    def __init__(self, body: bytes, status: int = 200, **kwargs: Any) -> None:
        super().__init__(body, status, **kwargs)
        self.status_code = status

    def iter_bytes(self, chunk_size: int | None = None) -> Tracked:
        iterator = Tracked(split_at(self.body, [11]))
        self.iterator = iterator
        return iterator

    def read(self) -> bytes:
        return self.body


class FakeAsyncSdk(_Response):
    """An SDK's async `with_streaming_response` response: an async `iter_bytes()`, `read()`."""

    def __init__(self, body: bytes, status: int = 200, **kwargs: Any) -> None:
        super().__init__(body, status, **kwargs)
        self.status_code = status

    def iter_bytes(self, chunk_size: int | None = None) -> ATracked:
        iterator = ATracked(split_at(self.body, [11]))
        self.iterator = iterator
        return iterator

    async def read(self) -> bytes:
        return self.body
