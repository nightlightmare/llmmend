"""encode_sse, serve_sse and aserve_sse (design Q53-Q55), and the loop-free async twins (Q47)."""

from __future__ import annotations

import asyncio
import json
import math
from collections.abc import AsyncGenerator, Awaitable, Coroutine
from typing import Any, TypeVar

import pytest
from fixtures import run
from hypothesis import given
from hypothesis import strategies as st
from sse_support import ATracked, Tracked, aiterate, alist, sse

from llmmend.sse import (
    SSE_HEADERS,
    LlmEvent,
    SSEMessage,
    TextEvent,
    ToolCallStartEvent,
    aserve_sse,
    astream_llm,
    encode_sse,
    parse_sse,
    serve_sse,
    stream_llm,
    to_wire,
)

T = TypeVar("T")


def test_headers_are_read_only() -> None:
    assert dict(SSE_HEADERS) == {
        "content-type": "text/event-stream",
        "cache-control": "no-cache",
        "x-accel-buffering": "no",
    }
    with pytest.raises(TypeError):
        SSE_HEADERS["content-type"] = "text/plain"  # type: ignore[index]


class Model:
    """Shaped like a Pydantic model."""

    def __init__(self, **fields: Any) -> None:
        self.fields = fields

    def model_dump(self, *, mode: str = "python") -> dict[str, Any]:
        assert mode == "json"
        return dict(self.fields)


def test_items_are_encoded_like_the_typescript_package() -> None:
    assert (
        encode_sse(TextEvent(index=0, text="x"))
        == b'data: {"type":"text","index":0,"text":"x"}\n\n'
    )
    assert encode_sse(ToolCallStartEvent(index=1, id="c", name="f", item_id="fc")) == (
        b'data: {"type":"tool_call_start","index":1,"id":"c","name":"f","itemId":"fc"}\n\n'
    )
    assert (
        encode_sse([TextEvent(index=0, text="a")])
        == b'data: [{"type":"text","index":0,"text":"a"}]\n\n'
    )
    assert encode_sse(Model(a=1)) == b'data: {"a":1}\n\n'
    assert encode_sse({"m": Model(b=[1])}) == b'data: {"m":{"b":[1]}}\n\n'
    assert encode_sse(SSEMessage(data=Model(c=None), id="7")) == b'id: 7\ndata: {"c":null}\n\n'


def test_numbers_and_text_json_cannot_hold() -> None:
    assert encode_sse([math.nan, math.inf, -math.inf, 1.5]) == b"data: [null,null,null,1.5]\n\n"
    assert encode_sse({"m": Model(x=math.nan), "t": (1,)}) == b'data: {"m":{"x":null},"t":[1]}\n\n'
    assert encode_sse(["\ud800"]) == b'data: ["\\ud800"]\n\n'
    assert encode_sse("a\ud800b") == "data: a\ufffdb\n\n".encode()


def test_misuse_raises_type_error() -> None:
    with pytest.raises(TypeError, match="retry"):
        encode_sse(SSEMessage(data=1, retry=True))
    with pytest.raises(TypeError, match="must be a str"):
        encode_sse(SSEMessage(data=1, event=5))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="not JSON serializable"):
        encode_sse(object())


def test_serve_sse_streams_and_closes_its_source() -> None:
    source = Tracked(["a", SSEMessage(data=1, event="n"), TextEvent(index=0, text="b")])
    assert b"".join(serve_sse(source)) == (
        b'data: a\n\nevent: n\ndata: 1\n\ndata: {"type":"text","index":0,"text":"b"}\n\n'
    )
    assert source.closed == 1

    source = Tracked(["a", "b"])
    out = serve_sse(source)
    assert next(out) == b"data: a\n\n"
    out.close()  # the client went away
    assert source.closed == 1

    source = Tracked(["a"], fail=RuntimeError("upstream failed"))
    with pytest.raises(RuntimeError, match="upstream failed"):
        list(serve_sse(source))
    assert source.closed == 1

    with pytest.raises(TypeError, match=r"use aserve_sse\(\)"):
        serve_sse(aiterate(["a"]))  # type: ignore[arg-type]


def test_serving_stream_llm_closes_upstream() -> None:
    upstream = Tracked([sse({"choices": [{"delta": {"content": "Hi"}}]})] * 3)
    out = serve_sse(stream_llm(upstream))
    first = next(out)
    assert json.loads(first[len(b"data: ") :]) == {"type": "text", "index": 0, "text": "Hi"}
    out.close()
    assert upstream.closed == 1


def test_aserve_sse_without_keep_alive() -> None:
    source = ATracked(["a", {"b": 1}])
    assert alist(aserve_sse(source)) == [b"data: a\n\n", b'data: {"b":1}\n\n']
    assert source.closed == 1
    with pytest.raises(TypeError, match=r"use serve_sse\(\)"):
        aserve_sse(["a"])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="keep_alive"):
        aserve_sse(aiterate(["a"]), keep_alive=-1)

    async def early() -> None:
        source = ATracked(["a", "b"])
        out = aserve_sse(source, keep_alive=0)  # 0 is off, as in TypeScript
        assert await anext(out) == b"data: a\n\n"
        await out.aclose()
        assert source.closed == 1

    run(early())


def test_keep_alive_sends_comments_while_the_source_is_quiet() -> None:
    async def scenario() -> None:
        release = asyncio.Event()
        state = {"cancelled": False, "closed": False}

        async def slow() -> AsyncGenerator[str, None]:
            try:
                yield "first"
                await release.wait()
                yield "second"
                await asyncio.sleep(3600)
                yield "never"
            except asyncio.CancelledError:
                state["cancelled"] = True
                raise
            finally:
                state["closed"] = True

        out = aserve_sse(slow(), keep_alive=0.05)
        assert await anext(out) == b"data: first\n\n"
        assert await anext(out) == b":\n\n"
        assert await anext(out) == b":\n\n"
        assert state == {"cancelled": False, "closed": False}  # the wait goes on across ticks
        release.set()
        assert await anext(out) == b"data: second\n\n"
        assert await anext(out) == b":\n\n"
        await out.aclose()
        assert state == {"cancelled": True, "closed": True}

    run(scenario())


def test_keep_alive_ends_fails_and_closes_with_its_source() -> None:
    async def ends() -> None:
        assert [x async for x in aserve_sse(aiterate(["a"]), keep_alive=10)] == [b"data: a\n\n"]

    run(ends())

    async def fails() -> None:
        source = ATracked(["a"], fail=RuntimeError("upstream failed"))
        with pytest.raises(RuntimeError, match="upstream failed"):
            [x async for x in aserve_sse(source, keep_alive=10)]
        assert source.closed == 1

    run(fails())

    async def closed_between_items() -> None:
        source = ATracked(["a", "b"])
        out = aserve_sse(source, keep_alive=10)
        assert await anext(out) == b"data: a\n\n"
        await out.aclose()
        assert source.closed == 1

    run(closed_between_items())


def test_cancelling_the_server_task_cancels_the_source() -> None:
    async def scenario() -> None:
        state = {"cancelled": False}
        started = asyncio.Event()

        async def quiet() -> AsyncGenerator[str, None]:
            started.set()
            try:
                await asyncio.sleep(3600)
                yield "never"
            except asyncio.CancelledError:
                state["cancelled"] = True
                raise

        async def serve() -> list[bytes]:
            return [x async for x in aserve_sse(quiet(), keep_alive=0.01)]

        task = asyncio.create_task(serve())
        await started.wait()
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert state["cancelled"]

    run(scenario())


message = st.builds(
    SSEMessage,
    data=st.one_of(
        st.text(),
        st.recursive(
            st.none() | st.booleans() | st.integers() | st.text(),
            lambda inner: (
                st.lists(inner, max_size=3) | st.dictionaries(st.text(), inner, max_size=3)
            ),
            max_leaves=8,
        ),
    ),
    event=st.none() | st.from_regex(r"\A[^\r\n]+\Z"),
    id=st.none() | st.from_regex(r"\A[^\r\n\x00]+\Z"),
    retry=st.none() | st.integers(min_value=0, max_value=10**12),
)


def _expected_data(item: SSEMessage) -> str:
    if isinstance(item.data, str):
        return item.data.replace("\r\n", "\n").replace("\r", "\n")
    return json.dumps(item.data, ensure_ascii=False, separators=(",", ":"))


@given(st.lists(message, max_size=8))
def test_serve_sse_reads_back_through_parse_sse(items: list[SSEMessage]) -> None:
    items = [i for i in items if not _has_surrogate(i)]
    events = list(parse_sse(serve_sse(items)))
    assert [e.data for e in events] == [_expected_data(i) for i in items]
    assert [e.event for e in events] == [i.event or "message" for i in items]
    assert alist(aserve_sse(aiterate(items))) == list(serve_sse(items))


def _has_surrogate(item: SSEMessage) -> bool:
    text = json.dumps(to_wire(item), ensure_ascii=False)
    return any("\ud800" <= ch <= "\udfff" for ch in text)


# The async twins need no event loop (design Q47): driven by hand, they never suspend.


def drive(awaitable: Awaitable[T]) -> T:
    """Run an awaitable that must not suspend, without any event loop."""
    coroutine: Coroutine[Any, Any, T] = awaitable.__await__()  # type: ignore[assignment]
    try:
        coroutine.send(None)
    except StopIteration as stop:
        result: T = stop.value
        return result
    raise AssertionError("suspended: it waited for an event loop")


def drain(generator: AsyncGenerator[T, None]) -> list[T]:
    items: list[T] = []
    while True:
        try:
            items.append(drive(generator.__anext__()))
        except StopAsyncIteration:
            return items


def test_the_async_twins_run_without_an_event_loop() -> None:
    chunks = [
        sse({"choices": [{"delta": {"content": "Hi"}, "finish_reason": "stop"}]}),
        b"data: [DONE]\n\n",
    ]

    async def source() -> AsyncGenerator[bytes, None]:
        for chunk in chunks:
            yield chunk

    events: list[LlmEvent] = drain(astream_llm(source()))
    assert events == list(stream_llm(chunks))
    served = drain(aserve_sse(astream_llm(source())))
    assert served == list(serve_sse(stream_llm(chunks)))
