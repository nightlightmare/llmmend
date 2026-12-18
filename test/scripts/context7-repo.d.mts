// Types of context7-repo.mjs.
export function makeRepo(): string
export function readJson(dir: string, file: string): any
export function writeJson(dir: string, file: string, value: unknown): void
export function writeText(dir: string, file: string, text: string): void
export function remove(dir: string, path: string): void
export function rename(dir: string, from: string, to: string): void
export function check(dir: string): { code: number; output: string }
