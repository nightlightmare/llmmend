// Types of pages.mjs, for the tests that import it.
export const ORIGIN: string
export const BASE: string
export function pagePath(lang: string, tab: string): string
export function writePages(
  dir: string,
  options: { version: string; goatcounter: string },
): Record<string, string>
export function sitemap(options?: { date?: string }): string
