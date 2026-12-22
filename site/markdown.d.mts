// Types of markdown.mjs, for the tests that import it.
export function escape(text: unknown): string
export function renderMarkdown(
  markdown: string,
  options?: { caption?: string; label?: string; note?: string; back?: string; base?: string },
): string
export const README_FILES: Record<string, string>
export const COMPARE_HEADING: string
export function comparisonSections(readmes: Record<string, string>): Record<string, string>
export function readComparison(): Record<string, string>
export function checkedOn(section: string): string
