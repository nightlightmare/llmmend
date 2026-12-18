"""The shared SSE cases of test/fixtures/cases/sse.json (ADR 0005), through both twins."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from fixtures import Case, check, load, params
from sse_support import aiterate, alist

from llmmend.sse import SSEEvent, SSEMessage, aparse_sse, encode_sse, parse_sse
from llmmend.sse._decoder import LineDecoder


def decode_lines(chunks: list[bytes | str]) -> list[str]:
    decoder = LineDecoder()
    return [line for chunk in chunks for line in decoder.push(chunk)]


def encode_sse_message(message: dict[str, Any]) -> str:
    return encode_sse(SSEMessage(**message)).decode()


SYNC = SimpleNamespace(
    parse_sse=lambda chunks: list(parse_sse(chunks)),
    decode_lines=decode_lines,
    encode_sse=lambda value: encode_sse(value).decode(),
    encode_sse_message=encode_sse_message,
)


def _aparse(chunks: list[bytes | str]) -> list[SSEEvent]:
    return alist(aparse_sse(aiterate(chunks)))


ASYNC = SimpleNamespace(**{**vars(SYNC), "parse_sse": _aparse})


@params(load("sse"))
def test_sync(case: Case) -> None:
    check(SYNC, case)


@params([c for c in load("sse") if c["call"] == "parseSSE"])
def test_async(case: Case) -> None:
    check(ASYNC, case)
