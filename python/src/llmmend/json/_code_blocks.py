"""`extract_code_blocks`: fenced code blocks in a Reply."""

from __future__ import annotations

import re
from dataclasses import dataclass

from llmmend._text import DOT, WS, js_trim


@dataclass(frozen=True, slots=True, kw_only=True)
class CodeBlock:
    """A fenced code block; `start` and `end` span it from the opening fence to the closing one.

    `lang` is the first word of the info string in lower case (`""` without one), `info` the
    whole info string, `code` the content as written without the line breaks next to the
    fences, and `complete` is false for a block the Reply ends inside.
    """

    lang: str
    info: str
    code: str
    start: int
    end: int
    complete: bool


# An opening fence: up to three spaces, then three or more backticks or tildes, then the info
# string, which for backticks may not contain a backtick (```inline``` on one line is no fence).
_OPEN = re.compile(f" {{0,3}}(`{{3,}}|~{{3,}})({DOT}*)")
_CLOSE = re.compile(" {0,3}(`{3,}|~{3,})[ \t]*")
_SPACE = re.compile(f"[{WS}]")

_ALIASES = (
    ("ts", "typescript"),
    ("js", "javascript"),
    ("py", "python"),
    ("sh", "bash", "shell", "zsh"),
    ("yml", "yaml"),
    ("md", "markdown"),
)


def _canonical(lang: str) -> str:
    for names in _ALIASES:
        if lang in names:
            return names[0]
    return lang


@dataclass(slots=True)
class _Open:
    marker: str
    info: str
    start: int
    body: int


def _block(text: str, opened: _Open, code_end: int, end: int, complete: bool) -> CodeBlock:
    code = text[min(opened.body, code_end) : code_end]
    return CodeBlock(
        lang=_SPACE.split(opened.info, maxsplit=1)[0].lower(),
        info=opened.info,
        code=code[:-1] if code.endswith("\r") else code,
        start=opened.start,
        end=end,
        complete=complete,
    )


def fenced_blocks(text: str) -> list[CodeBlock]:
    """Every fenced code block (``` or ~~~), in order.

    A fence closes only with the same character and at least as long a run; a block left open
    runs to the end of the text. `extract_tag` skips these blocks, so both agree on what code is.
    """
    blocks: list[CodeBlock] = []
    opened: _Open | None = None
    at = 0
    for raw in text.split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        if opened is None:
            m = _OPEN.fullmatch(line)
            if m and not (m[1][0] == "`" and "`" in m[2]):
                opened = _Open(m[1], js_trim(m[2]), at, at + len(raw) + 1)
        else:
            m = _CLOSE.fullmatch(line)
            if m and m[1][0] == opened.marker[0] and len(m[1]) >= len(opened.marker):
                blocks.append(_block(text, opened, max(opened.body, at - 1), at + len(raw), True))
                opened = None
        at += len(raw) + 1
    if opened is not None:
        blocks.append(_block(text, opened, len(text), len(text), False))
    return blocks


def extract_code_blocks(text: str, /, *, lang: str | None = None) -> list[CodeBlock]:
    r"""Every fenced code block in a Reply, in order; with `lang`, only that language.

    Common aliases match (`ts` and `typescript`, `sh` and `bash`). A block the Reply ends inside
    comes with `complete=False`. Indented code blocks don't count: in model replies they are
    usually nested lists.

    >>> [b.code for b in extract_code_blocks("```py\nprint(1)\n```", lang="python")]
    ['print(1)']
    """
    blocks = fenced_blocks(text)
    if lang is None:
        return blocks
    wanted = _canonical(lang.lower())
    return [b for b in blocks if _canonical(b.lang) == wanted]
