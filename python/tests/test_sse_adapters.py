"""The Provider adapters on hand-written payloads (ported from test/sse/<provider>.test.ts).

Expectations are in the TypeScript JSON shape (`to_wire`), so they read as the TypeScript tests.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from sse_support import sse

from llmmend.sse import LlmmendError, SSEEvent, stream_llm, to_wire
from llmmend.sse.providers import PROVIDERS, resolve
from llmmend.sse.providers._shared import parse_object, stringify, truthy


def mapping(provider: str, *payloads: Any, event: str = "message") -> list[Any]:
    """Feed raw payloads (a str as is) to a fresh adapter; the events in wire form."""
    mapper = PROVIDERS[provider].create()
    out: list[Any] = []
    for p in payloads:
        data = p if isinstance(p, str) else json.dumps(p)
        out.extend(mapper(SSEEvent(event=event, data=data)))
    wire: list[Any] = to_wire(out)
    return wire


def types(events: list[Any]) -> list[str]:
    return [e["type"] for e in events]


# Anthropic


@pytest.mark.parametrize(
    ("raw", "stop"),
    [
        ("end_turn", "end"),
        ("max_tokens", "max_tokens"),
        ("model_context_window_exceeded", "max_tokens"),
        ("tool_use", "tool_use"),
        ("stop_sequence", "stop_sequence"),
        ("refusal", "refused"),
        ("pause_turn", "paused"),
        ("something_new", "unknown"),
    ],
)
def test_anthropic_stop_reasons(raw: str, stop: str) -> None:
    events = mapping(
        "anthropic",
        {"type": "message_delta", "delta": {"stop_reason": raw}},
        {"type": "message_stop"},
    )
    assert events[-1] == {"type": "done", "stopReason": stop, "rawStopReason": raw}


def test_anthropic_without_message_delta_ends_unknown() -> None:
    assert mapping("anthropic", {"type": "message_stop"}) == [
        {"type": "done", "stopReason": "unknown"}
    ]


def test_anthropic_drops_housekeeping_and_empty_deltas() -> None:
    assert (
        mapping(
            "anthropic",
            {"type": "ping"},
            {"type": "content_block_stop", "index": 0},
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            },
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": ""},
            },
            {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": ""}},
            {"type": "content_block_delta", "delta": {"type": "signature_delta", "signature": ""}},
            {"type": "message_start", "message": {}},
            {"type": "message_delta", "delta": {}},
        )
        == []
    )


def test_anthropic_text_and_thinking_in_content_block_start() -> None:
    assert mapping(
        "anthropic",
        {
            "type": "content_block_start",
            "index": 0,
            "content_block": {"type": "thinking", "thinking": "Hm", "signature": "sig"},
        },
        {
            "type": "content_block_start",
            "index": 1,
            "content_block": {"type": "text", "text": "Hi"},
        },
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "thinking_delta", "thinking": "x"},
        },
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "signature_delta", "signature": "s"},
        },
    ) == [
        {"type": "reasoning", "index": 0, "text": "Hm"},
        {"type": "reasoning_signature", "index": 0, "signature": "sig"},
        {"type": "text", "index": 1, "text": "Hi"},
        {"type": "reasoning", "index": 0, "text": "x"},
        {"type": "reasoning_signature", "index": 0, "signature": "s"},
    ]


def test_anthropic_fills_missing_fields() -> None:
    assert mapping(
        "anthropic",
        {"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use"}},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "redacted_thinking"}},
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "input_json_delta", "partial_json": ""},
        },
    ) == [
        {"type": "tool_call_start", "index": 0, "id": "", "name": ""},
        {"type": "reasoning", "index": 1, "text": "", "redacted": ""},
    ]


def test_anthropic_unknown_events_are_other() -> None:
    payloads = [
        {"type": "brand_new_event"},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "server_tool_use"}},
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "input_json_delta", "partial_json": "{}"},
        },
        {"type": "content_block_delta", "index": 1, "delta": {"type": "citations_delta"}},
        {"type": "content_block_start"},
        {"type": "content_block_delta"},
        "not json",
        "null",
        "42",
        "NaN",
        '{"a": Infinity}',
    ]
    events = mapping("anthropic", *payloads)
    assert types(events) == ["other"] * len(payloads)
    assert events[6]["raw"] == {"event": "message", "data": "not json"}


def test_anthropic_error_placeholder_and_default_index() -> None:
    assert mapping("anthropic", {"type": "error", "error": {"type": "api_error"}}) == [
        {
            "type": "error",
            "message": "Provider error",
            "raw": {"type": "error", "error": {"type": "api_error"}},
        }
    ]
    assert mapping(
        "anthropic", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "x"}}
    ) == [{"type": "text", "index": 0, "text": "x"}]


def test_anthropic_usage_keeps_counts_missing_from_later_events() -> None:
    assert mapping(
        "anthropic",
        {
            "type": "message_start",
            "message": {"id": "m", "usage": {"input_tokens": 3, "output_tokens": 1}},
        },
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn"},
            "usage": {"output_tokens": 9, "input_tokens": None},
        },
        {"type": "message_stop"},
    ) == [
        {"type": "usage", "inputTokens": 3, "outputTokens": 1},
        {"type": "usage", "inputTokens": 3, "outputTokens": 9},
        {"type": "done", "stopReason": "end", "rawStopReason": "end_turn", "responseId": "m"},
    ]


def test_anthropic_keeps_separate_state_per_stream() -> None:
    a, b = PROVIDERS["anthropic"].create(), PROVIDERS["anthropic"].create()
    start = {
        "type": "content_block_start",
        "index": 0,
        "content_block": {"type": "tool_use", "id": "t", "name": "f"},
    }
    delta = {
        "type": "content_block_delta",
        "index": 0,
        "delta": {"type": "input_json_delta", "partial_json": "{"},
    }
    a(SSEEvent(event="message", data=json.dumps(start)))
    assert a(SSEEvent(event="message", data=json.dumps(delta)))[0].type == "tool_call_delta"
    assert b(SSEEvent(event="message", data=json.dumps(delta)))[0].type == "other"


# OpenAI Chat Completions


def chunk(delta: Any, finish: str | None = None) -> dict[str, Any]:
    return {"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}


@pytest.mark.parametrize(
    ("raw", "stop"),
    [
        ("stop", "end"),
        ("length", "max_tokens"),
        ("tool_calls", "tool_use"),
        ("function_call", "tool_use"),
        ("content_filter", "refused"),
        ("something_new", "unknown"),
    ],
)
def test_openai_finish_reasons(raw: str, stop: str) -> None:
    assert mapping("openai", chunk({}, raw), "[DONE]") == [
        {"type": "done", "stopReason": stop, "rawStopReason": raw}
    ]


def test_openai_first_choice_and_block_order() -> None:
    assert mapping("openai", "[DONE]") == [{"type": "done", "stopReason": "unknown"}]
    assert mapping(
        "openai",
        {
            "choices": [
                {"index": 0, "delta": {"content": "a"}},
                {"index": 1, "delta": {"content": "b"}},
            ]
        },
    ) == [{"type": "text", "index": 0, "text": "a"}]
    assert mapping(
        "openai",
        chunk({"content": "Let me check."}),
        chunk(
            {"tool_calls": [{"index": 0, "id": "a", "function": {"name": "f", "arguments": "{"}}]}
        ),
        chunk({"tool_calls": [{"index": 0, "function": {"arguments": "}"}}]}),
        chunk({"content": " Done."}),
    ) == [
        {"type": "text", "index": 0, "text": "Let me check."},
        {"type": "tool_call_start", "index": 1, "id": "a", "name": "f"},
        {"type": "tool_call_delta", "index": 1, "argsDelta": "{"},
        {"type": "tool_call_delta", "index": 1, "argsDelta": "}"},
        {"type": "text", "index": 0, "text": " Done."},
    ]


def test_openai_incomplete_tool_calls_and_empty_deltas() -> None:
    assert mapping("openai", chunk({"tool_calls": [{}, {"function": {}}]})) == [
        {"type": "tool_call_start", "index": 0, "id": "", "name": ""},
        {"type": "tool_call_start", "index": 1, "id": "", "name": ""},
    ]
    assert (
        mapping(
            "openai",
            chunk({"role": "assistant", "content": "", "reasoning": None, "reasoning_content": ""}),
            chunk({"content": None, "tool_calls": None}),
            {"choices": [{"index": 0}]},
            {"choices": []},
            {"choices": [], "usage": None},
        )
        == []
    )


def test_openai_usage_errors_and_other() -> None:
    assert mapping("openai", {"choices": [], "usage": {}}) == [{"type": "usage"}]
    assert mapping(
        "openai",
        {
            "choices": [],
            "usage": {
                "prompt_tokens": 5,
                "prompt_tokens_details": None,
                "completion_tokens_details": None,
            },
        },
    ) == [{"type": "usage", "inputTokens": 5}]
    assert types(mapping("openai", "not json", "42", {"object": "something.else"})) == ["other"] * 3
    assert mapping("openai", {"error": {}}) == [
        {"type": "error", "message": "Provider error", "raw": {"error": {}}}
    ]


def test_openai_refusal_and_reasoning() -> None:
    assert mapping(
        "openai",
        chunk({"reasoning": "hm"}),
        chunk({"refusal": "I can't"}),
        chunk({"refusal": " help."}, "stop"),
        "[DONE]",
    ) == [
        {"type": "reasoning", "index": 0, "text": "hm"},
        {"type": "text", "index": 1, "text": "I can't"},
        {"type": "text", "index": 1, "text": " help."},
        {"type": "done", "stopReason": "refused", "rawStopReason": "stop"},
    ]


# OpenAI Responses


@pytest.mark.parametrize(
    ("reason", "stop"),
    [
        ("max_output_tokens", "max_tokens"),
        ("content_filter", "refused"),
        ("something_new", "unknown"),
    ],
)
def test_responses_incomplete_reasons(reason: str, stop: str) -> None:
    assert mapping(
        "openai-responses",
        {"type": "response.incomplete", "response": {"incomplete_details": {"reason": reason}}},
    ) == [{"type": "done", "stopReason": stop, "rawStopReason": reason}]


def test_responses_mapping() -> None:
    assert mapping("openai-responses", {"type": "response.incomplete", "response": {}}) == [
        {"type": "done", "stopReason": "unknown", "rawStopReason": "incomplete"}
    ]
    assert mapping(
        "openai-responses",
        {"type": "response.reasoning_text.delta", "output_index": 2, "delta": "hm"},
    ) == [{"type": "reasoning", "index": 2, "text": "hm"}]
    assert (
        mapping(
            "openai-responses",
            {"type": "response.created"},
            {"type": "response.output_text.done", "text": "x"},
            {"type": "response.output_text.delta", "delta": ""},
            {"type": "response.reasoning_summary_text.delta", "delta": ""},
            {"type": "response.refusal.delta", "delta": ""},
            {"type": "response.output_item.added", "item": {"type": "message"}},
            {"type": "response.output_item.done", "item": {"type": "reasoning"}},
        )
        == []
    )
    assert types(
        mapping(
            "openai-responses", {"type": "response.function_call_arguments.delta", "delta": "{"}
        )
    ) == ["other"]
    assert mapping(
        "openai-responses",
        {"type": "response.output_item.added", "item": {"type": "function_call"}},
        {"type": "response.function_call_arguments.delta", "delta": ""},
        {"type": "response.output_item.done", "output_index": 0, "item": {"type": "function_call"}},
    ) == [{"type": "tool_call_start", "index": 0, "id": "", "name": ""}]


def test_responses_usage_event_names_errors_and_other() -> None:
    completed = {"type": "response.completed", "response": {}}
    assert mapping("openai-responses", {**completed, "response": {"usage": {}}}) == [
        {"type": "usage"},
        {"type": "done", "stopReason": "end", "rawStopReason": "completed"},
    ]
    assert mapping("openai-responses", completed) == [
        {"type": "done", "stopReason": "end", "rawStopReason": "completed"}
    ]
    assert mapping("openai-responses", '{"delta":"x"}', event="response.output_text.delta") == [
        {"type": "text", "index": 0, "text": "x"}
    ]
    assert [
        e["message"]
        for e in mapping("openai-responses", {"type": "error"}, {"type": "response.failed"})
    ] == [
        "Provider error",
        "Provider error",
    ]
    assert (
        types(
            mapping(
                "openai-responses",
                "nope",
                {"type": "response.something_new"},
                {"type": 5},
                {"type": "response.output_item.added", "item": {"type": "web_search_call"}},
                {"type": "response.output_item.done", "item": {"type": "web_search_call"}},
            )
        )
        == ["other"] * 5
    )


def test_responses_summary_parts_and_signatures() -> None:
    assert mapping(
        "openai-responses",
        {
            "type": "response.reasoning_summary_text.delta",
            "output_index": 0,
            "summary_index": 0,
            "delta": "a",
        },
        {
            "type": "response.reasoning_summary_text.delta",
            "output_index": 0,
            "summary_index": 0,
            "delta": "b",
        },
        {
            "type": "response.reasoning_summary_text.delta",
            "output_index": 0,
            "summary_index": 1,
            "delta": "c",
        },
        {
            "type": "response.output_item.done",
            "output_index": 0,
            "item": {"type": "reasoning", "id": "rs", "encrypted_content": "enc"},
        },
        {
            "type": "response.output_item.done",
            "output_index": 1,
            "item": {"type": "reasoning", "encrypted_content": "e2"},
        },
    ) == [
        {"type": "reasoning", "index": 0, "text": "a"},
        {"type": "reasoning", "index": 0, "text": "b"},
        {"type": "reasoning", "index": 0, "text": "\n\nc"},
        {"type": "reasoning_signature", "index": 0, "signature": "enc", "itemId": "rs"},
        {"type": "reasoning_signature", "index": 1, "signature": "e2"},
    ]


def test_responses_custom_tool_and_refusal() -> None:
    assert mapping(
        "openai-responses",
        {
            "type": "response.output_item.added",
            "output_index": 0,
            "item": {"type": "custom_tool_call", "call_id": "c", "name": "sql", "id": "ctc"},
        },
        {"type": "response.custom_tool_call_input.delta", "output_index": 0, "delta": "SELECT"},
        {"type": "response.completed", "response": {"id": "resp_1"}},
    ) == [
        {
            "type": "tool_call_start",
            "index": 0,
            "id": "c",
            "name": "sql",
            "custom": True,
            "itemId": "ctc",
        },
        {"type": "tool_call_delta", "index": 0, "argsDelta": "SELECT"},
        {
            "type": "done",
            "stopReason": "tool_use",
            "rawStopReason": "completed",
            "responseId": "resp_1",
        },
    ]
    assert mapping(
        "openai-responses",
        {"type": "response.refusal.delta", "delta": "No."},
        {"type": "response.completed", "response": {}},
    ) == [
        {"type": "text", "index": 0, "text": "No."},
        {"type": "done", "stopReason": "refused", "rawStopReason": "completed"},
    ]


# Gemini


def gchunk(parts: list[Any], finish: str | None = None) -> dict[str, Any]:
    candidate: dict[str, Any] = {"content": {"parts": parts}}
    if finish:
        candidate["finishReason"] = finish
    return {"candidates": [candidate]}


@pytest.mark.parametrize(
    ("raw", "stop"),
    [
        ("STOP", "end"),
        ("MAX_TOKENS", "max_tokens"),
        ("CONTINUATION", "paused"),
        ("RECITATION", "refused"),
        ("PUP_LIMITED_DISABLED", "refused"),
        ("MALFORMED_FUNCTION_CALL", "error"),
        ("MISSING_THOUGHT_SIGNATURE", "error"),
        ("OTHER", "unknown"),
        ("SOMETHING_NEW", "unknown"),
    ],
)
def test_gemini_finish_reasons(raw: str, stop: str) -> None:
    assert mapping("gemini", gchunk([{"text": "x"}], raw))[-1] == {
        "type": "done",
        "stopReason": stop,
        "rawStopReason": raw,
    }


def test_gemini_blocks_follow_the_kind_of_part() -> None:
    events = mapping(
        "gemini",
        gchunk([{"text": "a", "thought": True}, {"text": "b", "thought": True}]),
        gchunk([{"text": "c"}]),
        gchunk(
            [{"text": "d"}, {"functionCall": {"name": "f", "args": {"x": 1.5, "y": [1.0, 1e21]}}}]
        ),
        gchunk([{"text": "e", "thought": True}, {"text": "f"}], "STOP"),
    )
    assert [e.get("index", -1) for e in events if e["type"] != "done"] == [0, 0, 1, 1, 2, 2, 3, 4]
    assert events[5]["argsDelta"] == '{"x":1.5,"y":[1,1e+21]}'
    assert events[-1]["stopReason"] == "tool_use"


def test_gemini_signatures_empty_parts_and_unknown_parts() -> None:
    assert mapping(
        "gemini", gchunk([{"text": "hi"}]), gchunk([{"text": "", "thoughtSignature": "s"}])
    ) == [
        {"type": "text", "index": 0, "text": "hi"},
        {"type": "reasoning_signature", "index": 0, "signature": "s"},
    ]
    assert mapping(
        "gemini",
        gchunk([{"text": "hm", "thought": True}]),
        gchunk([{"text": "", "thoughtSignature": "s"}]),
    ) == [
        {"type": "reasoning", "index": 0, "text": "hm"},
        {"type": "reasoning_signature", "index": 1, "signature": "s"},
    ]
    assert mapping("gemini", gchunk([{"text": ""}]), gchunk([{"text": "x"}])) == [
        {"type": "text", "index": 0, "text": "x"}
    ]
    assert mapping("gemini", gchunk([{"functionCall": {}}])) == [
        {"type": "tool_call_start", "index": 0, "id": "", "name": ""},
        {"type": "tool_call_delta", "index": 0, "argsDelta": "{}"},
    ]
    assert types(mapping("gemini", gchunk([{"text": "x"}, {"executableCode": {"code": "1"}}]))) == [
        "text",
        "other",
    ]
    assert mapping("gemini", gchunk([{"thoughtSignature": "only"}])) == [
        {"type": "reasoning_signature", "index": 0, "signature": "only"}
    ]


def test_gemini_candidates_usage_errors_and_blocked_prompts() -> None:
    assert mapping(
        "gemini",
        {
            "candidates": [
                {"content": {"parts": [{"text": "a"}]}},
                {"content": {"parts": [{"text": "b"}]}},
            ]
        },
    ) == [{"type": "text", "index": 0, "text": "a"}]
    assert mapping("gemini", {"usageMetadata": {}}) == [{"type": "usage"}]
    assert mapping("gemini", {"usageMetadata": {"thoughtsTokenCount": 4}}) == [
        {"type": "usage", "outputTokens": 4, "reasoningTokens": 4}
    ]
    assert types(mapping("gemini", "not json", "42", {"modelVersion": "x"})) == ["other"] * 3
    assert mapping("gemini", {"error": {}}) == [
        {"type": "error", "message": "Provider error", "raw": {"error": {}}}
    ]
    assert mapping("gemini", {"promptFeedback": {"blockReason": "SAFETY"}, "responseId": "r"}) == [
        {"type": "done", "stopReason": "refused", "rawStopReason": "SAFETY", "responseId": "r"}
    ]
    assert mapping("gemini", {"promptFeedback": {}}) == []


# auto


def test_auto_replays_undecided_events() -> None:
    events = to_wire(
        list(
            stream_llm(
                [
                    b'event: ping\ndata: {"type": "ping"}\n\ndata: not json\n\n',
                    sse(
                        {
                            "type": "message_start",
                            "message": {"usage": {"input_tokens": 3, "output_tokens": 1}},
                        },
                        {
                            "type": "content_block_delta",
                            "index": 0,
                            "delta": {"type": "text_delta", "text": "Hi"},
                        },
                        {"type": "message_delta", "delta": {"stop_reason": "end_turn"}},
                        {"type": "message_stop"},
                    ),
                ]
            )
        )
    )
    assert events == [
        {"type": "other", "raw": {"event": "message", "data": "not json"}},
        {"type": "usage", "inputTokens": 3, "outputTokens": 1},
        {"type": "text", "index": 0, "text": "Hi"},
        {"type": "done", "stopReason": "end", "rawStopReason": "end_turn"},
    ]


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}},
        {"error": {"message": "Overloaded", "code": 503}},
        {"type": "error", "code": "server_error", "message": "Overloaded"},
    ],
    ids=["anthropic", "openai-or-gemini", "openai-responses"],
)
def test_auto_reports_an_error_before_the_answer(payload: dict[str, Any]) -> None:
    assert to_wire(list(stream_llm([sse(payload)]))) == [
        {"type": "error", "message": "Overloaded", "raw": payload},
        {"type": "done", "stopReason": "error"},
    ]
    assert to_wire(list(stream_llm([sse({"error": {}})])))[0]["message"] == "Provider error"


def test_auto_detects_each_shape() -> None:
    assert types(mapping("auto", {"type": "response.output_text.delta", "delta": "x"})) == ["text"]
    assert types(mapping("auto", {"choices": [{"delta": {"content": "x"}}]})) == ["text"]
    assert types(mapping("auto", {"promptFeedback": {"blockReason": "SAFETY"}})) == ["done"]
    assert mapping("auto", {"type": 7}, "[1]") == []


def test_auto_gives_up_after_20_undecided_events() -> None:
    pings = ['{"type": "ping"}'] * 20
    with pytest.raises(LlmmendError) as caught:
        list(stream_llm([sse(*pings)]))
    assert caught.value.code == "unknown_provider"
    assert to_wire(list(stream_llm([sse(*pings[1:])]))) == [
        {"type": "done", "stopReason": "unknown"}
    ]


# Provider resolution and the JavaScript readers


def test_resolve() -> None:
    assert resolve("gemini") is PROVIDERS["gemini"]
    with pytest.raises(LlmmendError, match="Unknown provider: nope") as caught:
        stream_llm([], provider="nope")  # type: ignore[arg-type]
    assert caught.value.code == "unknown_provider"
    with pytest.raises(TypeError, match="provider must be"):
        stream_llm([], provider=42)  # type: ignore[arg-type]


def test_javascript_readers() -> None:
    assert parse_object("[1, 2]") == {}
    assert parse_object('"x"') is None
    assert parse_object("[" * 100_000) is None
    values: list[Any] = [None, False, 0, 0.0, float("nan"), "", {}, [], "0", 1, True]
    assert [truthy(v) for v in values] == [
        *[False] * 6,
        True,
        True,
        True,
        True,
        True,
    ]
    assert stringify({"a": [None, True, False, "é\ud800", 2**60, float("inf"), 0.1]}) == (
        '{"a":[null,true,false,"é\\ud800",1152921504606847000,null,0.1]}'
    )
    assert stringify(object()) == "null"
    assert stringify((1, 2)) == "[1,2]"
