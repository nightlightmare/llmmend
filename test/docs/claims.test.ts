// ADR 0018: the docs name a server as working only when a stream recorded from it backs the
// claim. Every mention of a local server in the READMEs and API docs must either have a recorded
// (`synthetic: false`) fixture in test/fixtures/sse/<server>/ or say "not yet recorded" next to
// it: in a parenthesis right after the name, or in the same table row.
import { describe, expect, it } from 'vitest'
import { fixtureDir } from '../fixtures'

const docs = import.meta.glob<string>(
  '../../{README.md,docs/README.*.md,docs/api*.md,python/README.md,python/docs/README.*.md}',
  { query: '?raw', import: 'default', eager: true },
)

/** Server names as the docs write them, and their fixture directories. */
const SERVERS = [
  { name: 'Ollama', pattern: /Ollama/g, dir: 'ollama' },
  { name: 'llama.cpp server', pattern: /llama\.cpp/g, dir: 'llamacpp' },
  { name: 'LM Studio', pattern: /LM Studio/g, dir: 'lmstudio' },
  { name: 'vLLM', pattern: /vLLM/g, dir: 'vllm' },
]

/** "not yet recorded" in each docs language. */
const NOT_YET = /not yet recorded|尚未录制|ещё не записан/

function recorded(dir: string): boolean {
  for (const [file, text] of fixtureDir(`sse/${dir}`)) {
    if (
      file.endsWith('.meta.json') &&
      (JSON.parse(text) as { synthetic?: boolean }).synthetic === false
    )
      return true
  }
  return false
}

interface Mention {
  line: number
  marked: boolean
}

/** Each mention of `pattern`, and whether the text marks it "not yet recorded". */
function mentions(text: string, pattern: RegExp): Mention[] {
  const result: Mention[] = []
  text.split('\n').forEach((line, i) => {
    const row = line.trimStart().startsWith('|') && NOT_YET.test(line)
    for (const match of line.matchAll(pattern)) {
      const after = line.slice(match.index + match[0].length)
      const paren = /^(?: server)?\s*[(（]([^)）]*)[)）]/.exec(after)
      result.push({ line: i + 1, marked: row || (paren !== null && NOT_YET.test(paren[1]!)) })
    }
  })
  return result
}

describe('mentions', () => {
  it('marks a name followed by a "not yet recorded" parenthesis or in such a table row', () => {
    const text = [
      'Works with Ollama, vLLM (from its source; not yet recorded) and LM Studio.',
      '| vLLM | `http://localhost:8000/v1` | from its source; not yet recorded |',
      'vLLM（依据其源码；尚未录制）, vLLM (по исходному коду; ещё не записан)',
    ].join('\n')
    expect(mentions(text, /vLLM/g)).toEqual([
      { line: 1, marked: true },
      { line: 2, marked: true },
      { line: 3, marked: true },
      { line: 3, marked: true },
    ])
    expect(mentions(text, /LM Studio/g)).toEqual([{ line: 1, marked: false }])
    expect(mentions('llama.cpp server (recorded)', /llama\.cpp/g)).toEqual([
      { line: 1, marked: false },
    ])
  })
})

describe('compatibility claims (ADR 0018)', () => {
  it('reads every doc', () => {
    expect(Object.keys(docs)).toHaveLength(9)
  })

  for (const server of SERVERS) {
    const isRecorded = recorded(server.dir)
    it(`${server.name}: ${isRecorded ? 'recorded, named plainly' : 'not recorded, always marked'}`, () => {
      const wrong: string[] = []
      for (const [path, text] of Object.entries(docs)) {
        for (const { line, marked } of mentions(text, server.pattern)) {
          // A recorded server is named plainly; an unrecorded one is never named without the mark.
          if (marked === isRecorded) wrong.push(`${path.replace('../../', '')}:${line}`)
        }
      }
      const why = isRecorded ? 'recorded, drop "not yet recorded"' : 'no recording backs this'
      expect(wrong.map((at) => `${at}: ${why}`)).toEqual([])
    })
  }
})
