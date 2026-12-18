import { defineConfig } from 'tsdown'

export default defineConfig({
  entry: {
    index: 'src/index.ts',
    'json/index': 'src/json/index.ts',
    'sse/index': 'src/sse/index.ts',
    'chunk/index': 'src/chunk/index.ts',
    'prompt/index': 'src/prompt/index.ts',
    'cost/index': 'src/cost/index.ts',
    'retry/index': 'src/retry/index.ts',
    'messages/index': 'src/messages/index.ts',
  },
  format: ['esm', 'cjs'],
  dts: true,
  platform: 'neutral',
  target: 'es2022',
  clean: true,
})
