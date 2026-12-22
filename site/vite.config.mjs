// The playground: static pages from pages.mjs, scripts from site/src, the package from src/ (so
// the site always shows the current code). Deployed to GitHub Pages by .github/workflows/pages.yml.
//
//   pnpm site:dev     serve at http://localhost:5173/llmmend/, draft articles included
//   pnpm site:build   build into site/dist; GOATCOUNTER=<code> adds the visit counter
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import { feed, loadArticles } from './articles.mjs'
import { BASE, sitemap, writePages } from './pages.mjs'

const here = (path) => fileURLToPath(new URL(path, import.meta.url))
const { version } = JSON.parse(readFileSync(here('../package.json'), 'utf8'))
// Only a GoatCounter site code ([a-z0-9-]) goes into the page.
const goatcounter = /^[a-z0-9-]+$/.test(process.env.GOATCOUNTER ?? '')
  ? process.env.GOATCOUNTER
  : ''

export default defineConfig(({ command }) => {
  // Drafts (`draft: true`) are built by site:dev only.
  const articles = loadArticles(here('articles'), { drafts: command === 'serve' })
  const input = writePages(here('.pages'), { version, goatcounter, articles })
  return config(input, articles)
})

/** The Vite config for the generated pages `input` and the built `articles`. */
function config(input, articles) {
  return {
    root: here('.pages'),
    // Copied to dist/ as is (the Search Console verification file). Vite resolves publicDir
    // against root, which is the generated site/.pages/, so it has to be set here.
    publicDir: here('public'),
    base: BASE,
    resolve: {
      alias: [
        {
          find: /^llmmend\/(json|sse|chunk|prompt|cost|retry|messages)$/,
          replacement: here('../src/$1/index.ts'),
        },
      ],
    },
    build: {
      outDir: here('dist'),
      emptyOutDir: true,
      rollupOptions: { input },
    },
    plugins: [
      {
        name: 'llmmend-site-files',
        generateBundle() {
          this.emitFile({ type: 'asset', fileName: 'sitemap.xml', source: sitemap({ articles }) })
          // No feed without an article (tested in test/site/articles.test.ts).
          if (articles.length)
            this.emitFile({ type: 'asset', fileName: 'articles/feed.xml', source: feed(articles) })
          for (const name of ['llms.txt', 'llms-full.txt'])
            this.emitFile({
              type: 'asset',
              fileName: name,
              source: readFileSync(here(`../${name}`)),
            })
        },
      },
    ],
  }
}
