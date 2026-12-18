import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import { extractAllTags } from '../../src/json/index'
import { escapeTags, safePrompt } from '../../src/prompt/index'
import { cases, expectCase, named } from '../cases'

// Escaping and dedent cases with string substitutions are shared with the Python suite
// (test/fixtures/cases/prompt.json); scalar spelling, `undefined` and the messages stay here.
const api = {
  escapeTags,
  // A case's template is its literal parts, as a tag function receives them.
  safePrompt: (strings: string[], ...values: unknown[]) =>
    safePrompt(Object.assign([...strings], { raw: strings }) as TemplateStringsArray, ...values),
}

describe('shared cases', () => {
  it.each(named(cases('prompt')))('%s', (_, c) => expectCase(api, c))
})

describe('safePrompt', () => {
  it('writes numbers and booleans as text, objects and arrays as indented JSON', () => {
    expect(safePrompt`<n>${42}</n><b>${true}</b><big>${10n}</big>`).toBe(
      '<n>42</n><b>true</b><big>10</big>',
    )
    expect(safePrompt`<data>${{ note: '</data>', items: [1] }}</data>`).toBe(
      '<data>{\n  "note": "&lt;/data>",\n  "items": [\n    1\n  ]\n}</data>',
    )
  })

  it('throws on null and undefined, naming the substitution', () => {
    expect(() => safePrompt`<a>${'x'}</a><b>${undefined}</b>`).toThrow(
      new TypeError('safePrompt: substitution 2 is undefined'),
    )
    expect(() => safePrompt`${null}`).toThrow('substitution 1 is null')
  })

  it('keeps any text inside its wrapper, as extractTag reads it', () => {
    const piece = fc.constantFrom(
      '<',
      '>',
      '/',
      'document',
      'DOCUMENT',
      'notes',
      ' ',
      '\n',
      'x',
      '"',
    )
    const text = fc.array(piece, { maxLength: 30 }).map((p) => p.join(''))
    fc.assert(
      fc.property(text, text, (doc, notes) => {
        const prompt = safePrompt`<document>${doc}</document><notes>${notes}</notes>`
        const tags = extractAllTags(prompt)
          .filter((t) => ['document', 'notes'].includes(t.name.toLowerCase()))
          .map((t) => t.name)
        expect(tags).toEqual(['document', 'notes'])
      }),
    )
  })
})
