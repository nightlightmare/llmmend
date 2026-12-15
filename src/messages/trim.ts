// Trims a history to a token budget by dropping whole messages at cut points (spec §2.5,
// ADR 0011): whole turns oldest first, then the newest turn's oldest tool exchanges, then the
// minimal set, flagged `oversized`.
import { messageCounter, type MessageTokenOptions } from './count'
import { messageClass, toolParts, type MessageClass } from './shape'

/** `keep-system` pins every system and developer message in place; `drop-oldest` pins nothing. */
export type TrimStrategy = 'drop-oldest' | 'keep-system'

export interface TrimHistoryOptions<M> extends MessageTokenOptions {
  /** The most tokens the kept messages may take. Required. */
  budget: number
  /** Default `'keep-system'`. */
  strategy?: TrimStrategy
  /** Exact tokens of one message, overhead included; replaces the estimate. */
  countMessage?: (message: M) => number
}

export interface TrimmedHistory<M> {
  /** The kept messages, the caller's own objects in input order. */
  messages: M[]
  /** The dropped messages, in input order. */
  dropped: M[]
  /** The sum of the kept messages' counts. */
  tokens: number
  /** The minimal set alone is over budget; absent otherwise. */
  oversized?: true
}

/**
 * Drops the oldest messages of a conversation, kept in the Provider's own shape, until it fits
 * `budget` tokens. Whole messages only, cut where no tool call is parted from its result: whole
 * turns first, then the newest turn's oldest tool exchanges, keeping the user message that opened
 * it. Pinned system messages (`keep-system`), the newest turn's opening message and the last
 * message with its exchange are never dropped; when they alone are over budget they come back
 * with `oversized: true`. Returns new arrays of the same objects; the input is never mutated.
 */
export function trimHistory<M extends object>(
  messages: readonly M[],
  options: TrimHistoryOptions<M>,
): TrimmedHistory<M> {
  if (!Array.isArray(messages)) throw new TypeError('trimHistory: messages must be an array')
  const { budget, strategy = 'keep-system', countMessage } = options
  if (typeof budget !== 'number' || !(budget >= 0))
    throw new RangeError('trimHistory: budget must be a number ≥ 0')
  if (strategy !== 'keep-system' && strategy !== 'drop-oldest')
    throw new TypeError(`trimHistory: unknown strategy "${strategy}"`)
  // Built even with `countMessage`, so an unknown tokenizer still throws.
  const count = messageCounter(options, 'trimHistory')
  const n = messages.length
  const classes: MessageClass[] = []
  const tokens: number[] = []
  // The earliest call that each message answers a result of, or the message itself.
  const starts: number[] = []
  const open = new Map<string, number>()
  const queue: number[] = []
  let total = 0

  for (let i = 0; i < n; i++) {
    const m = messages[i]
    if (typeof m !== 'object' || m === null)
      throw new TypeError(`trimHistory: message ${i} is not an object`)
    const [calls, results] = toolParts(m)
    let start = i
    // Results first: they answer earlier calls, never one in the same message.
    for (const id of results) {
      const call = id === null ? queue.shift() : open.get(id)
      if (id !== null) open.delete(id)
      if (call !== undefined) start = Math.min(start, call)
    }
    for (const id of calls) {
      if (id === null) queue.push(i)
      else if (!open.has(id)) open.set(id, i)
    }
    starts.push(start)
    classes.push(messageClass(m, results))
    tokens.push((countMessage ?? count)(m))
    total += tokens[i]!
  }

  const pinned = (i: number) => strategy === 'keep-system' && classes[i] === 'system'
  // Cut points (spec §2.3) and the newest turn start that is one, from the end: `low` is the
  // earliest call answered at or after i, `next` the class of the first unpinned message from i
  // on (a pinned message must not hide a result whose call is missing, spec §2.5).
  const cuts: boolean[] = []
  let newest = -1
  for (let i = n, low = n, next: MessageClass | undefined; i--;) {
    low = Math.min(low, starts[i]!)
    if (!pinned(i)) next = classes[i]
    cuts[i] = !i || (low >= i && next !== 'result' && classes[i - 1] !== 'glued')
    if (newest < 0 && cuts[i] && classes[i] === 'turn') newest = i
  }

  // The candidates of spec §2.5 shrink as `start` grows, so the first that fits is the most kept;
  // the last one is the minimal set. `gone` is the unpinned tokens before c.
  let start = 0
  let cost = 0
  let gone = 0
  for (let c = 0; c < n; c++) {
    if (c && !pinned(c - 1)) gone += tokens[c - 1]!
    if (c && !(cuts[c] && (c > newest || classes[c] === 'turn'))) continue
    start = c
    cost = total - gone + (c > newest ? (tokens[newest] ?? 0) : 0)
    if (cost <= budget) break
  }

  const result: TrimmedHistory<M> = { messages: [], dropped: [], tokens: cost }
  messages.forEach((m, i) =>
    (i >= start || pinned(i) || (i === newest && start > newest)
      ? result.messages
      : result.dropped
    ).push(m),
  )
  if (cost > budget) result.oversized = true
  return result
}
