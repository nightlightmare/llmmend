// The report dialog in WebKit (promo design Q6, Q8, Q12): it opens from the button with focus on
// its heading, Escape and Cancel close it, and focus returns to the button. The SSE tab (#147)
// gets the same dialog for the stream form.
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { userEvent } from 'vitest/browser'
import { STRINGS } from '../../site/i18n.mjs'
import type { Strings } from '../../site/src/dom'
import { tool as jsonTool } from '../../site/src/json'
import { mountReport } from '../../site/src/report'
import { tool as sseTool } from '../../site/src/sse'

const t = { ...STRINGS.en, lang: 'en', tab: 'json', version: '0.0.0-test' } as unknown as Strings

let page: {
  button: HTMLButtonElement
  status: HTMLElement
  input: HTMLTextAreaElement
  opened: string[]
}

beforeEach(() => {
  document.body.innerHTML = `
    <textarea id="input"></textarea>
    <button id="report-button" type="button" disabled>Report as a test case</button>
    <span id="share-status" role="status"></span>`
  page = {
    button: document.querySelector('#report-button')!,
    status: document.querySelector('#share-status')!,
    input: document.querySelector('#input')!,
    opened: [],
  }
})
afterEach(() => {
  document.body.innerHTML = ''
})

const mount = (report = jsonTool.report!) =>
  report({
    button: page.button,
    status: page.status,
    input: page.input,
    values: () => ({ pick: 'last', repair: 'full', expect: 'any', schema: '' }),
    t,
    open: (url) => page.opened.push(url),
  })

async function type(text: string) {
  page.input.focus()
  await userEvent.fill(page.input, text)
}

const dialog = () => document.querySelector<HTMLDialogElement>('dialog#report')!

async function openDialog() {
  page.button.click()
  await expect.poll(() => dialog().open).toBe(true)
}

describe('report dialog', () => {
  it('is disabled while the input is empty', async () => {
    mount()
    expect(page.button.disabled).toBe(true)
    await type('{"a": 1')
    expect(page.button.disabled).toBe(false)
    await type('  ')
    expect(page.button.disabled).toBe(true)
  })

  it('opens from the button with focus on its heading; Escape closes it and focus returns', async () => {
    mount()
    await type('{"a": 1')
    page.button.focus()
    await openDialog()
    expect(document.activeElement).toBe(dialog().querySelector('h2'))
    expect(dialog().textContent).toContain(t.report.body)
    expect(dialog().getAttribute('aria-labelledby')).toBe('report-title')
    await userEvent.keyboard('{Escape}')
    await expect.poll(() => dialog().open).toBe(false)
    expect(document.activeElement).toBe(page.button)
    expect(page.opened).toEqual([])
  })

  it('Cancel closes it too', async () => {
    mount()
    await type('{"a": 1')
    await openDialog()
    await userEvent.click(dialog().querySelector('button:not(.primary)')!)
    expect(dialog().open).toBe(false)
    expect(document.activeElement).toBe(page.button)
  })

  it('warns about what looks secret, by kind only', async () => {
    mount()
    await type('{"key": "sk-ant-api03-Zq8vB2nM4kL7pR1tY6wX", "to": "jane@example.com"}')
    await openDialog()
    const warnings = [...dialog().querySelectorAll('.report-secrets li')].map(
      (li) => li.textContent,
    )
    expect(warnings).toEqual([
      `⚠ ${t.report.secrets['anthropic-key']}`,
      `⚠ ${t.report.secrets.email}`,
    ])
    expect(dialog().textContent).not.toContain('jane@example.com')
  })

  it('"Open the issue" opens the prefilled form and closes the dialog', async () => {
    mount()
    await type('Sure: {"a": 1,}')
    await openDialog()
    await userEvent.click(dialog().querySelector('.primary')!)
    expect(dialog().open).toBe(false)
    expect(page.opened).toHaveLength(1)
    const query = new URL(page.opened[0]!).searchParams
    expect(query.get('template')).toBe('broken-reply.yml')
    expect(query.get('reply')).toBe('Sure: {"a": 1,}')
    expect(query.get('version')).toBe('0.0.0-test')
    expect(JSON.parse(query.get('call')!)).toEqual({ pick: 'last', repair: 'full', expect: 'any' })
    expect(JSON.parse(query.get('actual')!)).toMatchObject({ ok: true, value: { a: 1 } })
    expect(query.get('link')).toMatch(/#s=/)
    expect(query.has('labels')).toBe(false)
  })

  it('above the cap, opens the form without the reply and says where the reply went', async () => {
    mount((p) => mountReport('broken-reply', () => ({}), p))
    await type('x'.repeat(9000))
    await openDialog()
    await userEvent.click(dialog().querySelector('.primary')!)
    expect(page.opened).toHaveLength(1)
    expect(new URL(page.opened[0]!).searchParams.has('reply')).toBe(false)
    // Headless WebKit may grant or refuse the clipboard; either way the status says so.
    await expect
      .poll(() => page.status.textContent)
      .toMatch(new RegExp(`^(${t.report.tooLong}|${t.report.copyFailed})$`))
  })
})

describe('report dialog on the SSE tab', () => {
  const stream =
    'data: {"choices":[{"index":0,"delta":{"content":"Hi"},"finish_reason":null}]}\n\n' +
    'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
  const mountSse = () =>
    sseTool.report!({
      button: page.button,
      status: page.status,
      input: page.input,
      values: () => ({ provider: 'openai' }),
      t,
      open: (url) => page.opened.push(url),
    })

  it('opens from the button with the stream note; Escape closes it and focus returns', async () => {
    mountSse()
    expect(page.button.disabled).toBe(true)
    await type(stream)
    page.button.focus()
    await openDialog()
    expect(document.activeElement).toBe(dialog().querySelector('h2'))
    expect(dialog().textContent).toContain(t.report.streamNote)
    await userEvent.keyboard('{Escape}')
    await expect.poll(() => dialog().open).toBe(false)
    expect(document.activeElement).toBe(page.button)
  })

  it('"Open the issue" opens the prefilled stream form', async () => {
    mountSse()
    await type(stream)
    await openDialog()
    await userEvent.click(dialog().querySelector('.primary')!)
    const query = new URL(page.opened[0]!).searchParams
    expect(query.get('template')).toBe('broken-stream.yml')
    expect(query.get('stream')).toBe(stream)
    expect(query.get('provider')).toBe('openai')
    expect(query.get('actual')).toMatch(/^stop: end \(stop\)\nevents: text 1, done 1$/)
    expect(query.get('version')).toBe('0.0.0-test')
    expect(query.has('server')).toBe(false)
    expect(query.has('labels')).toBe(false)
  })

  it('the JSON dialog has no stream note', async () => {
    mount()
    await type('{"a": 1')
    await openDialog()
    expect(dialog().textContent).not.toContain(t.report.streamNote)
  })
})
