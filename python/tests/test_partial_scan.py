"""json/_partial_scan.py and follow_partial: incremental, but the same as locating again."""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given, settings
from strategies import pick_options, reply_pieces

from llmmend.json._extract import Expect, Pick, follow_partial
from llmmend.json._locate import locate
from llmmend.json._partial_scan import PartialCandidate, PartialScan


def partial_by_locate(text: str, pick: Pick = "last", expect: Expect = "any") -> Any:
    """What stream_json showed as `partial` before #73: the whole text located again."""
    wanted = [
        c
        for c in locate(text, "partial").candidates
        if expect == "any" or isinstance(c.value, list) == (expect == "array")
    ]
    if not wanted:
        return None
    c = wanted[0] if pick == "first" else wanted[-1]
    if pick == "largest":
        for w in wanted:
            if w.end - w.start > c.end - c.start:
                c = w
    complete = not any(i.code == "truncated_closed" for i in c.issues)
    return PartialCandidate(c.start, c.end, c.value, complete)


def expect_follows_locate(parts: list[str], pick: Pick = "last", expect: Expect = "any") -> None:
    follow = follow_partial(pick=pick, expect=expect)
    text = ""
    for part in parts:
        text += part
        assert follow(part) == partial_by_locate(text, pick, expect), repr(text)


@settings(max_examples=1000)
@given(reply_pieces, pick_options)
def test_follows_what_locating_again_gives(parts: list[str], opts: dict[str, Any]) -> None:
    expect_follows_locate(parts, **opts)


@pytest.mark.parametrize(
    "parts",
    [
        pytest.param(['[{"a": 1}', " x", "]"], id="an open candidate that fails"),
        pytest.param(["see [", " ", "x] and [", "1]"], id="a start the end let through"),
        pytest.param(["[[[ ", " ", "{", '"a', '": 1}]]]'], id="brackets cut at the end"),
        pytest.param(['{"a": "caf\\', "u00", "e9 \\", 'n"}'], id="an escape cut"),
        pytest.param(['{"ke', 'y": [1', ', 2], "b', '": "x"}'], id="a key cut"),
        pytest.param(['{"a": "x"', ', "b": [1]', ', "c": {}', "}"], id="values end with pieces"),
        pytest.param(['{"a": "x", "a": "', "y", '"}'], id="a duplicate key"),
        pytest.param(['{// c\n "a": [1,', " /* x */", "],", "}"], id="comments, trailing commas"),
        pytest.param(["[-I", "nf", "inity, 1]"], id="a cut-off -Infinity"),
        pytest.param(["[" * 300, "[" * 300, "]"], id="nesting deeper than the parser goes"),
        pytest.param(['{"e": "\\ud83c', '\\udf0a"}'], id="a surrogate pair cut"),
        pytest.param(["😀 [1, ", '"🌊', '"]'], id="astral characters"),
    ],
)
@pytest.mark.parametrize("pick", ["last", "first", "largest"])
def test_handles(parts: list[str], pick: Pick) -> None:
    expect_follows_locate(parts, pick)


def test_charges_a_failed_start_to_the_budget_as_locate_does() -> None:
    scan = PartialScan()
    scan.push("x [1, ")
    scan.push("y")
    assert scan._spent == len("[1, y")


def test_checks_again_a_start_the_end_let_through_without_charging_it() -> None:
    scan = PartialScan()
    scan.push("x [")
    assert scan.open is not None
    assert scan.open.start == 2
    scan.push(" y")
    assert scan.open is None
    assert scan._spent == 0


def test_stops_after_max_depth() -> None:
    scan = PartialScan()
    scan.push("[" * 600)
    scan.push('{"a": 1}')
    assert scan.complete == []
    assert scan.open is None


def test_joins_the_text_from_several_pieces() -> None:
    scan = PartialScan()
    for piece in ['Sure: {"a', '": ', "[1, ", "2]", "}"]:
        scan.push(piece)
    assert [c.value for c in scan.complete] == [{"a": [1, 2]}]


def test_skips_starts_known_to_fail() -> None:
    scan = PartialScan()
    scan.push("[[1, x")
    scan.push(" [2]")
    assert [c.value for c in scan.complete] == [[2]]
