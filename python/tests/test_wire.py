"""to_wire: the JSON shape of the TypeScript package (ADR 0006)."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType

from llmmend import to_wire
from llmmend.json import Issue, JsonFailure, JsonOk, SchemaIssue, TagNotFound


@dataclass(frozen=True, kw_only=True)
class Later:
    type: str = field(default="later", init=False)
    retry_after: float | None = None
    args_delta: tuple[str, ...] = ()
    flags: list[int] = field(default_factory=list)


def test_camel_case_keys_and_renames() -> None:
    issue = Issue(code="coerced", path=("a", 0), from_type="string", to_type="number")
    assert to_wire(issue) == {"code": "coerced", "path": ["a", 0], "from": "string", "to": "number"}
    assert to_wire(SchemaIssue(message="m")) == {"message": "m"}


def test_discriminants_stay_and_defaults_go() -> None:
    assert to_wire(TagNotFound()) == {"ok": False, "error": "not_found"}
    assert to_wire(JsonFailure(error="not_found", issues=())) == {
        "ok": False,
        "error": "not_found",
        "issues": [],
    }
    assert to_wire(JsonOk(value=None, repaired=False, issues=(), raw="null")) == {
        "ok": True,
        "value": None,
        "repaired": False,
        "issues": [],
        "raw": "null",
    }


def test_seconds_become_milliseconds() -> None:
    assert to_wire(Later(retry_after=1.5)) == {"type": "later", "retryAfter": 1500}
    assert to_wire(Later(retry_after=0.0015)) == {"type": "later", "retryAfter": 1.5}
    assert to_wire(Later(args_delta=("x",), flags=[1])) == {
        "type": "later",
        "argsDelta": ["x"],
        "flags": [1],
    }


def test_containers_and_other_values() -> None:
    assert to_wire({"k": (1, MappingProxyType({"a": Later()}))}) == {
        "k": [1, {"a": {"type": "later"}}]
    }
    assert to_wire(Later) is Later
    assert to_wire("text") == "text"
