"""Sources by shape (design Q43): iterables and fake httpx, requests, aiohttp and SDK responses,
HTTP errors, sync/async mismatches, and the cleanup rules (Q49)."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
from fixtures import run, sse_fixtures
from sse_support import (
    ATracked,
    FakeAiohttp,
    FakeAsyncHttpx,
    FakeAsyncSdk,
    FakeHttpx,
    FakeRequests,
    FakeSdk,
    Tracked,
    aiterate,
    alist,
    sse,
)

from llmmend.sse import (
    LlmmendError,
    LlmmendHttpError,
    aparse_sse,
    astream_llm,
    astream_text,
    parse_sse,
    stream_llm,
    stream_text,
    to_wire,
)

NAME, PROVIDER, BODY = next(f for f in sse_fixtures() if f[0] == "anthropic/tool-use-parallel")
EXPECTED = list(stream_llm([BODY], provider="anthropic"))
TEXT = sse({"choices": [{"delta": {"content": "Hi"}}]}, "[DONE]")
PARTIAL = sse({"choices": [{"delta": {"content": "Hi"}}]})
DONE = sse({"choices": [{"delta": {"content": "Hi"}, "finish_reason": "stop"}]}, "[DONE]")

SYNC_FAKES = [FakeHttpx, FakeRequests, FakeSdk]
ASYNC_FAKES = [FakeAsyncHttpx, FakeAiohttp, FakeAsyncSdk]


@pytest.mark.parametrize("fake", SYNC_FAKES, ids=lambda f: f.__name__)
def test_sync_responses(fake: Callable[..., Any]) -> None:
    response = fake(BODY)
    assert list(stream_llm(response, provider="anthropic")) == EXPECTED
    assert response.iterator.closed == 1
    assert response.closed == 0
    if isinstance(response, FakeRequests):
        assert response.chunk_sizes == [None]


@pytest.mark.parametrize("fake", ASYNC_FAKES, ids=lambda f: f.__name__)
def test_async_responses(fake: Callable[..., Any]) -> None:
    response = fake(BODY)
    assert alist(astream_llm(response, provider="anthropic")) == EXPECTED
    assert response.iterator.closed == 1
    assert response.closed == 0


ERROR_BODY = '{"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}'
HEADERS = {"Retry-After": "3", "X-Request-Id": "req_1"}


def _check_http_error(error: LlmmendHttpError, response: Any) -> None:
    assert error.code == "http_error"
    assert error.status == 529
    assert str(error) == "HTTP 529"
    assert error.headers == {"retry-after": "3", "x-request-id": "req_1"}
    assert error.body == ERROR_BODY
    assert response.iterator is None  # nothing was read as a stream
    assert response.closed == 0


@pytest.mark.parametrize("fake", SYNC_FAKES, ids=lambda f: f.__name__)
def test_sync_http_errors(fake: Callable[..., Any]) -> None:
    response = fake(ERROR_BODY.encode(), 529, headers=HEADERS)
    events = stream_llm(response)
    with pytest.raises(LlmmendHttpError) as caught:
        next(events)
    _check_http_error(caught.value, response)


@pytest.mark.parametrize("fake", ASYNC_FAKES, ids=lambda f: f.__name__)
def test_async_http_errors(fake: Callable[..., Any]) -> None:
    response = fake(ERROR_BODY.encode(), 529, headers=HEADERS)
    with pytest.raises(LlmmendHttpError) as caught:
        alist(astream_llm(response))
    _check_http_error(caught.value, response)


class _Unreadable:
    status_code = 500
    headers = None

    def iter_bytes(self) -> Any:
        raise AssertionError("not read")

    def read(self) -> bytes:
        raise OSError("connection reset")


class _AsyncUnreadable:
    status = 503

    class _Headers:
        def items(self) -> Any:
            raise RuntimeError("odd headers")

    headers = _Headers()

    class content:  # noqa: N801
        @staticmethod
        def iter_any() -> Any:
            raise AssertionError("not read")

    async def text(self) -> str:
        raise UnicodeDecodeError("utf-8", b"", 0, 1, "bad")


class _MultiHeaders:
    def items(self) -> list[tuple[str, str]]:
        return [("Set-Cookie", "a=1"), ("set-cookie", "b=2")]


def test_an_unreadable_error_body_is_empty() -> None:
    with pytest.raises(LlmmendHttpError) as caught:
        list(stream_llm(_Unreadable()))
    assert (caught.value.status, caught.value.headers, caught.value.body) == (500, {}, "")
    with pytest.raises(LlmmendHttpError) as caught:
        alist(astream_llm(_AsyncUnreadable()))
    assert (caught.value.status, caught.value.headers, caught.value.body) == (503, {}, "")


def test_error_bodies_from_text_and_repeated_headers() -> None:
    response = FakeRequests(b"\xffbad", 400)
    response.headers = _MultiHeaders()  # type: ignore[assignment]
    with pytest.raises(LlmmendHttpError) as caught:
        list(stream_text(response))
    assert caught.value.body == "�bad"
    assert caught.value.headers == {"set-cookie": "a=1, b=2"}

    class TextAttr:
        status = 404
        text = "missing"

        class content:  # noqa: N801
            @staticmethod
            def iter_any() -> Any:
                raise AssertionError("not read")

    with pytest.raises(LlmmendHttpError) as caught:
        alist(astream_text(TextAttr()))
    assert caught.value.body == "missing"

    class Nothing:
        status_code = 418

        def iter_bytes(self) -> Any:
            raise AssertionError("not read")

    with pytest.raises(LlmmendHttpError) as caught:
        list(stream_llm(Nothing()))
    assert caught.value.body == ""

    class AsyncNothing:
        status_code = 418

        def aiter_bytes(self) -> Any:
            raise AssertionError("not read")

    with pytest.raises(LlmmendHttpError) as caught:
        alist(astream_llm(AsyncNothing()))
    assert caught.value.body == ""


def test_a_response_without_a_status_is_read() -> None:
    class Raw:
        def iter_bytes(self) -> Any:
            return iter([TEXT])

    assert [e.type for e in stream_llm(Raw())] == ["text", "done"]


async def _never() -> AsyncIterator[bytes]:
    yield b""


@pytest.mark.parametrize(
    ("call", "source", "twin"),
    [
        (stream_llm, aiterate([TEXT]), "astream_llm"),
        (stream_text, FakeAsyncHttpx(TEXT), "astream_text"),
        (stream_llm, FakeAiohttp(TEXT), "astream_llm"),
        (astream_llm, [TEXT], "stream_llm"),
        (astream_text, FakeHttpx(TEXT), "stream_text"),
        (astream_llm, FakeRequests(TEXT), "stream_llm"),
        (parse_sse, aiterate([TEXT]), "aparse_sse"),
        (aparse_sse, [TEXT], "parse_sse"),
    ],
)
def test_a_sync_async_mismatch_names_the_twin(call: Any, source: Any, twin: str) -> None:
    with pytest.raises(TypeError, match=rf"use {twin}\(\)"):
        call(source)
    if hasattr(source, "aclose"):
        run(source.aclose())


def test_sdk_responses_of_the_wrong_kind() -> None:
    with pytest.raises(TypeError, match=r"use astream_llm\(\)"):
        list(stream_llm(FakeAsyncSdk(TEXT)))  # type: ignore[arg-type]
    response = FakeSdk(TEXT)
    with pytest.raises(TypeError, match=r"use stream_llm\(\)"):
        alist(astream_llm(response))  # type: ignore[arg-type]
    assert response.iterator.closed == 1
    assert response.closed == 0


@pytest.mark.parametrize("call", [stream_llm, astream_llm, parse_sse, aparse_sse])
def test_anything_else_is_a_type_error(call: Any) -> None:
    with pytest.raises(TypeError, match="reads an iterable of bytes or str"):
        call(42)


def test_a_bare_str_or_bytes_is_one_chunk() -> None:
    assert [e.data for e in parse_sse("data: a\n\n")] == ["a"]
    assert [e.data for e in parse_sse(bytearray(b"data: b\n\n"))] == ["b"]  # type: ignore[arg-type]
    assert [e.type for e in stream_llm(TEXT)] == ["text", "done"]


# Cleanup (design Q49)


def test_break_closes_the_source() -> None:
    source = Tracked([TEXT, TEXT])
    for _ in stream_llm(source):
        break
    assert source.closed == 1
    source = Tracked([TEXT])
    for _ in stream_text(source):
        break
    assert source.closed == 1


def test_close_closes_the_source() -> None:
    source = Tracked([b"data: a\n\n", b"data: b\n\n"])
    events = parse_sse(source)
    assert next(events).data == "a"
    events.close()
    assert source.closed == 1


def test_an_exception_closes_the_source() -> None:
    source = Tracked([PARTIAL], fail=RuntimeError("upstream failed"))
    with pytest.raises(RuntimeError, match="upstream failed"):
        list(stream_llm(source))
    assert source.closed == 1
    # An adapter that gives up closes the source too.
    pings = Tracked([sse(*['{"type":"ping"}'] * 25)])
    with pytest.raises(LlmmendError):
        list(stream_llm(pings))
    assert pings.closed == 1


def test_done_stops_reading() -> None:
    source = Tracked([DONE, b"data: never read\n\n"])
    assert [e.type for e in stream_llm(source)] == ["text", "done"]
    assert (source.pulled, source.closed) == (1, 1)


def test_normal_end_closes_the_source() -> None:
    source = Tracked([TEXT])
    assert len(list(stream_llm(source))) == 2
    assert source.closed == 1


class _FailingClose(Tracked):
    def close(self) -> None:
        super().close()
        raise OSError("close failed")


class _AFailingClose(ATracked):
    async def aclose(self) -> None:
        await super().aclose()
        raise OSError("close failed")


def test_a_failing_close_is_suppressed_only_under_another_exception() -> None:
    with pytest.raises(RuntimeError, match="boom"):
        list(stream_llm(_FailingClose([PARTIAL], fail=RuntimeError("boom"))))
    with pytest.raises(OSError, match="close failed"):
        list(stream_llm(_FailingClose([TEXT])))
    with pytest.raises(RuntimeError, match="boom"):
        alist(astream_llm(_AFailingClose([PARTIAL], fail=RuntimeError("boom"))))
    with pytest.raises(OSError, match="close failed"):
        alist(astream_llm(_AFailingClose([TEXT])))


def test_async_cleanup() -> None:
    async def scenario() -> None:
        source = ATracked([TEXT, TEXT])
        events = astream_llm(source)
        assert (await anext(events)).type == "text"
        await events.aclose()
        assert source.closed == 1

        source = ATracked([TEXT])
        async with contextlib.aclosing(astream_text(source)) as texts:
            async for _ in texts:
                break
        assert source.closed == 1

        source = ATracked([PARTIAL], fail=RuntimeError("upstream failed"))
        with pytest.raises(RuntimeError):
            [e async for e in astream_llm(source)]
        assert source.closed == 1

        source = ATracked([DONE, b"data: never\n\n"])
        assert [e.type async for e in astream_llm(source)] == ["text", "done"]
        assert (source.pulled, source.closed) == (1, 1)

        source = ATracked([b"data: a\n\n"])
        assert [e.data async for e in aparse_sse(source)] == ["a"]
        assert source.closed == 1

    run(scenario())


def test_cancelled_error_propagates_unchanged() -> None:
    cancelled = asyncio.CancelledError("stop")
    source = ATracked([PARTIAL], fail=cancelled)
    with pytest.raises(asyncio.CancelledError) as caught:
        alist(astream_llm(source))
    assert caught.value is cancelled
    assert source.closed == 1

    async def scenario() -> None:
        started = asyncio.Event()

        async def slow() -> AsyncIterator[bytes]:
            yield PARTIAL
            started.set()
            await asyncio.sleep(60)
            yield PARTIAL

        async def consume() -> list[str]:
            return [e.type async for e in astream_llm(slow())]

        task = asyncio.create_task(consume())
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run(scenario())


def test_events_match_through_every_source_kind() -> None:
    expected = to_wire(EXPECTED)
    assert to_wire(list(stream_llm(iter([BODY]), provider="anthropic"))) == expected
    assert to_wire(alist(astream_llm(aiterate([BODY.decode()]), provider="anthropic"))) == expected


class _NoClose:
    """An async iterator without `aclose()`: nothing to close."""

    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = iter(chunks)

    def __aiter__(self) -> _NoClose:
        return self

    async def __anext__(self) -> bytes:
        try:
            return next(self._chunks)
        except StopIteration:
            raise StopAsyncIteration from None


def test_sources_without_close_and_without_a_final_event() -> None:
    assert [e.type for e in alist(astream_llm(_NoClose([PARTIAL])))] == ["text", "done"]
    assert to_wire(alist(astream_llm(aiterate([PARTIAL])))[-1]) == {
        "type": "done",
        "stopReason": "unknown",
    }

    class SyncSdk:
        status_code = 200

        def iter_bytes(self) -> Any:
            return iter([PARTIAL])

    with pytest.raises(TypeError, match=r"use stream_llm\(\)"):
        alist(astream_llm(SyncSdk()))
