"""`Prices` literals, `safe_prompt` templates and `ErrorClass`: checked by mypy and pyright.

The `Template` block is checked when the checkers target 3.14 (`python.yml` runs both again with
`--python-version 3.14` on this file); for 3.11 it is unreachable.
"""

from __future__ import annotations

import sys
from typing import assert_type

from llmmend.cost import Cost, LlmUsage, Prices, PriceTier, estimate_cost, to_usage
from llmmend.prompt import Trusted, escape_tags, safe_prompt, trusted
from llmmend.retry import ErrorClass, ErrorKind, classify_error


def prices() -> None:
    sonnet: Prices = {"input": 3, "output": 15, "cache_read": 0.3, "cache_write": 3.75}
    tiered: Prices = {
        "input": 1.25,
        "output": 10,
        "tiers": [{"above": 200_000, "input": 2.5, "output": 15}, {"above": 100_000}],
    }
    tier: PriceTier = {"above": 1, "cache_read": 0.1}
    assert_type(estimate_cost(LlmUsage(input_tokens=1), sonnet), Cost)
    assert_type(estimate_cost(None, tiered), Cost)
    assert_type(estimate_cost(to_usage({"input_tokens": 1}), {"input": 1, "output": 2}), Cost)
    assert_type(tier["above"], int)
    estimate_cost(None, {"input": 1})  # type: ignore[typeddict-item]  # pyright: ignore[reportArgumentType]
    estimate_cost(None, {"input": 1, "output": 2, "cacheRead": 1})  # type: ignore[typeddict-unknown-key]  # pyright: ignore[reportArgumentType]
    bad_tier: PriceTier = {"input": 1}  # type: ignore[typeddict-item]  # pyright: ignore[reportAssignmentType]
    del bad_tier


def prompts() -> None:
    assert_type(safe_prompt("<a>{x}</a>", x=1), str)
    assert_type(safe_prompt("<a>{x}</a>", x=trusted("y")), str)
    assert_type(trusted("y"), Trusted)
    assert_type(escape_tags("x", ["a"]), str)
    safe_prompt(b"<a>{x}</a>", x=1)  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]
    if sys.version_info >= (3, 14):
        from string.templatelib import Interpolation, Template

        assert_type(safe_prompt(Template("<a>", Interpolation("x", "x"), "</a>")), str)


def errors(error: Exception) -> None:
    c = classify_error(error)
    assert_type(c, ErrorClass)
    assert_type(c.kind, ErrorKind)
    assert_type(c.retry_after, float | None)
    if c.kind == "rate_limit" and c.retry_after is not None:
        assert_type(c.retry_after, float)
