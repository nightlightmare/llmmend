// Types of fixture-from-issue.mjs, for the test that imports it.
export interface Issue {
  number: number
  title: string
  body: string
  url: string
}
export interface Field {
  id: string
  label: string
  fenced: boolean
}
export const FORMS: Record<string, 'broken-reply' | 'broken-stream'>
export function formFields(form: 'broken-reply' | 'broken-stream', root?: string): Field[]
export function parseBody(body: string, fields: Field[]): Record<string, string>
export function fixtureFiles(
  issue: Issue,
  root?: string,
): { files: Record<string, string>; notes: string[] }
export function main(
  argv: string[],
  options?: { gh?: (number: number) => Issue; root?: string; log?: (message: string) => void },
): number
