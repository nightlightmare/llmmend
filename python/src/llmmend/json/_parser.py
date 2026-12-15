"""The single JSON parser core.

Repair levels are flags on the same functions, not separate parsers: `none` matches `json.loads`
(strict JSON), `syntax` fixes what models get wrong, `full` also closes a Truncation, `partial` is
`full` for JSON still arriving. Unlike the recursive descent of the TypeScript package, nesting
is kept on an explicit stack of frames, so the depth limit (512) holds whatever the caller's
recursion limit (design Q35).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal, TypeAlias

from llmmend.json._issue import Issue
from llmmend.json._scanner import (
    StringProgress,
    scan_number,
    scan_string,
    skip_comment,
    skip_whitespace,
    to_number,
)

Repair: TypeAlias = Literal["none", "syntax", "full", "partial"]
ParseError: TypeAlias = Literal["unparseable", "truncated", "max_depth"]
Phase: TypeAlias = Literal["member", "value", "after"]

DEFAULT_MAX_DEPTH = 512
"""Far beyond real data."""


@dataclass(slots=True)
class StringCheckpoint(StringProgress):
    """Where a cut-off string goes on once more text arrives."""

    start: int
    quote: str


@dataclass(slots=True)
class ContainerCheckpoint:
    """Where a cut-off object or array goes on once more text arrives.

    `phase` is `member` before a member, `value` inside its value (whose Checkpoint is the next
    one) and `after` after it. `value` is the container as it was returned: resuming copies it
    before changing it, so values returned earlier never change.
    """

    is_object: bool
    start: int
    value: Any
    phase: Phase
    resume_at: int
    first: bool
    comma_at: int
    key: str | int


Checkpoint: TypeAlias = StringCheckpoint | ContainerCheckpoint


@dataclass(slots=True)
class Parsed:
    """A value parsed; `end` is just past it.

    `checkpoints` (partial mode only, when the end of the text cut the value off) say where to go
    on from, outermost first.
    """

    value: Any
    end: int
    issues: list[Issue]
    checkpoints: list[Checkpoint] | None = None


@dataclass(slots=True)
class ParseFailure:
    """No value: `open` holds the starts of the containers still open at `at`, outermost first."""

    error: ParseError
    at: int
    issues: list[Issue]
    open: list[int]


ParseResult: TypeAlias = Parsed | ParseFailure


class _Failure(Exception):
    """Raised inside the parser and caught at the entry point."""

    def __init__(self, error: ParseError, at: int) -> None:
        self.error: ParseError = error
        self.at = at


class _Missing:
    """A value the text ended before."""


MISSING: Any = _Missing()
_NOTHING: Any = object()
_ABSENT: Any = object()

_WORDS = ("true", "false", "null")
_LENIENT_WORDS = (*_WORDS, "True", "False", "None", "NaN", "Infinity", "-Infinity")
_PYTHON_LITERALS = (("True", True), ("False", False), ("None", None))
_NON_FINITE = ("NaN", "Infinity", "-Infinity")
_LITERALS = (("true", True), ("false", False), ("null", None))
# Bare keys: ASCII letters and digits, `_`, `$`, `-` and anything above U+007F.
_KEY = re.compile("[A-Za-z0-9_$\\-\u0080-\U0010ffff]+")


def is_key_char(ch: str) -> bool:
    """True for a character a bare (unquoted) key may hold."""
    return _KEY.match(ch) is not None


class _Frame:
    """An object or array being parsed (TypeScript's `parseContainer` call)."""

    __slots__ = (
        "comma_at",
        "container",
        "depth",
        "first",
        "is_object",
        "key",
        "owned",
        "phase",
        "resume_at",
        "start",
    )

    def __init__(
        self,
        is_object: bool,
        start: int,
        container: Any,
        owned: bool,
        phase: Phase,
        first: bool,
        comma_at: int,
        key: str | int,
        depth: int,
    ) -> None:
        self.is_object = is_object
        self.start = start
        self.container = container
        self.owned = owned
        self.phase: Phase = phase
        self.first = first
        self.comma_at = comma_at
        self.key = key
        self.depth = depth
        self.resume_at = start


class _State:
    __slots__ = (
        "checkpoints",
        "close_truncated",
        "closed",
        "issues",
        "lenient",
        "max_depth",
        "partial",
        "pos",
        "resume",
        "resumed",
        "stack",
        "text",
        "truncated",
    )

    def __init__(
        self, text: str, pos: int, repair: Repair, max_depth: int, resume: list[Checkpoint]
    ) -> None:
        self.text = text
        self.pos = pos
        self.max_depth = max_depth
        self.lenient = repair != "none"
        self.close_truncated = repair in ("full", "partial")
        self.partial = repair == "partial"
        self.issues: list[Issue] = []
        # Characters appended so far to close a Truncation, innermost first.
        self.closed = ""
        self.truncated = False
        # Partial mode: where to go on later, innermost first (appended as a Truncation unwinds).
        self.checkpoints: list[Checkpoint] | None = [] if repair == "partial" else None
        self.resume = resume
        self.resumed = 0
        # The containers being parsed, outermost first.
        self.stack: list[_Frame] = []


def _fail(s: _State) -> _Failure:
    return _Failure("unparseable", s.pos)


def _truncate(s: _State) -> None:
    """The text ended mid-value: a failure, unless Truncation may be closed."""
    s.pos = len(s.text)
    if not s.close_truncated:
        raise _Failure("truncated", s.pos)
    s.truncated = True


def _skip(s: _State) -> None:
    """Skip whitespace and, when lenient, comments."""
    text = s.text
    pos = skip_whitespace(text, s.pos)
    if s.lenient:
        while (after := skip_comment(text, pos)) >= 0:
            s.issues.append(Issue(code="comment_removed", at=pos))
            pos = skip_whitespace(text, after)
    s.pos = pos


def _value(s: _State, depth: int) -> Any:
    """A JSON value, MISSING, or a new frame for an object or array."""
    _skip(s)
    text = s.text
    pos = s.pos
    if pos >= len(text):
        _truncate(s)
        return MISSING
    ch = text[pos]
    if ch in "{[":
        if depth >= s.max_depth:
            raise _Failure("max_depth", pos)
        s.pos = pos + 1
        is_object = ch == "{"
        container: Any = {} if is_object else []
        return _Frame(is_object, pos, container, True, "member", True, -1, "", depth + 1)
    if ch == '"' or (s.lenient and ch == "'"):
        return _string(s, None)
    value = _scalar(s, ch)
    if s.partial and value is not MISSING and s.pos >= len(text):
        _truncate(s)
        return MISSING
    return value


def _resume_value(s: _State, depth: int) -> Any:
    """`_value` for the open value of the next Checkpoint; reads no text before its `resume_at`."""
    cp = s.resume[s.resumed]
    s.resumed += 1
    if isinstance(cp, StringCheckpoint):
        return _string(s, cp)
    s.pos = cp.resume_at
    return _Frame(
        cp.is_object, cp.start, cp.value, False, cp.phase, cp.first, cp.comma_at, cp.key, depth + 1
    )


def _scalar(s: _State, ch: str) -> Any:
    """A number or literal (true, false, null and, when lenient, Python literals, NaN, Infinity)."""
    text = s.text
    pos = s.pos
    if s.lenient and ch in "TFNI-":
        for word, value in _PYTHON_LITERALS:
            if text.startswith(word, pos):
                s.issues.append(Issue(code="python_literal", at=pos))
                s.pos = pos + len(word)
                return value
        for word in _NON_FINITE:
            if text.startswith(word, pos):
                s.issues.append(Issue(code="non_finite_number", at=pos))
                s.pos = pos + len(word)
                return None
    # A literal the text cuts off (`tru`, `-Inf`) is a Truncation, not a syntax error. Checked
    # before numbers, so that `-Inf` does not fail as one.
    rest = text[pos:] if len(text) - pos < 10 else ""
    if rest and any(
        len(w) > len(rest) and w.startswith(rest) for w in (_LENIENT_WORDS if s.lenient else _WORDS)
    ):
        _truncate(s)
        return MISSING
    if ch == "-" or "0" <= ch <= "9":
        return _number(s)
    for word, value in _LITERALS:
        if text.startswith(word, pos):
            s.pos = pos + len(word)
            return value
    raise _fail(s)


def _number(s: _State) -> Any:
    text = s.text
    start = s.pos
    value, s.pos = scan_number(text, start)
    if value is not None:
        return value
    if s.pos < len(text):
        raise _fail(s)
    # Cut off mid-number (`1.`, `1e+`, `-`): keep the longest prefix that is a number.
    _truncate(s)
    end = len(text)
    while end > start and text[end - 1] in ".eE+-":
        end -= 1
    return MISSING if end == start else to_number(text[start:end])


def _string(s: _State, resume: StringCheckpoint | None) -> str:
    if resume is None:
        at = s.pos
        quote = s.text[at]
        if quote == "'":
            s.issues.append(Issue(code="single_quotes", at=at))
    else:
        at = resume.start
        quote = resume.quote
    scanned, s.pos = scan_string(s.text, s.pos, quote, s.lenient, resume)
    if scanned is None:
        raise _fail(s)
    if scanned.control_at >= 0 and not (resume is not None and resume.control_at >= 0):
        s.issues.append(Issue(code="unescaped_control_char", at=scanned.control_at))
    if not scanned.terminated:
        if s.checkpoints is not None:
            resume_at = s.pos if scanned.resume_at is None else scanned.resume_at
            s.checkpoints.append(
                StringCheckpoint(scanned.value, resume_at, scanned.control_at, at, quote)
            )
        _truncate(s)
        s.closed += '"'
    return scanned.value


def _key(s: _State) -> Any:
    """An object key; MISSING when the text cuts the key off (the dangling key is dropped)."""
    text = s.text
    pos = s.pos
    ch = text[pos]
    if ch == '"' or (s.lenient and ch == "'"):
        if ch == "'":
            s.issues.append(Issue(code="single_quotes", at=pos))
        scanned, s.pos = scan_string(text, pos, ch, s.lenient)
        if scanned is None:
            raise _fail(s)
        if scanned.control_at >= 0:
            s.issues.append(Issue(code="unescaped_control_char", at=scanned.control_at))
        if not scanned.terminated:
            _truncate(s)
            return MISSING
        return scanned.value
    if s.lenient:
        m = _KEY.match(text, pos)
        if m is not None:
            s.issues.append(Issue(code="unquoted_key", at=pos))
            s.pos = m.end()
            return m.group()
    raise _fail(s)


def _same(a: Any, b: Any) -> bool:
    """JavaScript's `===` for parsed values: containers by identity, scalars by type and value."""
    return a is b or (type(a) is type(b) and type(a) in (str, int, float) and a == b)


def _set(f: _Frame, value: Any) -> None:
    """Set the open member, copying a resumed container before its first change."""
    container = f.container
    key = f.key
    if f.is_object:
        existing = container.get(key, _ABSENT)
    else:
        existing = container[key] if key < len(container) else _ABSENT  # type: ignore[operator]
    if not f.owned:
        if _same(existing, value):
            return
        container = f.container = dict(container) if f.is_object else list(container)
        f.owned = True
    if not f.is_object and key == len(container):
        container.append(value)
    else:
        container[key] = value


def _container(s: _State, f: _Frame, child: Any) -> Any:
    """Run an object or array until it ends, is cut off, or needs a nested container parsed.

    The loop goes through three phases: `member` (just after the opening bracket or a comma),
    `value` and `after` (after a value); an array's key is the index. `child` is the value of a
    nested container that just finished, or `_NOTHING`. Returns the container, or the frame of a
    nested container to run first.
    """
    text = s.text
    end = len(text)
    closer = "}" if f.is_object else "]"
    have = child is not _NOTHING
    while True:
        if not have:
            f.resume_at = s.pos
            if f.phase == "member":
                _skip(s)
                if s.pos >= end:
                    break
                ch = text[s.pos]
                if ch == closer:
                    if not f.first:
                        # A trailing comma, fixed when lenient.
                        if not s.lenient:
                            raise _fail(s)
                        s.issues.append(Issue(code="trailing_comma", at=f.comma_at))
                    s.pos += 1
                    return f.container
                if f.is_object:
                    key = _key(s)
                    if key is MISSING:
                        break
                    f.key = key
                    _skip(s)
                    if s.pos >= end:
                        break
                    if text[s.pos] != ":":
                        raise _fail(s)
                    s.pos += 1
                else:
                    f.key = len(f.container)
            if f.phase != "after":
                child = _resume_value(s, f.depth) if f.phase == "value" else _value(s, f.depth)
                if type(child) is _Frame:
                    return child
                have = True
        if have:
            have = False
            if child is MISSING:
                break
            _set(f, child)
            if s.truncated:
                f.phase = "value"
                break
            f.resume_at = s.pos
        f.phase = "after"
        _skip(s)
        if s.pos >= end:
            break
        ch = text[s.pos]
        if ch == closer:
            s.pos += 1
            return f.container
        if ch != ",":
            raise _fail(s)
        f.comma_at = s.pos
        s.pos += 1
        f.first = False
        f.phase = "member"
    if s.checkpoints is not None:
        s.checkpoints.append(
            ContainerCheckpoint(
                is_object=f.is_object,
                start=f.start,
                value=f.container,
                phase=f.phase,
                resume_at=f.resume_at,
                first=f.first,
                comma_at=f.comma_at,
                key=f.key,
            )
        )
    _truncate(s)
    s.closed += closer
    return f.container


def _parse(s: _State, resumed: bool) -> Any:
    stack = s.stack
    value = _resume_value(s, 0) if resumed else _value(s, 0)
    while True:
        if type(value) is _Frame:
            stack.append(value)
            value = _container(s, value, _NOTHING)
        elif stack:
            value = _container(s, stack[-1], value)
        else:
            return value
        if type(value) is not _Frame:
            stack.pop()


def _run(
    text: str,
    start: int,
    repair: Repair,
    max_depth: int,
    resume: list[Checkpoint] | None,
    whole: bool,
) -> ParseResult:
    s = _State(text, start, repair, max_depth, resume or [])
    try:
        value = _parse(s, bool(resume))
        if value is MISSING:
            return ParseFailure("truncated", s.pos, s.issues, [])
        if s.truncated:
            s.issues.append(Issue(code="truncated_closed", closed=s.closed))
        end = s.pos
        if whole:
            _skip(s)
            if s.pos < len(text):
                return ParseFailure("unparseable", s.pos, s.issues, [])
        if s.truncated and s.checkpoints is not None:
            return Parsed(value, end, s.issues, s.checkpoints[::-1])
        return Parsed(value, end, s.issues)
    except _Failure as failure:
        return ParseFailure(failure.error, failure.at, s.issues, [f.start for f in s.stack])


def parse_value_at(
    text: str,
    start: int,
    *,
    repair: Repair = "none",
    max_depth: int = DEFAULT_MAX_DEPTH,
    resume: list[Checkpoint] | None = None,
) -> ParseResult:
    """Parse one value starting at `start` (leading whitespace allowed); `end` is just past it.

    With `resume` (partial mode), go on from the Checkpoints of a parse of a shorter text that
    this text extends instead of parsing from the start: the value is the same, but `issues` only
    holds what the text after the Checkpoints adds.
    """
    return _run(text, start, repair, max_depth, resume, False)


def parse_json(
    text: str, *, repair: Repair = "none", max_depth: int = DEFAULT_MAX_DEPTH
) -> ParseResult:
    """Parse the whole text as one value; only whitespace (and comments when lenient) around it."""
    return _run(text, 0, repair, max_depth, None, True)
