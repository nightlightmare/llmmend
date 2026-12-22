// "Report as a test case" (promo design Q1–Q8, ADR 0016): a prefilled GitHub issue form for an
// input llmmend gets wrong. This is the only way pasted text leaves the browser, so the button
// opens a dialog that says what is sent and where, and warns about anything that looks secret.
// Imported by the JSON and SSE tools only, so the other tabs' bundles do not carry it.
import { h, type Strings } from './dom'
import { encodeState } from './share'

const NEW_ISSUE = 'https://github.com/nightlightmare/llmmend/issues/new'

/**
 * The issue forms in .github/ISSUE_TEMPLATE/ and their field ids, in form order (the test of the
 * forms checks these against the YAML). `big` is the input itself; `drop` is what goes, in
 * order, when the URL is too long.
 */
export const FORMS = {
  'broken-reply': {
    title: 'Broken reply: ',
    ids: ['reply', 'call', 'actual', 'expected', 'model', 'version', 'link', 'consent'],
    drop: ['reply', 'link', 'actual', 'call'],
  },
  'broken-stream': {
    title: 'Broken stream: ',
    ids: ['stream', 'server', 'provider', 'actual', 'expected', 'version', 'link', 'consent'],
    drop: ['stream', 'link', 'actual'],
  },
} as const

export type Form = keyof typeof FORMS

/** Field values by id; empty and missing ones are left out of the URL. */
export type Fields = Partial<Record<string, string | undefined>>

/**
 * GitHub answers 414 above some undocumented length. 8,000 stays under the 8 KiB request lines
 * of common proxies and matches the share links' MAX_HASH (design Q5).
 */
export const MAX_URL = 8000

/**
 * The new-issue URL for `form`, prefilled with `fields`. It never sets `labels`: GitHub returns
 * 404 to anyone without triage rights when it does, so the forms apply their label themselves.
 * Above `max` characters it drops the input and the share link (then, if still needed, the other
 * long fields) and lists them in `omitted`; the caller copies the input to the clipboard.
 */
export function reportUrl(
  form: Form,
  fields: Fields,
  { max = MAX_URL }: { max?: number } = {},
): { url: string; omitted: string[] } {
  const { ids, drop } = FORMS[form]
  for (const id of Object.keys(fields))
    if (!(ids as readonly string[]).includes(id))
      throw new Error(`${form}.yml has no field "${id}"`)
  const build = (skip: readonly string[]) => {
    const query = new URLSearchParams({ template: `${form}.yml` })
    for (const id of ids) {
      const value = fields[id]
      if (value && !skip.includes(id)) query.append(id, value)
    }
    return `${NEW_ISSUE}?${query}`
  }
  let url = build([])
  const omitted: string[] = []
  for (let n = 2; url.length > max && n <= drop.length; n++) {
    omitted.splice(0, omitted.length, ...drop.slice(0, n))
    url = build(omitted)
  }
  return { url, omitted }
}

/** The kinds of secret secretKinds can spot, in the order it reports them. */
export const SECRET_KINDS = [
  'openai-key',
  'anthropic-key',
  'aws-key',
  'google-key',
  'github-token',
  'private-key',
  'email',
] as const

export type SecretKind = (typeof SECRET_KINDS)[number]

// Each pattern runs in linear time: a lookbehind or \b anchors every repeated run at its start.
const PATTERNS: Record<SecretKind, RegExp> = {
  'openai-key': /\bsk-(?!ant-)[\w-]{16,}/,
  'anthropic-key': /\bsk-ant-[\w-]{16,}/,
  'aws-key': /\bAKIA[0-9A-Z]{16}\b/,
  'google-key': /\bAIza[\w-]{35}/,
  'github-token': /\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_\w{20,})/,
  'private-key': /-----BEGIN /,
  email: /(?<![\w.%+-])[\w.%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b/,
}

/** Which kinds of secret `text` seems to contain: the kinds only, never the matched text. */
export const secretKinds = (text: string): SecretKind[] =>
  SECRET_KINDS.filter((kind) => PATTERNS[kind].test(text))

/** What the page hands to mountReport. */
export interface ReportPage {
  button: HTMLButtonElement
  status: HTMLElement
  input: HTMLTextAreaElement
  /** The option values by element id, as share links store them. */
  values: () => Record<string, string>
  t: Strings
  /** Defaults to window.open; tests pass their own. */
  open?: (url: string) => void
}

/**
 * Wires the report button: enabled while there is input, it opens a dialog explaining what goes
 * where, and "Open the issue" opens the prefilled form in a new tab. `fields` gives the
 * tool's own fields; the input, the package version and the share link are added here.
 * Returns the function that updates the button after the page sets the input itself.
 */
export function mountReport(
  form: Form,
  fields: (input: string, options: Record<string, string>) => Fields | Promise<Fields>,
  page: ReportPage,
): () => void {
  const { button, status, input, t } = page
  const s = t.report
  const open = page.open ?? ((url: string) => window.open(url, '_blank', 'noopener'))
  const big = FORMS[form].drop[0]
  const sync = () => {
    button.disabled = input.value.trim() === ''
  }
  input.addEventListener('input', sync)
  sync()

  const heading = h('h2', { id: 'report-title', tabindex: '-1' }, s.title)
  const warnings = h('ul', { class: 'report-secrets' })
  const go = h('button', { type: 'button', class: 'primary' }, s.open)
  const cancel = h('button', { type: 'button' }, s.cancel)
  const dialog = h(
    'dialog',
    { id: 'report', 'aria-labelledby': 'report-title' },
    heading,
    h('p', {}, s.body),
    form === 'broken-stream' && h('p', {}, s.streamNote),
    warnings,
    h('div', { class: 'report-actions' }, cancel, go),
  ) as HTMLDialogElement
  document.body.append(dialog)
  let report: { url: string; omitted: string[] } | undefined
  let text = ''

  button.addEventListener('click', async () => {
    text = input.value
    const options = page.values()
    const hash = await encodeState({ input: text, options })
    report = reportUrl(form, {
      ...(await fields(text, options)),
      [big]: text,
      version: t.version,
      link: hash && `${location.origin}${location.pathname}#${hash}`,
    })
    warnings.replaceChildren(
      ...secretKinds(text).map((kind) => h('li', { role: 'alert' }, `⚠ ${s.secrets[kind]}`)),
    )
    dialog.showModal()
    heading.focus()
  })
  cancel.addEventListener('click', () => dialog.close())
  // Escape and both buttons end here; the dialog returns focus to where it came from.
  dialog.addEventListener('close', () => button.focus())
  go.addEventListener('click', async () => {
    const { url, omitted } = report!
    // The clipboard write starts before the new tab, while the click still counts as a gesture.
    const copied = omitted.includes(big)
      ? navigator.clipboard.writeText(text).then(
          () => true,
          () => false,
        )
      : undefined
    open(url)
    dialog.close()
    if (!copied) return
    status.classList.remove('sr-only')
    status.textContent = (await copied) ? s.tooLong : s.copyFailed
  })
  return sync
}
