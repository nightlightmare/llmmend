"""Token scanners for the JSON parser core.

Each takes the text and a position and returns where scanning stopped. Runs of plain characters
are skipped with linear regular expressions (no nested quantifiers, no backtracking), which keeps
time linear in the input, as the character loops of the TypeScript scanner do (design Q36).
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass

_WHITESPACE = re.compile("[ \t\n\r]*")
_DIGITS = re.compile("[0-9]*")
_HEX4 = re.compile("[0-9a-fA-F]{4}")
_HEX = re.compile("[0-9a-fA-F]*")
_LINE_END = re.compile("[\n\r]")
# Plain string content: anything but the quote, a backslash or a control character.
_PLAIN = {
    '"': re.compile('[^"\\\\\x00-\x1f]*'),
    "'": re.compile("[^'\\\\\x00-\x1f]*"),
}
_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\x08",
    "f": "\x0c",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}


def skip_whitespace(text: str, pos: int) -> int:
    """Skip JSON whitespace (space, tab, LF, CR) and return the position after it."""
    return _WHITESPACE.match(text, pos).end()  # type: ignore[union-attr]  # `*` always matches


def skip_comment(text: str, pos: int) -> int:
    """Skip one `//` or `/* */` comment at `pos`, returning the position after it, or -1.

    An unterminated block comment, or a `/` that is the last character, runs to the end of the
    text (a Truncation).
    """
    if not text.startswith("/", pos):
        return -1
    if pos + 1 == len(text):
        return len(text)
    following = text[pos + 1]
    if following == "/":
        m = _LINE_END.search(text, pos + 2)
        return len(text) if m is None else m.start()
    if following == "*":
        close = text.find("*/", pos + 2)
        return len(text) if close == -1 else close + 2
    return -1


@dataclass(slots=True)
class StringProgress:
    """A cut-off string to go on with: what it holds up to `resume_at`."""

    value: str
    resume_at: int
    control_at: int


@dataclass(slots=True)
class ScannedString:
    """A scanned string.

    `terminated` is false when the text ended before the closing quote; `value` then holds what
    was there and `resume_at` is where scanning goes on once more text arrives (for a cut-off
    escape, its backslash). `control_at` is the first raw control character (lenient only), or -1.
    """

    value: str
    terminated: bool
    control_at: int
    resume_at: int | None = None


def _pairs(value: str) -> str:
    """Join escaped surrogate pairs into one character, as UTF-16 does; lone ones stay."""
    return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")


def scan_string(
    text: str,
    pos: int,
    quote: str = '"',
    lenient: bool = False,
    resume: StringProgress | None = None,
) -> tuple[ScannedString | None, int]:
    r"""Scan a quoted string starting at the opening `quote`; return it and the position after.

    Returns `None` and the offending position on an invalid escape, or on a raw control character
    unless `lenient`. A string the text cuts off (even mid-escape) comes back with
    `terminated=False` and the end of the text. `\'` is a valid escape inside `'...'`. With
    `resume`, goes on with a string an earlier scan of a shorter text cut off.
    """
    end = len(text)
    plain = _PLAIN[quote]
    if resume is None:
        i = pos + 1
        parts: list[str] = []
        control_at = -1
    else:
        i = resume.resume_at
        parts = [resume.value]
        control_at = resume.control_at
    resume_at = end
    surrogates = False
    while True:
        j = plain.match(text, i).end()  # type: ignore[union-attr]  # `*` always matches
        if j > i:
            parts.append(text[i:j])
            i = j
        if i >= end:
            break
        ch = text[i]
        if ch == quote:
            value = "".join(parts)
            return ScannedString(_pairs(value) if surrogates else value, True, control_at), i + 1
        if ch == "\\":
            esc = text[i + 1 : i + 2]
            simple = _ESCAPES.get(esc)
            if simple is None and quote == "'" and esc == "'":
                simple = "'"
            if simple is not None:
                parts.append(simple)
                i += 2
            elif esc == "u":
                m = _HEX4.match(text, i + 2)
                if m is None:
                    if _HEX.match(text, i + 2).end() != end:  # type: ignore[union-attr]
                        return None, i
                    resume_at = i  # cut off inside \uXXXX: drop the partial escape
                    break
                code = int(m.group(), 16)
                surrogates = surrogates or 0xD800 <= code <= 0xDFFF
                parts.append(chr(code))
                i += 6
            elif i + 1 >= end:
                resume_at = i  # cut off right after the backslash
                break
            else:
                return None, i
            continue
        # A raw control character.
        if not lenient:
            return None, i
        if control_at < 0:
            control_at = i
        parts.append(ch)
        i += 1
    value = "".join(parts)
    return ScannedString(_pairs(value) if surrogates else value, False, control_at, resume_at), end


def to_number(literal: str) -> int | float:
    """A JSON number literal as `json.loads` reads it: integers exact, the rest `float`.

    An integer literal longer than Python's integer string limit becomes a float (infinite),
    which is what JavaScript gives, instead of raising.
    """
    if "." in literal or "e" in literal or "E" in literal:
        return float(literal)
    limit = sys.get_int_max_str_digits()  # 0: no limit
    if limit and len(literal.lstrip("-")) > limit:
        return float(literal)
    return int(literal)


def scan_number(text: str, pos: int) -> tuple[int | float | None, int]:
    """Scan `-?(0|[1-9][0-9]*)(.[0-9]+)?([eE][+-]?[0-9]+)?` at `pos`.

    Returns the value and the position after it, or `None` and the first character that breaks
    the grammar.
    """
    i = pos + 1 if text.startswith("-", pos) else pos
    first = text[i : i + 1]
    if first == "0":
        i += 1
    elif "1" <= first <= "9":
        i = _DIGITS.match(text, i).end()  # type: ignore[union-attr]
    else:
        return None, i
    if text.startswith(".", i):
        i += 1
        j = _DIGITS.match(text, i).end()  # type: ignore[union-attr]
        if j == i:
            return None, i
        i = j
    if text[i : i + 1] in ("e", "E"):
        i += 1
        if text[i : i + 1] in ("+", "-"):
            i += 1
        j = _DIGITS.match(text, i).end()  # type: ignore[union-attr]
        if j == i:
            return None, i
        i = j
    return to_number(text[pos:i]), i


def scan_word(text: str, pos: int, word: str) -> int:
    """The position after `word` if the text continues with it at `pos`, else -1."""
    return pos + len(word) if text.startswith(word, pos) else -1
