// scripts/fixture-from-issue.mjs on saved issue-form bodies (promo design Q9–Q11, ADR 0016). The
// `gh` call is injected and the files go to a temp copy of the forms, so nothing touches the
// network or the repo's fixtures.
import { spawnSync } from 'node:child_process'
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import type { Issue } from '../../scripts/fixture-from-issue.mjs'
import { fixtureFiles, formFields, main, parseBody } from '../../scripts/fixture-from-issue.mjs'

const ROOT = fileURLToPath(new URL('../../', import.meta.url))
const saved = (name: string) =>
  readFileSync(new URL(`__fixtures__/${name}`, import.meta.url), 'utf8')

const replyIssue: Issue = {
  number: 412,
  title: 'Broken reply: trailing commas inside a fence',
  body: saved('broken-reply-issue.md'),
  url: 'https://github.com/nightlightmare/llmmend/issues/412',
}
const streamIssue: Issue = {
  number: 413,
  title: 'Broken stream: LM Studio',
  body: saved('broken-stream-issue.md'),
  url: 'https://github.com/nightlightmare/llmmend/issues/413',
}

let root: string
beforeEach(() => {
  root = mkdtempSync(join(tmpdir(), 'fixture-from-issue-'))
  cpSync(join(ROOT, '.github/ISSUE_TEMPLATE'), join(root, '.github/ISSUE_TEMPLATE'), {
    recursive: true,
  })
})
afterEach(() => rmSync(root, { recursive: true, force: true }))

function run(issue: Issue, ...flags: string[]) {
  const lines: string[] = []
  const code = main([String(issue.number), ...flags], {
    gh: (n) => {
      expect(n).toBe(issue.number)
      return issue
    },
    root,
    log: (line) => lines.push(line),
  })
  return { code, out: lines.join('\n') }
}

const read = (path: string) => readFileSync(join(root, path), 'utf8')

describe('parseBody', () => {
  it('splits a reply form by its headings and strips the fences GitHub adds', () => {
    const values = parseBody(replyIssue.body, formFields('broken-reply'))
    expect(values.reply).toBe(
      'Sure! Here is the data:\n\n### Result\n```json\n{"name": "Ada", "tags": ["`x`", "y",],}\n```\nHope this helps.',
    )
    expect(JSON.parse(values.call!)).toEqual({ pick: 'first', repair: 'full', expect: 'object' })
    expect(values.expected).toBe('{"name": "Ada", "tags": ["`x`", "y"]}')
    expect(values.model).toBe('qwen2.5:3b')
    expect(values.version).toBe('0.7.0')
    expect(values.link).toBe('')
    expect(values.consent).toMatch(/^- \[X\] /)
  })

  it('reads CRLF bodies as LF', () => {
    const values = parseBody(replyIssue.body.replace(/\n/g, '\r\n'), formFields('broken-reply'))
    expect(values.reply).not.toContain('\r')
    expect(values.reply).toContain('\n### Result\n')
  })

  it('reads a non-fenced field as written and a stream with its blank lines', () => {
    const values = parseBody(streamIssue.body, formFields('broken-stream'))
    expect(values.stream!.startsWith('data: {"id":"c1"')).toBe(true)
    expect(values.stream!.endsWith('\n\ndata: [DONE]\n')).toBe(true)
    expect(values.stream).toContain('"### Hi"')
    expect(values.server).toBe('LM Studio')
    expect(values.provider).toBe('openai')
    expect(values.actual).toBe('stop: end (stop)\ntext: 2')
    expect(values.expected).toBe('')
  })

  it('fails on a body without the form headings', () => {
    expect(() => parseBody('Just some text', formFields('broken-reply'))).toThrow(/### /)
  })
})

describe('fixture-from-issue: Broken reply', () => {
  it('writes the reply, its expectation and its meta', () => {
    const { code, out } = run(replyIssue)
    expect(code).toBe(0)
    const base = 'test/fixtures/llm-replies/real-issue-412'
    expect(read(`${base}.txt`)).toBe(parseBody(replyIssue.body, formFields('broken-reply')).reply)
    expect(read(`${base}.txt`).endsWith('Hope this helps.')).toBe(true)
    expect(JSON.parse(read(`${base}.expected.json`))).toEqual({
      value: { name: 'Ada', tags: ['`x`', 'y'] },
      issues: [],
      // repair: 'full' is the default, so only what differs is kept.
      options: { pick: 'first', expect: 'object' },
    })
    expect(JSON.parse(read(`${base}.meta.json`))).toEqual({
      source: replyIssue.url,
      model: 'qwen2.5:3b',
      version: '0.7.0',
      synthetic: false,
    })
    for (const ext of ['txt', 'expected.json', 'meta.json']) expect(out).toContain(`${base}.${ext}`)
    expect(out).toMatch(/private/)
    expect(out).toContain('pnpm parity')
  })

  it('refuses to overwrite without --force', () => {
    expect(run(replyIssue).code).toBe(0)
    const path = 'test/fixtures/llm-replies/real-issue-412.txt'
    writeFileSync(join(root, path), 'edited by the maintainer')
    const again = run(replyIssue)
    expect(again.code).toBe(1)
    expect(again.out).toMatch(/--force/)
    expect(read(path)).toBe('edited by the maintainer')
    expect(run(replyIssue, '--force').code).toBe(0)
    expect(read(path)).not.toBe('edited by the maintainer')
  })

  it('refuses when the consent box is unchecked', () => {
    const body = replyIssue.body.replace('- [X] ', '- [ ] ')
    const { code, out } = run({ ...replyIssue, body })
    expect(code).toBe(1)
    expect(out).toMatch(/consent/)
    expect(existsSync(join(root, 'test'))).toBe(false)
  })

  it('refuses when the expected value is empty', () => {
    const body = replyIssue.body.replace(
      /(### Expected value\n\n)[\s\S]*?(\n\n### Model)/,
      '$1_No response_$2',
    )
    const { code, out } = run({ ...replyIssue, body })
    expect(code).toBe(1)
    expect(out).toMatch(/expected value is empty/)
  })

  it('refuses an expected value that is not JSON', () => {
    const body = replyIssue.body.replace('{"name": "Ada", "tags": ["`x`", "y"]}', 'Ada, x and y')
    expect(run({ ...replyIssue, body }).out).toMatch(/not valid JSON/)
  })

  it('refuses an issue that is not a report', () => {
    const { code, out } = run({ ...replyIssue, title: 'Feature: more providers' })
    expect(code).toBe(1)
    expect(out).toMatch(/not a report/)
  })

  it('needs exactly one issue number', () => {
    for (const argv of [[], ['abc'], ['1', '2'], ['-3']])
      expect(main(argv, { gh: () => replyIssue, root, log: () => {} })).toBe(2)
  })

  it('leaves out a JSON Schema and says so', () => {
    const body = replyIssue.body.replace('"expect": "object"', '"schema": {"type": "object"}')
    const { files, notes } = fixtureFiles({ ...replyIssue, body }, root)
    const expected = JSON.parse(files['test/fixtures/llm-replies/real-issue-412.expected.json']!)
    expect(expected.options).toEqual({ pick: 'first' })
    expect(notes.join('\n')).toMatch(/JSON Schema/)
  })
})

describe('fixture-from-issue: Broken stream', () => {
  it('writes the stream to contrib/ with its meta', () => {
    const { code, out } = run(streamIssue)
    expect(code).toBe(0)
    const base = 'test/fixtures/sse/contrib/issue-413'
    expect(read(`${base}.sse`)).toBe(
      parseBody(streamIssue.body, formFields('broken-stream')).stream,
    )
    expect(JSON.parse(read(`${base}.meta.json`))).toEqual({
      source: streamIssue.url,
      server: 'LM Studio',
      provider: 'openai',
      version: '0.7.0',
      synthetic: false,
    })
    expect(out).toContain(`${base}.sse`)
  })

  it('leaves out a provider streamLlm does not know, so the tests detect it', () => {
    const body = streamIssue.body.replace('\nopenai\n', '\nlm studio thing\n')
    const { files, notes } = fixtureFiles({ ...streamIssue, body }, root)
    const meta = JSON.parse(files['test/fixtures/sse/contrib/issue-413.meta.json']!)
    expect(meta).not.toHaveProperty('provider')
    expect(notes.join('\n')).toMatch(/auto/)
  })
})

// A real-issue-* fixture needs no loader change (ADR 0005): the unchanged TypeScript corpus test
// and the unchanged Python one, copied next to a temp test/fixtures/ that holds only the
// fixture the script wrote, pick it up and pass it.
describe('a written reply joins both suites', () => {
  const sample: Issue = {
    number: 7,
    title: 'Broken reply: sample',
    body: replyIssue.body
      .replace(
        /```text\n[\s\S]*?\n```\n\n### Options/,
        '```text\n{"a": [1, 2]}\n```\n\n### Options',
      )
      .replace(/```json\n\{\n {2}"pick"[\s\S]*?\n```/, '_No response_')
      .replace('{"name": "Ada", "tags": ["`x`", "y"]}', '{"a": [1, 2]}'),
    url: 'https://github.com/nightlightmare/llmmend/issues/7',
  }

  it('in the TypeScript suite', { timeout: 120_000 }, () => {
    expect(run(sample).code).toBe(0)
    cpSync(join(ROOT, 'test/fixtures.ts'), join(root, 'test/fixtures.ts'))
    mkdirSync(join(root, 'test/json'), { recursive: true })
    cpSync(join(ROOT, 'test/json/extract.test.ts'), join(root, 'test/json/extract.test.ts'))
    symlinkSync(join(ROOT, 'src'), join(root, 'src'))
    symlinkSync(join(ROOT, 'node_modules'), join(root, 'node_modules'))
    writeFileSync(join(root, 'vitest.config.mjs'), 'export default {}\n')
    const vitest = spawnSync(
      process.execPath,
      [
        join(ROOT, 'node_modules/vitest/vitest.mjs'),
        'run',
        '--root',
        root,
        '--coverage.enabled=false',
        '--reporter=verbose',
        '-t',
        'real-issue-7',
      ],
      { encoding: 'utf8', cwd: root, env: { ...process.env, CI: '1', NO_COLOR: '1' } },
    )
    const output = vitest.stdout + vitest.stderr
    expect(output).toMatch(/✓ .*real-issue-7/)
    expect(output).toMatch(/Tests {2}1 passed/)
    expect({ status: vitest.status, output }).toMatchObject({ status: 0 })
  })

  const uv = spawnSync('uv', ['--version']).status === 0
  it.skipIf(!uv)('in the Python suite', { timeout: 300_000 }, () => {
    expect(run(sample).code).toBe(0)
    mkdirSync(join(root, 'python/tests'), { recursive: true })
    for (const file of ['conftest.py', 'fixtures.py', 'test_corpus.py'])
      cpSync(join(ROOT, 'python/tests', file), join(root, 'python/tests', file))
    const pytest = spawnSync(
      'uv',
      [
        'run',
        '--project',
        join(ROOT, 'python'),
        '--locked',
        'pytest',
        '-p',
        'no:cacheprovider',
        '--rootdir',
        join(root, 'python'),
        '-o',
        'addopts=',
        '-k',
        'test_extract and real-issue-7',
        join(root, 'python/tests/test_corpus.py'),
      ],
      { encoding: 'utf8', cwd: join(root, 'python') },
    )
    const output = pytest.stdout + pytest.stderr
    expect(output).toMatch(/2 passed/)
    expect({ status: pytest.status, output }).toMatchObject({ status: 0 })
  })
})
