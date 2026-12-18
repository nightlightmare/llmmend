"""extract_json and friends: Extraction, the model= protocol, coerce, errors."""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from typing import Any

import pytest
from fixtures import run
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import containers

from llmmend.json import (
    Issue,
    JsonFailure,
    JsonOk,
    JsonSchemaMismatch,
    LlmmendError,
    LlmmendJsonError,
    SchemaIssue,
    SchemaMismatch,
    aextract_json,
    extract_all_json,
    extract_json,
    extract_json_or_raise,
)

REPLY = "```json\n{name: 'Ada', age: '36', tags: ['x',]}\n```"


@dataclass
class Person:
    """Stands in for a Pydantic model: `model_validate` is a classmethod."""

    name: str
    age: int

    @classmethod
    def model_validate(cls, obj: Any, /) -> Person:
        if not isinstance(obj, dict):
            raise FakeValidationError([{"loc": (), "msg": "Input should be an object"}])
        errors = [
            {"loc": (key,), "msg": f"Input should be a valid {kind.__name__}"}
            for key, kind in (("name", str), ("age", int))
            if not isinstance(obj.get(key), kind) or isinstance(obj.get(key), bool)
        ]
        if errors:
            raise FakeValidationError(errors)
        return cls(name=obj["name"], age=obj["age"])


class FakeValidationError(ValueError):
    """Like pydantic.ValidationError: a ValueError with errors()."""

    def __init__(self, errors: list[dict[str, Any]]) -> None:
        super().__init__(f"{len(errors)} validation errors")
        self._errors = errors

    def errors(self) -> list[dict[str, Any]]:
        return self._errors


class IntAdapter:
    """Stands in for a Pydantic TypeAdapter(list[int])."""

    def validate_python(self, obj: Any, /) -> list[int]:
        if not isinstance(obj, list) or not all(type(x) is int for x in obj):
            raise TypeError("expected a list of integers")
        return obj


def age_number(value: Any) -> dict[str, Any]:
    out = dict(value)
    out["age"] = int(value["age"])
    return out


def test_does_not_count_a_stripped_wrapper_as_repair() -> None:
    assert extract_json('Here:\n```json\n{"a": [1, 2]}\n```\nDone.') == JsonOk(
        value={"a": [1, 2]},
        repaired=False,
        issues=(Issue(code="stripped_wrapper", detail="code fence, text before, text after"),),
        raw='{"a": [1, 2]}',
    )


def test_reports_repair_with_positions_in_the_reply() -> None:
    result = extract_json("Data: {'a': 1}")
    assert isinstance(result, JsonOk)
    assert result.repaired
    assert result.raw == "{'a': 1}"
    assert result.issues == (
        Issue(code="stripped_wrapper", detail="text before"),
        Issue(code="single_quotes", at=7),
    )


@pytest.mark.parametrize(
    ("text", "detail"),
    [
        ('{"a": 1}', None),
        ('```json\n{"a": 1}\n```', "code fence"),
        ('```\n{"a": 1}', "code fence"),
        ('{"a": 1}\n```', "code fence"),
        ('Note: {"a": 1}', "text before"),
        ('{"a": 1} Done', "text after"),
        ('Use ```code``` like this: {"a": 1}', "text before"),
        ('\u00a0\ufeff{"a": 1}\u2028', None),
        ('\x85{"a": 1}', "text before"),
    ],
)
def test_describes_the_wrapper(text: str, detail: str | None) -> None:
    result = extract_json(text)
    assert isinstance(result, JsonOk)
    found = [i.detail for i in result.issues if i.code == "stripped_wrapper"]
    assert found == ([] if detail is None else [detail])


no_brackets = st.text().map(lambda s: s.translate({ord(c): None for c in "[]{}"}))


@settings(max_examples=200)
@given(no_brackets, st.booleans(), containers, no_brackets)
def test_finds_any_object_or_array_in_any_wrapper(
    before: str, fence: bool, value: Any, after: str
) -> None:
    text = json.dumps(value, indent=1, ensure_ascii=False)
    reply = f"{before}\n```json\n{text}\n```\n{after}" if fence else f"{before}{text}{after}"
    result = extract_json(reply)
    assert isinstance(result, JsonOk)
    assert result.value == json.loads(text)
    assert not result.repaired


@settings(max_examples=300)
@given(containers)
def test_round_trips_json_dumps_with_no_issues(value: Any) -> None:
    result = extract_json(json.dumps(value))
    assert isinstance(result, JsonOk)
    assert result.value == value
    assert result.issues == ()


@settings(max_examples=500)
@given(st.text(), st.sampled_from(["full", "syntax", "none"]))
def test_never_raises(text: str, repair: Any) -> None:
    extract_json(text, repair=repair)


def test_skips_runs_of_brackets_that_cannot_start_json() -> None:
    result = extract_json("[[[{{ broken, then [[1], [2]]")
    assert isinstance(result, JsonOk)
    assert result.value == [[1], [2]]


def test_still_finds_json_after_thousands_of_failing_starts() -> None:
    result = extract_json("[link](https://example.com) " * 4000 + '{"found": true}')
    assert isinstance(result, JsonOk)
    assert result.value == {"found": True}


def test_reports_max_depth() -> None:
    assert extract_json("[" * 600 + "]" * 600) == JsonFailure(error="max_depth", issues=())


@pytest.mark.parametrize("model", [Person, Person.model_validate])
def test_validates_with_a_model(model: Any) -> None:
    result = extract_json('{"name": "Ada", "age": 36}', model=model)
    assert isinstance(result, JsonOk)
    assert result.value == Person(name="Ada", age=36)


def test_validates_with_an_adapter_and_a_function() -> None:
    assert extract_json("[1, 2]", model=IntAdapter()).value == [1, 2]  # type: ignore[union-attr]
    result = extract_json(REPLY, model=age_number)
    assert isinstance(result, JsonOk)
    assert result.value == {"name": "Ada", "age": 36, "tags": ["x"]}


def test_reports_a_mismatch_with_paths_from_errors() -> None:
    result = extract_json(REPLY, model=Person)
    assert result == JsonSchemaMismatch(
        issues=result.issues,
        schema_issues=(SchemaIssue(message="Input should be a valid int", path=("age",)),),
        value={"name": "Ada", "age": "36", "tags": ["x"]},
    )


def test_reports_type_errors_and_schema_mismatch() -> None:
    result = extract_json("[1, 'x']", model=IntAdapter())
    assert isinstance(result, JsonSchemaMismatch)
    assert result.schema_issues == (SchemaIssue(message="expected a list of integers"),)

    def mismatch(value: Any) -> Any:
        raise SchemaMismatch([SchemaIssue(message="too short", path=("a", 0)), "and odd"])

    result = extract_json('{"a": [1]}', model=mismatch)
    assert isinstance(result, JsonSchemaMismatch)
    assert result.schema_issues == (
        SchemaIssue(message="too short", path=("a", 0)),
        SchemaIssue(message="and odd"),
    )
    assert str(SchemaMismatch(["a", "b"])) == "a; b"


class OddErrors(ValueError):
    def __init__(self, errors: Any) -> None:
        super().__init__("odd")
        self._errors = errors

    def errors(self) -> Any:
        if self._errors is None:
            raise RuntimeError("no errors")
        return self._errors


@pytest.mark.parametrize(
    ("errors", "issues"),
    [
        (None, (SchemaIssue(message="odd"),)),
        ([], (SchemaIssue(message="odd"),)),
        ([{"loc": "age", "msg": "bad"}], (SchemaIssue(message="bad", path=("age",)),)),
        (
            [{"loc": ("a", 1, 2.5), "msg": "bad"}],
            (SchemaIssue(message="bad", path=("a", 1, "2.5")),),
        ),
        ([{"loc": None, "msg": "bad"}], (SchemaIssue(message="bad"),)),
    ],
)
def test_reads_foreign_errors_defensively(errors: Any, issues: tuple[SchemaIssue, ...]) -> None:
    def reject(value: Any) -> Any:
        raise OddErrors(errors)

    result = extract_json("[1]", model=reject)
    assert isinstance(result, JsonSchemaMismatch)
    assert result.schema_issues == issues


def test_other_exceptions_propagate() -> None:
    def buggy(value: Any) -> Any:
        return value["missing"]

    with pytest.raises(KeyError):
        extract_json('{"a": 1}', model=buggy)


def test_a_model_of_the_wrong_kind_is_a_type_error() -> None:
    with pytest.raises(TypeError, match="model must have"):
        extract_json('{"a": 1}', model=42)  # type: ignore[call-overload]


async def check_name(value: Any) -> dict[str, Any]:
    if not value.get("name"):
        raise SchemaMismatch([SchemaIssue(message="empty", path=("name",))])
    return dict(value)


def test_rejects_an_async_validator_in_the_sync_api() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # no "coroutine was never awaited"
        for call in (extract_json, extract_json_or_raise, extract_all_json):
            with pytest.raises(LlmmendError) as caught:
                call(REPLY, model=check_name)
            assert caught.value.code == "async_schema"
            assert "aextract_json" in str(caught.value)


def test_validates_an_async_validator_in_aextract_json() -> None:
    result = run(aextract_json(REPLY, model=check_name))
    assert isinstance(result, JsonOk)
    assert result.value["name"] == "Ada"
    result = run(aextract_json('{"name": ""}', model=check_name))
    assert isinstance(result, JsonSchemaMismatch)
    assert result.schema_issues == (SchemaIssue(message="empty", path=("name",)),)


def test_aextract_json_takes_sync_validators_and_none() -> None:
    assert run(aextract_json('{"a": 1}')).value == {"a": 1}  # type: ignore[union-attr]
    assert run(aextract_json("nothing")) == JsonFailure(error="not_found", issues=())
    assert run(aextract_json(REPLY, model=Person)).ok is False


def test_coerces_with_async_validators() -> None:
    async def number(value: Any) -> Any:
        if not isinstance(value.get("n"), int):
            raise SchemaMismatch([SchemaIssue(message="number", path=("n",))])
        return value

    result = run(aextract_json('{"n": "3"}', model=number, coerce=True))
    assert isinstance(result, JsonOk)
    assert result.value == {"n": 3}
    assert result.issues == (
        Issue(code="coerced", path=("n",), from_type="string", to_type="number"),
    )


def test_coerce_follows_paths_into_arrays_and_by_string_index() -> None:
    def ints(value: Any) -> Any:
        bad = [k for k, v in enumerate(value) if not isinstance(v, int)]
        if bad:
            raise SchemaMismatch([SchemaIssue(message="int", path=(str(k),)) for k in bad])
        return value

    assert extract_json('["1", 2, "3"]', model=ints, coerce=True).value == [1, 2, 3]  # type: ignore[union-attr]

    def wrong_paths(value: Any) -> Any:
        raise SchemaMismatch(
            [
                SchemaIssue(message="x", path=("01",)),
                SchemaIssue(message="x", path=(9,)),
                SchemaIssue(message="x", path=(0, "a")),
            ]
        )

    result = extract_json('["1"]', model=wrong_paths, coerce=True)
    assert isinstance(result, JsonSchemaMismatch)
    assert result.issues == ()


def test_extract_json_or_raise() -> None:
    assert extract_json_or_raise("Result: [1, 2]") == [1, 2]
    with pytest.raises(LlmmendJsonError) as caught:
        extract_json_or_raise("nothing here")
    assert (caught.value.code, caught.value.issues) == ("not_found", ())
    assert isinstance(caught.value, ValueError)


def test_extract_json_or_raise_carries_schema_issues() -> None:
    with pytest.raises(LlmmendJsonError) as caught:
        extract_json_or_raise('{"name": "Ada", "age": "x"}', model=Person)
    assert caught.value.code == "schema_mismatch"
    assert caught.value.schema_issues is not None
    assert caught.value.schema_issues[0].path == ("age",)
    assert caught.value.at is None


def test_extract_all_json() -> None:
    reply = 'A: {"id": 1} B: [2] C: {"id": "three"}'
    assert extract_all_json(reply) == [{"id": 1}, [2], {"id": "three"}]
    assert extract_all_json(reply, expect="array") == [[2]]

    def int_id(value: Any) -> Any:
        if not isinstance(value, dict) or not isinstance(value.get("id"), int):
            raise SchemaMismatch([SchemaIssue(message="id", path=("id",))])
        return value

    assert extract_all_json(reply, model=int_id) == [{"id": 1}]
    assert extract_all_json('{"id": "4"}', model=int_id, coerce=True) == [{"id": 4}]


def test_expect_filters_candidates() -> None:
    assert extract_json('[1] {"a": 1}', expect="array").value == [1]  # type: ignore[union-attr]
    assert extract_json('[1] {"a": 1}', expect="object").value == {"a": 1}  # type: ignore[union-attr]
    assert extract_json("[1]", expect="object") == JsonFailure(error="not_found", issues=())


class Pending:
    """An awaitable that is not a coroutine: nothing to close."""

    def __await__(self) -> Any:
        yield from ()
        return {"a": 1}


def test_rejects_any_awaitable_in_the_sync_api() -> None:
    with pytest.raises(LlmmendError) as caught:
        extract_json('{"a": 1}', model=lambda value: Pending())
    assert caught.value.code == "async_schema"
    result = run(aextract_json('{"a": 1}', model=lambda value: Pending()))
    assert isinstance(result, JsonOk)
    assert result.value == {"a": 1}
