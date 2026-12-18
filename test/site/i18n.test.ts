// Every language of the playground has the same strings as English, so no page falls back to
// `undefined` (ADR 0003: English is the source of truth).
import { describe, expect, it } from 'vitest'
import { LANGS, STRINGS } from '../../site/i18n.mjs'

/** Every key path in a nested strings object, such as `json.samples.fence`. */
function keys(value: unknown, prefix = ''): string[] {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return [prefix]
  return Object.entries(value).flatMap(([key, inner]) =>
    keys(inner, prefix ? `${prefix}.${key}` : key),
  )
}

describe('playground strings', () => {
  it('cover exactly the languages in LANGS', () => {
    expect(Object.keys(STRINGS).sort()).toEqual([...LANGS].sort())
  })

  it.each(LANGS.filter((lang) => lang !== 'en'))('%s has exactly the keys of en', (lang) => {
    expect(keys(STRINGS[lang]).sort()).toEqual(keys(STRINGS.en).sort())
  })

  it.each(LANGS)('%s has no empty strings', (lang) => {
    const empty = keys(STRINGS[lang]).filter((path) => {
      const value = path
        .split('.')
        .reduce<unknown>((v, k) => (v as Record<string, unknown>)[k], STRINGS[lang])
      return typeof value === 'string' && value.trim() === ''
    })
    expect(empty).toEqual([])
  })
})
