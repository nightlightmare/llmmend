"""Linear scaling of the streaming functions (design Q76), as test/sse/stream-json.perf.test.ts.

`stream_json` with one-character text events must cost about one event's length per event;
`parse_sse` must not rescan a long line or long data for every chunk.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence

import pytest
from test_perf import expect_linear

from llmmend.sse import LlmEvent, SSEEvent, TextEvent, parse_sse, stream_json

pytestmark = pytest.mark.perf


class OneCharacter:
    """An adapter whose every event is one character of text: no JSON payloads to decode."""

    name = "one-character"

    def create(self) -> Callable[[SSEEvent], Sequence[LlmEvent]]:
        return lambda event: [TextEvent(index=0, text=event.data)]


def _events(text: str) -> list[str]:
    return [f"data:{ch}\n\n" for ch in text]


def _record(k: int, body: str) -> str:
    return json.dumps({"id": k, "title": f"Item {k}", "tags": ["a", "b"], "body": body})


REPLIES = {
    "one long string": lambda n: json.dumps({"content": "word " * (n // 5)}),
    "a few long records": lambda n: (
        "[" + ", ".join(_record(k, "word " * 180) for k in range(n // 1000)) + "]"
    ),
}


@pytest.mark.parametrize("make", REPLIES.values(), ids=REPLIES.keys())
def test_stream_json_scales_linearly_with_one_character_events(
    make: Callable[[int], str],
) -> None:
    def run(text: str) -> object:
        *_, last = stream_json(_events(text), provider=OneCharacter())
        assert last.done is True
        assert last.result.ok is True
        return last

    expect_linear(make, run, size=10_000)


PARSE = {
    "one long line in small chunks": lambda n: "data: " + "x" * n + "\n\n",
    "many data lines": lambda n: "data: x\n" * (n // 8) + "\n",
    "many events": lambda n: "data: x\n\n" * (n // 9),
    "CR line ends": lambda n: "data: x\r\r" * (n // 9),
}


@pytest.mark.parametrize("make", PARSE.values(), ids=PARSE.keys())
def test_parse_sse_scales_linearly(make: Callable[[int], str]) -> None:
    def run(text: str) -> object:
        chunks = [text[i : i + 7] for i in range(0, len(text), 7)]
        return sum(1 for _ in parse_sse(chunks))

    expect_linear(make, run, size=50_000)
