"""Token estimates without a vocabulary, the same numbers as TypeScript's (design Q58).

Calibrated against real tokenizers on English, Russian, Chinese, Japanese, Korean, code, Markdown
and chat text: within ±15 % on texts over 1,000 characters (the TypeScript suite measures it, and
test/fixtures/chunk/estimates.json makes the Python numbers equal). Pass your own `count_tokens`
for exact counts.
"""

from __future__ import annotations

import re
from typing import Literal

from llmmend._text import DIGIT, WS, js_round, utf16_len

Tokenizer = Literal["o200k", "claude", "gemini"]
"""The tokenizer `estimate_tokens` imitates: OpenAI's `o200k_base`, Claude's or Gemini's."""

_PUNCT = "!-/:-@\\[-`{-~"
_RUNS = re.compile(
    "(?P<lat>[A-Za-zÀ-ɏ]+)"
    "|(?P<cyr>[Ѐ-ӿ]+)"
    "|(?P<han>[㐀-鿿豈-﫿]+)"
    "|(?P<kana>[぀-ヿ]+)"
    "|(?P<hng>[가-힯]+)"
    "|(?P<sym>(?:[⁰-⯿\U0001f000-\U0001faff]️?)+)"
    f"|(?P<dig>[{DIGIT}]+)"
    f"|(?P<ws>[{WS}]+)"
    f"|(?P<rep>(?P<ch>[{_PUNCT}])(?P=ch)+)"
    f"|(?P<pun>[{_PUNCT}])"
)

# Tokens per: Latin word, its letter past the 6th, letter of an all-caps word; Cyrillic word, its
# letter past the 3rd; Han, kana and Hangul character; symbol; group of 3 digits; whitespace run
# (with a line break or longer than one), its character; run of one symbol (`----`), its
# character; punctuation; `|`; other code unit. The same literals as TypeScript's, so sums are
# bit-identical.
# fmt: off
_WEIGHTS: dict[str, tuple[float, ...]] = {
    "o200k": (1, 0.25, 0, 1, 0.25, 0.8, 0.8, 0.8, 1.2, 1, 1, 1 / 64, 1, 1 / 64, 0.64, 1, 0.5),
    "claude": (
        1.38, 0.67, 0.1, 1.39, 0.36, 1.18, 0.97, 1.49, 1.61, 1.65, 1.34, 0.05, 1.31, 0.16, 0.95,
        1.07, 1.06,
    ),
    "gemini": (
        0.95, 0.22, 0.04, 0.98, 0.19, 0.73, 0.58, 0.76, 1.25, 1.77, 1.52, 0.03, 1.31, 0.08, 0.8,
        0.29, 0.66,
    ),
}
# fmt: on


def estimate_tokens(text: str, /, *, tokenizer: Tokenizer = "o200k") -> int:
    """Estimates how many tokens `text` takes in a modern BPE vocabulary (default `o200k_base`).

    >>> estimate_tokens("The quick brown fox jumps over the lazy dog.")
    10
    >>> estimate_tokens("")
    0
    """
    (
        word,
        letter,
        caps,
        cyr_word,
        cyr_letter,
        han,
        kana,
        hangul,
        symbol,
        digits,
        space,
        space_char,
        run,
        run_char,
        punctuation,
        pipe,
        other,
    ) = _WEIGHTS[tokenizer]
    tokens: float = 0
    counted = 0
    for match in _RUNS.finditer(text):
        found = match[0]
        kind = match.lastgroup
        # Every run is below U+FFFF except symbols: their UTF-16 length is what TypeScript counts.
        n = utf16_len(found) if kind == "sym" else len(found)
        counted += n
        if kind == "lat":
            tokens += word + max(0, n - 6) * letter
            # U+019B has an uppercase letter since Unicode 16 (Python 3.14), as in JavaScript.
            if n > 1 and found == found.upper() and "ƛ" not in found:
                tokens += n * caps
        elif kind == "cyr":
            tokens += cyr_word + max(0, n - 3) * cyr_letter
        elif kind == "han":
            tokens += n * han
        elif kind == "kana":
            tokens += n * kana
        elif kind == "hng":
            tokens += n * hangul
        elif kind == "sym":
            tokens += len(found) * symbol
        elif kind == "dig":
            tokens += -(-n // 3) * digits
        elif kind == "ws":
            # A single space before a word costs nothing on its own.
            tokens += space + n * space_char if "\n" in found or n > 1 else 0
        elif kind == "rep":
            tokens += run + n * run_char
        else:
            tokens += pipe if found == "|" else punctuation
    # Everything else (other scripts) is about a token per code unit pair in `o200k_base`.
    tokens += (utf16_len(text) - counted) * other
    return max(1, js_round(tokens)) if text else 0
