// A schema stand-in that both test suites can build from JSON (`{ "$shape": ... }` in the shared
// cases, test/fixtures/README.md): Python builds a validator from the same description.
import type { StandardSchemaV1 } from '../src/json/schema'

/** `'number' | 'string' | 'boolean' | 'null'`, `[shape]`, `{ key: shape }` or `{ $min: n }`. */
export type Shape = string | Shape[] | { [key: string]: Shape } | { $min: number }

type Path = (string | number)[]

const MISSING = Symbol('missing')

function typeMatches(type: string, value: unknown): boolean {
  if (type === 'null') return value === null
  return typeof value === type
}

function issuesOf(shape: Shape, value: unknown, path: Path): StandardSchemaV1.Issue[] {
  const issue = (message: string): StandardSchemaV1.Issue[] => [
    path.length ? { message, path } : { message },
  ]
  if (typeof shape === 'string') return typeMatches(shape, value) ? [] : issue(`expected ${shape}`)
  if (Array.isArray(shape)) {
    if (!Array.isArray(value)) return issue('expected array')
    return value.flatMap((v, k) => issuesOf(shape[0]!, v, [...path, k]))
  }
  if ('$min' in shape && typeof shape.$min === 'number') {
    const min = shape.$min
    return typeof value === 'number' && value >= min ? [] : issue(`expected number >= ${min}`)
  }
  if (typeof value !== 'object' || value === null || Array.isArray(value))
    return issue('expected object')
  const record = value as Record<string, unknown>
  return Object.entries(shape as Record<string, Shape>).flatMap(([k, s]) =>
    issuesOf(s, Object.hasOwn(record, k) ? record[k] : MISSING, [...path, k]),
  )
}

/** The Standard Schema a shape stands for: it outputs the value unchanged. */
export function shapeSchema(shape: Shape): StandardSchemaV1 {
  return {
    '~standard': {
      version: 1,
      vendor: 'llmmend-test',
      validate: (value) => {
        const issues = issuesOf(shape, value, [])
        return issues.length ? { issues } : { value }
      },
    },
  }
}
