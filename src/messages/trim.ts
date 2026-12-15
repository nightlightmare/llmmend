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
  const estimate = messageCounter(options, 'trimHistory')
  const count = countMessage ?? estimate
  const n = messages.length
  const classes: MessageClass[] = []
  const tokens: number[] = []
  // The last message holding a result of the call(s) at each position, or -1.
  const ends: number[] = []
  const open = new Map<string, number>()
  const queue: number[] = []

  for (let i = 0; i < n; i++) {
    const m = messages[i]
    if (typeof m !== 'object' || m === null)
      throw new TypeError(`trimHistory: message ${i} is not an object`)
    const [calls, results] = toolParts(m)
    ends.push(-1)
    // Results first: they answer earlier calls, never one in the same message.
    for (const id of results) {
      const call = id === null ? queue.shift() : open.get(id)
      if (id !== null) open.delete(id)
      if (call !== undefined) ends[call] = i
    }
    for (const id of calls) {
      if (id === null) queue.push(i)
      else if (!open.has(id)) open.set(id, i)
    }
    classes.push(messageClass(m, results))
    tokens.push(count(m))
  }

  const pinned = (i: number) => strategy === 'keep-system' && classes[i] === 'system'
  // The class of the first message from i on that is not pinned: a pinned message must not hide
  // a tool result whose call is missing, so the kept history never starts with one.
  const ahead: (MessageClass | undefined)[] = []
  for (let i = n - 1; i >= 0; i--) ahead[i] = pinned(i) ? ahead[i + 1] : classes[i]
  // Cut points (spec §2.3, §2.5) and the newest turn start that is one.
  const cuts: boolean[] = []
  let newest = -1
  for (let i = 0, reach = -1; i < n; i++) {
    if (i) reach = Math.max(reach, ends[i - 1]!)
    cuts.push(!i || (reach < i && ahead[i] !== 'result' && classes[i - 1] !== 'glued'))
    if (cuts[i] && classes[i] === 'turn') newest = i
  }

  // Tokens of [c, n), and of the pinned messages before c.
  const tail: number[] = Array(n + 1).fill(0)
  for (let i = n - 1; i >= 0; i--) tail[i] = tail[i + 1]! + tokens[i]!
  // The candidates of spec §2.5 shrink as `start` grows, so the first that fits is the most kept;
  // the last one is the minimal set.
  let start = 0
  let cost = 0
  let pins = 0
  for (let c = 0; c < n; c++) {
    if (c && pinned(c - 1)) pins += tokens[c - 1]!
    if (c && !(cuts[c] && (c > newest || classes[c] === 'turn'))) continue
    start = c
    cost = pins + tail[c]! + (newest >= 0 && c > newest ? tokens[newest]! : 0)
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
