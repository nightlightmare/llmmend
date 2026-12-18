"""`truncate_to_tokens`: shorten a text to a token budget between grapheme clusters."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from llmmend.chunk._graphemes import grapheme_boundaries
from llmmend.chunk._tokens import Tokenizer, estimate_tokens

Cut = Literal["end", "start", "middle"]


def truncate_to_tokens(
    text: str,
    max_tokens: int,
    /,
    *,
    cut: Cut = "end",
    ellipsis: str = "",
    count_tokens: Callable[[str], int] | None = None,
    tokenizer: Tokenizer = "o200k",
) -> str:
    """Shortens `text` to at most `max_tokens` tokens, never splitting a grapheme cluster.

    `cut="end"` keeps the beginning, `"start"` the end, `"middle"` both; `ellipsis` goes where the
    text was cut and counts against the budget. When not even the ellipsis fits, the result is
    `""`. `count_tokens` defaults to `estimate_tokens` for `tokenizer`.

    >>> truncate_to_tokens("The quick brown fox jumps over the lazy dog.", 4, ellipsis="…")
    'The quick brown …'
    """
    if count_tokens is None:

        def count_tokens(t: str) -> int:
            return estimate_tokens(t, tokenizer=tokenizer)

    if count_tokens(text) <= max_tokens:
        return text
    # bounds[k]: where the k-th grapheme cluster ends; `size` clusters in all.
    bounds = grapheme_boundaries(text, 0, len(text)) or [0]
    size = len(bounds) - 1

    def keep(n: int) -> str:
        if cut == "start":
            return ellipsis + text[bounds[size - n] :]
        if cut == "end":
            return text[: bounds[n]] + ellipsis
        head = -(-n // 2)
        return text[: bounds[head]] + ellipsis + text[bounds[size - (n - head)] :]

    # The longest cut that fits: counts grow with the number of clusters kept.
    low, high = 0, size - 1
    while low < high:
        mid = -(-(low + high) // 2)
        if count_tokens(keep(mid)) <= max_tokens:
            low = mid
        else:
            high = mid - 1
    result = keep(low)
    return result if count_tokens(result) <= max_tokens else ""
