"""`llmmend.chunk` invariants (design Q75, mirroring test/chunk/*.test.ts) and Python-only checks.

The table-like cases are shared: test/fixtures/cases/chunk.json (test_cases.py) and the
generated parity files (test_chunk_parity.py).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from itertools import pairwise
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from llmmend.chunk import (
    Chunk,
    ChunkDocument,
    DocumentChunk,
    chunk_documents,
    chunk_text,
    estimate_tokens,
    truncate_to_tokens,
)
from llmmend.chunk._graphemes import grapheme_boundaries, graphemes
from llmmend.chunk._split import _cuts, _protected_blocks


def chars(text: str) -> int:
    """One "token" per character, so budgets are exact."""
    return len(text)


def violations(text: str, chunks: list[Chunk], options: dict[str, Any]) -> list[str]:
    """Every broken invariant, as a message; empty when the chunking is valid."""
    count: Callable[[str], int] = options.get("count_tokens") or (
        lambda t: estimate_tokens(t, tokenizer=options.get("tokenizer", "o200k"))
    )
    max_tokens = options["max_tokens"]
    overlap = options.get("overlap", 0)
    if not text:
        return ["chunks for empty text"] if chunks else []
    out = []

    def check(ok: bool, message: str) -> None:
        if not ok:
            out.append(message)

    check(chunks[0].start == 0, "the first chunk does not start at 0")
    check(chunks[-1].end == len(text), "the last chunk does not end at the end")
    for i, chunk in enumerate(chunks):
        check(chunk.index == i, f"#{i}: index {chunk.index}")
        check(chunk.text == text[chunk.start : chunk.end], f"#{i}: text is not the slice")
        check(chunk.tokens == count(chunk.text), f"#{i}: tokens are not the count")
        check(
            chunk.tokens > max_tokens if chunk.oversized else chunk.tokens <= max_tokens,
            f"#{i}: {chunk.tokens} tokens, oversized {chunk.oversized}",
        )
        if i == 0:
            continue
        previous = chunks[i - 1]
        # In order, without gaps; with no overlap, back to back.
        check(chunk.start <= previous.end, f"#{i}: gap before it")
        check(chunk.start > previous.start, f"#{i}: repeats the whole previous chunk")
        check(chunk.end > previous.end, f"#{i}: does not move forward")
        check(bool(overlap) or chunk.start == previous.end, f"#{i}: overlaps without overlap")
    check(
        bool(overlap) or "".join(c.text for c in chunks) == text,
        "joining the chunks does not restore the text",
    )
    return out


PIECES = [
    "The sea ",
    "is calm. ",
    "\u041c\u043e\u0440\u0435 \u0441\u043f\u043e\u043a\u043e\u0439\u043d\u043e. ",  # Russian
    "海は静かだ。",
    "\U0001f30a",
    "\U0001f468‍\U0001f469‍\U0001f467",
    "\n",
    "\n\n",
    "# Title\n",
    "## Part\n",
    "```ts\nconst x = 1\n```\n",
    "| a | b |\n|---|---|\n",
    "word",
    " ",
    "42",
    "é",
    "\r\n",
]
texts = st.lists(st.sampled_from(PIECES), max_size=40).map("".join)

OPTIONS: dict[str, dict[str, Any]] = {
    "estimated tokens, text mode": {"max_tokens": 12},
    "estimated tokens, markdown mode": {"max_tokens": 12, "mode": "markdown"},
    "estimated tokens with overlap": {"max_tokens": 16, "overlap": 5},
    "Claude estimates, markdown mode": {
        "max_tokens": 18,
        "tokenizer": "claude",
        "mode": "markdown",
    },
    "Gemini estimates with overlap": {"max_tokens": 12, "overlap": 4, "tokenizer": "gemini"},
    "exact tokens, tiny budget": {"max_tokens": 3, "count_tokens": chars},
    "exact tokens, markdown with overlap": {
        "max_tokens": 20,
        "overlap": 6,
        "count_tokens": chars,
        "mode": "markdown",
    },
}


@pytest.mark.parametrize("options", OPTIONS.values(), ids=OPTIONS.keys())
@given(text=texts)
def test_invariants(options: dict[str, Any], text: str) -> None:
    assert violations(text, chunk_text(text, **options), options) == []


@given(text=texts)
def test_never_splits_a_grapheme_cluster(text: str) -> None:
    bounds = set(grapheme_boundaries(text, 0, len(text)))
    for chunk in chunk_text(text, max_tokens=2, count_tokens=chars):
        assert chunk.start in bounds
        assert chunk.end in bounds


@given(text=texts, max_tokens=st.integers(min_value=8, max_value=60))
def test_keeps_fences_and_tables_whole_when_they_fit(text: str, max_tokens: int) -> None:
    chunks = chunk_text(text, max_tokens=max_tokens, count_tokens=chars, mode="markdown")
    for start, end in _protected_blocks(text):
        if end - start <= max_tokens:
            assert any(c.start <= start and end <= c.end for c in chunks), text[start:end]


@given(text=texts, overlap=st.integers(min_value=1, max_value=10))
def test_overlap_only_repeats_the_previous_chunks_end(text: str, overlap: int) -> None:
    chunks = chunk_text(text, max_tokens=12, overlap=overlap, count_tokens=chars)
    for previous, chunk in pairwise(chunks):
        assert previous.end - chunk.start <= overlap


grapheme_texts = st.lists(st.sampled_from(PIECES) | st.characters(codec="utf-8"), max_size=30).map(
    "".join
)


@given(
    text=grapheme_texts,
    max_tokens=st.integers(min_value=0, max_value=30),
    cut=st.sampled_from(["end", "start", "middle"]),
    ellipsis=st.sampled_from(["", "…", "..."]),
)
def test_truncate_fits_and_never_splits_a_cluster(
    text: str, max_tokens: int, cut: Any, ellipsis: str
) -> None:
    result = truncate_to_tokens(text, max_tokens, cut=cut, ellipsis=ellipsis)
    assert estimate_tokens(result) <= max_tokens or result == ""
    if result in (text, ""):
        return
    bounds = set(grapheme_boundaries(text, 0, len(text)))
    # Some place where the ellipsis went: what precedes it starts the text, what follows ends it.
    splits = [
        (result[:p], result[p + len(ellipsis) :])
        for p in range(len(result) - len(ellipsis) + 1)
        if result.startswith(ellipsis, p)
    ]
    if cut == "end":
        splits = splits[-1:]
    elif cut == "start":
        splits = splits[:1]
    assert any(
        text.startswith(head)
        and text.endswith(tail)
        and len(head) in bounds
        and len(text) - len(tail) in bounds
        for head, tail in splits
    )


@given(text=grapheme_texts, max_tokens=st.integers(min_value=0, max_value=30))
def test_truncate_keeps_the_longest_prefix(text: str, max_tokens: int) -> None:
    result = truncate_to_tokens(text, max_tokens)
    assert text.startswith(result)
    if result != text:
        longer = text[: grapheme_boundaries(text, 0, len(text))[len(graphemes(result)) + 1]]
        assert estimate_tokens(longer) > max_tokens


def test_text_mode_has_no_headings_and_markdown_mode_a_tuple() -> None:
    assert chunk_text("# A\n\nb", max_tokens=100)[0].headings is None
    assert chunk_text("# A\n\nb", max_tokens=100, mode="markdown")[0].headings == ("A",)


def test_separators_are_strings_or_patterns() -> None:
    text = "a1b22c"
    cut = [c.text for c in chunk_text(text, max_tokens=2, count_tokens=chars, separators=["1"])]
    assert cut == ["a1", "b22c"]
    digits = re.compile("[0-9]+")
    pieces = chunk_text(text, max_tokens=1, count_tokens=chars, separators=[digits])
    assert [c.text for c in pieces] == ["a1", "b22", "c"]
    assert _cuts(text, 0, len(text), digits) == [2, 5]


def test_patterns_search_the_whole_text_and_step_over_empty_matches() -> None:
    # Lookbehind sees before the range; an empty match moves the search on one character.
    assert _cuts("ab|cd", 3, 5, re.compile("(?<=\\|)c")) == [4]
    assert _cuts("abcd", 0, 4, re.compile("")) == [1, 2, 3]
    assert _cuts("abcd", 0, 4, re.compile("(?=d)|b")) == [2, 3]
    assert _cuts("", 0, 0, re.compile("x")) == []


def test_documents_carry_their_metadata() -> None:
    docs: list[ChunkDocument[dict[str, int]]] = [
        {"text": "One. Two.", "metadata": {"page": 1}},
        {"text": "Three."},
    ]
    chunks = chunk_documents(docs, max_tokens=1, count_tokens=lambda t: len(t.split()))
    assert all(isinstance(c, DocumentChunk) for c in chunks)
    assert [(c.doc, c.index, c.text, c.metadata) for c in chunks] == [
        (0, 0, "One. ", {"page": 1}),
        (0, 1, "Two.", {"page": 1}),
        (1, 0, "Three.", None),
    ]


def test_documents_accept_any_iterable() -> None:
    docs = (ChunkDocument[None](text=t) for t in ["a", "b"])
    assert [c.doc for c in chunk_documents(docs, max_tokens=5)] == [0, 1]


def test_chunks_are_frozen() -> None:
    chunk = chunk_text("Hi.", max_tokens=5)[0]
    with pytest.raises(AttributeError):
        chunk.text = "x"  # type: ignore[misc]


def test_estimates_follow_javascript() -> None:
    # U+019B has an uppercase letter in Unicode 17 (JavaScript), not in Python 3.11's Unicode 14.
    assert estimate_tokens("ƛƛƛ", tokenizer="claude") == estimate_tokens("xxx", tokenizer="claude")
    assert estimate_tokens("ABC", tokenizer="claude") > estimate_tokens("abc", tokenizer="claude")
    # `Math.round` rounds halves up; Python's `round` would give 2.
    assert estimate_tokens("͸" * 5) == 3
    # Characters above U+FFFF outside the known runs count as two UTF-16 code units.
    assert estimate_tokens("\U00010400") == 1
    assert estimate_tokens("\U00010400" * 2) == 2


def test_invalid_budgets_behave_as_in_typescript() -> None:
    assert [c.oversized for c in chunk_text("ab", max_tokens=0, count_tokens=chars)] == [True] * 2
    assert truncate_to_tokens("abc", -1, count_tokens=chars) == ""
