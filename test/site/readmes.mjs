// The three READMEs by language, for the prose tests. Kept in .mjs because the tests'
// TypeScript has no Node types.
import { readFileSync } from 'node:fs'
import { README_FILES } from '../../site/markdown.mjs'

export const readmes = () =>
  Object.fromEntries(
    Object.entries(README_FILES).map(([lang, file]) => [
      lang,
      readFileSync(new URL(`../../${file}`, import.meta.url), 'utf8'),
    ]),
  )
