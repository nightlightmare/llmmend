"""The cost of a model call from its token usage, as `llmmend/cost` in TypeScript (design §2.7).

No price table ships: prices go stale within weeks, so the caller supplies them, per million
tokens as Providers publish them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, NotRequired, Required, TypedDict

from llmmend._usage import LlmUsage, from_anthropic, from_chat, from_gemini, from_responses

__all__ = ["Cost", "LlmUsage", "PriceSet", "PriceTier", "Prices", "estimate_cost", "to_usage"]


class PriceSet(TypedDict):
    """Prices per million tokens. Without `cache_read` or `cache_write`, those cost `input`."""

    input: float
    output: float
    cache_read: NotRequired[float]
    cache_write: NotRequired[float]


class PriceTier(TypedDict, total=False):
    """Prices for requests with more than `above` input tokens."""

    above: Required[int]
    input: float
    output: float
    cache_read: float
    cache_write: float


class Prices(PriceSet, total=False):
    """`PriceSet` with `tiers`: higher prices for long requests.

    The tier with the highest `above` below the input tokens applies to the whole call; a price
    a tier leaves out comes from the base prices.
    """

    tiers: Sequence[PriceTier]


@dataclass(frozen=True, slots=True, kw_only=True)
class Cost:
    """A call's cost by part, in the unit of the prices; `total` is their sum, unrounded.

    `missing` lists the counts the usage lacked, costed as 0: the total is too low.
    """

    total: float
    input: float
    cache_read: float
    cache_write: float
    output: float
    missing: tuple[Literal["input", "output"], ...] = ()


def _prices_for(prices: Prices, input_tokens: int | None) -> Mapping[str, Any]:
    tier: Mapping[str, Any] | None = None
    if input_tokens is not None:
        for t in prices.get("tiers") or ():
            if t["above"] < input_tokens and (tier is None or t["above"] > tier["above"]):
                tier = t
    return {**prices, **tier} if tier else prices


def estimate_cost(usage: LlmUsage | None, prices: Prices, /) -> Cost:
    """Estimate what a call cost from its usage (`input_tokens` with cached tokens included).

    `None` counts as empty usage. Never raises for inputs of the declared types: a missing input
    or output count is listed in `missing`. The arithmetic is TypeScript's, in its order, so the
    numbers are the same to the last bit.

    >>> usage = LlmUsage(input_tokens=1_000_000, output_tokens=2_000)
    >>> estimate_cost(usage, {"input": 3, "output": 15})
    Cost(total=3.03, input=3.0, cache_read=0.0, cache_write=0.0, output=0.03, missing=())
    """
    usage = usage or LlmUsage()
    p = _prices_for(prices, usage.input_tokens)
    input_price, output_price = p["input"], p["output"]
    read_price, write_price = p.get("cache_read", input_price), p.get("cache_write", input_price)
    read = usage.cache_read_tokens or 0
    write = usage.cache_write_tokens or 0
    uncached = max(0, (usage.input_tokens or 0) - read - write)
    input = uncached * input_price / 1e6
    cache_read = read * read_price / 1e6
    cache_write = write * write_price / 1e6
    output = (usage.output_tokens or 0) * output_price / 1e6
    missing: tuple[Literal["input", "output"], ...] = ()
    if usage.input_tokens is None:
        missing += ("input",)
    if usage.output_tokens is None:
        missing += ("output",)
    return Cost(
        total=input + cache_read + cache_write + output,
        input=input,
        cache_read=cache_read,
        cache_write=cache_write,
        output=output,
        missing=missing,
    )


_GEMINI_SNAKE = {
    "prompt_token_count": "promptTokenCount",
    "candidates_token_count": "candidatesTokenCount",
    "thoughts_token_count": "thoughtsTokenCount",
    "cached_content_token_count": "cachedContentTokenCount",
}


def _usage(raw: Mapping[str, Any]) -> LlmUsage:
    def has(*keys: str) -> bool:
        return any(key in raw for key in keys)

    if has("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount"):
        return from_gemini(raw)
    if has(*_GEMINI_SNAKE):
        return from_gemini({_GEMINI_SNAKE.get(k, k): v for k, v in raw.items()})
    if has("prompt_tokens", "completion_tokens"):
        return from_chat(raw)
    # Anthropic and Responses share `input_tokens` and `output_tokens`; only Anthropic leaves
    # cached tokens out of `input_tokens`, and it is the one with these fields.
    details = raw.get("output_tokens_details")
    if has("cache_read_input_tokens", "cache_creation_input_tokens") or (
        isinstance(details, Mapping) and "thinking_tokens" in details
    ):
        return from_anthropic(raw)
    if has("input_tokens", "output_tokens"):
        return from_responses(raw)
    return LlmUsage()


def to_usage(raw: object, /) -> LlmUsage:
    """Turn a Provider's raw usage into `LlmUsage`, recognising it by its fields.

    Reads Anthropic, OpenAI Chat Completions and Responses, and Gemini's `usageMetadata` (also in
    snake_case), as a mapping or as an SDK object with `model_dump()` (dumped by alias). Anything
    else, `None` included, gives `LlmUsage()`. Never raises.

    >>> usage = to_usage({"prompt_tokens": 2000, "completion_tokens": 500})
    >>> usage.input_tokens, usage.output_tokens
    (2000, 500)
    """
    try:
        if not isinstance(raw, Mapping):
            dump = getattr(raw, "model_dump", None)
            if not callable(dump):
                return LlmUsage()
            try:
                raw = dump(by_alias=True)
            except TypeError:  # not Pydantic's signature
                raw = dump()
        return _usage(raw) if isinstance(raw, Mapping) else LlmUsage()
    except Exception:
        return LlmUsage()
