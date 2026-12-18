"""Import isolation (ADR 0004) and no bare Python character classes in src (ADR 0007)."""

from __future__ import annotations

import importlib
import pkgutil
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import isolation
import pytest
from isolation import loaded, problems

import llmmend
from llmmend._text import DOT

SRC = Path(llmmend.__file__).parent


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


def test_chunk_loads_only_text() -> None:
    own = sorted(m for m in loaded("llmmend.chunk") if m.startswith("llmmend"))
    assert [m for m in own if not m.startswith("llmmend.chunk")] == ["llmmend", "llmmend._text"]


@pytest.mark.parametrize(
    ("target", "shared"),
    [
        ("llmmend.prompt", ["llmmend", "llmmend._text"]),
        ("llmmend.cost", ["llmmend", "llmmend._usage"]),
        ("llmmend.retry", ["llmmend"]),
    ],
)
def test_small_modules_load_only_their_shared_files(target: str, shared: list[str]) -> None:
    own = sorted(m for m in loaded(target) if m.startswith("llmmend"))
    assert own == sorted([*shared, target])


def test_retry_loads_email_only_for_a_date() -> None:
    assert isolation.email_is_lazy()


def test_touching_every_name_loads_every_module() -> None:
    modules = loaded("llmmend", touch_all=True)
    for module in ("json", "sse", "chunk", "prompt", "cost", "retry"):
        assert f"llmmend.{module}" in modules


def test_the_check_reports_what_it_forbids(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(isolation.ALLOWED, "llmmend.json", {"llmmend._text"})
    monkeypatch.setattr(isolation, "FORBIDDEN", ("dataclasses",))
    monkeypatch.setattr(isolation, "EMAIL_PROBE", "print('True True')")
    found = isolation.problems()
    assert any("llmmend._errors" in p for p in found)
    assert any("'dataclasses'" in p for p in found)
    assert any("loads email" in p for p in found)


# Escapes that mean something else in Python than in JavaScript: written outside _text.py they
# would silently change behaviour.
BARE = re.compile(r"(?<!\\)\\[sdwbSDWB]")


def test_sources_use_no_bare_character_classes() -> None:
    found = [
        f"{path.relative_to(SRC)}:{n}"
        for path in SRC.rglob("*.py")
        if path.name != "_text.py"
        for n, line in enumerate(path.read_text("utf-8").splitlines(), 1)
        if BARE.search(line)
    ]
    assert found == []


def _modules() -> list[Any]:
    names = [m.name for m in pkgutil.walk_packages([str(SRC)], "llmmend.")]
    return [importlib.import_module(name) for name in ["llmmend", *names]]


def _bare(pattern: str) -> list[str]:
    """What `pattern` uses of `.` and the categories `\\s`, `\\d`, `\\w`, `\\b`."""
    parser: Any = importlib.import_module("re._parser")
    found: list[str] = []

    def walk(items: Any) -> None:
        for op, arg in items:
            name = str(op)
            if name == "ANY":
                found.append(".")
            elif name == "IN":
                found.extend(str(a) for o, a in arg if str(o) == "CATEGORY")
            elif name == "AT" and "BOUNDARY" in str(arg):
                found.append(str(arg))
            elif isinstance(arg, tuple | list):
                for part in arg:
                    if isinstance(part, parser.SubPattern):
                        walk(part)
                    elif isinstance(part, tuple | list):
                        for sub in part:
                            if isinstance(sub, parser.SubPattern):
                                walk(sub)
            if isinstance(arg, parser.SubPattern):
                walk(arg)

    walk(parser.parse(pattern))
    return found


def _patterns(value: Any) -> list[re.Pattern[str]]:
    """The compiled patterns in a module-level value, looking into dicts, tuples and lists."""
    if isinstance(value, re.Pattern):
        return [value]
    if isinstance(value, Mapping):
        return [p for item in value.values() for p in _patterns(item)]
    if isinstance(value, tuple | list | frozenset | set):
        return [p for item in value for p in _patterns(item)]
    return []


def test_compiled_patterns_use_no_dot_or_python_classes() -> None:
    found = {
        f"{module.__name__}.{name}": bare
        for module in _modules()
        for name, value in vars(module).items()
        for pattern in _patterns(value)
        if (bare := _bare(pattern.pattern))
    }
    assert found == {}


def test_the_pattern_walk_looks_into_containers() -> None:
    dot, digit = re.compile("."), re.compile("[0-9]")
    assert _patterns({"a": (dot, [digit])}) == [dot, digit]
    assert _patterns("x") == []


def test_the_pattern_check_finds_what_it_looks_for() -> None:
    assert _bare("a.b") == ["."]
    assert _bare("(x|[\\s])+") == ["CATEGORY_SPACE"]
    assert _bare("\\bx\\d") == ["AT_BOUNDARY", "CATEGORY_DIGIT"]
    assert _bare("(?:y\\w)?") == ["CATEGORY_WORD"]
    assert _bare(DOT + "[^x]") == []
