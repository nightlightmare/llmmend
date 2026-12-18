// Recognises what a message is in the Provider's own shape (ADR 0010): its class, and the tool
// calls and tool results it holds, from a fixed table of fields per shape (spec §2.2, §2.3).

/** A tool call's or result's id; `null` where the shape has none (Gemini without ids, Ollama). */
export type ToolId = string | null

/** system, tool result, turn start, glued to the next item (Responses `reasoning`), or other. */
export type MessageClass = 'system' | 'result' | 'turn' | 'glued' | 'other'

type Fields = Record<string, unknown>

const isFields = (value: unknown): value is Fields => typeof value === 'object' && value !== null

const toolId = (value: unknown): ToolId => (typeof value === 'string' ? value : null)

const objects = (value: unknown): Fields[] => (Array.isArray(value) ? value.filter(isFields) : [])

/**
 * The tool calls and tool results in one message, in order: Chat Completions `tool_calls[].id`
 * and `role: 'tool'`; Anthropic `tool_use` / `tool_result`; Gemini `functionCall` /
 * `functionResponse`; Responses `*_call` items with a `call_id` / `*_call_output`; AI SDK
 * `tool-call` / `tool-result`. Server-side tools (no `call_id`, `server_tool_use`) are not calls.
 */
export function toolParts(message: object): [calls: ToolId[], results: ToolId[]] {
  const m = message as Fields
  const calls: ToolId[] = []
  const results: ToolId[] = []
  const { type } = m
  if (typeof type === 'string') {
    if (type.endsWith('_call_output')) results.push(toolId(m.call_id))
    else if (type.endsWith('_call') && typeof m.call_id === 'string') calls.push(m.call_id)
  }
  for (const call of objects(m.tool_calls)) calls.push(toolId(call.id))
  for (const part of objects(m.content)) {
    if (part.type === 'tool_use') calls.push(toolId(part.id))
    else if (part.type === 'tool_result') results.push(toolId(part.tool_use_id))
    else if (part.type === 'tool-call') calls.push(toolId(part.toolCallId))
    else if (part.type === 'tool-result') results.push(toolId(part.toolCallId))
  }
  for (const part of objects(m.parts)) {
    if (isFields(part.functionCall)) calls.push(toolId(part.functionCall.id))
    if (isFields(part.functionResponse)) results.push(toolId(part.functionResponse.id))
  }
  // A Chat Completions (or Ollama) tool message is one result; an AI SDK one holds result parts.
  if (m.role === 'tool' && !results.length) results.push(toolId(m.tool_call_id))
  return [calls, results]
}

/** The class of a message, given the results `toolParts` found in it. */
export function messageClass(message: object, results: readonly ToolId[]): MessageClass {
  const { role, type } = message as Fields
  if (role === 'system' || role === 'developer') return 'system'
  // `role: 'tool'` always holds a result (toolParts), so it needs no check of its own.
  if (results.length || role === 'function') return 'result'
  if (role === 'user') return 'turn'
  return type === 'reasoning' ? 'glued' : 'other'
}
