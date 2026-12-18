"""llmmend: fix what your LLM returns. Pure Python, zero dependencies.

Import from the modules (`from llmmend.json import extract_json`); every public name is also
available here. The root loads nothing until a name is used: `import llmmend.json` does not load
the other modules.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from llmmend._errors import LlmmendError, LlmmendErrorCode, LlmmendJsonError
    from llmmend._wire import to_wire
    from llmmend.chunk import (
        Chunk,
        ChunkDocument,
        DocumentChunk,
        Tokenizer,
        chunk_documents,
        chunk_text,
        estimate_tokens,
        truncate_to_tokens,
    )
    from llmmend.json import (
        AdapterLike,
        AsyncValidator,
        CodeBlock,
        CoercedType,
        Expect,
        ExtractError,
        ExtractResult,
        ExtractTagResult,
        Issue,
        IssueCode,
        JsonFailure,
        JsonOk,
        JsonSchemaMismatch,
        JsonValue,
        ModelLike,
        PartialJson,
        Pick,
        RepairedJson,
        RepairLevel,
        SchemaIssue,
        SchemaMismatch,
        Tag,
        TagNotFound,
        TagOk,
        TagTruncated,
        Validator,
        aextract_json,
        extract_all_json,
        extract_all_tags,
        extract_code_blocks,
        extract_json,
        extract_json_or_raise,
        extract_tag,
        parse_partial_json,
        repair_json,
    )

# Which module owns each public name.
_OWNERS = {
    "LlmmendError": "llmmend._errors",
    "LlmmendErrorCode": "llmmend._errors",
    "LlmmendJsonError": "llmmend._errors",
    "to_wire": "llmmend._wire",
    **dict.fromkeys(
        (
            "AdapterLike",
            "AsyncValidator",
            "CodeBlock",
            "CoercedType",
            "Expect",
            "ExtractError",
            "ExtractResult",
            "ExtractTagResult",
            "Issue",
            "IssueCode",
            "JsonFailure",
            "JsonOk",
            "JsonSchemaMismatch",
            "JsonValue",
            "ModelLike",
            "PartialJson",
            "Pick",
            "RepairLevel",
            "RepairedJson",
            "SchemaIssue",
            "SchemaMismatch",
            "Tag",
            "TagNotFound",
            "TagOk",
            "TagTruncated",
            "Validator",
            "aextract_json",
            "extract_all_json",
            "extract_all_tags",
            "extract_code_blocks",
            "extract_json",
            "extract_json_or_raise",
            "extract_tag",
            "parse_partial_json",
            "repair_json",
        ),
        "llmmend.json",
    ),
    **dict.fromkeys(
        (
            "Chunk",
            "ChunkDocument",
            "DocumentChunk",
            "Tokenizer",
            "chunk_documents",
            "chunk_text",
            "estimate_tokens",
            "truncate_to_tokens",
        ),
        "llmmend.chunk",
    ),
}

__all__ = [
    "AdapterLike",
    "AsyncValidator",
    "Chunk",
    "ChunkDocument",
    "CodeBlock",
    "CoercedType",
    "DocumentChunk",
    "Expect",
    "ExtractError",
    "ExtractResult",
    "ExtractTagResult",
    "Issue",
    "IssueCode",
    "JsonFailure",
    "JsonOk",
    "JsonSchemaMismatch",
    "JsonValue",
    "LlmmendError",
    "LlmmendErrorCode",
    "LlmmendJsonError",
    "ModelLike",
    "PartialJson",
    "Pick",
    "RepairLevel",
    "RepairedJson",
    "SchemaIssue",
    "SchemaMismatch",
    "Tag",
    "TagNotFound",
    "TagOk",
    "TagTruncated",
    "Tokenizer",
    "Validator",
    "aextract_json",
    "chunk_documents",
    "chunk_text",
    "estimate_tokens",
    "extract_all_json",
    "extract_all_tags",
    "extract_code_blocks",
    "extract_json",
    "extract_json_or_raise",
    "extract_tag",
    "parse_partial_json",
    "repair_json",
    "to_wire",
    "truncate_to_tokens",
]


def __getattr__(name: str) -> Any:
    """Import the module that owns `name` on first use (PEP 562)."""
    owner = _OWNERS.get(name)
    if owner is None:
        raise AttributeError(f"module 'llmmend' has no attribute {name!r}")
    value = getattr(importlib.import_module(owner), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return list(__all__)
