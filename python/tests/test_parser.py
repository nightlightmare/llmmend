"""json/_parser.py: strict parsing like json.loads, positions, depth, resuming."""

from __future__ import annotations

import copy
import json
import sys
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import json_values, nearly_json

from llmmend.json._parser import (
    DEFAULT_MAX_DEPTH,
    Checkpoint,
    Parsed,
    ParseFailure,
    Repair,
    parse_json,
    parse_value_at,
)


def _reject(name: str) -> Any:
    raise ValueError(name)


def native(text: str) -> tuple[bool, Any]:
    """What json.loads makes of `text`, without the NaN and Infinity it accepts by default."""
    try:
        return True, json.loads(text, parse_constant=_reject)
    except ValueError:
        return False, None


def strict(text: str) -> tuple[bool, Any]:
    result = parse_json(text)
    return (True, result.value) if isinstance(result, Parsed) else (False, None)


def nested(depth: int) -> str:
    return "[" * depth + "]" * depth


@given(json_values, st.sampled_from([None, 2]))
def test_round_trips_any_json_value(value: Any, indent: int | None) -> None:
    text = json.dumps(value, indent=indent)
    result = parse_json(text)
    assert isinstance(result, Parsed)
    assert result.end == len(text)
    assert result.value == json.loads(text)


@settings(max_examples=500)
@given(st.text() | nearly_json())
def test_agrees_with_json_loads(text: str) -> None:
    assert strict(text) == native(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "{",
        "[1,]",
        '{"a":1,}',
        "{,}",
        "[,1]",
        '{"a" 1}',
        "{a:1}",
        "{'a':1}",
        "[1 2]",
        '{"a":1 "b":2}',
        "tru",
        "nul",
        "True",
        "NaN",
        "01",
        "+1",
        '"a',
        "1 2",
        "\ufeff1",
        "// c\n1",
    ],
)
def test_rejects_like_json_loads(text: str) -> None:
    assert strict(text) == native(text) == (False, None)


def test_reports_where_parsing_stopped() -> None:
    assert parse_json("[1, x]") == ParseFailure("unparseable", 4, [], [0])
    assert parse_json('{"a":1;') == ParseFailure("unparseable", 6, [], [0])
    assert parse_json("[1] x") == ParseFailure("unparseable", 4, [], [])


def test_reports_the_open_containers() -> None:
    assert parse_json('{"a": [1, {"b": x}]}') == ParseFailure("unparseable", 16, [], [0, 6, 10])


@pytest.mark.parametrize(
    "text", ["", "{", '{"a":', "[1, 2", '"abc', "tru", "-", "1.", '{"a": [1, {"b": nul']
)
def test_reports_cut_off_text_as_truncated(text: str) -> None:
    result = parse_json(text)
    assert isinstance(result, ParseFailure)
    assert (result.error, result.at, result.issues) == ("truncated", len(text), [])


def test_does_no_repair_at_all() -> None:
    assert isinstance(parse_json("[1,]", repair="none"), ParseFailure)


def test_proto_is_an_ordinary_key() -> None:
    assert strict('{"__proto__": {"polluted": true}}') == (True, {"__proto__": {"polluted": True}})


def test_last_duplicate_key_wins() -> None:
    assert strict('{"a":1,"a":2}') == (True, {"a": 2})


def test_parse_value_at_an_offset() -> None:
    text = 'Here: {"a": [1, 2]} and more'
    assert parse_value_at(text, 6) == Parsed({"a": [1, 2]}, 19, [])
    assert parse_value_at("  42,", 0) == Parsed(42, 4, [])


def test_accepts_nesting_up_to_the_limit() -> None:
    assert isinstance(parse_json(nested(DEFAULT_MAX_DEPTH)), Parsed)


def test_fails_with_max_depth_one_level_deeper() -> None:
    result = parse_json(nested(DEFAULT_MAX_DEPTH + 1))
    assert isinstance(result, ParseFailure)
    assert (result.error, result.at, result.issues) == ("max_depth", DEFAULT_MAX_DEPTH, [])


@pytest.mark.parametrize("repair", ["none", "syntax", "full", "partial"])
def test_ten_thousand_levels_without_recursion_error(repair: Repair) -> None:
    for text in (nested(10_000), '{"a":' * 10_000 + "1" + "}" * 10_000, "[" * 10_000):
        result = parse_json(text, repair=repair)
        assert isinstance(result, ParseFailure)
        assert result.error == "max_depth"


def test_depth_does_not_depend_on_the_callers_stack() -> None:
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(100)
    try:
        assert isinstance(parse_json(nested(DEFAULT_MAX_DEPTH)), Parsed)
    finally:
        sys.setrecursionlimit(limit)


def test_honours_a_custom_limit() -> None:
    assert isinstance(parse_json("[[1]]", max_depth=1), ParseFailure)
    assert isinstance(parse_json("[1]", max_depth=1), Parsed)
    assert isinstance(parse_json("[1]", max_depth=0), ParseFailure)


@settings(max_examples=300)
@given(st.text(max_size=2000) | nearly_json(), st.sampled_from(["none", "syntax", "full"]))
def test_never_raises(text: str, repair: Repair) -> None:
    parse_json(text, repair=repair)


@pytest.mark.parametrize(
    ("text", "value", "closed"),
    [
        ('{"a": ["x', {"a": ["x"]}, '"]}'),
        ('{"a": 1.5e', {"a": 1.5}, "}"),
        ('{"a": -', {}, "}"),
        ('{"ab', {}, "}"),
        ("{'a': 'b\\", {"a": "b"}, '"}'),
        ('{"a" ', {}, "}"),
        ("[1, 2, ", [1, 2], "]"),
        ("[-Inf", [], "]"),
    ],
)
def test_closes_a_truncation(text: str, value: Any, closed: str) -> None:
    result = parse_json(text, repair="full")
    assert isinstance(result, Parsed)
    assert result.value == value
    assert result.issues[-1].closed == closed


def test_syntax_repair_reports_truncation() -> None:
    result = parse_json('{"a": [1', repair="syntax")
    assert isinstance(result, ParseFailure)
    assert result.error == "truncated"


def test_repairs_a_control_character_in_a_key() -> None:
    result = parse_json('{"a\tb": 1}', repair="full")
    assert isinstance(result, Parsed)
    assert result.value == {"a\tb": 1}
    assert [(i.code, i.at) for i in result.issues] == [("unescaped_control_char", 3)]


def test_partial_mode_leaves_out_unfinished_scalars() -> None:
    assert parse_value_at('{"a": 12', 0, repair="partial").value == {}  # type: ignore[union-attr]
    assert parse_value_at("[1, tru", 0, repair="partial").value == [1]  # type: ignore[union-attr]
    assert isinstance(parse_value_at("12", 0, repair="partial"), ParseFailure)


def test_whole_text_allows_comments_after_the_value() -> None:
    result = parse_json("[1] // done", repair="syntax")
    assert isinstance(result, Parsed)
    assert [i.code for i in result.issues] == ["comment_removed"]


@settings(max_examples=300)
@given(
    json_values.map(lambda v: json.dumps(v, indent=1)).flatmap(
        lambda text: st.lists(st.integers(1, max(1, len(text))), max_size=20).map(
            lambda cuts: (text, sorted(set(cuts)))
        )
    )
)
def test_resuming_gives_what_a_fresh_parse_gives(case: tuple[str, list[int]]) -> None:
    text, cuts = case
    resume: list[Checkpoint] | None = None
    for cut in [*cuts, len(text)]:
        prefix = text[:cut]
        fresh = parse_value_at(prefix, 0, repair="partial")
        resumed = parse_value_at(prefix, 0, repair="partial", resume=resume)
        assert isinstance(fresh, Parsed) == isinstance(resumed, Parsed)
        if not isinstance(resumed, Parsed) or not isinstance(fresh, Parsed):
            break
        assert resumed.value == fresh.value
        if resumed.checkpoints is None:
            break
        resume = resumed.checkpoints


def test_resuming_does_not_change_values_returned_before() -> None:
    first = parse_value_at('{"a": [1, {"b": "x', 0, repair="partial")
    assert isinstance(first, Parsed)
    assert first.checkpoints is not None
    before = copy.deepcopy(first.value)
    after = parse_value_at(
        '{"a": [1, {"b": "xyz"}, 3], "c": 4}', 0, repair="partial", resume=first.checkpoints
    )
    assert first.value == before
    assert isinstance(after, Parsed)
    assert after.value == {"a": [1, {"b": "xyz"}, 3], "c": 4}


def test_resuming_an_unchanged_duplicate_keeps_the_container() -> None:
    first = parse_value_at('{"a": 1, "a', 0, repair="partial")
    assert isinstance(first, Parsed)
    second = parse_value_at('{"a": 1, "a": 1, "b', 0, repair="partial", resume=first.checkpoints)
    assert isinstance(second, Parsed)
    assert second.value is first.value
