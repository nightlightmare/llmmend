import { fileURLToPath } from 'node:url'
import { playwright } from '@vitest/browser-playwright'
import { defineConfig } from 'vitest/config'

// The json, sse, chunk, prompt, cost, retry and messages suites in WebKit (Safari's engine), and
// the playground's browser-only tests (test/webkit/). Timing tests are left to Node.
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
    include: [
      'test/json/**/*.test.ts',
      'test/sse/**/*.test.ts',
      'test/chunk/**/*.test.ts',
      'test/prompt/**/*.test.ts',
      'test/cost/**/*.test.ts',
      'test/retry/**/*.test.ts',
      'test/messages/**/*.test.ts',
      'test/webkit/**/*.test.ts',
    ],
    exclude: ['test/**/*.perf.test.ts'],
    browser: {
      enabled: true,
      provider: playwright(),
      headless: true,
      instances: [{ browser: 'webkit' }],
    },
  },
})
