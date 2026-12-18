// Types of check.mjs, for the tests that import it.
export interface Cell {
  value: string
  note?: number
  count?: number
}
export interface Measured {
  packages: string[]
  sections: { section: string; rows: { label: string; cells: Record<string, Cell> }[] }[]
  dependencies: Record<string, string>
  sizes: Record<string, { cell: string; kb: number[] }>
  versions: Record<string, string>
}
export const HEADING: string
export const DEPENDENCIES_ROW: string
export const SIZE_ROW: string
export function superscript(n: number): string
export function cellText(cell: Cell): string
export function tableRows(measured: Measured): string[][]
export function versionList(measured: Measured): string
export function checkReadme(markdown: string, measured: Measured): string[]
