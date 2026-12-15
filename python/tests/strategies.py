"""Hypothesis strategies shared by the property tests (mirroring test/json/replies.ts)."""

from __future__ import annotations

import itertools
import json
from typing import Any

from hypothesis import strategies as st

scalars = (
    st.none()
    | st.booleans()
    | st.integers(min_value=-(2**60), max_value=2**60)
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(max_size=8)
)
json_values: st.SearchStrategy[Any] = st.recursive(
    scalars,
    lambda inner: (
        st.lists(inner, max_size=5) | st.dictionaries(st.text(max_size=6), inner, max_size=5)
    ),
    max_leaves=15,
)
containers: st.SearchStrategy[Any] = st.lists(json_values, max_size=5) | st.dictionaries(
    st.text(max_size=6), json_values, max_size=5
)
small_values: st.SearchStrategy[Any] = st.recursive(
    scalars,
    lambda inner: (
        st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=4), inner, max_size=4)
    ),
    max_leaves=6,
)
small_containers: st.SearchStrategy[Any] = st.lists(small_values, max_size=6) | st.dictionaries(
    st.text(max_size=4), small_values, max_size=6
)
json_texts = json_values.map(json.dumps)


@st.composite
def nearly_json(draw: st.DrawFn) -> str:
    """Valid JSON text with one character inserted, deleted or replaced."""
    text = draw(json_texts)
    i = draw(st.integers(min_value=0, max_value=len(text)))
    ch = draw(st.characters(codec="utf-8"))
    op = draw(st.sampled_from(["insert", "delete", "replace"]))
    if op == "insert":
        return text[:i] + ch + text[i:]
    if op == "delete":
        return text[:i] + text[i + 1 :]
    return text[:i] + ch + text[i + 1 :]


FRAGMENTS = [
    "{",
    "}",
    "[",
    "]",
    '"',
    "'",
    ":",
    ",",
    " ",
    "\n",
    "a",
    "key",
    '"k"',
    "1",
    "-",
    ".5",
    "e3",
    "tru",
    "true",
    "null",
    "None",
    "NaN",
    "-Infinity",
    "\\",
    "\\n",
    "\\u12",
    "\\u0041",
    "//",
    "/*",
    "*/",
    "\u0001",
    "```json\n",
    "```",
    "Sure: ",
    '{"a": ',
    "[1, 2",
    '"x"',
    "{x}",
    "[y]",
    "😀",
    "\u00a0",
]
fragment = st.one_of(json_texts, st.sampled_from(FRAGMENTS))
replies = st.lists(fragment, max_size=30).map("".join)


@st.composite
def cut_into(draw: st.DrawFn, text: str) -> list[str]:
    """The text cut at random points into non-empty pieces."""
    cuts = draw(st.sets(st.integers(min_value=1, max_value=max(1, len(text) - 1)), max_size=40))
    at = [0, *sorted(c for c in cuts if c < len(text)), len(text)]
    return [text[a:b] for a, b in itertools.pairwise(at) if a < b]


reply_pieces = replies.flatmap(cut_into)
pick_options = st.fixed_dictionaries(
    {},
    optional={
        "pick": st.sampled_from(["first", "last", "largest"]),
        "expect": st.sampled_from(["object", "array", "any"]),
    },
)
