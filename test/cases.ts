// Runs the shared call cases in test/fixtures/cases/ (ADR 0005; format in
// test/fixtures/README.md). The Python suite reads the same files.
import { expect } from 'vitest'
import { trusted } from '../src/prompt/index'
import { LlmmendHttpError } from '../src/shared/errors'
import { fixtureDir } from './fixtures'
import { type Shape, shapeSchema } from './shape'

export interface Case {
  call: string
  args: unknown[]
  opts?: Record<string, unknown>
  returns?: unknown
  matches?: unknown
  throws?: { name: string; code?: string } & Record<string, unknown>
  comment?: string
}

const files = fixtureDir('cases')

/** A recorded HTTP error response, as in `errors/` and `{ $http }`. */
export interface Recorded {
  status: number
  headers: Record<string, string>
  body: string
}

/** The cases of `test/fixtures/cases/<name>.json`. */
export function cases(name: string): Case[] {
  const text = files.get(`${name}.json`)
  if (text === undefined) throw new Error(`no cases named ${name}`)
  return JSON.parse(text) as Case[]
}

const NUMBERS: Record<string, number> = {
  NaN: Number.NaN,
  Infinity: Number.POSITIVE_INFINITY,
  '-Infinity': Number.NEGATIVE_INFINITY,
  '-0': -0,
}

/** Bytes from their hex digits. */
function hexBytes(hex: string): Uint8Array {
  const bytes = new Uint8Array(hex.length / 2)
  for (let i = 0; i < bytes.length; i++) bytes[i] = Number.parseInt(hex.slice(2 * i, 2 * i + 2), 16)
  return bytes
}

let segmenter: Intl.Segmenter | undefined

/** The token counters a `{ $count }` names. */
const COUNTERS: Record<string, (text: string) => number> = {
  chars: (text) => [...text].length,
  length: (text) => text.length,
  graphemes: (text) => [...(segmenter ??= new Intl.Segmenter()).segment(text)].length,
}

/**
 * Replaces `{ $num }`, `{ $at }` (a UTF-16 offset, as is), `{ $shape }` (a schema), `{ $bytes }`
 * (hex digits, as a `Uint8Array`), `{ $count }` (a token counter), `{ $regex }` (a regular
 * expression), `{ $trusted }` (`trusted(text)`), `{ $http }` (an `LlmmendHttpError`) and
 * `{ $event }` (a stream `error` event).
 */
export function decode(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(decode)
  if (value !== null && typeof value === 'object') {
    const record = value as Record<string, unknown>
    if ('$num' in record) return NUMBERS[record.$num as string]
    if ('$bytes' in record) return hexBytes(record.$bytes as string)
    if ('$at' in record) return record.$at
    if ('$shape' in record) return shapeSchema(record.$shape as Shape)
    if ('$count' in record) return COUNTERS[record.$count as string]
    if ('$regex' in record) return new RegExp(record.$regex as string)
    if ('$trusted' in record) return trusted(record.$trusted as string)
    if ('$http' in record) {
      const { status, headers, body } = record.$http as Recorded
      return new LlmmendHttpError(status, new Headers(headers), body)
    }
    if ('$event' in record) return { type: 'error', ...(record.$event as object) }
    return Object.fromEntries(Object.entries(record).map(([k, v]) => [k, decode(v)]))
  }
  return value
}

/** A readable test name for a case. */
export function title(c: Case): string {
  const args = [...c.args, ...(c.opts ? [c.opts] : [])]
  return `${c.call}(${args.map((a) => JSON.stringify(a).slice(0, 60)).join(', ')})`
}

/** `[title, case]` pairs for `it.each`. */
export const named = (list: Case[]): [string, Case][] => list.map((c) => [title(c), c])

type Fn = (...args: unknown[]) => unknown

/** Runs a case against the functions in `fns` and checks its outcome. */
export async function expectCase(fns: object, c: Case): Promise<void> {
  const fn = (fns as Record<string, Fn | undefined>)[c.call]
  if (!fn) throw new Error(`no function ${c.call}`)
  const args = [...(decode(c.args) as unknown[]), ...(c.opts ? [decode(c.opts)] : [])]
  if (c.throws) {
    let error: unknown
    try {
      await fn(...args)
    } catch (e) {
      error = e
    }
    expect(error).toBeInstanceOf(Error)
    const record = error as Record<string, unknown>
    for (const [key, want] of Object.entries(c.throws)) {
      if (want === null) expect(record).not.toHaveProperty(key)
      else expect(record[key]).toEqual(want)
    }
    return
  }
  const result = await fn(...args)
  if ('returns' in c) expect(result).toEqual(decode(c.returns))
  if ('matches' in c) {
    if (typeof c.matches === 'string') expect(result).toMatch(new RegExp(c.matches))
    else expect(result).toMatchObject(decode(c.matches) as object)
  }
}
