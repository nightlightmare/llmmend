"""Bytes to lines for the SSE parser, per the WHATWG event stream format.

UTF-8 is decoded incrementally (a character split across chunks is never broken, invalid bytes
become U+FFFD as `TextDecoder` makes them), and lines end in CRLF, LF or CR, even when a CRLF is
split across chunks.
"""

from __future__ import annotations

import codecs

_BOM = "﻿"


class LineDecoder:
    """Turns stream chunks into complete lines.

    There is no flush: whatever is buffered when the stream ends is an unterminated line of an
    incomplete event, which the spec says to discard.
    """

    __slots__ = ("_bytes", "_parts", "_skip_lf", "_started")

    def __init__(self) -> None:
        # `utf-8-sig` strips a BOM at the start of the bytes, as `TextDecoder` does.
        self._bytes = codecs.getincrementaldecoder("utf-8-sig")(errors="replace")
        # The unterminated line so far, in pieces: joined only when it ends.
        self._parts: list[str] = []
        self._started = False
        # The previous chunk ended with CR, so an LF at the start of the next one ends nothing.
        self._skip_lf = False

    def push(self, chunk: bytes | bytearray | memoryview | str) -> list[str]:
        """Feed a chunk; return the lines it completed, without their line endings."""
        text = chunk if isinstance(chunk, str) else self._bytes.decode(chunk)
        if not text:
            return []
        if not self._started:
            self._started = True
            if text[0] == _BOM:
                text = text[1:]
        return self._take(text)

    def _take(self, text: str) -> list[str]:
        lines: list[str] = []
        start = 0
        if self._skip_lf:
            self._skip_lf = False
            if text[0] == "\n":
                start = 1
        # `find` is much faster than a loop over every character; each position is searched
        # again only once passed, so text without any CR is not rescanned for every line.
        lf = text.find("\n", start)
        cr = text.find("\r", start)
        while True:
            if lf != -1 and lf < start:
                lf = text.find("\n", start)
            if cr != -1 and cr < start:
                cr = text.find("\r", start)
            end = cr if lf == -1 else lf if cr == -1 else min(lf, cr)
            if end == -1:
                break
            if self._parts:
                self._parts.append(text[start:end])
                lines.append("".join(self._parts))
                self._parts.clear()
            else:
                lines.append(text[start:end])
            start = end + 1
            if end == cr:
                if start == len(text):
                    self._skip_lf = True
                elif text[start] == "\n":
                    start += 1
        if start < len(text):
            self._parts.append(text[start:])
        return lines
