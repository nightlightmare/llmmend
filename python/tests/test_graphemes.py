"""Grapheme clusters against Unicode's own test file, and against CPython 3.15 (ADR 0007)."""

from __future__ import annotations

import sys
import unicodedata
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from llmmend.chunk import _graphemes
from llmmend.chunk._graphemes import grapheme_boundaries, graphemes
from llmmend.chunk._graphemes_data import GCB, STARTS, UNICODE_VERSION, VALUES

TEST_FILE = Path(__file__).parent / "data" / "GraphemeBreakTest.txt"


def conformance() -> list[tuple[str, list[int], str]]:
    """Each line of GraphemeBreakTest.txt: the text, its boundaries, the line itself."""
    cases = []
    for line in TEST_FILE.read_text("utf-8").splitlines():
        spec = line.split("#", 1)[0].strip()
        if not spec:
            continue
        text, bounds = "", []
        for token in spec.split():
            if token == "\u00f7":  # ÷, a break
                bounds.append(len(text))
            elif token != "\u00d7":  # no break
                text += chr(int(token, 16))
        cases.append((text, bounds, line))
    return cases


CASES = conformance()


def test_the_test_file_is_the_tables_version() -> None:
    assert TEST_FILE.read_text("utf-8").startswith(f"# GraphemeBreakTest-{UNICODE_VERSION}.txt")
    assert UNICODE_VERSION == "17.0.0"
    assert len(CASES) > 700


@pytest.mark.parametrize(("text", "bounds", "line"), CASES, ids=[str(i) for i in range(len(CASES))])
def test_conformance(text: str, bounds: list[int], line: str) -> None:
    assert grapheme_boundaries(text, 0, len(text)) == bounds, line


@pytest.mark.parametrize(("text", "bounds", "line"), CASES[::7])
def test_conformance_inside_a_longer_text(text: str, bounds: list[int], line: str) -> None:
    # The segment is cut out of its surroundings: the text around it changes nothing.
    padded = "\r\nक" + text + "‍\U0001f600"
    assert grapheme_boundaries(padded, 3, 3 + len(text)) == [3 + b for b in bounds], line


def test_the_numbers_match_the_table_names() -> None:
    names = ["OTHER", "CR", "LF", "CONTROL", "EXTEND", "ZWJ", "RI", "PREPEND"]
    names += ["SPACING_MARK", "L", "V", "T", "LV", "LVT"]
    assert [getattr(_graphemes, n) for n in names] == list(range(len(GCB)))
    assert GCB[_graphemes.RI] == "Regional_Indicator"
    assert len(STARTS) == len(VALUES)
    assert list(STARTS) == sorted(set(STARTS))
    assert STARTS[0] == 0


def test_empty_and_reversed_ranges() -> None:
    assert grapheme_boundaries("abc", 1, 1) == []
    assert grapheme_boundaries("abc", 2, 1) == []
    assert graphemes("") == []


def test_splits_clusters() -> None:
    family = "\U0001f468‍\U0001f469‍\U0001f467"
    flags = "\U0001f1fa\U0001f1e6\U0001f1fa\U0001f1f8\U0001f1fa"
    assert graphemes("a" + family + "b") == ["a", family, "b"]
    assert graphemes(flags) == [flags[:2], flags[2:4], flags[4:]]
    assert graphemes("é\r\nक्ष") == ["é", "\r\n", "क्ष"]
    assert graphemes("각") == ["각"]


def test_ascii_takes_the_fast_path(monkeypatch: pytest.MonkeyPatch) -> None:
    looked_up: list[str] = []
    value = _graphemes._value

    def spy(ch: str) -> int:
        looked_up.append(ch)
        return value(ch)

    monkeypatch.setattr(_graphemes, "_value", spy)
    text = "The quick brown fox. " * 50_000
    assert len(text) > 1_000_000
    bounds = grapheme_boundaries(text, 0, len(text))
    assert bounds == list(range(len(text) + 1))
    # The first character and the last of the one run: no per-character lookups.
    assert len(looked_up) == 2


cross_check = pytest.mark.skipif(
    sys.version_info < (3, 15) or unicodedata.unidata_version != UNICODE_VERSION,
    reason=f"unicodedata.iter_graphemes with Unicode {UNICODE_VERSION} (CPython 3.15+)",
)

interesting = st.sampled_from(
    [
        "a",
        " ",
        "\r",
        "\n",
        "́",
        "‍",
        "क",
        "्",
        "ि",
        "؀",
        "ᄀ",
        "ᅡ",
        "ᆨ",
        "가",
        "각",
        "\U0001f1fa",
        "\U0001f468",
        "❤",
        "️",
        "\U0001f3fb",
        "­",
    ]
)


@cross_check
@given(st.lists(interesting | st.characters(codec="utf-8"), max_size=30).map("".join))
def test_matches_cpython(text: str) -> None:  # pragma: no cover (3.15+ only)
    iter_graphemes = getattr(unicodedata, "iter_graphemes")  # noqa: B009 (3.15+)
    expected = [0, *(segment.end for segment in iter_graphemes(text))] if text else []
    assert grapheme_boundaries(text, 0, len(text)) == expected
