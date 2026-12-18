// Types of parity-files.mjs, for the test that imports it.
import type * as chunk from '../src/chunk/index'

export const TOKENIZERS: chunk.Tokenizer[]
export const WINDOWS: number[]
export const CHUNK_TEXTS: string[]
export function isEstimated(name: string): boolean
export function windows(text: string, size: number): string[]
export function estimatesFile(
  texts: ReadonlyMap<string, string>,
  api: Pick<typeof chunk, 'estimateTokens'>,
): string
export function chunksFile(
  texts: ReadonlyMap<string, string>,
  api: Pick<typeof chunk, 'chunkText' | 'chunkDocuments' | 'truncateToTokens'>,
): string
