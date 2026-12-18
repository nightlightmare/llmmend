"""`locate(text, "partial")` for a Reply that arrives in pieces, without reading it all again.

The scan keeps its place, and a Candidate the end of the text cut off goes on from its
Checkpoints. Each piece reads only the text after the innermost one, so a long Reply costs linear
time. The loop mirrors `locate`: change both together.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any

from llmmend.json._locate import (
    AT_END,
    CANNOT,
    FAILED_SCAN_BUDGET,
    MAY,
    OPENER,
    Start,
    create_start_check,
)
from llmmend.json._parser import (
    Checkpoint,
    ContainerCheckpoint,
    ParseFailure,
    ParseResult,
    parse_value_at,
)


@dataclass(slots=True)
class PartialCandidate:
    """A Candidate of a Reply still arriving; `complete` is false while the end cuts it off."""

    start: int
    end: int
    value: Any
    complete: bool


def _shift(checkpoints: list[Checkpoint], by: int) -> list[Checkpoint]:
    """Checkpoints with every position moved by `by`."""
    return [
        dataclasses.replace(
            c, start=c.start + by, resume_at=c.resume_at + by, comma_at=c.comma_at + by
        )
        if isinstance(c, ContainerCheckpoint)
        else dataclasses.replace(c, start=c.start + by, resume_at=c.resume_at + by)
        for c in checkpoints
    ]


class PartialScan:
    """Follows a Reply that arrives in pieces (`push`), keeping its Candidates up to date.

    `complete` holds the Candidates that ended before the end of the text (they never change);
    `open` is the one the end of the text cuts off, after all of them.
    """

    __slots__ = (
        "_checkpoints",
        "_doomed",
        "_length",
        "_next",
        "_open_at_end",
        "_piece_starts",
        "_pieces",
        "_spent",
        "_stopped",
        "complete",
        "open",
    )

    def __init__(self) -> None:
        self.complete: list[PartialCandidate] = []
        self.open: PartialCandidate | None = None
        # Where `open` goes on from, in positions of the whole text.
        self._checkpoints: list[Checkpoint] = []
        # Whether `open` passed the start check only because the text ended right after it.
        self._open_at_end = False
        self._pieces: list[str] = []
        self._piece_starts: list[int] = []
        self._length = 0
        # The next start to try.
        self._next = 0
        self._spent = 0
        self._doomed: set[int] = set()
        self._stopped = False

    def push(self, piece: str) -> None:
        """Add the next piece of the Reply."""
        self._pieces.append(piece)
        self._piece_starts.append(self._length)
        self._length += len(piece)
        if self._stopped:
            return
        i = self._next
        base = i
        resume: list[Checkpoint] | None = None
        if self.open is not None:
            # The open Candidate is tried again at its start, as `locate` would on the longer text.
            i = self.open.start
            resume = self._checkpoints
            base = i if self._open_at_end else resume[-1].resume_at
            self.open = None
        text = self._text_from(base)
        may_start_at = create_start_check(text, True)
        while i < self._length and self._spent < FAILED_SCAN_BUDGET * self._length + 4096:
            if i < base and resume is None:
                # The open Candidate failed: scan what it covered, as `locate` does after a failed
                # start. (Resuming it reads nothing before `base`.)
                base = i
                text = self._text_from(base)
                may_start_at = create_start_check(text, True)
            start: Start = MAY
            result: ParseResult
            if resume is not None:
                if self._open_at_end:
                    start = may_start_at(i - base)
                if start == CANNOT:
                    resume = None
                    i += 1
                    continue
                result = parse_value_at(
                    text, i - base, repair="partial", resume=_shift(resume, -base)
                )
                resume = None
            else:
                m = OPENER.search(text, i - base)
                if m is None:
                    i = self._length
                    break
                i = m.start() + base
                if i in self._doomed:
                    i += 1
                    continue
                start = may_start_at(i - base)
                if start == CANNOT:
                    i += 1
                    continue
                result = parse_value_at(text, i - base, repair="partial")
            if not isinstance(result, ParseFailure):
                candidate = PartialCandidate(i, result.end + base, result.value, True)
                if result.checkpoints is not None:
                    candidate.complete = False
                    self.open = candidate
                    self._checkpoints = _shift(result.checkpoints, base)
                    self._open_at_end = start == AT_END
                else:
                    self.complete.append(candidate)
                i = candidate.end
                continue
            if result.error != "unparseable":
                self._stopped = True
                break
            self._doomed.update(o + base for o in result.open)
            self._spent += result.at + base - i + 1
            i += 1
        self._next = i

    def _text_from(self, pos: int) -> str:
        """The text from `pos` to the end, joined from the pieces it spans."""
        k = len(self._pieces) - 1
        while k > 0 and self._piece_starts[k] > pos:
            k -= 1
        head = self._pieces[k][pos - self._piece_starts[k] :]
        return head if k == len(self._pieces) - 1 else head + "".join(self._pieces[k + 1 :])
