"""Finding JSON in a Reply.

Every `{` or `[` is a possible start, tried in order with the parser core. A start that parses
becomes a Candidate and the scan resumes after it, so values nested inside a Candidate are never
Candidates themselves.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final, Literal, TypeAlias

from llmmend.json._issue import Issue
from llmmend.json._parser import ParseError, ParseFailure, Repair, is_key_char, parse_value_at


@dataclass(slots=True)
class Candidate:
    """A value found in a Reply, spanning `start` to `end`."""

    start: int
    end: int
    value: Any
    issues: list[Issue]


@dataclass(slots=True)
class LocateFailure:
    """Why the most informative failed start failed."""

    error: ParseError
    at: int
    issues: list[Issue]


@dataclass(slots=True)
class Located:
    """The Candidates, and the failure; `truncated` and `max_depth` end the scan."""

    candidates: list[Candidate]
    failure: LocateFailure | None = None


FAILED_SCAN_BUDGET = 8
"""How many characters failed starts may scan in total, per character of the Reply.

Real Replies never come close; it bounds pathological input whose failing starts overlap.
"""

MAY: Final = 1
CANNOT: Final = 2
AT_END: Final = 3
Start: TypeAlias = Literal[1, 2, 3]
"""What the start check says: a value may start, cannot, or may only because the text ends."""

OPENER = re.compile("[{[]")
_WHITESPACE = re.compile("[ \n\r\t]*")
_VALUE_START = frozenset('][{"-0123456789tfn')
_LENIENT_VALUE_START = frozenset("TFNI")


def _next_significant(text: str, i: int) -> int:
    """Index of the first non-whitespace character after `i`."""
    return _WHITESPACE.match(text, i + 1).end()  # type: ignore[union-attr]  # `*` always matches


def _looks_like_value(opener: str, ch: str, lenient: bool) -> bool:
    if opener == "{":
        return ch in ('"', "}") or (lenient and is_key_char(ch))
    return ch in _VALUE_START or (lenient and ch in _LENIENT_VALUE_START)


def _may_start(text: str, i: int, lenient: bool) -> Start:
    """A cheap look at what follows a `{` or `[`, to skip most prose without running the parser.

    An object needs a key or `}`, an array a value or `]`. The end of the text always passes, so
    a cut-off start is still reported.
    """
    j = _next_significant(text, i)
    if j >= len(text):
        return AT_END
    ch = text[j]
    if lenient and ch in "/'":
        return MAY
    return MAY if _looks_like_value(text[i], ch, lenient) else CANNOT


def create_start_check(text: str, lenient: bool) -> Callable[[int], Start]:
    """`_may_start` for every start, memoised.

    An array whose first element is another container can start only if that container can, so a
    run like `[[[[{{` is settled by one walk along it instead of a parse attempt per bracket.
    """
    memo = bytearray(len(text))  # 0 unknown, else a Start

    def check(i: int) -> Start:
        chain: list[int] = []
        j = i
        while True:
            known = memo[j]
            if known:
                result: Start = known  # type: ignore[assignment]
                break
            chain.append(j)
            following = _next_significant(text, j)
            if text[j] == "[" and following < len(text) and text[following] in "{[":
                j = following
                continue
            result = _may_start(text, j, lenient)
            break
        for k in chain:
            memo[k] = result
        return result

    return check


def locate(text: str, repair: Repair, first: bool = False) -> Located:
    """Every Candidate in the text; with `first`, stops at the first one."""
    lenient = repair != "none"
    may_start_at = create_start_check(text, lenient)
    candidates: list[Candidate] = []
    failure: LocateFailure | None = None
    budget = FAILED_SCAN_BUDGET * len(text) + 4096
    # Starts known to fail: a container parses the same wherever its parse began, so one that was
    # still open when an earlier attempt failed will fail again in the same place.
    doomed: set[int] = set()
    i = 0
    while budget > 0:
        m = OPENER.search(text, i)
        if m is None:
            break
        i = m.start()
        if i in doomed or may_start_at(i) == CANNOT:
            i += 1
            continue
        result = parse_value_at(text, i, repair=repair)
        if not isinstance(result, ParseFailure):
            candidates.append(Candidate(i, result.end, result.value, result.issues))
            if first:
                break
            i = result.end
            continue
        # Everything after a start the text cuts off is inside that value: stop looking. Nesting
        # deep enough for max_depth is pathological: stop too.
        if result.error != "unparseable":
            return Located(candidates, LocateFailure(result.error, result.at, result.issues))
        if failure is None:
            failure = LocateFailure(result.error, result.at, result.issues)
        doomed.update(result.open)
        budget -= result.at - i + 1
        i += 1
    return Located(candidates, failure)
