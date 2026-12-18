"""Extract and repair JSON from LLM replies; tags and code blocks.

>>> from llmmend.json import extract_json
>>> extract_json("Sure! {'name': 'Ada', tags: ['x',]}").value
{'name': 'Ada', 'tags': ['x']}
"""

from llmmend._errors import LlmmendError, LlmmendErrorCode, LlmmendJsonError
from llmmend.json._code_blocks import CodeBlock, extract_code_blocks
from llmmend.json._extract import (
    Expect,
    ExtractResult,
    JsonFailure,
    JsonOk,
    JsonSchemaMismatch,
    Pick,
    RepairLevel,
    aextract_json,
    extract_all_json,
    extract_json,
    extract_json_or_raise,
)
from llmmend.json._issue import CoercedType, ExtractError, Issue, IssueCode, JsonValue
from llmmend.json._partial import PartialJson, parse_partial_json
from llmmend.json._repair import RepairedJson, repair_json
from llmmend.json._tags import (
    ExtractTagResult,
    Tag,
    TagNotFound,
    TagOk,
    TagTruncated,
    extract_all_tags,
    extract_tag,
)
from llmmend.json._validate import (
    AdapterLike,
    AsyncValidator,
    ModelLike,
    SchemaIssue,
    SchemaMismatch,
    Validator,
)

__all__ = [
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
]
