import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitest/config'

const full = { lines: 100, branches: 100, functions: 100, statements: 100 }

// Coverage instrumentation slows code down unevenly, so timing tests (*.perf.test.ts) only run
// without it: `pnpm test` runs them, `pnpm coverage` skips them.
const coverage = process.argv.includes('--coverage')

export default defineConfig({
  // The playground's tools import the package by name, as in site/vite.config.mjs.
  resolve: {
    alias: [
      {
        find: /^llmmend\/(json|sse|chunk|prompt|cost|retry|messages)$/,
        replacement: fileURLToPath(new URL('src/$1/index.ts', import.meta.url)),
      },
    ],
  },
  test: {
    include: ['test/**/*.test.ts'],
    // test/webkit/ needs a browser: `pnpm test:webkit` runs it.
    exclude: [...(coverage ? ['test/**/*.perf.test.ts'] : []), 'test/webkit/**'],
    coverage: {
      provider: 'v8',
      include: ['src/**/*.ts'],
      reporter: ['text', 'lcov', 'json-summary'],
      thresholds: {
        lines: 95,
        branches: 90,
        functions: 90,
        statements: 90,
        // The riskiest code: ReDoS and endless loops in the scanner, split UTF-8 in the decoder.
        'src/json/scanner.ts': full,
        'src/sse/decoder.ts': full,
        // A missed branch here is a 400 from a Provider in someone's agent loop.
        'src/messages/**': full,
      },
    },
  },
})
