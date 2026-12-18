"""Linear scaling (design Q76): four times the input takes about 4x the time, 16x if quadratic.

The bound is 8x, as in the TypeScript perf tests: shared CI runners are noisy, and a quadratic
regression still fails it by far. Marked `perf` and left out of the coverage run, where tracing
makes timings meaningless.
"""

from __future__ import annotations

import gc
import time
from collections.abc import Callable

import pytest
from fixtures import FIXTURES

from llmmend.chunk import chunk_text
from llmmend.chunk._split import Mode
from llmmend.json import (
    extract_all_tags,
    extract_code_blocks,
    extract_json,
    extract_tag,
    parse_partial_json,
)
from llmmend.json._parser import parse_json

pytestmark = pytest.mark.perf


def elapsed(run: Callable[[], object]) -> float:
    start = time.perf_counter()
    run()
    return time.perf_counter() - start


def growth(small: str, large: str, run: Callable[[str], object]) -> float:
    """How much longer `large` takes than `small`: best of interleaved runs, without the garbage
    collector's pauses, so that a burst of load on the machine slows both sizes rather than one."""
    best_small = best_large = float("inf")
    gc.collect()
    gc.disable()
    try:
        for _ in range(5):
            best_small = min(best_small, elapsed(lambda: run(small)))
            best_large = min(best_large, elapsed(lambda: run(large)))
    finally:
        gc.enable()
    # Below a millisecond, timer noise dominates: compare at least that much work.
    return best_large / max(best_small, 1e-3)


def expect_linear(
    make: Callable[[int], str], run: Callable[[str], object], size: int = 25_000
) -> None:
    small, large = make(size), make(4 * size)
    run(small)
    run(large)
    # Linear code measures about 4x and sometimes passes 8x on a loaded machine; quadratic code
    # measures about 16x every time. So one attempt of three under the bound is enough.
    ratios = []
    for _ in range(3):
        ratios.append(growth(small, large, run))
        if ratios[-1] < 8:
            return
    shown = ", ".join(f"{r:.1f}x" for r in ratios)
    raise AssertionError(f"four times the input took {shown} the time")


REPLIES = {
    "markdown links": lambda n: "[link](https://example.com) " * (n // 28) + '{"found": true}',
    "unmatched brackets": lambda n: "[[[[{{{{" * (n // 8),
    "brackets in prose": lambda n: "see [1], {x} and [y]. " * (n // 22),
    "one cut-off string": lambda n: '{"a": "' + "x" * n,
    "nested starts": lambda n: '[{"a": [' * (n // 8),
    "wide array": lambda n: "[" + "0," * (n // 2) + "0]",
    "many escapes": lambda n: '{"a": "' + "\\n" * (n // 2) + '"}',
    "many keys": lambda n: "{" + '"k":1,' * (n // 6) + '"k":1}',
    "single quotes and comments": lambda n: "{'k': 'v', // c\n" * (n // 16),
}


@pytest.mark.parametrize("make", REPLIES.values(), ids=REPLIES.keys())
def test_extract_json_scales_linearly(make: Callable[[int], str]) -> None:
    expect_linear(make, extract_json)


@pytest.mark.parametrize("make", REPLIES.values(), ids=REPLIES.keys())
def test_parse_partial_json_scales_linearly(make: Callable[[int], str]) -> None:
    expect_linear(make, parse_partial_json)


def test_parse_json_scales_linearly_on_deep_nesting() -> None:
    expect_linear(lambda n: "[" * n, lambda t: parse_json(t, repair="full"))


TAGS = {
    "an unclosed tag with many attributes": lambda n: "<answer" + " a=1" * (n // 4),
    "many opening tags": lambda n: "<answer>" * (n // 8),
    "many closed tags": lambda n: "<a>x</a>" * (n // 8),
    "many code fences": lambda n: "```\n<a>x</a>\n```\n" * (n // 18),
    "angle brackets in prose": lambda n: "a < b and c<d " * (n // 14),
}


@pytest.mark.parametrize("make", TAGS.values(), ids=TAGS.keys())
def test_tags_scale_linearly(make: Callable[[int], str]) -> None:
    expect_linear(make, lambda t: extract_tag(t, "answer"))
    expect_linear(make, extract_all_tags)


BLOCKS = {
    "many small blocks": lambda n: "```js\nx\n```\n" * (n // 13),
    "one unclosed block": lambda n: "```js\n" + "x = 1\n" * (n // 6),
    "fence-like lines": lambda n: "``\n`` `\n" * (n // 8),
}


@pytest.mark.parametrize("make", BLOCKS.values(), ids=BLOCKS.keys())
def test_code_blocks_scale_linearly(make: Callable[[int], str]) -> None:
    expect_linear(make, extract_code_blocks)


CORPUS = (FIXTURES / "chunk" / "repo" / "README.md.txt").read_text("utf-8")


def corpus(n: int) -> str:
    """`n` characters of Markdown prose, code fences and tables: the README over and over."""
    return (CORPUS * (n // len(CORPUS) + 1))[:n]


def test_chunk_text_scales_linearly_up_to_a_megabyte() -> None:
    expect_linear(corpus, lambda t: chunk_text(t, max_tokens=300), size=250_000)


def test_chunk_text_scales_linearly_in_markdown_mode() -> None:
    # Every cut is checked against the protected blocks: a binary search, not a scan.
    expect_linear(corpus, lambda t: chunk_text(t, max_tokens=300, mode="markdown"), size=62_500)


@pytest.mark.parametrize("mode", ["text", "markdown"])
def test_chunk_text_with_overlap_scales_linearly(mode: Mode) -> None:
    # Overlap counts many candidate starts per chunk: about ten times the work, still linear.
    run = lambda t: chunk_text(t, max_tokens=300, overlap=20, mode=mode)  # noqa: E731
    expect_linear(corpus, run, size=12_500)


def test_chunk_text_scales_linearly_on_text_without_separators() -> None:
    # One long word: only grapheme clusters are left to cut at.
    expect_linear(lambda n: "x" * n, lambda t: chunk_text(t, max_tokens=300), size=25_000)
