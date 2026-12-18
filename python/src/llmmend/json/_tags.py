"""`extract_tag` and `extract_all_tags`: XML-style tags in a Reply (`<answer>...</answer>`)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal, TypeAlias

from llmmend._text import WORD, WS, js_trim
from llmmend.json._code_blocks import fenced_blocks
from llmmend.json._issue import Issue


@dataclass(frozen=True, slots=True, kw_only=True)
class Tag:
    """A closed tag; `start` and `end` span the whole tag, opening to closing.

    `value` is the text between the opening and closing tag, trimmed at its edges only;
    `attributes` those of the opening tag (one without a value is `""`).
    """

    name: str
    value: str
    attributes: Mapping[str, str]
    start: int
    end: int


@dataclass(frozen=True, slots=True, kw_only=True)
class TagOk:
    """The tag's text and attributes."""

    ok: Literal[True] = field(default=True, init=False)
    value: str
    attributes: Mapping[str, str]
    issues: tuple[Issue, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TagTruncated:
    """The tag opened and the Reply ended first; `partial` is its text so far."""

    ok: Literal[False] = field(default=False, init=False)
    error: Literal["truncated"] = field(default="truncated", init=False)
    partial: str


@dataclass(frozen=True, slots=True, kw_only=True)
class TagNotFound:
    """No such tag."""

    ok: Literal[False] = field(default=False, init=False)
    error: Literal["not_found"] = field(default="not_found", init=False)


ExtractTagResult: TypeAlias = TagOk | TagTruncated | TagNotFound
"""What `extract_tag` returns."""


@dataclass(slots=True)
class _Token:
    name: str  # as written: case may differ between the opening and closing tag
    close: bool
    self_closing: bool
    attributes: str
    start: int
    end: int


@dataclass(slots=True)
class _Pair:
    open: _Token
    close: _Token | None


_S = f"[{WS}]"
_NAME = f"[^{WS}=<>/]"
_UNQUOTED = f"[^{WS}\"'<>]"
# No '<' inside a tag: each match attempt stops at the next '<', which keeps a long text full of
# stray '<' (comparisons, generics) linear instead of quadratic.
_TAG = re.compile(
    f"<(/?)([A-Za-z][{WORD}.:-]*)"
    f"((?:{_S}+{_NAME}+(?:{_S}*={_S}*(?:\"[^\"<]*\"|'[^'<]*'|{_UNQUOTED}+))?)*)"
    f"{_S}*(/?)>"
)
_ATTRIBUTE = re.compile(f"({_NAME}+)(?:{_S}*={_S}*(?:\"([^\"]*)\"|'([^']*)'|({_UNQUOTED}+)))?")


def _tokens(text: str) -> list[_Token]:
    # Spans of fenced code blocks, where tags are format examples, not answers.
    skip = [(b.start, b.end) for b in fenced_blocks(text)]
    fence = 0
    found: list[_Token] = []
    for m in _TAG.finditer(text):
        start = m.start()
        # Matches and fences both come in text order: one pass over each.
        while fence < len(skip) and skip[fence][1] <= start:
            fence += 1
        if fence < len(skip) and start >= skip[fence][0]:
            continue
        found.append(_Token(m[2], m[1] == "/", m[4] == "/", m[3], start, m.end()))
    return found


def _pairs(tokens: list[_Token], name: str | None = None) -> list[_Pair]:
    """Match the tags of each name by depth; a closing tag with nothing open is ignored.

    An opening tag still open at the end has no `close`.
    """
    wanted = None if name is None else name.lower()
    by_name: dict[str, list[_Token]] = {}
    for token in tokens:
        key = token.name.lower()
        if wanted is not None and key != wanted:
            continue
        by_name.setdefault(key, []).append(token)
    result: list[_Pair] = []
    for group in by_name.values():
        opened: _Token | None = None
        depth = 0
        for token in group:
            if token.self_closing and not token.close:
                if not depth:
                    result.append(_Pair(token, token))
            elif not token.close:
                if not depth:
                    opened = token
                depth += 1
            elif depth:
                depth -= 1
                if not depth:
                    assert opened is not None
                    result.append(_Pair(opened, token))
                    opened = None
        if opened is not None:
            result.append(_Pair(opened, None))
    result.sort(key=lambda p: p.open.start)
    return result


def _attributes(source: str) -> Mapping[str, str]:
    out: dict[str, str] = {}
    for m in _ATTRIBUTE.finditer(source):
        out[m[1]] = next((g for g in (m[2], m[3], m[4]) if g is not None), "")
    return MappingProxyType(out)


def _to_tag(text: str, opened: _Token, closed: _Token) -> Tag:
    value = "" if opened is closed else js_trim(text[opened.end : closed.start])
    return Tag(
        name=opened.name,
        value=value,
        attributes=_attributes(opened.attributes),
        start=opened.start,
        end=closed.end,
    )


def extract_tag(
    text: str, name: str, /, *, pick: Literal["first", "last"] = "last"
) -> ExtractTagResult:
    """Find a tag in a model Reply and return its text.

    Tags inside fenced code blocks don't count; the closing tag may differ in case; attributes
    are returned. An opening tag the Reply cuts off after the last closed one is the real
    answer: `TagTruncated`.

    >>> extract_tag("Thinking... <answer>42</answer>", "answer").value
    '42'
    """
    found = _pairs(_tokens(text), name)
    complete = [p for p in found if p.close is not None]
    cut = next((p for p in found if p.close is None), None)
    last = complete[-1].close if complete else None
    last_end = -1 if last is None else last.end
    if cut is not None and cut.open.start > last_end:
        return TagTruncated(partial=js_trim(text[cut.open.end :]))
    if not complete:
        return TagNotFound()
    pair = complete[0] if pick == "first" else complete[-1]
    closed = pair.close
    assert closed is not None
    tag = _to_tag(text, pair.open, closed)
    issues: tuple[Issue, ...] = ()
    if pair.open is not closed and pair.open.name != closed.name:
        issues = (Issue(code="tag_case_mismatch", at=closed.start),)
    return TagOk(value=tag.value, attributes=tag.attributes, issues=issues)


def extract_all_tags(text: str, name: str | None = None, /) -> list[Tag]:
    """Every closed top-level tag in the Reply, in order.

    With `name`, only tags of that name (the outermost when they nest). Tags inside fenced code
    blocks don't count.
    """
    top: list[Tag] = []
    # In order of start, a tag is nested when it ends inside the last top-level one.
    outer_end = -1
    for pair in _pairs(_tokens(text), name):
        if pair.close is None:
            continue
        tag = _to_tag(text, pair.open, pair.close)
        if tag.start < outer_end and tag.end <= outer_end:
            continue
        top.append(tag)
        outer_end = max(outer_end, tag.end)
    return top
