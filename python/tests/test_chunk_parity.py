"""The generated parity files: TypeScript's numbers, reproduced exactly (ADR 0005, design Q14).

test/fixtures/chunk/estimates.json holds `estimateTokens` for every preset on every corpus text and
Reply, whole and in windows of code points; test/fixtures/chunk/chunks.json holds chunk boundaries
and truncations. Offsets there are code points already. `pnpm parity` writes both.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from fixtures import FIXTURES, kwargs, read

from llmmend import to_wire
from llmmend.chunk import (
    ChunkDocument,
    chunk_documents,
    chunk_text,
    estimate_tokens,
    truncate_to_tokens,
)

ESTIMATES: dict[str, Any] = json.loads((FIXTURES / "chunk" / "estimates.json").read_text("utf-8"))
CHUNKS: dict[str, Any] = json.loads((FIXTURES / "chunk" / "chunks.json").read_text("utf-8"))


def text_of(name: str) -> str:
    return read(FIXTURES / name)


def windows(text: str, size: int) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text) - size + 1, size // 2)]


def test_the_estimates_cover_every_text() -> None:
    names = {
        str(path.relative_to(FIXTURES))
        for pattern in ("chunk/repo/*.txt", "chunk/corpus/*.txt", "llm-replies/*.txt")
        for path in FIXTURES.glob(pattern)
    }
    assert set(ESTIMATES["texts"]) == names
    assert ESTIMATES["windows"] == [600, 1000]


@pytest.mark.parametrize("name", sorted(ESTIMATES["texts"]))
def test_estimates(name: str) -> None:
    text = text_of(name)
    for tokenizer, expected in ESTIMATES["texts"][name].items():
        actual: dict[str, object] = {"whole": estimate_tokens(text, tokenizer=tokenizer)}
        for size in ESTIMATES["windows"]:
            pieces = windows(text, size)
            actual[str(size)] = [estimate_tokens(w, tokenizer=tokenizer) for w in pieces]
        assert actual == expected, tokenizer


def without_text(chunk: Any) -> dict[str, Any]:
    wire: dict[str, Any] = to_wire(chunk)
    del wire["text"]
    return wire


@pytest.mark.parametrize(
    "case", CHUNKS["chunkText"], ids=lambda c: f"{c['text']}-{json.dumps(c['opts'])}"
)
def test_chunk_text(case: dict[str, Any]) -> None:
    text = text_of(case["text"])
    chunks = chunk_text(text, **kwargs(case["opts"]))
    assert [without_text(c) for c in chunks] == case["chunks"]
    assert all(c.text == text[c.start : c.end] for c in chunks)


@pytest.mark.parametrize("case", CHUNKS["chunkDocuments"], ids=lambda c: json.dumps(c["opts"]))
def test_chunk_documents(case: dict[str, Any]) -> None:
    docs: list[ChunkDocument[dict[str, str]]] = []
    for i, name in enumerate(case["texts"]):
        doc: ChunkDocument[dict[str, str]] = {"text": text_of(name)}
        if i % 2 == 0:
            doc["metadata"] = {"name": name}
        docs.append(doc)
    chunks = chunk_documents(docs, **kwargs(case["opts"]))
    wire = [without_text(c) for c in chunks]
    for item in wire:
        item.pop("metadata", None)
    assert wire == case["chunks"]
    for c in chunks:
        assert c.metadata == docs[c.doc].get("metadata")
        assert c.text == docs[c.doc]["text"][c.start : c.end]


@pytest.mark.parametrize(
    "case",
    CHUNKS["truncateToTokens"],
    ids=lambda c: f"{c['text']}-{c['max']}-{json.dumps(c['opts'])}",
)
def test_truncate_to_tokens(case: dict[str, Any]) -> None:
    text = text_of(case["text"])
    assert truncate_to_tokens(text, case["max"], **kwargs(case["opts"])) == case["returns"]
