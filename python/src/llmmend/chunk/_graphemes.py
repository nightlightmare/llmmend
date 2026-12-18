"""Extended grapheme clusters (UAX #29) of Unicode 17.0.0, what `Intl.Segmenter` gives (ADR 0007).

Rules GB1-GB999, including GB9c (Indic_Conjunct_Break) and GB11-GB13 (emoji ZWJ sequences and
flags), over the tables in `_graphemes_data.py`. A run of characters whose break property is
`Other` breaks before each of them, so such runs (ASCII words, CJK, most letters) are found with
one regular expression instead of character by character.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from functools import cache
from itertools import pairwise

from llmmend.chunk._graphemes_data import STARTS, VALUES

# Grapheme_Cluster_Break values: their index in _graphemes_data.GCB.
OTHER, CR, LF, CONTROL, EXTEND, ZWJ, RI, PREPEND, SPACING_MARK, L, V, T, LV, LVT = range(14)
PICT = 16
CONSONANT, INCB_EXTEND, LINKER = 32, 64, 96
_GCB = 15
_INCB = 96


def _value(ch: str) -> int:
    """The combined table value of one character."""
    return VALUES[bisect_right(STARTS, ord(ch)) - 1]


@cache
def _other_run() -> re.Pattern[str]:
    """One or more characters whose Grapheme_Cluster_Break is Other."""
    ranges = [
        f"{re.escape(chr(start))}-{re.escape(chr(end - 1))}"
        for start, end, value in zip(STARTS, (*STARTS[1:], 0x110000), VALUES, strict=True)
        if value & _GCB != OTHER
    ]
    return re.compile(f"[^{''.join(ranges)}]+")


def _joined(before: int, after: int, ri: int, emoji: bool, conjunct: bool) -> bool:
    """Whether GB3-GB13 forbid a break between two characters' values.

    `ri`: Regional_Indicators in a row ending with `before`; `emoji`: `before` ends
    `ExtPict Extend* ZWJ`; `conjunct`: `before` ends `Consonant [Extend Linker]* Linker
    [Extend Linker]*`.
    """
    b, a = before & _GCB, after & _GCB
    if b == CR:
        return a == LF  # GB3, GB4
    if b in (LF, CONTROL) or a in (CR, LF, CONTROL):
        return False  # GB4, GB5
    if b == L and a in (L, V, LV, LVT):
        return True  # GB6
    if b in (LV, V) and a in (V, T):
        return True  # GB7
    if b in (LVT, T) and a == T:
        return True  # GB8
    if a in (EXTEND, ZWJ, SPACING_MARK) or b == PREPEND:
        return True  # GB9, GB9a, GB9b
    if conjunct and after & _INCB == CONSONANT:
        return True  # GB9c
    if emoji and after & PICT:
        return True  # GB11
    return b == RI and a == RI and ri % 2 == 1  # GB12, GB13


def grapheme_boundaries(text: str, start: int, end: int) -> list[int]:
    """The boundaries of `text[start:end]` segmented on its own, `start` and `end` included.

    Empty when `start >= end`.
    """
    if start >= end:
        return []
    other = _other_run()
    bounds = [start]
    before = _value(text[start])
    i = start + 1
    # State for GB9c, GB11 and GB12/13, as of the character before `i`.
    ri = 1 if before & _GCB == RI else 0
    pict = bool(before & PICT)  # ends ExtPict Extend*
    emoji = False  # ends ExtPict Extend* ZWJ
    conjunct = 1 if before & _INCB == CONSONANT else 0  # 2 once a Linker followed
    while i < end:
        if before & _GCB == OTHER:
            run = other.match(text, i, end)
            if run:
                # Other after Other always breaks, and the state restarts at the run's end.
                bounds.extend(range(i, run.end()))
                i = run.end()
                before = _value(text[i - 1])
                ri, emoji = 0, False
                pict = bool(before & PICT)
                conjunct = 1 if before & _INCB == CONSONANT else 0
                continue
        after = _value(text[i])
        if not _joined(before, after, ri, emoji, conjunct == 2):
            bounds.append(i)
        gcb, incb = after & _GCB, after & _INCB
        ri = ri + 1 if gcb == RI else 0
        emoji = pict and gcb == ZWJ
        pict = bool(after & PICT) or (pict and gcb == EXTEND)
        if incb == CONSONANT:
            conjunct = 1
        elif conjunct and incb == LINKER:
            conjunct = 2
        elif incb != INCB_EXTEND:
            conjunct = 0
        before = after
        i += 1
    bounds.append(end)
    return bounds


def graphemes(text: str) -> list[str]:
    """`text` split into extended grapheme clusters."""
    bounds = grapheme_boundaries(text, 0, len(text))
    return [text[a:b] for a, b in pairwise(bounds)]
