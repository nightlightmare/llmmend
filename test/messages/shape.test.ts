import { describe, expect, it } from 'vitest'
import { messageClass, toolParts } from '../../src/messages/shape'

const classOf = (m: object) => messageClass(m, toolParts(m)[1])

describe('toolParts: the tool call and tool result table (spec §2.3)', () => {
  it('reads Chat Completions calls from tool_calls[].id and results from role tool', () => {
    const call = {
      role: 'assistant',
      content: null,
      tool_calls: [
        { id: 'call_1', type: 'function', function: { name: 'f', arguments: '{}' } },
        { id: 'call_2', type: 'function', function: { name: 'g', arguments: '{}' } },
      ],
    }
    expect(toolParts(call)).toEqual([['call_1', 'call_2'], []])
    expect(toolParts({ role: 'tool', tool_call_id: 'call_1', content: '22' })).toEqual([
      [],
      ['call_1'],
    ])
  })

  it('gives null for Ollama native calls and results, which have no ids', () => {
    const call = { role: 'assistant', tool_calls: [{ function: { name: 'f', arguments: {} } }] }
    expect(toolParts(call)).toEqual([[null], []])
    expect(toolParts({ role: 'tool', content: '22', tool_name: 'f' })).toEqual([[], [null]])
  })

  it('reads Anthropic tool_use.id and tool_result.tool_use_id', () => {
    const call = {
      role: 'assistant',
      content: [
        { type: 'text', text: 'Let me check.' },
        { type: 'tool_use', id: 'toolu_1', name: 'f', input: {} },
      ],
    }
    expect(toolParts(call)).toEqual([['toolu_1'], []])
    const result = {
      role: 'user',
      content: [
        { type: 'tool_result', tool_use_id: 'toolu_1', content: '22' },
        { type: 'tool_result', tool_use_id: 'toolu_2', content: '23' },
      ],
    }
    expect(toolParts(result)).toEqual([[], ['toolu_1', 'toolu_2']])
  })

  it('reads Gemini functionCall and functionResponse ids, null when absent', () => {
    const call = {
      role: 'model',
      parts: [{ functionCall: { name: 'f', args: {} } }, { functionCall: { id: 'a', name: 'g' } }],
    }
    expect(toolParts(call)).toEqual([[null, 'a'], []])
    const result = {
      role: 'user',
      parts: [
        { functionResponse: { name: 'f', response: {} } },
        { functionResponse: { id: 'a', name: 'g', response: {} } },
      ],
    }
    expect(toolParts(result)).toEqual([[], [null, 'a']])
  })

  it('reads Responses *_call items with a call_id and *_call_output items', () => {
    expect(toolParts({ type: 'function_call', call_id: 'c1', name: 'f', arguments: '{}' })).toEqual(
      [['c1'], []],
    )
    expect(toolParts({ type: 'custom_tool_call', call_id: 'c2', input: 'x' })).toEqual([['c2'], []])
    expect(toolParts({ type: 'function_call_output', call_id: 'c1', output: '22' })).toEqual([
      [],
      ['c1'],
    ])
    expect(toolParts({ type: 'function_call_output', output: '22' })).toEqual([[], [null]])
  })

  it('does not take server-side tools for calls', () => {
    expect(toolParts({ type: 'web_search_call', id: 'ws_1', status: 'completed' })).toEqual([
      [],
      [],
    ])
    expect(toolParts({ type: 'mcp_call', id: 'mcp_1', name: 'f', output: 'x' })).toEqual([[], []])
    const anthropic = {
      role: 'assistant',
      content: [{ type: 'server_tool_use', id: 'srvtoolu_1', name: 'web_search', input: {} }],
    }
    expect(toolParts(anthropic)).toEqual([[], []])
  })

  it('reads AI SDK tool-call and tool-result toolCallId', () => {
    const call = {
      role: 'assistant',
      content: [{ type: 'tool-call', toolCallId: 't1', toolName: 'f', input: {} }],
    }
    expect(toolParts(call)).toEqual([['t1'], []])
    // A tool message: its parts are the results, not one Chat Completions result.
    const result = {
      role: 'tool',
      content: [
        {
          type: 'tool-result',
          toolCallId: 't1',
          toolName: 'f',
          output: { type: 'text', value: '' },
        },
        {
          type: 'tool-result',
          toolCallId: 't2',
          toolName: 'g',
          output: { type: 'text', value: '' },
        },
      ],
    }
    expect(toolParts(result)).toEqual([[], ['t1', 't2']])
  })

  it('gives null for ids that are not strings', () => {
    expect(toolParts({ tool_calls: [{ id: 7 }] })).toEqual([[null], []])
    expect(toolParts({ content: [{ type: 'tool_use' }] })).toEqual([[null], []])
    expect(toolParts({ role: 'tool', tool_call_id: 7 })).toEqual([[], [null]])
  })

  it('ignores odd values where parts should be', () => {
    expect(toolParts({})).toEqual([[], []])
    expect(toolParts({ content: 'text', parts: 'x', tool_calls: {} })).toEqual([[], []])
    expect(toolParts({ content: [null, 'x', 1], parts: [null, { functionCall: 'f' }] })).toEqual([
      [],
      [],
    ])
    expect(toolParts({ tool_calls: [null, 'x'] })).toEqual([[], []])
    expect(toolParts({ type: 7, call_id: 'c' })).toEqual([[], []])
    expect(toolParts({ type: 'function_call' })).toEqual([[], []])
  })
})

describe('messageClass (spec §2.2)', () => {
  it('takes system and developer for system messages', () => {
    expect(classOf({ role: 'system', content: 'Be brief.' })).toBe('system')
    expect(classOf({ role: 'developer', content: 'Be brief.' })).toBe('system')
  })

  it('takes messages holding a result, and role tool or function, for tool results', () => {
    expect(classOf({ role: 'tool', tool_call_id: 'c', content: '' })).toBe('result')
    expect(classOf({ role: 'function', name: 'f', content: '' })).toBe('result')
    expect(classOf({ role: 'user', content: [{ type: 'tool_result', tool_use_id: 'a' }] })).toBe(
      'result',
    )
    expect(classOf({ role: 'user', parts: [{ functionResponse: { name: 'f' } }] })).toBe('result')
    expect(classOf({ type: 'function_call_output', call_id: 'c', output: '' })).toBe('result')
  })

  it('takes a user message without results for a turn start', () => {
    expect(classOf({ role: 'user', content: 'Hi' })).toBe('turn')
    expect(classOf({ role: 'user', parts: [{ text: 'Hi' }] })).toBe('turn')
    expect(classOf({ type: 'message', role: 'user', content: 'Hi' })).toBe('turn')
  })

  it('takes a Responses reasoning item for glued', () => {
    expect(classOf({ type: 'reasoning', id: 'rs_1', summary: [] })).toBe('glued')
  })

  it('takes model messages, items without role and unknown objects for other', () => {
    expect(classOf({ role: 'assistant', content: 'Hi' })).toBe('other')
    expect(classOf({ role: 'model', parts: [{ text: 'Hi' }] })).toBe('other')
    expect(classOf({ type: 'function_call', call_id: 'c', name: 'f' })).toBe('other')
    expect(classOf({ role: 'narrator', content: 'Hi' })).toBe('other')
    expect(classOf({})).toBe('other')
  })
})
