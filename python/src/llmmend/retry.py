"""Which kind of failure a model call hit, and whether to retry it (design §2.8).

Generic retry libraries see a status code; this reads the Provider's error body too: a 429 that
means "out of credit", a 400 that means "prompt too long", Gemini's retry delay inside the body.
SDK and HTTP client errors are recognised by shape: nothing is imported from them.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, TypeAlias

__all__ = ["ErrorClass", "ErrorKind", "classify_error"]

ErrorKind: TypeAlias = Literal[
    "rate_limit",
    "quota",
    "overloaded",
    "server",
    "timeout",
    "network",
    "context_length",
    "auth",
    "invalid_request",
    "aborted",
    "unknown",
]
"""A failed call's kind, provider-neutral. Closed: adding a kind is a minor release."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ErrorClass:
    """What `classify_error` found.

    `retryable` says whether the same request may succeed later (rate limits, overload, server
    errors, timeouts, network). `retry_after` is the wait in seconds the Provider asked for, set
    for retryable kinds only. `status` is the HTTP status, when there was a response. `message`
    is the Provider's own message, else the error's.
    """

    kind: ErrorKind
    retryable: bool
    message: str
    retry_after: float | None = None
    status: int | None = None


_RETRYABLE = frozenset({"rate_limit", "overloaded", "server", "timeout", "network"})
_MISSING: Any = object()
# The patterns are ASCII, so ASCII case folding is exactly JavaScript's `i` flag on them.
_CONTEXT = re.compile(
    "prompt is too long|maximum context length|exceeds the maximum number of tokens"
    "|context[ _]length|context window",
    re.IGNORECASE | re.ASCII,
)
_PER_DAY = re.compile("PerDay", re.IGNORECASE | re.ASCII)
_DELAY = re.compile("([0-9]+(?:[.][0-9]+)?)s")
# What JavaScript's `Number()` reads in a header, less the hex, octal and binary forms.
_NUMBER = re.compile("[+-]?(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)(?:[eE][+-]?[0-9]+)?")


def _get(obj: object, name: str, default: Any = None) -> Any:
    """`obj.name`, or `obj[name]` for a mapping; `default` when absent or when reading raises."""
    try:
        if isinstance(obj, Mapping):
            return obj.get(name, default)
        return getattr(obj, name, default)
    except Exception:
        return default


def _key(obj: object, name: str) -> Any:
    """`obj[name]` of a parsed body: only mappings have fields."""
    return _get(obj, name) if isinstance(obj, Mapping) else None


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _text(value: object) -> str | None:
    """A non-empty string, else None."""
    return value if isinstance(value, str) and value else None


def _reject(constant: str) -> Any:
    raise ValueError(constant)  # NaN and Infinity, which JSON.parse rejects


def _parse(value: object) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value, parse_constant=_reject)
    except Exception:
        return None


def _read_body(raw: object) -> dict[str, Any]:
    """The fields of an error body every Provider format reduces to.

    `type` (Anthropic's and OpenAI's `error.type`), `code` (OpenAI's `error.code`), `g_status` and
    `g_code` (Gemini's `error.status` and numeric `error.code`), `details`, `message`.
    """
    value = _parse(raw)
    # Gemini sometimes wraps its error in an array.
    if isinstance(value, list):
        value = value[0] if value else None
    if not isinstance(value, Mapping | list):
        return {}
    # Anthropic `{type: "error", error}`, OpenAI and Gemini `{error}`, Responses
    # `{response: {error}}`; the SDKs and Responses `error` events give the inner object.
    error, response = _key(value, "error"), _key(value, "response")
    inner = (
        error
        if isinstance(error, Mapping | list)
        else _key(response, "error")
        if isinstance(_key(response, "error"), Mapping | list)
        else value
    )
    body: dict[str, Any] = {}
    kind = _text(_key(inner, "type"))
    if kind and kind != "error":
        body["type"] = kind
    code = _key(inner, "code")
    if isinstance(code, int | float) and not isinstance(code, bool):
        body["g_code"] = code
    elif _text(code):
        body["code"] = code
    if _text(_key(inner, "status")):
        body["g_status"] = _key(inner, "status")
    if isinstance(_key(inner, "details"), list):
        body["details"] = _key(inner, "details")
    if _text(_key(inner, "message")):
        body["message"] = _key(inner, "message")
    return body


def _details(body: Mapping[str, Any], kind: str) -> list[Mapping[str, Any]]:
    """Gemini's `details` entries of one `@type` (the part after the last dot)."""
    return [
        d
        for d in body.get("details", ())
        if isinstance(d, Mapping) and (_text(_key(d, "@type")) or "").endswith("." + kind)
    ]


def _first(value: object) -> str | None:
    if isinstance(value, list | tuple):
        value = value[0] if value else None
    return value if isinstance(value, str) else None


def _header(headers: object, name: str) -> str | None:
    try:
        if isinstance(headers, Mapping):
            for key, value in headers.items():
                if isinstance(key, str) and key.lower() == name:
                    return _first(value)
            return None
        get = getattr(headers, "get", None)  # email.message.Message (urllib), multidicts
        return _first(get(name)) if callable(get) else None
    except Exception:
        return None


def _number(text: str) -> float | None:
    """A non-negative finite number, as JavaScript's `Number()` reads it."""
    text = text.strip(" \t")
    if not _NUMBER.fullmatch(text):
        return None
    value = float(text)
    return value if 0 <= value < float("inf") else None


def _http_date(text: str) -> float | None:
    """Seconds until an HTTP date, 0 when it has passed. `email` is imported only here."""
    from datetime import UTC, datetime
    from email.utils import parsedate_to_datetime

    try:
        at = parsedate_to_datetime(text)
    except Exception:
        return None
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return max(0.0, (at - datetime.now(UTC)).total_seconds())


def _retry_after(headers: object, body: Mapping[str, Any]) -> float | None:
    ms = _header(headers, "retry-after-ms")
    if ms and (value := _number(ms)) is not None:
        return value / 1000
    after = _header(headers, "retry-after")
    if after:
        seconds = _number(after)
        if seconds is not None:
            return seconds
        date = _http_date(after)
        if date is not None:
            return date
    # Gemini: `{"@type": "…RetryInfo", "retryDelay": "8s"}`.
    infos = _details(body, "RetryInfo")
    delay = _text(_key(infos[0], "retryDelay")) if infos else None
    match = _DELAY.fullmatch(delay) if delay else None
    return float(match[1]) if match else None


def _kind(status: int | None, body: Mapping[str, Any]) -> ErrorKind | None:
    kind, code, g_status = body.get("type"), body.get("code"), body.get("g_status")
    message: str = body.get("message", "")
    s = status if status is not None else body.get("g_code")

    def reason(name: str) -> bool:
        return any(_text(_key(d, "reason")) == name for d in _details(body, "ErrorInfo"))

    if code == "context_length_exceeded" or kind == "request_too_large" or s == 413:
        return "context_length"
    if _CONTEXT.search(message) and (s is None or s == 400):
        return "context_length"
    if code == "insufficient_quota" or kind == "insufficient_quota":
        return "quota"
    if kind == "billing_error" or s == 402:
        return "quota"
    # Gemini says "exceeded your current quota" for per-minute limits too: the quota id tells.
    per_day = any(
        isinstance(violations := _key(d, "violations"), list)
        and any(_PER_DAY.search(_text(_key(v, "quotaId")) or "") for v in violations)
        for d in _details(body, "QuotaFailure")
    )
    if g_status == "RESOURCE_EXHAUSTED" and per_day:
        return "quota"
    # Stream errors have no status: OpenAI's codes and Anthropic's types stand in for it.
    if s == 429 or kind == "rate_limit_error" or code == "rate_limit_exceeded":
        return "rate_limit"
    if g_status == "RESOURCE_EXHAUSTED":
        return "rate_limit"
    if s in (529, 503) or kind == "overloaded_error" or g_status == "UNAVAILABLE":
        return "overloaded"
    if s in (408, 504) or g_status == "DEADLINE_EXCEEDED":
        return "timeout"
    if (
        s in (401, 403)
        or kind in ("authentication_error", "permission_error")
        or code == "invalid_api_key"
        or g_status in ("UNAUTHENTICATED", "PERMISSION_DENIED")
        or reason("API_KEY_INVALID")
    ):
        return "auth"
    if (s is not None and s >= 500) or kind in ("api_error", "server_error"):
        return "server"
    if code == "server_error" or g_status == "INTERNAL":
        return "server"
    if (
        (s is not None and 400 <= s < 500)
        or kind in ("invalid_request_error", "not_found_error")
        or g_status in ("INVALID_ARGUMENT", "NOT_FOUND", "FAILED_PRECONDITION")
    ):
        return "invalid_request"
    return None


def _result(
    kind: ErrorKind, message: str, status: int | None = None, after: float | None = None
) -> ErrorClass:
    retryable = kind in _RETRYABLE
    return ErrorClass(
        kind=kind,
        retryable=retryable,
        message=message,
        retry_after=after if retryable else None,
        status=status,
    )


def _status(error: object) -> int | None:
    """The HTTP status, from the first of these that holds one.

    `status` (LlmmendHttpError, aiohttp), `status_code` (the Anthropic and OpenAI SDKs), `code`
    (google-genai, urllib) or `response.status_code` (httpx, requests).
    """
    for name in ("status", "status_code"):
        value = _get(error, name)
        if _is_int(value):
            return int(value)
    # `code` means many things; only an HTTP status range is read as one.
    code = _get(error, "code")
    if _is_int(code) and 100 <= code <= 599:
        return int(code)
    value = _get(_get(error, "response"), "status_code")
    return int(value) if _is_int(value) else None


def _raw_body(error: object) -> object:
    """The error body, as text or parsed.

    `body` (LlmmendHttpError, the SDKs), `details` (google-genai), `error`, or the response's
    text when it has been read: an unread streaming body is never read here.
    """
    for name in ("body", "details", "error"):
        value = _get(error, name)
        if value is not None:
            return value
    response = _get(error, "response")
    if response is None or _get(response, "_content") is False:  # requests, stream=True
        return None
    return _get(response, "text")  # httpx raises ResponseNotRead: None


def _str(error: object) -> str:
    try:
        return str(error)
    except Exception:
        try:
            return type(error).__name__
        except Exception:
            return ""


def _classify(error: object) -> ErrorClass:
    names = [cls.__name__ for cls in type(error).__mro__]
    message = _get(error, "message")
    own = message if isinstance(message, str) else _str(error)
    if not own and isinstance(error, BaseException):
        own = type(error).__name__
    if "CancelledError" in names:
        return _result("aborted", own)
    if isinstance(error, TimeoutError) or any("Timeout" in name for name in names):
        return _result("timeout", own)

    # A stream `error` event: the Provider's payload is in `raw`, there is no HTTP status.
    kind = _get(error, "type")
    if isinstance(kind, str) and kind == "error" and _get(error, "raw", _MISSING) is not _MISSING:
        body = _read_body(_get(error, "raw"))
        return _result(
            _kind(None, body) or "unknown",
            body.get("message", own),
            None,
            _retry_after(None, body),
        )

    status = _status(error)
    if status is None:
        if isinstance(error, ConnectionError) or any(
            "Connect" in name or "Network" in name for name in names
        ):
            return _result("network", own)
        return _result("unknown", own)
    body = _read_body(_raw_body(error))
    if not ("message" in body or "type" in body or "g_status" in body):
        body = {**_read_body(own), **body}
    headers = _get(error, "headers")
    if headers is None:
        headers = _get(_get(error, "response"), "headers")
    return _result(
        _kind(status, body) or "unknown",
        body.get("message", own),
        status,
        _retry_after(headers, body),
    )


def classify_error(error: object, /) -> ErrorClass:
    """Classify a failed model call; never raises.

    Reads `LlmmendHttpError`, stream `ErrorEvent`s, the API errors of the Anthropic, OpenAI and
    Google Gen AI SDKs, httpx, requests and aiohttp errors, `TimeoutError`, `ConnectionError`
    and `asyncio.CancelledError`, all by shape. Anything else is `unknown`.

    >>> from llmmend.sse import LlmmendHttpError
    >>> c = classify_error(LlmmendHttpError(429, {"retry-after": "2"}, ""))
    >>> c.kind, c.retryable, c.retry_after
    ('rate_limit', True, 2.0)
    """
    try:
        return _classify(error)
    except Exception:
        return _result("unknown", _str(error))
