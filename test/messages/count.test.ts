import { describe, expect, it } from 'vitest'
import { estimateTokens } from '../../src/chunk/index'
import * as root from '../../src/index'
import { estimateMessageTokens, type MessageTokenOptions } from '../../src/messages/index'

/** The texts a message's count is made of, in walk order, with a counter that records them. */
function counted(message: object, options: MessageTokenOptions = {}): string[] {
  const texts: string[] = []
  estimateMessageTokens(message, {
    ...options,
    countTokens: (text) => {
      texts.push(text)
      return 0
    },
  })
  return texts
}

// One token per character: easy sums.
const chars = { countTokens: (text: string) => text.length }

describe('estimateMessageTokens', () => {
  it('is re-exported from the root', () => {
    expect(root.estimateMessageTokens).toBe(estimateMessageTokens)
  })

  it('adds the per-message overhead to the text', () => {
    expect(estimateMessageTokens({ role: 'user', content: 'Hello' }, chars)).toBe(3 + 5)
    expect(estimateMessageTokens({}, chars)).toBe(3)
    expect(estimateMessageTokens({ role: 'user', content: 'Hello' })).toBe(
      3 + estimateTokens('Hello'),
    )
  })

  it('counts with the tokenizer preset by default', () => {
    const text = 'Привет, как дела? Сегодня отличная погода для прогулки.'
    const message = { role: 'user', content: text }
    for (const tokenizer of ['o200k', 'claude', 'gemini'] as const)
      expect(estimateMessageTokens(message, { tokenizer })).toBe(
        3 + estimateTokens(text, { tokenizer }),
      )
  })

  it('counts strings in nested arrays and objects, numbers and booleans as text', () => {
    const message = {
      role: 'user',
      content: [{ type: 'text', text: 'Hi' }, { nested: { deep: ['a', 'b'] } }],
      n: 42,
      flag: true,
      nothing: null,
      missing: undefined,
    }
    expect(counted(message)).toEqual(['Hi', 'a', 'b', '42', 'true'])
  })

  it('counts nothing for values that are not data', () => {
    expect(counted({ big: 1n, f: () => 1, s: Symbol('s') })).toEqual([])
  })

  it('skips metadata keys', () => {
    const message = {
      type: 'message',
      role: 'user',
      id: 'msg_1',
      status: 'completed',
      call_id: 'c',
      tool_use_id: 't',
      toolCallId: 't',
      signature: 's',
      thoughtSignature: 's',
      encrypted_content: 'e',
      cache_control: { type: 'ephemeral' },
      providerOptions: { anthropic: { cacheControl: { type: 'ephemeral' } } },
      providerMetadata: { openai: { itemId: 'x' } },
      mimeType: 'image/png',
      media_type: 'image/png',
      mediaType: 'image/png',
      detail: 'high',
      content: 'Hi',
    }
    expect(counted(message)).toEqual(['Hi'])
  })

  it('counts the tool name and other keys the model reads', () => {
    expect(counted({ name: 'get_weather', toolName: 'f', thinking: 'Hmm', summary: 'S' })).toEqual([
      'get_weather',
      'f',
      'Hmm',
      'S',
    ])
  })

  it('counts tool arguments and structured results as JSON', () => {
    const args = { city: 'Paris', days: [1, 2] }
    for (const key of ['input', 'args', 'arguments', 'response', 'output'])
      expect(counted({ [key]: args })).toEqual(['{"city":"Paris","days":[1,2]}'])
    expect(counted({ output: ['a', 1] })).toEqual(['["a",1]'])
  })

  it('counts string arguments and results as text', () => {
    expect(counted({ arguments: '{"city": "Paris"}', output: '22 °C' })).toEqual([
      '{"city": "Paris"}',
      '22 °C',
    ])
    expect(counted({ input: null, output: 7 })).toEqual(['7'])
  })

  it('adds the tool part overhead for each tool call and result', () => {
    const call = {
      role: 'assistant',
      content: [
        { type: 'tool_use', id: 'a', name: 'f', input: {} },
        { type: 'tool_use', id: 'b', name: 'f', input: {} },
      ],
    }
    expect(estimateMessageTokens(call, chars)).toBe(3 + 2 * 3 + 2 * ('f'.length + '{}'.length))
    const result = { role: 'tool', tool_call_id: 'a', content: '22' }
    expect(estimateMessageTokens(result, chars)).toBe(3 + 3 + 2)
  })

  describe('media', () => {
    const media = { countTokens: () => 0, mediaTokens: 100 }
    const parts: [string, object][] = [
      ['Anthropic image', { type: 'image', source: { type: 'base64', data: 'iVBOR' } }],
      ['Chat image_url', { type: 'image_url', image_url: { url: 'https://x/a.png' } }],
      ['Responses input_image', { type: 'input_image', image_url: 'https://x/a.png' }],
      ['Chat input_audio', { type: 'input_audio', input_audio: { data: 'UklG', format: 'wav' } }],
      ['Chat file', { type: 'file', file: { file_data: 'JVBER', filename: 'a.pdf' } }],
      ['Responses input_file', { type: 'input_file', file_id: 'file-1' }],
      ['AI SDK image', { type: 'image', image: 'iVBOR', mediaType: 'image/png' }],
      ['AI SDK file', { type: 'file', data: 'JVBER', mediaType: 'application/pdf' }],
      ['Anthropic PDF', { type: 'document', source: { type: 'base64', data: 'JVBER' } }],
      ['Anthropic URL document', { type: 'document', source: { type: 'url', url: 'https://x' } }],
      ['Anthropic file document', { type: 'document', source: { type: 'file', file_id: 'f' } }],
      ['document without source', { type: 'document' }],
      ['Gemini inlineData', { inlineData: { mimeType: 'image/png', data: 'iVBOR' } }],
      ['Gemini fileData', { fileData: { mimeType: 'video/mp4', fileUri: 'gs://a' } }],
      ['AI SDK tool output media', { type: 'media', data: 'iVBOR', mediaType: 'image/png' }],
      ['AI SDK tool output image-data', { type: 'image-data', data: 'iVBOR' }],
      ['AI SDK tool output file-url', { type: 'file-url', url: 'https://x/a.pdf' }],
    ]

    for (const [name, part] of parts)
      it(`counts a ${name} part as mediaTokens`, () => {
        expect(estimateMessageTokens({ role: 'user', content: [part] }, media)).toBe(3 + 100)
      })

    it('counts each Ollama native image as mediaTokens', () => {
      const message = { role: 'user', content: '', images: ['iVBOR', 'iVBOR'] }
      expect(estimateMessageTokens(message, media)).toBe(3 + 200)
      expect(counted({ images: 'not a list' })).toEqual(['not a list'])
    })

    it('walks an Anthropic document with a text or content source', () => {
      const text = {
        type: 'document',
        source: { type: 'text', media_type: 'text/plain', data: 'A' },
      }
      expect(counted(text)).toEqual(['A'])
      const content = {
        type: 'document',
        source: { type: 'content', content: [{ type: 'text', text: 'B' }] },
        title: 'T',
      }
      expect(counted(content)).toEqual(['B', 'T'])
    })

    it('does not take file_search_call or image_generation_call items for media', () => {
      expect(counted({ type: 'file_search_call', queries: ['q'] })).toEqual(['q'])
    })

    it('counts media inside tool arguments and results as mediaTokens, not JSON', () => {
      const result = {
        type: 'function_call_output',
        call_id: 'c',
        output: [
          { type: 'input_text', text: 'Here:' },
          { type: 'input_image', image_url: 'data:image/png;base64,iVBOR' },
        ],
      }
      expect(counted(result)).toEqual(['[{"type":"input_text","text":"Here:"},null]'])
      expect(estimateMessageTokens(result, { ...chars, mediaTokens: 100 })).toBe(
        3 + 3 + 100 + '[{"type":"input_text","text":"Here:"},null]'.length,
      )
      const aiSdk = {
        type: 'tool-result',
        toolCallId: 't',
        toolName: 'f',
        output: {
          type: 'content',
          value: [{ type: 'media', data: 'iVBOR', mediaType: 'image/png' }],
        },
      }
      expect(counted(aiSdk)).toEqual(['f', '{"type":"content","value":[null]}'])
      expect(estimateMessageTokens({ output: { type: 'image', data: 'x' } }, media)).toBe(3 + 100)
    })

    it('uses the preset media constant for each tokenizer', () => {
      const message = { role: 'user', content: [{ type: 'image_url', image_url: { url: 'x' } }] }
      const zero = { countTokens: () => 0 }
      expect(estimateMessageTokens(message, zero)).toBe(3 + 765)
      expect(estimateMessageTokens(message, { ...zero, tokenizer: 'o200k' })).toBe(3 + 765)
      expect(estimateMessageTokens(message, { ...zero, tokenizer: 'claude' })).toBe(3 + 1568)
      expect(estimateMessageTokens(message, { ...zero, tokenizer: 'gemini' })).toBe(3 + 1120)
      expect(estimateMessageTokens(message, { tokenizer: 'claude', mediaTokens: 0 })).toBe(3)
    })

    it('counts a 1 MB base64 image as mediaTokens, not its bytes', () => {
      const url = `data:image/png;base64,${'iVBORw0KGgo'.repeat(100_000)}`
      expect(url.length).toBeGreaterThan(1_000_000)
      for (const message of [
        { role: 'user', content: [{ type: 'image_url', image_url: { url } }] },
        { role: 'user', content: [{ type: 'input_image', image_url: url }] },
        { role: 'user', parts: [{ inlineData: { mimeType: 'image/png', data: url.slice(22) } }] },
        { role: 'user', content: '', images: [url.slice(22)] },
      ])
        expect(estimateMessageTokens(message)).toBe(3 + 765)
    })
  })

  it('honours countTokens and still takes overhead and media from tokenizer', () => {
    const message = {
      role: 'user',
      content: [
        { type: 'text', text: 'abc' },
        { type: 'image', source: { type: 'url', url: 'x' } },
      ],
    }
    expect(estimateMessageTokens(message, { ...chars, tokenizer: 'claude' })).toBe(3 + 3 + 1568)
  })

  it('propagates an error countTokens throws', () => {
    const boom = () => {
      throw new Error('boom')
    }
    expect(() => estimateMessageTokens({ content: 'x' }, { countTokens: boom })).toThrow('boom')
    expect(() => estimateMessageTokens({ input: { a: 1 } }, { countTokens: boom })).toThrow('boom')
  })

  it('never throws on odd contents: cycles and BigInt', () => {
    const cyclic: Record<string, unknown> = { role: 'user', content: 'Hi' }
    cyclic.self = cyclic
    cyclic.input = { back: cyclic, a: 'x' }
    expect(counted(cyclic)).toEqual(['Hi', 'x'])
    // The same object twice, side by side, is not a cycle.
    const shared = { text: 'y' }
    expect(counted({ content: [shared, shared] })).toEqual(['y', 'y'])
    expect(counted({ input: { n: 1n, s: 'z' } })).toEqual(['z'])
  })

  it('counts a top-level array like any array', () => {
    expect(counted(['a', { text: 'b' }])).toEqual(['a', 'b'])
  })

  it('never mutates the message', () => {
    const message = {
      role: 'assistant',
      content: [{ type: 'tool_use', id: 'a', name: 'f', input: { q: [1] } }],
    }
    const copy = structuredClone(message)
    estimateMessageTokens(message)
    expect(message).toEqual(copy)
  })

  it('throws a TypeError for a message that is not an object', () => {
    for (const bad of [null, undefined, 'Hi', 42, true])
      expect(() => estimateMessageTokens(bad as unknown as object)).toThrow(
        new TypeError('estimateMessageTokens: message is not an object'),
      )
  })

  it('throws a TypeError for an unknown tokenizer', () => {
    for (const tokenizer of ['cl100k', 'toString', ''])
      expect(() =>
        estimateMessageTokens({}, { tokenizer } as unknown as MessageTokenOptions),
      ).toThrow(new TypeError(`estimateMessageTokens: unknown tokenizer "${tokenizer}"`))
  })
})
