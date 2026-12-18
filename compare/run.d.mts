// Types of run.mjs, for the tests that import it.
import type { Measured } from './check.mjs'

export function isBuilt(): boolean
export function readReadme(): string
export function measureJson(): Measured
export function checkCopy(markdown: string): {
  status: number | null
  stdout: string
  stderr: string
}
