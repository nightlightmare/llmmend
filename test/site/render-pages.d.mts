// Types of render-pages.mjs.
import type { Article } from '../../site/articles.mjs'

export function renderPages(articles?: Article[]): Record<string, string>
