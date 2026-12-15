"""repair_json: valid JSON out, Issues with positions, Truncation at every position."""

from __future__ import annotations

import json
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import json_values, nearly_json

from llmmend.json import Issue, LlmmendJsonError, repair_json


@settings(max_examples=300)
@given(json_values)
def test_leaves_valid_json_alone(value: Any) -> None:
    text = json.dumps(value, indent=2)
    repaired = repair_json(text)
    assert repaired.issues == ()
    assert json.loads(repaired.json) == json.loads(text)


@settings(max_examples=1000)
@given(st.text() | nearly_json())
def test_always_returns_valid_json(text: str) -> None:
    try:
        repaired = repair_json(text)
    except LlmmendJsonError:
        return
    json.loads(repaired.json)
    repaired.json.encode("utf-8")  # no lone surrogates


DOCS = {
    "strict": (
        '{"s": "a\\"b\\u00e9", "n": -12.5e+3, "t": true, "f": false, "z": null, '
        '"a": [1, {"k": [ ]}], "u": "🌊"}'
    ),
    "lenient": "{'a': True, b: [1, 2,], /* c */ \"d\": NaN, // e\n 'f': None}",
}


@pytest.mark.parametrize("doc", DOCS.values(), ids=DOCS.keys())
def test_repairs_the_document_cut_off_at_every_position(doc: str) -> None:
    complete = repair_json(doc)
    for length in range(1, len(doc)):
        repaired = repair_json(doc[:length])
        json.loads(repaired.json)
        assert repaired.issues[-1].code == "truncated_closed"
        before = [i for i in complete.issues if i.at is not None and i.at < length]
        assert list(repaired.issues[:-1]) == before[: len(repaired.issues) - 1]
    assert "truncated_closed" not in [i.code for i in complete.issues]


def test_raises_with_the_issues_found_so_far() -> None:
    with pytest.raises(LlmmendJsonError) as caught:
        repair_json("{'a': 1} x")
    assert caught.value.code == "unparseable"
    assert caught.value.issues == (Issue(code="single_quotes", at=1),)


def test_reports_where_each_issue_is() -> None:
    assert repair_json("{a: 'x', 'b': [1,],} // end").issues == (
        Issue(code="unquoted_key", at=1),
        Issue(code="single_quotes", at=4),
        Issue(code="single_quotes", at=9),
        Issue(code="trailing_comma", at=16),
        Issue(code="trailing_comma", at=18),
        Issue(code="comment_removed", at=21),
    )
    assert repair_json('{"a": ["x').issues == (Issue(code="truncated_closed", closed='"]}'),)


@pytest.mark.parametrize(
    ("text", "out"),
    [
        ("[1e400, -1e400, 1.0, 1e16]", "[null,null,1.0,1e+16]"),
        ("1e400", "null"),
        ('"x"', '"x"'),
        ('{"s": "\\ud800 \\ud83c\\udf0a"}', '{"s":"\\ud800 🌊"}'),
        ('{"a": {"b": [1e999]}}', '{"a":{"b":[null]}}'),
    ],
)
def test_prints_like_json_stringify_where_it_matters(text: str, out: str) -> None:
    assert repair_json(text).json == out


@settings(max_examples=300)
@given(json_values.map(json.dumps).flatmap(lambda t: st.integers(0, len(t)).map(lambda n: t[:n])))
def test_truncated_json_never_raises_with_full_repair(text: str) -> None:
    from llmmend.json import extract_json

    extract_json(text, repair="full")
