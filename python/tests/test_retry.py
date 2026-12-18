"""`llmmend.retry`: error fixtures, shared cases, and errors shaped like the SDKs' and clients'.

The fake exceptions below copy the class names, bases and attributes of the real ones (versions
of 2026-12); llmmend imports none of them.
"""

from __future__ import annotations

import asyncio
import json
import urllib.error
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import format_datetime
from types import SimpleNamespace
from typing import Any

import pytest
from fixtures import FIXTURES, SSE, Case, check, load, params
from hypothesis import given
from hypothesis import strategies as st

import llmmend.retry
from llmmend import LlmmendHttpError, to_wire
from llmmend.retry import ErrorClass, classify_error
from llmmend.sse import ErrorEvent, stream_llm

RETRYABLE = {"rate_limit", "overloaded", "server", "timeout", "network"}

# --- the recorded error responses and the shared cases ---------------------------------------

EXPECTED: dict[str, str] = json.loads((FIXTURES / "errors" / "expected.json").read_text("utf-8"))


def _recorded() -> dict[str, dict[str, Any]]:
    return {
        f"{path.parent.name}/{path.stem}": json.loads(path.read_text("utf-8"))
        for path in sorted((FIXTURES / "errors").glob("*/*.json"))
        if not path.name.endswith(".meta.json")
    }


RECORDED = _recorded()


def _http(fixture: str) -> ErrorClass:
    r = RECORDED[fixture]
    return classify_error(LlmmendHttpError(r["status"], r["headers"], r["body"]))


def test_every_fixture_has_an_expected_kind() -> None:
    assert sorted(RECORDED) == sorted(EXPECTED)


@pytest.mark.parametrize("fixture", sorted(RECORDED))
def test_recorded_error_responses(fixture: str) -> None:
    c = _http(fixture)
    assert c.kind == EXPECTED[fixture]
    assert c.status == RECORDED[fixture]["status"]
    assert c.retryable == (c.kind in RETRYABLE)
    # The Provider's message, never the bare "HTTP 429".
    assert not c.message.startswith("HTTP ")


def test_recorded_hints_are_seconds() -> None:
    assert _http("openai/rate-limit").retry_after == 1.5
    assert _http("anthropic/rate-limit").retry_after == 20
    assert _http("gemini/rate-limit").retry_after == 8
    assert _http("anthropic/overloaded").retry_after is None


@params(load("retry"))
def test_shared_cases(case: Case) -> None:
    check(llmmend.retry, case)


@pytest.mark.parametrize(
    ("fixture", "provider", "kind"),
    [
        ("anthropic/overloaded-mid-stream", "anthropic", "overloaded"),
        ("gemini/error-mid-stream", "gemini", "overloaded"),
        ("openai/error-mid-stream", "openai", "server"),
    ],
)
def test_error_events_from_the_sse_fixtures(fixture: str, provider: Any, kind: str) -> None:
    data = (SSE / f"{fixture}.sse").read_bytes()
    event = next(e for e in stream_llm([data], provider=provider) if e.type == "error")
    assert isinstance(event, ErrorEvent)
    c = classify_error(event)
    assert (c.kind, c.retryable, c.message, c.status) == (kind, True, event.message, None)


# --- retry-after -------------------------------------------------------------------------------


def test_retry_after_as_an_http_date() -> None:
    at = format_datetime(datetime.now(UTC) + timedelta(seconds=30), usegmt=True)
    c = classify_error(LlmmendHttpError(503, {"retry-after": at}, ""))
    assert c.retry_after is not None
    assert 25 < c.retry_after <= 30


def test_retry_after_in_the_past_or_unreadable() -> None:
    past = format_datetime(datetime.now(UTC) - timedelta(hours=1), usegmt=True)
    assert classify_error(LlmmendHttpError(503, {"retry-after": past}, "")).retry_after == 0
    # A date without a zone is read as UTC.
    naive = "Fri, 18 Dec 2099 10:00:00 -0000"
    after = classify_error(LlmmendHttpError(503, {"retry-after": naive}, "")).retry_after
    assert after is not None
    assert after > 0
    for value in ("soon", "-1", "", "inf", "1e999", "nan"):
        c = classify_error(LlmmendHttpError(503, {"retry-after": value}, ""))
        assert c.retry_after is None, value


def test_retry_after_reads_numbers_as_javascript_does() -> None:
    def after(value: str) -> float | None:
        return classify_error(LlmmendHttpError(503, {"retry-after-ms": value}, "")).retry_after

    assert after(" 1500 ") == 1.5
    assert after("1e3") == 1
    assert after("+250") == 0.25
    assert after(".5") == 0.0005
    assert after("1_000") is None


def test_to_wire_gives_milliseconds() -> None:
    c = _http("openai/rate-limit")
    assert to_wire(c) == {
        "kind": "rate_limit",
        "retryable": True,
        "message": c.message,
        "retryAfter": 1500,
        "status": 429,
    }


# --- exceptions shaped like the SDKs and HTTP clients ------------------------------------------


class _Headers(Mapping[str, str]):
    """Case-insensitive, as httpx.Headers and requests' CaseInsensitiveDict are."""

    def __init__(self, items: dict[str, str]) -> None:
        self._items = {k.lower(): v for k, v in items.items()}

    def __getitem__(self, key: str) -> str:
        return self._items[key.lower()]

    def __iter__(self) -> Iterator[str]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)


class _Response:
    """An httpx.Response (or requests.Response) that has been read."""

    def __init__(self, status: int, body: str = "", headers: dict[str, str] | None = None) -> None:
        self.status_code = status
        self.headers = _Headers(headers or {})
        self.text = body


class ResponseNotRead(Exception):
    pass


class _StreamingResponse:
    """An httpx.Response whose body was never read: `.text` raises."""

    def __init__(self, status: int) -> None:
        self.status_code = status
        self.headers = _Headers({})

    @property
    def text(self) -> str:
        raise ResponseNotRead("Attempted to access streaming response content")


class _UnreadRequestsResponse:
    """A requests.Response opened with stream=True: `_content` is False until read."""

    def __init__(self, status: int) -> None:
        self.status_code = status
        self.headers = _Headers({})
        self._content = False

    @property
    def text(self) -> str:
        raise AssertionError("reading the body would block on the network")


# anthropic / openai (the Python SDKs share the shape)
class APIError(Exception):
    def __init__(self, message: str, *, body: object = None) -> None:
        super().__init__(message)
        self.message = message
        self.body = body


class APIStatusError(APIError):
    def __init__(self, message: str, *, response: _Response, body: object) -> None:
        super().__init__(message, body=body)
        self.response = response
        self.status_code = response.status_code


class RateLimitError(APIStatusError):
    pass


class InternalServerError(APIStatusError):
    pass


class APIConnectionError(APIError):
    def __init__(self, message: str = "Connection error.") -> None:
        super().__init__(message)


class APITimeoutError(APIConnectionError):
    def __init__(self) -> None:
        super().__init__("Request timed out.")


class OpenAIStatusError(APIStatusError):
    """OpenAI's APIError also has `code`, `param` and `type` from the body."""

    def __init__(self, message: str, *, response: _Response, body: dict[str, Any]) -> None:
        super().__init__(message, response=response, body=body)
        self.code, self.param, self.type = body.get("code"), body.get("param"), body.get("type")


def test_anthropic_status_error() -> None:
    body = {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}
    error = InternalServerError(
        f"Error code: 529 - {body}", response=_Response(529, json.dumps(body)), body=body
    )
    assert classify_error(error) == ErrorClass(
        kind="overloaded", retryable=True, message="Overloaded", status=529
    )


def test_anthropic_rate_limit_reads_response_headers() -> None:
    body = {"type": "error", "error": {"type": "rate_limit_error", "message": "Slow"}}
    response = _Response(429, json.dumps(body), {"Retry-After": "7", "x-request-id": "r"})
    error = RateLimitError("Error code: 429", response=response, body=body)
    assert classify_error(error) == ErrorClass(
        kind="rate_limit", retryable=True, message="Slow", retry_after=7, status=429
    )


def test_openai_status_error_with_the_inner_body() -> None:
    body = {
        "message": "You exceeded your current quota",
        "type": "insufficient_quota",
        "code": "insufficient_quota",
        "param": None,
    }
    error = OpenAIStatusError(
        "Error code: 429", response=_Response(429, "", {"retry-after": "5"}), body=body
    )
    assert classify_error(error) == ErrorClass(
        kind="quota", retryable=False, message="You exceeded your current quota", status=429
    )


def test_sdk_connection_and_timeout_errors() -> None:
    assert classify_error(APIConnectionError()) == ErrorClass(
        kind="network", retryable=True, message="Connection error."
    )
    # APITimeoutError is an APIConnectionError: the timeout is read first.
    assert classify_error(APITimeoutError()).kind == "timeout"


def test_sdk_status_error_without_a_parsed_body_reads_the_response() -> None:
    text = json.dumps({"error": {"type": "server_error", "message": "Boom"}})
    error = APIStatusError("Error code: 500", response=_Response(500, text), body=None)
    assert classify_error(error) == ErrorClass(
        kind="server", retryable=True, message="Boom", status=500
    )


# google.genai.errors
class GenaiAPIError(Exception):
    def __init__(self, code: int, response_json: dict[str, Any]) -> None:
        error = response_json.get("error", {})
        self.code = code
        self.status = error.get("status")  # the gRPC status string
        self.message = error.get("message")
        self.details = response_json
        super().__init__(f"{code} {self.status}. {response_json}")


class GenaiClientError(GenaiAPIError):
    pass


def test_google_genai_api_error() -> None:
    body = json.loads(RECORDED["gemini/rate-limit"]["body"])
    c = classify_error(GenaiClientError(429, body))
    assert (c.kind, c.retry_after, c.status) == ("rate_limit", 8, 429)
    assert c.message.startswith("You exceeded your current quota")
    quota = classify_error(GenaiClientError(429, json.loads(RECORDED["gemini/quota"]["body"])))
    assert (quota.kind, quota.retryable) == ("quota", False)


# httpx
class HTTPError(Exception):
    pass


class RequestError(HTTPError):
    pass


class TransportError(RequestError):
    pass


class TimeoutException(TransportError):
    pass


class ReadTimeout(TimeoutException):
    pass


class NetworkError(TransportError):
    pass


class ConnectError(NetworkError):
    pass


class ReadError(NetworkError):
    pass


class HTTPStatusError(HTTPError):
    def __init__(self, message: str, *, request: object, response: object) -> None:
        super().__init__(message)
        self.request, self.response = request, response


def test_httpx_errors() -> None:
    body = json.dumps({"error": {"code": "rate_limit_exceeded", "message": "Slow down"}})
    response = _Response(429, body, {"Retry-After-Ms": "250"})
    error = HTTPStatusError("Client error '429 Too Many Requests'", request=None, response=response)
    assert classify_error(error) == ErrorClass(
        kind="rate_limit", retryable=True, message="Slow down", retry_after=0.25, status=429
    )
    # A streaming response nobody read: the status decides, the body is not touched.
    unread = HTTPStatusError("Server error '503'", request=None, response=_StreamingResponse(503))
    assert classify_error(unread) == ErrorClass(
        kind="overloaded", retryable=True, message="Server error '503'", status=503
    )
    assert classify_error(ConnectError("All connection attempts failed")).kind == "network"
    assert classify_error(ReadError("peer closed connection")).kind == "network"
    assert classify_error(ReadTimeout("timed out")).kind == "timeout"


# requests
class RequestException(OSError):
    def __init__(self, *args: object, response: object = None) -> None:
        super().__init__(*args)
        self.response = response


class RequestsHTTPError(RequestException):
    pass


class RequestsConnectionError(RequestException):
    pass


class Timeout(RequestException):
    pass


class ConnectTimeout(RequestsConnectionError, Timeout):
    pass


RequestsHTTPError.__name__ = "HTTPError"
RequestsConnectionError.__name__ = "ConnectionError"


def test_requests_errors() -> None:
    body = json.dumps({"type": "error", "error": {"type": "authentication_error", "message": "x"}})
    error = RequestsHTTPError("401 Client Error", response=_Response(401, body))
    assert classify_error(error) == ErrorClass(
        kind="auth", retryable=False, message="x", status=401
    )
    unread = RequestsHTTPError("502 Server Error", response=_UnreadRequestsResponse(502))
    assert classify_error(unread) == ErrorClass(
        kind="server", retryable=True, message="502 Server Error", status=502
    )
    # A connection error carries `response=None`.
    assert classify_error(RequestsConnectionError("Max retries exceeded")).kind == "network"
    assert classify_error(Timeout("Read timed out.")).kind == "timeout"
    assert classify_error(ConnectTimeout("Connect timed out.")).kind == "timeout"


# aiohttp
class ClientError(Exception):
    pass


class ClientResponseError(ClientError):
    def __init__(self, status: int, message: str, headers: Mapping[str, str] | None) -> None:
        super().__init__(f"{status}, message={message!r}, url='https://x'")
        self.status, self.message, self.headers = status, message, headers


class ClientConnectionError(ClientError):
    pass


class ClientConnectorError(ClientConnectionError):
    pass


class ServerConnectionError(ClientConnectionError):
    pass


class ServerTimeoutError(ServerConnectionError, TimeoutError):
    pass


def test_aiohttp_errors() -> None:
    error = ClientResponseError(503, "Service Unavailable", _Headers({"Retry-After": "2"}))
    assert classify_error(error) == ErrorClass(
        kind="overloaded",
        retryable=True,
        message="Service Unavailable",
        retry_after=2,
        status=503,
    )
    assert classify_error(ClientResponseError(404, "Not Found", None)).kind == "invalid_request"
    assert classify_error(ClientConnectorError("Cannot connect to host")).kind == "network"
    assert classify_error(ServerTimeoutError("Timeout on reading data")).kind == "timeout"


def test_urllib_http_error() -> None:
    headers = Message()
    headers["Retry-After"] = "3"
    error = urllib.error.HTTPError("https://x", 429, "Too Many Requests", headers, None)
    c = classify_error(error)
    assert (c.kind, c.status, c.retry_after) == ("rate_limit", 429, 3)


# --- builtins and everything else ----------------------------------------------------------------


def test_builtin_errors() -> None:
    assert classify_error(TimeoutError("timed out")) == ErrorClass(
        kind="timeout", retryable=True, message="timed out"
    )
    assert classify_error(TimeoutError()).message == "TimeoutError"
    assert classify_error(ConnectionRefusedError(111, "Connection refused")).kind == "network"
    assert classify_error(ConnectionError()).kind == "network"
    cancelled = classify_error(asyncio.CancelledError())
    assert (cancelled.kind, cancelled.retryable, cancelled.message) == (
        "aborted",
        False,
        "CancelledError",
    )
    # In Python a TypeError is a bug, not a failed connection.
    assert classify_error(TypeError("unsupported operand")) == ErrorClass(
        kind="unknown", retryable=False, message="unsupported operand"
    )


def test_mappings_are_read_like_objects() -> None:
    assert classify_error({"status": 429, "headers": {"Retry-After": "1"}}) == ErrorClass(
        kind="rate_limit",
        retryable=True,
        message=str({"status": 429, "headers": {"Retry-After": "1"}}),
        retry_after=1,
        status=429,
    )
    event = {"type": "error", "message": "Slow", "raw": {"error": {"type": "rate_limit_error"}}}
    assert classify_error(event).kind == "rate_limit"


@pytest.mark.parametrize(
    ("value", "message"),
    [(None, "None"), (42, "42"), ("boom", "boom"), ({}, "{}"), ([], "[]"), (object, str(object))],
)
def test_anything_else_is_unknown(value: object, message: str) -> None:
    assert classify_error(value) == ErrorClass(kind="unknown", retryable=False, message=message)


def test_status_must_be_an_int() -> None:
    assert classify_error(SimpleNamespace(status="429")).kind == "unknown"
    assert classify_error(SimpleNamespace(status=True)).status is None
    # `code` is read only as an HTTP status: a websocket close code is not one.
    assert classify_error(SimpleNamespace(code=1006)).status is None
    assert classify_error(SimpleNamespace(code="rate_limit_exceeded")).status is None


# --- never raises -------------------------------------------------------------------------------


class _Boom(Exception):
    """Every attribute, conversion and comparison raises."""

    def __getattribute__(self, name: str) -> Any:
        if name in ("__class__", "__dict__", "args", "with_traceback"):
            raise RuntimeError(name)
        return super().__getattribute__(name)

    def __str__(self) -> str:
        raise RuntimeError("str")

    def __repr__(self) -> str:
        raise RuntimeError("repr")


class _HostileValue:
    def __eq__(self, other: object) -> bool:
        raise RuntimeError("eq")

    def __hash__(self) -> int:
        raise RuntimeError("hash")

    def __bool__(self) -> bool:
        raise RuntimeError("bool")

    def __str__(self) -> str:
        raise RuntimeError("str")


class _HostileProperties(Exception):
    status = property(lambda self: _HostileValue())
    status_code = property(lambda self: 1 / 0)
    headers = property(lambda self: {"retry-after": _HostileValue()})
    body = property(lambda self: _HostileValue())
    type = property(lambda self: _HostileValue())
    response = property(lambda self: SimpleNamespace(status_code=_HostileValue()))
    message = property(lambda self: _HostileValue())


class _HostileMapping(Mapping[str, Any]):
    def __getitem__(self, key: str) -> Any:
        raise RuntimeError("getitem")

    def __iter__(self) -> Iterator[str]:
        raise RuntimeError("iter")

    def __len__(self) -> int:
        raise RuntimeError("len")


# Factories: pytest itself would trip over the hostile objects while collecting.
HOSTILE: dict[str, Any] = {
    "attributes raise": _Boom,
    "properties return hostile values": _HostileProperties,
    "a hostile value": _HostileValue,
    "a hostile mapping": _HostileMapping,
    "hostile headers and body": lambda: SimpleNamespace(
        status=500, headers=_HostileMapping(), body=_HostileMapping()
    ),
    "a hostile inner error": lambda: SimpleNamespace(status=500, body={"error": _HostileMapping()}),
    "a hostile event": lambda: SimpleNamespace(
        type="error", raw=_HostileMapping(), message=_HostileValue()
    ),
    "headers.get raises": lambda: SimpleNamespace(
        status=429, headers=SimpleNamespace(get=lambda _: 1 / 0)
    ),
    "a hostile Gemini detail": lambda: SimpleNamespace(
        status=400,
        body={
            "error": {
                "status": "RESOURCE_EXHAUSTED",
                "details": [{"@type": "x.ErrorInfo", "reason": _HostileValue()}],
            }
        },
    ),
}


@pytest.mark.parametrize("make", HOSTILE.values(), ids=HOSTILE.keys())
def test_hostile_objects_never_raise(make: Any) -> None:
    c = classify_error(make())
    assert isinstance(c, ErrorClass)
    assert isinstance(c.message, str)


_JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=12),
    lambda inner: (
        st.lists(inner, max_size=4)
        | st.dictionaries(
            st.sampled_from(
                [
                    "error",
                    "type",
                    "code",
                    "status",
                    "message",
                    "details",
                    "@type",
                    "retryDelay",
                    "violations",
                    "quotaId",
                    "reason",
                    "response",
                    "raw",
                    "body",
                    "headers",
                    "retry-after",
                    "retry-after-ms",
                    "status_code",
                ]
            )
            | st.text(max_size=6),
            inner,
            max_size=5,
        )
    ),
    max_leaves=25,
)


@given(_JSON)
def test_never_raises_on_nested_values(value: object) -> None:
    c = classify_error(value)
    assert c.retryable == (c.kind in RETRYABLE)
    assert c.retry_after is None or (c.retryable and c.retry_after >= 0)


@given(_JSON, _JSON, _JSON, _JSON, st.sampled_from([Exception, TimeoutError, ConnectionError]))
def test_never_raises_on_exceptions_carrying_anything(
    status: object, body: object, headers: object, raw: object, base: type[Exception]
) -> None:
    error = base("x")
    for name, value in [("status", status), ("body", body), ("headers", headers), ("raw", raw)]:
        setattr(error, name, value)
    assert isinstance(classify_error(error), ErrorClass)
    assert isinstance(classify_error(ErrorEvent(message="m", raw=body)), ErrorClass)
    assert isinstance(classify_error(LlmmendHttpError(500, {}, json.dumps(body))), ErrorClass)


class _HostileName(type):
    @property
    def __name__(cls) -> str:  # type: ignore[override]
        raise RuntimeError("name")


class _Nameless(Exception, metaclass=_HostileName):
    def __str__(self) -> str:
        raise RuntimeError("str")


def test_an_error_without_a_readable_name_or_text() -> None:
    assert classify_error(_Nameless()) == ErrorClass(kind="unknown", retryable=False, message="")


def test_header_values_given_as_lists() -> None:
    error = SimpleNamespace(status=429, headers={"Retry-After": ["3", "4"], "retry-after-ms": []})
    assert classify_error(error).retry_after == 3
