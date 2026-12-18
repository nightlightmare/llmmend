"""`chunk_documents`: chunk several documents, each chunk carrying its document's metadata."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Generic, NotRequired, TypedDict, TypeVar

from llmmend.chunk._split import Chunk, Mode, chunk_text
from llmmend.chunk._tokens import Tokenizer

M = TypeVar("M")


class ChunkDocument(TypedDict, Generic[M]):
    """A text to split, with metadata that every one of its chunks carries."""

    text: str
    metadata: NotRequired[M]


@dataclass(frozen=True, slots=True, kw_only=True)
class DocumentChunk(Chunk, Generic[M]):
    """A chunk of one of several documents: `doc` is its position in the input.

    `metadata` is the document's, or `None` when it had none.
    """

    doc: int
    metadata: M


def chunk_documents(
    docs: Iterable[ChunkDocument[M]],
    /,
    *,
    max_tokens: int,
    overlap: int = 0,
    count_tokens: Callable[[str], int] | None = None,
    tokenizer: Tokenizer = "o200k",
    separators: Sequence[str | re.Pattern[str]] | None = None,
    mode: Mode = "text",
) -> list[DocumentChunk[M]]:
    """Splits several documents (files, pages) with `chunk_text` and returns all their chunks.

    Each chunk has its document's position (`doc`) and `metadata`; `index` counts within each
    document, and chunks never overlap across documents. The options are `chunk_text`'s.

    >>> docs = [{"text": "First page.", "metadata": 1}, {"text": "Second.", "metadata": 2}]
    >>> [(c.doc, c.text, c.metadata) for c in chunk_documents(docs, max_tokens=100)]
    [(0, 'First page.', 1), (1, 'Second.', 2)]
    """
    return [
        DocumentChunk(
            text=chunk.text,
            start=chunk.start,
            end=chunk.end,
            tokens=chunk.tokens,
            index=chunk.index,
            oversized=chunk.oversized,
            headings=chunk.headings,
            doc=doc,
            metadata=document.get("metadata"),  # type: ignore[arg-type]
        )
        for doc, document in enumerate(docs)
        for chunk in chunk_text(
            document["text"],
            max_tokens=max_tokens,
            overlap=overlap,
            count_tokens=count_tokens,
            tokenizer=tokenizer,
            separators=separators,
            mode=mode,
        )
    ]
