"""json/_scanner.py, which must stay at 100 % line and branch coverage."""

from __future__ import annotations

import math
import sys

import pytest

from llmmend.json._scanner import (
    ScannedString,
    StringProgress,
    scan_number,
    scan_string,
    scan_word,
    skip_comment,
    skip_whitespace,
    to_number,
)


def test_skip_whitespace_skips_space_tab_lf_cr_only() -> None:
    assert skip_whitespace(" \t\r\n x", 0) == 5


@pytest.mark.parametrize("text", ["\u00a0", "\u2028", "\ufeff", "\v", "\f", "\x85"])
def test_skip_whitespace_leaves_other_spaces(text: str) -> None:
    assert skip_whitespace(text, 0) == 0


def test_skip_whitespace_stops_at_the_end() -> None:
    assert skip_whitespace("   ", 0) == 3


@pytest.mark.parametrize(
    ("text", "end"),
    [
        ("// note\n1", 7),
        ("// note\r\n1", 7),
        ("// to the end", 13),
        ("/* a */1", 7),
        ("/* multi\nline */1", 16),
        ("/* unterminated", 15),
        ("/", 1),
    ],
)
def test_skip_comment(text: str, end: int) -> None:
    assert skip_comment(text, 0) == end


@pytest.mark.parametrize("text", ["/x", "/ ", "a", ""])
def test_skip_comment_leaves_other_text(text: str) -> None:
    assert skip_comment(text, 0) == -1


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ('""', ""),
        ('"plain"', "plain"),
        ('"Привет 🌊"', "Привет 🌊"),
        ('"\\" \\\\ \\/ \\b \\f \\n \\r \\t"', '" \\ / \x08 \x0c \n \r \t'),
        ('"\\u0041\\u00e9\\u4E2D"', "Aé中"),
        ('"\\ud83c\\udf0a"', "🌊"),
        ('"\\ud800"', "\ud800"),
        ('"\\udf0a\\ud83c"', "\udf0a\ud83c"),
        ('"a\\nb\\tc"', "a\nb\tc"),
        ('"it\'s"', "it's"),
        ('"\x7f "', "\x7f "),
    ],
)
def test_scan_string(text: str, value: str) -> None:
    assert scan_string(text + " rest", 0) == (ScannedString(value, True, -1), len(text))


@pytest.mark.parametrize(
    ("text", "pos"),
    [
        ('"\\x"', 1),
        ('"\\\'"', 1),
        ('"\\u12G4"', 1),
        ('"\\u1G"', 1),
        ('"a\nb"', 2),
        ('"a\x00"', 2),
    ],
)
def test_scan_string_rejects(text: str, pos: int) -> None:
    assert scan_string(text, 0) == (None, pos)


@pytest.mark.parametrize(
    ("text", "value", "resume_at"),
    [
        ('"unterminated', "unterminated", 13),
        ('"ab\\', "ab", 3),
        ('"ab\\u12', "ab", 3),
        ('"ab\\u', "ab", 3),
        ('"a\\nb', "a\nb", 5),
        ('"\\ud83c', "\ud83c", 7),
    ],
)
def test_scan_string_cut_off(text: str, value: str, resume_at: int) -> None:
    assert scan_string(text, 0) == (ScannedString(value, False, -1, resume_at), len(text))


@pytest.mark.parametrize(
    ("cut", "full", "value"),
    [
        ('"ab\\', 'ab\\ncd"', "ab\ncd"),
        ('"ab\\u12', 'ab\\u1234"', "abሴ"),
        ('"ab', 'abcd\\"e"', 'abcd"e'),
        ('"\\ud83c', '\\ud83c\\udf0a"', "🌊"),
    ],
)
def test_scan_string_goes_on(cut: str, full: str, value: str) -> None:
    first, _ = scan_string(cut, 0)
    assert first is not None
    assert first.resume_at is not None
    progress = StringProgress(first.value, first.resume_at, first.control_at)
    assert scan_string(f'"{full}', 0, '"', False, progress) == (
        ScannedString(value, True, -1),
        len(full) + 1,
    )


def test_scan_single_quoted_strings() -> None:
    assert scan_string("'it\\'s \"ok\"' rest", 0, "'") == (
        ScannedString('it\'s "ok"', True, -1),
        12,
    )


def test_scan_string_keeps_control_characters_when_lenient() -> None:
    assert scan_string('"a\nb\tc"', 0, '"', True) == (ScannedString("a\nb\tc", True, 2), 7)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("0", 0),
        ("-0", 0),
        ("7", 7),
        ("-12", -12),
        ("3.25", 3.25),
        ("1e3", 1000.0),
        ("1E+3", 1000.0),
        ("2.5e-1", 0.25),
        ("1e400", math.inf),
        ("-0.0", -0.0),
        ("12345678901234567890", 12345678901234567890),
    ],
)
def test_scan_number(text: str, value: float) -> None:
    got, pos = scan_number(text + ",", 0)
    assert (got, pos) == (value, len(text))
    assert type(got) is type(value)


def test_scan_number_stops_after_a_leading_zero() -> None:
    assert scan_number("012", 0) == (0, 1)


@pytest.mark.parametrize(
    ("text", "pos"),
    [("-", 1), ("-a", 1), (".5", 0), ("1.", 2), ("1.e3", 2), ("1e", 2), ("1e+", 3), ("", 0)],
)
def test_scan_number_rejects(text: str, pos: int) -> None:
    assert scan_number(text, 0) == (None, pos)


def test_huge_integers_become_infinite_floats() -> None:
    digits = sys.get_int_max_str_digits()
    assert to_number("9" * (digits + 1)) == math.inf
    assert to_number("-" + "9" * (digits + 1)) == -math.inf
    assert to_number("9" * digits) == int("9" * digits)


def test_no_integer_limit() -> None:
    before = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(0)
    try:
        assert to_number("9" * 5000) == int("9" * 5000)
    finally:
        sys.set_int_max_str_digits(before)


def test_scan_word() -> None:
    assert scan_word("xtrue", 1, "true") == 5
    assert scan_word("tru", 0, "true") == -1
