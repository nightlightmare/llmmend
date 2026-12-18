import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { parse } from 'yaml'

// The field ids the playground prefills by query parameter (ADR 0016). Slice #145 moves these
// lists to site/src/report.ts and this test imports them from there.
const FORMS = {
  'broken-reply.yml': {
    title: 'Broken reply: ',
    ids: ['reply', 'call', 'actual', 'expected', 'model', 'version', 'link', 'consent'],
  },
  'broken-stream.yml': {
    title: 'Broken stream: ',
    ids: ['stream', 'server', 'provider', 'actual', 'expected', 'version', 'link', 'consent'],
  },
}

interface Element {
  type: string
  id?: string
  attributes: Record<string, unknown> & { options?: unknown[] }
  validations?: { required?: boolean }
}

const load = (name: string) =>
  parse(readFileSync(new URL(`../../.github/ISSUE_TEMPLATE/${name}`, import.meta.url), 'utf8')) as {
    [key: string]: unknown
    body: Element[]
  }

describe.each(Object.entries(FORMS))('issue form %s', (name, { title, ids }) => {
  const form = load(name)

  it('has the top-level keys GitHub requires, and applies needs-triage itself', () => {
    expect(form.name).toEqual(expect.any(String))
    expect(form.description).toEqual(expect.any(String))
    expect(form.title).toBe(title)
    expect(form.labels).toEqual(['needs-triage'])
    expect(Array.isArray(form.body)).toBe(true)
  })

  it('starts with the note that accepted cases become public fixtures', () => {
    expect(form.body[0]?.type).toBe('markdown')
    expect(form.body[0]?.attributes.value).toMatch(/test fixtures in the public repository/)
  })

  it('has unique, URL-safe ids: exactly the ones the playground prefills, in order', () => {
    const found = form.body.filter((e) => e.type !== 'markdown').map((e) => e.id)
    expect(found).toEqual(ids)
    expect(new Set(found).size).toBe(found.length)
    for (const id of found) expect(id).toMatch(/^[A-Za-z0-9_-]+$/)
  })

  it('every field has a label, and consent is one required checkbox', () => {
    for (const e of form.body.filter((e) => e.type !== 'markdown'))
      expect(e.attributes.label).toEqual(expect.any(String))
    const consent = form.body.find((e) => e.id === 'consent')
    expect(consent?.type).toBe('checkboxes')
    expect(consent?.attributes.options).toEqual([
      { label: expect.stringMatching(/MIT license/), required: true },
    ])
  })
})

describe('broken-reply.yml', () => {
  const form = load('broken-reply.yml')
  const field = (id: string) => form.body.find((e) => e.id === id)

  it('fences the reply as text, the JSON fields as json, and requires reply and expected', () => {
    expect(field('reply')).toMatchObject({ type: 'textarea', attributes: { render: 'text' } })
    for (const id of ['call', 'actual', 'expected'])
      expect(field(id)).toMatchObject({ type: 'textarea', attributes: { render: 'json' } })
    expect(field('reply')?.validations?.required).toBe(true)
    expect(field('expected')?.validations?.required).toBe(true)
    expect(field('model')?.attributes.placeholder).toBe('qwen2.5:3b, gpt-5-mini, claude-opus-5-5')
  })
})

describe('broken-stream.yml', () => {
  const form = load('broken-stream.yml')
  const field = (id: string) => form.body.find((e) => e.id === id)

  it('fences the stream as text and offers the servers the corpus covers', () => {
    expect(field('stream')).toMatchObject({
      type: 'textarea',
      attributes: { render: 'text' },
      validations: { required: true },
    })
    expect(field('server')?.type).toBe('dropdown')
    expect(field('server')?.attributes.options).toEqual([
      'Anthropic',
      'OpenAI',
      'OpenAI Responses',
      'Gemini',
      'OpenRouter',
      'Ollama',
      'vLLM',
      'llama.cpp server',
      'LM Studio',
      'Other',
    ])
  })
})
