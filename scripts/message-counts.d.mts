// Types of message-counts.mjs, for the tests that import it.
import type { Tokenizer } from '../src/chunk/index'
import type { MessageTokenOptions } from '../src/messages/index'

export type Target = 'anthropic' | 'gemini' | 'responses'
export interface Call {
  id: string
  name: string
  args: Record<string, unknown>
}
export interface Result {
  id: string
  name: string
  output: unknown
}
export interface Neutral {
  role: string
  text: string[]
  calls: Call[]
  results: Result[]
}
export interface Tool {
  name: string
  properties: Record<string, { type: string }>
}
export interface History {
  name: string
  fixture: string
  kept: number[]
  skip?: string
}
export interface TrimFixture {
  messages: object[]
  cases: { kept: number[] }[]
}
export type Estimate = (message: object, options?: MessageTokenOptions) => number

export const TARGETS: Record<Tokenizer, Target>
export const WORDS: string[]
export function toNeutral(messages: readonly object[]): Neutral[]
export function orphans(neutral: readonly Neutral[]): string[]
export function fromNeutral(neutral: readonly Neutral[], target: Target): Record<string, unknown>[]
export function toolsOf(neutral: readonly Neutral[]): Tool[]
export function requestBody(
  target: Target,
  messages: readonly object[],
  tools: readonly Tool[],
  model: string,
): Record<string, unknown>
export const TAIL: Neutral
export function needsTail(neutral: readonly Neutral[]): boolean
export function exactTokens(count: number, base: number, tailed: boolean, overhead: number): number
export function histories(fixtures: Iterable<[string, TrimFixture]>): History[]
export function exchanges(n: number): Neutral[]
export function toolExchanges(n: number): Neutral[]
export function fitLine(points: readonly [number, number][]): { slope: number; intercept: number }
export function textsOf(message: object, estimate: Estimate, tokenizer: Tokenizer): string[]
export function textTokens(
  message: object,
  estimate: Estimate,
  tokenizer: Tokenizer,
  exact: ReadonlyMap<string, number>,
): number
