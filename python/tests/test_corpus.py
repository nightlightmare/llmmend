"""The Reply corpus in test/fixtures/llm-replies, through extract_json and repair_json."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fixtures import FIXTURES, kwargs, read, run

from llmmend.json import (
    JsonOk,
    LlmmendJsonError,
    aextract_json,
    extract_json,
    repair_json,
)

REPLIES = FIXTURES / "llm-replies"


def corpus(*prefixes: str) -> list[Any]:
    found = []
    for path in sorted(REPLIES.glob("*.txt")):
        if path.name.startswith(prefixes):
            expected = json.loads(read(path.with_suffix(".expected.json")))
            found.append(pytest.param(read(path), expected, id=path.stem))
    return found


def outcome(result: Any) -> dict[str, Any]:
    """A result in the shape of an expected.json file."""
    if isinstance(result, JsonOk):
        return {"value": result.value, "issues": [i.code for i in result.issues]}
    return {"error": result.error}


def test_corpus_size() -> None:
    assert len(list(REPLIES.glob("*.txt"))) >= 150


@pytest.mark.parametrize(("text", "expected"), corpus("extract-", "real-"))
@pytest.mark.parametrize("mode", ["sync", "async"])
def test_extract(text: str, expected: dict[str, Any], mode: str) -> None:
    expected = dict(expected)
    options = kwargs(expected.pop("options", {}))
    if mode == "sync":
        result = extract_json(text, **options)
    else:
        result = run(aextract_json(text, **options))
    assert outcome(result) == expected


@pytest.mark.parametrize(("text", "expected"), corpus("repair-"))
def test_repair(text: str, expected: dict[str, Any]) -> None:
    if "error" in expected:
        with pytest.raises(LlmmendJsonError) as caught:
            repair_json(text)
        assert caught.value.code == expected["error"]
        return
    repaired = repair_json(text)
    actual = {"value": json.loads(repaired.json), "issues": [i.code for i in repaired.issues]}
    assert actual == expected
