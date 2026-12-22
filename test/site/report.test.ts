// The playground's "Report as a test case" URL builder and secret check (promo design Q4–Q6,
// ADR 0016). The dialog itself is tested in WebKit (test/webkit/report-dialog.test.ts).
import { describe, expect, it } from 'vitest'
import { FORMS, MAX_URL, reportUrl, SECRET_KINDS, secretKinds } from '../../site/src/report'

const BASE = 'https://github.com/nightlightmare/llmmend/issues/new?'

const params = (url: string) => new URL(url).searchParams

describe('reportUrl', () => {
  it('opens the form by its template and prefills fields by id, in the form order', () => {
    const { url, omitted } = reportUrl('broken-reply', {
      version: '0.7.0',
      reply: '{"a":1',
    })
    expect(url.startsWith(BASE)).toBe(true)
    expect([...params(url).keys()]).toEqual(['template', 'reply', 'version'])
    expect(params(url).get('template')).toBe('broken-reply.yml')
    expect(params(url).get('reply')).toBe('{"a":1')
    expect(omitted).toEqual([])
  })

  it('round-trips Unicode, newlines and backticks', () => {
    const reply = 'Вот ответ 🙂 中文\r\n```json\n{"a": "`x` & y=1+2 #h %20"}\n```\n'
    const { url } = reportUrl('broken-reply', { reply, actual: '{\n  "ok": false\n}' })
    expect(params(url).get('reply')).toBe(reply)
    expect(params(url).get('actual')).toBe('{\n  "ok": false\n}')
    expect(url).not.toMatch(/[\s`]/)
  })

  it('skips empty and missing fields', () => {
    const { url } = reportUrl('broken-reply', { reply: 'x', link: '', model: undefined })
    expect([...params(url).keys()]).toEqual(['template', 'reply'])
  })

  it('never sets labels, not even when asked to', () => {
    const fields = { reply: 'x', labels: 'needs-triage' } as Record<string, string>
    expect(() => reportUrl('broken-reply', fields)).toThrow(/labels/)
    for (const form of Object.keys(FORMS) as (keyof typeof FORMS)[]) {
      const all = Object.fromEntries(FORMS[form].ids.map((id) => [id, 'labels=x']))
      const { url } = reportUrl(form, all)
      expect(url).not.toContain('labels=')
      expect(params(url).has('labels')).toBe(false)
    }
  })

  it('caps the whole URL at 8,000 characters by default', () => {
    expect(MAX_URL).toBe(8000)
    const fits = reportUrl('broken-reply', { reply: 'a'.repeat(7000) })
    expect(fits.omitted).toEqual([])
    expect(fits.url.length).toBeLessThanOrEqual(8000)
  })

  it('above the cap drops exactly reply and link, and keeps the rest', () => {
    const fields = {
      reply: 'é'.repeat(2000),
      call: '{"repair": "full"}',
      actual: '{"ok": false, "error": "no_json"}',
      version: '0.7.0',
      link: 'https://nightlightmare.github.io/llmmend/#s=abc',
    }
    // 2,000 × "é" is 12,000 characters once percent-encoded.
    const { url, omitted } = reportUrl('broken-reply', fields)
    expect(omitted).toEqual(['reply', 'link'])
    expect([...params(url).keys()]).toEqual(['template', 'call', 'actual', 'version'])
    expect(url.length).toBeLessThanOrEqual(8000)
  })

  it('honours a smaller max', () => {
    const { omitted } = reportUrl('broken-reply', { reply: 'x'.repeat(100) }, { max: 120 })
    expect(omitted).toEqual(['reply', 'link'])
  })

  it('drops the other long fields too when reply and link alone are not enough', () => {
    const { url, omitted } = reportUrl('broken-reply', {
      reply: 'x',
      call: `{"schema": "${'s'.repeat(9000)}"}`,
      version: '0.7.0',
    })
    expect(omitted).toEqual(['reply', 'link', 'actual', 'call'])
    expect([...params(url).keys()]).toEqual(['template', 'version'])
  })

  it('rejects a field the form does not have', () => {
    expect(() => reportUrl('broken-reply', { stream: 'x' })).toThrow(/stream/)
  })
})

describe('reportUrl for streams', () => {
  it('prefills the stream form', () => {
    const { url, omitted } = reportUrl('broken-stream', {
      stream: 'data: {"x":1}\n\n',
      provider: 'auto',
      actual: 'stop: end_turn',
      version: '0.7.0',
      link: 'https://nightlightmare.github.io/llmmend/sse/#s=abc',
    })
    expect(omitted).toEqual([])
    expect(params(url).get('template')).toBe('broken-stream.yml')
    expect([...params(url).keys()]).toEqual([
      'template',
      'stream',
      'provider',
      'actual',
      'version',
      'link',
    ])
    expect(params(url).get('stream')).toBe('data: {"x":1}\n\n')
    expect(params(url).has('server')).toBe(false)
  })

  it('above the cap drops exactly stream and link', () => {
    const { url, omitted } = reportUrl('broken-stream', {
      stream: `data: ${'{"x":1}'.repeat(2000)}\n\n`,
      provider: 'openai',
      actual: 'stop: end_turn',
      version: '0.7.0',
      link: 'https://nightlightmare.github.io/llmmend/sse/#s=abc',
    })
    expect(omitted).toEqual(['stream', 'link'])
    expect([...params(url).keys()]).toEqual(['template', 'provider', 'actual', 'version'])
  })
})

describe('secretKinds', () => {
  const samples: Record<(typeof SECRET_KINDS)[number], string> = {
    'openai-key': 'OPENAI_API_KEY=sk-proj-4f9aZ8bQx7Lm2Nc5Vd1Tk3',
    'anthropic-key': '"x-api-key": "sk-ant-api03-Zq8vB2nM4kL7pR1tY6wX"',
    'aws-key': 'aws_access_key_id = AKIAIOSFODNN7EXAMPLE',
    'google-key': '?key=AIzaSyD-9tSrke72PouQMnMX-a7eZSW0jkFMBWY',
    'github-token': 'token ghp_16C7e42F292c6912E7710c838347Ae178B4a',
    'private-key': '-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXk=',
    email: 'Contact: jane.doe+llm@example.co.uk',
  }

  it.each(Object.entries(samples))('detects %s', (kind, text) => {
    expect(secretKinds(`Here you go:\n${text}\nThanks`)).toEqual([kind])
  })

  it('detects a fine-grained GitHub token', () => {
    expect(secretKinds('github_pat_11ABCDEFG0123456789_abcdefghijklmnop')).toEqual(['github-token'])
  })

  it('lists every kind found, in a fixed order, once each', () => {
    // Last kind first, so the order of the result is not the order of the text.
    const all = SECRET_KINDS.map(
      (_, i) => samples[SECRET_KINDS[SECRET_KINDS.length - 1 - i]!],
    ).join('\n')
    expect(secretKinds(all + all)).toEqual([...SECRET_KINDS])
  })

  it('returns kinds only, never the matched text', () => {
    for (const kind of secretKinds(Object.values(samples).join(' ')))
      expect(SECRET_KINDS).toContain(kind)
  })

  it('gives none for a clean reply', () => {
    const clean =
      'Sure! The task-list is risk-free:\n```json\n{"name": "sk-learn", "deps": ["lodash@4.17.21", "@types/node"], "key": "AKIA", "note": "BEGIN"}\n```'
    expect(secretKinds(clean)).toEqual([])
    expect(secretKinds('')).toEqual([])
  })

  it('stays fast on long inputs without a match', () => {
    const start = performance.now()
    secretKinds(`${'a'.repeat(200_000)}@${'b-'.repeat(100_000)}`)
    secretKinds('a.'.repeat(200_000))
    expect(performance.now() - start).toBeLessThan(1000)
  })
})
