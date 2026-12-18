"""`chunk_text`: split a text at the coarsest separators that fit a token budget."""

from __future__ import annotations

import re
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, TypeAlias

from llmmend._text import DOT, WS, js_trim
from llmmend.chunk._graphemes import grapheme_boundaries
from llmmend.chunk._tokens import Tokenizer, estimate_tokens

Separator: TypeAlias = "str | re.Pattern[str]"
Mode = Literal["text", "markdown"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Chunk:
    """One piece of a text, cut to fit a token budget: `text == source[start:end]`.

    `oversized` is set when no separator could cut the chunk below `max_tokens` (with the default
    separators, a single grapheme cluster). `headings` (markdown mode only) are the headings in
    effect where the chunk's own text starts, after the Overlap, outermost first.
    """

    text: str
    start: int
    end: int
    tokens: int
    index: int
    oversized: bool = False
    headings: tuple[str, ...] | None = None


# A sentence ends at `.`, `!`, `?` or `…` followed by whitespace, or right after an ideographic
# full stop or a fullwidth `!` or `?` (U+3002, U+FF01, U+FF1F).
_SENTENCE = re.compile(f"(?<=[.!?\u2026])[{WS}]+|(?<=[\u3002\uff01\uff1f])")
_TEXT_SEPARATORS: tuple[Separator, ...] = ("\n\n", "\n", _SENTENCE, " ", "")
# Cut before a heading, so each section starts its chunk.
_MARKDOWN_SEPARATORS: tuple[Separator, ...] = (
    re.compile("\n(?=# )"),
    re.compile("\n(?=## )"),
    re.compile("\n(?=### )"),
    re.compile("\n(?=#### )"),
    *_TEXT_SEPARATORS,
)
# Inside a code fence or table that does not fit: lines, then grapheme clusters.
_BLOCK_SEPARATORS: tuple[Separator, ...] = ("\n", "")


def _cuts(text: str, start: int, end: int, separator: Separator) -> list[int]:
    """Where `separator` cuts `text` strictly between `start` and `end`; a cut follows it."""
    if separator == "":
        return grapheme_boundaries(text, start, end)[1:-1]
    found: list[int] = []
    if isinstance(separator, str):
        i = text.find(separator, start)
        while i != -1 and i < end:
            cut = i + len(separator)
            if cut < end:
                found.append(cut)
            i = text.find(separator, cut)
        return found
    # No `endpos`: lookarounds see the whole text, as with `lastIndex` in JavaScript. After an
    # empty match the search moves on one character, as JavaScript's loop does.
    pos = start
    while pos <= len(text) and (m := separator.search(text, pos)) and m.start() < end:
        cut = m.end()
        if start < cut < end:
            found.append(cut)
        pos = cut + 1 if m.start() == cut else cut
    return found


# JavaScript's `^` with the `m` flag: also after `\r`, U+2028 and U+2029.
_BOL = "(?<![^\\n\\r\\u2028\\u2029])"
_ANY = "[\\x00-\\U0010ffff]"
# A fence runs to its closing line or the end of the text; a table is a run of `|` lines.
_FENCES = re.compile(
    f"{_BOL} {{0,3}}(`{{3,}}|~{{3,}})[^\\n]*\\n{_ANY}*?(?:{_BOL} {{0,3}}\\1[^\\n]*|\\Z)"
    f"|(?:{_BOL} {{0,3}}\\|[^\\n]*(?:\\n|\\Z))+"
)


def _protected_blocks(text: str) -> list[tuple[int, int]]:
    """Code fences and tables, as [start, end) ranges."""
    return [m.span() for m in _FENCES.finditer(text)]


# ATX: up to three spaces, 1-6 `#`, then the text; a closing run of `#` after a space is dropped.
_ATX = re.compile(f" {{0,3}}(#{{1,6}})(?:[ \\t]+({DOT}*?))?(?:[ \\t]+#+)?[ \\t]*\\Z")
# Setext: a line of `=` (level 1) or `-` (level 2) under a line of text.
_SETEXT = re.compile(" {0,3}(=+|-+)[ \\t]*\\Z")


def _headings_of(text: str, blocks: list[tuple[int, int]]) -> list[tuple[int, int, str]]:
    """The ATX and setext headings outside fenced code blocks, in order.

    Each is (where its line starts, level, text); a setext heading starts at its text line.
    """
    found: list[tuple[int, int, str]] = []
    block = 0
    at = 0
    previous: tuple[int, str] | None = None
    for raw in text.split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        # Lines and protected blocks both come in text order: one pass over each.
        while block < len(blocks) and blocks[block][1] <= at:
            block += 1
        fenced = block < len(blocks) and blocks[block][0] <= at
        atx = None if fenced else _ATX.match(line)
        setext = None if fenced else _SETEXT.match(line)
        if atx:
            found.append((at, len(atx[1]), atx[2] or ""))
        elif setext and previous and js_trim(previous[1]) and not _ATX.match(previous[1]):
            found.append((previous[0], 1 if setext[1][0] == "=" else 2, js_trim(previous[1])))
        previous = None if fenced else (at, line)
        at += len(raw) + 1
    return found


def chunk_text(
    text: str,
    /,
    *,
    max_tokens: int,
    overlap: int = 0,
    count_tokens: Callable[[str], int] | None = None,
    tokenizer: Tokenizer = "o200k",
    separators: Sequence[Separator] | None = None,
    mode: Mode = "text",
) -> list[Chunk]:
    """Splits `text` into chunks of at most `max_tokens` tokens at the coarsest separators that fit.

    `overlap` tokens from the end of the previous chunk are repeated, cut at a separator.
    `count_tokens` defaults to `estimate_tokens` for `tokenizer`. `separators` are tried in order,
    coarsest first (`str` or compiled patterns; `""` splits between grapheme clusters). `markdown`
    mode starts chunks at headings, keeps code fences and tables whole if they fit, and gives each
    chunk its heading path.

    >>> [c.text for c in chunk_text("One. Two. Three.", max_tokens=4)]
    ['One. Two. ', 'Three.']
    """
    if count_tokens is None:
        count_tokens = _estimator(tokenizer)
    counter = count_tokens
    if separators is None:
        separators = _MARKDOWN_SEPARATORS if mode == "markdown" else _TEXT_SEPARATORS
    blocks = _protected_blocks(text) if mode == "markdown" else []

    def count(start: int, end: int) -> int:
        return counter(text[start:end])

    block_starts = [s for s, _ in blocks]

    def in_block(cut: int) -> bool:
        # Blocks are sorted and disjoint: only the last one starting before `cut` can hold it.
        i = bisect_left(block_starts, cut) - 1
        return i >= 0 and cut < blocks[i][1]

    # Pieces small enough to fit (or indivisible), each ending right after a separator.
    starts: list[int] = []
    ends: list[int] = []
    sizes: list[int] = []

    def split(start: int, end: int, levels: Sequence[Separator], guard: bool) -> None:
        tokens = count(start, end)
        if tokens > max_tokens:
            for level, separator in enumerate(levels):
                at = [c for c in _cuts(text, start, end, separator) if not guard or not in_block(c)]
                if not at:
                    continue
                bounds = [start, *at, end]
                for i in range(1, len(bounds)):
                    split(bounds[i - 1], bounds[i], levels[level + 1 :], guard)
                return
            # Only a protected block is left: split it by lines after all.
            if guard:
                split(start, end, _BLOCK_SEPARATORS, False)
                return
        starts.append(start)
        ends.append(end)
        sizes.append(tokens)

    if text:
        split(0, len(text), separators, len(blocks) > 0)

    headings = _headings_of(text, blocks) if mode == "markdown" else None
    # The heading path, kept by level while chunks advance through the text.
    path: list[str | None] = []
    next_heading = 0
    chunks: list[Chunk] = []
    first = 0
    while first < len(starts):
        # Merge greedily by summed counts, then check the real count of the merged text.
        last = first
        total = sizes[first]
        while last + 1 < len(starts) and total + sizes[last + 1] <= max_tokens:
            last += 1
            total += sizes[last]
        tokens = count(starts[first], ends[last])
        while tokens > max_tokens and last > first:
            last -= 1
            tokens = count(starts[first], ends[last])
        end = ends[last]
        start = starts[first]
        # Overlap: the longest end of the previous chunk that fits both budgets, cut at a
        # separator (the coarsest on a tie; between grapheme clusters only if nothing else fits).
        # Cuts lie strictly inside the previous chunk, so it is never repeated whole.
        overlap_start = start
        for separator in separators if overlap > 0 and chunks else ():
            if separator == "" and overlap_start < start:
                break
            at = [c for c in _cuts(text, chunks[-1].start, start, separator) if not in_block(c)]
            for cut in reversed(at):
                if count(cut, start) > overlap:
                    break
                with_overlap = count(cut, end)
                if with_overlap > max_tokens:
                    break
                if cut < overlap_start:
                    overlap_start = cut
                    tokens = with_overlap
        path_now: tuple[str, ...] | None = None
        if headings is not None:
            # Every heading up to where the chunk's own text starts, including one it starts with.
            while next_heading < len(headings) and headings[next_heading][0] <= start:
                _, level, heading = headings[next_heading]
                del path[level - 1 :]
                path.extend([None] * (level - 1 - len(path)))
                path.append(heading)
                next_heading += 1
            path_now = tuple(h for h in path if h is not None)
        chunks.append(
            Chunk(
                text=text[overlap_start:end],
                start=overlap_start,
                end=end,
                tokens=tokens,
                index=len(chunks),
                oversized=tokens > max_tokens,
                headings=path_now,
            )
        )
        first = last + 1
    return chunks


def _estimator(tokenizer: Tokenizer) -> Callable[[str], int]:
    def count(text: str) -> int:
        return estimate_tokens(text, tokenizer=tokenizer)

    return count
