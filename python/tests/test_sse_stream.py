"""collect_text, tool calls, stream_json and stream_tool_calls, sync and async
(ported from test/sse/{stream,tool-calls,stream-json,stream-tool-calls}.test.ts)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import pytest
from fixtures import run, same, sse_fixtures
from sse_support import aiterate, alist, sse

from llmmend.json import SchemaIssue, SchemaMismatch
from llmmend.sse import (
    CollectedText,
    CustomToolCallOk,
    DoneEvent,
    ErrorEvent,
    LlmEvent,
    LlmmendError,
    LlmUsage,
    SSEEvent,
    StreamJsonDone,
    TextEvent,
    ToolCallDeltaEvent,
    ToolCallFailed,
    ToolCallOk,
    ToolCallPartialItem,
    ToolCallsDone,
    ToolCallStartEvent,
    ToolCallTextItem,
    UsageEvent,
    acollect_text,
    astream_json,
    astream_text,
    astream_tool_calls,
    collect_text,
    stream_json,
    stream_text,
    stream_tool_calls,
    to_wire,
)

FIXTURES = {name: (provider, data) for name, provider, data in sse_fixtures()}


class Echo:
    """A custom adapter: each event's data is the position of the LLM event to emit."""

    name = "echo"

    def __init__(self, *events: LlmEvent) -> None:
        self.events = events

    def create(self) -> Callable[[SSEEvent], Sequence[LlmEvent]]:
        return lambda sse: [self.events[int(sse.data)]]

    def chunks(self) -> list[bytes]:
        return [f"data: {i}\n\n".encode() for i in range(len(self.events))]


def start(index: int, name: str = "get_weather", *, custom: bool = False) -> LlmEvent:
    return ToolCallStartEvent(index=index, id=f"call_{index}", name=name, custom=custom)


def delta(index: int, args: str) -> LlmEvent:
    return ToolCallDeltaEvent(index=index, args_delta=args)


def done(stop: Any = "tool_use") -> LlmEvent:
    return DoneEvent(stop_reason=stop)


def both(echo: Echo, **options: Any) -> CollectedText:
    """`collect_text` and `acollect_text` agree; return the result."""
    result = collect_text(echo.chunks(), provider=echo, **options)
    assert run(acollect_text(aiterate(echo.chunks()), provider=echo, **options)) == result
    return result


@pytest.mark.parametrize(
    "name",
    [
        "anthropic/tool-use-parallel",
        "openai/parallel-tool-calls",
        "ollama/tool-calls",
        "ollama-responses/tool-calls",
        "gemini/tool-calls-parallel",
    ],
)
def test_tool_calls_from_recorded_streams(name: str) -> None:
    _, data = FIXTURES[name]
    result = collect_text([data])
    assert result.stop_reason == "tool_use"
    calls = result.tool_calls
    assert [(c.ok, c.name, getattr(c, "args", None), c.issues) for c in calls] == [
        (True, "get_weather", {"city": "Paris"}, ()),
        (True, "get_weather", {"city": "Tokyo"}, ()),
    ]
    assert calls[0].index < calls[1].index
    assert all(c.id for c in calls)


def test_collect_text_of_a_text_answer() -> None:
    _, data = FIXTURES["anthropic/text"]
    result = collect_text([data])
    assert result.text == "".join(stream_text([data]))
    assert result.text == "".join(alist(astream_text(aiterate([data]))))
    assert result.stop_reason == "end"
    assert result.tool_calls == ()
    assert result.usage is not None
    assert result.usage.output_tokens
    assert result.response_id is not None
    assert result.response_id.startswith("msg_")


def test_custom_tool_input_is_text_and_validated() -> None:
    _, data = FIXTURES["openai-responses/custom-tool"]
    assert to_wire(collect_text([data]).tool_calls) == [
        {
            "index": 0,
            "id": "call_custom1",
            "name": "run_sql",
            "ok": True,
            "custom": True,
            "input": "SELECT count(*) FROM users",
            "issues": [],
        }
    ]

    def starts_with(prefix: str) -> Callable[[Any], str]:
        def validate(value: Any) -> str:
            if not str(value).startswith(prefix):
                raise ValueError(f"must start with {prefix}")
            return str(value)

        return validate

    ok = collect_text([data], tools={"run_sql": starts_with("SELECT")}).tool_calls[0]
    assert isinstance(ok, CustomToolCallOk)
    failed = collect_text([data], tools={"run_sql": starts_with("DELETE")}).tool_calls[0]
    assert isinstance(failed, ToolCallFailed)
    assert (failed.custom, failed.error, failed.args_text) == (
        True,
        "schema_mismatch",
        "SELECT count(*) FROM users",
    )


def test_arguments_are_joined_repaired_and_reported() -> None:
    result = both(Echo(start(0), delta(0, '{"ci'), delta(0, 'ty": "Pa'), delta(0, 'ris"}'), done()))
    assert to_wire(result.tool_calls) == [
        {
            "index": 0,
            "id": "call_0",
            "name": "get_weather",
            "ok": True,
            "args": {"city": "Paris"},
            "issues": [],
        }
    ]
    [call] = both(
        Echo(start(0), delta(0, "{'city': 'Paris', 'days': [1, 2,],}"), done())
    ).tool_calls
    assert isinstance(call, ToolCallOk)
    assert call.args == {"city": "Paris", "days": [1, 2]}
    assert {i.code for i in call.issues} == {"single_quotes", "trailing_comma"}

    cut = both(
        Echo(start(0, "delete_files"), delta(0, '{"paths": ["a.txt", "b.t'), done("max_tokens"))
    )
    assert cut.stop_reason == "max_tokens"
    assert to_wire(cut.tool_calls) == [
        {
            "index": 0,
            "id": "call_0",
            "name": "delete_files",
            "ok": False,
            "error": "truncated",
            "argsText": '{"paths": ["a.txt", "b.t',
            "issues": [],
        }
    ]
    [bad] = both(Echo(start(0), delta(0, '{"city": }'), done())).tool_calls
    assert isinstance(bad, ToolCallFailed)
    assert (bad.error, bad.args_text) == ("unparseable", '{"city": }')


def test_blank_arguments_and_block_order() -> None:
    calls = both(Echo(start(0, "now"), start(1, "today"), delta(1, "  "), done())).tool_calls
    assert [(c.name, getattr(c, "args", None)) for c in calls] == [("now", {}), ("today", {})]
    calls = both(
        Echo(start(3, "b"), start(1, "a"), delta(7, "{}"), delta(1, "{}"), delta(3, "{}"), done())
    ).tool_calls
    assert [(c.index, c.name) for c in calls] == [(1, "a"), (3, "b")]


def _weather(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or not isinstance(value.get("city"), str):
        raise SchemaMismatch(["expected a city"])
    return {"days": 1, **value}


def _email(value: Any) -> dict[str, Any]:
    if "@" not in str(value.get("to")):
        raise ValueError("invalid email")
    return dict(value)


TOOLS = {"get_weather": _weather, "send_email": _email, "no_check": None}


def test_tool_models() -> None:
    [call] = both(Echo(start(0), delta(0, '{"city": "Paris"}'), done()), tools=TOOLS).tool_calls
    assert isinstance(call, ToolCallOk)
    assert call.args == {"days": 1, "city": "Paris"}

    [call] = both(
        Echo(start(0, "send_email"), delta(0, "{'to': 'nobody', 'body': 'hi'}"), done()),
        tools=TOOLS,
    ).tool_calls
    assert isinstance(call, ToolCallFailed)
    assert call.error == "schema_mismatch"
    assert call.args_text == "{'to': 'nobody', 'body': 'hi'}"
    assert call.schema_issues is not None
    assert len(call.schema_issues) == 1
    assert call.issues

    [call] = both(Echo(start(0, "rm_rf"), delta(0, "{}"), done()), tools=TOOLS).tool_calls
    assert to_wire(call) == {
        "index": 0,
        "id": "call_0",
        "name": "rm_rf",
        "ok": False,
        "error": "unknown_tool",
        "argsText": "{}",
        "issues": [],
    }
    [call] = both(Echo(start(0, "no_check"), delta(0, "[1]"), done()), tools=TOOLS).tool_calls
    assert isinstance(call, ToolCallOk)
    assert call.args == [1]


def test_coerce() -> None:
    def days(value: Any) -> Any:
        if not isinstance(value.get("days"), int):
            raise SchemaMismatch([SchemaIssue(message="expected number", path=("days",))])
        return value

    echo = Echo(start(0), delta(0, '{"days": "3"}'), done())
    [failed] = both(echo, tools={"get_weather": days}).tool_calls
    assert isinstance(failed, ToolCallFailed)
    assert failed.error == "schema_mismatch"
    [call] = both(echo, tools={"get_weather": days}, coerce=True).tool_calls
    assert isinstance(call, ToolCallOk)
    assert call.args == {"days": 3}
    assert [i.code for i in call.issues] == ["coerced"]


async def _lookup(value: Any) -> dict[str, str]:
    if value.get("city") != "Paris":
        raise ValueError("unknown city")
    return {"city": "Paris"}


def test_async_tool_models() -> None:
    echo = Echo(
        start(0), delta(0, '{"city": "Paris"}'), start(1), delta(1, '{"city": "Atlantis"}'), done()
    )
    result = run(
        acollect_text(aiterate(echo.chunks()), provider=echo, tools={"get_weather": _lookup})
    )
    assert to_wire(result.tool_calls)[0]["ok"] is True
    assert to_wire(result.tool_calls)[1]["schemaIssues"] == [{"message": "unknown city"}]

    async def days(value: Any) -> Any:
        if not isinstance(value.get("days"), int):
            raise SchemaMismatch([SchemaIssue(message="expected number", path=("days",))])
        return value

    coerced = run(
        acollect_text(
            aiterate(Echo(start(0), delta(0, '{"days": "3"}'), done()).chunks()),
            provider=Echo(start(0), delta(0, '{"days": "3"}'), done()),
            tools={"get_weather": days},
            coerce=True,
        )
    )
    assert to_wire(coerced.tool_calls)[0]["args"] == {"days": 3}

    with pytest.raises(LlmmendError, match="use acollect_text") as caught:
        collect_text(echo.chunks(), provider=echo, tools={"get_weather": _lookup})
    assert caught.value.code == "async_schema"
    with pytest.raises(LlmmendError, match="use astream_tool_calls"):
        list(stream_tool_calls(echo.chunks(), provider=echo, tools={"get_weather": _lookup}))


def test_a_model_error_that_is_not_a_rejection_propagates() -> None:
    def broken(value: Any) -> Any:
        raise KeyError("bug")

    with pytest.raises(KeyError):
        collect_text(
            Echo(start(0), delta(0, "{}"), done()).chunks(),
            provider=Echo(start(0), delta(0, "{}"), done()),
            tools={"get_weather": broken},
        )

    def other_error(value: Any) -> Any:
        raise LlmmendError("max_depth", "not async")

    echo = Echo(start(0), delta(0, "{}"), done())
    with pytest.raises(LlmmendError, match="not async"):
        collect_text(echo.chunks(), provider=echo, tools={"get_weather": other_error})


def test_usage_and_response_id() -> None:
    echo = Echo(
        TextEvent(index=0, text="a"),
        UsageEvent(input_tokens=3),
        UsageEvent(input_tokens=3, output_tokens=2),
        DoneEvent(stop_reason="end", response_id="r1"),
    )
    result = both(echo)
    assert result.usage == LlmUsage(input_tokens=3, output_tokens=2)
    assert (result.text, result.response_id) == ("a", "r1")


# stream_json


def _anthropic(*texts: str, stop: bool = True) -> list[bytes]:
    chunks = [
        sse({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": t}})
        for t in texts
    ]
    if stop:
        chunks.append(
            sse(
                {"type": "message_delta", "delta": {"stop_reason": "end_turn"}},
                {"type": "message_stop"},
            )
        )
    return chunks


def json_both(chunks: list[bytes], **options: Any) -> list[Any]:
    items = list(stream_json(chunks, provider="anthropic", **options))
    assert alist(astream_json(aiterate(chunks), provider="anthropic", **options)) == items
    return items


def test_stream_json_yields_changed_partials_then_the_result() -> None:
    items = json_both(_anthropic('Sure: {"a": [1', ", 2", "", " ", '], "b": tr', "ue}", " done"))
    # A number may go on in the next piece, so `[1` shows `[]` until the comma.
    assert [to_wire(i) for i in items[:-1]] == [
        {"done": False, "partial": {"a": []}, "complete": False},
        {"done": False, "partial": {"a": [1]}, "complete": False},
        {"done": False, "partial": {"a": [1, 2]}, "complete": False},
        {"done": False, "partial": {"a": [1, 2], "b": True}, "complete": True},
    ]
    last = items[-1]
    assert isinstance(last, StreamJsonDone)
    assert same(
        to_wire(last),
        {
            "done": True,
            "partial": {"a": [1, 2], "b": True},
            "complete": True,
            "result": {
                "ok": True,
                "value": {"a": [1, 2], "b": True},
                "repaired": False,
                "issues": [{"code": "stripped_wrapper", "detail": "text before, text after"}],
                "raw": '{"a": [1, 2 ], "b": true}',
            },
            "text": 'Sure: {"a": [1, 2 ], "b": true} done',
            "stopReason": "end",
            "rawStopReason": "end_turn",
        },
    )


def test_stream_json_without_json_usage_and_errors() -> None:
    [last] = json_both(_anthropic("no json here"))
    assert isinstance(last, StreamJsonDone)
    assert last.partial is None
    assert to_wire(last.result) == {"ok": False, "error": "not_found", "issues": []}

    chunks = [
        sse(
            {"type": "message_start", "message": {"usage": {"input_tokens": 3, "output_tokens": 1}}}
        ),
        *_anthropic("[1, 2", stop=False),
        sse({"type": "error", "error": {"message": "Overloaded"}}),
    ]
    items = json_both(chunks)
    last = items[-1]
    assert isinstance(last, StreamJsonDone)
    assert (last.stop_reason, last.error) == ("error", "Overloaded")
    assert last.usage == LlmUsage(input_tokens=3, output_tokens=1)
    # Cut off by the error, completed by Repair as `extract_json` would.
    assert to_wire(last.result)["value"] == [1, 2]


def test_stream_json_options_and_models() -> None:
    chunks = _anthropic('{"x": 1} then [1] and {"y": 22}')
    assert [to_wire(i.partial) for i in json_both(chunks, pick="first")][-1] == {"x": 1}
    assert [to_wire(i.partial) for i in json_both(chunks, expect="array")][-1] == [1]

    def model(value: Any) -> int:
        return int(value["y"])

    last = json_both(chunks, model=model)[-1]
    assert isinstance(last, StreamJsonDone)
    assert last.result.ok is True
    assert last.result.value == 22

    async def amodel(value: Any) -> int:
        return int(value["y"]) * 2

    items = alist(astream_json(aiterate(chunks), provider="anthropic", model=amodel))
    last = items[-1]
    assert isinstance(last, StreamJsonDone)
    assert last.result.ok is True
    assert last.result.value == 44
    with pytest.raises(LlmmendError, match="use astream_json") as caught:
        list(stream_json(chunks, provider="anthropic", model=amodel))
    assert caught.value.code == "async_schema"

    def broken(value: Any) -> Any:
        raise LlmmendError("max_depth", "other")

    with pytest.raises(LlmmendError, match="other"):
        list(stream_json(chunks, provider="anthropic", model=broken))


def test_same_json() -> None:
    from llmmend.sse._stream_json import _same_json

    shared = [1, {"a": 2}]
    assert _same_json(shared, shared)
    assert _same_json({"a": [1, 2.0, None, "x"]}, {"a": [1, 2, None, "x"]})
    for a, b in [
        ({"a": 1}, {"b": 1}),
        ({"a": 1}, {"a": 1, "b": 2}),
        ({"a": 1}, [1]),
        ([1], {"a": 1}),
        ([1], [1, 2]),
        ([True], [1]),
        ([1], [True]),
        ([1], [[1]]),
        (["x"], ["y"]),
        ({"a": {}}, {"a": 0}),
    ]:
        assert not _same_json(a, b), (a, b)


# stream_tool_calls


def tool_items(echo: Echo, **options: Any) -> list[Any]:
    items = list(stream_tool_calls(echo.chunks(), provider=echo, **options))
    assert alist(astream_tool_calls(aiterate(echo.chunks()), provider=echo, **options)) == items
    return items


def test_stream_tool_calls_yields_text_partials_and_the_result() -> None:
    echo = Echo(
        TextEvent(index=0, text="Let me check."),
        start(1),
        delta(1, '{"ci'),
        delta(1, 'ty": "Pa'),
        delta(1, ""),
        delta(1, 'ris"}'),
        start(2, "sql", custom=True),
        delta(2, "SELECT"),
        delta(2, " 1"),
        start(3, "rm_rf"),
        delta(3, "{}"),
        delta(9, "{}"),
        UsageEvent(output_tokens=7),
        DoneEvent(stop_reason="tool_use", response_id="r"),
    )
    items = tool_items(echo, tools={"get_weather": None, "sql": None})
    assert [to_wire(i) for i in items[:-1]] == [
        {"done": False, "type": "text", "text": "Let me check."},
        {
            "done": False,
            "type": "tool_call",
            "index": 1,
            "id": "call_1",
            "name": "get_weather",
            "partial": {},
        },
        {
            "done": False,
            "type": "tool_call",
            "index": 1,
            "id": "call_1",
            "name": "get_weather",
            "partial": {"city": "Pa"},
        },
        {
            "done": False,
            "type": "tool_call",
            "index": 1,
            "id": "call_1",
            "name": "get_weather",
            "partial": {"city": "Paris"},
        },
        {
            "done": False,
            "type": "tool_call",
            "index": 2,
            "id": "call_2",
            "name": "sql",
            "custom": True,
            "partial": "SELECT",
        },
        {
            "done": False,
            "type": "tool_call",
            "index": 2,
            "id": "call_2",
            "name": "sql",
            "custom": True,
            "partial": "SELECT 1",
        },
    ]
    assert isinstance(items[0], ToolCallTextItem)
    assert isinstance(items[1], ToolCallPartialItem)
    last = items[-1]
    assert isinstance(last, ToolCallsDone)
    assert isinstance(last, CollectedText)
    wire = to_wire(last)
    assert wire["done"] is True
    assert (wire["text"], wire["stopReason"], wire["responseId"], wire["usage"]) == (
        "Let me check.",
        "tool_use",
        "r",
        {"outputTokens": 7},
    )
    assert [c["ok"] for c in wire["toolCalls"]] == [True, True, False]


def test_stream_tool_calls_skips_unparseable_partials() -> None:
    items = tool_items(Echo(start(0), delta(0, '{"a": }'), delta(0, " 1}"), done()))
    assert len(items) == 1
    final = items[-1]
    assert isinstance(final, ToolCallsDone)
    assert isinstance(final.tool_calls[0], ToolCallFailed)


def test_an_error_event_ends_the_stream() -> None:
    echo = Echo(
        TextEvent(index=0, text="a"),
        ErrorEvent(message="boom", raw={}),
        TextEvent(index=0, text="never"),
    )
    result = both(echo)
    assert (result.text, result.stop_reason) == ("a", "error")


def test_stream_json_ignores_everything_but_text() -> None:
    from llmmend.sse import ReasoningEvent

    echo = Echo(
        ReasoningEvent(index=0, text="[9]"),
        TextEvent(index=1, text="[1]"),
        DoneEvent(stop_reason="end"),
    )
    items = list(stream_json(echo.chunks(), provider=echo))
    assert [to_wire(i)["partial"] for i in items] == [[1], [1]]
