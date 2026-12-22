// Types of pages.mjs, for the tests that import it.
import type { Article } from './articles.mjs'

export const ORIGIN: string
export const BASE: string
export function pagePath(lang: string, tab: string): string
export function prosePath(lang: string, slug: string): string
export function prosePage(
  lang: string,
  slug: string,
  options: {
    title: string
    description: string
    html: string
    alternates: Record<string, string>
    h1?: string
    lead?: string
    jsonLd?: object
    ogType?: string
    head?: string
    version: string
    goatcounter: string
    articles?: unknown[]
  },
): string
export function writePages(
  dir: string,
  options: { version: string; goatcounter: string; articles?: Article[] },
): Record<string, string>
export function sitemap(options?: { date?: string; articles?: Article[] }): string
