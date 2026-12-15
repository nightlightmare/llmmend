"""Import isolation (ADR 0004)."""

from __future__ import annotations

import isolation
import pytest
from isolation import loaded, problems


def test_imports_load_only_what_they_may() -> None:
    assert problems() == []


def test_the_root_loads_no_submodule() -> None:
    assert [m for m in loaded("llmmend") if m.startswith("llmmend")] == ["llmmend"]


def test_json_loads_only_errors_and_text() -> None:
    own = sorted(m for m in loaded("llmmend.json") if m.startswith("llmmend"))
    assert [m for m in own if not m.startswith("llmmend.json")] == [
        "llmmend",
        "llmmend._errors",
        "llmmend._text",
    ]


def test_touching_every_name_loads_json() -> None:
    assert "llmmend.json" in loaded("llmmend", touch_all=True)


def test_the_check_reports_what_it_forbids(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(isolation.ALLOWED, "llmmend.json", {"llmmend._text"})
    monkeypatch.setattr(isolation, "FORBIDDEN", ("dataclasses",))
    found = isolation.problems()
    assert any("llmmend._errors" in p for p in found)
    assert any("'dataclasses'" in p for p in found)
