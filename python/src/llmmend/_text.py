"""JavaScript text semantics, spelled out (ADR 0007).

Python's `s`, `d`, `w`, `b` escapes and `.` differ from JavaScript's, so ported patterns never use
them: they build their classes from the strings below. A test scans the sources for the bare
escapes.
"""

from __future__ import annotations

import math

# JavaScript's `\s`: WhiteSpace and LineTerminator. Python's `\s` also matches U+001C-U+001F and
# U+0085 and misses U+FEFF.
WHITESPACE = "".join(
    map(chr, (*range(0x09, 0x0E), 0x20, 0xA0, 0x1680, *range(0x2000, 0x200B)))
) + "".join(map(chr, (0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF)))
"""Every character JavaScript's `\\s` matches, as a plain string (for `str.strip`)."""

WS = "\\t\\n\\x0b\\x0c\\r \\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000\\ufeff"
"""JavaScript's `\\s` as the inside of a regular expression character class."""

DIGIT = "0-9"
"""JavaScript's `\\d` (ASCII only) as the inside of a character class."""

WORD = "A-Za-z0-9_"
"""JavaScript's `\\w` (ASCII only) as the inside of a character class."""

DOT = "[^\\n\\r\\u2028\\u2029]"
"""JavaScript's `.` without the `s` flag: anything but a line terminator."""


def js_trim(text: str) -> str:
    """`String.prototype.trim`."""
    return text.strip(WHITESPACE)


def js_trim_start(text: str) -> str:
    """`String.prototype.trimStart`."""
    return text.lstrip(WHITESPACE)


def js_trim_end(text: str) -> str:
    """`String.prototype.trimEnd`."""
    return text.rstrip(WHITESPACE)


def utf16_len(text: str) -> int:
    """`text.length` in JavaScript: UTF-16 code units, so a character above U+FFFF counts twice."""
    # Encoding is done in C; `surrogatepass` counts a lone surrogate as the one unit it is.
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def js_round(x: float) -> int:
    """`Math.round`: halves round up (towards +infinity), computed exactly."""
    floor = math.floor(x)
    # x - floor(x) is exact for doubles, so the comparison has no rounding error.
    return floor + 1 if x - floor >= 0.5 else floor


def js_number_str(x: float) -> str:
    """`String(x)` for a JavaScript number: `1` for 1.0, `1e+21`, `1e-7`, `NaN`, `Infinity`."""
    if x != x:
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    if x == 0:
        return "0"
    sign = "-" if x < 0 else ""
    mantissa, _, exp = repr(abs(float(x))).partition("e")
    whole, _, fraction = mantissa.partition(".")
    raw = whole + fraction
    stripped = raw.lstrip("0")
    # value = 0.<digits> * 10**n
    n = len(whole) + (int(exp) if exp else 0) - (len(raw) - len(stripped))
    digits = stripped.rstrip("0")
    k = len(digits)
    if k <= n <= 21:
        return sign + digits + "0" * (n - k)
    if 0 < n <= 21:
        return sign + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return sign + "0." + "0" * -n + digits
    e = n - 1
    head = digits[0] + ("." + digits[1:] if k > 1 else "")
    return f"{sign}{head}e{'+' if e >= 0 else '-'}{abs(e)}"
