// The estimated tokens one message takes, from a walk over its fields (spec §2.4): text as text,
// tool arguments and structured results as their JSON, metadata skipped, media as a constant.
import { estimateTokens, type Tokenizer } from '../chunk/tokens'
import { toolParts } from './shape'

export interface MessageTokenOptions {
  /** The tokenizer `estimateTokens` imitates, and whose overhead and media constants apply. Default `'o200k'`. */
  tokenizer?: Tokenizer
  /** Counts text exactly; the tokenizer's overhead and media constants still apply. */
  countTokens?: (text: string) => number
  /** Tokens per image, audio or file part. Default per tokenizer: 765, 1568, 1120. */
  mediaTokens?: number
}

// Tokens each message adds besides its content, and each tool call or result part in it.
// Provisional: OpenAI documents 3 per message for its chat models; the rest awaits measurement
// against the Providers' counting endpoints.
const OVERHEAD: Record<Tokenizer, { message: number; toolPart: number }> = {
  o200k: { message: 3, toolPart: 3 },
  claude: { message: 3, toolPart: 3 },
  gemini: { message: 3, toolPart: 3 },
}

// A full-size image: 1024×1024 at high detail on OpenAI's tile models (85 + 4 × 170), Claude's
// standard-tier image cap, Gemini 3's default image resolution. Errs high, the safe side.
const MEDIA_TOKENS: Record<Tokenizer, number> = { o200k: 765, claude: 1568, gemini: 1120 }

const METADATA =
  /^(?:type|role|id|status|signature|thoughtSignature|encrypted_content|cache_control|providerOptions|providerMetadata|mimeType|media_type|mediaType|detail)$|(?:_id|Id)$/

const STRUCTURED = /^(?:input|args|arguments|response|output)$/

// Plus the AI SDK's media parts of tool output (`media`, `image-data`, `file-url`…).
const MEDIA_TYPE =
  /^(?:image|image_url|input_image|input_audio|file|input_file|media|(?:image|file)-(?:data|url))$/

type Fields = Record<string, unknown>

function isMedia(part: Fields): boolean {
  const { type } = part
  return (
    MEDIA_TYPE.test(String(type)) ||
    (type === 'document' &&
      !/^(?:text|content)$/.test(String((part.source as Fields | undefined)?.type))) ||
    !!part.inlineData ||
    !!part.fileData
  )
}

/** A counter of messages for `options`; `caller` names the function in errors. */
export function messageCounter(
  options: MessageTokenOptions,
  caller: string,
): (message: object) => number {
  const tokenizer = options.tokenizer ?? 'o200k'
  if (!Object.hasOwn(OVERHEAD, tokenizer))
    throw new TypeError(`${caller}: unknown tokenizer "${tokenizer}"`)
  const count = options.countTokens ?? ((text: string) => estimateTokens(text, { tokenizer }))
  const media = options.mediaTokens ?? MEDIA_TOKENS[tokenizer]
  const { message: perMessage, toolPart } = OVERHEAD[tokenizer]
  // The objects on the current path, so a cycle is walked once instead of forever.
  const path = new Set<object>()

  const json = (value: object): number => {
    let found = 0
    let text: string | undefined
    try {
      text = JSON.stringify(value, (_, v: unknown) =>
        typeof v === 'object' && v !== null && isMedia(v as Fields) ? void (found += media) : v,
      )
    } catch {
      // A cycle or a BigInt: not JSON, so walk it instead.
      return walk(value)
    }
    return (text ? count(text) : 0) + found
  }

  const walk = (value: unknown): number => {
    if (typeof value === 'string') return count(value)
    if (typeof value === 'number' || typeof value === 'boolean') return count(String(value))
    if (typeof value !== 'object' || value === null || path.has(value)) return 0
    if (isMedia(value as Fields)) return media
    path.add(value)
    let tokens = 0
    if (Array.isArray(value)) for (const item of value) tokens += walk(item)
    else
      for (const [key, v] of Object.entries(value)) {
        if (METADATA.test(key)) continue
        // Ollama's native API sends images as a list of base64 strings.
        if (key === 'images' && Array.isArray(v)) tokens += v.length * media
        else if (STRUCTURED.test(key) && typeof v === 'object' && v !== null) tokens += json(v)
        else tokens += walk(v)
      }
    path.delete(value)
    return tokens
  }

  return (message) => {
    const [calls, results] = toolParts(message)
    return perMessage + toolPart * (calls.length + results.length) + walk(message)
  }
}

/**
 * Estimates the tokens one message takes in the Provider's own shape (Anthropic, OpenAI Chat
 * Completions and compatible APIs, OpenAI Responses input items, Gemini `contents`, AI SDK
 * `ModelMessage`): its text, tool arguments as JSON, `mediaTokens` per image, audio or file part,
 * and a per-message overhead. Metadata (ids, signatures, cache control) is not counted.
 */
export function estimateMessageTokens(message: object, options: MessageTokenOptions = {}): number {
  if (typeof message !== 'object' || message === null)
    throw new TypeError('estimateMessageTokens: message is not an object')
  return messageCounter(options, 'estimateMessageTokens')(message)
}
