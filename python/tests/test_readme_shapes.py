"""The README's network and framework examples, run on fake sources and responses (design Q77).

A doctest cannot call a Provider or start a server; each test here runs the same llmmend calls as
one `python` block of the README, with the fakes from `sse_support` in place of httpx, aiohttp and
the frameworks.
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import random
from collections.abc import AsyncGenerator, AsyncIterator, Generator, Iterator, Mapping
from contextlib import redirect_stdout
from types import SimpleNamespace
from typing import Any

import pytest
from fixtures import run
from sse_support import FakeAiohttp, FakeAsyncHttpx, FakeHttpx, sse

from llmmend.cost import Prices, estimate_cost, to_usage
from llmmend.retry import classify_error
from llmmend.sse import (
    SSE_HEADERS,
    LlmmendHttpError,
    ToolCallFailed,
    aserve_sse,
    astream_llm,
    collect_text,
    parse_sse,
    serve_sse,
    stream_llm,
)

ANTHROPIC = sse(
    {"type": "message_start", "message": {"id": "msg_1", "usage": {"input_tokens": 5}}},
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Waves"}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": " fold"}},
    {"type": "content_block_stop", "index": 0},
    {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 2}},
    {"type": "message_stop"},
)

TOOL_CALL = sse(
    {"type": "message_start", "message": {"id": "msg_2"}},
    {
        "type": "content_block_start",
        "index": 0,
        "content_block": {"type": "tool_use", "id": "toolu_1", "name": "get_weather", "input": {}},
    },
    {
        "type": "content_block_delta",
        "index": 0,
        "delta": {"type": "input_json_delta", "partial_json": '{"city": "Paris"}'},
    },
    {"type": "content_block_stop", "index": 0},
    {"type": "message_delta", "delta": {"stop_reason": "tool_use"}},
    {"type": "message_stop"},
)


class Client:
    """`httpx.Client`: `stream()` is a context manager around one response."""

    def __init__(self, response: FakeHttpx) -> None:
        self.response = response
        self.open = False

    @contextlib.contextmanager
    def stream(self, *args: Any, **kwargs: Any) -> Iterator[FakeHttpx]:
        self.open = True
        try:
            yield self.response
        finally:
            self.open = False


class AsyncClient:
    """`httpx.AsyncClient` (and aiohttp's `ClientSession.post`): an async context manager."""

    def __init__(self, response: Any) -> None:
        self.response = response
        self.open = False

    @contextlib.asynccontextmanager
    async def stream(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        self.open = True
        try:
            yield self.response
        finally:
            self.open = False


def test_stream_llm_with_httpx() -> None:
    client = Client(FakeHttpx(ANTHROPIC))
    out = io.StringIO()
    with (
        redirect_stdout(out),
        client.stream("POST", "https://api.anthropic.com/v1/messages") as res,
    ):
        for ev in stream_llm(res):
            if ev.type == "text":
                print(ev.text, end="")
            elif ev.type == "tool_call_start":
                print("\ncalling", ev.name)
            elif ev.type == "tool_call_delta":
                print(ev.args_delta, end="")
            elif ev.type == "done":
                print("\nstop:", ev.stop_reason)
    assert out.getvalue() == "Waves fold\nstop: end\n"
    assert client.response.closed == 0  # the `with` block owns the response


def test_astream_llm_with_httpx() -> None:
    client = AsyncClient(FakeAsyncHttpx(ANTHROPIC))

    async def main() -> str:
        text = ""
        async with client.stream("POST", "https://api.anthropic.com/v1/messages") as res:
            async for ev in astream_llm(res):
                if ev.type == "text":
                    text += ev.text
        return text

    assert run(main()) == "Waves fold"


class Weather:
    """Shaped like a Pydantic model: `model_validate` builds an instance or raises."""

    def __init__(self, city: str, days: int = 1) -> None:
        self.city = city
        self.days = days

    @classmethod
    def model_validate(cls, value: Any) -> Weather:
        if not isinstance(value, dict) or not isinstance(value.get("city"), str):
            raise ValueError("city must be a string")
        return cls(**value)


def test_collect_text_with_a_model_per_tool() -> None:
    client = Client(FakeHttpx(TOOL_CALL))
    with client.stream("POST", "https://api.anthropic.com/v1/messages") as response:
        result = collect_text(response, tools={"get_weather": Weather})

    assert result.stop_reason == "tool_use"
    lines: list[tuple[str, object]] = []
    for call in result.tool_calls:
        if call.ok is False:
            lines.append((call.name, call.error))
        elif call.custom is False and isinstance(call.args, Weather):
            lines.append((call.args.city, call.args.days))
    assert lines == [("Paris", 1)]

    with client.stream("POST", "https://api.anthropic.com/v1/messages") as response:
        failed = collect_text(response, tools={"other_tool": Weather}).tool_calls[0]
    assert isinstance(failed, ToolCallFailed)
    assert (failed.name, failed.error) == ("get_weather", "unknown_tool")


class StreamingResponse:
    """What Starlette, Flask and Django do with a streaming body: iterate it, close it if left."""

    def __init__(self, body: Any, headers: Mapping[str, str]) -> None:
        self.body = body
        self.headers = dict(headers)


def _received(chunks: list[bytes]) -> list[str]:
    return [ev.data for ev in parse_sse(chunks)]


def test_fastapi_and_django_shape() -> None:
    client = AsyncClient(FakeAsyncHttpx(ANTHROPIC))

    def chat(keep_alive: float | None) -> StreamingResponse:
        async def events() -> AsyncGenerator[bytes, None]:
            async with client.stream("POST", "URL") as res:
                async for chunk in aserve_sse(astream_llm(res), keep_alive=keep_alive):
                    yield chunk

        return StreamingResponse(events(), headers=SSE_HEADERS)

    async def full(keep_alive: float | None) -> list[bytes]:
        response = chat(keep_alive)
        assert response.headers["content-type"] == "text/event-stream"
        return [chunk async for chunk in response.body]

    for keep_alive in (15, None):
        data = _received(run(full(keep_alive)))
        assert '{"type":"text","index":0,"text":"Waves"}' in data
        assert data[-1] == (
            '{"type":"done","stopReason":"end","rawStopReason":"end_turn","responseId":"msg_1"}'
        )

    async def client_leaves() -> None:
        body = chat(15).body
        await anext(body)
        assert client.open
        await body.aclose()  # what the server does when the client disconnects
        # Leaving the `async with` closes the upstream connection at once; the inner generators
        # are left to the event loop's finaliser, as after any `async for`.
        assert not client.open

    run(client_leaves())


def test_flask_shape() -> None:
    client = Client(FakeHttpx(ANTHROPIC))

    def chat() -> StreamingResponse:
        def events() -> Generator[bytes, None, None]:
            with client.stream("POST", "URL") as res:
                yield from serve_sse(stream_llm(res))

        return StreamingResponse(events(), headers=SSE_HEADERS)

    data = _received(list(chat().body))
    assert '{"type":"text","index":0,"text":" fold"}' in data

    body = chat().body
    next(body)
    body.close()
    assert not client.open
    assert client.response.iterator.closed == 1


class AiohttpStreamResponse:
    """`aiohttp.web.StreamResponse`: `prepare`, `write`, `write_eof`."""

    def __init__(self, headers: Mapping[str, str]) -> None:
        self.headers = dict(headers)
        self.written: list[bytes] = []
        self.eof = False

    async def prepare(self, request: object) -> None:
        pass

    async def write(self, data: bytes) -> None:
        self.written.append(data)

    async def write_eof(self) -> None:
        self.eof = True


def test_aiohttp_shape() -> None:
    session = AsyncClient(FakeAiohttp(ANTHROPIC))

    async def chat(request: object) -> AiohttpStreamResponse:
        out = AiohttpStreamResponse(headers=SSE_HEADERS)
        await out.prepare(request)
        async with session.stream("URL") as res:
            async for chunk in aserve_sse(astream_llm(res)):
                await out.write(chunk)
        await out.write_eof()
        return out

    out = run(chat(object()))
    assert out.eof
    assert '{"type":"text","index":0,"text":"Waves"}' in _received(out.written)


def test_aclosing_closes_the_source_at_break() -> None:
    client = AsyncClient(FakeAsyncHttpx(ANTHROPIC))

    async def main() -> int:
        async with client.stream("POST", "URL") as res:
            async with contextlib.aclosing(astream_llm(res)) as events:
                async for ev in events:
                    if ev.type == "text" and "Waves" in ev.text:
                        break
            return int(client.response.iterator.closed)

    assert run(main()) == 1


# --- llmmend.cost and llmmend.retry ----------------------------------------------------------

PRICES: Prices = {"input": 3, "output": 15, "cache_read": 0.3, "cache_write": 3.75}


def test_cost_of_a_stream() -> None:
    client = Client(FakeHttpx(ANTHROPIC))
    with client.stream("POST", "https://api.anthropic.com/v1/messages") as response:
        res = collect_text(response)
    cost = estimate_cost(res.usage, PRICES)
    assert (cost.total, cost.missing) == (5 * 3 / 1e6 + 2 * 15 / 1e6, ())


def test_cost_of_an_sdk_reply() -> None:
    class Usage:  # anthropic.types.Usage: a Pydantic model
        def model_dump(self, *, by_alias: bool = False) -> dict[str, Any]:
            return {"input_tokens": 10, "output_tokens": 2, "cache_read_input_tokens": None}

    message = SimpleNamespace(usage=Usage())
    cost = estimate_cost(to_usage(message.usage), PRICES)
    assert cost.total == 10 * 3 / 1e6 + 2 * 15 / 1e6


def test_retry_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    failures = [
        LlmmendHttpError(429, {"retry-after": "2"}, ""),
        LlmmendHttpError(529, {}, ""),
    ]

    async def call() -> str:
        if failures:
            raise failures.pop(0)
        return "ok"

    async def with_retry(call: Any, attempts: int = 4) -> Any:
        for attempt in range(1, attempts + 1):
            try:
                return await call()
            except Exception as error:
                c = classify_error(error)
                if not c.retryable or attempt == attempts:
                    raise
                backoff = 0.5 * 2**attempt * (0.5 + random.random())
                await asyncio.sleep(c.retry_after or backoff)
        return None

    assert run(with_retry(call)) == "ok"
    assert slept[0] == 2
    assert 1 <= slept[1] <= 3  # no hint for the 529: backoff
    quota = LlmmendHttpError(429, {}, '{"error": {"code": "insufficient_quota"}}')
    failures.append(quota)
    with pytest.raises(LlmmendHttpError):
        run(with_retry(call))


def test_tenacity_predicate() -> None:
    def predicate(e: BaseException) -> bool:
        return classify_error(e).retryable

    assert predicate(TimeoutError())
    assert not predicate(ValueError("bug"))
