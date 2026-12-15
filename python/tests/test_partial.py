"""parse_partial_json: monotonic over prefixes, complete only at the end, never raises."""

from __future__ import annotations

import json
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import small_containers

from llmmend.json import PartialJson, parse_partial_json


def can_follow(prev: Any, nxt: Any) -> bool:
    """True if `nxt` could follow `prev`: nothing shown is removed or changed, strings only grow."""
    if isinstance(prev, str):
        return isinstance(nxt, str) and nxt.startswith(prev)
    if isinstance(prev, list):
        return (
            isinstance(nxt, list)
            and len(nxt) >= len(prev)
            and all(can_follow(p, n) for p, n in zip(prev, nxt, strict=False))
        )
    if isinstance(prev, dict):
        return isinstance(nxt, dict) and all(
            k in nxt and can_follow(v, nxt[k]) for k, v in prev.items()
        )
    return type(prev) is type(nxt) and prev == nxt


@settings(max_examples=200)
@given(
    small_containers,
    st.sampled_from(["", "Here is the result:\n```json\n", "Output: "]),
    st.booleans(),
)
def test_every_prefix_is_monotonic_and_complete_only_at_the_end(
    value: Any, before: str, indent: bool
) -> None:
    text = json.dumps(value, indent=2 if indent else None, ensure_ascii=False)
    reply = before + text
    prev: Any = None
    for length in range(len(before), len(reply) + 1):
        current = parse_partial_json(reply[:length])
        assert current.complete == (length == len(reply))
        assert prev is None or can_follow(prev, current.value)
        prev = current.value
    assert prev == json.loads(text)


@settings(max_examples=1000)
@given(st.text())
def test_never_raises(text: str) -> None:
    parse_partial_json(text)


def test_never_raises_on_pathological_input() -> None:
    assert parse_partial_json("[" * 10_000) == PartialJson(value=None, complete=False)
