import { streamLlm, type LlmEvent, type Provider } from 'llmmend/sse'
import anthropicTools from '../../test/fixtures/sse/anthropic/tool-use-parallel.sse?raw'
import anthropicThinking from '../../test/fixtures/sse/anthropic/max-tokens.sse?raw'
import geminiMaxTokens from '../../test/fixtures/sse/gemini/max-tokens.sse?raw'
import openaiTools from '../../test/fixtures/sse/ollama/tool-calls.sse?raw'
import responsesRefusal from '../../test/fixtures/sse/openai-responses/refusal.sse?raw'
import openrouterReasoning from '../../test/fixtures/sse/openrouter/reasoning.sse?raw'
import llamacppReasoning from '../../test/fixtures/sse/llamacpp/reasoning.sse?raw'
import { block, h, json, pre, type Tool } from './dom'
import { type Fields, mountReport } from './report'

/** Events listed one per line; longer streams show the rest as a count. */
const MAX_EVENTS = 300

/** The events of a pasted stream, and what it threw, if anything. */
async function run(
  input: string,
  options: Record<string, string>,
): Promise<{ events: LlmEvent[]; failure: unknown }> {
  const events: LlmEvent[] = []
  let failure: unknown
  try {
    for await (const event of streamLlm(new Response(input), {
      provider: (options.provider || 'auto') as Provider,
    }))
      events.push(event)
  } catch (error) {
    failure = error
  }
  return { events, failure }
}

/** An unrecognised event's text in the report, cut so it cannot fill the URL on its own. */
const MAX_OTHER = 500

/**
 * The report's `provider` (the option chosen) and `actual`: the stop reason, the count of each
 * event type, and the first error and unrecognised event. `server` is the reporter's to pick.
 */
export async function reportFields(
  input: string,
  options: Record<string, string>,
): Promise<Fields> {
  const provider = options.provider || 'auto'
  const { events, failure } = await run(input, options)
  const counts = new Map<string, number>()
  for (const e of events) counts.set(e.type, (counts.get(e.type) ?? 0) + 1)
  const done = events.find((e) => e.type === 'done')
  const error = events.find((e) => e.type === 'error')
  const other = events.find((e) => e.type === 'other')
  const lines = [
    failure !== undefined && `failed: ${String(failure)}`,
    done && `stop: ${done.stopReason}${done.rawStopReason ? ` (${done.rawStopReason})` : ''}`,
    `events: ${[...counts].map(([type, n]) => `${type} ${n}`).join(', ') || 'none'}`,
    error && `error: ${error.message}`,
    other && `other: ${`${other.raw.event} ${other.raw.data}`.slice(0, MAX_OTHER)}`,
  ]
  return { provider, actual: lines.filter(Boolean).join('\n') }
}

export const tool: Tool = {
  samples: {
    'anthropic-thinking': anthropicThinking,
    'anthropic-tools': anthropicTools,
    'openai-tools': openaiTools,
    'openrouter-reasoning': openrouterReasoning,
    'responses-refusal': responsesRefusal,
    'gemini-max-tokens': geminiMaxTokens,
    'llamacpp-reasoning': llamacppReasoning,
  },
  report: (page) => mountReport('broken-stream', reportFields, page),
  async render(input, options, t) {
    const { events, failure } = await run(input, options)

    const text = events.flatMap((e) => (e.type === 'text' ? [e.text] : [])).join('')
    const reasoning = events.flatMap((e) => (e.type === 'reasoning' ? [e.text] : [])).join('')
    const done = events.find((e) => e.type === 'done')
    let usage: LlmEvent | undefined
    for (const e of events) if (e.type === 'usage') usage = e
    const calls = new Map<number, { id: string; name: string; args: string }>()
    for (const e of events) {
      if (e.type === 'tool_call_start') calls.set(e.index, { id: e.id, name: e.name, args: '' })
      else if (e.type === 'tool_call_delta') calls.get(e.index)!.args += e.argsDelta
    }
    const errors = events.flatMap((e) => (e.type === 'error' ? [e.message] : []))

    return h(
      'div',
      {},
      failure !== undefined &&
        h('p', { class: 'status failed' }, `✗ ${t.sse.failed}: `, h('code', {}, String(failure))),
      ...errors.map((message) => h('p', { class: 'status failed' }, `✗ ${message}`)),
      done &&
        h(
          'p',
          { class: 'status ok' },
          `${t.sse.stop}: `,
          h('code', {}, done.stopReason),
          done.rawStopReason ? ` (${done.rawStopReason})` : '',
        ),
      reasoning && block(t.sse.reasoning, pre(reasoning)),
      text && block(t.sse.text, pre(text)),
      ...[...calls.values()].map((call) => {
        let args: unknown = call.args
        try {
          args = JSON.parse(call.args)
        } catch {
          // Arguments cut off mid-stream: show the raw text.
        }
        return block(`${call.name} (${call.id})`, json(args))
      }),
      usage && block(t.sse.usage, json({ ...usage, type: undefined })),
      block(
        `${t.sse.events} (${events.length})`,
        pre(
          events
            .slice(0, MAX_EVENTS)
            .map((e) =>
              JSON.stringify(e.type === 'other' ? { type: 'other', event: e.raw.event } : e),
            )
            .join('\n') +
            (events.length > MAX_EVENTS ? `\n… ${events.length - MAX_EVENTS} ${t.sse.more}` : ''),
        ),
      ),
    )
  },
}
