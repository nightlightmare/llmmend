// Starts a llama.cpp server in Docker once per model group of a suite and runs a command against it:
//   node scripts/local-server.mjs <suite> -- <command...>
// Each request in fixtures/requests/<suite>/ names its model in a `server` key
// ({ "hf": "<repo>:<quant>", "args": [...] }). Requests with the same `server` form a group: the
// script starts `$LLAMACPP_IMAGE -hf <repo>:<quant> <args>`, waits up to 10 minutes for
// `GET /health` to return 200, runs `<command...> <suite>/<case>...` with the group's cases, and
// removes the container. Used by record-local.yml (`pnpm record`) and drift.yml (`pnpm drift`).
// A mounted model cache can be set with LLAMACPP_CACHE (a host directory).
import { spawnSync } from 'node:child_process'
import { readdir, readFile } from 'node:fs/promises'

const root = new URL('../', import.meta.url)
const separator = process.argv.indexOf('--')
const [suite] = process.argv.slice(2, separator === -1 ? undefined : separator)
const command = separator === -1 ? [] : process.argv.slice(separator + 1)
const image = process.env.LLAMACPP_IMAGE ?? 'ghcr.io/ggml-org/llama.cpp:server'
const baseUrl = new URL(process.env.LLAMACPP_BASE_URL ?? 'http://localhost:8080')
const container = `llmmend-${suite}`
if (!suite || !command.length) throw new Error('usage: local-server.mjs <suite> -- <command...>')

const dir = new URL(`fixtures/requests/${suite}/`, root)
const groups = new Map()
for (const file of (await readdir(dir)).filter((f) => f.endsWith('.json')).toSorted()) {
  const { server } = JSON.parse(await readFile(new URL(file, dir), 'utf8'))
  if (!server?.hf) throw new Error(`${suite}/${file} has no server.hf`)
  const key = JSON.stringify([server.hf, server.args ?? []])
  if (!groups.has(key)) groups.set(key, [])
  groups.get(key).push(`${suite}/${file.slice(0, -'.json'.length)}`)
}

function docker(...args) {
  const result = spawnSync('docker', args, { stdio: 'inherit' })
  if (result.status !== 0) throw new Error(`docker ${args[0]} exited with ${result.status}`)
}

async function waitForHealth() {
  const deadline = Date.now() + 600_000
  while (Date.now() < deadline) {
    const ok = await fetch(new URL('/health', baseUrl), {
      signal: AbortSignal.timeout(5_000),
    }).then(
      (res) => res.ok,
      () => false,
    )
    if (ok) return
    await new Promise((resolve) => setTimeout(resolve, 5_000))
  }
  spawnSync('docker', ['logs', '--tail', '50', container], {
    stdio: 'inherit',
  })
  throw new Error(`${baseUrl}health did not return 200 within 10 minutes`)
}

let failed = false
for (const [key, cases] of groups) {
  const [hf, args] = JSON.parse(key)
  console.log(`\n== ${hf} ${args.join(' ')}: ${cases.join(', ')}`)
  const port = baseUrl.port || '80'
  const cache = process.env.LLAMACPP_CACHE
  const mount = cache ? ['-e', 'LLAMA_CACHE=/models', '-v', `${cache}:/models`] : []
  const serve = ['-hf', hf, ...args, '--host', '0.0.0.0', '--port', '8080']
  docker('run', '-d', '--rm', '--name', container, '-p', `${port}:8080`, ...mount, image, ...serve)
  try {
    await waitForHealth()
    const result = spawnSync(command[0], [...command.slice(1), ...cases], {
      stdio: 'inherit',
    })
    if (result.status !== 0) failed = true
  } finally {
    spawnSync('docker', ['rm', '-f', container], { stdio: 'ignore' })
  }
}
if (failed) process.exitCode = 1
