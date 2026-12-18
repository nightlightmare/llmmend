"""`llmmend.cost`: the shared cases, SDK usage objects and the cost invariants."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fixtures import Case, check, load, params, snake
from hypothesis import given
from hypothesis import strategies as st

from llmmend import sse
from llmmend.cost import Cost, LlmUsage, Prices, estimate_cost, to_usage


def _snake_keys(value: Any) -> Any:
    if isinstance(value, dict):
        return {snake(k): _snake_keys(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_snake_keys(v) for v in value]
    return value


def _estimate_cost(usage: dict[str, Any], prices: dict[str, Any]) -> Cost:
    """A shared case: the usage and prices are written in TypeScript's camelCase."""
    return estimate_cost(LlmUsage(**_snake_keys(usage)), _snake_keys(prices))


API = SimpleNamespace(estimate_cost=_estimate_cost, to_usage=to_usage)


@params(load("cost"))
def test_shared_cases(case: Case) -> None:
    check(API, case)


SONNET: Prices = {"input": 3, "output": 15, "cache_read": 0.3, "cache_write": 3.75}


def test_usage_is_the_streams_usage() -> None:
    assert LlmUsage is sse.LlmUsage


def test_none_counts_as_empty_usage() -> None:
    cost = estimate_cost(None, SONNET)
    assert cost == Cost(
        total=0, input=0, cache_read=0, cache_write=0, output=0, missing=("input", "output")
    )


def test_cost_is_a_frozen_record_with_no_missing_by_default() -> None:
    cost = estimate_cost(LlmUsage(input_tokens=1_000_000, output_tokens=0), SONNET)
    assert (cost.total, cost.missing) == (3, ())
    with pytest.raises(AttributeError):
        cost.total = 1  # type: ignore[misc]


class _Model:
    """Shaped like a Pydantic model: `model_dump(by_alias=...)`."""

    def __init__(self, camel: dict[str, Any], snake_dump: dict[str, Any] | None = None) -> None:
        self.camel, self.snake = camel, snake_dump if snake_dump is not None else camel

    def model_dump(self, *, by_alias: bool = False) -> dict[str, Any]:
        return self.camel if by_alias else self.snake


def test_to_usage_reads_sdk_models_by_alias() -> None:
    # google-genai: camelCase aliases, snake_case field names.
    gemini = _Model(
        {"promptTokenCount": 900, "candidatesTokenCount": 100, "thoughtsTokenCount": 50},
        {"prompt_token_count": 900, "candidates_token_count": 100, "thoughts_token_count": 50},
    )
    assert to_usage(gemini) == LlmUsage(input_tokens=900, output_tokens=150, reasoning_tokens=50)
    # The Anthropic and OpenAI SDKs dump the wire names, with None for absent counts.
    anthropic = _Model(
        {
            "input_tokens": 100,
            "output_tokens": 300,
            "cache_read_input_tokens": 5000,
            "cache_creation_input_tokens": None,
            "server_tool_use": None,
        }
    )
    assert to_usage(anthropic) == LlmUsage(
        input_tokens=5100, output_tokens=300, cache_read_tokens=5000
    )
    chat = _Model({"prompt_tokens": 20, "completion_tokens": 5, "prompt_tokens_details": None})
    assert to_usage(chat) == LlmUsage(input_tokens=20, output_tokens=5)


def test_to_usage_reads_gemini_in_snake_case() -> None:
    raw = {
        "prompt_token_count": 900,
        "candidates_token_count": 100,
        "thoughts_token_count": 50,
        "cached_content_token_count": 600,
        "total_token_count": 1050,
    }
    assert to_usage(raw) == LlmUsage(
        input_tokens=900, output_tokens=150, cache_read_tokens=600, reasoning_tokens=50
    )


class _Broken:
    def model_dump(self, **_: Any) -> Any:
        raise RuntimeError("boom")


class _HostileMapping(dict[str, Any]):
    def __contains__(self, key: object) -> bool:
        raise RuntimeError("boom")


@pytest.mark.parametrize(
    "raw",
    [
        None,
        42,
        "usage",
        b"usage",
        [1],
        LlmUsage(input_tokens=1),
        SimpleNamespace(input_tokens=1),
        SimpleNamespace(model_dump=lambda **_: [1, 2]),
        SimpleNamespace(model_dump=42),
        _Broken(),
        _HostileMapping(input_tokens=1),
        {"input_tokens": "many", "output_tokens": True},
    ],
)
def test_to_usage_never_raises(raw: object) -> None:
    assert to_usage(raw) == LlmUsage()


def test_to_usage_without_by_alias() -> None:
    plain = SimpleNamespace(model_dump=lambda: {"input_tokens": 3, "output_tokens": 1})
    assert to_usage(plain) == LlmUsage(input_tokens=3, output_tokens=1)


_COUNT = st.none() | st.integers(min_value=0, max_value=10_000_000)
_PRICE = st.floats(min_value=0, max_value=1000, allow_nan=False)
_TIER = st.fixed_dictionaries(
    {"above": st.integers(min_value=0, max_value=10_000_000)},
    optional={"input": _PRICE, "output": _PRICE, "cache_read": _PRICE, "cache_write": _PRICE},
)
_PRICES = st.fixed_dictionaries(
    {"input": _PRICE, "output": _PRICE},
    optional={"cache_read": _PRICE, "cache_write": _PRICE, "tiers": st.lists(_TIER, max_size=4)},
)


@given(
    st.builds(
        LlmUsage,
        input_tokens=_COUNT,
        output_tokens=_COUNT,
        cache_read_tokens=_COUNT,
        cache_write_tokens=_COUNT,
        reasoning_tokens=_COUNT,
    ),
    _PRICES,
)
def test_parts_are_non_negative_and_sum_to_total(usage: LlmUsage, prices: Prices) -> None:
    cost = estimate_cost(usage, prices)
    parts = (cost.input, cost.cache_read, cost.cache_write, cost.output)
    assert all(part >= 0 for part in parts)
    assert cost.total == cost.input + cost.cache_read + cost.cache_write + cost.output
    assert cost.missing == tuple(
        k for k in ("input", "output") if getattr(usage, f"{k}_tokens") is None
    )
