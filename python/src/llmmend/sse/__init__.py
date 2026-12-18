r"""Parse SSE streams from any Provider into one set of events; serve SSE back out.

Sync and async twins over one sans-I/O core (ADR 0008): `stream_llm` / `astream_llm`,
`parse_sse`, `stream_text`, `collect_text`, `stream_json`, `stream_tool_calls`, `serve_sse`.

>>> from llmmend.sse import collect_text
>>> collect_text([b'data: {"choices":[{"delta":{"content":"Hi!"},"finish_reason":"stop"}]}\n\n',
...               b"data: [DONE]\n\n"]).text
'Hi!'
"""

from llmmend._errors import LlmmendError, LlmmendErrorCode, LlmmendHttpError
from llmmend._usage import LlmUsage
from llmmend._wire import to_wire
from llmmend.sse._events import (
    DoneEvent,
    ErrorEvent,
    LlmEvent,
    OtherEvent,
    Provider,
    ProviderAdapter,
    ProviderName,
    ReasoningEvent,
    ReasoningSignatureEvent,
    SSEEvent,
    StopReason,
    TextEvent,
    ToolCallDeltaEvent,
    ToolCallStartEvent,
    UsageEvent,
)
from llmmend.sse._parse import aparse_sse, parse_sse
from llmmend.sse._serve import SSE_HEADERS, SSEMessage, aserve_sse, encode_sse, serve_sse
from llmmend.sse._sources import AsyncSource, SyncSource
from llmmend.sse._stream import (
    CollectedText,
    acollect_text,
    astream_llm,
    astream_text,
    collect_text,
    stream_llm,
    stream_text,
)
from llmmend.sse._stream_json import (
    StreamJsonDone,
    StreamJsonItem,
    StreamJsonPartial,
    astream_json,
    stream_json,
)
from llmmend.sse._stream_tool_calls import (
    StreamToolCallsItem,
    ToolCallPartialItem,
    ToolCallsDone,
    ToolCallTextItem,
    astream_tool_calls,
    stream_tool_calls,
)
from llmmend.sse._tool_calls import (
    CustomToolCallOk,
    ToolCall,
    ToolCallError,
    ToolCallFailed,
    ToolCallOk,
)

__all__ = [
    "SSE_HEADERS",
    "AsyncSource",
    "CollectedText",
    "CustomToolCallOk",
    "DoneEvent",
    "ErrorEvent",
    "LlmEvent",
    "LlmUsage",
    "LlmmendError",
    "LlmmendErrorCode",
    "LlmmendHttpError",
    "OtherEvent",
    "Provider",
    "ProviderAdapter",
    "ProviderName",
    "ReasoningEvent",
    "ReasoningSignatureEvent",
    "SSEEvent",
    "SSEMessage",
    "StopReason",
    "StreamJsonDone",
    "StreamJsonItem",
    "StreamJsonPartial",
    "StreamToolCallsItem",
    "SyncSource",
    "TextEvent",
    "ToolCall",
    "ToolCallDeltaEvent",
    "ToolCallError",
    "ToolCallFailed",
    "ToolCallOk",
    "ToolCallPartialItem",
    "ToolCallStartEvent",
    "ToolCallTextItem",
    "ToolCallsDone",
    "UsageEvent",
    "acollect_text",
    "aparse_sse",
    "aserve_sse",
    "astream_json",
    "astream_llm",
    "astream_text",
    "astream_tool_calls",
    "collect_text",
    "encode_sse",
    "parse_sse",
    "serve_sse",
    "stream_json",
    "stream_llm",
    "stream_text",
    "stream_tool_calls",
    "to_wire",
]
