"""`LlmUsage` and each Provider's token usage as one, shared by `llmmend.sse` and `llmmend.cost`."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmUsage:
    """Token counts: a cumulative snapshot, so the latest one wins and values are never summed.

    `input_tokens` includes cached tokens, `output_tokens` includes reasoning tokens.
    """

    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    reasoning_tokens: int | None = None


def _num(value: Any) -> Any:
    """A count, or None: a Provider may send `null` (or anything) for a count it has nothing for."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return value
    return None


def _get(raw: Any, *keys: str) -> Any:
    """`raw?.a?.b`: None as soon as a level is not an object."""
    for key in keys:
        if not isinstance(raw, Mapping):
            return None
        raw = raw.get(key)
    return raw


def _usage(input: Any, output: Any, read: Any, write: Any, reasoning: Any) -> LlmUsage:
    return LlmUsage(
        input_tokens=_num(input),
        output_tokens=_num(output),
        cache_read_tokens=_num(read),
        cache_write_tokens=_num(write),
        reasoning_tokens=_num(reasoning),
    )


def from_anthropic(raw: Any) -> LlmUsage:
    """Anthropic counts cached tokens apart from `input_tokens`; here `input_tokens` has them."""
    read = _num(_get(raw, "cache_read_input_tokens"))
    write = _num(_get(raw, "cache_creation_input_tokens"))
    input = _num(_get(raw, "input_tokens"))
    return _usage(
        None if input is None else input + (read or 0) + (write or 0),
        _get(raw, "output_tokens"),
        read,
        write,
        _get(raw, "output_tokens_details", "thinking_tokens"),
    )


def from_chat(raw: Any) -> LlmUsage:
    """Chat Completions: `prompt_tokens` includes cached tokens, `completion_tokens` reasoning."""
    return _usage(
        _get(raw, "prompt_tokens"),
        _get(raw, "completion_tokens"),
        _get(raw, "prompt_tokens_details", "cached_tokens"),
        None,
        _get(raw, "completion_tokens_details", "reasoning_tokens"),
    )


def from_responses(raw: Any) -> LlmUsage:
    """Responses: `input_tokens` includes cached tokens, `output_tokens` reasoning ones."""
    return _usage(
        _get(raw, "input_tokens"),
        _get(raw, "output_tokens"),
        _get(raw, "input_tokens_details", "cached_tokens"),
        None,
        _get(raw, "output_tokens_details", "reasoning_tokens"),
    )


def from_gemini(raw: Any) -> LlmUsage:
    """Gemini: `promptTokenCount` includes cached tokens; output includes thoughts, as elsewhere."""
    candidates = _num(_get(raw, "candidatesTokenCount"))
    thoughts = _num(_get(raw, "thoughtsTokenCount"))
    return _usage(
        _get(raw, "promptTokenCount"),
        None if candidates is None and thoughts is None else (candidates or 0) + (thoughts or 0),
        _get(raw, "cachedContentTokenCount"),
        None,
        thoughts,
    )
