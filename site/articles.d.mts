// Types of articles.mjs, for the tests that import it.
export interface Article {
  slug: string
  title: string
  description: string
  date: string
  updated: string | undefined
  draft: boolean
  body: string
}
export function articleUrl(slug?: string): string
export function parseFrontMatter(
  text: string,
  file: string,
): { data: Record<string, string>; body: string }
export function rfc3339(date: string): string
export function readArticle(text: string, file: string): Article
export function byDate(a: Article, b: Article): number
export function loadArticles(dir: string, options?: { drafts?: boolean }): Article[]
export function articleHtml(article: Article): string
export function humanDate(date: string): string
export function feed(articles: Article[]): string
