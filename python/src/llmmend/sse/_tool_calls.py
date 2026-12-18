"""Tool calls assembled from LLM events: arguments repaired, then validated by their model."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, TypeAlias

from llmmend._errors import LlmmendError
from llmmend._text import js_trim
from llmmend.json import Issue, SchemaIssue
from llmmend.json._coerce import coerce_async, coerce_sync
from llmmend.json._parser import ParseFailure, parse_json
from llmmend.json._validate import Validated, async_validator, sync_validator

ToolCallError: TypeAlias = Literal[
    "truncated", "unparseable", "max_depth", "schema_mismatch", "unknown_tool"
]
"""Why a tool call cannot be used. `truncated`: the arguments were cut off (never completed,
since running half a call is unsafe); `unknown_tool`: the model called a tool missing from
`tools`. Closed: adding a member is a minor release (ADR 0002)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallOk:
    """A usable call with JSON arguments in `args` (validated when its tool has a model)."""

    ok: Literal[True] = field(default=True, init=False)
    index: int
    """The call's Block."""
    id: str
    name: str
    custom: Literal[False] = False
    args: Any
    issues: tuple[Issue, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class CustomToolCallOk:
    """A usable call to a custom tool: its free-form text in `input`."""

    ok: Literal[True] = field(default=True, init=False)
    index: int
    id: str
    name: str
    custom: Literal[True] = field(default=True, init=False)
    input: Any
    issues: tuple[Issue, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallFailed:
    """A call that cannot be used, with the arguments as the model wrote them in `args_text`."""

    ok: Literal[False] = field(default=False, init=False)
    index: int
    id: str
    name: str
    custom: bool = False
    error: ToolCallError
    args_text: str
    issues: tuple[Issue, ...]
    schema_issues: tuple[SchemaIssue, ...] | None = None


ToolCall: TypeAlias = ToolCallOk | CustomToolCallOk | ToolCallFailed
"""One tool call of an answer; narrow it by `ok` (and `custom`)."""


@dataclass(slots=True)
class PendingToolCall:
    """A tool call while its Block streams: what `tool_call_start` and the deltas gave."""

    index: int
    id: str
    name: str
    custom: bool
    parts: list[str] = field(default_factory=list)

    @property
    def args_text(self) -> str:
        """The arguments so far."""
        if len(self.parts) > 1:
            self.parts[:] = ["".join(self.parts)]
        return self.parts[0] if self.parts else ""


@dataclass(slots=True)
class _Parsed:
    """Arguments parsed, ready for the tool's model (None when there is none)."""

    call: PendingToolCall
    value: Any
    issues: tuple[Issue, ...]
    model: Any


def _parse(call: PendingToolCall, tools: Mapping[str, Any] | None) -> ToolCall | _Parsed:
    args_text = call.args_text
    if tools is not None and call.name not in tools:
        return ToolCallFailed(
            index=call.index,
            id=call.id,
            name=call.name,
            custom=call.custom,
            error="unknown_tool",
            args_text=args_text,
            issues=(),
        )
    value: Any = args_text
    issues: tuple[Issue, ...] = ()
    if not call.custom:
        # A tool without parameters may stream no argument text at all.
        if not js_trim(args_text):
            value = {}
        else:
            parsed = parse_json(args_text, repair="syntax")
            if isinstance(parsed, ParseFailure):
                return ToolCallFailed(
                    index=call.index,
                    id=call.id,
                    name=call.name,
                    custom=call.custom,
                    error=parsed.error,
                    args_text=args_text,
                    issues=tuple(parsed.issues),
                )
            value = parsed.value
            issues = tuple(parsed.issues)
    model = None if tools is None else tools[call.name]
    return _Parsed(call, value, issues, model)


def _finish(parsed: _Parsed, validated: Validated | None) -> ToolCall:
    call, value = parsed.call, parsed.value
    if validated is not None:
        if validated.issues is not None:
            return ToolCallFailed(
                index=call.index,
                id=call.id,
                name=call.name,
                custom=call.custom,
                error="schema_mismatch",
                args_text=call.args_text,
                issues=parsed.issues,
                schema_issues=validated.issues,
            )
        value = validated.value
    if call.custom:
        return CustomToolCallOk(
            index=call.index, id=call.id, name=call.name, input=value, issues=parsed.issues
        )
    return ToolCallOk(
        index=call.index, id=call.id, name=call.name, args=value, issues=parsed.issues
    )


def _ordered(calls: Iterable[PendingToolCall]) -> list[PendingToolCall]:
    return sorted(calls, key=lambda c: c.index)


def finish_tool_calls(
    calls: Iterable[PendingToolCall],
    tools: Mapping[str, Any] | None,
    coerce: bool,
    twin: str,
) -> tuple[ToolCall, ...]:
    """The calls collected from a stream as tool calls, in Block order (sync validators only)."""
    out: list[ToolCall] = []
    for call in _ordered(calls):
        parsed = _parse(call, tools)
        if not isinstance(parsed, _Parsed):
            out.append(parsed)
            continue
        if parsed.model is None:
            out.append(_finish(parsed, None))
            continue
        validate = sync_validator(parsed.model)
        try:
            validated = validate(parsed.value)
            if validated.issues is not None and coerce:
                coerced = coerce_sync(parsed.value, validated, validate)
                validated = coerced.result
                parsed.issues = (*parsed.issues, *coerced.issues)
        except LlmmendError as error:
            if error.code != "async_schema":
                raise
            raise LlmmendError(
                "async_schema", f"A tool's model validates asynchronously: use {twin}"
            ) from None
        out.append(_finish(parsed, validated))
    return tuple(out)


async def afinish_tool_calls(
    calls: Iterable[PendingToolCall], tools: Mapping[str, Any] | None, coerce: bool
) -> tuple[ToolCall, ...]:
    """`finish_tool_calls` with validators that may answer asynchronously."""
    out: list[ToolCall] = []
    for call in _ordered(calls):
        parsed = _parse(call, tools)
        if not isinstance(parsed, _Parsed):
            out.append(parsed)
            continue
        if parsed.model is None:
            out.append(_finish(parsed, None))
            continue
        validate: Callable[[Any], Awaitable[Validated]] = async_validator(parsed.model)
        validated = await validate(parsed.value)
        if validated.issues is not None and coerce:
            coerced = await coerce_async(parsed.value, validated, validate)
            validated = coerced.result
            parsed.issues = (*parsed.issues, *coerced.issues)
        out.append(_finish(parsed, validated))
    return tuple(out)
