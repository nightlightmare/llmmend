"""_text.py: JavaScript semantics, and no bare Python character classes in src (ADR 0007)."""

from __future__ import annotations

import importlib
import math
import pkgutil
import re
from pathlib import Path
from typing import Any

import pytest

import llmmend
from llmmend._text import (
    DIGIT,
    DOT,
    WHITESPACE,
    WORD,
    WS,
    js_number_str,
    js_round,
    js_trim,
    js_trim_end,
    js_trim_start,
    utf16_len,
)

SRC = Path(llmmend.__file__).parent


def test_whitespace_is_javascripts() -> None:
    js = {chr(c) for c in (*range(9, 14), 32, 0xA0, 0x1680, *range(0x2000, 0x200B))}
    js |= {"\u2028", "\u2029", "\u202f", "\u205f", "\u3000", "\ufeff"}
    assert set(WHITESPACE) == js
    pattern = re.compile(f"[{WS}]")
    assert {chr(c) for c in range(0x10000) if pattern.match(chr(c))} == js
    assert "\x85" not in WHITESPACE
    assert "\x1c" not in WHITESPACE


def test_digit_word_and_dot() -> None:
    assert re.fullmatch(f"[{DIGIT}]+", "0123456789")
    assert not re.fullmatch(f"[{DIGIT}]", "\u0661")
    assert re.fullmatch(f"[{WORD}]+", "aZ_9")
    assert not re.fullmatch(f"[{WORD}]", "é")
    dot = re.compile(DOT)
    assert [c for c in "\n\r\u2028\u2029\x85a" if dot.match(c)] == ["\x85", "a"]


def test_trims() -> None:
    assert js_trim("\ufeff\u00a0 x \u3000\n") == "x"
    assert js_trim("\x85x\x1c") == "\x85x\x1c"
    assert js_trim_start("  x  ") == "x  "
    assert js_trim_end("  x  ") == "  x"


def test_utf16_len() -> None:
    assert utf16_len("a😀é") == 4


@pytest.mark.parametrize(
    ("x", "rounded"),
    [
        (0.5, 1),
        (1.5, 2),
        (2.5, 3),
        (-0.5, 0),
        (-2.5, -2),
        (-2.6, -3),
        (0.49999999999999994, 0),
        (7, 7),
    ],
)
def test_js_round(x: float, rounded: int) -> None:
    assert js_round(x) == rounded


@pytest.mark.parametrize(
    ("x", "text"),
    [
        (1.0, "1"),
        (-0.0, "0"),
        (1.5, "1.5"),
        (-1.5, "-1.5"),
        (1e21, "1e+21"),
        (1e20, "100000000000000000000"),
        (123456789.125, "123456789.125"),
        (1.5e-7, "1.5e-7"),
        (0.000001, "0.000001"),
        (1e-7, "1e-7"),
        (2.5e-300, "2.5e-300"),
        (1.7976931348623157e308, "1.7976931348623157e+308"),
        (math.nan, "NaN"),
        (math.inf, "Infinity"),
        (-math.inf, "-Infinity"),
        (0.1, "0.1"),
        (100.0, "100"),
    ],
)
def test_js_number_str(x: float, text: str) -> None:
    assert js_number_str(x) == text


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


def test_compiled_patterns_use_no_dot_or_python_classes() -> None:
    found = {
        f"{module.__name__}.{name}": bare
        for module in _modules()
        for name, value in vars(module).items()
        if isinstance(value, re.Pattern) and (bare := _bare(value.pattern))
    }
    assert found == {}


def test_the_pattern_check_finds_what_it_looks_for() -> None:
    assert _bare("a.b") == ["."]
    assert _bare("(x|[\\s])+") == ["CATEGORY_SPACE"]
    assert _bare("\\bx\\d") == ["AT_BOUNDARY", "CATEGORY_DIGIT"]
    assert _bare("(?:y\\w)?") == ["CATEGORY_WORD"]
    assert _bare(DOT + "[^x]") == []
