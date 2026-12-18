"""`chunk_documents` carries the metadata type: checked by mypy and pyright, never run as a test."""

from __future__ import annotations

import re
from typing import TypedDict, assert_type

from llmmend.chunk import (
    Chunk,
    ChunkDocument,
    DocumentChunk,
    chunk_documents,
    chunk_text,
    truncate_to_tokens,
)


class Page(TypedDict):
    source: str
    page: int


def documents(docs: list[ChunkDocument[Page]]) -> None:
    chunks = chunk_documents(docs, max_tokens=500, overlap=50, mode="markdown")
    assert_type(chunks, list[DocumentChunk[Page]])
    assert_type(chunks[0].metadata, Page)
    assert_type(chunks[0].headings, tuple[str, ...] | None)


def literal_documents() -> None:
    doc: ChunkDocument[Page] = {"text": "x", "metadata": {"source": "a.pdf", "page": 1}}
    bare: ChunkDocument[None] = {"text": "x"}
    assert_type(chunk_documents([doc], max_tokens=10)[0].metadata, Page)
    assert_type(chunk_documents([bare], max_tokens=10)[0].metadata, None)


def options() -> None:
    chunks = chunk_text("x", max_tokens=10, separators=["\n\n", re.compile("\n(?=#)"), ""])
    assert_type(chunks, list[Chunk])
    chunk_text("x", max_tokens=10, mode="html")  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]
    chunk_text("x", 10)  # type: ignore[call-arg]  # pyright: ignore[reportCallIssue]
    truncate_to_tokens("x", 10, cut="middle", ellipsis="…")
    truncate_to_tokens("x", 10, cut="both")  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]
    truncate_to_tokens("x", max_tokens=10)  # type: ignore[call-arg]  # pyright: ignore[reportCallIssue]
