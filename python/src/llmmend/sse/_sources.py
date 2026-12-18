"""Where a stream comes from: iterables and HTTP responses, recognised by shape (ADR 0008).

Sync functions read an iterable of `bytes` or `str`, an httpx or SDK response (`iter_bytes()`)
or a requests response (`iter_content()`). Async functions read an async iterable, an httpx
response (`aiter_bytes()`), an SDK response (an async `iter_bytes()`) or an aiohttp response
(`content.iter_any()`). Nothing is imported from any client (zero dependencies). A response
that is not 2xx raises `LlmmendHttpError` before any event.

Cleanup (design Q49): a generator closes the iterator it pulls from when it ends, fails or is
closed; it never closes a response, which the caller's `with` block owns.
"""

from __future__ import annotations

from collections.abc import AsyncIterable, AsyncIterator, Awaitable, Callable, Iterable, Iterator
from contextlib import suppress
from types import TracebackType
from typing import Any, Protocol, TypeAlias

from llmmend._errors import LlmmendHttpError

Chunk: TypeAlias = bytes | bytearray | memoryview | str


class IterBytesResponse(Protocol):
    """An httpx response, or an Anthropic or OpenAI SDK streaming response (sync)."""

    def iter_bytes(self) -> Iterator[bytes]: ...


class IterContentResponse(Protocol):
    """A requests response (`stream=True`)."""

    def iter_content(self, chunk_size: int | None = ...) -> Iterator[Any]: ...


class AiterBytesResponse(Protocol):
    """An httpx response from an `AsyncClient`."""

    def aiter_bytes(self) -> AsyncIterator[bytes]: ...


class AsyncIterBytesResponse(Protocol):
    """An Anthropic or OpenAI SDK streaming response from an async client."""

    def iter_bytes(self) -> AsyncIterator[bytes]: ...


class _AiohttpContent(Protocol):
    def iter_any(self) -> AsyncIterator[bytes]: ...


class AiohttpResponse(Protocol):
    """An aiohttp response."""

    @property
    def content(self) -> _AiohttpContent: ...


SyncSource: TypeAlias = Iterable[bytes | str] | bytes | IterBytesResponse | IterContentResponse
"""What the sync stream functions read; a single `str` or `bytes` is one chunk."""

AsyncSource: TypeAlias = (
    AsyncIterable[bytes | str] | AiterBytesResponse | AsyncIterBytesResponse | AiohttpResponse
)
"""What the async stream functions read."""

Open: TypeAlias = Callable[[], Iterator[Any]]
AOpen: TypeAlias = Callable[[], Awaitable[AsyncIterator[Any]]]


class Closing:
    """Closes a sync iterator on leaving the block, if it has `close()`.

    An error from `close()` is suppressed only while another exception propagates.
    """

    __slots__ = ("iterator",)

    def __init__(self, iterator: Any) -> None:
        self.iterator = iterator

    def __enter__(self) -> None:
        return None

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        close = getattr(self.iterator, "close", None)
        if close is None:
            return
        if kind is None:
            close()
            return
        with suppress(Exception):  # the exception already propagating matters more
            close()


class AClosing:
    """Closes an async iterator on leaving the block, if it has `aclose()` (see `Closing`)."""

    __slots__ = ("iterator",)

    def __init__(self, iterator: Any) -> None:
        self.iterator = iterator

    async def __aenter__(self) -> None:
        return None

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        aclose = getattr(self.iterator, "aclose", None)
        if aclose is None:
            return
        if kind is None:
            await aclose()
            return
        with suppress(Exception):  # the exception already propagating matters more
            await aclose()


def _mismatch(name: str, twin: str, kind: str) -> TypeError:
    return TypeError(f"{name}() cannot read {kind} source: use {twin}()")


def _wrong(name: str, source: object) -> TypeError:
    return TypeError(
        f"{name}() reads an iterable of bytes or str, or an HTTP response; "
        f"got {type(source).__name__}"
    )


def _status(response: object) -> int | None:
    for attr in ("status_code", "status"):
        status = getattr(response, attr, None)
        if isinstance(status, int) and not isinstance(status, bool):
            return status
    return None


def _failed(response: object) -> int | None:
    """The status of a response that is not 2xx, else None."""
    status = _status(response)
    return None if status is None or 200 <= status < 300 else status


def _headers(response: object) -> dict[str, str]:
    """Header names in lower case; a repeated header is joined with `, `, as `fetch` does."""
    raw = getattr(response, "headers", None)
    items = getattr(raw, "items", None)
    out: dict[str, str] = {}
    if not callable(items):
        return out
    try:
        for name, value in items():
            key = str(name).lower()
            out[key] = f"{out[key]}, {value}" if key in out else str(value)
    except Exception:  # a headers object of an unexpected shape: no headers is better than none
        return {}
    return out


def _text(body: object) -> str:
    if isinstance(body, bytes | bytearray | memoryview):
        return bytes(body).decode("utf-8", errors="replace")
    return body if isinstance(body, str) else ""


def _body(response: object) -> str:
    """The body of a sync response (`read()`, else `.text`); empty when it cannot be read."""
    try:
        read = getattr(response, "read", None)
        if callable(read):
            return _text(read())
        text = getattr(response, "text", None)
        return _text(text() if callable(text) else text)
    except Exception:
        return ""


async def _abody(response: object) -> str:
    """The body of an async response (`aread()`, `read()`, else `.text`); empty on failure."""
    try:
        for attr in ("aread", "read", "text"):
            found = getattr(response, attr, None)
            if found is None:
                continue
            value = found() if callable(found) else found
            if isinstance(value, Awaitable):
                value = await value
            return _text(value)
    except Exception:
        return ""
    return ""


def _sync_stream(stream: object) -> bool:
    """Whether an httpx body (`response.stream`) is sync only, so async code cannot read it."""
    return hasattr(stream, "__iter__") and not hasattr(stream, "__aiter__")


def _async_stream(stream: object) -> bool:
    return hasattr(stream, "__aiter__") and not hasattr(stream, "__iter__")


def sync_iterable(source: object, name: str, twin: str) -> Open:
    """How to open an iterable source (no responses: `parse_sse` takes iterables only)."""
    if isinstance(source, str | bytes | bytearray | memoryview):
        return lambda: iter((source,))
    if hasattr(source, "__iter__"):
        return lambda: iter(source)
    if hasattr(source, "__aiter__"):
        raise _mismatch(name, twin, "an async")
    raise _wrong(name, source)


def sync_source(source: object, name: str, twin: str) -> Open:
    """How to open a sync source: raises `TypeError` now for the wrong kind of source."""
    iter_bytes = getattr(source, "iter_bytes", None)
    if callable(iter_bytes):
        if _async_stream(getattr(source, "stream", None)):
            raise _mismatch(name, twin, "an async")
        return lambda: _open_response(source, iter_bytes, name, twin)
    iter_content = getattr(source, "iter_content", None)
    if callable(iter_content):
        return lambda: _open_response(source, lambda: iter_content(chunk_size=None), name, twin)
    if callable(getattr(source, "aiter_bytes", None)) or hasattr(
        getattr(source, "content", None), "iter_any"
    ):
        raise _mismatch(name, twin, "an async")
    return sync_iterable(source, name, twin)


def _open_response(response: object, make: Callable[[], Any], name: str, twin: str) -> Any:
    status = _failed(response)
    if status is not None:
        raise LlmmendHttpError(status, _headers(response), _body(response))
    iterator = make()
    if not hasattr(iterator, "__iter__"):
        # An async SDK response: its `iter_bytes()` gives an async iterator.
        raise _mismatch(name, twin, "an async")
    return iter(iterator)


def async_iterable(source: object, name: str, twin: str) -> AOpen:
    """How to open an async iterable source."""
    if hasattr(source, "__aiter__"):
        return lambda: _ready(source.__aiter__())
    if hasattr(source, "__iter__"):
        raise _mismatch(name, twin, "a sync")
    raise _wrong(name, source)


async def _ready(iterator: AsyncIterator[Any]) -> AsyncIterator[Any]:
    return iterator


def async_source(source: object, name: str, twin: str) -> AOpen:
    """How to open an async source: raises `TypeError` now for the wrong kind of source."""
    aiter_bytes = getattr(source, "aiter_bytes", None)
    if callable(aiter_bytes):
        if _sync_stream(getattr(source, "stream", None)):
            raise _mismatch(name, twin, "a sync")
        return lambda: _aopen_response(source, aiter_bytes, name, twin)
    content = getattr(source, "content", None)
    iter_any = getattr(content, "iter_any", None)
    if callable(iter_any):
        return lambda: _aopen_response(source, iter_any, name, twin)
    iter_bytes = getattr(source, "iter_bytes", None)
    if callable(iter_bytes):
        return lambda: _aopen_response(source, iter_bytes, name, twin)
    if callable(getattr(source, "iter_content", None)):
        raise _mismatch(name, twin, "a sync")
    return async_iterable(source, name, twin)


async def _aopen_response(
    response: object, make: Callable[[], Any], name: str, twin: str
) -> AsyncIterator[Any]:
    status = _failed(response)
    if status is not None:
        raise LlmmendHttpError(status, _headers(response), await _abody(response))
    iterator = make()
    if not hasattr(iterator, "__aiter__"):
        # A sync response given to an async function (an SDK's sync `iter_bytes()`).
        close = getattr(iterator, "close", None)
        if callable(close):
            close()
        raise _mismatch(name, twin, "a sync")
    aiter: AsyncIterator[Any] = iterator.__aiter__()
    return aiter
