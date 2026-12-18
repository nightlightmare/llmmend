"""Token-aware text chunking: estimate tokens, split text and documents, truncate to a budget.

>>> from llmmend.chunk import chunk_text, estimate_tokens
>>> [(c.text, c.tokens) for c in chunk_text("One. Two. Three.", max_tokens=4)]
[('One. Two. ', 4), ('Three.', 2)]
"""

from llmmend.chunk._documents import ChunkDocument, DocumentChunk, chunk_documents
from llmmend.chunk._split import Chunk, chunk_text
from llmmend.chunk._tokens import Tokenizer, estimate_tokens
from llmmend.chunk._truncate import truncate_to_tokens

__all__ = [
    "Chunk",
    "ChunkDocument",
    "DocumentChunk",
    "Tokenizer",
    "chunk_documents",
    "chunk_text",
    "estimate_tokens",
    "truncate_to_tokens",
]
